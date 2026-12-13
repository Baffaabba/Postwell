import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Bot, FlaskConical, Plus, Sparkles, Trash2, Zap } from "lucide-react";
import clsx from "clsx";
import { del, get, post, put } from "../lib/api";
import { useAuth } from "../lib/auth";
import type { Account, Rule, SavedReply } from "../lib/types";
import { Empty, Field, Modal, PageHeader, Spinner, Toggle, useToast } from "../components/ui";

const MATCH: Record<string, string> = {
  keyword_any: "Message has any of these words", keyword_all: "Message has all of these words", any: "Every message",
  first_message: "First message from a new person", regex: "Pattern (advanced)",
};
const WHEN: Record<string, string> = { always: "Any time", open_hours: "Only during business hours", closed_hours: "Only when you are closed" };
const ACTION: Record<string, string> = { text: "Reply with this text", saved_reply: "Reply with a saved reply", ai: "Let AI write the reply" };

const EMPTY_RULE: Partial<Rule> = {
  name: "", enabled: true, priority: 100, account_ids: [], kinds: [], match_type: "keyword_any", keywords: [], pattern: "",
  when: "always", action: "text", saved_reply_id: null, text: "", ai_mode: "suggest", cooldown_minutes: 60, also_dm: false, dm_text: "",
};

