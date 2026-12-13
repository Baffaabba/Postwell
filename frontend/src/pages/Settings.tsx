import { useEffect, useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, Trash2 } from "lucide-react";
import clsx from "clsx";
import { del, get, patch, post, put } from "../lib/api";
import { useAuth } from "../lib/auth";
import { when } from "../lib/format";
import { Field, PageHeader, Spinner, Toggle, useToast } from "../components/ui";
import AccessKeys from "../components/AccessKeys";

const WEEK = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const WEEK_NAMES: Record<string, string> = { mon: "Monday", tue: "Tuesday", wed: "Wednesday", thu: "Thursday", fri: "Friday", sat: "Saturday", sun: "Sunday" };

function Business() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can, refresh } = useAuth();
  const ws = useQuery({ queryKey: ["workspace"], queryFn: () => get("/api/workspace") });
  const [f, setF] = useState<any>(null);
  useEffect(() => { if (ws.data) setF(ws.data); }, [ws.data]);
  if (!f) return <Spinner />;
  const hours = f.business_hours || {};
  const setDay = (d: string, v: string[] | null) => { const h = { ...hours }; if (v) h[d] = v; else delete h[d]; setF({ ...f, business_hours: h }); };
  const save = async () => {
    try {
      await patch("/api/workspace", { name: f.name, timezone: f.timezone, currency: f.currency, require_approval: f.require_approval, business_profile: f.business_profile, business_hours: f.business_hours });
      qc.invalidateQueries({ queryKey: ["workspace"] }); refresh(); toast("Saved");
    } catch (e: any) { toast(e.message, true); }
  };
  const ro = !can("admin");
  return (
    <div className="space-y-5">
      <div className="grid gap-3 sm:grid-cols-3">
        <Field label="Business name"><input className="input" disabled={ro} value={f.name} onChange={(e) => setF({ ...f, name: e.target.value })} /></Field>
        <Field label="Time zone"><input className="input" disabled={ro} value={f.timezone} onChange={(e) => setF({ ...f, timezone: e.target.value })} /></Field>
        <Field label="Currency"><input className="input" disabled={ro} value={f.currency} onChange={(e) => setF({ ...f, currency: e.target.value.toUpperCase() })} /></Field>
      </div>
      <Field label="Business facts" help="Prices, delivery areas and fees, payment methods, return policy, address. AI replies only use what you write here and in your products.">
        <textarea className="input" rows={7} disabled={ro} placeholder={"We sell handmade ankara bags in Kano.\nSmall bag 8,500 naira, big bag 14,000 naira.\nDelivery in Kano 1,500 naira, same day. Other states 3,500 naira, 2 to 4 days.\nPay by transfer or Paystack link. No refunds, exchange within 3 days."}
          value={f.business_profile} onChange={(e) => setF({ ...f, business_profile: e.target.value })} />
      </Field>
      <div>
        <p className="label">Business hours</p>
        <div className="space-y-1.5">
          {WEEK.map((d) => {
            const v = hours[d];
            return (
              <div key={d} className="flex items-center gap-3 text-sm">
                <span className="w-24">{WEEK_NAMES[d]}</span>
                <Toggle checked={!!v} onChange={(on) => !ro && setDay(d, on ? ["09:00", "18:00"] : null)} label={v ? "Open" : "Closed"} />
                {v && <>
                  <input type="time" className="input w-32" disabled={ro} value={v[0]} onChange={(e) => setDay(d, [e.target.value, v[1]])} />
                  <span>to</span>
                  <input type="time" className="input w-32" disabled={ro} value={v[1]} onChange={(e) => setDay(d, [v[0], e.target.value])} />
                </>}
              </div>
            );
          })}
        </div>
        <p className="mt-1 text-xs text-stone-500">Rules can answer differently when you are closed.</p>
      </div>
      <Toggle checked={!!f.require_approval} onChange={(v) => !ro && setF({ ...f, require_approval: v })} label="Posts by editors need an admin's OK before they go out" />
      {!ro && <div><button className="btn-primary" onClick={save}>Save</button></div>}
    </div>
  );
}

