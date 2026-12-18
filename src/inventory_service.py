import sqlite3

from src.models import BranchStatus, HangingTransactionError, InsufficientStockError
from src.tx_store import BranchTxStore


class InventoryService:
    """TCC participant managing SKU available and reserved stock."""

    def __init__(self, conn: sqlite3.Connection, tx_store: BranchTxStore) -> None:
        self.conn = conn
        self.tx_store = tx_store
        self._init_schema()

    def _init_schema(self) -> None:
        self.conn.execute(
            """
            CREATE TABLE IF NOT EXISTS inventory (
                sku TEXT PRIMARY KEY,
                available INTEGER NOT NULL,
                reserved INTEGER NOT NULL DEFAULT 0
            )
            """
        )
        self.conn.commit()

    def create_sku(self, sku: str, available: int) -> None:
        self.conn.execute(
            "INSERT OR REPLACE INTO inventory (sku, available, reserved) VALUES (?, ?, 0)",
            (sku, available),
        )
        self.conn.commit()

    def get_sku(self, sku: str) -> dict[str, int]:
        row = self.conn.execute(
            "SELECT available, reserved FROM inventory WHERE sku = ?",
            (sku,),
        ).fetchone()
        if row is None:
            raise KeyError(f"SKU not found: {sku}")
        return {"available": row[0], "reserved": row[1]}

    def try_reserve(self, xid: str, branch_id: str, sku: str, quantity: int) -> None:
        status = self.tx_store.get_status(xid, branch_id)
        if status == BranchStatus.CANCELLED:
            raise HangingTransactionError(
                f"Branch {xid}/{branch_id} already cancelled; delayed Try rejected"
            )
        if status is not None:
            # Duplicate Try (or Try after Confirm): idempotent no-op.
            return

        item = self.get_sku(sku)
        if item["available"] < quantity:
            raise InsufficientStockError(
                f"SKU {sku} available {item['available']} < {quantity}"
            )

        self.conn.execute(
            "UPDATE inventory SET available = available - ?, reserved = reserved + ? WHERE sku = ?",
            (quantity, quantity, sku),
        )
        self.tx_store.set_status(xid, branch_id, BranchStatus.TRYING)

    def confirm(self, xid: str, branch_id: str, sku: str, quantity: int) -> None:
        status = self.tx_store.get_status(xid, branch_id)
        if status != BranchStatus.TRYING:
            # Confirmed is idempotent; empty/cancelled Confirm must not mutate stock.
            return

        self.conn.execute(
            "UPDATE inventory SET reserved = reserved - ? WHERE sku = ?",
            (quantity, sku),
        )
        self.tx_store.set_status(xid, branch_id, BranchStatus.CONFIRMED)

    def cancel(self, xid: str, branch_id: str, sku: str, quantity: int) -> None:
        status = self.tx_store.get_status(xid, branch_id)
        if status == BranchStatus.CANCELLED:
            # Duplicate Cancel: idempotent no-op.
            return
        if status is None:
            # Empty rollback: persist tombstone without touching business state.
            self.tx_store.set_status(xid, branch_id, BranchStatus.CANCELLED)
            return
        if status == BranchStatus.CONFIRMED:
            # Cancel after Confirm must not reverse committed stock.
            return

        self.conn.execute(
            "UPDATE inventory SET reserved = reserved - ?, available = available + ? WHERE sku = ?",
            (quantity, quantity, sku),
        )
        self.tx_store.set_status(xid, branch_id, BranchStatus.CANCELLED)
