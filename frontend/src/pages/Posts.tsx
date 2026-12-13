import { useMemo, useRef, useState } from "react";
import { Link, useNavigate } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { CalendarDays, ChevronLeft, ChevronRight, Copy, ExternalLink, List, PenSquare, RotateCw, Trash2, Upload, Check, X } from "lucide-react";
import clsx from "clsx";
import { api, del, get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { num, when } from "../lib/format";
import type { Account, Post } from "../lib/types";
import { Empty, Modal, PageHeader, Spinner, StatusChip, useToast } from "../components/ui";
import { ProviderIcon } from "../components/ProviderIcon";

const FILTERS: [string, string][] = [
  ["", "All"], ["scheduled", "Scheduled"], ["pending_approval", "Waiting for approval"], ["draft", "Drafts"],
  ["published,partial", "Published"], ["failed,partial", "Problems"],
];

function postDate(p: Post) {
  return new Date(p.published_at || p.scheduled_at || p.created_at);
}

function PostRow({ p, accounts, onChange }: { p: Post; accounts: Record<number, Account>; onChange: () => void }) {
  const { can } = useAuth();
  const toast = useToast();
  const nav = useNavigate();
  const [busy, setBusy] = useState("");
  const act = async (name: string, fn: () => Promise<any>, done: string) => {
    setBusy(name);
    try { await fn(); toast(done); onChange(); } catch (e: any) { toast(e.message, true); }
    setBusy("");
  };
  const totals = p.targets.reduce((acc, t) => {
    for (const [k, v] of Object.entries(t.metrics || {})) acc[k] = (acc[k] || 0) + (v || 0);
    return acc;
  }, {} as Record<string, number>);
  const eng = (totals.likes || 0) + (totals.comments || 0) + (totals.shares || 0) + (totals.saves || 0);
  return (
    <div className="card p-4">
      <div className="flex flex-wrap items-start gap-3">
        <div className="min-w-0 flex-1">
          <div className="mb-1 flex flex-wrap items-center gap-2 text-xs text-stone-500">
            <StatusChip status={p.status} />
            {p.scheduled_at && !p.published_at && <span>Posts {new Date(p.scheduled_at).toLocaleString()}</span>}
            {p.published_at && <span>Posted {when(p.published_at)}</span>}
            {p.campaign && <span className="chip bg-stone-100">{p.campaign}</span>}
          </div>
          <p className="line-clamp-3 whitespace-pre-wrap text-sm">{p.content || <em className="text-stone-400">No text</em>}</p>
          {p.media.length > 0 && (
            <div className="mt-2 flex gap-1.5">
              {p.media.slice(0, 4).map((m) => m.kind === "video"
                ? <video key={m.id} src={m.url} className="h-12 w-12 rounded object-cover" />
                : <img key={m.id} src={m.url} alt="" className="h-12 w-12 rounded object-cover" />)}
            </div>
          )}
          <div className="mt-3 flex flex-wrap gap-2">
            {p.targets.map((t) => {
              const a = accounts[t.account_id];
              return (
                <span key={t.id} title={t.error || t.status} className={clsx("chip gap-1.5", t.status === "failed" ? "bg-red-50 text-red-700" : t.status === "published" ? "bg-green-50 text-green-800" : "bg-stone-100 text-stone-700")}>
                  {a && <ProviderIcon provider={a.provider} size="sm" />}{a?.name || "Removed channel"}
                  {t.url && <a href={t.url} target="_blank" rel="noreferrer"><ExternalLink className="h-3 w-3" /></a>}
                </span>
              );
            })}
          </div>
          {p.targets.filter((t) => t.error).map((t) => (
            <p key={t.id} className="mt-2 text-xs text-red-600">{accounts[t.account_id]?.name}: {t.error}</p>
          ))}
        </div>
        {(p.status === "published" || p.status === "partial") && (
          <div className="text-right text-sm">
            <p className="font-semibold">{num(eng)}</p><p className="text-xs text-stone-500">engagement</p>
            <p className="mt-1 font-semibold">{num(Math.max(totals.views || 0, totals.impressions || 0, totals.reach || 0))}</p><p className="text-xs text-stone-500">reach</p>
          </div>
        )}
      </div>
      {can("editor") && (
        <div className="mt-3 flex flex-wrap gap-1 border-t border-stone-100 pt-3">
          {p.status === "pending_approval" && can("admin") && <>
            <button className="btn-primary py-1 text-xs" disabled={!!busy} onClick={() => act("ok", () => post(`/api/posts/${p.id}/approve`), "Approved")}><Check className="h-3.5 w-3.5" />Approve</button>
            <button className="btn-light py-1 text-xs" disabled={!!busy} onClick={() => act("no", () => post(`/api/posts/${p.id}/reject`), "Sent back to drafts")}><X className="h-3.5 w-3.5" />Send back</button>
          </>}
          {!["published", "publishing"].includes(p.status) && <button className="btn-ghost py-1 text-xs" onClick={() => nav(`/compose/${p.id}`)}><PenSquare className="h-3.5 w-3.5" />Edit</button>}
          {["failed", "partial"].includes(p.status) && <button className="btn-ghost py-1 text-xs" disabled={!!busy} onClick={() => act("retry", () => post(`/api/posts/${p.id}/retry`), "Trying again")}>{busy === "retry" ? <Spinner /> : <RotateCw className="h-3.5 w-3.5" />}Try again</button>}
          <button className="btn-ghost py-1 text-xs" disabled={!!busy} onClick={() => act("dup", () => post(`/api/posts/${p.id}/duplicate`), "Copied as a draft")}><Copy className="h-3.5 w-3.5" />Copy</button>
          <button className="btn-ghost ml-auto py-1 text-xs text-red-600" disabled={!!busy} onClick={() => confirm("Delete this post from Postwell? Posts already on social media stay there.") && act("del", () => del(`/api/posts/${p.id}`), "Deleted")}><Trash2 className="h-3.5 w-3.5" />Delete</button>
        </div>
      )}
    </div>
  );
}

function Calendar({ posts, month, setMonth }: { posts: Post[]; month: Date; setMonth: (d: Date) => void }) {
  const nav = useNavigate();
  const first = new Date(month.getFullYear(), month.getMonth(), 1);
  const start = new Date(first);
  start.setDate(1 - ((first.getDay() + 6) % 7));
  const days = Array.from({ length: 42 }, (_, i) => { const d = new Date(start); d.setDate(start.getDate() + i); return d; });
  const byDay = useMemo(() => {
    const m: Record<string, Post[]> = {};
    posts.forEach((p) => { const k = postDate(p).toDateString(); (m[k] ||= []).push(p); });
    return m;
  }, [posts]);
  const today = new Date().toDateString();
  return (
    <div className="card overflow-hidden">
      <div className="flex items-center justify-between border-b border-stone-200 p-3">
        <button className="btn-ghost p-1" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() - 1, 1))}><ChevronLeft className="h-5 w-5" /></button>
        <p className="font-medium">{month.toLocaleDateString(undefined, { month: "long", year: "numeric" })}</p>
        <button className="btn-ghost p-1" onClick={() => setMonth(new Date(month.getFullYear(), month.getMonth() + 1, 1))}><ChevronRight className="h-5 w-5" /></button>
      </div>
      <div className="grid grid-cols-7 border-b border-stone-200 bg-stone-50 text-center text-xs font-medium text-stone-500">
        {["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"].map((d) => <div key={d} className="py-2">{d}</div>)}
      </div>
      <div className="grid grid-cols-7">
        {days.map((d) => {
          const items = byDay[d.toDateString()] || [];
          const other = d.getMonth() !== month.getMonth();
          return (
            <div key={d.toISOString()} className={clsx("min-h-24 border-b border-r border-stone-100 p-1.5", other && "bg-stone-50/60")}>
              <div className="flex items-center justify-between">
                <span className={clsx("text-xs", d.toDateString() === today ? "rounded-full bg-brand-600 px-1.5 text-white" : other ? "text-stone-400" : "text-stone-600")}>{d.getDate()}</span>
                <Link to={`/compose?date=${d.toISOString()}`} className="text-xs text-stone-300 hover:text-brand-700">+</Link>
              </div>
              <div className="mt-1 space-y-1">
                {items.slice(0, 3).map((p) => (
                  <button key={p.id} onClick={() => nav(`/compose/${p.id}`)} className={clsx("block w-full truncate rounded px-1 py-0.5 text-left text-[11px]",
                    p.status === "published" ? "bg-green-100 text-green-900" : p.status === "failed" ? "bg-red-100 text-red-800" : p.status === "pending_approval" ? "bg-amber-100 text-amber-900" : "bg-blue-100 text-blue-900")}>
                    {postDate(p).toLocaleTimeString(undefined, { hour: "2-digit", minute: "2-digit" })} {p.content}
                  </button>
                ))}
                {items.length > 3 && <p className="text-[11px] text-stone-500">+{items.length - 3} more</p>}
              </div>
            </div>
          );
        })}
      </div>
    </div>
  );
}

