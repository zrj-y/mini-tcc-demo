from src.account_service import AccountService
from src.inventory_service import InventoryService
from src.models import OrderRequest, TccError


class TccCoordinator:
    """Coordinates a two-participant TCC order transaction (Account + Inventory)."""

    def __init__(
        self,
        account_service: AccountService,
        inventory_service: InventoryService,
    ) -> None:
        self.account_service = account_service
        self.inventory_service = inventory_service

    def place_order(self, req: OrderRequest) -> bool:
        account_branch = f"{req.xid}:account"
        inventory_branch = f"{req.xid}:inventory"
        account_tried = False

        try:
            self.account_service.try_freeze(
                req.xid, account_branch, req.user_id, req.amount
            )
            account_tried = True

            self.inventory_service.try_reserve(
                req.xid, inventory_branch, req.sku, req.quantity
            )
        except TccError:
            if account_tried:
                self.account_service.cancel(
                    req.xid, account_branch, req.user_id, req.amount
                )
            return False

        self.account_service.confirm(req.xid, account_branch, req.user_id, req.amount)
        self.inventory_service.confirm(
            req.xid, inventory_branch, req.sku, req.quantity
        )
        return True
