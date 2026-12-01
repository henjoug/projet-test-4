"""Optional single-host replay ledger for the private CANAL-VERIF broker.

Records tenant ID, random nonce and expiration ONLY; never payloads or tokens.
Use only on an owner-controlled host with a local disk and 0700 parent.
A SQLite file is not a distributed replay store or an execution sandbox.
"""
from __future__ import annotations

from contextlib import closing
import os
from pathlib import Path
import sqlite3
import stat


class SQLiteReplayLedger:
    def __init__(self, path: Path, max_entries: int = 10000):
        self.path = Path(path)
        parent = self.path.parent
        if (parent.is_symlink() or not parent.is_dir()
                or parent.stat().st_mode & 0o077
                or parent.stat().st_uid != os.geteuid()):
            raise ValueError("replay ledger directory must be owner-only")
        if not isinstance(max_entries, int) or not 1 <= max_entries <= 100000:
            raise ValueError("invalid replay ledger capacity")
        if self.path.is_symlink():
            raise ValueError("replay ledger must not be a symlink")
        flags = os.O_CREAT | os.O_RDWR
        if hasattr(os, "O_NOFOLLOW"):
            flags |= os.O_NOFOLLOW
        fd = os.open(self.path, flags, 0o600)
        try:
            info = os.fstat(fd)
            if (not stat.S_ISREG(info.st_mode)
                    or info.st_uid != os.geteuid()
                    or info.st_mode & 0o077):
                raise ValueError("replay ledger must be owner-only regular file")
        finally:
            os.close(fd)
        self.max_entries = max_entries
        with closing(sqlite3.connect(self.path, timeout=3)) as db:
            db.execute(
                "CREATE TABLE IF NOT EXISTS used_nonces "
                "(tenant TEXT NOT NULL, nonce TEXT NOT NULL, expires INTEGER NOT NULL, "
                "PRIMARY KEY (tenant, nonce))"
            )
            db.commit()

    def claim(self, tenant: str, nonce: str, expires: int, now: int) -> bool:
        """Consume once atomically across processes using this one local file.

        Fail closed on SQLITE_BUSY/IO errors: callers must not read Drive after
        a failed claim. A later legitimate retry needs a fresh ticket.
        """
        with closing(sqlite3.connect(self.path, timeout=3)) as db:
            db.execute("BEGIN IMMEDIATE")
            db.execute("DELETE FROM used_nonces WHERE expires <= ?", (now,))
            count = db.execute("SELECT COUNT(*) FROM used_nonces").fetchone()[0]
            if count >= self.max_entries:
                db.rollback()
                return False
            inserted = db.execute(
                "INSERT OR IGNORE INTO used_nonces (tenant, nonce, expires) VALUES (?, ?, ?)",
                (tenant, nonce, expires),
            ).rowcount
            if inserted != 1:
                db.rollback()
                return False
            db.commit()
            return True
