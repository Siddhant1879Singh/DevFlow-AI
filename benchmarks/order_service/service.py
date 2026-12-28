"""Order checkout orchestration service."""

from datetime import date

from inventory import Inventory
from models import CartItem, Coupon, OrderSummary
from pricing import calculate_order_summary


def checkout(
    items: list[CartItem],
    inventory: Inventory,
    coupon: Coupon | None = None,
    today: date | None = None,
) -> OrderSummary:
    """Validate pricing, reserve inventory, and return the finalized order summary."""
    # Compute pricing first so invalid coupons fail before mutating inventory
    summary = calculate_order_summary(items, coupon=coupon, today=today)

    if items:
        inventory.reserve(items)

    return summary
