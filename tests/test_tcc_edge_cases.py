import sqlite3
import pytest

from src.account_service import AccountService
from src.inventory_service import InventoryService
from src.models import BranchStatus, HangingTransactionError
from src.tx_store import BranchTxStore


@pytest.fixture
def services():
    conn = sqlite3.connect(":memory:")
    tx_store = BranchTxStore(conn)
    account = AccountService(conn, tx_store)
    inventory = InventoryService(conn, tx_store)

    account.create_account("alice", balance=1000)
    inventory.create_sku("gpu-h100", available=10)
    return account, inventory, tx_store


def test_account_empty_rollback_does_not_inflate_balance(services):
    """Cancel arriving before Try must record CANCELLED tombstone without mutating funds."""
    account, _, tx_store = services

    account.cancel("tx-empty-1", "branch-acc", "alice", 200)

    assert account.get_account("alice") == {"balance": 1000, "frozen": 0}
    assert tx_store.get_status("tx-empty-1", "branch-acc") == BranchStatus.CANCELLED


def test_account_hanging_try_rejected_after_empty_rollback(services):
    """Delayed Try arriving after an empty rollback must raise HangingTransactionError."""
    account, _, tx_store = services

    account.cancel("tx-hang-1", "branch-acc", "alice", 200)

    with pytest.raises(HangingTransactionError):
        account.try_freeze("tx-hang-1", "branch-acc", "alice", 200)

    assert account.get_account("alice") == {"balance": 1000, "frozen": 0}
    assert tx_store.get_status("tx-hang-1", "branch-acc") == BranchStatus.CANCELLED


def test_account_try_confirm_cancel_are_idempotent(services):
    """Duplicate Try, Confirm, and Cancel calls under network retries must be idempotent."""
    account, _, _ = services

    # Duplicate Try + duplicate Confirm
    account.try_freeze("tx-idem-1", "branch-acc", "alice", 200)
    account.try_freeze("tx-idem-1", "branch-acc", "alice", 200)
    assert account.get_account("alice") == {"balance": 800, "frozen": 200}

    account.confirm("tx-idem-1", "branch-acc", "alice", 200)
    account.confirm("tx-idem-1", "branch-acc", "alice", 200)
    assert account.get_account("alice") == {"balance": 800, "frozen": 0}

    # Duplicate Cancel after Try
    account.try_freeze("tx-idem-2", "branch-acc", "alice", 300)
    account.cancel("tx-idem-2", "branch-acc", "alice", 300)
    account.cancel("tx-idem-2", "branch-acc", "alice", 300)
    assert account.get_account("alice") == {"balance": 800, "frozen": 0}


def test_inventory_empty_rollback_and_hanging_protection(services):
    """InventoryService must also handle empty rollback and reject delayed hanging Try."""
    _, inventory, tx_store = services

    inventory.cancel("tx-inv-empty", "branch-inv", "gpu-h100", 3)
    assert inventory.get_sku("gpu-h100") == {"available": 10, "reserved": 0}
    assert tx_store.get_status("tx-inv-empty", "branch-inv") == BranchStatus.CANCELLED

    with pytest.raises(HangingTransactionError):
        inventory.try_reserve("tx-inv-empty", "branch-inv", "gpu-h100", 3)

    assert inventory.get_sku("gpu-h100") == {"available": 10, "reserved": 0}


def test_inventory_try_confirm_cancel_are_idempotent(services):
    """Duplicate Try, Confirm, and Cancel calls on InventoryService must be idempotent."""
    _, inventory, _ = services

    inventory.try_reserve("tx-inv-idem-1", "branch-inv", "gpu-h100", 3)
    inventory.try_reserve("tx-inv-idem-1", "branch-inv", "gpu-h100", 3)
    assert inventory.get_sku("gpu-h100") == {"available": 7, "reserved": 3}

    inventory.confirm("tx-inv-idem-1", "branch-inv", "gpu-h100", 3)
    inventory.confirm("tx-inv-idem-1", "branch-inv", "gpu-h100", 3)
    assert inventory.get_sku("gpu-h100") == {"available": 7, "reserved": 0}

    inventory.try_reserve("tx-inv-idem-2", "branch-inv", "gpu-h100", 2)
    inventory.cancel("tx-inv-idem-2", "branch-inv", "gpu-h100", 2)
    inventory.cancel("tx-inv-idem-2", "branch-inv", "gpu-h100", 2)
    assert inventory.get_sku("gpu-h100") == {"available": 7, "reserved": 0}