function RuleEditor({ rule, onClose }: { rule: Partial<Rule>; onClose: () => void }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [r, setR] = useState<Partial<Rule>>(rule);
  const [kw, setKw] = useState((rule.keywords || []).join(", "));
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => get<Account[]>("/api/accounts") });
  const saved = useQuery({ queryKey: ["saved-replies"], queryFn: () => get<SavedReply[]>("/api/saved-replies") });
  const set = (k: keyof Rule, v: any) => setR({ ...r, [k]: v });
  const toggleIn = (k: "kinds" | "account_ids", v: any) => {
    const list = (r[k] as any[]) || [];
    set(k, list.includes(v) ? list.filter((x) => x !== v) : [...list, v]);
  };
  const save = async () => {
    const body = { ...r, keywords: kw.split(",").map((s) => s.trim()).filter(Boolean) };
    try {
      if (r.id) await put(`/api/rules/${r.id}`, body); else await post("/api/rules", body);
      qc.invalidateQueries({ queryKey: ["rules"] }); toast("Rule saved"); onClose();
    } catch (e: any) { toast(e.message, true); }
  };
  return (
    <Modal open onClose={onClose} title={r.id ? "Edit rule" : "New auto reply rule"} wide>
      <div className="space-y-4">
        <Field label="Rule name"><input className="input" placeholder="e.g. Price questions" value={r.name} onChange={(e) => set("name", e.target.value)} /></Field>
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="When a message..."><select className="input" value={r.match_type} onChange={(e) => set("match_type", e.target.value)}>{Object.entries(MATCH).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
          <Field label="Time"><select className="input" value={r.when} onChange={(e) => set("when", e.target.value)}>{Object.entries(WHEN).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        </div>
        {r.match_type?.startsWith("keyword") && <Field label="Words" help="Separate with commas. English, Pidgin and Hausa all work, e.g. how much, price, nawa, farashi"><input className="input" value={kw} onChange={(e) => setKw(e.target.value)} /></Field>}
        {r.match_type === "regex" && <Field label="Pattern"><input className="input font-mono" value={r.pattern} onChange={(e) => set("pattern", e.target.value)} /></Field>}
        <div>
          <p className="label">Answer these</p>
          <div className="flex flex-wrap gap-2">
            {["comment", "message", "mention"].map((k) => <button key={k} className={clsx("chip border", (r.kinds || []).includes(k) ? "border-brand-600 bg-brand-50" : "border-stone-200")} onClick={() => toggleIn("kinds", k)}>{k}s</button>)}
            <span className="self-center text-xs text-stone-500">{(r.kinds || []).length ? "" : "None picked means all"}</span>
          </div>
        </div>
        <div>
          <p className="label">On these channels</p>
          <div className="flex flex-wrap gap-2">
            {accounts.data?.map((a) => <button key={a.id} className={clsx("chip border", (r.account_ids || []).includes(a.id) ? "border-brand-600 bg-brand-50" : "border-stone-200")} onClick={() => toggleIn("account_ids", a.id)}>{a.name}</button>)}
            <span className="self-center text-xs text-stone-500">{(r.account_ids || []).length ? "" : "None picked means all"}</span>
          </div>
        </div>
        <Field label="Then"><select className="input" value={r.action} onChange={(e) => set("action", e.target.value)}>{Object.entries(ACTION).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></Field>
        {r.action === "text" && <Field label="Reply" help="You can use {{first_name}}, {{name}}, {{handle}} and {{business}}"><textarea className="input" rows={3} value={r.text} onChange={(e) => set("text", e.target.value)} /></Field>}
        {r.action === "saved_reply" && <Field label="Saved reply"><select className="input" value={r.saved_reply_id ?? ""} onChange={(e) => set("saved_reply_id", e.target.value ? Number(e.target.value) : null)}><option value="">Pick one</option>{saved.data?.map((s) => <option key={s.id} value={s.id}>{s.title}</option>)}</select></Field>}
        {r.action === "ai" && (
          <Field label="AI mode" help="Complaints and refund requests always wait for you, whatever you pick.">
            <select className="input" value={r.ai_mode} onChange={(e) => set("ai_mode", e.target.value)}>
              <option value="suggest">Write a reply and wait for my OK</option><option value="auto">Send it right away when it is sure</option>
            </select>
          </Field>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Field label="Do not answer the same person again for (minutes)"><input className="input" type="number" value={r.cooldown_minutes} onChange={(e) => set("cooldown_minutes", Number(e.target.value))} /></Field>
          <Field label="Order" help="Lower numbers are checked first"><input className="input" type="number" value={r.priority} onChange={(e) => set("priority", Number(e.target.value))} /></Field>
        </div>
        <Toggle checked={!!r.also_dm} onChange={(v) => set("also_dm", v)} label="Also send a private message to people who comment (Facebook and Instagram)" />
        {r.also_dm && <Field label="Private message"><textarea className="input" rows={2} value={r.dm_text} onChange={(e) => set("dm_text", e.target.value)} /></Field>}
        <div className="flex items-center justify-between border-t border-stone-100 pt-4">
          <Toggle checked={!!r.enabled} onChange={(v) => set("enabled", v)} label="Rule is on" />
          <button className="btn-primary" onClick={save}>Save rule</button>
        </div>
      </div>
    </Modal>
  );
}

function Tester() {
  const [text, setText] = useState("Hi, how much is the small bag? Do you deliver to Kano?");
  const [kind, setKind] = useState("comment");
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  return (
    <div className="card p-4">
      <p className="mb-2 flex items-center gap-2 font-medium"><FlaskConical className="h-4 w-4" />Try a message</p>
      <textarea className="input" rows={3} value={text} onChange={(e) => setText(e.target.value)} />
      <div className="mt-2 flex gap-2">
        <select className="input w-auto" value={kind} onChange={(e) => setKind(e.target.value)}><option value="comment">Comment</option><option value="message">Message</option><option value="mention">Mention</option></select>
        <button className="btn-light" disabled={busy} onClick={async () => { setBusy(true); setRes(await post("/api/rules/test", { text, kind }).catch((e) => ({ error: e.message }))); setBusy(false); }}>{busy && <Spinner />}Test</button>
      </div>
      {res && (
        <div className="mt-3 rounded-lg bg-stone-50 p-3 text-sm">
          {res.error ? <p className="text-red-600">{res.error}</p> : res.matched ? <>
            <p className="text-xs text-stone-500">Rule "{res.rule}" would answer</p>
            <p className="mt-1 whitespace-pre-wrap">{res.reply}</p>
          </> : <p>No rule matches this. It stays in the inbox for you.</p>}
          {res.intent && <p className="mt-2 text-xs text-stone-500">Looks like: {res.intent}</p>}
        </div>
      )}
      <p className="mt-2 text-xs text-stone-500">Nothing is sent when you test.</p>
    </div>
  );
}

function SavedReplies() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const saved = useQuery({ queryKey: ["saved-replies"], queryFn: () => get<SavedReply[]>("/api/saved-replies") });
  const [edit, setEdit] = useState<Partial<SavedReply> | null>(null);
  const [tags, setTags] = useState("");
  const open = (s: Partial<SavedReply>) => { setEdit(s); setTags((s.tags || []).join(", ")); };
  const save = async () => {
    if (!edit) return;
    const body = { title: edit.title, body: edit.body, shortcut: edit.shortcut || "", tags: tags.split(",").map((t) => t.trim()).filter(Boolean) };
    try {
      if (edit.id) await put(`/api/saved-replies/${edit.id}`, body); else await post("/api/saved-replies", body);
      qc.invalidateQueries({ queryKey: ["saved-replies"] }); setEdit(null); toast("Saved");
    } catch (e: any) { toast(e.message, true); }
  };
  const starters = async () => {
    try { const r = await post<SavedReply[]>("/api/saved-replies/starters"); qc.invalidateQueries({ queryKey: ["saved-replies"] }); toast(`${r.length} starter replies added`); }
    catch (e: any) { toast(e.message, true); }
  };
  return (
    <div>
      <div className="mb-3 flex items-center justify-between">
        <p className="text-sm text-stone-500">Ready answers you pick from in the inbox, or type / to find.</p>
        {can("editor") && <div className="flex gap-2">
          <button className="btn-light" onClick={starters}><Sparkles className="h-4 w-4" />Add starter replies</button>
          <button className="btn-primary" onClick={() => open({ title: "", body: "", shortcut: "" })}><Plus className="h-4 w-4" />New</button>
        </div>}
      </div>
      {!saved.data?.length ? <Empty title="No saved replies yet">Add the starter set to get price, delivery, payment and thank you replies in English and Hausa.</Empty> : (
        <div className="grid gap-3 md:grid-cols-2">
          {saved.data.map((s) => (
            <button key={s.id} className="card p-3 text-left hover:border-brand-500" onClick={() => can("editor") && open(s)}>
              <div className="flex items-baseline gap-2"><p className="font-medium">{s.title}</p>{s.shortcut && <span className="text-xs text-stone-400">/{s.shortcut}</span>}<span className="ml-auto text-xs text-stone-400">used {s.use_count}x</span></div>
              <p className="mt-1 line-clamp-3 whitespace-pre-wrap text-sm text-stone-600">{s.body}</p>
            </button>
          ))}
        </div>
      )}
      <Modal open={!!edit} onClose={() => setEdit(null)} title={edit?.id ? "Edit saved reply" : "New saved reply"}>
        {edit && (
          <div className="space-y-3">
            <Field label="Title"><input className="input" value={edit.title} onChange={(e) => setEdit({ ...edit, title: e.target.value })} /></Field>
            <Field label="Reply" help="You can use {{first_name}}, {{name}}, {{handle}} and {{business}}"><textarea className="input" rows={5} value={edit.body} onChange={(e) => setEdit({ ...edit, body: e.target.value })} /></Field>
            <div className="grid grid-cols-2 gap-3">
              <Field label="Shortcut" help="Type /shortcut in the inbox"><input className="input" value={edit.shortcut} onChange={(e) => setEdit({ ...edit, shortcut: e.target.value })} /></Field>
              <Field label="Tags" help="e.g. price, delivery"><input className="input" value={tags} onChange={(e) => setTags(e.target.value)} /></Field>
            </div>
            <div className="flex justify-between">
              {edit.id ? <button className="btn-danger" onClick={async () => { if (confirm("Delete this saved reply?")) { await del(`/api/saved-replies/${edit.id}`); qc.invalidateQueries({ queryKey: ["saved-replies"] }); setEdit(null); } }}>Delete</button> : <span />}
              <button className="btn-primary" onClick={save}>Save</button>
            </div>
          </div>
        )}
      </Modal>
    </div>
  );
}

export default function Automation() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [tab, setTab] = useState("rules");
  const [edit, setEdit] = useState<Partial<Rule> | null>(null);
  const rules = useQuery({ queryKey: ["rules"], queryFn: () => get<Rule[]>("/api/rules") });
  const ai = useQuery({ queryKey: ["ai-settings"], queryFn: () => get("/api/ai/settings") });
  const flip = async (r: Rule) => {
    try { await put(`/api/rules/${r.id}`, { ...r, enabled: !r.enabled }); qc.invalidateQueries({ queryKey: ["rules"] }); }
    catch (e: any) { toast(e.message, true); }
  };
  return (
    <>
      <PageHeader title="Auto replies" sub="Answer common questions in seconds, day and night." />
      <div className="mb-4 flex gap-1">
        <button className={clsx("tab", tab === "rules" && "tab-on")} onClick={() => setTab("rules")}><Zap className="mr-1 inline h-4 w-4" />Rules</button>
        <button className={clsx("tab", tab === "saved" && "tab-on")} onClick={() => setTab("saved")}>Saved replies</button>
      </div>
      {tab === "saved" ? <SavedReplies /> : (
        <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
          <div className="space-y-3">
            {!ai.data?.enabled && !ai.data?.server_default && (
              <div className="card flex items-start gap-3 border-amber-200 bg-amber-50 p-3 text-sm">
                <Bot className="mt-0.5 h-5 w-5 text-amber-700" />
                <p>AI replies are off. Rules with fixed text and saved replies work without it. Turn on AI in Settings with a free key from Groq, OpenRouter or Google to let it answer in your words.</p>
              </div>
            )}
            {can("editor") && <button className="btn-primary" onClick={() => setEdit({ ...EMPTY_RULE })}><Plus className="h-4 w-4" />New rule</button>}
            {rules.isLoading ? <Spinner /> : !rules.data?.length ? <Empty title="No rules yet">Start with one for price questions, one for delivery and one for after hours.</Empty> :
              rules.data.map((r) => (
                <div key={r.id} className="card flex items-start gap-3 p-4">
                  <div className="min-w-0 flex-1 cursor-pointer" onClick={() => can("editor") && setEdit(r)}>
                    <p className="font-medium">{r.name}</p>
                    <p className="mt-1 text-sm text-stone-600">{MATCH[r.match_type]}{r.keywords.length ? `: ${r.keywords.join(", ")}` : ""}. {WHEN[r.when]}.</p>
                    <p className="mt-1 text-sm text-stone-500">{ACTION[r.action]}{r.action === "ai" ? (r.ai_mode === "auto" ? ", sends when sure" : ", waits for your OK") : ""}{r.action === "text" && r.text ? `: "${r.text.slice(0, 80)}${r.text.length > 80 ? "..." : ""}"` : ""}</p>
                    <p className="mt-1 text-xs text-stone-400">Answered {r.hits} times</p>
                  </div>
                  {can("editor") && <div className="flex items-center gap-1">
                    <Toggle checked={r.enabled} onChange={() => flip(r)} />
                    <button className="btn-ghost p-1.5 text-red-600" onClick={async () => { if (confirm("Delete this rule?")) { await del(`/api/rules/${r.id}`); qc.invalidateQueries({ queryKey: ["rules"] }); } }}><Trash2 className="h-4 w-4" /></button>
                  </div>}
                </div>
              ))}
          </div>
          <aside className="space-y-4"><Tester />
            <div className="card p-4 text-sm text-stone-600">
              <p className="mb-2 font-medium text-stone-900">Good habits</p>
              <ul className="list-disc space-y-1 pl-4">
                <li>Reply to comments within the first hour. Early replies push the post to more people.</li>
                <li>Move price and payment talk to private messages.</li>
                <li>Never auto send answers to complaints. Postwell keeps those for you.</li>
                <li>Fill your business facts in Settings so replies are accurate.</li>
              </ul>
            </div>
          </aside>
        </div>
      )}
      {edit && <RuleEditor rule={edit} onClose={() => setEdit(null)} />}
    </>
  );
}
