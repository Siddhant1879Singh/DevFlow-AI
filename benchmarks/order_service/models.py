"""Domain models for the order pricing and inventory benchmark service."""

from dataclasses import dataclass, field
from datetime import date


@dataclass
class Product:
    sku: str
    name: str
    unit_price: float
    tax_rate: float = 0.08  # 8% default sales tax


@dataclass
class CartItem:
    product: Product
    quantity: int


@dataclass
class Coupon:
    code: str
    discount_type: str  # "percent" or "fixed"
    value: float
    expires_at: date | None = None
    min_subtotal: float = 0.0
    max_discount: float | None = None


@dataclass
class OrderSummary:
    subtotal: float
    discount: float
    taxable_amount: float
    tax: float
    shipping: float
    total: float
    applied_coupon: str | None = None
    warnings: list[str] = field(default_factory=list)