export default function Posts() {
  const qc = useQueryClient();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const [filter, setFilter] = useState("");
  const [view, setView] = useState<"list" | "calendar">("list");
  const [q, setQ] = useState("");
  const [month, setMonth] = useState(() => { const d = new Date(); return new Date(d.getFullYear(), d.getMonth(), 1); });
  const [importOpen, setImportOpen] = useState(false);
  const [importResult, setImportResult] = useState<{ created: number; errors: string[] } | null>(null);

  const params = new URLSearchParams();
  if (view === "list" && filter) params.set("status", filter);
  if (q) params.set("q", q);
  if (view === "calendar") {
    params.set("start", new Date(month.getFullYear(), month.getMonth() - 1, 20).toISOString());
    params.set("end", new Date(month.getFullYear(), month.getMonth() + 1, 10).toISOString());
    params.set("limit", "1000");
  }
  const posts = useQuery({ queryKey: ["posts", view, filter, q, month.toISOString()], queryFn: () => get<Post[]>(`/api/posts?${params}`) });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => get<Account[]>("/api/accounts") });
  const amap = Object.fromEntries((accounts.data || []).map((a) => [a.id, a]));
  const refresh = () => qc.invalidateQueries({ queryKey: ["posts"] });

  const doImport = async (f: File | undefined) => {
    if (!f) return;
    const form = new FormData();
    form.append("file", f);
    try { const r = await api("/api/posts/import", { method: "POST", form }); setImportResult(r); refresh(); }
    catch (e: any) { toast(e.message, true); }
  };

  return (
    <>
      <PageHeader title="Posts" sub="Everything you have posted, planned or drafted."
        actions={<>
          <button className="btn-light" onClick={() => { setImportResult(null); setImportOpen(true); }}><Upload className="h-4 w-4" />Import CSV</button>
          <Link to="/compose" className="btn-primary"><PenSquare className="h-4 w-4" />Create post</Link>
        </>} />
      <div className="mb-4 flex flex-wrap items-center gap-2">
        <div className="flex rounded-lg border border-stone-200 bg-white p-0.5">
          <button className={clsx("tab", view === "list" && "tab-on")} onClick={() => setView("list")}><List className="mr-1 inline h-4 w-4" />List</button>
          <button className={clsx("tab", view === "calendar" && "tab-on")} onClick={() => setView("calendar")}><CalendarDays className="mr-1 inline h-4 w-4" />Calendar</button>
        </div>
        {view === "list" && FILTERS.map(([k, l]) => <button key={k} className={clsx("tab", filter === k && "tab-on")} onClick={() => setFilter(k)}>{l}</button>)}
        <input className="input ml-auto max-w-56" placeholder="Search text" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      {posts.isLoading ? <Spinner /> : view === "calendar" ? <Calendar posts={posts.data || []} month={month} setMonth={setMonth} /> :
        posts.data?.length ? <div className="space-y-3">{posts.data.map((p) => <PostRow key={p.id} p={p} accounts={amap} onChange={refresh} />)}</div>
          : <Empty title="No posts here yet"><Link to="/compose" className="text-brand-700">Create your first post</Link></Empty>}

      <Modal open={importOpen} onClose={() => setImportOpen(false)} title="Import posts from a CSV file">
        <p className="text-sm text-stone-600">Use these column names in the first row:</p>
        <pre className="mt-2 overflow-x-auto rounded-lg bg-stone-100 p-3 text-xs">content,scheduled_at,channels,first_comment,campaign{"\n"}"New stock is in!",2026-12-20 18:30,instagram|facebook,,december-sale</pre>
        <p className="mt-2 text-xs text-stone-500">Times are in your workspace time zone. Leave channels empty to post to every active channel. Rows without a time become drafts.</p>
        <input ref={fileRef} type="file" accept=".csv,text/csv" hidden onChange={(e) => doImport(e.target.files?.[0])} />
        <button className="btn-primary mt-4" onClick={() => fileRef.current?.click()}><Upload className="h-4 w-4" />Choose file</button>
        {importResult && (
          <div className="mt-4 text-sm">
            <p className="font-medium">{importResult.created} posts added.</p>
            {importResult.errors.map((e) => <p key={e} className="text-red-600">{e}</p>)}
          </div>
        )}
      </Modal>
    </>
  );
}
