import { ReactNode, useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { Download, RefreshCw, Search } from "lucide-react";
import clsx from "clsx";
import { del, download, get, patch, post, put } from "../lib/api";
import { useAuth } from "../lib/auth";
import { money, num, when } from "../lib/format";
import { Field, Modal, PageHeader, Spinner, Stat, StatusChip, Toggle, useToast } from "../components/ui";
import AccessKeys from "../components/AccessKeys";

const TABS = [
  ["overview", "Overview"], ["users", "Users"], ["workspaces", "Workspaces"], ["channels", "Channels"], ["posts", "Posts"],
  ["problems", "Problems"], ["orders", "Sales"], ["keys", "Access keys"], ["audit", "Audit log"], ["settings", "Settings"],
  ["system", "System"],
] as const;

type Paged<T> = { total: number; items: T[] };

function useAct() {
  const qc = useQueryClient();
  const toast = useToast();
  return async (fn: () => Promise<any>, done?: string) => {
    try {
      const r = await fn();
      qc.invalidateQueries({ queryKey: ["admin"] });
      if (done) toast(done);
      return r;
    } catch (e: any) { toast(e.message, true); }
  };
}

function SearchBar({ value, onChange, children }: { value: string; onChange: (v: string) => void; children?: ReactNode }) {
  return (
    <div className="mb-4 flex flex-wrap gap-2">
      <div className="relative min-w-60 flex-1">
        <Search className="absolute left-3 top-2.5 h-4 w-4 text-stone-400" />
        <input className="input pl-9" placeholder="Search" value={value} onChange={(e) => onChange(e.target.value)} />
      </div>
      {children}
    </div>
  );
}

function Table({ head, children, empty }: { head: string[]; children: ReactNode; empty?: boolean }) {
  return (
    <div className="card overflow-x-auto">
      <table className="w-full text-sm">
        <thead><tr className="border-b border-stone-200 text-left text-xs uppercase text-stone-500">
          {head.map((h) => <th key={h} className="px-3 py-2 font-semibold">{h}</th>)}</tr></thead>
        <tbody className="divide-y divide-stone-100">{children}</tbody>
      </table>
      {empty && <p className="p-6 text-center text-sm text-stone-500">Nothing here.</p>}
    </div>
  );
}

// ------------------------------------------------------------------ overview

function Overview() {
  const q = useQuery({ queryKey: ["admin", "overview"], queryFn: () => get("/api/admin/overview") });
  const o = q.data;
  if (!o) return <Spinner />;
  const chart = o.signups_30d.map((d: any, i: number) => ({ date: d.date.slice(5), signups: d.count, posts: o.posts_30d[i]?.count || 0 }));
  return (
    <div className="space-y-6">
      <div className="grid grid-cols-2 gap-3 md:grid-cols-4">
        <Stat label="Users" value={num(o.users.total)} sub={`${o.users.new_7d} new, ${o.users.signed_in_7d} signed in this week`} />
        <Stat label="Workspaces" value={num(o.workspaces.total)} sub={`${o.workspaces.suspended} suspended`} tone={o.workspaces.suspended ? "bad" : undefined} />
        <Stat label="Channels" value={num(o.channels.total)} sub={`${o.channels.with_errors} with errors`} tone={o.channels.with_errors ? "bad" : undefined} />
        <Stat label="Posts" value={num(o.posts.total)} sub={`${o.posts.failed_24h} failed in 24 hours`} tone={o.posts.failed_24h ? "bad" : undefined} />
        <Stat label="Open inbox" value={num(o.inbox.open)} sub={`${o.inbox.pending_approval} replies waiting for approval`} />
        <Stat label="Orders" value={num(o.sales.orders)} sub={o.sales.revenue.map((r: any) => money(r.total, r.currency)).join(", ") || "no paid orders yet"} />
        <Stat label="Contacts" value={num(o.sales.contacts)} />
        <Stat label="Media" value={`${(o.media.bytes / 1e6).toFixed(1)} MB`} sub={`${o.media.files} files`} />
      </div>
      <div className="card p-4">
        <p className="mb-3 text-sm font-semibold">Last 30 days</p>
        <div className="h-64">
          <ResponsiveContainer>
            <BarChart data={chart}>
              <CartesianGrid strokeDasharray="3 3" vertical={false} />
              <XAxis dataKey="date" fontSize={11} /><YAxis allowDecimals={false} fontSize={11} /><Tooltip />
              <Bar dataKey="signups" name="New users" fill="#1f7a4d" />
              <Bar dataKey="posts" name="Posts created" fill="#a8a29e" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </div>
      <div className="grid gap-3 md:grid-cols-2">
        <div className="card p-4"><p className="mb-2 text-sm font-semibold">Posts by status</p>
          {Object.entries(o.posts.by_status).map(([k, v]) => <div key={k} className="flex justify-between py-1 text-sm"><StatusChip status={k} /><span>{num(v as number)}</span></div>)}</div>
        <div className="card p-4"><p className="mb-2 text-sm font-semibold">Channels by platform</p>
          {Object.entries(o.channels.by_provider).map(([k, v]) => <div key={k} className="flex justify-between py-1 text-sm"><span className="capitalize">{k}</span><span>{num(v as number)}</span></div>)}</div>
      </div>
    </div>
  );
}

// ------------------------------------------------------------------ users

function Users() {
  const { session } = useAuth();
  const act = useAct();
  const toast = useToast();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<number | null>(null);
  const [adding, setAdding] = useState(false);
  const [form, setForm] = useState({ email: "", name: "", password: "", workspace_name: "", is_superadmin: false });
  const list = useQuery({ queryKey: ["admin", "users", q, status, page], queryFn: () =>
    get<Paged<any>>(`/api/admin/users?q=${encodeURIComponent(q)}&status=${status}&page=${page}`) });
  const one = useQuery({ queryKey: ["admin", "user", detail], enabled: !!detail, queryFn: () => get(`/api/admin/users/${detail}`) });

  const create = async () => {
    const r = await act(() => post("/api/admin/users", form), "User added");
    if (r) {
      setAdding(false);
      if (r.temporary_password) alert(`Temporary password for ${r.email}:\n\n${r.temporary_password}\n\nShare it privately.`);
    }
  };
  const reset = async (id: number) => {
    if (!confirm("Make a new temporary password for this user? Their old password stops working.")) return;
    const r = await act(() => post(`/api/admin/users/${id}/reset-password`));
    if (r) alert(`New temporary password:\n\n${r.temporary_password}\n\n${r.note}`);
  };
  const remove = async (u: any) => {
    if (prompt(`Type the email to delete ${u.email} for good`) !== u.email) return toast("Not deleted", true);
    await act(() => del(`/api/admin/users/${u.id}`), "User deleted");
    setDetail(null);
  };

  return (
    <>
      <SearchBar value={q} onChange={(v) => { setQ(v); setPage(1); }}>
        <select className="input w-40" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">Everyone</option><option value="active">Active</option><option value="disabled">Turned off</option><option value="admins">Platform admins</option>
        </select>
        <button className="btn-primary" onClick={() => setAdding(true)}>Add user</button>
        <button className="btn-light" onClick={() => download("/api/admin/export/users.csv", "postwell-users.csv")}><Download className="h-4 w-4" /> CSV</button>
      </SearchBar>
      <Table head={["User", "Workspaces", "Joined", "Last sign-in", "Status"]} empty={list.data?.items.length === 0}>
        {list.data?.items.map((u) => (
          <tr key={u.id} className="cursor-pointer hover:bg-stone-50" onClick={() => setDetail(u.id)}>
            <td className="px-3 py-2"><p className="font-medium">{u.name || u.email}</p><p className="text-xs text-stone-500">{u.email}</p></td>
            <td className="px-3">{u.workspaces}</td><td className="px-3">{when(u.created_at)}</td><td className="px-3">{when(u.last_login_at) || "never"}</td>
            <td className="px-3">{u.is_superadmin && <span className="chip mr-1 bg-brand-50 text-brand-700">admin</span>}
              {u.is_active ? <span className="chip bg-green-100 text-green-800">active</span> : <span className="chip bg-stone-200 text-stone-600">turned off</span>}</td>
          </tr>
        ))}
      </Table>
      <Pager page={page} total={list.data?.total || 0} size={50} onPage={setPage} />

      <Modal open={!!detail} onClose={() => setDetail(null)} title={one.data?.email || "User"} wide>
        {!one.data ? <Spinner /> : (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-3">
              <Field label="Name"><input className="input" defaultValue={one.data.name}
                onBlur={(e) => e.target.value !== one.data.name && act(() => patch(`/api/admin/users/${detail}`, { name: e.target.value }), "Saved")} /></Field>
              <Field label="Email"><input className="input" defaultValue={one.data.email}
                onBlur={(e) => e.target.value !== one.data.email && act(() => patch(`/api/admin/users/${detail}`, { email: e.target.value }), "Saved")} /></Field>
            </div>
            <div className="flex flex-wrap gap-6">
              <Toggle checked={one.data.is_active} label="Can sign in" onChange={(v) => act(() => patch(`/api/admin/users/${detail}`, { is_active: v }))} />
              <Toggle checked={one.data.is_superadmin} label="Platform admin" onChange={(v) => act(() => patch(`/api/admin/users/${detail}`, { is_superadmin: v }))} />
            </div>
            <div><p className="label">Workspaces</p>
              {one.data.memberships.map((m: any) => <p key={m.workspace_id}>{m.name} <span className="text-stone-500">as {m.role}</span>{m.is_suspended && " (suspended)"}</p>)}
              {one.data.memberships.length === 0 && <p className="text-stone-500">None</p>}</div>
            <p className="text-stone-500">{one.data.posts} posts created. {one.data.keys.filter((k: any) => !k.revoked).length} access keys on.</p>
            <div className="flex flex-wrap gap-2">
              <button className="btn-light" onClick={() => reset(one.data.id)}>Reset password</button>
              {one.data.id !== session?.user.id && <button className="btn-danger" onClick={() => remove(one.data)}>Delete user</button>}
            </div>
          </div>
        )}
      </Modal>

      <Modal open={adding} onClose={() => setAdding(false)} title="Add user">
        <div className="space-y-3">
          <Field label="Email"><input className="input" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} /></Field>
          <Field label="Name"><input className="input" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} /></Field>
          <Field label="Password" help="Leave empty to make a temporary one."><input className="input" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} /></Field>
          <Field label="New workspace for them (optional)"><input className="input" value={form.workspace_name} onChange={(e) => setForm({ ...form, workspace_name: e.target.value })} /></Field>
          <Toggle checked={form.is_superadmin} label="Platform admin" onChange={(v) => setForm({ ...form, is_superadmin: v })} />
          <div><button className="btn-primary" disabled={!form.email} onClick={create}>Add</button></div>
        </div>
      </Modal>
    </>
  );
}

