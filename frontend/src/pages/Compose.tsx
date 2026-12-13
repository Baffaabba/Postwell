import { useEffect, useMemo, useRef, useState } from "react";
import { useNavigate, useParams, useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Image as ImageIcon, Sparkles, Send, Clock, Save, Trash2, Wand2, Check, X } from "lucide-react";
import clsx from "clsx";
import { get, post, put, uploadMedia } from "../lib/api";
import { toLocalInput } from "../lib/format";
import type { Account, Media, Post, Provider } from "../lib/types";
import { PageHeader, Spinner, Toggle, useToast } from "../components/ui";
import { ProviderIcon } from "../components/ProviderIcon";

type Score = { score: number; verdict: string; checks: { ok: boolean; label: string; tip: string }[] };

export function HookScore({ text, platform }: { text: string; platform: string }) {
  const [score, setScore] = useState<Score | null>(null);
  useEffect(() => {
    if (!text.trim()) { setScore(null); return; }
    const t = setTimeout(() => post<Score>("/api/playbook/score", { text, platform }).then(setScore).catch(() => {}), 400);
    return () => clearTimeout(t);
  }, [text, platform]);
  if (!score) return <p className="text-sm text-stone-500">Write your first line to see how strong the hook is.</p>;
  const color = score.score >= 80 ? "text-green-700" : score.score >= 60 ? "text-amber-600" : "text-red-600";
  return (
    <div>
      <div className="flex items-baseline gap-2"><span className={clsx("text-3xl font-semibold", color)}>{score.score}</span><span className="text-sm text-stone-500">{score.verdict}</span></div>
      <ul className="mt-2 space-y-1.5 text-sm">
        {score.checks.map((c) => (
          <li key={c.label} className="flex gap-2">
            {c.ok ? <Check className="mt-0.5 h-4 w-4 shrink-0 text-green-600" /> : <X className="mt-0.5 h-4 w-4 shrink-0 text-red-500" />}
            <span>{c.ok ? c.label : <span className="text-stone-700">{c.tip}</span>}</span>
          </li>
        ))}
      </ul>
    </div>
  );
}

export function AIHelper({ topic, platform, onPick }: { topic: string; platform: string; onPick: (s: string) => void }) {
  const toast = useToast();
  const [kind, setKind] = useState("hooks");
  const [about, setAbout] = useState("");
  const [items, setItems] = useState<string[]>([]);
  const [source, setSource] = useState("");
  const [busy, setBusy] = useState(false);
  const run = async () => {
    setBusy(true);
    try {
      const r = await post("/api/ai/generate", { kind, topic: about || topic || "our product", platform });
      setItems(r.items);
      setSource(r.source);
    } catch (e: any) { toast(e.message, true); }
    setBusy(false);
  };
  return (
    <div className="space-y-3">
      <div className="flex flex-wrap gap-1">
        {[["hooks", "Hooks"], ["caption", "Captions"], ["hashtags", "Hashtags"], ["script", "Video script"], ["rewrite", "Rewrite"]].map(([k, l]) => (
          <button key={k} className={clsx("tab", kind === k && "tab-on")} onClick={() => setKind(k)}>{l}</button>
        ))}
      </div>
      <textarea className="input" rows={2} placeholder={kind === "rewrite" ? "Uses your post text" : "What is it about? e.g. ankara bags for Sallah"} value={about} onChange={(e) => setAbout(e.target.value)} />
      <button className="btn-light w-full" onClick={run} disabled={busy}>{busy ? <Spinner /> : <Wand2 className="h-4 w-4" />}Suggest</button>
      {source === "library" && <p className="text-xs text-stone-500">From the built-in hook library. Turn on AI in Settings for custom writing.</p>}
      <ul className="space-y-2">
        {items.map((it, i) => (
          <li key={i} className="group rounded-lg border border-stone-200 p-2 text-sm">
            <p className="whitespace-pre-wrap">{it}</p>
            <button className="mt-1 text-xs font-medium text-brand-700" onClick={() => onPick(it)}>Use this</button>
          </li>
        ))}
      </ul>
    </div>
  );
}

