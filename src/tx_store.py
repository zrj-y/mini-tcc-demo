import sqlite3
from typing import Optional

from src.models import BranchStatus


class BranchTxStore:
    """SQLite-backed TCC branch transaction log store."""

    def __init__(self, conn: sqlite3.Connection) -> None:
        self.conn = conn
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS tcc_branch_log (
                xid TEXT NOT NULL,
                branch_id TEXT NOT NULL,
                status TEXT NOT NULL,
                PRIMARY KEY (xid, branch_id)
            )
            """
        )
        self.conn.commit()

    def get_status(self, xid: str, branch_id: str) -> Optional[BranchStatus]:
        row = self.conn.execute(
            "SELECT status FROM tcc_branch_log WHERE xid = ? AND branch_id = ?",
            (xid, branch_id),
        ).fetchone()
        if row is None:
            return None
        return BranchStatus(row[0])

    def set_status(self, xid: str, branch_id: str, status: BranchStatus) -> None:
        self.conn.execute(
            """
            INSERT INTO tcc_branch_log (xid, branch_id, status)
            VALUES (?, ?, ?)
            ON CONFLICT(xid, branch_id) DO UPDATE SET status = excluded.status
            """,
            (xid, branch_id, status.value),
        )
        self.conn.commit()