function Pager({ page, total, size, onPage }: { page: number; total: number; size: number; onPage: (p: number) => void }) {
  const pages = Math.max(1, Math.ceil(total / size));
  if (pages < 2) return <p className="mt-2 text-xs text-stone-500">{total} total</p>;
  return (
    <div className="mt-3 flex items-center gap-2 text-sm">
      <button className="btn-light" disabled={page <= 1} onClick={() => onPage(page - 1)}>Back</button>
      <span>Page {page} of {pages} ({total} total)</span>
      <button className="btn-light" disabled={page >= pages} onClick={() => onPage(page + 1)}>Next</button>
    </div>
  );
}

// ------------------------------------------------------------------ workspaces

function Workspaces() {
  const act = useAct();
  const toast = useToast();
  const settings = useQuery({ queryKey: ["admin", "settings"], queryFn: () => get("/api/admin/settings") });
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const [detail, setDetail] = useState<number | null>(null);
  const [member, setMember] = useState({ email: "", role: "editor" });
  const list = useQuery({ queryKey: ["admin", "workspaces", q, status, page], queryFn: () =>
    get<Paged<any>>(`/api/admin/workspaces?q=${encodeURIComponent(q)}&status=${status}&page=${page}`) });
  const one = useQuery({ queryKey: ["admin", "workspace", detail], enabled: !!detail, queryFn: () => get(`/api/admin/workspaces/${detail}`) });
  const save = (body: any) => act(() => patch(`/api/admin/workspaces/${detail}`, body), "Saved");
  const remove = async (w: any) => {
    if (prompt(`This deletes ${w.name} with all its channels, posts, inbox and sales. Type the name to confirm`) !== w.name) return toast("Not deleted", true);
    await act(() => del(`/api/admin/workspaces/${w.id}`), "Workspace deleted");
    setDetail(null);
  };
  const plans: string[] = settings.data?.plans || ["free"];

  return (
    <>
      <SearchBar value={q} onChange={(v) => { setQ(v); setPage(1); }}>
        <select className="input w-40" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option><option value="active">Active</option><option value="suspended">Suspended</option>
        </select>
        <button className="btn-light" onClick={() => download("/api/admin/export/workspaces.csv", "postwell-workspaces.csv")}><Download className="h-4 w-4" /> CSV</button>
      </SearchBar>
      <Table head={["Workspace", "Owner", "Plan", "Members", "Channels", "Posts", "Orders", "Status"]} empty={list.data?.items.length === 0}>
        {list.data?.items.map((w) => (
          <tr key={w.id} className="cursor-pointer hover:bg-stone-50" onClick={() => setDetail(w.id)}>
            <td className="px-3 py-2 font-medium">{w.name}</td><td className="px-3 text-stone-600">{w.owner}</td><td className="px-3 capitalize">{w.plan}</td>
            <td className="px-3">{w.members}</td><td className="px-3">{w.channels}</td><td className="px-3">{w.posts}</td><td className="px-3">{w.orders}</td>
            <td className="px-3">{w.is_suspended ? <span className="chip bg-red-100 text-red-700">suspended</span> : <span className="chip bg-green-100 text-green-800">active</span>}</td>
          </tr>
        ))}
      </Table>
      <Pager page={page} total={list.data?.total || 0} size={50} onPage={setPage} />

      <Modal open={!!detail} onClose={() => setDetail(null)} title={one.data?.name || "Workspace"} wide>
        {!one.data ? <Spinner /> : (
          <div className="space-y-4 text-sm">
            <div className="grid grid-cols-2 gap-3">
              <Field label="Name"><input className="input" defaultValue={one.data.name} onBlur={(e) => e.target.value !== one.data.name && save({ name: e.target.value })} /></Field>
              <Field label="Plan"><select className="input" value={one.data.plan} onChange={(e) => save({ plan: e.target.value })}>
                {Array.from(new Set([...plans, one.data.plan])).map((p) => <option key={p}>{p}</option>)}</select></Field>
            </div>
            <div className="flex flex-wrap gap-6">
              <Toggle checked={one.data.is_suspended} label="Suspended (members can't use it, nothing publishes)" onChange={(v) => save({ is_suspended: v })} />
              <Toggle checked={one.data.require_approval} label="Posts need approval" onChange={(v) => save({ require_approval: v })} />
            </div>
            <Field label="Private admin notes"><textarea className="input" rows={2} defaultValue={one.data.admin_notes}
              onBlur={(e) => e.target.value !== one.data.admin_notes && save({ admin_notes: e.target.value })} /></Field>
            <div>
              <p className="label">Members</p>
              {one.data.member_list.map((m: any) => (
                <div key={m.user_id} className="flex items-center gap-2 py-1">
                  <span className="flex-1">{m.name || m.email} <span className="text-stone-500">{m.email}</span></span>
                  <select className="input w-28" value={m.role} onChange={(e) => act(() => post(`/api/admin/workspaces/${detail}/members`, { email: m.email, role: e.target.value }), "Saved")}>
                    {["viewer", "editor", "admin", "owner"].map((r) => <option key={r}>{r}</option>)}</select>
                  <button className="btn-ghost text-red-600" onClick={() => act(() => del(`/api/admin/workspaces/${detail}/members/${m.user_id}`), "Removed")}>Remove</button>
                </div>
              ))}
              <div className="mt-2 flex gap-2">
                <input className="input" placeholder="Email of an existing user" value={member.email} onChange={(e) => setMember({ ...member, email: e.target.value })} />
                <select className="input w-28" value={member.role} onChange={(e) => setMember({ ...member, role: e.target.value })}>
                  {["viewer", "editor", "admin", "owner"].map((r) => <option key={r}>{r}</option>)}</select>
                <button className="btn-light" onClick={() => act(() => post(`/api/admin/workspaces/${detail}/members`, member), "Added")}>Add</button>
              </div>
            </div>
            <div><p className="label">Channels</p>
              {one.data.channel_list.map((c: any) => <p key={c.id}><span className="capitalize">{c.provider}</span>: {c.name} {c.last_error && <span className="text-red-600">({c.last_error.slice(0, 80)})</span>}</p>)}
              {one.data.channel_list.length === 0 && <p className="text-stone-500">None</p>}</div>
            <div><p className="label">Recent activity</p>
              {one.data.activity.slice(0, 10).map((a: any, i: number) => <p key={i} className="text-stone-600">{when(a.created_at)}: {a.action} {a.detail}</p>)}</div>
            <button className="btn-danger" onClick={() => remove(one.data)}>Delete workspace</button>
          </div>
        )}
      </Modal>
    </>
  );
}

