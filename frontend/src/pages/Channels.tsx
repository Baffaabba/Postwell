import { useEffect, useState } from "react";
import { useSearchParams } from "react-router-dom";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { AlertTriangle, Copy, ExternalLink, Plus, RefreshCw, Trash2 } from "lucide-react";
import { del, get, patch, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { when } from "../lib/format";
import type { Account, Provider } from "../lib/types";
import { Field, Modal, PageHeader, Spinner, Toggle, useToast } from "../components/ui";
import { ProviderIcon } from "../components/ProviderIcon";

function ConnectModal({ provider, onClose, config }: { provider: Provider; onClose: () => void; config: any }) {
  const qc = useQueryClient();
  const toast = useToast();
  const [fields, setFields] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState(false);
  const [manual, setManual] = useState(provider.auth === "token");
  const redirect = config?.oauth_redirects?.[provider.key];
  const connect = async () => {
    setBusy(true);
    try {
      if (!manual) {
        const r = await post(`/api/oauth/${provider.key}/start`);
        window.location.href = r.url;
        return;
      }
      const r = await post<Account[]>(`/api/accounts/connect/${provider.key}`, { fields });
      qc.invalidateQueries({ queryKey: ["accounts"] });
      toast(`Connected ${r.map((a) => a.name).join(", ")}`);
      onClose();
    } catch (e: any) { toast(e.message, true); }
    setBusy(false);
  };
  return (
    <Modal open onClose={onClose} title={`Connect ${provider.name}`}>
      <div className="space-y-3">
        {provider.notes && <p className="text-sm text-stone-600">{provider.notes}</p>}
        {provider.auth === "oauth" && provider.credential_fields.length > 0 && (
          <div className="flex gap-1">
            <button className={manual ? "tab" : "tab tab-on"} onClick={() => setManual(false)}>Sign in</button>
            <button className={manual ? "tab tab-on" : "tab"} onClick={() => setManual(true)}>Paste a token</button>
          </div>
        )}
        {!manual ? (
          provider.configured ? <p className="text-sm">You will be sent to {provider.name} to sign in and allow access, then brought back here.</p> : (
            <div className="rounded-lg bg-amber-50 p-3 text-sm text-amber-900">
              <p className="font-medium">This server is not set up for {provider.name} yet.</p>
              <p className="mt-1">Create a developer app on {provider.name}, then add these settings to the server and restart it:</p>
              <ul className="mt-2 list-disc pl-5 font-mono text-xs">{provider.required_settings.map((s) => <li key={s}>{s.toUpperCase()}</li>)}</ul>
              {redirect && <p className="mt-2">Use this as the redirect URL in your app: <span className="break-all font-mono text-xs">{redirect}</span></p>}
            </div>
          )
        ) : provider.credential_fields.map((f) => (
          <Field key={f.name} label={f.label} help={f.help}>
            <input className="input" type={f.type === "password" ? "password" : "text"} autoComplete="off" value={fields[f.name] || ""} onChange={(e) => setFields({ ...fields, [f.name]: e.target.value })} />
          </Field>
        ))}
        <div className="flex items-center justify-between pt-2">
          {provider.docs_url ? <a className="inline-flex items-center gap-1 text-sm text-brand-700" href={provider.docs_url} target="_blank" rel="noreferrer">How to get keys <ExternalLink className="h-3.5 w-3.5" /></a> : <span />}
          <button className="btn-primary" disabled={busy || (!manual && !provider.configured)} onClick={connect}>{busy && <Spinner />}{!manual ? `Sign in with ${provider.name}` : "Connect"}</button>
        </div>
      </div>
    </Modal>
  );
}

export default function Channels() {
  const qc = useQueryClient();
  const toast = useToast();
  const { can } = useAuth();
  const [params, setParams] = useSearchParams();
  const [picking, setPicking] = useState<Provider | null>(null);
  const providers = useQuery({ queryKey: ["providers"], queryFn: () => get<Provider[]>("/api/providers") });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => get<Account[]>("/api/accounts") });
  const config = useQuery({ queryKey: ["config"], queryFn: () => get("/api/config") });

  useEffect(() => {
    const err = params.get("error"), n = params.get("connected");
    if (err) toast(err, true);
    if (n) { toast(`Connected ${n} account${n === "1" ? "" : "s"}`); qc.invalidateQueries({ queryKey: ["accounts"] }); }
    if (err || n) setParams({}, { replace: true });
  }, []); // eslint-disable-line

  const pmap = Object.fromEntries((providers.data || []).map((p) => [p.key, p]));
  const copy = (s: string) => { navigator.clipboard.writeText(s); toast("Copied"); };

  return (
    <>
      <PageHeader title="Channels" sub="Connect the accounts you post to and get messages from." />
      <div className="card divide-y divide-stone-100">
        {!accounts.data?.length ? <p className="p-6 text-center text-sm text-stone-500">No channels yet. Start with Demo to try everything without keys.</p> :
          accounts.data.map((a) => (
            <div key={a.id} className="flex flex-wrap items-center gap-3 p-4">
              <ProviderIcon provider={a.provider} />
              <div className="min-w-0 flex-1">
                <p className="font-medium">{a.name} {a.handle && <span className="text-sm font-normal text-stone-500">{a.handle.startsWith("@") ? a.handle : `@${a.handle}`}</span>}</p>
                <p className="text-xs text-stone-500">{pmap[a.provider]?.name || a.provider}{a.last_synced_at && ` · checked ${when(a.last_synced_at)}`}{a.token_expires_at && new Date(a.token_expires_at) < new Date(Date.now() + 7 * 864e5) && " · sign-in ends soon"}</p>
                {a.last_error && <p className="mt-1 flex items-start gap-1 text-xs text-red-600"><AlertTriangle className="mt-0.5 h-3 w-3 shrink-0" />{a.last_error}</p>}
              </div>
              <button className="btn-ghost p-1.5" title="Check now" onClick={async () => { await post(`/api/accounts/${a.id}/sync`); toast("Checking"); setTimeout(() => qc.invalidateQueries({ queryKey: ["accounts"] }), 2500); }}><RefreshCw className="h-4 w-4" /></button>
              {can("admin") && <>
                <Toggle checked={a.is_active} onChange={async (v) => { await patch(`/api/accounts/${a.id}`, { is_active: v }); qc.invalidateQueries({ queryKey: ["accounts"] }); }} label={a.is_active ? "On" : "Paused"} />
                <button className="btn-ghost p-1.5 text-red-600" title="Remove" onClick={async () => { if (confirm(`Remove ${a.name}? Its posts and messages stay in your history.`)) { await del(`/api/accounts/${a.id}`); qc.invalidateQueries({ queryKey: ["accounts"] }); } }}><Trash2 className="h-4 w-4" /></button>
              </>}
            </div>
          ))}
      </div>

      {can("admin") && <>
        <h2 className="mb-3 mt-8 font-semibold">Add a channel</h2>
        <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
          {providers.data?.map((p) => (
            <button key={p.key} className="card flex items-start gap-3 p-4 text-left hover:border-brand-500" onClick={() => setPicking(p)}>
              <ProviderIcon provider={p.key} />
              <div className="min-w-0 flex-1">
                <p className="flex items-center gap-2 font-medium">{p.name}<Plus className="ml-auto h-4 w-4 text-stone-400" /></p>
                <p className="mt-0.5 text-xs text-stone-500">{[p.can_publish && "posts", p.can_read_comments && "comments", p.can_read_messages && "messages", p.can_metrics && "stats"].filter(Boolean).join(", ")}</p>
                {p.auth === "oauth" && !p.configured && <p className="mt-1 text-xs text-amber-700">Needs a developer app first</p>}
              </div>
            </button>
          ))}
        </div>

        {config.data && (
          <div className="card mt-8 space-y-3 p-4 text-sm">
            <p className="font-medium">Addresses to paste into developer apps</p>
            <p className="text-stone-600">Webhooks let messages and payments arrive in seconds instead of on the next check.</p>
            {Object.entries({ "Meta webhook (Facebook, Instagram, WhatsApp)": config.data.webhooks.meta, "Paystack webhook": config.data.webhooks.paystack, ...Object.fromEntries(Object.entries(config.data.oauth_redirects).map(([k, v]) => [`${pmap[k]?.name || k} redirect URL`, v])) }).map(([label, url]) => (
              <div key={label} className="flex flex-wrap items-center gap-2">
                <span className="w-64 text-stone-500">{label}</span>
                <code className="flex-1 break-all rounded bg-stone-100 px-2 py-1 text-xs">{String(url)}</code>
                <button className="btn-ghost p-1" onClick={() => copy(String(url))}><Copy className="h-4 w-4" /></button>
              </div>
            ))}
          </div>
        )}
      </>}
      {picking && <ConnectModal provider={picking} config={config.data} onClose={() => setPicking(null)} />}
    </>
  );
}
