import { FormEvent, useState } from "react";
import { Link } from "react-router-dom";
import { post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Spinner } from "../components/ui";

export default function Login({ signup = false }: { signup?: boolean }) {
  const { setSession } = useAuth();
  const [form, setForm] = useState({ email: "", password: "", name: "", workspace_name: "" });
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const submit = async (e: FormEvent) => {
    e.preventDefault();
    setBusy(true);
    setError("");
    try {
      const s = signup
        ? await post("/api/auth/signup", { ...form, workspace_name: form.workspace_name || "My business" })
        : await post("/api/auth/login", { email: form.email, password: form.password });
      setSession(s);
    } catch (err: any) { setError(err.message); }
    setBusy(false);
  };
  const set = (k: keyof typeof form) => (e: any) => setForm({ ...form, [k]: e.target.value });

  return (
    <div className="flex min-h-full items-center justify-center bg-gradient-to-br from-brand-50 to-stone-100 p-4">
      <div className="w-full max-w-md">
        <div className="mb-6 text-center">
          <img src="/favicon.svg" className="mx-auto h-12 w-12" alt="" />
          <h1 className="mt-3 text-2xl font-semibold">{signup ? "Start with Postwell" : "Welcome back"}</h1>
          <p className="mt-1 text-sm text-stone-500">Post everywhere, answer every message, see what sells.</p>
        </div>
        <form onSubmit={submit} className="card space-y-4 p-6">
          {signup && (
            <>
              <input className="input" placeholder="Your name" value={form.name} onChange={set("name")} />
              <input className="input" placeholder="Business name" value={form.workspace_name} onChange={set("workspace_name")} />
            </>
          )}
          <input className="input" type="email" required placeholder="Email" value={form.email} onChange={set("email")} />
          <input className="input" type="password" required minLength={8} placeholder="Password (8 or more characters)" value={form.password} onChange={set("password")} />
          {error && <p className="text-sm text-red-600">{error}</p>}
          <button className="btn-primary w-full" disabled={busy}>{busy && <Spinner />}{signup ? "Create account" : "Sign in"}</button>
          <p className="text-center text-sm text-stone-500">
            {signup ? <>Have an account? <Link className="text-brand-700 underline" to="/login">Sign in</Link></>
              : <>New here? <Link className="text-brand-700 underline" to="/signup">Create an account</Link></>}
          </p>
        </form>
      </div>
    </div>
  );
}
