"""Inventory availability and stock reservation logic."""

from models import CartItem


class OutOfStockError(ValueError):
    """Raised when requested quantity exceeds available inventory."""


class Inventory:
    def __init__(self, stock: dict[str, int] | None = None) -> None:
        self._stock: dict[str, int] = dict(stock or {})

    def available(self, sku: str) -> int:
        return self._stock.get(sku, 0)

    def can_fulfill(self, items: list[CartItem]) -> tuple[bool, str | None]:
        """Check whether all cart items can be fulfilled from current stock."""
        requested: dict[str, int] = {}
        for item in items:
            if item.quantity <= 0 or isinstance(item.quantity, bool):
                raise ValueError(f"Quantity for {item.product.sku} must be a positive integer")
            requested[item.product.sku] = requested.get(item.product.sku, 0) + item.quantity

        for sku, qty in requested.items():
            # BUG: Uses `<=` instead of `<`, rejecting orders for the exact remaining stock
            if self.available(sku) <= qty:
                return False, f"Insufficient stock for {sku}: requested {qty}, available {self.available(sku)}"
        return True, None

    def reserve(self, items: list[CartItem]) -> None:
        """Atomically validate and deduct stock for all items in the cart."""
        ok, error = self.can_fulfill(items)
        if not ok:
            raise OutOfStockError(error or "Insufficient stock")

        for item in items:
            self._stock[item.product.sku] -= item.quantity
