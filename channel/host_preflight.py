"""Private-host-only local Podman rootless preflight; no workload execution.

The private service invokes Podman itself rather than accepting caller-supplied
host_info. A successful probe is NOT an OS isolation attestation and does not
solve stage path substitution, IAM, lifecycle or image supply-chain controls.
Never invoke from GitHub Actions or with consumer-supplied environment settings.
"""
from __future__ import annotations

import json
import os
from pathlib import Path
import pwd
import subprocess
from typing import Any

from .sandbox_contract import SandboxDenied, SandboxPlan, build_rootless_podman_plan

_PODMAN = "/usr/bin/podman"
_MAX_INFO_CHARS = 131072


def probe_local_rootless_podman() -> dict[str, Any]:
    """Get host_info from local rootless Podman, not an untrusted request.

    No shell, inherited container endpoint, arbitrary arguments or stdin.
    The private service must still control its account, config, image, file
    lifetime and all subsequent container execution. No host is deployed here.
    """
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
        raise SandboxDenied("private runtime unavailable")
    if os.name != "posix" or not hasattr(os, "geteuid") or os.geteuid() == 0:
        raise SandboxDenied("private runtime unavailable")
    uid = os.geteuid()
    expected_runtime = f"/run/user/{uid}"
    runtime = os.environ.get("XDG_RUNTIME_DIR")
    if runtime is not None and runtime != expected_runtime:
        raise SandboxDenied("private runtime unavailable")
    try:
        home = pwd.getpwuid(uid).pw_dir
        if not isinstance(home, str) or not home.startswith("/") or "\n" in home:
            raise SandboxDenied("private runtime unavailable")
        result = subprocess.run(
            (_PODMAN, "--remote=false", "info", "--format=json"),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            check=False,
            timeout=4,
            text=True,
            encoding="utf-8",
            errors="strict",
            env={
                "PATH": "/usr/bin:/bin",
                "HOME": home,
                "XDG_RUNTIME_DIR": expected_runtime,
                "LC_ALL": "C",
            },
        )
        if result.returncode != 0 or not isinstance(result.stdout, str) or len(result.stdout) > _MAX_INFO_CHARS:
            raise SandboxDenied("private runtime unavailable")
        info = json.loads(result.stdout)
        if not isinstance(info, dict):
            raise SandboxDenied("private runtime unavailable")
        host = info.get("host")
        security = host.get("security") if isinstance(host, dict) else None
        if not isinstance(security, dict) or security.get("rootless") is not True:
            raise SandboxDenied("private runtime unavailable")
        return info
    except (OSError, KeyError, ValueError, UnicodeError, subprocess.TimeoutExpired):
        raise SandboxDenied("private runtime unavailable") from None


def build_verified_local_podman_plan(
    stage_file: Path, *, approved_image: str,
) -> SandboxPlan:
    """Prepare a sandbox plan using an internally obtained local host probe.

    This function NEVER calls 'podman run'. A real private host must separately
    seal the stage against TOCTOU, verify image provenance and enforce cleanup.
    """
    return build_rootless_podman_plan(
        stage_file,
        approved_image=approved_image,
        trusted_host_info=probe_local_rootless_podman(),
    )
