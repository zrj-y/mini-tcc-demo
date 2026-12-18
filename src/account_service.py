import sqlite3

from src.models import BranchStatus, HangingTransactionError, InsufficientFundsError
from src.tx_store import BranchTxStore


class AccountService:
    """TCC participant managing user account balances and frozen funds."""

    def __init__(self, conn: sqlite3.Connection, tx_store: BranchTxStore) -> None:
        self.conn = conn
        self.tx_store = tx_store
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS accounts (
                user_id TEXT PRIMARY KEY,
                balance INTEGER NOT NULL,
                frozen INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        self.conn.commit()

    def create_account(self, user_id: str, balance: int) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO accounts (user_id, balance, frozen) VALUES (?, ?, 0)",
            (user_id, balance),
        )
        self.conn.commit()

    def get_account(self, user_id: str) -> dict[str, int]:
        row = self.conn.execute(
            "SELECT balance, frozen FROM accounts WHERE user_id = ?",
            (user_id,),
        ).fetchone()
        if row is None:
            raise KeyError(f"Account not found: {user_id}")
        return {"balance": row[0], "frozen": row[1]}

    def try_freeze(self, xid: str, branch_id: str, user_id: str, amount: int) -> None:
        status = self.tx_store.get_status(xid, branch_id)
        if status == BranchStatus.CANCELLED:
            raise HangingTransactionError(
                f"Branch {xid}/{branch_id} already cancelled; delayed Try rejected"
            )
        if status is not None:
            # Duplicate Try (or Try after Confirm): idempotent no-op.
            return

        account = self.get_account(user_id)
        if account["balance"] < amount:
            raise InsufficientFundsError(
                f"User {user_id} balance {account['balance']} < {amount}"
            )

        self.conn.execute(
            "UPDATE accounts SET balance = balance - ?, frozen = frozen + ? WHERE user_id = ?",
            (amount, amount, user_id),
        )
        self.tx_store.set_status(xid, branch_id, BranchStatus.TRYING)

    def confirm(self, xid: str, branch_id: str, user_id: str, amount: int) -> None:
        status = self.tx_store.get_status(xid, branch_id)
        if status != BranchStatus.TRYING:
            # Confirmed is idempotent; empty/cancelled Confirm must not mutate funds.
            return

        self.conn.execute(
            "UPDATE accounts SET frozen = frozen - ? WHERE user_id = ?",
            (amount, user_id),
        )
        self.tx_store.set_status(xid, branch_id, BranchStatus.CONFIRMED)

    def cancel(self, xid: str, branch_id: str, user_id: str, amount: int) -> None:
        status = self.tx_store.get_status(xid, branch_id)
        if status == BranchStatus.CANCELLED:
            # Duplicate Cancel: idempotent no-op.
            return
        if status is None:
            # Empty rollback: persist tombstone without touching business state.
            self.tx_store.set_status(xid, branch_id, BranchStatus.CANCELLED)
            return
        if status == BranchStatus.CONFIRMED:
            # Cancel after Confirm must not reverse committed funds.
            return

        self.conn.execute(
            "UPDATE accounts SET frozen = frozen - ?, balance = balance + ? WHERE user_id = ?",
            (amount, amount, user_id),
        )
        self.tx_store.set_status(xid, branch_id, BranchStatus.CANCELLED)
