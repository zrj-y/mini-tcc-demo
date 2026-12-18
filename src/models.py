from dataclasses import dataclass
from enum import Enum


class BranchStatus(str, Enum):
    TRYING = "TRYING"
    CONFIRMED = "CONFIRMED"
    CANCELLED = "CANCELLED"


@dataclass(frozen=True)
class OrderRequest:
    xid: str
    user_id: str
    sku: str
    quantity: int
    amount: int


class TccError(Exception):
    """Base error for TCC distributed transaction failures."""


class InsufficientFundsError(TccError):
    """Raised when an account lacks available balance during Try."""


class InsufficientStockError(TccError):
    """Raised when inventory lacks available stock during Try."""


class HangingTransactionError(TccError):
    """Raised when a delayed Try arrives after a branch has already been cancelled."""
