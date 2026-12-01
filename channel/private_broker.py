"""Experimental private Drive intake boundary for CANAL-VERIF.

No server, workload executor, OAuth broker or remote hosting is provided here.
Never pass project data or Drive credentials through public GitHub Actions.
The caller must run this component only on a trusted, separately hosted runtime.
"""
from __future__ import annotations

import base64
from contextlib import contextmanager
from dataclasses import dataclass
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import sqlite3
import stat
import tempfile
import threading
import time
from typing import Callable, Iterator, Mapping, Protocol
from urllib.error import HTTPError, URLError
from urllib.parse import quote
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .replay_ledger import SQLiteReplayLedger
from .stage_recovery import write_stage_marker


class BrokerDenied(Exception):
    """Safe generic denial; do not expose credentials or file contents."""


_NAME = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_NONCE = re.compile(r"^[A-Za-z0-9_-]{16,64}$")
_SHA256 = re.compile(r"^[0-9a-f]{64}$")


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode("ascii").rstrip("=")


def _unb64(value: str) -> bytes:
    if not value or len(value) > 2048:
        raise BrokerDenied("invalid ticket")
    try:
        return base64.b64decode(value + "=" * (-len(value) % 4), altchars=b"-_", validate=True)
    except (ValueError, UnicodeError) as exc:
        raise BrokerDenied("invalid ticket") from exc


@dataclass(frozen=True)
class DriveItem:
    file_id: str
    sha256: str
    max_bytes: int = 1048576
    kind: str = "binary"  # 'binary' or 'google_doc_text'

    def __post_init__(self) -> None:
        if not self.file_id or len(self.file_id) > 256 or not _SHA256.fullmatch(self.sha256):
            raise ValueError("invalid trusted Drive item configuration")
        if self.kind not in ("binary", "google_doc_text") or not 0 < self.max_bytes <= 8 * 1024 * 1024:
            raise ValueError("unsupported trusted Drive item configuration")


@dataclass(frozen=True)
class Tenant:
    ticket_key: bytes
    items: Mapping[str, DriveItem]

    def __post_init__(self) -> None:
        if not isinstance(self.ticket_key, bytes) or len(self.ticket_key) < 32:
            raise ValueError("tenant signing keys must have at least 32 bytes")
        if not self.items or any(not _NAME.fullmatch(alias) for alias in self.items):
            raise ValueError("invalid trusted alias configuration")


class DriveReader(Protocol):
    def read(self, tenant_id: str, item: DriveItem) -> bytes: ...


class _RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise BrokerDenied("Drive response not accepted")


class GoogleDriveReader:
    """Private-host-only adapter: access tokens resolved per tenant by trusted host.

    Token provider must independently enforce Google OAuth/IAM scoping; HMAC
    tenant checks are NOT a substitute for real Google identity isolation.
    """

    def __init__(self, token_provider: Callable[[str], str]):
        self._token_provider = token_provider
        self._opener = build_opener(_RejectRedirect)

    def read(self, tenant_id: str, item: DriveItem) -> bytes:
        if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
            raise BrokerDenied("Drive reads forbidden on GitHub Actions")
        token = self._token_provider(tenant_id)
        if not isinstance(token, str) or not token or "\n" in token or "\r" in token:
            raise BrokerDenied("Drive credentials unavailable")
        file_id = quote(item.file_id, safe="")
        if item.kind == "google_doc_text":
            url = f"https://www.googleapis.com/drive/v3/files/{file_id}/export?mimeType=text%2Fplain"
        else:
            url = f"https://www.googleapis.com/drive/v3/files/{file_id}?alt=media"
        request = Request(url, headers={"Authorization": f"Bearer {token}", "Accept": "application/octet-stream"})
        try:
            with self._opener.open(request, timeout=20) as response:
                payload = response.read(item.max_bytes + 1)
        except (HTTPError, URLError, OSError, BrokerDenied) as exc:
            raise BrokerDenied("Drive read denied or unavailable") from exc
        if len(payload) > item.max_bytes:
            raise BrokerDenied("Drive payload size exceeds policy")
        return payload


def make_ticket(tenant_id: str, alias: str, expiry: int, nonce: str, key: bytes) -> str:
    """Create a short-lived authenticated intake ticket in a trusted issuer.

    Never store keys in GitHub, ticket URLs, public logs or CI environment.
    """
    if not _NAME.fullmatch(tenant_id) or not _NAME.fullmatch(alias) or not _NONCE.fullmatch(nonce):
        raise ValueError("invalid ticket identity")
    if type(expiry) is not int or len(key) < 32:
        raise ValueError("invalid ticket signing configuration")
    data = json.dumps({"a": alias, "e": expiry, "n": nonce, "t": tenant_id}, sort_keys=True, separators=(",", ":")).encode()
    payload = _b64(data)
    signature = _b64(hmac.new(key, payload.encode("ascii"), hashlib.sha256).digest())
    return payload + "." + signature


