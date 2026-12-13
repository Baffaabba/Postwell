import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Download, Link2, Plus, Trash2 } from "lucide-react";
import clsx from "clsx";
import { del, download, get, post, put } from "../lib/api";
import { useAuth } from "../lib/auth";
import { money, num, when } from "../lib/format";
import type { Contact, Link, Order, OrderItem, Product } from "../lib/types";
import { Empty, Field, Modal, PageHeader, Spinner, Stat, StatusChip, Toggle, useToast } from "../components/ui";
import { ProviderIcon, PROVIDER_NAMES } from "../components/ProviderIcon";

const ORDER_STATUSES = ["pending", "paid", "shipped", "delivered", "cancelled", "refunded"];
const STAGES = ["lead", "customer", "vip", "blocked"];

export function OrderModal({ open, onClose, preset, order }: { open: boolean; onClose: () => void; preset?: Record<string, any>; order?: Order | null }) {
  const qc = useQueryClient();
  const toast = useToast();
  const products = useQuery({ queryKey: ["products"], queryFn: () => get<Product[]>("/api/products"), enabled: open });
  const [form, setForm] = useState<Record<string, any>>({});
  const [items, setItems] = useState<OrderItem[]>([]);
  const [busy, setBusy] = useState(false);
  const [loadedFor, setLoadedFor] = useState<string>("");
  const key = `${open}-${order?.id || "new"}`;
  if (open && loadedFor !== key) {
    setLoadedFor(key);
    setForm(order ? { customer_name: order.customer_name, customer_phone: order.customer_phone, status: order.status, discount: order.discount, shipping: order.shipping, notes: order.notes, payment_ref: order.payment_ref, source_provider: order.source_provider, contact_id: order.contact_id }
      : { status: "pending", discount: 0, shipping: 0, notes: "", ...preset });
    setItems(order ? order.items.map((i) => ({ ...i })) : [{ product_id: null, name: "", quantity: 1, unit_price: null }]);
  }
  const set = (k: string, v: any) => setForm({ ...form, [k]: v });
  const subtotal = items.reduce((s, i) => {
    const p = products.data?.find((x) => x.id === i.product_id);
    return s + (i.unit_price ?? p?.price ?? 0) * (i.quantity || 0);
  }, 0);
  const total = subtotal - Number(form.discount || 0) + Number(form.shipping || 0);
  const save = async () => {
    setBusy(true);
    const body = { ...form, discount: Number(form.discount || 0), shipping: Number(form.shipping || 0), items: items.filter((i) => i.product_id || i.name) };
    try {
      if (order) await put(`/api/orders/${order.id}`, body); else await post("/api/orders", body);
      qc.invalidateQueries({ queryKey: ["orders"] }); qc.invalidateQueries({ queryKey: ["overview"] });
      toast(order ? "Order saved" : "Order recorded"); onClose();
    } catch (e: any) { toast(e.message, true); }
    setBusy(false);
  };
  return (
    <Modal open={open} onClose={onClose} title={order ? `Order ${order.number}` : "Record an order"} wide>
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Customer name"><input className="input" value={form.customer_name || ""} onChange={(e) => set("customer_name", e.target.value)} /></Field>
        <Field label="Phone"><input className="input" value={form.customer_phone || ""} onChange={(e) => set("customer_phone", e.target.value)} /></Field>
        <Field label="Status"><select className="input" value={form.status} onChange={(e) => set("status", e.target.value)}>{ORDER_STATUSES.map((s) => <option key={s}>{s}</option>)}</select></Field>
      </div>
      <p className="label mt-4">Items</p>
      <div className="space-y-2">
        {items.map((it, i) => (
          <div key={i} className="grid grid-cols-[1fr_70px_110px_32px] gap-2">
            <select className="input" value={it.product_id ?? (it.name ? "custom" : "")} onChange={(e) => {
              const v = e.target.value; const copy = [...items];
              copy[i] = v === "custom" || v === "" ? { ...it, product_id: null } : { ...it, product_id: Number(v), name: products.data?.find((p) => p.id === Number(v))?.name || "", unit_price: null };
              setItems(copy);
            }}>
              <option value="">Pick a product</option>
              {products.data?.map((p) => <option key={p.id} value={p.id}>{p.name} ({money(p.price, p.currency)})</option>)}
              <option value="custom">Something else</option>
            </select>
            <input className="input" type="number" min={1} value={it.quantity} onChange={(e) => { const c = [...items]; c[i] = { ...it, quantity: Number(e.target.value) }; setItems(c); }} />
            <input className="input" type="number" placeholder="Price" value={it.unit_price ?? ""} onChange={(e) => { const c = [...items]; c[i] = { ...it, unit_price: e.target.value === "" ? null : Number(e.target.value) }; setItems(c); }} />
            <button className="btn-ghost p-1" onClick={() => setItems(items.filter((_, j) => j !== i))}><Trash2 className="h-4 w-4" /></button>
            {!it.product_id && <input className="input col-span-4" placeholder="Item name" value={it.name} onChange={(e) => { const c = [...items]; c[i] = { ...it, name: e.target.value }; setItems(c); }} />}
          </div>
        ))}
        <button className="btn-ghost text-sm" onClick={() => setItems([...items, { product_id: null, name: "", quantity: 1, unit_price: null }])}><Plus className="h-4 w-4" />Add item</button>
      </div>
      <div className="mt-4 grid gap-3 sm:grid-cols-4">
        <Field label="Discount"><input className="input" type="number" value={form.discount} onChange={(e) => set("discount", e.target.value)} /></Field>
        <Field label="Delivery fee"><input className="input" type="number" value={form.shipping} onChange={(e) => set("shipping", e.target.value)} /></Field>
        <Field label="Came from"><select className="input" value={form.source_provider || ""} onChange={(e) => set("source_provider", e.target.value)}>
          <option value="">Not sure</option>{Object.entries(PROVIDER_NAMES).map(([k, v]) => <option key={k} value={k}>{v}</option>)}<option value="walk-in">Walk-in</option><option value="referral">Referral</option>
        </select></Field>
        <Field label="Payment reference"><input className="input" value={form.payment_ref || ""} onChange={(e) => set("payment_ref", e.target.value)} /></Field>
      </div>
      <Field label="Notes"><textarea className="input mt-1" rows={2} value={form.notes || ""} onChange={(e) => set("notes", e.target.value)} /></Field>
      <div className="mt-4 flex items-center justify-between">
        <p className="text-sm">Total about <span className="text-lg font-semibold">{money(total)}</span></p>
        <button className="btn-primary" onClick={save} disabled={busy}>{busy && <Spinner />}Save order</button>
      </div>
    </Modal>
  );
}

