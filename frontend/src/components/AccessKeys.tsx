import { useState } from "react";
import { useQuery, useQueryClient } from "@tanstack/react-query";
import { Copy, KeyRound } from "lucide-react";
import { del, get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { when } from "../lib/format";
import { Field, Modal, useToast } from "./ui";

type Key = { id: number; name: string; prefix: string; scopes: string[]; workspace_id: number | null; created_at: string;
  expires_at: string | null; last_used_at: string | null; last_used_via: string; revoked: boolean };
type NewKey = Key & { key: string; mcp_url: string; mcp_endpoint: string };

export default function AccessKeys() {
  const { session } = useAuth();
  const qc = useQueryClient();
  const toast = useToast();
  const keys = useQuery({ queryKey: ["keys"], queryFn: () => get<Key[]>("/api/keys") });
  const isAdmin = !!session?.user.is_superadmin;
  const [open, setOpen] = useState(false);
  const [name, setName] = useState("My assistant");
  const [scope, setScope] = useState(isAdmin ? "admin" : "write");
  const [wsLimit, setWsLimit] = useState("");
  const [days, setDays] = useState("");
  const [made, setMade] = useState<NewKey | null>(null);

  const create = async () => {
    try {
      const k = await post<NewKey>("/api/keys", { name, scopes: [scope], workspace_id: wsLimit ? Number(wsLimit) : null,
        expires_in_days: days ? Number(days) : null });
      setMade(k);
      setOpen(false);
      qc.invalidateQueries({ queryKey: ["keys"] });
    } catch (e: any) { toast(e.message, true); }
  };
  const revoke = async (k: Key) => {
    if (!confirm(`Turn off "${k.name}"? Anything using it stops working right away.`)) return;
    await del(`/api/keys/${k.id}`);
    qc.invalidateQueries({ queryKey: ["keys"] });
  };
  const copy = (text: string) => { navigator.clipboard.writeText(text); toast("Copied"); };

  return (
    <div className="space-y-4">
      <div>
        <h3 className="font-semibold">Access keys and AI assistants</h3>
        <p className="mt-1 text-sm text-stone-500">
          An access key lets a script or an AI assistant work in Postwell for you. It can do what you can do,
          limited by the scope you pick. Keep keys secret and turn off any you no longer use.
        </p>
      </div>
      <button className="btn-primary" onClick={() => setOpen(true)}><KeyRound className="h-4 w-4" /> New access key</button>

      {made && (
        <div className="rounded-lg border border-amber-300 bg-amber-50 p-4 text-sm">
          <p className="font-medium">Copy this key now. It won't be shown again.</p>
          <div className="mt-2 flex gap-2"><code className="input truncate font-mono text-xs">{made.key}</code>
            <button className="btn-light" onClick={() => copy(made.key)}><Copy className="h-4 w-4" /></button></div>
          <p className="mt-3 font-medium">Connect an AI assistant</p>
          <p className="text-stone-600">In your assistant's app, add a custom connector (MCP server) and paste this address. It holds the key, so treat it like a password.</p>
          <div className="mt-2 flex gap-2"><code className="input truncate font-mono text-xs">{made.mcp_url}</code>
            <button className="btn-light" onClick={() => copy(made.mcp_url)}><Copy className="h-4 w-4" /></button></div>
          <p className="mt-2 text-stone-600">Apps that let you set a header can use <code>{made.mcp_endpoint}</code> with <code>Authorization: Bearer &lt;key&gt;</code> instead.</p>
          <button className="btn-ghost mt-2" onClick={() => setMade(null)}>I've saved it</button>
        </div>
      )}

      <div className="overflow-x-auto">
        <table className="w-full text-sm">
          <thead><tr className="text-left text-xs uppercase text-stone-500"><th className="py-2">Name</th><th>Scope</th><th>Last used</th><th>Expires</th><th /></tr></thead>
          <tbody>
            {keys.data?.map((k) => (
              <tr key={k.id} className="border-t border-stone-100">
                <td className="py-2"><span className="font-medium">{k.name}</span> <span className="font-mono text-xs text-stone-400">{k.prefix}…</span>
                  {k.workspace_id && <span className="ml-1 text-xs text-stone-500">workspace {k.workspace_id} only</span>}</td>
                <td>{k.scopes.join(", ")}</td>
                <td>{k.last_used_at ? `${when(k.last_used_at)} (${k.last_used_via})` : "never"}</td>
                <td>{k.expires_at ? when(k.expires_at) : "no end date"}</td>
                <td className="text-right">{k.revoked ? <span className="text-xs text-stone-400">turned off</span> :
                  <button className="btn-ghost text-red-600" onClick={() => revoke(k)}>Turn off</button>}</td>
              </tr>
            ))}
            {keys.data?.length === 0 && <tr><td colSpan={5} className="py-4 text-stone-500">No keys yet.</td></tr>}
          </tbody>
        </table>
      </div>

      <Modal open={open} onClose={() => setOpen(false)} title="New access key">
        <div className="space-y-3">
          <Field label="Name"><input className="input" value={name} onChange={(e) => setName(e.target.value)} /></Field>
          <Field label="What it can do">
            <select className="input" value={scope} onChange={(e) => setScope(e.target.value)}>
              <option value="read">Read only: see posts, inbox, stats and sales</option>
              <option value="write">Read and change: post, reply and edit in workspaces you belong to</option>
              {isAdmin && <option value="admin">Full admin: everything, including the admin console</option>}
            </select>
          </Field>
          <Field label="Limit to one workspace (optional)">
            <select className="input" value={wsLimit} onChange={(e) => setWsLimit(e.target.value)}>
              <option value="">All my workspaces</option>
              {session?.workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
            </select>
          </Field>
          <Field label="Ends after (days, optional)"><input className="input" type="number" min={1} value={days} onChange={(e) => setDays(e.target.value)} placeholder="No end date" /></Field>
          <button className="btn-primary" disabled={!name.trim()} onClick={create}>Create key</button>
        </div>
      </Modal>
    </div>
  );
}
