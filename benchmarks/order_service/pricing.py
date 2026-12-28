"""Cart subtotal, tax, and shipping calculation."""

from datetime import date

from discounts import calculate_discount
from models import CartItem, Coupon, OrderSummary

FREE_SHIPPING_THRESHOLD = 100.0
STANDARD_SHIPPING_COST = 9.99


def calculate_order_summary(
    items: list[CartItem],
    coupon: Coupon | None = None,
    today: date | None = None,
) -> OrderSummary:
    """Compute a complete pricing breakdown for a cart."""
    if not items:
        return OrderSummary(
            subtotal=0.0,
            discount=0.0,
            taxable_amount=0.0,
            tax=0.0,
            shipping=0.0,
            total=0.0,
        )

    subtotal = round(sum(item.product.unit_price * item.quantity for item in items), 2)
    discount = calculate_discount(subtotal, coupon, today=today)
    taxable_amount = round(subtotal - discount, 2)

    # Distribute discount proportionally across items for per-item tax calculation
    discount_ratio = discount / subtotal if subtotal > 0 else 0.0
    tax = round(
        sum(
            item.product.unit_price * item.quantity * (1.0 - discount_ratio) * item.product.tax_rate
            for item in items
        ),
        2,
    )

    # BUG: Checks free-shipping threshold against subtotal instead of post-discount taxable_amount
    shipping = 0.0 if subtotal >= FREE_SHIPPING_THRESHOLD else STANDARD_SHIPPING_COST
    total = round(taxable_amount + tax + shipping, 2)

    return OrderSummary(
        subtotal=subtotal,
        discount=discount,
        taxable_amount=taxable_amount,
        tax=tax,
        shipping=shipping,
        total=total,
        applied_coupon=coupon.code if coupon is not None else None,
    )