function Orders() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [status, setStatus] = useState("");
  const [q, setQ] = useState("");
  const [open, setOpen] = useState(false);
  const [edit, setEdit] = useState<Order | null>(null);
  const orders = useQuery({ queryKey: ["orders", status, q], queryFn: () => get<Order[]>(`/api/orders?${new URLSearchParams({ ...(status && { status }), ...(q && { q }) })}`) });
  const change = async (o: Order, s: string) => {
    try { await post(`/api/orders/${o.id}/status`, { status: s }); qc.invalidateQueries({ queryKey: ["orders"] }); toast(`Marked ${s}`); }
    catch (e: any) { toast(e.message, true); }
  };
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2">
        {["", ...ORDER_STATUSES].map((s) => <button key={s} className={clsx("tab", status === s && "tab-on")} onClick={() => setStatus(s)}>{s || "All"}</button>)}
        <input className="input ml-auto w-48" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn-light" onClick={() => download("/api/orders/export.csv", "orders.csv")}><Download className="h-4 w-4" />Export</button>
        {can("editor") && <button className="btn-primary" onClick={() => { setEdit(null); setOpen(true); }}><Plus className="h-4 w-4" />Record order</button>}
      </div>
      {orders.isLoading ? <Spinner /> : !orders.data?.length ? <Empty title="No orders yet">Record orders from the inbox or here. Paystack payments come in on their own once the webhook is set.</Empty> : (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 text-left text-xs text-stone-500"><tr><th className="p-3">Order</th><th>Customer</th><th>Items</th><th>From</th><th>Total</th><th>Status</th><th className="pr-3">Date</th></tr></thead>
            <tbody>
              {orders.data.map((o) => (
                <tr key={o.id} className="cursor-pointer border-t border-stone-100 hover:bg-stone-50" onClick={() => { setEdit(o); setOpen(true); }}>
                  <td className="p-3 font-medium">{o.number}</td>
                  <td>{o.customer_name}<p className="text-xs text-stone-500">{o.customer_phone}</p></td>
                  <td className="max-w-48 truncate">{o.items.map((i) => `${i.quantity}x ${i.name}`).join(", ")}</td>
                  <td>{o.source_provider ? <span className="flex items-center gap-1.5">{PROVIDER_NAMES[o.source_provider] && <ProviderIcon provider={o.source_provider} size="sm" />}{PROVIDER_NAMES[o.source_provider] || o.source_provider}</span> : "-"}</td>
                  <td className="font-medium">{money(o.total, o.currency)}</td>
                  <td onClick={(e) => e.stopPropagation()}>
                    {can("editor") ? <select className="rounded border border-stone-200 bg-transparent px-1 py-0.5 text-xs" value={o.status} onChange={(e) => change(o, e.target.value)}>{ORDER_STATUSES.map((s) => <option key={s}>{s}</option>)}</select> : <StatusChip status={o.status} />}
                  </td>
                  <td className="pr-3 text-xs text-stone-500">{when(o.created_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <OrderModal open={open} onClose={() => setOpen(false)} order={edit} />
    </>
  );
}

function Products() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const products = useQuery({ queryKey: ["products"], queryFn: () => get<Product[]>("/api/products") });
  const [edit, setEdit] = useState<Partial<Product> | null>(null);
  const save = async () => {
    if (!edit) return;
    const body = { ...edit, price: Number(edit.price || 0), stock: edit.stock === null || edit.stock === undefined || (edit.stock as any) === "" ? null : Number(edit.stock) };
    try {
      if (edit.id) await put(`/api/products/${edit.id}`, body); else await post("/api/products", body);
      qc.invalidateQueries({ queryKey: ["products"] }); setEdit(null); toast("Saved");
    } catch (e: any) { toast(e.message, true); }
  };
  return (
    <>
      <div className="mb-3 flex justify-end">{can("editor") && <button className="btn-primary" onClick={() => setEdit({ name: "", price: 0, currency: "NGN", active: true, stock: null, sku: "", description: "", image_url: "" })}><Plus className="h-4 w-4" />Add product</button>}</div>
      {!products.data?.length ? <Empty title="No products yet">Add what you sell so orders and stock add up on their own.</Empty> : (
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {products.data.map((p) => (
            <button key={p.id} className="card flex gap-3 p-3 text-left hover:border-brand-500" onClick={() => can("editor") && setEdit(p)}>
              {p.image_url ? <img src={p.image_url} alt="" className="h-16 w-16 rounded-lg object-cover" /> : <div className="h-16 w-16 rounded-lg bg-stone-100" />}
              <div className="min-w-0">
                <p className="truncate font-medium">{p.name}</p>
                <p className="text-sm">{money(p.price, p.currency)}</p>
                <p className="text-xs text-stone-500">{p.stock === null ? "Stock not tracked" : `${p.stock} in stock`}{!p.active && " · hidden"}</p>
              </div>
            </button>
          ))}
        </div>
      )}
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? "Edit product" : "Add product"}>
        {edit && (
          <div className="space-y-3">
            <Field label="Name"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <div className="grid grid-cols-3 gap-3">
              <Field label="Price"><input className="input" type="number" value={edit.price} onChange={(e) => setEdit({ ...edit, price: e.target.value as any })} /></Field>
              <Field label="Currency"><input className="input" value={edit.currency || ""} onChange={(e) => setEdit({ ...edit, currency: e.target.value.toUpperCase() })} /></Field>
              <Field label="Stock" help="Empty means not tracked"><input className="input" type="number" value={edit.stock ?? ""} onChange={(e) => setEdit({ ...edit, stock: e.target.value as any })} /></Field>
            </div>
            <Field label="Code (SKU)"><input className="input" value={edit.sku} onChange={(e) => setEdit({ ...edit, sku: e.target.value })} /></Field>
            <Field label="Description" help="The AI reply uses this to answer questions."><textarea className="input" rows={3} value={edit.description} onChange={(e) => setEdit({ ...edit, description: e.target.value })} /></Field>
            <Field label="Picture link"><input className="input" value={edit.image_url} onChange={(e) => setEdit({ ...edit, image_url: e.target.value })} /></Field>
            <Toggle checked={!!edit.active} onChange={(v) => setEdit({ ...edit, active: v })} label="Show this product" />
            <div className="flex justify-between pt-2">
              {edit.id ? <button className="btn-danger" onClick={async () => { if (confirm("Delete this product?")) { await del(`/api/products/${edit.id}`); qc.invalidateQueries({ queryKey: ["products"] }); setEdit(null); } }}>Delete</button> : <span />}
              <button className="btn-primary" onClick={save}>Save</button>
            </div>
          </div>
        )}
      </Modal>
    </>
  );
}

function Contacts() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [q, setQ] = useState("");
  const [stage, setStage] = useState("");
  const [edit, setEdit] = useState<Contact | null>(null);
  const contacts = useQuery({ queryKey: ["contacts", q, stage], queryFn: () => get<Contact[]>(`/api/contacts?${new URLSearchParams({ ...(q && { q }), ...(stage && { stage }) })}`) });
  const save = async () => {
    if (!edit) return;
    try { await put(`/api/contacts/${edit.id}`, edit); qc.invalidateQueries({ queryKey: ["contacts"] }); setEdit(null); toast("Saved"); }
    catch (e: any) { toast(e.message, true); }
  };
  return (
    <>
      <div className="mb-3 flex flex-wrap gap-2">
        {["", ...STAGES].map((s) => <button key={s} className={clsx("tab", stage === s && "tab-on")} onClick={() => setStage(s)}>{s || "All"}</button>)}
        <input className="input ml-auto w-48" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} />
        <button className="btn-light" onClick={() => download("/api/contacts/export.csv", "contacts.csv")}><Download className="h-4 w-4" />Export</button>
      </div>
      {!contacts.data?.length ? <Empty title="No contacts yet">Everyone who comments or messages you is added here.</Empty> : (
        <div className="card overflow-x-auto">
          <table className="w-full text-sm">
            <thead className="bg-stone-50 text-left text-xs text-stone-500"><tr><th className="p-3">Name</th><th>Channel</th><th>Phone</th><th>Stage</th><th className="pr-3">Last seen</th></tr></thead>
            <tbody>
              {contacts.data.map((c) => (
                <tr key={c.id} className="cursor-pointer border-t border-stone-100 hover:bg-stone-50" onClick={() => can("editor") && setEdit(c)}>
                  <td className="p-3 font-medium">{c.name || c.handle}<p className="text-xs font-normal text-stone-500">{c.handle}</p></td>
                  <td>{c.provider && <ProviderIcon provider={c.provider} size="sm" />}</td>
                  <td>{c.phone}</td>
                  <td><StatusChip status={c.stage} /></td>
                  <td className="pr-3 text-xs text-stone-500">{when(c.last_seen_at)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <Modal open={!!edit} onClose={() => setEdit(null)} title="Contact">
        {edit && (
          <div className="space-y-3">
            <Field label="Name"><input className="input" value={edit.name} onChange={(e) => setEdit({ ...edit, name: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Phone"><input className="input" value={edit.phone} onChange={(e) => setEdit({ ...edit, phone: e.target.value })} /></Field>
              <Field label="Email"><input className="input" value={edit.email} onChange={(e) => setEdit({ ...edit, email: e.target.value })} /></Field>
            </div>
            <Field label="Stage" help="Blocked contacts go straight to spam and get no auto replies.">
              <select className="input" value={edit.stage} onChange={(e) => setEdit({ ...edit, stage: e.target.value })}>{STAGES.map((s) => <option key={s}>{s}</option>)}</select>
            </Field>
            <Field label="Notes"><textarea className="input" rows={3} value={edit.notes} onChange={(e) => setEdit({ ...edit, notes: e.target.value })} /></Field>
            <div className="flex justify-end"><button className="btn-primary" onClick={save}>Save</button></div>
          </div>
        )}
      </Modal>
    </>
  );
}

function Links() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const links = useQuery({ queryKey: ["links"], queryFn: () => get<Link[]>("/api/links") });
  const [form, setForm] = useState<Record<string, string> | null>(null);
  const [stats, setStats] = useState<any>(null);
  const create = async () => {
    try { await post("/api/links", { ...form, slug: form?.slug || null }); qc.invalidateQueries({ queryKey: ["links"] }); setForm(null); toast("Link made"); }
    catch (e: any) { toast(e.message, true); }
  };
  return (
    <>
      <div className="mb-3 flex items-center justify-between gap-2">
        <p className="text-sm text-stone-500">Short links count clicks and tie sales back to the post that brought them. Links in your posts are shortened on their own when tracking is on.</p>
        {can("editor") && <button className="btn-primary shrink-0" onClick={() => setForm({ destination: "", title: "", slug: "", utm_campaign: "" })}><Plus className="h-4 w-4" />New link</button>}
      </div>
      {!links.data?.length ? <Empty title="No links yet" /> : (
        <div className="card divide-y divide-stone-100">
          {links.data.map((l) => (
            <div key={l.id} className="flex flex-wrap items-center gap-3 p-3">
              <Link2 className="h-4 w-4 text-stone-400" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium">{l.title || l.slug}</p>
                <p className="truncate text-xs text-stone-500">{l.short_url} goes to {l.destination}</p>
              </div>
              <span className="text-sm"><span className="font-semibold">{num(l.clicks)}</span> clicks</span>
              <button className="btn-ghost p-1.5" title="Copy" onClick={() => { navigator.clipboard.writeText(l.short_url); toast("Copied"); }}><Copy className="h-4 w-4" /></button>
              <button className="btn-ghost text-xs" onClick={async () => setStats(await get(`/api/links/${l.id}/clicks`))}>Details</button>
              {can("editor") && <button className="btn-ghost p-1.5 text-red-600" onClick={async () => { if (confirm("Delete this link? It will stop working.")) { await del(`/api/links/${l.id}`); qc.invalidateQueries({ queryKey: ["links"] }); } }}><Trash2 className="h-4 w-4" /></button>}
            </div>
          ))}
        </div>
      )}
      <Modal open={!!form} onClose={() => setForm(null)} title="New tracked link">
        {form && (
          <div className="space-y-3">
            <Field label="Where it goes"><input className="input" placeholder="https://wa.me/234..." value={form.destination} onChange={(e) => setForm({ ...form, destination: e.target.value })} /></Field>
            <Field label="Name"><input className="input" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Custom ending" help="Optional, e.g. sallah"><input className="input" value={form.slug} onChange={(e) => setForm({ ...form, slug: e.target.value })} /></Field>
              <Field label="Campaign"><input className="input" value={form.utm_campaign} onChange={(e) => setForm({ ...form, utm_campaign: e.target.value })} /></Field>
            </div>
            <div className="flex justify-end"><button className="btn-primary" onClick={create}>Make link</button></div>
          </div>
        )}
      </Modal>
      <Modal open={!!stats} onClose={() => setStats(null)} title={stats?.link?.title || stats?.link?.slug || "Link"}>
        {stats && (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-3 gap-3"><Stat label="Clicks" value={num(stats.link.clicks)} /><Stat label="Orders" value={stats.orders} /><Stat label="Paid sales" value={money(stats.revenue)} /></div>
            <div><p className="label">Where clicks came from</p>{Object.entries(stats.by_source).map(([k, v]) => <p key={k}>{PROVIDER_NAMES[k] || k}: {String(v)}</p>)}</div>
            <div><p className="label">Devices</p>{Object.entries(stats.by_device).map(([k, v]) => <p key={k}>{k}: {String(v)}</p>)}</div>
          </div>
        )}
      </Modal>
    </>
  );
}

export default function Sales() {
  const [tab, setTab] = useState("orders");
  return (
    <>
      <PageHeader title="Sales" sub="Orders, products, customers and the links that bring them in." />
      <div className="mb-4 flex gap-1">
        {[["orders", "Orders"], ["products", "Products"], ["contacts", "Contacts"], ["links", "Links"]].map(([k, l]) => (
          <button key={k} className={clsx("tab", tab === k && "tab-on")} onClick={() => setTab(k)}>{l}</button>
        ))}
      </div>
      {tab === "orders" ? <Orders /> : tab === "products" ? <Products /> : tab === "contacts" ? <Contacts /> : <Links />}
    </>
  );
}
