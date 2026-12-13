const TOKEN = "postwell.token";
const WS = "postwell.workspace";

export const store = {
  get token() { return localStorage.getItem(TOKEN) || ""; },
  set token(v: string) { v ? localStorage.setItem(TOKEN, v) : localStorage.removeItem(TOKEN); },
  get workspace() { return Number(localStorage.getItem(WS) || 0); },
  set workspace(v: number) { v ? localStorage.setItem(WS, String(v)) : localStorage.removeItem(WS); },
};

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) { super(message); this.status = status; }
}

function errorText(data: any, status: number): string {
  const d = data?.detail;
  if (typeof d === "string") return d;
  if (Array.isArray(d)) return d.map((e) => `${(e.loc || []).slice(1).join(".")}: ${e.msg}`).join("; ");
  return `Request failed (${status})`;
}

export async function api<T = any>(path: string, opts: { method?: string; body?: any; form?: FormData } = {}): Promise<T> {
  const headers: Record<string, string> = {};
  if (store.token) headers.Authorization = `Bearer ${store.token}`;
  if (store.workspace) headers["X-Workspace-Id"] = String(store.workspace);
  let body: BodyInit | undefined;
  if (opts.form) body = opts.form;
  else if (opts.body !== undefined) { headers["Content-Type"] = "application/json"; body = JSON.stringify(opts.body); }
  const res = await fetch(path, { method: opts.method || (body ? "POST" : "GET"), headers, body });
  if (res.status === 401 && store.token) {
    store.token = "";
    window.location.href = "/login";
  }
  const ct = res.headers.get("content-type") || "";
  const data = ct.includes("application/json") ? await res.json() : await res.text();
  if (!res.ok) throw new ApiError(res.status, errorText(data, res.status));
  return data as T;
}

export const get = <T = any>(p: string) => api<T>(p);
export const post = <T = any>(p: string, body: any = {}) => api<T>(p, { method: "POST", body });
export const put = <T = any>(p: string, body: any) => api<T>(p, { method: "PUT", body });
export const patch = <T = any>(p: string, body: any) => api<T>(p, { method: "PATCH", body });
export const del = <T = any>(p: string) => api<T>(p, { method: "DELETE" });

export async function download(path: string, filename: string) {
  const res = await fetch(path, { headers: { Authorization: `Bearer ${store.token}`, "X-Workspace-Id": String(store.workspace) } });
  const blob = await res.blob();
  const a = document.createElement("a");
  a.href = URL.createObjectURL(blob);
  a.download = filename;
  a.click();
  URL.revokeObjectURL(a.href);
}

/** Upload a photo or video. With S3 storage the file goes straight to the bucket, so big videos work on any host. */
export async function uploadMedia<T = any>(file: File, direct: boolean): Promise<T> {
  const type = file.type || "application/octet-stream";
  if (direct) {
    try {
      const start = await post<{ key: string; upload_url: string }>("/api/media/upload-url",
        { filename: file.name, content_type: type, size: file.size });
      const res = await fetch(start.upload_url, { method: "PUT", headers: { "Content-Type": type }, body: file });
      if (!res.ok) throw new Error(`Storage refused the file (${res.status})`);
      return await post<T>("/api/media/complete", { key: start.key, filename: file.name, content_type: type });
    } catch (e) {
      if (e instanceof ApiError) throw e;
      // The bucket may not allow uploads from the browser yet (CORS). Small files can still go through the server.
      if (file.size > 4 * 1024 * 1024) throw new Error(`${(e as Error).message}. Check the bucket's CORS settings (see docs/hosting.md).`);
    }
  }
  const form = new FormData();
  form.append("file", file);
  return api<T>("/api/media", { method: "POST", form });
}
