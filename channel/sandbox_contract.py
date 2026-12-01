"""Fail-closed command planning for a future PRIVATE rootless Podman host.

This module does not execute containers, deploy a host, verify IAM, or prove
security isolation. Only a trusted private service may supply host_info and
the approved image digest; NEVER use inputs from a consumer for these.
No consumer data or credentials may be sent to GitHub Actions.
"""
from __future__ import annotations

from dataclasses import dataclass
import os
from pathlib import Path
import re
import stat
from typing import Mapping, Any

from .stage_recovery import MARKER, PREFIX

_IMAGE = re.compile(r"^[a-z0-9][a-z0-9./:_-]{0,190}@sha256:[0-9a-f]{64}$")
_STAMP = b"canal-private-stage-v1\n"


class SandboxDenied(RuntimeError):
    """Generic refusal: never return payloads or secret-bearing diagnostics."""


@dataclass(frozen=True)
class SandboxPlan:
    """Immutable command proposal only; NOT a running sandbox."""

    argv: tuple[str, ...]
    image_digest: str


def _safe_owner_only(st: os.stat_result, *, directory: bool) -> bool:
    expected = stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)
    return (expected and st.st_uid == os.geteuid()
            and st.st_mode & 0o077 == 0
            and (directory or st.st_nlink == 1))


def build_rootless_podman_plan(
    stage_file: Path, *, approved_image: str,
    trusted_host_info: Mapping[str, Any],
) -> SandboxPlan:
    """Plan one read-only synthetic/private stage mount into a pinned image.

    The caller MUST obtain host_info from its own trusted 'podman info'
    invocation and MUST check host ownership, runtime availability, image
    provenance, lifecycle, output retention and the immutable stage boundary.
    A crafted host_info dictionary can lie; no security attestation is implied.
    The caller must NOT pass consumer-provided image, CLI switches or paths.
    """
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
        raise SandboxDenied("private sandbox forbidden on GitHub Actions")
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW") or os.geteuid() == 0:
        raise SandboxDenied("unsupported or privileged host")
    host = trusted_host_info.get("host") if isinstance(trusted_host_info, Mapping) else None
    security = host.get("security") if isinstance(host, Mapping) else None
    if not isinstance(security, Mapping) or security.get("rootless") is not True:
        raise SandboxDenied("rootless runtime not verified")
    if not isinstance(approved_image, str) or not _IMAGE.fullmatch(approved_image):
        raise SandboxDenied("approved OCI digest required")

    path = Path(stage_file)
    if (not path.is_absolute() or path.name != "payload.bin"
            or not path.parent.name.startswith(PREFIX)
            or "," in str(path) or "\n" in str(path) or "\r" in str(path)):
        raise SandboxDenied("invalid private stage path")
    try:
        root_stat = path.parent.parent.lstat()
        stage_stat = path.parent.lstat()
        file_stat = path.lstat()
        if not all((
            _safe_owner_only(root_stat, directory=True),
            _safe_owner_only(stage_stat, directory=True),
            _safe_owner_only(file_stat, directory=False),
            file_stat.st_size <= 8 * 1024 * 1024,
        )):
            raise SandboxDenied("unsafe stage permissions or size")
        marker = path.parent / MARKER
        marker_stat = marker.lstat()
        if not _safe_owner_only(marker_stat, directory=False) or marker_stat.st_size != len(_STAMP):
            raise SandboxDenied("unsafe stage marker")
        if marker.read_bytes() != _STAMP:
            raise SandboxDenied("invalid stage marker")
    except OSError:
        raise SandboxDenied("private stage unavailable") from None

    # A container image must contain /input and a trusted fixed ENTRYPOINT.
    # No network, writable rootfs, host secrets, implicit image pull or output
    # volume. This command is a *proposal* only; the host must prevent path
    # substitution between preflight and mount and enforce a hard timeout.
    argv = (
        "/usr/bin/podman", "--remote=false", "run", "--rm", "--pull=never",
        "--network=none", "--read-only", "--cap-drop=all",
        "--security-opt=no-new-privileges", "--pids-limit=64",
        "--memory=268435456", "--cpus=1", "--ipc=private",
        "--pid=private", "--user=65534:65534",
        "--tmpfs=/tmp:rw,nosuid,nodev,noexec,size=33554432",
        "--log-driver=none",
        "--mount=type=bind,source=" + str(path) + ",destination=/input/payload.bin,readonly=true",
        approved_image,
    )
    return SandboxPlan(argv=argv, image_digest=approved_image)
