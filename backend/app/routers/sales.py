import csv
import io

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from sqlalchemy import func, or_, select

from ..deps import WorkspaceContext, editor, get_ws
from ..models import Contact, InboxItem, LinkClick, Order, Product, TrackedLink
from ..schemas import (
    ContactIn,
    ContactOut,
    LinkIn,
    LinkOut,
    OrderIn,
    OrderOut,
    ProductIn,
    ProductOut,
    StatusIn,
)
from ..services import links as link_service
from ..services import orders as order_service
from ..services.activity import log

router = APIRouter(prefix="/api", tags=["sales"])


def _own(ctx: WorkspaceContext, model, oid: int, what: str):
    row = ctx.db.get(model, oid)
    if not row or row.workspace_id != ctx.id:
        raise HTTPException(404, f"{what} not found")
    return row


def _csv(rows: list[dict], name: str) -> StreamingResponse:
    buf = io.StringIO()
    if rows:
        w = csv.DictWriter(buf, fieldnames=list(rows[0]))
        w.writeheader()
        w.writerows(rows)
    return StreamingResponse(iter([buf.getvalue()]), media_type="text/csv",
                             headers={"Content-Disposition": f'attachment; filename="{name}"'})


# ------------------------------------------------------------------ products
@router.get("/products", response_model=list[ProductOut])
def list_products(ctx: WorkspaceContext = Depends(get_ws)):
    return ctx.db.scalars(select(Product).where(Product.workspace_id == ctx.id).order_by(Product.name)).all()


@router.post("/products", response_model=ProductOut)
def create_product(data: ProductIn, ctx: WorkspaceContext = Depends(editor)):
    p = Product(workspace_id=ctx.id, **data.model_dump())
    ctx.db.add(p)
    ctx.db.commit()
    return p


@router.put("/products/{pid}", response_model=ProductOut)
def update_product(pid: int, data: ProductIn, ctx: WorkspaceContext = Depends(editor)):
    p = _own(ctx, Product, pid, "Product")
    for k, v in data.model_dump().items():
        setattr(p, k, v)
    ctx.db.commit()
    return p


@router.delete("/products/{pid}")
def delete_product(pid: int, ctx: WorkspaceContext = Depends(editor)):
    ctx.db.delete(_own(ctx, Product, pid, "Product"))
    ctx.db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ contacts
@router.get("/contacts", response_model=list[ContactOut])
def list_contacts(q: str | None = None, stage: str | None = None, limit: int = 200, offset: int = 0,
                  ctx: WorkspaceContext = Depends(get_ws)):
    stmt = select(Contact).where(Contact.workspace_id == ctx.id)
    if q:
        stmt = stmt.where(or_(Contact.name.ilike(f"%{q}%"), Contact.handle.ilike(f"%{q}%"),
                              Contact.phone.ilike(f"%{q}%"), Contact.email.ilike(f"%{q}%")))
    if stage:
        stmt = stmt.where(Contact.stage == stage)
    return ctx.db.scalars(stmt.order_by(Contact.last_seen_at.desc().nulls_last(), Contact.id.desc())
                          .offset(offset).limit(min(limit, 1000))).all()


@router.post("/contacts", response_model=ContactOut)
def create_contact(data: ContactIn, ctx: WorkspaceContext = Depends(editor)):
    c = Contact(workspace_id=ctx.id, **data.model_dump())
    ctx.db.add(c)
    ctx.db.commit()
    return c


@router.get("/contacts/export.csv")
def export_contacts(ctx: WorkspaceContext = Depends(get_ws)):
    rows = [{"name": c.name, "handle": c.handle, "platform": c.provider, "phone": c.phone, "email": c.email,
             "stage": c.stage, "tags": "|".join(c.tags or []), "notes": c.notes,
             "last_seen": c.last_seen_at.isoformat() if c.last_seen_at else ""}
            for c in ctx.db.scalars(select(Contact).where(Contact.workspace_id == ctx.id))]
    return _csv(rows, "contacts.csv")


@router.get("/contacts/{cid}")
def contact_detail(cid: int, ctx: WorkspaceContext = Depends(get_ws)):
    c = _own(ctx, Contact, cid, "Contact")
    msgs = ctx.db.scalars(select(InboxItem).where(InboxItem.contact_id == c.id)
                          .order_by(InboxItem.received_at.desc()).limit(50)).all()
    orders = ctx.db.scalars(select(Order).where(Order.contact_id == c.id).order_by(Order.id.desc())).all()
    return {"contact": ContactOut.model_validate(c),
            "messages": [{"id": m.id, "kind": m.kind, "text": m.text, "received_at": m.received_at,
                          "status": m.status} for m in msgs],
            "orders": [OrderOut.model_validate(o) for o in orders],
            "lifetime_value": round(sum(o.total for o in orders if o.status in ("paid", "shipped", "delivered")), 2)}


@router.put("/contacts/{cid}", response_model=ContactOut)
def update_contact(cid: int, data: ContactIn, ctx: WorkspaceContext = Depends(editor)):
    c = _own(ctx, Contact, cid, "Contact")
    for k, v in data.model_dump().items():
        setattr(c, k, v)
    ctx.db.commit()
    return c


@router.delete("/contacts/{cid}")
def delete_contact(cid: int, ctx: WorkspaceContext = Depends(editor)):
    ctx.db.delete(_own(ctx, Contact, cid, "Contact"))
    ctx.db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ orders
