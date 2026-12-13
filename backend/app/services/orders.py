"""Orders: work out totals, link a sale to the post, link or message it came from."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import Contact, InboxItem, Order, OrderItem, Product, TrackedLink, utcnow


def next_number(db: Session, workspace_id: int) -> str:
    n = (db.scalar(select(func.count(Order.id)).where(Order.workspace_id == workspace_id)) or 0) + 1
    while True:
        number = f"SH-{n:05d}"
        if not db.scalar(select(Order.id).where(Order.workspace_id == workspace_id, Order.number == number)):
            return number
        n += 1


def apply_items(db: Session, order: Order, items: list[dict]) -> None:
    order.items.clear()
    subtotal = 0.0
    for it in items:
        product = db.get(Product, it.get("product_id")) if it.get("product_id") else None
        if product and product.workspace_id != order.workspace_id:
            product = None
        qty = max(1, int(it.get("quantity") or 1))
        price = float(it["unit_price"]) if it.get("unit_price") is not None else (product.price if product else 0.0)
        name = it.get("name") or (product.name if product else "Item")
        order.items.append(OrderItem(product_id=product.id if product else None, name=name, quantity=qty,
                                     unit_price=price))
        subtotal += qty * price
    order.subtotal = round(subtotal, 2)
    order.total = round(max(0.0, subtotal - (order.discount or 0) + (order.shipping or 0)), 2)


def fill_source(db: Session, order: Order) -> None:
    """Fill in where the sale came from using the link or the inbox message it points at."""
    if order.source_link_id:
        link = db.get(TrackedLink, order.source_link_id)
        if link and link.workspace_id == order.workspace_id:
            order.source_post_id = order.source_post_id or link.post_id
            order.source_provider = order.source_provider or link.utm_source
    if order.source_inbox_item_id:
        item = db.get(InboxItem, order.source_inbox_item_id)
        if item and item.workspace_id == order.workspace_id:
            order.source_account_id = order.source_account_id or item.account_id
            order.source_provider = order.source_provider or item.account.provider
            order.contact_id = order.contact_id or item.contact_id
            order.customer_name = order.customer_name or item.author_name
            if item.target_id and not order.source_post_id:
                from ..models import PostTarget
                t = db.get(PostTarget, item.target_id)
                order.source_post_id = t.post_id if t else None


def set_status(db: Session, order: Order, status: str) -> None:
    order.status = status
    if status in ("paid", "shipped", "delivered") and not order.paid_at:
        order.paid_at = utcnow()
        for it in order.items:
            if it.product_id:
                p = db.get(Product, it.product_id)
                if p and p.stock is not None:
                    p.stock = max(0, p.stock - it.quantity)
        if order.contact_id:
            c = db.get(Contact, order.contact_id)
            if c and c.stage == "lead":
                c.stage = "customer"
