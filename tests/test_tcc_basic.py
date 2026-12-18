import sqlite3
import pytest

from src.account_service import AccountService
from src.coordinator import TccCoordinator
from src.inventory_service import InventoryService
from src.models import BranchStatus, OrderRequest
from src.tx_store import BranchTxStore


@pytest.fixture
def env():
    conn = sqlite3.connect(":memory:")
    tx_store = BranchTxStore(conn)
    account = AccountService(conn, tx_store)
    inventory = InventoryService(conn, tx_store)
    coordinator = TccCoordinator(account, inventory)

    account.create_account("alice", balance=1000)
    inventory.create_sku("macbook-pro", available=5)
    return coordinator, account, inventory, tx_store


def test_place_order_commits_both_participants(env):
    coordinator, account, inventory, tx_store = env
    req = OrderRequest(
        xid="tx-1001",
        user_id="alice",
        sku="macbook-pro",
        quantity=2,
        amount=400,
    )

    assert coordinator.place_order(req) is True
    assert account.get_account("alice") == {"balance": 600, "frozen": 0}
    assert inventory.get_sku("macbook-pro") == {"available": 3, "reserved": 0}
    assert tx_store.get_status("tx-1001", "tx-1001:account") == BranchStatus.CONFIRMED
    assert tx_store.get_status("tx-1001", "tx-1001:inventory") == BranchStatus.CONFIRMED


def test_place_order_rolls_back_account_when_stock_insufficient(env):
    coordinator, account, inventory, tx_store = env
    req = OrderRequest(
        xid="tx-1002",
        user_id="alice",
        sku="macbook-pro",
        quantity=10,
        amount=400,
    )

    assert coordinator.place_order(req) is False
    assert account.get_account("alice") == {"balance": 1000, "frozen": 0}
    assert inventory.get_sku("macbook-pro") == {"available": 5, "reserved": 0}
    assert tx_store.get_status("tx-1002", "tx-1002:account") == BranchStatus.CANCELLED


def test_place_order_fails_fast_when_balance_insufficient(env):
    coordinator, account, inventory, _ = env
    req = OrderRequest(
        xid="tx-1003",
        user_id="alice",
        sku="macbook-pro",
        quantity=1,
        amount=2000,
    )

    assert coordinator.place_order(req) is False
    assert account.get_account("alice") == {"balance": 1000, "frozen": 0}
    assert inventory.get_sku("macbook-pro") == {"available": 5, "reserved": 0}
