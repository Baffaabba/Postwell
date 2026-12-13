import { NavLink, Outlet, useNavigate } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { useState } from "react";
import {
  LayoutDashboard, PenSquare, CalendarDays, Inbox, Bot, BarChart3, ShoppingBag, Sparkles, Plug, Settings, LogOut, Menu, Plus, ShieldCheck,
} from "lucide-react";
import clsx from "clsx";
import { useAuth } from "../lib/auth";
import { get, post } from "../lib/api";
import { Modal, useToast } from "./ui";

const NAV = [
  { to: "/", label: "Home", icon: LayoutDashboard, end: true },
  { to: "/compose", label: "Create post", icon: PenSquare },
  { to: "/posts", label: "Posts and calendar", icon: CalendarDays },
  { to: "/inbox", label: "Inbox", icon: Inbox, badge: true },
  { to: "/automation", label: "Auto replies", icon: Bot },
  { to: "/analytics", label: "Stats", icon: BarChart3 },
  { to: "/sales", label: "Sales", icon: ShoppingBag },
  { to: "/studio", label: "Hook studio", icon: Sparkles },
  { to: "/channels", label: "Channels", icon: Plug },
  { to: "/settings", label: "Settings", icon: Settings },
];

export default function Layout() {
  const { session, workspace, switchWorkspace, setSession, refresh } = useAuth();
  const nav = useNavigate();
  const toast = useToast();
  const [open, setOpen] = useState(false);
  const [newWs, setNewWs] = useState(false);
  const [wsName, setWsName] = useState("");
  const counts = useQuery({ queryKey: ["inbox-counts"], queryFn: () => get("/api/inbox/counts"), refetchInterval: 30000 });
  const openCount = (counts.data?.open || 0) + (counts.data?.pending_approval || 0);
  const config = useQuery({ queryKey: ["config"], queryFn: () => get("/api/config"), refetchInterval: 120000 });
  const nav_items = session?.user.is_superadmin ? [...NAV, { to: "/admin", label: "Admin console", icon: ShieldCheck }] : NAV;

  const createWs = async () => {
    try {
      const w = await post("/api/workspaces", { name: wsName });
      await refresh();
      switchWorkspace(w.id);
      setNewWs(false);
      setWsName("");
      nav("/channels");
    } catch (e: any) { toast(e.message, true); }
  };

  return (
    <div className="flex h-full">
      <aside className={clsx("fixed inset-y-0 left-0 z-40 w-64 shrink-0 border-r border-stone-200 bg-white p-4 transition md:static md:translate-x-0",
        open ? "translate-x-0" : "-translate-x-full")}>
        <div className="mb-6 flex items-center gap-2 px-2">
          <img src="/favicon.svg" className="h-8 w-8" alt="" />
          <span className="text-lg font-semibold">Postwell</span>
        </div>
        <div className="mb-4 flex gap-1">
          <select className="input" value={workspace?.id || ""} onChange={(e) => switchWorkspace(Number(e.target.value))}>
            {session?.workspaces.map((w) => <option key={w.id} value={w.id}>{w.name}</option>)}
          </select>
          <button className="btn-light px-2" title="New workspace" onClick={() => setNewWs(true)}><Plus className="h-4 w-4" /></button>
        </div>
        <nav className="flex flex-col gap-0.5">
          {nav_items.map(({ to, label, icon: Icon, end, badge }: any) => (
            <NavLink key={to} to={to} end={end} onClick={() => setOpen(false)}
              className={({ isActive }) => clsx("flex items-center gap-3 rounded-lg px-3 py-2 text-sm font-medium",
                isActive ? "bg-brand-50 text-brand-700" : "text-stone-700 hover:bg-stone-100")}>
              <Icon className="h-4 w-4" />
              <span className="flex-1">{label}</span>
              {badge && openCount > 0 && <span className="chip bg-brand-700 text-white">{openCount}</span>}
            </NavLink>
          ))}
        </nav>
        <div className="absolute bottom-4 left-4 right-4">
          <div className="mb-2 truncate px-2 text-xs text-stone-500">{session?.user.email}</div>
          <button className="btn-ghost w-full justify-start" onClick={() => { setSession(null); nav("/login"); }}>
            <LogOut className="h-4 w-4" /> Sign out
          </button>
        </div>
      </aside>
      {open && <div className="fixed inset-0 z-30 bg-black/30 md:hidden" onClick={() => setOpen(false)} />}
      <main className="min-w-0 flex-1 overflow-y-auto">
        <div className="flex items-center gap-2 border-b border-stone-200 bg-white px-4 py-3 md:hidden">
          <button className="btn-ghost p-1" onClick={() => setOpen(true)} aria-label="Menu"><Menu className="h-5 w-5" /></button>
          <span className="font-semibold">{workspace?.name}</span>
        </div>
        {config.data?.maintenance_mode && (
          <div className="bg-amber-100 px-4 py-2 text-center text-sm text-amber-900">{config.data.maintenance_message}</div>
        )}
        {config.data?.announcement && (
          <div className="bg-brand-50 px-4 py-2 text-center text-sm text-brand-900">{config.data.announcement}</div>
        )}
        <div className="mx-auto max-w-7xl p-4 md:p-8"><Outlet /></div>
      </main>
      <Modal open={newWs} onClose={() => setNewWs(false)} title="New workspace">
        <p className="mb-3 text-sm text-stone-500">A workspace is one brand or business with its own channels, inbox and sales. Use one per client if you manage pages for others.</p>
        <input className="input mb-4" placeholder="Business name" value={wsName} onChange={(e) => setWsName(e.target.value)} />
        <button className="btn-primary" disabled={!wsName.trim()} onClick={createWs}>Create</button>
      </Modal>
    </div>
  );
}
