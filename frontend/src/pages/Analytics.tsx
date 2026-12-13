import { useState } from "react";
import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Legend, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import { ExternalLink } from "lucide-react";
import clsx from "clsx";
import { get } from "../lib/api";
import { money, num, when } from "../lib/format";
import { PageHeader, Stat } from "../components/ui";
import { ProviderIcon, PROVIDER_NAMES } from "../components/ProviderIcon";

const DAYS = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];

function Heatmap({ grid }: { grid: { posts: number; score: number }[][] }) {
  const max = Math.max(1, ...grid.flat().map((c) => c.score));
  return (
    <div className="overflow-x-auto">
      <table className="text-[10px]">
        <thead><tr><th />{Array.from({ length: 24 }, (_, h) => <th key={h} className="w-5 font-normal text-stone-400">{h % 3 === 0 ? h : ""}</th>)}</tr></thead>
        <tbody>
          {grid.map((row, d) => (
            <tr key={d}>
              <td className="pr-2 text-stone-500">{DAYS[d]}</td>
              {row.map((c, h) => (
                <td key={h} title={`${DAYS[d]} ${h}:00, ${c.posts} posts, score ${c.score}`}>
                  <div className="m-px h-5 w-5 rounded-sm" style={{ background: c.posts ? `rgba(23, 102, 63, ${0.12 + 0.88 * (c.score / max)})` : "#f5f5f4" }} />
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export default function Analytics() {
  const [days, setDays] = useState(30);
  const q = (k: string, url: string) => useQuery({ queryKey: [k, days], queryFn: () => get(url + `?days=${days}`) });
  const ov = q("overview", "/api/analytics/overview");
  const ts = q("timeseries", "/api/analytics/timeseries");
  const ch = q("channels", "/api/analytics/channels");
  const top = q("top-posts", "/api/analytics/top-posts");
  const src = q("sales-sources", "/api/analytics/sales-sources");
  const best = useQuery({ queryKey: ["best-times"], queryFn: () => get("/api/analytics/best-times") });
  const o = ov.data;
  const cur = o?.sales?.currency || "NGN";

  return (
    <>
      <PageHeader title="Stats" sub="What is working, where, and what it brings in."
        actions={<div className="flex gap-1">{[7, 30, 90].map((d) => <button key={d} className={clsx("tab", days === d && "tab-on")} onClick={() => setDays(d)}>{d} days</button>)}</div>} />
      <div className="grid grid-cols-2 gap-4 lg:grid-cols-4">
        <Stat label="Reach" value={num(o?.reach)} sub={`${num(o?.posts_published)} posts`} />
        <Stat label="Engagement rate" value={`${o?.engagement_rate ?? 0}%`} sub={`${num(o?.engagement)} likes, comments, shares`} />
        <Stat label="Followers" value={num(o?.followers)} sub={o?.follower_growth ? `${o.follower_growth > 0 ? "+" : ""}${num(o.follower_growth)} in ${days} days` : "No change yet"} tone={o?.follower_growth > 0 ? "good" : o?.follower_growth < 0 ? "bad" : undefined} />
        <Stat label="Link clicks" value={num(o?.link_clicks)} sub={o?.sales?.conversion_from_clicks != null ? `${o.sales.conversion_from_clicks}% became paid orders` : undefined} />
        <Stat label="Messages" value={num(o?.inbox?.received)} sub={`${num(o?.inbox?.auto_replied)} answered by rules or AI`} />
        <Stat label="Reply time" value={o?.inbox?.avg_reply_minutes != null ? `${o.inbox.avg_reply_minutes} min` : "-"} sub="Average first reply" />
        <Stat label="Orders" value={num(o?.sales?.orders)} sub={`${num(o?.sales?.paid_orders)} paid`} />
        <Stat label="Sales" value={money(o?.sales?.revenue || 0, cur)} sub="Paid, shipped and delivered" />
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-2">
        <div className="card p-4">
          <p className="mb-3 font-medium">Reach and engagement</p>
          <div className="h-64"><ResponsiveContainer>
            <LineChart data={ts.data || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d) => d.slice(5)} />
              <YAxis tick={{ fontSize: 11 }} width={44} />
              <Tooltip /><Legend />
              <Line type="monotone" dataKey="reach" stroke="#0f766e" dot={false} name="Reach" />
              <Line type="monotone" dataKey="engagement" stroke="#17663f" dot={false} name="Engagement" />
            </LineChart>
          </ResponsiveContainer></div>
        </div>
        <div className="card p-4">
          <p className="mb-3 font-medium">Messages, clicks and sales</p>
          <div className="h-64"><ResponsiveContainer>
            <BarChart data={ts.data || []}>
              <CartesianGrid strokeDasharray="3 3" stroke="#e7e5e4" />
              <XAxis dataKey="date" tick={{ fontSize: 11 }} tickFormatter={(d) => d.slice(5)} />
              <YAxis yAxisId="l" tick={{ fontSize: 11 }} width={36} />
              <YAxis yAxisId="r" orientation="right" tick={{ fontSize: 11 }} width={52} />
              <Tooltip /><Legend />
              <Bar yAxisId="l" dataKey="messages" fill="#d97706" name="Messages" />
              <Bar yAxisId="l" dataKey="clicks" fill="#0284c7" name="Clicks" />
              <Bar yAxisId="r" dataKey="revenue" fill="#17663f" name="Sales" />
            </BarChart>
          </ResponsiveContainer></div>
        </div>
      </div>

      <div className="card mt-6 overflow-x-auto">
        <p className="p-4 pb-2 font-medium">By channel</p>
        <table className="w-full text-sm">
          <thead className="bg-stone-50 text-left text-xs text-stone-500"><tr><th className="p-3">Channel</th><th>Followers</th><th>Posts</th><th>Reach</th><th>Engagement</th><th>Messages</th><th>Orders</th><th className="pr-3">Sales</th></tr></thead>
          <tbody>
            {(ch.data || []).map((c: any) => (
              <tr key={c.account_id} className="border-t border-stone-100">
                <td className="p-3"><span className="flex items-center gap-2"><ProviderIcon provider={c.provider} size="sm" />{c.name}</span></td>
                <td>{num(c.followers)}</td><td>{c.posts}</td><td>{num(c.reach)}</td><td>{num(c.engagement)}</td><td>{num(c.messages)}</td><td>{c.orders}</td>
                <td className="pr-3 font-medium">{money(c.revenue, cur)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>

      <div className="mt-6 grid gap-6 lg:grid-cols-[1fr_380px]">
        <div className="card p-4">
          <p className="font-medium">Best times to post</p>
          <p className="mb-3 text-xs text-stone-500">{best.data?.based_on_your_data ? `From your own posts, in ${best.data.timezone} time.` : "Not enough posts yet, so these are common good times. Your own data takes over after about 10 posts."}</p>
          {best.data && <Heatmap grid={best.data.grid} />}
          <div className="mt-3 flex flex-wrap gap-2">
            {best.data?.top?.map((t: any, i: number) => <span key={i} className="chip bg-brand-50 text-brand-800">{t.day} {String(t.hour).padStart(2, "0")}:00</span>)}
          </div>
        </div>
        <div className="card p-4">
          <p className="mb-3 font-medium">Where sales came from</p>
          {!src.data?.length ? <p className="text-sm text-stone-500">No orders in this period.</p> : (
            <ul className="space-y-2 text-sm">
              {src.data.map((s: any) => (
                <li key={s.source} className="flex items-center gap-2">
                  {PROVIDER_NAMES[s.source] ? <ProviderIcon provider={s.source} size="sm" /> : null}
                  <span>{PROVIDER_NAMES[s.source] || s.source || "Not sure"}</span>
                  <span className="ml-auto text-stone-500">{s.orders} orders</span>
                  <span className="w-28 text-right font-medium">{money(s.revenue, cur)}</span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </div>

      <div className="card mt-6 p-4">
        <p className="mb-3 font-medium">Top posts</p>
        {!top.data?.length ? <p className="text-sm text-stone-500">No published posts in this period.</p> : (
          <div className="divide-y divide-stone-100">
            {top.data.map((t: any) => (
              <div key={t.target_id} className="flex items-start gap-3 py-3">
                <ProviderIcon provider={t.provider} size="sm" />
                <div className="min-w-0 flex-1">
                  <p className="line-clamp-2 text-sm">{t.text}</p>
                  <p className="mt-1 text-xs text-stone-500">{t.account} · {when(t.published_at)}{t.url && <> · <a href={t.url} target="_blank" rel="noreferrer" className="inline-flex items-center gap-0.5 text-brand-700">open <ExternalLink className="h-3 w-3" /></a></>}</p>
                </div>
                <div className="text-right text-sm"><p className="font-semibold">{num(t.engagement)}</p><p className="text-xs text-stone-500">{num(t.reach)} reach</p>{t.revenue > 0 && <p className="text-xs text-green-700">{money(t.revenue, cur)}</p>}</div>
              </div>
            ))}
          </div>
        )}
      </div>
    </>
  );
}
