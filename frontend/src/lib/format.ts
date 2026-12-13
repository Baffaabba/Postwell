export function money(n: number, currency = "NGN") {
  try { return new Intl.NumberFormat(undefined, { style: "currency", currency, maximumFractionDigits: 0 }).format(n || 0); }
  catch { return `${currency} ${Math.round(n || 0).toLocaleString()}`; }
}
export function num(n: number | null | undefined) {
  if (n === null || n === undefined) return "-";
  if (Math.abs(n) >= 1_000_000) return (n / 1_000_000).toFixed(1) + "M";
  if (Math.abs(n) >= 10_000) return (n / 1_000).toFixed(1) + "k";
  return n.toLocaleString();
}
export function when(s: string | null | undefined) {
  if (!s) return "";
  const d = new Date(s);
  const diff = (Date.now() - d.getTime()) / 1000;
  if (diff >= 0 && diff < 60) return "just now";
  if (diff >= 0 && diff < 3600) return `${Math.floor(diff / 60)}m ago`;
  if (diff >= 0 && diff < 86400) return `${Math.floor(diff / 3600)}h ago`;
  return d.toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}
export function toLocalInput(d: Date) {
  const p = (n: number) => String(n).padStart(2, "0");
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())}T${p(d.getHours())}:${p(d.getMinutes())}`;
}