// ------------------------------------------------------------------ channels, posts, problems, orders

function Channels() {
  const act = useAct();
  const [problems, setProblems] = useState(false);
  const list = useQuery({ queryKey: ["admin", "channels", problems], queryFn: () => get<Paged<any>>(`/api/admin/channels?problems=${problems}`) });
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-3">
        <Toggle checked={problems} onChange={setProblems} label="Only channels with problems or keys ending within a week" />
        <button className="btn-light ml-auto" onClick={() => download("/api/admin/export/channels.csv", "postwell-channels.csv")}><Download className="h-4 w-4" /> CSV</button>
      </div>
      <Table head={["Channel", "Workspace", "Last synced", "Problem", ""]} empty={list.data?.items.length === 0}>
        {list.data?.items.map((c) => (
          <tr key={c.id}>
            <td className="px-3 py-2"><p className="font-medium">{c.name}</p><p className="text-xs capitalize text-stone-500">{c.provider} {c.handle}</p></td>
            <td className="px-3">{c.workspace}</td><td className="px-3">{when(c.last_synced_at) || "never"}</td>
            <td className="max-w-xs truncate px-3 text-red-600" title={c.last_error}>{c.last_error}</td>
            <td className="whitespace-nowrap px-3 text-right">
              <Toggle checked={c.is_active} onChange={(v) => act(() => patch(`/api/admin/channels/${c.id}`, { is_active: v }))} />
              <button className="btn-ghost" onClick={() => act(() => post(`/api/admin/channels/${c.id}/sync`), "Sync started")}><RefreshCw className="h-4 w-4" /></button>
              <button className="btn-ghost text-red-600" onClick={() => confirm(`Remove ${c.name}?`) && act(() => del(`/api/admin/channels/${c.id}`), "Removed")}>Remove</button>
            </td>
          </tr>
        ))}
      </Table>
    </>
  );
}

