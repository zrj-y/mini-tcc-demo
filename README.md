# mini-tcc-demo

A lightweight, zero-dependency Python implementation of the **TCC (Try-Confirm-Cancel)** distributed transaction pattern backed by SQLite (`:memory:`).

## Architecture

- **`src/tx_store.py`**: SQLite branch transaction log (`tcc_branch_log`) tracking `(xid, branch_id, status)`.
- **`src/account_service.py`**: Account participant managing `balance` and `frozen` funds.
- **`src/inventory_service.py`**: Inventory participant managing `available` and `reserved` stock.
- **`src/coordinator.py`**: Two-participant TCC coordinator orchestrating order placement across Account and Inventory.

## Running Tests

Requires Python 3.10+ and `pytest` (no third-party runtime dependencies):

```bash
pytest
```
