"""Coupon validation and discount calculation."""

from datetime import date

from models import Coupon


class InvalidCouponError(ValueError):
    """Raised when a coupon cannot be applied to an order."""


def calculate_discount(
    subtotal: float,
    coupon: Coupon | None,
    today: date | None = None,
) -> float:
    """Validate a coupon and return the monetary discount to subtract from subtotal."""
    if coupon is None:
        return 0.0

    current_date = today or date.today()
    if coupon.expires_at is not None and current_date > coupon.expires_at:
        raise InvalidCouponError(f"Coupon '{coupon.code}' expired on {coupon.expires_at.isoformat()}")

    if subtotal < coupon.min_subtotal:
        raise InvalidCouponError(
            f"Coupon '{coupon.code}' requires minimum subtotal of {coupon.min_subtotal:.2f}"
        )

    if coupon.discount_type == "percent":
        discount = subtotal * (coupon.value / 100.0)
        # BUG: Ignores coupon.max_discount cap when specified
        return round(discount, 2)

    if coupon.discount_type == "fixed":
        # BUG: Does not clamp fixed discount to subtotal, allowing negative totals
        return round(coupon.value, 2)

    raise InvalidCouponError(f"Unsupported discount type: {coupon.discount_type}")