function Posts() {
  const act = useAct();
  const [q, setQ] = useState("");
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const list = useQuery({ queryKey: ["admin", "posts", q, status, page], queryFn: () =>
    get<Paged<any>>(`/api/admin/posts?q=${encodeURIComponent(q)}&status=${status}&page=${page}`) });
  return (
    <>
      <SearchBar value={q} onChange={(v) => { setQ(v); setPage(1); }}>
        <select className="input w-44" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All</option>
          {["draft", "scheduled", "pending_approval", "publishing", "published", "partial", "failed"].map((s) => <option key={s} value={s}>{s.replace("_", " ")}</option>)}
        </select>
        <button className="btn-light" onClick={() => download("/api/admin/export/posts.csv", "postwell-posts.csv")}><Download className="h-4 w-4" /> CSV</button>
      </SearchBar>
      <Table head={["Post", "Workspace", "Status", "When", ""]} empty={list.data?.items.length === 0}>
        {list.data?.items.map((p) => (
          <tr key={p.id}>
            <td className="max-w-md px-3 py-2"><p className="line-clamp-2">{p.content || <i className="text-stone-400">no text</i>}</p></td>
            <td className="px-3">{p.workspace}</td><td className="px-3"><StatusChip status={p.status} /></td>
            <td className="px-3">{when(p.published_at || p.scheduled_at || p.created_at)}</td>
            <td className="whitespace-nowrap px-3 text-right">
              {["failed", "partial"].includes(p.status) && <button className="btn-ghost" onClick={() => act(() => post(`/api/admin/posts/${p.id}/retry`), "Retrying")}>Retry</button>}
              {["scheduled", "pending_approval"].includes(p.status) && <button className="btn-ghost" onClick={() => act(() => post(`/api/admin/posts/${p.id}/cancel`), "Moved back to draft")}>Stop</button>}
              <button className="btn-ghost text-red-600" onClick={() => confirm("Delete this post from Postwell? It stays on the social sites.") && act(() => del(`/api/admin/posts/${p.id}`), "Deleted")}>Delete</button>
            </td>
          </tr>
        ))}
      </Table>
      <Pager page={page} total={list.data?.total || 0} size={50} onPage={setPage} />
    </>
  );
}