function Team() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can, session } = useAuth();
  const members = useQuery({ queryKey: ["members"], queryFn: () => get("/api/workspace/members") });
  const invites = useQuery({ queryKey: ["invites"], queryFn: () => get("/api/workspace/invites"), enabled: can("admin") });
  const [email, setEmail] = useState("");
  const [role, setRole] = useState("editor");
  const refresh = () => { qc.invalidateQueries({ queryKey: ["members"] }); qc.invalidateQueries({ queryKey: ["invites"] }); };
  const invite = async () => {
    try { const r = await post("/api/workspace/invites", { email, role }); setEmail(""); refresh(); navigator.clipboard?.writeText(r.link).catch(() => {}); toast("Invite link made and copied. Send it to them."); }
    catch (e: any) { toast(e.message, true); }
  };
  return (
    <div className="space-y-6">
      <div className="card divide-y divide-stone-100">
        {members.data?.map((m: any) => (
          <div key={m.user_id} className="flex items-center gap-3 p-3 text-sm">
            <div className="flex-1"><p className="font-medium">{m.name || m.email}</p><p className="text-xs text-stone-500">{m.email}</p></div>
            {can("admin") && m.user_id !== session?.user.id ? <>
              <select className="input w-auto" value={m.role} onChange={async (e) => { try { await patch(`/api/workspace/members/${m.user_id}`, { role: e.target.value }); refresh(); } catch (err: any) { toast(err.message, true); } }}>
                {["owner", "admin", "editor", "viewer"].map((r) => <option key={r}>{r}</option>)}
              </select>
              <button className="btn-ghost p-1.5 text-red-600" onClick={async () => { if (confirm(`Remove ${m.email}?`)) { try { await del(`/api/workspace/members/${m.user_id}`); refresh(); } catch (err: any) { toast(err.message, true); } } }}><Trash2 className="h-4 w-4" /></button>
            </> : <span className="chip bg-stone-100">{m.role}</span>}
          </div>
        ))}
      </div>
      {can("admin") && <>
        <div className="flex flex-wrap items-end gap-2">
          <Field label="Invite by email"><input className="input w-72" type="email" value={email} onChange={(e) => setEmail(e.target.value)} /></Field>
          <select className="input w-auto" value={role} onChange={(e) => setRole(e.target.value)}>{["admin", "editor", "viewer"].map((r) => <option key={r}>{r}</option>)}</select>
          <button className="btn-primary" disabled={!email} onClick={invite}>Make invite link</button>
        </div>
        <p className="text-xs text-stone-500">Owners and admins manage everything. Editors post and reply. Viewers only look.</p>
        {invites.data?.filter((i: any) => !i.accepted).map((i: any) => (
          <div key={i.id} className="flex items-center gap-2 text-sm">
            <span className="flex-1">{i.email} ({i.role}), made {when(i.created_at)}</span>
            <button className="btn-ghost p-1" onClick={() => { navigator.clipboard.writeText(i.link); toast("Copied"); }}><Copy className="h-4 w-4" /></button>
            <button className="btn-ghost p-1 text-red-600" onClick={async () => { await del(`/api/workspace/invites/${i.id}`); refresh(); }}><Trash2 className="h-4 w-4" /></button>
          </div>
        ))}
      </>}
    </div>
  );
}

const AI_PRESETS: [string, string, string][] = [
  ["Groq (free tier)", "https://api.groq.com/openai/v1", "llama-3.3-70b-versatile"],
  ["OpenRouter", "https://openrouter.ai/api/v1", "meta-llama/llama-3.3-70b-instruct:free"],
  ["Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai", "gemini-2.0-flash"],
  ["Ollama on your computer", "http://localhost:11434/v1", "llama3.1"],
];

