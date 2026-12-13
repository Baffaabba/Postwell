import { Link } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { Area, AreaChart, CartesianGrid, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { PenSquare, Inbox, Plug } from "lucide-react";
import { get } from "../lib/api";
import { money, num, when } from "../lib/format";
import { useAuth } from "../lib/auth";
import { Empty, PageHeader, Stat, StatusChip } from "../components/ui";
import { ProviderIcon } from "../components/ProviderIcon";
import type { Account, Post } from "../lib/types";

export default function Dashboard() {
  const { session, workspace } = useAuth();
  const ov = useQuery({ queryKey: ["overview", 30], queryFn: () => get("/api/analytics/overview?days=30") });
  const ts = useQuery({ queryKey: ["timeseries", 30], queryFn: () => get("/api/analytics/timeseries?days=30") });
  const accounts = useQuery({ queryKey: ["accounts"], queryFn: () => get<Account[]>("/api/accounts") });
  const upcoming = useQuery({ queryKey: ["posts", "upcoming"], queryFn: () => get<Post[]>("/api/posts?status=scheduled,pending_approval&limit=6") });
  const best = useQuery({ queryKey: ["best-times"], queryFn: () => get("/api/analytics/best-times") });
  const o = ov.data;
  const first = session?.user.name?.split(" ")[0];

  if (accounts.data && accounts.data.length === 0) {
    return (
      <>
        <PageHeader title={`Welcome${first ? ", " + first : ""}`} sub={`Let's set up ${workspace?.name}.`} />
        <div className="grid gap-4 md:grid-cols-3">
          <Link to="/channels" className="card p-5 hover:border-brand-500"><Plug className="mb-3 h-6 w-6 text-brand-700" /><p className="font-medium">1. Connect a channel</p><p className="mt-1 text-sm text-stone-500">Start with the Demo channel to try everything with no keys.</p></Link>
          <Link to="/automation" className="card p-5 hover:border-brand-500"><Inbox className="mb-3 h-6 w-6 text-brand-700" /><p className="font-medium">2. Set auto replies</p><p className="mt-1 text-sm text-stone-500">Answer "how much?" and "do you deliver?" in seconds.</p></Link>
          <Link to="/compose" className="card p-5 hover:border-brand-500"><PenSquare className="mb-3 h-6 w-6 text-brand-700" /><p className="font-medium">3. Post everywhere</p><p className="mt-1 text-sm text-stone-500">Write once, check your hook, schedule to every channel.</p></Link>
        </div>
      </>
    );
  }

  return (
    <>
      <PageHeader title={`Hello${first ? ", " + first : ""}`} sub="Last 30 days"
        actions={<><Link to="/inbox" className="btn-light"><Inbox className="h-4 w-4" />Inbox</Link><Link to="/compose" className="btn-primary"><PenSquare className="h-4 w-4" />Create post</Link></>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Reach" value={num(o?.reach)} sub={`${num(o?.posts_published)} posts`} />
        <Stat label="Engagement" value={num(o?.engagement)} sub={`${o?.engagement_rate ?? 0}% of reach`} />
        <Stat label="Messages" value={num(o?.inbox?.received)} sub={o?.inbox?.avg_reply_minutes != null ? `Avg reply ${o.inbox.avg_reply_minutes} min` : `${num(o?.inbox?.open)} waiting`} />
        <Stat label="Sales" value={money(o?.sales?.revenue || 0, o?.sales?.currency)} sub={`${o?.sales?.paid_orders ?? 0} paid orders`} />
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-3">
        <div className="card p-4 lg:col-span-2">
          <p className="mb-3 font-medium">Engagement and messages per day</p>
          <div className="h-64">
            <ResponsiveContainer>
              <AreaChart data={ts.data || []}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d) => d.slice(5)} />
                <YAxis tick={{ fontSize: 11 }} width={40} />
                <Tooltip />
                <Area type="monotone" dataKey="engagement" stroke="#17663f" fill="#d6ecdf" name="Engagement" />
                <Area type="monotone" dataKey="messages" stroke="#d97706" fill="#fde68a" name="Messages" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>
        <div className="card p-4">
          <p className="mb-3 font-medium">Good times to post</p>
          <ul className="space-y-2 text-sm">
            {best.data?.top?.map((t: any, i: number) => (
              <li key={i} className="flex justify-between"><span>{t.day}</span><span className="font-medium">{String(t.hour).padStart(2, "0")}:00</span></li>
            ))}
          </ul>
          <p className="mt-3 text-xs text-stone-500">{best.data?.based_on_your_data ? "Based on your posts." : "Starting suggestions. These update as your posts collect numbers."}</p>
        </div>
      </div>
      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div>
          <p className="mb-3 font-medium">Coming up</p>
          {upcoming.data?.length ? (
            <div className="card divide-y divide-stone-100">
              {upcoming.data.map((p) => (
                <Link key={p.id} to={`/compose/${p.id}`} className="flex items-center gap-3 p-3 hover:bg-stone-50">
                  <StatusChip status={p.status} />
                  <span className="flex-1 truncate text-sm">{p.content || "(media only)"}</span>
                  <span className="text-xs text-stone-500">{p.scheduled_at && new Date(p.scheduled_at).toLocaleString()}</span>
                </Link>
              ))}
            </div>
          ) : <Empty title="Nothing scheduled">Plan a few posts ahead so your pages never go quiet.</Empty>}
        </div>
        <div>
          <p className="mb-3 font-medium">Channels</p>
          <div className="card divide-y divide-stone-100">
            {accounts.data?.map((a) => (
              <div key={a.id} className="flex items-center gap-3 p-3">
                <ProviderIcon provider={a.provider} />
                <span className="flex-1 truncate text-sm">{a.name} <span className="text-stone-400">{a.handle}</span></span>
                {a.last_error ? <span className="text-xs text-red-600">Needs attention</span> : <span className="text-xs text-stone-500">{a.last_synced_at ? `Checked ${when(a.last_synced_at)}` : "Not checked yet"}</span>}
              </div>
            ))}
          </div>
        </div>
      </div>
    </>
  );
}