function Problems() {
  const act = useAct();
  const q = useQuery({ queryKey: ["admin", "problems"], queryFn: () => get("/api/admin/problems") });
  const d = q.data;
  if (!d) return <Spinner />;
  const none = !d.failed_posts.length && !d.failed_replies.length && !d.channels.length;
  if (none) return <div className="card p-8 text-center text-sm text-stone-500">No problems right now.</div>;
  return (
    <div className="space-y-6">
      {d.failed_posts.length > 0 && <div><h3 className="mb-2 font-semibold">Posts that failed</h3>
        <Table head={["Workspace", "Channel", "Error", "Tries", ""]}>
          {d.failed_posts.map((f: any) => (
            <tr key={f.target_id}><td className="px-3 py-2">{f.workspace}</td><td className="px-3">{f.channel}</td>
              <td className="max-w-md px-3 text-red-600">{f.error}</td><td className="px-3">{f.attempts}</td>
              <td className="px-3 text-right"><button className="btn-ghost" onClick={() => act(() => post(`/api/admin/posts/${f.post_id}/retry`), "Retrying")}>Retry</button></td></tr>
          ))}
        </Table></div>}
      {d.failed_replies.length > 0 && <div><h3 className="mb-2 font-semibold">Replies that failed</h3>
        <Table head={["Workspace", "Reply", "Error", "When"]}>
          {d.failed_replies.map((f: any) => (
            <tr key={f.reply_id}><td className="px-3 py-2">{f.workspace}</td><td className="max-w-xs px-3">{f.text}</td>
              <td className="max-w-md px-3 text-red-600">{f.error}</td><td className="px-3">{when(f.at)}</td></tr>
          ))}
        </Table></div>}
      {d.channels.length > 0 && <div><h3 className="mb-2 font-semibold">Channels to check</h3>
        <Table head={["Channel", "Workspace", "Problem", "Key ends"]}>
          {d.channels.map((c: any) => (
            <tr key={c.id}><td className="px-3 py-2 capitalize">{c.provider}: {c.name}</td><td className="px-3">{c.workspace}</td>
              <td className="max-w-md px-3 text-red-600">{c.last_error}</td><td className="px-3">{when(c.token_expires_at)}</td></tr>
          ))}
        </Table></div>}
    </div>
  );
}

