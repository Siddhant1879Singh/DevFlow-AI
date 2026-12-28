"""Pytest suite for the medium-level order service benchmark."""

from datetime import date

import pytest

from discounts import InvalidCouponError, calculate_discount
from inventory import Inventory, OutOfStockError
from models import CartItem, Coupon, Product
from pricing import STANDARD_SHIPPING_COST, calculate_order_summary
from service import checkout

KEYBOARD = Product(sku="KB-001", name="Mechanical Keyboard", unit_price=80.0, tax_rate=0.10)
MOUSE = Product(sku="MS-002", name="Wireless Mouse", unit_price=30.0, tax_rate=0.10)
CABLE = Product(sku="CB-003", name="USB-C Cable", unit_price=15.0, tax_rate=0.05)


def test_empty_cart_summary():
    summary = calculate_order_summary([])
    assert summary.total == 0.0
    assert summary.shipping == 0.0


def test_basic_checkout_deducts_inventory():
    inv = Inventory({"KB-001": 5, "MS-002": 5})
    items = [CartItem(KEYBOARD, 1), CartItem(MOUSE, 1)]
    summary = checkout(items, inv)

    assert summary.subtotal == 110.0
    assert summary.shipping == 0.0
    assert summary.tax == 11.0
    assert summary.total == 121.0
    assert inv.available("KB-001") == 4
    assert inv.available("MS-002") == 4


def test_exact_remaining_stock_can_be_purchased():
    """Buying the exact remaining quantity must succeed and leave 0 in stock."""
    inv = Inventory({"KB-001": 2})
    items = [CartItem(KEYBOARD, 2)]
    summary = checkout(items, inv)

    assert summary.subtotal == 160.0
    assert inv.available("KB-001") == 0


def test_duplicate_sku_items_aggregated_in_inventory_check():
    inv = Inventory({"CB-003": 3})
    items = [CartItem(CABLE, 2), CartItem(CABLE, 2)]
    with pytest.raises(OutOfStockError):
        inv.reserve(items)
    assert inv.available("CB-003") == 3


def test_percent_coupon_respects_max_discount_cap():
    coupon = Coupon(code="BIG50", discount_type="percent", value=50.0, max_discount=25.0)
    discount = calculate_discount(100.0, coupon)
    assert discount == 25.0


def test_fixed_coupon_cannot_exceed_subtotal():
    coupon = Coupon(code="FLAT50", discount_type="fixed", value=50.0)
    discount = calculate_discount(30.0, coupon)
    assert discount == 30.0


def test_expired_coupon_raises():
    coupon = Coupon(code="OLD10", discount_type="percent", value=10.0, expires_at=date(2025, 1, 1))
    with pytest.raises(InvalidCouponError):
        calculate_discount(50.0, coupon, today=date(2025, 1, 2))


def test_free_shipping_checked_after_discount():
    """Subtotal is $110 (>= $100), but after $20 discount it's $90 (< $100) so shipping applies."""
    coupon = Coupon(code="SAVE20", discount_type="fixed", value=20.0)
    items = [CartItem(KEYBOARD, 1), CartItem(MOUSE, 1)]
    summary = calculate_order_summary(items, coupon=coupon)

    assert summary.subtotal == 110.0
    assert summary.discount == 20.0
    assert summary.taxable_amount == 90.0
    assert summary.shipping == STANDARD_SHIPPING_COST
    assert summary.tax == 9.0
    assert summary.total == round(90.0 + 9.0 + STANDARD_SHIPPING_COST, 2)


def test_invalid_coupon_does_not_mutate_inventory():
    inv = Inventory({"KB-001": 5})
    coupon = Coupon(code="MIN200", discount_type="fixed", value=20.0, min_subtotal=200.0)
    with pytest.raises(InvalidCouponError):
        checkout([CartItem(KEYBOARD, 1)], inv, coupon=coupon)
    assert inv.available("KB-001") == 5