@router.get("/orders", response_model=list[OrderOut])
def list_orders(status: str | None = None, q: str | None = None, limit: int = 200, offset: int = 0,
                ctx: WorkspaceContext = Depends(get_ws)):
    stmt = select(Order).where(Order.workspace_id == ctx.id)
    if status:
        stmt = stmt.where(Order.status.in_(status.split(",")))
    if q:
        stmt = stmt.where(or_(Order.number.ilike(f"%{q}%"), Order.customer_name.ilike(f"%{q}%"),
                              Order.customer_phone.ilike(f"%{q}%")))
    return ctx.db.scalars(stmt.order_by(Order.id.desc()).offset(offset).limit(min(limit, 1000))).all()


def _fill(ctx: WorkspaceContext, order: Order, data: OrderIn) -> None:
    values = data.model_dump(exclude={"items", "status"})
    if values.get("currency") is None:
        values["currency"] = order.currency or ctx.workspace.currency
    for k in ("contact_id",):
        if values.get(k):
            _own(ctx, Contact, values[k], "Contact")
    for k, v in values.items():
        setattr(order, k, v)
    order_service.apply_items(ctx.db, order, [i.model_dump() for i in data.items])
    order_service.fill_source(ctx.db, order)


@router.post("/orders", response_model=OrderOut)
def create_order(data: OrderIn, ctx: WorkspaceContext = Depends(editor)):
    order = Order(workspace_id=ctx.id, number=order_service.next_number(ctx.db, ctx.id))
    ctx.db.add(order)
    _fill(ctx, order, data)
    order_service.set_status(ctx.db, order, data.status)
    log(ctx.db, ctx.id, ctx.user.id, "order.create", f"{order.number} {order.total}")
    ctx.db.commit()
    return order


@router.get("/orders/export.csv")
def export_orders(ctx: WorkspaceContext = Depends(get_ws)):
    rows = [{"number": o.number, "date": o.created_at.isoformat(), "customer": o.customer_name,
             "phone": o.customer_phone, "status": o.status, "total": o.total, "currency": o.currency,
             "source": o.source_provider, "items": "; ".join(f"{i.quantity} x {i.name}" for i in o.items),
             "payment_ref": o.payment_ref}
            for o in ctx.db.scalars(select(Order).where(Order.workspace_id == ctx.id).order_by(Order.id))]
    return _csv(rows, "orders.csv")


@router.get("/orders/{oid}", response_model=OrderOut)
def get_order(oid: int, ctx: WorkspaceContext = Depends(get_ws)):
    return _own(ctx, Order, oid, "Order")


@router.put("/orders/{oid}", response_model=OrderOut)
def update_order(oid: int, data: OrderIn, ctx: WorkspaceContext = Depends(editor)):
    order = _own(ctx, Order, oid, "Order")
    _fill(ctx, order, data)
    order_service.set_status(ctx.db, order, data.status)
    ctx.db.commit()
    return order


@router.post("/orders/{oid}/status", response_model=OrderOut)
def order_status(oid: int, data: StatusIn, ctx: WorkspaceContext = Depends(editor)):
    order = _own(ctx, Order, oid, "Order")
    order_service.set_status(ctx.db, order, data.status)
    log(ctx.db, ctx.id, ctx.user.id, "order.status", f"{order.number}: {data.status}")
    ctx.db.commit()
    return order


@router.delete("/orders/{oid}")
def delete_order(oid: int, ctx: WorkspaceContext = Depends(editor)):
    ctx.db.delete(_own(ctx, Order, oid, "Order"))
    ctx.db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ links
def _link_out(link: TrackedLink) -> LinkOut:
    out = LinkOut.model_validate(link)
    out.short_url = link_service.short_url(link)
    return out


@router.get("/links", response_model=list[LinkOut])
def list_links(ctx: WorkspaceContext = Depends(get_ws)):
    return [_link_out(lk) for lk in ctx.db.scalars(select(TrackedLink).where(TrackedLink.workspace_id == ctx.id)
                                                   .order_by(TrackedLink.id.desc()))]


@router.post("/links", response_model=LinkOut)
def create_link(data: LinkIn, ctx: WorkspaceContext = Depends(editor)):
    try:
        link = link_service.create_link(ctx.db, ctx.id, data.destination, title=data.title, post_id=data.post_id,
                                        product_id=data.product_id, utm_source=data.utm_source,
                                        utm_medium=data.utm_medium, utm_campaign=data.utm_campaign, slug=data.slug)
    except ValueError as exc:
        raise HTTPException(400, str(exc))
    ctx.db.commit()
    return _link_out(link)


@router.get("/links/{lid}/clicks")
def link_clicks(lid: int, ctx: WorkspaceContext = Depends(get_ws)):
    link = _own(ctx, TrackedLink, lid, "Link")
    by_source = ctx.db.execute(select(LinkClick.source, func.count(LinkClick.id)).where(LinkClick.link_id == link.id)
                               .group_by(LinkClick.source)).all()
    by_device = ctx.db.execute(select(LinkClick.device, func.count(LinkClick.id)).where(LinkClick.link_id == link.id)
                               .group_by(LinkClick.device)).all()
    orders = ctx.db.scalars(select(Order).where(Order.source_link_id == link.id)).all()
    return {"link": _link_out(link), "by_source": dict(by_source), "by_device": dict(by_device),
            "orders": len(orders),
            "revenue": round(sum(o.total for o in orders if o.status in ("paid", "shipped", "delivered")), 2)}


@router.delete("/links/{lid}")
def delete_link(lid: int, ctx: WorkspaceContext = Depends(editor)):
    ctx.db.delete(_own(ctx, TrackedLink, lid, "Link"))
    ctx.db.commit()
    return {"ok": True}
