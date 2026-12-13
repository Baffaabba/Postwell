import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Link } from "react-router-dom";
import { Brain, Copy, PenSquare } from "lucide-react";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import clsx from "clsx";
import { get, post } from "../lib/api";
import type { Media } from "../lib/types";
import { PageHeader, Spinner, useToast } from "../components/ui";
import { AIHelper, HookScore } from "./Compose";

interface HookStyle { key: string; name: string; why: string; templates: string[]; example: string }
interface Rule { title: string; body: string }
interface Guide {
  hook_styles: HookStyle[]; video_rules: Rule[]; text_rules: Rule[]; post_formulas: string[];
  platforms: Record<string, { name: string; preview_chars?: number; max_chars?: number; hashtags?: string; tips: string[] }>;
}

function NeuroCheck() {
  const toast = useToast();
  const status = useQuery({ queryKey: ["neuro-status"], queryFn: () => get("/api/playbook/neuro/status") });
  const media = useQuery({ queryKey: ["media"], queryFn: () => get<Media[]>("/api/media"), enabled: !!status.data?.enabled });
  const [picked, setPicked] = useState<number | null>(null);
  const [res, setRes] = useState<any>(null);
  const [busy, setBusy] = useState(false);
  if (!status.data?.enabled) {
    return (
      <div className="text-sm text-stone-600">
        <p>This optional check runs your video through an open brain response model (TRIBE v2 by Meta research) and shows where attention is likely to rise and drop.</p>
        <p className="mt-2">It needs a separate GPU service, so it is off on this server. See the neuro-scorer folder in the project for setup. The model license allows non-commercial use only.</p>
      </div>
    );
  }
  const videos = (media.data || []).filter((m) => m.kind === "video");
  return (
    <div className="space-y-3">
      <p className="text-xs text-amber-700">Experimental. A guess from a research model, not a promise of views.{status.data.ready ? "" : " The service is not answering right now."}</p>
      {!videos.length ? <p className="text-sm text-stone-500">Upload a video when creating a post, then pick it here.</p> : (
        <div className="grid grid-cols-4 gap-2">
          {videos.map((v) => (
            <button key={v.id} onClick={() => setPicked(v.id)} className={clsx("aspect-[9/16] overflow-hidden rounded-lg border-2", picked === v.id ? "border-brand-600" : "border-transparent")}>
              <video src={v.url} className="h-full w-full object-cover" />
            </button>
          ))}
        </div>
      )}
      <button className="btn-light" disabled={!picked || busy} onClick={async () => {
        setBusy(true); setRes(null);
        try { setRes(await post(`/api/playbook/neuro/${picked}`)); } catch (e: any) { toast(e.message, true); }
        setBusy(false);
      }}>{busy ? <Spinner /> : <Brain className="h-4 w-4" />}{busy ? "Checking. This can take a few minutes" : "Check this video"}</button>
      {res && (
        <div>
          <div className="h-48"><ResponsiveContainer>
            <AreaChart data={res.curve || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
              <XAxis dataKey="t" tick={{ fontSize: 11 }} unit="s" />
              <YAxis tick={{ fontSize: 11 }} width={30} domain={[0, 100]} />
              <Tooltip />
              <Area type="monotone" dataKey="score" stroke="#17663f" fill="#d6ecdf" name="Attention" />
            </AreaChart>
          </ResponsiveContainer></div>
          {res.summary && <p className="mt-2 text-sm">{res.summary}</p>}
          {res.drops?.length > 0 && <p className="mt-1 text-sm text-stone-600">Biggest drops at {res.drops.map((d: any) => `${d.t}s`).join(", ")}. Try cutting or speeding up those parts.</p>}
        </div>
      )}
    </div>
  );
}

export default function Studio() {
  const toast = useToast();
  const guide = useQuery({ queryKey: ["guide"], queryFn: () => get<Guide>("/api/playbook") });
  const [draft, setDraft] = useState("");
  const [platform, setPlatform] = useState("general");
  const [tab, setTab] = useState("hooks");
  const g = guide.data;
  const copy = (s: string) => { navigator.clipboard.writeText(s); toast("Copied"); };

  return (
    <>
      <PageHeader title="Content studio" sub="Write stronger hooks and posts. Learn what makes people stop scrolling."
        actions={<Link to={`/compose?text=${encodeURIComponent(draft)}`} className="btn-primary"><PenSquare className="h-4 w-4" />Use in a post</Link>} />
      <div className="grid gap-6 lg:grid-cols-2">
        <div className="card p-4">
          <p className="mb-2 font-medium">Hook check</p>
          <div className="mb-2 flex gap-2">
            <select className="input w-auto" value={platform} onChange={(e) => setPlatform(e.target.value)}>
              <option value="general">Any platform</option>
              {g && Object.entries(g.platforms).filter(([k]) => k !== "general").map(([k, p]) => <option key={k} value={k}>{p.name}</option>)}
            </select>
          </div>
          <textarea className="input" rows={5} placeholder="Paste your caption or the first words of your video script." value={draft} onChange={(e) => setDraft(e.target.value)} />
          <div className="mt-3"><HookScore text={draft} platform={platform} /></div>
        </div>
        <div className="card p-4">
          <p className="mb-2 font-medium">Ideas and writing help</p>
          <AIHelper topic={draft} platform={platform} onPick={(s) => setDraft(s)} />
        </div>
      </div>

      <div className="mb-3 mt-8 flex flex-wrap gap-1">
        {[["hooks", "Hook styles"], ["video", "Video tips"], ["text", "Text tips"], ["platforms", "Each platform"], ["formulas", "Post ideas"], ["neuro", "Video attention check"]].map(([k, l]) => (
          <button key={k} className={clsx("tab", tab === k && "tab-on")} onClick={() => setTab(k)}>{l}</button>
        ))}
      </div>
      {!g ? <Spinner /> : tab === "hooks" ? (
        <div className="grid gap-4 md:grid-cols-2">
          {g.hook_styles.map((h) => (
            <div key={h.key} className="card p-4">
              <p className="font-medium">{h.name}</p>
              <p className="mt-1 text-sm text-stone-600">{h.why}</p>
              <p className="mt-3 rounded-lg bg-brand-50 p-2 text-sm text-brand-900">"{h.example}"</p>
              <ul className="mt-3 space-y-1">
                {h.templates.map((t) => <li key={t}><button className="flex w-full items-start gap-2 text-left text-sm text-stone-700 hover:text-brand-700" onClick={() => copy(t)}><Copy className="mt-0.5 h-3.5 w-3.5 shrink-0" />{t}</button></li>)}
              </ul>
            </div>
          ))}
        </div>
      ) : tab === "video" || tab === "text" ? (
        <div className="grid gap-3 md:grid-cols-2">
          {(tab === "video" ? g.video_rules : g.text_rules).map((r, i) => (
            <div key={r.title} className="card p-4"><p className="font-medium">{i + 1}. {r.title}</p><p className="mt-1 text-sm text-stone-600">{r.body}</p></div>
          ))}
        </div>
      ) : tab === "platforms" ? (
        <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
          {Object.entries(g.platforms).map(([k, p]) => (
            <div key={k} className="card p-4">
              <p className="font-medium">{p.name}</p>
              <p className="mt-1 text-xs text-stone-500">{[p.max_chars && `Up to ${p.max_chars} characters`, p.preview_chars && `about ${p.preview_chars} show before "more"`, p.hashtags && `${p.hashtags} hashtags`].filter(Boolean).join(", ")}</p>
              <ul className="mt-2 list-disc space-y-1 pl-4 text-sm text-stone-600">{p.tips.map((t) => <li key={t}>{t}</li>)}</ul>
            </div>
          ))}
        </div>
      ) : tab === "formulas" ? (
        <div className="card divide-y divide-stone-100">
          {g.post_formulas.map((f) => <button key={f} className="flex w-full items-start gap-2 p-3 text-left text-sm hover:bg-stone-50" onClick={() => copy(f)}><Copy className="mt-0.5 h-3.5 w-3.5 shrink-0 text-stone-400" />{f}</button>)}
        </div>
      ) : <div className="card p-4"><NeuroCheck /></div>}
    </>
  );
}
