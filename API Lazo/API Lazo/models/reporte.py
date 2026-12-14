from pydantic import BaseModel

from lib.tipos import ORM


class SalesDay(BaseModel):
    day: str
    orders: int
    total: float


class TopProduct(BaseModel):
    product_id: int
    product_name: str
    units: int
    revenue: float


class SalesReport(BaseModel):
    orders: int
    total_sales: float
    average_ticket: float
    by_day: list[SalesDay]
    top_products: list[TopProduct]


class CourierPerformance(BaseModel):
    courier_id: int
    courier_name: str
    deliveries: int
    avg_delivery_minutes: float | None
    fastest_minutes: float | None
    slowest_minutes: float | None


class DeliveryReport(BaseModel):
    total_deliveries: int
    avg_delivery_minutes: float | None
    by_courier: list[CourierPerformance]


class InventoryItem(ORM):
    id: int
    name: str
    stock: int
    is_active: bool
    category_id: int