function Orders() {
  const [status, setStatus] = useState("");
  const [page, setPage] = useState(1);
  const list = useQuery({ queryKey: ["admin", "orders", status, page], queryFn: () => get<Paged<any>>(`/api/admin/orders?status=${status}&page=${page}`) });
  return (
    <>
      <div className="mb-4 flex flex-wrap gap-2">
        <select className="input w-44" value={status} onChange={(e) => setStatus(e.target.value)}>
          <option value="">All orders</option>
          {["pending", "paid", "shipped", "delivered", "cancelled", "refunded"].map((s) => <option key={s}>{s}</option>)}
        </select>
        <button className="btn-light" onClick={() => download("/api/admin/export/orders.csv", "postwell-orders.csv")}><Download className="h-4 w-4" /> Orders CSV</button>
        <button className="btn-light" onClick={() => download("/api/admin/export/contacts.csv", "postwell-contacts.csv")}><Download className="h-4 w-4" /> Contacts CSV</button>
      </div>
      <Table head={["Order", "Workspace", "Customer", "Total", "From", "Status", "When"]} empty={list.data?.items.length === 0}>
        {list.data?.items.map((o) => (
          <tr key={o.id}><td className="px-3 py-2 font-medium">{o.number}</td><td className="px-3">{o.workspace}</td><td className="px-3">{o.customer_name}</td>
            <td className="px-3">{money(o.total, o.currency)}</td><td className="px-3 capitalize">{o.source_provider}</td>
            <td className="px-3"><StatusChip status={o.status} /></td><td className="px-3">{when(o.created_at)}</td></tr>
        ))}
      </Table>
      <Pager page={page} total={list.data?.total || 0} size={50} onPage={setPage} />
    </>
  );
}

// ------------------------------------------------------------------ keys, audit, settings, system

function AllKeys() {
  const act = useAct();
  const list = useQuery({ queryKey: ["admin", "keys"], queryFn: () => get<any[]>("/api/admin/keys") });
  return (
    <div className="space-y-6">
      <div className="card p-5"><AccessKeys /></div>
      <div>
        <h3 className="mb-2 font-semibold">Every access key on this server</h3>
        <Table head={["Key", "Owner", "Scope", "Last used", ""]} empty={list.data?.length === 0}>
          {list.data?.map((k) => (
            <tr key={k.id}><td className="px-3 py-2">{k.name} <span className="font-mono text-xs text-stone-400">{k.prefix}…</span></td>
              <td className="px-3">{k.user_email}</td><td className="px-3">{k.scopes.join(", ")}</td>
              <td className="px-3">{k.last_used_at ? `${when(k.last_used_at)} (${k.last_used_via})` : "never"}</td>
              <td className="px-3 text-right">{k.revoked ? <span className="text-xs text-stone-400">turned off</span> :
                <button className="btn-ghost text-red-600" onClick={() => confirm(`Turn off ${k.name}?`) && act(() => post(`/api/admin/keys/${k.id}/revoke`), "Turned off")}>Turn off</button>}</td></tr>
          ))}
        </Table>
      </div>
    </div>
  );
}