function AISettings() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const s = useQuery({ queryKey: ["ai-settings"], queryFn: () => get("/api/ai/settings") });
  const [f, setF] = useState<any>(null);
  const [key, setKey] = useState("");
  const [busy, setBusy] = useState("");
  useEffect(() => { if (s.data) setF({ ...s.data, escalate: s.data.escalate_intents.join(", ") }); }, [s.data]);
  if (!f) return <Spinner />;
  const ro = !can("admin");
  const save = async () => {
    setBusy("save");
    try {
      await put("/api/ai/settings", { enabled: f.enabled, base_url: f.base_url, model: f.model, api_key: key ? key : null, tone: f.tone, extra_instructions: f.extra_instructions, max_reply_chars: Number(f.max_reply_chars), escalate_intents: f.escalate.split(",").map((x: string) => x.trim()).filter(Boolean) });
      setKey(""); qc.invalidateQueries({ queryKey: ["ai-settings"] }); toast("Saved");
    } catch (e: any) { toast(e.message, true); }
    setBusy("");
  };
  const test = async () => {
    setBusy("test");
    try { const r = await post("/api/ai/test"); toast(`It works. ${r.model} said: ${r.answer}`); } catch (e: any) { toast(e.message, true); }
    setBusy("");
  };
  return (
    <div className="space-y-4">
      <p className="text-sm text-stone-600">Postwell works with any service that speaks the OpenAI chat format. Several have free tiers. Your key is stored encrypted.</p>
      {f.server_default && <p className="rounded-lg bg-brand-50 p-3 text-sm text-brand-900">This server already has an AI service set up. Leave the fields empty to use it.</p>}
      <Toggle checked={f.enabled} onChange={(v) => !ro && setF({ ...f, enabled: v })} label="Use AI for reply suggestions and writing help" />
      <div className="flex flex-wrap gap-2">
        {AI_PRESETS.map(([n, u, m]) => <button key={n} className={clsx("chip border", f.base_url === u ? "border-brand-600 bg-brand-50" : "border-stone-200")} disabled={ro} onClick={() => setF({ ...f, base_url: u, model: m })}>{n}</button>)}
      </div>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Service address"><input className="input" disabled={ro} value={f.base_url} onChange={(e) => setF({ ...f, base_url: e.target.value })} /></Field>
        <Field label="Model"><input className="input" disabled={ro} value={f.model} onChange={(e) => setF({ ...f, model: e.target.value })} /></Field>
      </div>
      <Field label="Key" help={f.has_key ? "A key is saved. Type a new one to replace it." : "Paste the key from the service."}><input className="input" type="password" autoComplete="off" disabled={ro} value={key} onChange={(e) => setKey(e.target.value)} /></Field>
      <div className="grid gap-3 sm:grid-cols-2">
        <Field label="Tone"><input className="input" disabled={ro} value={f.tone} onChange={(e) => setF({ ...f, tone: e.target.value })} /></Field>
        <Field label="Longest reply (characters)"><input className="input" type="number" disabled={ro} value={f.max_reply_chars} onChange={(e) => setF({ ...f, max_reply_chars: e.target.value })} /></Field>
      </div>
      <Field label="Extra instructions" help="e.g. Reply in Hausa when the customer writes in Hausa. Never promise delivery dates."><textarea className="input" rows={3} disabled={ro} value={f.extra_instructions} onChange={(e) => setF({ ...f, extra_instructions: e.target.value })} /></Field>
      <Field label="Always wait for a person on these" help="Message types AI never answers by itself"><input className="input" disabled={ro} value={f.escalate} onChange={(e) => setF({ ...f, escalate: e.target.value })} /></Field>
      {!ro && <div className="flex gap-2">
        <button className="btn-primary" onClick={save} disabled={!!busy}>{busy === "save" && <Spinner />}Save</button>
        <button className="btn-light" onClick={test} disabled={!!busy}>{busy === "test" && <Spinner />}Test it</button>
      </div>}
    </div>
  );
}

function Account() {
  const toast = useToast();
  const { session, refresh } = useAuth();
  const [name, setName] = useState(session?.user.name || "");
  const [pw, setPw] = useState({ current_password: "", new_password: "" });
  const save = async () => {
    try { await patch("/api/auth/me", { name, ...(pw.new_password ? pw : {}) }); setPw({ current_password: "", new_password: "" }); refresh(); toast("Saved"); }
    catch (e: any) { toast(e.message, true); }
  };
  return (
    <div className="max-w-md space-y-3">
      <Field label="Your name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
      <Field label="Email"><input className="input" disabled value={session?.user.email} /></Field>
      <Field label="Current password"><input className="input" type="password" value={pw.current_password} onChange={(e) => setPw({ ...pw, current_password: e.target.value })} /></Field>
      <Field label="New password" help="At least 8 characters"><input className="input" type="password" value={pw.new_password} onChange={(e) => setPw({ ...pw, new_password: e.target.value })} /></Field>
      <button className="btn-primary" onClick={save}>Save</button>
    </div>
  );
}

function Activity() {
  const log = useQuery({ queryKey: ["activity"], queryFn: () => get("/api/workspace/activity") });
  return (
    <div className="card divide-y divide-stone-100 text-sm">
      {log.data?.map((a: any) => (
        <div key={a.id} className="flex gap-3 p-3"><span className="w-28 shrink-0 text-xs text-stone-500">{when(a.created_at)}</span><span className="w-40 shrink-0 font-mono text-xs">{a.action}</span><span className="flex-1 text-stone-600">{a.detail}</span></div>
      ))}
    </div>
  );
}

export default function SettingsPage() {
  const [tab, setTab] = useState("business");
  return (
    <>
      <PageHeader title="Settings" />
      <div className="mb-5 flex flex-wrap gap-1">
        {[["business", "Business"], ["team", "Team"], ["ai", "AI"], ["account", "My account"], ["keys", "Access keys"], ["activity", "Activity"]].map(([k, l]) => (
          <button key={k} className={clsx("tab", tab === k && "tab-on")} onClick={() => setTab(k)}>{l}</button>
        ))}
      </div>
      <div className="card p-5">
        {tab === "business" ? <Business /> : tab === "team" ? <Team /> : tab === "ai" ? <AISettings /> : tab === "account" ? <Account /> : tab === "keys" ? <AccessKeys /> : <Activity />}
      </div>
    </>
  );
}
