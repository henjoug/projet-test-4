"""Experimental private Drive result publisher for CANAL-VERIF.

Runs only on a trusted private host; never publish private results via GitHub
Actions. The trusted host supplies a tenant-scoped Google OAuth token. This is
NOT a multi-account IAM implementation or a remote execution service.
"""
from __future__ import annotations

from dataclasses import dataclass
import json
import os
import re
import secrets
from typing import Callable, Mapping
from urllib.error import HTTPError, URLError
from urllib.request import HTTPRedirectHandler, Request, build_opener

from .private_broker import BrokerDenied


_TENANT = re.compile(r"^[a-z0-9][a-z0-9_-]{0,47}$")
_DRIVE_ID = re.compile(r"^[A-Za-z0-9_-]{10,128}$")
_STATES = frozenset(("pass", "fail", "error"))
_UPLOAD_URL = (
    "https://www.googleapis.com/upload/drive/v3/files"
    "?uploadType=multipart&fields=id%2Cparents%2CmimeType"
)


@dataclass(frozen=True)
class PrivateResultFolder:
    """Trusted per-tenant destination; never accept a folder from a ticket."""

    folder_id: str

    def __post_init__(self) -> None:
        if not isinstance(self.folder_id, str) or not _DRIVE_ID.fullmatch(self.folder_id):
            raise ValueError("invalid trusted Drive result folder")


class _RejectRedirect(HTTPRedirectHandler):
    def redirect_request(self, request, fp, code, msg, headers, newurl):
        raise BrokerDenied("Drive result destination redirected")


class PrivateDriveResultWriter:
    """Publish ONLY a bounded, detail-free status JSON to tenant-specific Drive.

    Token provider and tenant-to-folder mapping must be protected by the private
    host and independently authenticated. No arbitrary report text, file ID,
    destination URL, logs or workload stdout are accepted from a caller.
    """

    def __init__(self, folders: Mapping[str, PrivateResultFolder],
                 token_provider: Callable[[str], str], opener=None):
        if (not folders or any(
                not isinstance(tenant, str) or not _TENANT.fullmatch(tenant)
                or not isinstance(folder, PrivateResultFolder)
                for tenant, folder in folders.items())):
            raise ValueError("invalid trusted tenant result configuration")
        if not callable(token_provider):
            raise ValueError("invalid private token provider")
        self._folders = dict(folders)
        self._token_provider = token_provider
        self._opener = opener if opener is not None else build_opener(_RejectRedirect)

    def publish(self, tenant_id: str, status: str, passed: int, failed: int) -> str:
        """Return the opaque Drive file ID, not a public URL.

        The result document includes only schema, status and numeric counts;
        it never contains test output, source code, error text or secrets.
        """
        if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
            raise BrokerDenied("private results forbidden on GitHub Actions")
        if not isinstance(tenant_id, str) or not _TENANT.fullmatch(tenant_id):
            raise BrokerDenied("result destination denied")
        folder = self._folders.get(tenant_id)
        if folder is None:
            raise BrokerDenied("result destination denied")
        if (not isinstance(status, str) or status not in _STATES or type(passed) is not int
                or type(failed) is not int or not 0 <= passed <= 1000000
                or not 0 <= failed <= 1000000
                or (status == "pass" and failed != 0)
                or (status == "fail" and failed == 0)):
            raise BrokerDenied("result summary outside policy")

        summary = json.dumps({
            "schema": "canal-result-v1",
            "status": status,
            "checks_passed": passed,
            "checks_failed": failed,
        }, sort_keys=True, separators=(",", ":")).encode("ascii")

        try:
            token = self._token_provider(tenant_id)
        except Exception:
            raise BrokerDenied("Drive credentials unavailable") from None
        if (not isinstance(token, str) or not 1 <= len(token) <= 4096
                or any(not 33 <= ord(char) <= 126 for char in token)):
            raise BrokerDenied("Drive credentials unavailable")

        boundary = "canal-" + secrets.token_hex(16)
        metadata = json.dumps({
            "name": "canal-result-" + secrets.token_hex(16) + ".json",
            "mimeType": "application/json",
            "parents": [folder.folder_id],
        }, separators=(",", ":")).encode("ascii")
        marker = boundary.encode("ascii")
        body = (
            b"--" + marker + b"\r\n"
            b"Content-Type: application/json; charset=UTF-8\r\n\r\n"
            + metadata + b"\r\n--" + marker + b"\r\n"
            b"Content-Type: application/json\r\n\r\n"
            + summary + b"\r\n--" + marker + b"--\r\n"
        )
        request = Request(_UPLOAD_URL, data=body, method="POST", headers={
            "Authorization": "Bearer " + token,
            "Content-Type": "multipart/related; boundary=" + boundary,
            "Accept": "application/json",
        })
        try:
            with self._opener.open(request, timeout=20) as response:
                result_bytes = response.read(4097)
        except (HTTPError, URLError, OSError, BrokerDenied):
            raise BrokerDenied("private Drive result write failed") from None
        if len(result_bytes) > 4096:
            raise BrokerDenied("Drive result response outside policy")
        try:
            result = json.loads(result_bytes)
        except (ValueError, UnicodeError):
            raise BrokerDenied("invalid Drive result response") from None
        if (not isinstance(result, dict)
                or not isinstance(result.get("id"), str)
                or not _DRIVE_ID.fullmatch(result["id"])
                or result.get("parents") != [folder.folder_id]
                or result.get("mimeType") != "application/json"):
            raise BrokerDenied("Drive result destination not confirmed")
        return result["id"]