function Audit() {
  const [q, setQ] = useState("");
  const [view, setView] = useState("admin");
  const admin = useQuery({ queryKey: ["admin", "audit", q], enabled: view === "admin", queryFn: () => get<any[]>(`/api/admin/audit?q=${encodeURIComponent(q)}`) });
  const activity = useQuery({ queryKey: ["admin", "activity"], enabled: view === "activity", queryFn: () => get<any[]>("/api/admin/activity") });
  return (
    <>
      <div className="mb-4 flex gap-1">
        <button className={clsx("tab", view === "admin" && "tab-on")} onClick={() => setView("admin")}>Admin actions</button>
        <button className={clsx("tab", view === "activity" && "tab-on")} onClick={() => setView("activity")}>Workspace activity</button>
      </div>
      {view === "admin" ? (
        <>
          <SearchBar value={q} onChange={setQ} />
          <Table head={["When", "Who", "From", "Action", "On", "Details"]} empty={admin.data?.length === 0}>
            {admin.data?.map((a) => (
              <tr key={a.id}><td className="whitespace-nowrap px-3 py-2">{when(a.created_at)}</td><td className="px-3">{a.actor}</td>
                <td className="px-3">{a.via === "mcp" ? "AI assistant" : a.via === "api_key" ? "access key" : "web"}</td>
                <td className="px-3 font-mono text-xs">{a.action}</td><td className="px-3">{a.target}</td><td className="max-w-xs truncate px-3 text-stone-500" title={a.detail}>{a.detail}</td></tr>
            ))}
          </Table>
        </>
      ) : (
        <Table head={["When", "Workspace", "Action", "Details"]} empty={activity.data?.length === 0}>
          {activity.data?.map((a, i) => (
            <tr key={i}><td className="whitespace-nowrap px-3 py-2">{when(a.created_at)}</td><td className="px-3">{a.workspace}</td>
              <td className="px-3 font-mono text-xs">{a.action}</td><td className="px-3 text-stone-500">{a.detail}</td></tr>
          ))}
        </Table>
      )}
    </>
  );
}

function PlatformSettings() {
  const act = useAct();
  const q = useQuery({ queryKey: ["admin", "settings"], queryFn: () => get("/api/admin/settings") });
  const [s, setS] = useState<any>(null);
  useEffect(() => { if (q.data) setS({ ...q.data, signup_domains: q.data.signup_domains.join(", "), plans: q.data.plans.join(", ") }); }, [q.data]);
  if (!s) return <Spinner />;
  const set = (k: string, v: any) => setS({ ...s, [k]: v });
  return (
    <div className="card max-w-2xl space-y-4 p-5">
      <h3 className="font-semibold">Sign-up</h3>
      <Toggle checked={s.allow_signup} onChange={(v) => set("allow_signup", v)} label="Anyone can create an account" />
      <Field label="Only these email domains (optional)" help="Comma separated, for example mybusiness.com. Empty means any domain.">
        <input className="input" value={s.signup_domains} onChange={(e) => set("signup_domains", e.target.value)} /></Field>
      <h3 className="pt-2 font-semibold">Limits</h3>
      <div className="grid grid-cols-2 gap-3">
        <Field label="Workspaces each user can own" help="0 means no limit"><input className="input" type="number" min={0} value={s.max_workspaces_per_user} onChange={(e) => set("max_workspaces_per_user", e.target.value)} /></Field>
        <Field label="Channels per workspace" help="0 means no limit"><input className="input" type="number" min={0} value={s.max_channels_per_workspace} onChange={(e) => set("max_channels_per_workspace", e.target.value)} /></Field>
        <Field label="Plans" help="Comma separated names"><input className="input" value={s.plans} onChange={(e) => set("plans", e.target.value)} /></Field>
        <Field label="Plan for new workspaces"><input className="input" value={s.default_plan} onChange={(e) => set("default_plan", e.target.value)} /></Field>
      </div>
      <h3 className="pt-2 font-semibold">Messages to everyone</h3>
      <Field label="Announcement banner" help="Shown at the top of every page. Leave empty to hide."><input className="input" value={s.announcement} onChange={(e) => set("announcement", e.target.value)} /></Field>
      <Toggle checked={s.maintenance_mode} onChange={(v) => set("maintenance_mode", v)} label="Maintenance mode (people can look but not change anything)" />
      <Field label="Maintenance message"><input className="input" value={s.maintenance_message} onChange={(e) => set("maintenance_message", e.target.value)} /></Field>
      <Field label="Support email"><input className="input" value={s.support_email} onChange={(e) => set("support_email", e.target.value)} /></Field>
      <button className="btn-primary" onClick={() => act(() => put("/api/admin/settings", s), "Settings saved")}>Save settings</button>
    </div>
  );
}