class PrivateDriveBroker:
    """Fail-closed per-process policy; no untrusted application code execution."""

    def __init__(self, tenants: Mapping[str, Tenant], reader: DriveReader, private_root: Path,
                 clock: Callable[[], float] = time.time, replay_ledger: SQLiteReplayLedger | None = None,
                 max_active_stages: int = 4, max_active_stages_per_tenant: int = 1):
        root = Path(private_root)
        if root.is_symlink() or not root.is_dir():
            raise ValueError("private_root must be an existing real directory")
        st = root.stat()
        if not stat.S_ISDIR(st.st_mode) or st.st_mode & 0o077:
            raise ValueError("private_root must be owner-only (0700)")
        if not tenants or any(not _NAME.fullmatch(name) for name in tenants):
            raise ValueError("invalid trusted tenant map")
        self._tenants = dict(tenants)
        self._reader = reader
        self._root = root
        self._clock = clock
        self._used: dict[tuple[str, str], int] = {}
        self._lock = threading.Lock()
        self._replay_ledger = replay_ledger
        # Fail closed on excess concurrent intake; each active stage may hold
        # up to 8 MiB of verified payload. This limit is per process only.
        if type(max_active_stages) is not int or not 1 <= max_active_stages <= 32:
            raise ValueError("max_active_stages must be between 1 and 32")
        if (type(max_active_stages_per_tenant) is not int or
                not 1 <= max_active_stages_per_tenant <= max_active_stages):
            raise ValueError("per-tenant intake limit must be between 1 and max_active_stages")
        self._slots = threading.BoundedSemaphore(max_active_stages)
        self._per_tenant_limit = max_active_stages_per_tenant
        self._active_by_tenant: dict[str, int] = {}

    def _authorize(self, ticket: str) -> tuple[str, DriveItem]:
        if not isinstance(ticket, str) or len(ticket) > 2048 or ticket.count(".") != 1:
            raise BrokerDenied("invalid ticket")
        value, signature = ticket.split(".", 1)
        try:
            claim = json.loads(_unb64(value))
        except (ValueError, TypeError) as exc:
            raise BrokerDenied("invalid ticket") from exc
        if not isinstance(claim, dict) or set(claim) != {"a", "e", "n", "t"}:
            raise BrokerDenied("invalid ticket")
        alias, expiry, nonce, tenant_id = (claim[x] for x in ("a", "e", "n", "t"))
        if (not isinstance(tenant_id, str) or not isinstance(alias, str)
                or not isinstance(nonce, str) or not _NAME.fullmatch(tenant_id)
                or not _NAME.fullmatch(alias) or not _NONCE.fullmatch(nonce)
                or type(expiry) is not int):
            raise BrokerDenied("invalid ticket")
        tenant = self._tenants.get(tenant_id)
        if tenant is None:
            raise BrokerDenied("access denied")
        expected = _b64(hmac.new(tenant.ticket_key, value.encode("ascii"), hashlib.sha256).digest())
        if not hmac.compare_digest(expected, signature):
            raise BrokerDenied("access denied")
        now = int(self._clock())
        if expiry <= now or expiry > now + 300:
            raise BrokerDenied("ticket expired or out of policy")
        item = tenant.items.get(alias)
        if item is None:
            raise BrokerDenied("access denied")
        if self._replay_ledger is not None:
            # Atomic across processes sharing one local SQLite file.
            # This is NOT a distributed database or a remote sandbox.
            try:
                claimed = self._replay_ledger.claim(tenant_id, nonce, expiry, now)
            except (sqlite3.Error, OSError) as exc:
                raise BrokerDenied("replay registry unavailable") from exc
            if not claimed:
                raise BrokerDenied("ticket already used or capacity exceeded")
        else:
            with self._lock:
                # Experimental in-memory fallback: one process ONLY.
                self._used = {k: until for k, until in self._used.items() if until > now}
                key = (tenant_id, nonce)
                if key in self._used or len(self._used) >= 10000:
                    raise BrokerDenied("ticket already used or capacity exceeded")
                self._used[key] = expiry
        return tenant_id, item

    @contextmanager
    def stage(self, ticket: str) -> Iterator[Path]:
        """Yield a single verified private file; purge it on normal or error exit."""
        tenant_id, item = self._authorize(ticket)  # always precedes Drive read
        if not self._slots.acquire(blocking=False):
            raise BrokerDenied("private intake capacity exceeded")
        registered = False
        try:
            # Reserve a separate quota per tenant before any Drive read.
            # This prevents one tenant from occupying all slots in this process.
            with self._lock:
                active = self._active_by_tenant.get(tenant_id, 0)
                if active >= self._per_tenant_limit:
                    raise BrokerDenied("tenant intake capacity exceeded")
                self._active_by_tenant[tenant_id] = active + 1
                registered = True
            payload = self._reader.read(tenant_id, item)
            if not isinstance(payload, bytes) or len(payload) > item.max_bytes:
                raise BrokerDenied("invalid Drive payload")
            if not hmac.compare_digest(hashlib.sha256(payload).hexdigest(), item.sha256):
                raise BrokerDenied("Drive payload integrity mismatch")
            with tempfile.TemporaryDirectory(prefix="canal-private-", dir=self._root) as name:
                write_stage_marker(Path(name))  # content-free crash recovery marker
                filename = Path(name) / "payload.bin"  # never derived from user input
                flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
                if hasattr(os, "O_NOFOLLOW"):
                    flags |= os.O_NOFOLLOW
                fd = os.open(filename, flags, 0o600)
                with os.fdopen(fd, "wb") as stream:
                    stream.write(payload)
                yield filename
        finally:
            # Also release after quota refusal, Drive errors, integrity failures
            # and caller exceptions. No project retains another project's slot.
            if registered:
                with self._lock:
                    remaining = self._active_by_tenant[tenant_id] - 1
                    if remaining:
                        self._active_by_tenant[tenant_id] = remaining
                    else:
                        del self._active_by_tenant[tenant_id]
            self._slots.release()
