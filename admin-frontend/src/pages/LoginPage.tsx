import { FormEvent, useState } from "react";
import { Navigate } from "react-router-dom";
import { useAuth } from "../hooks/useAuth";

export function LoginPage() {
  const { token, login } = useAuth();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  if (token) {
    return <Navigate to="/" replace />;
  }

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError("");
    try {
      await login(email, password);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Sign-in failed");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="grid min-h-screen lg:grid-cols-2">
      <section className="flex flex-col justify-between bg-deep px-8 py-10 text-paper">
        <p className="text-sm uppercase tracking-[0.2em] text-paper/60">Patient engagement</p>
        <div>
          <h1 className="font-display text-5xl leading-tight">Dr. Jyotsna Jagtap</h1>
          <p className="mt-4 max-w-md text-lg text-paper/75">
            WhatsApp communication for the ENT Hospital & Rhinoplasty Center. Campaigns go only to patients who opted in.
          </p>
        </div>
        <p className="text-sm text-paper/50">Staff access only. Credentials stay on the server.</p>
      </section>
      <section className="flex items-center justify-center bg-paper px-6">
        <form className="panel w-full max-w-md space-y-4 p-8" onSubmit={onSubmit}>
          <h2 className="font-display text-3xl">Sign in</h2>
          <label className="block text-sm">
            Email
            <input className="mt-1" type="email" value={email} onChange={(event) => setEmail(event.target.value)} required />
          </label>
          <label className="block text-sm">
            Password
            <input className="mt-1" type="password" value={password} onChange={(event) => setPassword(event.target.value)} required />
          </label>
          {error && <p className="text-sm text-clay">{error}</p>}
          <button className="primary w-full" disabled={busy} type="submit">
            {busy ? "Signing in…" : "Enter the clinic desk"}
          </button>
        </form>
      </section>
    </div>
  );
}
