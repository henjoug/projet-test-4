"""Conservative recovery of CANAL-VERIF's *marked* temporary intake stages.

PRIVATE HOST ONLY. Call at exclusive service startup, with all other workers
stopped. It never scans Drive or runs a consumer workload. It is not a
container sandbox, distributed lock, or guarantee of crash-proof deletion.
Unmarked/ambiguous directories are refused, not removed.
"""
from __future__ import annotations

import os
from pathlib import Path
import stat
import time

PREFIX = "canal-private-"
MARKER = ".canal-staging-v1"
_STAMP = b"canal-private-stage-v1\n"


class RecoveryDenied(RuntimeError):
    """Generic refusal; no file contents or credentials in error messages."""


def write_stage_marker(directory: Path) -> None:
    """Write a content-free marker inside a TemporaryDirectory owned by broker."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_EXCL
    if hasattr(os, "O_NOFOLLOW"):
        flags |= os.O_NOFOLLOW
    fd = os.open(Path(directory) / MARKER, flags, 0o600)
    with os.fdopen(fd, "wb") as stream:
        stream.write(_STAMP)


def _mode_safe(st, *, directory: bool) -> bool:
    correct_type = stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)
    return (correct_type and st.st_uid == os.geteuid()
            and (st.st_mode & 0o077) == 0
            and (directory or st.st_nlink == 1))


def _inspect(root_fd: int, name: str, now: float, min_age_seconds: int) -> bool:
    """Return whether a stage is old enough; reject any ambiguous structure."""
    try:
        before = os.stat(name, dir_fd=root_fd, follow_symlinks=False)
        if not _mode_safe(before, directory=True):
            raise RecoveryDenied("unsafe stage directory")
        flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
        stage_fd = os.open(name, flags, dir_fd=root_fd)
        try:
            after = os.fstat(stage_fd)
            if (before.st_dev, before.st_ino) != (after.st_dev, after.st_ino):
                raise RecoveryDenied("stage changed while inspecting")
            children = set(os.listdir(stage_fd))
            if MARKER not in children or not children <= {MARKER, "payload.bin"}:
                raise RecoveryDenied("unrecognized stage content")
            marker_fd = os.open(MARKER, os.O_RDONLY | os.O_NOFOLLOW, dir_fd=stage_fd)
            try:
                stamp_stat = os.fstat(marker_fd)
                if not _mode_safe(stamp_stat, directory=False):
                    raise RecoveryDenied("unsafe stage marker")
                if os.read(marker_fd, len(_STAMP) + 1) != _STAMP:
                    raise RecoveryDenied("invalid stage marker")
            finally:
                os.close(marker_fd)
            if "payload.bin" in children:
                payload_stat = os.stat("payload.bin", dir_fd=stage_fd, follow_symlinks=False)
                if (not _mode_safe(payload_stat, directory=False)
                        or payload_stat.st_size > 8 * 1024 * 1024):
                    raise RecoveryDenied("unsafe stage payload")
            return now - stamp_stat.st_mtime >= min_age_seconds
        finally:
            os.close(stage_fd)
    except (OSError, ValueError) as exc:
        raise RecoveryDenied("cannot safely inspect private stage") from None


def recover_abandoned_stages(
    private_root: Path, *, confirm_exclusive_startup: bool = False,
    min_age_seconds: int = 3600, max_candidates: int = 128,
    clock=time.time,
) -> int:
    """Purge only recognized old stages after host asserts exclusive startup.

    No active instance may hold a stage. The conservative age check reduces
    accidental cleanup; it cannot prove exclusivity. No cleanup on GitHub.
    """
    if os.getenv("GITHUB_ACTIONS", "").lower() == "true":
        raise RecoveryDenied("stage recovery forbidden on GitHub Actions")
    if not confirm_exclusive_startup:
        raise RecoveryDenied("exclusive startup confirmation required")
    if os.name != "posix" or not hasattr(os, "O_NOFOLLOW"):
        raise RecoveryDenied("unsupported host filesystem")
    if (type(min_age_seconds) is not int or not 60 <= min_age_seconds <= 604800
            or type(max_candidates) is not int or not 1 <= max_candidates <= 1024):
        raise ValueError("invalid recovery bounds")
    flags = os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW
    try:
        root_fd = os.open(Path(private_root), flags)
        try:
            if not _mode_safe(os.fstat(root_fd), directory=True):
                raise RecoveryDenied("private root must be owner-only")
            names = sorted(name for name in os.listdir(root_fd) if name.startswith(PREFIX))
            if len(names) > max_candidates:
                raise RecoveryDenied("too many stage candidates")
            now = clock()
            # Inspect all candidates before deleting any, refusing ambiguous names.
            eligible = [name for name in names if _inspect(root_fd, name, now, min_age_seconds)]
            for name in eligible:
                if not _inspect(root_fd, name, clock(), min_age_seconds):
                    raise RecoveryDenied("stage changed during recovery")
                stage_fd = os.open(name, flags, dir_fd=root_fd)
                try:
                    children = set(os.listdir(stage_fd))
                    if not children <= {MARKER, "payload.bin"} or MARKER not in children:
                        raise RecoveryDenied("stage changed during recovery")
                    if "payload.bin" in children:
                        os.unlink("payload.bin", dir_fd=stage_fd)
                    os.unlink(MARKER, dir_fd=stage_fd)
                    os.rmdir(name, dir_fd=root_fd)
                finally:
                    os.close(stage_fd)
            return len(eligible)
        finally:
            os.close(root_fd)
    except OSError:
        raise RecoveryDenied("private recovery filesystem unavailable") from None