function System() {
  const act = useAct();
  const q = useQuery({ queryKey: ["admin", "system"], queryFn: () => get("/api/admin/system"), refetchInterval: 15000 });
  const d = q.data;
  if (!d) return <Spinner />;
  const Row = ({ k, v, bad }: { k: string; v: ReactNode; bad?: boolean }) => (
    <div className="flex justify-between border-b border-stone-100 py-2 text-sm"><span className="text-stone-500">{k}</span><span className={bad ? "text-red-600" : ""}>{v}</span></div>);
  return (
    <div className="grid gap-4 md:grid-cols-2">
      <div className="card p-4">
        <h3 className="mb-2 font-semibold">Server</h3>
        <Row k="Version" v={d.version} /><Row k="Mode" v={d.environment} /><Row k="Address" v={d.public_url} />
        <Row k="Database" v={`${d.database.kind}, ${d.database.ok ? "working" : "not reachable"}`} bad={!d.database.ok} />
        <Row k="Media storage" v={d.storage} />
        <Row k="Secret key" v={d.secret_key_is_default ? "still the default, change it" : "set"} bad={d.secret_key_is_default} />
        <Row k="Admin emails" v={d.admin_emails_set ? "set" : "not set"} />
        <Row k="Built-in AI" v={d.default_ai ? "on" : "off"} /><Row k="Workspaces with their own AI" v={d.workspaces_with_ai} />
        <Row k="Video scorer" v={d.neuro_scorer ? "connected" : "not connected"} />
      </div>
      <div className="card p-4">
        <h3 className="mb-2 font-semibold">Background jobs</h3>
        <Row k="Host" v={d.host === "vercel" ? "Vercel" : "Own server"} />
        <Row k="Running" v={d.scheduler.enabled ? `every ${d.scheduler.interval_seconds} seconds` : d.scheduler.cron ? "by the timer (cron)" : "off"}
          bad={!d.scheduler.enabled && !d.scheduler.cron} />
        <Row k="Last run" v={when(d.scheduler.last_tick) || "not yet"} />
        <Row k="Started by" v={d.scheduler.source || "not yet"} />
        <Row k="Last error" v={d.scheduler.last_error ? `${d.scheduler.last_error} (${when(d.scheduler.last_error_at)})` : "none"} bad={!!d.scheduler.last_error} />
        <button className="btn-light mt-3" onClick={() => act(() => post("/api/admin/system/run-jobs"), "Publishing and syncing done")}><RefreshCw className="h-4 w-4" /> Run now</button>
        <h3 className="mb-2 mt-5 font-semibold">Platform app keys</h3>
        {Object.entries(d.platform_keys).map(([k, v]) => <Row key={k} k={k.replace("_", " and ")} v={v ? "set" : "not set"} />)}
      </div>
    </div>
  );
}

export default function Admin() {
  const [tab, setTab] = useState<string>(() => new URLSearchParams(location.search).get("tab") || "overview");
  const pick = (k: string) => { setTab(k); history.replaceState(null, "", `?tab=${k}`); };
  return (
    <>
      <PageHeader title="Admin console" sub="Everything on this Postwell server: people, workspaces, channels, posts, sales and settings." />
      <div className="mb-5 flex flex-wrap gap-1">
        {TABS.map(([k, l]) => <button key={k} className={clsx("tab", tab === k && "tab-on")} onClick={() => pick(k)}>{l}</button>)}
      </div>
      {tab === "overview" && <Overview />}
      {tab === "users" && <Users />}
      {tab === "workspaces" && <Workspaces />}
      {tab === "channels" && <Channels />}
      {tab === "posts" && <Posts />}
      {tab === "problems" && <Problems />}
      {tab === "orders" && <Orders />}
      {tab === "keys" && <AllKeys />}
      {tab === "audit" && <Audit />}
      {tab === "settings" && <PlatformSettings />}
      {tab === "system" && <System />}
    </>
  );
}
