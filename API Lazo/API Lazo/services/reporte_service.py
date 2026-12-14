from collections import defaultdict
from datetime import date, datetime, time, timedelta

from fastapi import HTTPException
from sqlalchemy import desc, func, select
from sqlalchemy.orm import Session

from models.pedido import Order, OrderItem, OrderStatus
from models.reporte import CourierPerformance, DeliveryReport, SalesDay, SalesReport, TopProduct


def day_bounds(date_from: date | None, date_to: date | None) -> tuple[datetime | None, datetime | None]:
    if date_from and date_to and date_from > date_to:
        raise HTTPException(422, "date_from no puede ser mayor que date_to")
    start = datetime.combine(date_from, time.min) if date_from else None
    end = datetime.combine(date_to, time.min) + timedelta(days=1) if date_to else None
    return start, end


def sales_report(db: Session, date_from: date | None, date_to: date | None) -> SalesReport:
    start, end = day_bounds(date_from, date_to)
    conds = [Order.status != OrderStatus.cancelado]
    if start:
        conds.append(Order.created_at >= start)
    if end:
        conds.append(Order.created_at < end)

    count, total = db.execute(
        select(func.count(Order.id), func.coalesce(func.sum(Order.total), 0)).where(*conds)
    ).one()
    total = float(total or 0)

    day_col = func.date(Order.created_at)
    by_day = [
        SalesDay(day=str(d), orders=n, total=float(t or 0))
        for d, n, t in db.execute(
            select(day_col, func.count(Order.id), func.sum(Order.total))
            .where(*conds).group_by(day_col).order_by(day_col)
        )
    ]
    units = func.sum(OrderItem.quantity)
    revenue = func.sum(OrderItem.quantity * OrderItem.unit_price)
    top = [
        TopProduct(product_id=pid, product_name=name, units=int(u), revenue=float(r or 0))
        for pid, name, u, r in db.execute(
            select(OrderItem.product_id, OrderItem.product_name, units, revenue)
            .join(Order, Order.id == OrderItem.order_id)
            .where(*conds)
            .group_by(OrderItem.product_id, OrderItem.product_name)
            .order_by(desc(units)).limit(10)
        )
    ]
    return SalesReport(
        orders=count, total_sales=total,
        average_ticket=round(total / count, 2) if count else 0.0,
        by_day=by_day, top_products=top,
    )


def delivery_report(db: Session, date_from: date | None, date_to: date | None) -> DeliveryReport:
    start, end = day_bounds(date_from, date_to)
    conds = [Order.status == OrderStatus.entregado, Order.started_at.is_not(None), Order.delivered_at.is_not(None)]
    if start:
        conds.append(Order.delivered_at >= start)
    if end:
        conds.append(Order.delivered_at < end)
    orders = db.scalars(select(Order).where(*conds)).all()

    per: dict[int, list[float]] = defaultdict(list)
    names: dict[int, str] = {}
    for o in orders:
        if o.courier_id:
            per[o.courier_id].append((o.delivered_at - o.started_at).total_seconds() / 60)
            names[o.courier_id] = o.courier.full_name
    all_minutes = [m for v in per.values() for m in v]
    by_courier = [
        CourierPerformance(
            courier_id=cid, courier_name=names[cid], deliveries=len(v),
            avg_delivery_minutes=round(sum(v) / len(v), 1),
            fastest_minutes=round(min(v), 1), slowest_minutes=round(max(v), 1),
        )
        for cid, v in sorted(per.items(), key=lambda kv: -len(kv[1]))
    ]
    return DeliveryReport(
        total_deliveries=len(all_minutes),
        avg_delivery_minutes=round(sum(all_minutes) / len(all_minutes), 1) if all_minutes else None,
        by_courier=by_courier,
    )
