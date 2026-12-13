import { ReactNode, useEffect, useState, createContext, useContext, useCallback } from "react";
import { X, Loader2 } from "lucide-react";
import clsx from "clsx";

export function Spinner({ className }: { className?: string }) {
  return <Loader2 className={clsx("animate-spin", className || "h-4 w-4")} />;
}

export function PageHeader({ title, sub, actions }: { title: string; sub?: string; actions?: ReactNode }) {
  return (
    <div className="mb-6 flex flex-wrap items-end justify-between gap-3">
      <div>
        <h1 className="text-2xl font-semibold tracking-tight">{title}</h1>
        {sub && <p className="mt-1 text-sm text-stone-500">{sub}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center justify-center gap-2 p-10 text-center">
      <p className="font-medium">{title}</p>
      {children && <div className="text-sm text-stone-500">{children}</div>}
    </div>
  );
}

export function Stat({ label, value, sub, tone }: { label: string; value: ReactNode; sub?: ReactNode; tone?: "good" | "bad" }) {
  return (
    <div className="card p-4">
      <p className="text-xs font-semibold uppercase tracking-wide text-stone-500">{label}</p>
      <p className="mt-1 text-2xl font-semibold">{value}</p>
      {sub && <p className={clsx("mt-1 text-xs", tone === "good" ? "text-green-700" : tone === "bad" ? "text-red-600" : "text-stone-500")}>{sub}</p>}
    </div>
  );
}

const STATUS: Record<string, string> = {
  draft: "bg-stone-100 text-stone-700", pending_approval: "bg-amber-100 text-amber-800", scheduled: "bg-blue-100 text-blue-800",
  publishing: "bg-indigo-100 text-indigo-800", published: "bg-green-100 text-green-800", partial: "bg-orange-100 text-orange-800",
  failed: "bg-red-100 text-red-700", pending: "bg-stone-100 text-stone-700", open: "bg-blue-100 text-blue-800",
  replied: "bg-green-100 text-green-800", closed: "bg-stone-100 text-stone-600", spam: "bg-red-100 text-red-700",
  paid: "bg-green-100 text-green-800", shipped: "bg-indigo-100 text-indigo-800", delivered: "bg-emerald-100 text-emerald-800",
  cancelled: "bg-stone-200 text-stone-600", refunded: "bg-red-100 text-red-700", sent: "bg-green-100 text-green-800",
  discarded: "bg-stone-100 text-stone-500", lead: "bg-blue-100 text-blue-800", customer: "bg-green-100 text-green-800",
  vip: "bg-amber-100 text-amber-800", blocked: "bg-red-100 text-red-700",
};
export function StatusChip({ status }: { status: string }) {
  return <span className={clsx("chip", STATUS[status] || "bg-stone-100 text-stone-700")}>{status.replace("_", " ")}</span>;
}

export function Modal({ open, onClose, title, children, wide }: { open: boolean; onClose: () => void; title: string; children: ReactNode; wide?: boolean }) {
  useEffect(() => {
    const f = (e: KeyboardEvent) => e.key === "Escape" && onClose();
    window.addEventListener("keydown", f);
    return () => window.removeEventListener("keydown", f);
  }, [onClose]);
  if (!open) return null;
  return (
    <div className="fixed inset-0 z-50 flex items-start justify-center overflow-y-auto bg-black/40 p-4 pt-16" onMouseDown={onClose}>
      <div className={clsx("card w-full p-5", wide ? "max-w-3xl" : "max-w-lg")} onMouseDown={(e) => e.stopPropagation()}>
        <div className="mb-4 flex items-center justify-between">
          <h2 className="text-lg font-semibold">{title}</h2>
          <button className="btn-ghost p-1" onClick={onClose} aria-label="Close"><X className="h-5 w-5" /></button>
        </div>
        {children}
      </div>
    </div>
  );
}

export function Field({ label, children, help }: { label: string; children: ReactNode; help?: ReactNode }) {
  return (
    <label className="block">
      <span className="label">{label}</span>
      {children}
      {help && <span className="mt-1 block text-xs text-stone-500">{help}</span>}
    </label>
  );
}

export function Toggle({ checked, onChange, label }: { checked: boolean; onChange: (v: boolean) => void; label?: string }) {
  return (
    <button type="button" onClick={() => onChange(!checked)} className="inline-flex items-center gap-2 text-sm">
      <span className={clsx("relative h-5 w-9 rounded-full transition", checked ? "bg-brand-600" : "bg-stone-300")}>
        <span className={clsx("absolute top-0.5 h-4 w-4 rounded-full bg-white shadow transition", checked ? "left-4.5" : "left-0.5")} />
      </span>
      {label}
    </button>
  );
}

type ToastT = { id: number; text: string; bad?: boolean };
const ToastCtx = createContext<(text: string, bad?: boolean) => void>(() => {});
export function ToastProvider({ children }: { children: ReactNode }) {
  const [items, setItems] = useState<ToastT[]>([]);
  const push = useCallback((text: string, bad?: boolean) => {
    const id = Date.now() + Math.random();
    setItems((x) => [...x, { id, text, bad }]);
    setTimeout(() => setItems((x) => x.filter((t) => t.id !== id)), 4500);
  }, []);
  return (
    <ToastCtx.Provider value={push}>
      {children}
      <div className="fixed bottom-4 right-4 z-[60] flex flex-col gap-2">
        {items.map((t) => (
          <div key={t.id} className={clsx("max-w-sm rounded-lg px-4 py-3 text-sm text-white shadow-lg", t.bad ? "bg-red-600" : "bg-stone-900")}>{t.text}</div>
        ))}
      </div>
    </ToastCtx.Provider>
  );
}
export const useToast = () => useContext(ToastCtx);