export default function Compose() {
  const { id } = useParams();
  const [params] = useSearchParams();
  const nav = useNavigate();
  const qc = useQueryClient();
  const toast = useToast();
  const fileRef = useRef<HTMLInputElement>(null);
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => get<Account[]>("/api/accounts") });
  const providers = useQuery({ queryKey: ["providers"], queryFn: () => get<Provider[]>("/api/providers") });
  const library = useQuery({ queryKey: ["media"], queryFn: () => get<Media[]>("/api/media") });
  const existing = useQuery({ queryKey: ["post", id], queryFn: () => get<Post>(`/api/posts/${id}`), enabled: !!id });

  const [content, setContent] = useState(params.get("text") || "");
  const [selected, setSelected] = useState<number[]>([]);
  const [custom, setCustom] = useState<Record<number, string>>({});
  const [customOn, setCustomOn] = useState<Record<number, boolean>>({});
  const [media, setMedia] = useState<Media[]>([]);
  const [firstComment, setFirstComment] = useState("");
  const [campaign, setCampaign] = useState("");
  const [trackLinks, setTrackLinks] = useState(true);
  const [when, setWhen] = useState(() => { const d = params.get("date"); if (!d) return ""; const x = new Date(d); x.setHours(10, 0, 0, 0); return toLocalInput(x); });
  const [busy, setBusy] = useState("");
  const [side, setSide] = useState<"hook" | "ai">("hook");
  const [showLib, setShowLib] = useState(false);

  useEffect(() => {
    const p = existing.data;
    if (!p) return;
    setContent(p.content);
    setSelected(p.targets.map((t) => t.account_id));
    const c: Record<number, string> = {}, on: Record<number, boolean> = {};
    p.targets.forEach((t) => { if (t.custom_content !== null) { c[t.account_id] = t.custom_content; on[t.account_id] = true; } });
    setCustom(c); setCustomOn(on);
    setMedia(p.media || []);
    setFirstComment(p.first_comment);
    setCampaign(p.campaign);
    setTrackLinks(p.track_links);
    if (p.scheduled_at) setWhen(toLocalInput(new Date(p.scheduled_at)));
  }, [existing.data]);

  useEffect(() => {
    if (!id && accounts.data && selected.length === 0) setSelected(accounts.data.filter((a) => a.is_active).map((a) => a.id));
  }, [accounts.data]); // eslint-disable-line

  const pmap = useMemo(() => Object.fromEntries((providers.data || []).map((p) => [p.key, p])), [providers.data]);
  const active = (accounts.data || []).filter((a) => a.is_active && pmap[a.provider]?.can_publish !== false);
  const firstPlatform = (accounts.data || []).find((a) => a.id === selected[0])?.provider || "general";

  const config = useQuery({ queryKey: ["config"], queryFn: () => get("/api/config") });
  const upload = async (files: FileList | null) => {
    if (!files) return;
    setBusy("upload");
    for (const f of Array.from(files)) {
      try { const r = await uploadMedia<Media>(f, !!config.data?.direct_upload); setMedia((m) => [...m, r]); }
      catch (e: any) { toast(e.message, true); }
    }
    qc.invalidateQueries({ queryKey: ["media"] });
    setBusy("");
  };

  const save = async (action: "draft" | "schedule" | "now") => {
    const body = {
      content, account_ids: selected, media_ids: media.map((m) => m.id), first_comment: firstComment, campaign,
      track_links: trackLinks, action,
      custom: Object.fromEntries(selected.filter((s) => customOn[s] && custom[s]).map((s) => [s, custom[s]])),
      scheduled_at: action === "schedule" && when ? new Date(when).toISOString() : null,
    };
    if (action !== "draft") {
      const checks = await post<any[]>("/api/posts/validate", body);
      const bad = checks.filter((c) => !c.ok);
      if (bad.length) { toast(bad.map((b) => b.problem).join(". "), true); return; }
    }
    setBusy(action);
    try {
      const r = id ? await put<Post>(`/api/posts/${id}`, body) : await post<Post>("/api/posts", body);
      qc.invalidateQueries({ queryKey: ["posts"] });
      toast(r.status === "pending_approval" ? "Sent for approval" : action === "now" ? "Publishing now" : action === "schedule" ? "Scheduled" : "Draft saved");
      nav("/posts");
    } catch (e: any) { toast(e.message, true); }
    setBusy("");
  };

  return (
    <>
      <PageHeader title={id ? "Edit post" : "Create post"} sub="Write once, fit it to each platform, and post everywhere." />
      <div className="grid gap-6 lg:grid-cols-[1fr_340px]">
        <div className="space-y-4">
          <div className="card p-4">
            <p className="label">Post to</p>
            {active.length === 0 ? <p className="text-sm text-stone-500">Connect a channel first on the Channels page.</p> : (
              <div className="flex flex-wrap gap-2">
                {active.map((a) => {
                  const on = selected.includes(a.id);
                  return (
                    <button key={a.id} onClick={() => setSelected(on ? selected.filter((x) => x !== a.id) : [...selected, a.id])}
                      className={clsx("flex items-center gap-2 rounded-full border px-3 py-1.5 text-sm", on ? "border-brand-600 bg-brand-50" : "border-stone-300 opacity-60")}>
                      <ProviderIcon provider={a.provider} size="sm" />{a.name}
                    </button>
                  );
                })}
              </div>
            )}
          </div>

          <div className="card p-4">
            <textarea className="input min-h-48 text-base" placeholder="Start with a strong first line. That is your hook." value={content} onChange={(e) => setContent(e.target.value)} />
            <div className="mt-2 flex flex-wrap gap-2">
              {selected.map((sid) => {
                const a = accounts.data?.find((x) => x.id === sid);
                const max = a ? pmap[a.provider]?.max_chars : null;
                const len = (customOn[sid] ? custom[sid] || "" : content).length;
                return a ? (
                  <span key={sid} className={clsx("chip", max && len > max ? "bg-red-100 text-red-700" : "bg-stone-100 text-stone-600")}>
                    <ProviderIcon provider={a.provider} size="sm" />{len}{max ? `/${max}` : ""}
                  </span>
                ) : null;
              })}
            </div>
            <div className="mt-4 flex flex-wrap items-center gap-2">
              <input ref={fileRef} type="file" accept="image/*,video/*" multiple hidden onChange={(e) => upload(e.target.files)} />
              <button className="btn-light" onClick={() => fileRef.current?.click()} disabled={busy === "upload"}>{busy === "upload" ? <Spinner /> : <ImageIcon className="h-4 w-4" />}Add photo or video</button>
              <button className="btn-ghost" onClick={() => setShowLib(!showLib)}>From library</button>
            </div>
            {showLib && (
              <div className="mt-3 grid grid-cols-4 gap-2 sm:grid-cols-6">
                {library.data?.map((m) => (
                  <button key={m.id} onClick={() => !media.find((x) => x.id === m.id) && setMedia([...media, m])} className="aspect-square overflow-hidden rounded-lg border border-stone-200">
                    {m.kind === "video" ? <video src={m.url} className="h-full w-full object-cover" /> : <img src={m.url} className="h-full w-full object-cover" alt="" />}
                  </button>
                ))}
              </div>
            )}
            {media.length > 0 && (
              <div className="mt-3 flex flex-wrap gap-2">
                {media.map((m) => (
                  <div key={m.id} className="relative h-24 w-24 overflow-hidden rounded-lg border border-stone-200">
                    {m.kind === "video" ? <video src={m.url} className="h-full w-full object-cover" /> : <img src={m.url} className="h-full w-full object-cover" alt="" />}
                    <button className="absolute right-1 top-1 rounded bg-white/90 p-0.5" onClick={() => setMedia(media.filter((x) => x.id !== m.id))}><Trash2 className="h-3.5 w-3.5" /></button>
                  </div>
                ))}
              </div>
            )}
          </div>

          {selected.length > 1 && (
            <div className="card space-y-3 p-4">
              <p className="label">Change the text for one platform</p>
              {selected.map((sid) => {
                const a = accounts.data?.find((x) => x.id === sid);
                if (!a) return null;
                return (
                  <div key={sid}>
                    <div className="flex items-center gap-2"><ProviderIcon provider={a.provider} size="sm" /><span className="text-sm">{a.name}</span>
                      <span className="ml-auto"><Toggle checked={!!customOn[sid]} onChange={(v) => { setCustomOn({ ...customOn, [sid]: v }); if (v && !custom[sid]) setCustom({ ...custom, [sid]: content }); }} /></span></div>
                    {customOn[sid] && <textarea className="input mt-2" rows={3} value={custom[sid] || ""} onChange={(e) => setCustom({ ...custom, [sid]: e.target.value })} />}
                  </div>
                );
              })}
            </div>
          )}

          <div className="card grid gap-4 p-4 sm:grid-cols-2">
            <label><span className="label">First comment</span><input className="input" placeholder="Optional. Good place for links or hashtags." value={firstComment} onChange={(e) => setFirstComment(e.target.value)} /></label>
            <label><span className="label">Campaign</span><input className="input" placeholder="e.g. sallah-sale" value={campaign} onChange={(e) => setCampaign(e.target.value)} /></label>
            <label><span className="label">Post at</span><input type="datetime-local" className="input" value={when} onChange={(e) => setWhen(e.target.value)} /></label>
            <div className="flex items-end"><Toggle checked={trackLinks} onChange={setTrackLinks} label="Track link clicks and sales" /></div>
          </div>

          <div className="flex flex-wrap gap-2">
            <button className="btn-primary" onClick={() => save("now")} disabled={!!busy || !selected.length}>{busy === "now" ? <Spinner /> : <Send className="h-4 w-4" />}Post now</button>
            <button className="btn-light" onClick={() => save("schedule")} disabled={!!busy || !when || !selected.length}><Clock className="h-4 w-4" />Schedule</button>
            <button className="btn-ghost" onClick={() => save("draft")} disabled={!!busy}><Save className="h-4 w-4" />Save draft</button>
          </div>
        </div>

        <aside className="space-y-4">
          <div className="card p-4">
            <div className="mb-3 flex gap-1">
              <button className={clsx("tab", side === "hook" && "tab-on")} onClick={() => setSide("hook")}>Hook check</button>
              <button className={clsx("tab", side === "ai" && "tab-on")} onClick={() => setSide("ai")}><Sparkles className="mr-1 inline h-4 w-4" />Ideas</button>
            </div>
            {side === "hook" ? <HookScore text={customOn[selected[0]] ? custom[selected[0]] || "" : content} platform={firstPlatform} />
              : <AIHelper topic={content} platform={firstPlatform} onPick={(s) => setContent(content ? `${s}\n\n${content}` : s)} />}
          </div>
          <div className="card p-4 text-sm text-stone-600">
            <p className="mb-2 font-medium text-stone-900">Quick reminders</p>
            <ul className="list-disc space-y-1 pl-4">
              <li>First line or first 3 seconds decide if people stay.</li>
              <li>One idea per post, one clear call to action.</li>
              <li>Video: vertical, captions on, cut every pause.</li>
              <li>Instagram needs a photo or video. TikTok and YouTube need video.</li>
            </ul>
          </div>
        </aside>
      </div>
    </>
  );
}
