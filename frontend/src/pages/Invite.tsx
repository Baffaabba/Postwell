import { useState } from "react";
import { useNavigate, useParams } from "react-router-dom";
import { useQuery } from "@tanstack/react-query";
import { get, post } from "../lib/api";
import { useAuth } from "../lib/auth";
import { Spinner } from "../components/ui";

export default function Invite() {
  const { token } = useParams();
  const { session, setSession } = useAuth();
  const nav = useNavigate();
  const info = useQuery({ queryKey: ["invite", token], queryFn: () => get(`/api/auth/invite/${token}`) });
  const [password, setPassword] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState("");

  const join = async () => {
    setError("");
    try {
      const s = session
        ? await post(`/api/auth/invite/${token}/accept`)
        : await post("/api/auth/signup", { email: info.data.email, password, name, invite_token: token });
      setSession(s);
      nav("/");
    } catch (e: any) { setError(e.message); }
  };

  return (
    <div className="flex min-h-full items-center justify-center p-4">
      <div className="card w-full max-w-md space-y-4 p-6">
        {info.isLoading ? <Spinner /> : info.error ? <p className="text-red-600">{(info.error as Error).message}</p> : (
          <>
            <h1 className="text-xl font-semibold">Join {info.data.workspace}</h1>
            <p className="text-sm text-stone-500">You were invited as {info.data.role}.</p>
            {!session && (
              <>
                <input className="input" value={info.data.email} disabled />
                <input className="input" placeholder="Your name" value={name} onChange={(e) => setName(e.target.value)} />
                <input className="input" type="password" placeholder="Choose a password" value={password} onChange={(e) => setPassword(e.target.value)} />
                <p className="text-xs text-stone-500">Already have an account? Sign in first, then open this link again.</p>
              </>
            )}
            {error && <p className="text-sm text-red-600">{error}</p>}
            <button className="btn-primary w-full" onClick={join}>Join workspace</button>
          </>
        )}
      </div>
    </div>
  );
}
