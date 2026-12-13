import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Archive, Ban, Check, MessageSquareReply, Send, ShoppingBag, Sparkles, Mail, ExternalLink, RefreshCw } from "lucide-react";
import clsx from "clsx";
import { get, patch, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { when } from "../lib/format";
import type { Account, InboxItem, Reply, SavedReply } from "../lib/types";
import { Empty, PageHeader, Spinner, StatusChip, useToast } from "../components/ui";
import { ProviderIcon } from "../components/ProviderIcon";
import { OrderModal } from "./Sales";

interface Detail {
  item: InboxItem; thread: InboxItem[]; replies: Reply[];
  contact: { id: number; name: string; handle: string; stage: string; phone: string; notes: string; tags: string[] } | null;
  post: { post_id: number; url: string; text: string } | null;
}

const VIEWS: [string, string][] = [["open", "Open"], ["pending", "Needs approval"], ["replied", "Replied"], ["closed", "Done"], ["spam", "Spam"], ["all", "All"]];
const INTENT_LABEL: Record<string, string> = {
  price: "Asking price", order: "Wants to order", delivery: "Delivery", availability: "In stock?", complaint: "Complaint",
  refund: "Refund", greeting: "Greeting", praise: "Praise",
};

function Conversation({ id, onDone }: { id: number; onDone: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const d = useQuery({ queryKey: ["inbox-item", id], queryFn: () => get<Detail>(`/api/inbox/${id}`) });
  const saved = useQuery({ queryKey: ["saved-replies"], queryFn: () => get<SavedReply[]>("/api/saved-replies") });
  const [text, setText] = useState("");
  const [busy, setBusy] = useState("");
  const [picker, setPicker] = useState(false);
  const [suggestions, setSuggestions] = useState<{ source: string; items: string[]; note?: string } | null>(null);
  const [edits, setEdits] = useState<Record<number, string>>({});
  const [orderOpen, setOrderOpen] = useState(false);
  useEffect(() => { setText(""); setSuggestions(null); setPicker(false); }, [id]);

  const refresh = () => { qc.invalidateQueries({ queryKey: ["inbox"] }); qc.invalidateQueries({ queryKey: ["inbox-item", id] }); qc.invalidateQueries({ queryKey: ["inbox-counts"] }); };
  const run = async (name: string, fn: () => Promise<any>, done?: string) => {
    setBusy(name);
    try { await fn(); if (done) toast(done); refresh(); return true; } catch (e: any) { toast(e.message, true); return false; } finally { setBusy(""); }
  };
  if (d.isLoading || !d.data) return <div className="p-6"><Spinner /></div>;
  const { item, thread, contact } = d.data;
  const pending = d.data.replies.filter((r) => r.status === "pending_approval");
  const canPrivate = item.kind === "comment" && ["facebook", "instagram", "demo"].includes(item.provider);

  const filtered = (saved.data || []).filter((s) => !text.startsWith("/") || s.shortcut.startsWith(text.slice(1)) || s.title.toLowerCase().includes(text.slice(1).toLowerCase()));

  return (
    <div className="flex h-full flex-col">
      <div className="flex flex-wrap items-center gap-2 border-b border-stone-200 p-4">
        <ProviderIcon provider={item.provider} />
        <div className="min-w-0 flex-1">
          <p className="truncate font-medium">{item.author_name || item.author_handle || "Someone"}</p>
          <p className="truncate text-xs text-stone-500">{item.kind} on {item.account_name}{item.author_handle ? ` · @${item.author_handle.replace(/^@/, "")}` : ""}</p>
        </div>
        {item.intent && <span className="chip bg-amber-50 text-amber-800">{INTENT_LABEL[item.intent] || item.intent}</span>}
        <StatusChip status={item.status} />
        {can("editor") && <>
          <button className="btn-ghost p-1.5" title="Mark done" onClick={() => run("close", () => patch(`/api/inbox/${id}`, { status: "closed" }), "Marked done").then(onDone)}><Archive className="h-4 w-4" /></button>
          <button className="btn-ghost p-1.5" title="Mark as spam" onClick={() => run("spam", () => patch(`/api/inbox/${id}`, { status: "spam" }), "Moved to spam").then(onDone)}><Ban className="h-4 w-4" /></button>
        </>}
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto bg-stone-50 p-4">
        {d.data.post && (
          <div className="rounded-lg border border-stone-200 bg-white p-3 text-xs text-stone-600">
            <p className="mb-1 font-medium text-stone-500">On your post</p>
            <p className="line-clamp-2">{d.data.post.text}</p>
            {d.data.post.url && <a className="mt-1 inline-flex items-center gap-1 text-brand-700" href={d.data.post.url} target="_blank" rel="noreferrer">Open post <ExternalLink className="h-3 w-3" /></a>}
          </div>
        )}
        {thread.map((m) => (
          <div key={m.id} className={clsx("flex", m.is_outgoing ? "justify-end" : "justify-start")}>
            <div className={clsx("max-w-[80%] rounded-2xl px-3.5 py-2 text-sm", m.is_outgoing ? "bg-brand-600 text-white" : "bg-white shadow-sm", m.id === item.id && "ring-2 ring-brand-300")}>
              <p className="whitespace-pre-wrap">{m.text}</p>
              <p className={clsx("mt-1 text-[11px]", m.is_outgoing ? "text-white/70" : "text-stone-400")}>{when(m.received_at)}</p>
            </div>
          </div>
        ))}
        {d.data.replies.filter((r) => r.status === "failed").map((r) => (
          <p key={r.id} className="text-right text-xs text-red-600">Not sent: {r.error}</p>
        ))}
      </div>

      {pending.length > 0 && (
        <div className="space-y-2 border-t border-amber-200 bg-amber-50 p-4">
          <p className="text-sm font-medium text-amber-900">Reply waiting for your OK</p>
          {pending.map((r) => (
            <div key={r.id}>
              <textarea className="input bg-white" rows={2} value={edits[r.id] ?? r.text} onChange={(e) => setEdits({ ...edits, [r.id]: e.target.value })} />
              <div className="mt-2 flex gap-2">
                <button className="btn-primary py-1 text-xs" disabled={!!busy} onClick={() => run("ap", () => post(`/api/inbox/replies/${r.id}/approve`, { text: edits[r.id] ?? null }), "Sent")}><Check className="h-3.5 w-3.5" />Send it</button>
                <button className="btn-light py-1 text-xs" disabled={!!busy} onClick={() => run("dc", () => post(`/api/inbox/replies/${r.id}/discard`), "Discarded")}>Discard</button>
                <span className="ml-auto self-center text-xs text-amber-800">{r.source === "ai" ? "Written by AI" : "From a rule"}</span>
              </div>
            </div>
          ))}
        </div>
      )}

      {can("editor") && (
        <div className="relative border-t border-stone-200 bg-white p-4">
          {suggestions && (
            <div className="mb-3 space-y-2">
              {suggestions.note && <p className="text-xs text-stone-500">Showing your saved replies. {suggestions.note}</p>}
              {suggestions.items.map((s, i) => (
                <button key={i} className="block w-full rounded-lg border border-brand-200 bg-brand-50 p-2 text-left text-sm hover:border-brand-500" onClick={() => { setText(s); setSuggestions(null); }}>{s}</button>
              ))}
            </div>
          )}
          {(picker || text.startsWith("/")) && filtered.length > 0 && (
            <div className="absolute bottom-full left-4 right-4 mb-1 max-h-64 overflow-y-auto rounded-lg border border-stone-200 bg-white shadow-lg">
              {filtered.map((s) => (
                <button key={s.id} className="block w-full border-b border-stone-100 p-2.5 text-left hover:bg-stone-50" onClick={() => { setText(s.body.replace(/\{\{\s*(first_)?name\s*\}\}/g, (_, f) => f ? (item.author_name || "").split(" ")[0] : item.author_name || "")); setPicker(false); }}>
                  <p className="text-sm font-medium">{s.title}{s.shortcut && <span className="ml-2 text-xs text-stone-400">/{s.shortcut}</span>}</p>
                  <p className="line-clamp-1 text-xs text-stone-500">{s.body}</p>
                </button>
              ))}
            </div>
          )}
          <textarea className="input" rows={3} placeholder="Write a reply. Type / to pick a saved reply." value={text} onChange={(e) => setText(e.target.value)}
            onKeyDown={(e) => { if (e.key === "Enter" && (e.metaKey || e.ctrlKey) && text.trim()) document.getElementById("send-btn")?.click(); }} />
          <div className="mt-2 flex flex-wrap gap-2">
            <button id="send-btn" className="btn-primary" disabled={!text.trim() || !!busy} onClick={async () => { if (await run("send", () => post(`/api/inbox/${id}/reply`, { text }), "Sent")) setText(""); }}>{busy === "send" ? <Spinner /> : <Send className="h-4 w-4" />}Send</button>
            <button className="btn-light" onClick={() => setPicker(!picker)}><MessageSquareReply className="h-4 w-4" />Saved replies</button>
            <button className="btn-light" disabled={busy === "sug"} onClick={() => run("sug", async () => { const r = await post(`/api/inbox/${id}/suggest`); setSuggestions({ source: r.source, items: r.suggestions, note: r.source === "saved" ? "" : undefined }); })}>{busy === "sug" ? <Spinner /> : <Sparkles className="h-4 w-4" />}Suggest</button>
            {canPrivate && <button className="btn-ghost" disabled={!text.trim() || !!busy} title="Send as a private message instead of a public reply" onClick={async () => { if (await run("dm", () => post(`/api/inbox/${id}/private`, { text }), "Sent privately")) setText(""); }}><Mail className="h-4 w-4" />Send privately</button>}
            <button className="btn-ghost ml-auto" onClick={() => setOrderOpen(true)}><ShoppingBag className="h-4 w-4" />Record order</button>
          </div>
        </div>
      )}

      {contact && (
        <div className="border-t border-stone-200 bg-white px-4 py-3 text-xs text-stone-600">
          <span className="font-medium text-stone-900">{contact.name || contact.handle}</span> · <StatusChip status={contact.stage} />
          {contact.phone && <> · {contact.phone}</>}{contact.notes && <> · {contact.notes}</>}
        </div>
      )}

      <OrderModal open={orderOpen} onClose={() => setOrderOpen(false)} preset={{
        customer_name: item.author_name, contact_id: item.contact_id, source_provider: item.provider,
        source_account_id: item.account_id, source_inbox_item_id: item.id,
      }} />
    </div>
  );
}

export default function InboxPage() {
  const qc = useQueryClient();
  const toast = useToast();
  const [view, setView] = useState("open");
  const [account, setAccount] = useState("");
  const [kind, setKind] = useState("");
  const [q, setQ] = useState("");
  const [selected, setSelected] = useState<number | null>(null);
  const [checked, setChecked] = useState<number[]>([]);
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => get<Account[]>("/api/accounts") });
  const counts = useQuery({ queryKey: ["inbox-counts"], queryFn: () => get<Record<string, number>>("/api/inbox/counts"), refetchInterval: 30000 });
  const p = new URLSearchParams({ status: view === "pending" ? "all" : view, limit: "100" });
  if (view === "pending") p.set("has_pending", "true");
  if (account) p.set("account_id", account);
  if (kind) p.set("kind", kind);
  if (q) p.set("q", q);
  const items = useQuery({ queryKey: ["inbox", p.toString()], queryFn: () => get<InboxItem[]>(`/api/inbox?${p}`), refetchInterval: 30000 });

  const bulk = async (status: string) => {
    try { await post(`/api/inbox/bulk?status=${status}`, checked); setChecked([]); qc.invalidateQueries({ queryKey: ["inbox"] }); qc.invalidateQueries({ queryKey: ["inbox-counts"] }); toast("Updated"); }
    catch (e: any) { toast(e.message, true); }
  };
  const syncAll = async () => {
    for (const a of accounts.data || []) if (a.is_active) await post(`/api/accounts/${a.id}/sync`).catch(() => {});
    toast("Checking for new messages");
    setTimeout(() => qc.invalidateQueries({ queryKey: ["inbox"] }), 3000);
  };

  return (
    <>
      <PageHeader title="Inbox" sub="Comments, messages and mentions from every channel in one place."
        actions={<button className="btn-light" onClick={syncAll}><RefreshCw className="h-4 w-4" />Check now</button>} />
      <div className="mb-3 flex flex-wrap items-center gap-2">
        {VIEWS.map(([k, l]) => {
          const n = k === "pending" ? counts.data?.pending_approval : k !== "all" ? counts.data?.[k] : undefined;
          return <button key={k} className={clsx("tab", view === k && "tab-on")} onClick={() => { setView(k); setSelected(null); }}>{l}{n ? <span className="ml-1.5 rounded-full bg-stone-200 px-1.5 text-xs">{n}</span> : null}</button>;
        })}
        <select className="input ml-auto w-auto" value={account} onChange={(e) => setAccount(e.target.value)}>
          <option value="">All channels</option>
          {accounts.data?.map((a) => <option key={a.id} value={a.id}>{a.name}</option>)}
        </select>
        <select className="input w-auto" value={kind} onChange={(e) => setKind(e.target.value)}>
          <option value="">Everything</option><option value="comment">Comments</option><option value="message">Messages</option><option value="mention">Mentions</option>
        </select>
        <input className="input w-48" placeholder="Search" value={q} onChange={(e) => setQ(e.target.value)} />
      </div>
      <div className="card grid h-[calc(100vh-14rem)] min-h-[480px] overflow-hidden md:grid-cols-[360px_1fr]">
        <div className={clsx("flex flex-col border-r border-stone-200", selected && "hidden md:flex")}>
          {checked.length > 0 && (
            <div className="flex items-center gap-2 border-b border-stone-200 bg-stone-50 p-2 text-sm">
              <span>{checked.length} picked</span>
              <button className="btn-ghost py-1 text-xs" onClick={() => bulk("closed")}>Mark done</button>
              <button className="btn-ghost py-1 text-xs" onClick={() => bulk("spam")}>Spam</button>
              <button className="btn-ghost py-1 text-xs" onClick={() => bulk("open")}>Reopen</button>
            </div>
          )}
          <div className="flex-1 overflow-y-auto">
            {items.isLoading ? <div className="p-4"><Spinner /></div> : !items.data?.length ? <div className="p-6 text-center text-sm text-stone-500">Nothing here. Nice work.</div> :
              items.data.map((m) => (
                <div key={m.id} className={clsx("flex cursor-pointer gap-2 border-b border-stone-100 p-3 hover:bg-stone-50", selected === m.id && "bg-brand-50")} onClick={() => setSelected(m.id)}>
                  <input type="checkbox" className="mt-1" checked={checked.includes(m.id)} onClick={(e) => e.stopPropagation()} onChange={(e) => setChecked(e.target.checked ? [...checked, m.id] : checked.filter((x) => x !== m.id))} />
                  <ProviderIcon provider={m.provider} size="sm" />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-baseline gap-2">
                      <p className="truncate text-sm font-medium">{m.author_name || m.author_handle || "Someone"}</p>
                      <span className="ml-auto shrink-0 text-[11px] text-stone-400">{when(m.received_at)}</span>
                    </div>
                    <p className="line-clamp-2 text-sm text-stone-600">{m.text}</p>
                    <div className="mt-1 flex flex-wrap gap-1">
                      <span className="chip bg-stone-100 text-[10px]">{m.kind}</span>
                      {m.intent && <span className="chip bg-amber-50 text-[10px] text-amber-800">{INTENT_LABEL[m.intent] || m.intent}</span>}
                      {m.sentiment === "negative" && <span className="chip bg-red-50 text-[10px] text-red-700">upset</span>}
                      {m.pending_replies.length > 0 && <span className="chip bg-amber-100 text-[10px] text-amber-900">needs OK</span>}
                    </div>
                  </div>
                </div>
              ))}
          </div>
        </div>
        <div className={clsx("min-h-0", !selected && "hidden md:block")}>
          {selected ? (
            <>
              <button className="btn-ghost m-2 md:hidden" onClick={() => setSelected(null)}>Back</button>
              <Conversation id={selected} onDone={() => setSelected(null)} />
            </>
          ) : <div className="flex h-full items-center justify-center p-6"><Empty title="Pick a conversation">Replies you send go out on the same channel the message came from.</Empty></div>}
        </div>
      </div>
    </>
  );
}
