import { useState } from "react";
import { Navigate, useLocation, useNavigate } from "react-router-dom";

import { useAuth } from "../hooks/useAuth";
import { DEMO_ACCOUNTS } from "../lib/constants";
import { errorMessage } from "../lib/format";

export default function LoginPage() {
  const { isAuthenticated, user, login } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();

  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState(null);
  const [busy, setBusy] = useState(false);

  const homePath = user?.role === "employee" ? "/me" : "/";

  if (isAuthenticated) {
    return <Navigate to={location.state?.from || homePath} replace />;
  }

  const submit = async (event) => {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const signedIn = await login(email.trim(), password);
      const target =
        signedIn?.role === "employee"
          ? "/me"
          : location.state?.from || "/";
      navigate(target, { replace: true });
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setBusy(false);
    }
  };

  const useDemo = (account) => {
    setEmail(account.email);
    setPassword(account.password);
    setError(null);
  };

  return (
    <div className="flex min-h-screen bg-slate-50">
      <div className="hidden w-1/2 flex-col justify-between bg-slate-900 p-10 text-white lg:flex">
        <div>
          <div className="flex items-center gap-3">
            <span className="flex h-11 w-11 items-center justify-center rounded-xl bg-brand-500 text-sm font-black">
              HR
            </span>
            <div>
              <p className="font-semibold">HR Workflow Automation</p>
              <p className="text-xs text-slate-400">
                Multi-agent · human-in-the-loop
              </p>
            </div>
          </div>

          <h1 className="mt-16 max-w-md text-4xl font-bold leading-tight">
            Agents draft. Humans decide. Every step is audited.
          </h1>
          <p className="mt-4 max-w-md text-sm leading-relaxed text-slate-300">
            The Attendance &amp; Leave agent validates balances and drafts a
            recommendation. Berth balances, leave status and attendance only
            change after an HR approval is recorded.
          </p>

          <ul className="mt-8 space-y-3 text-sm text-slate-300">
            <li className="flex items-center gap-3">
              <span className="h-1.5 w-1.5 rounded-full bg-brand-400" />
              Deterministic checks run offline; free LLMs only draft rationale
            </li>
            <li className="flex items-center gap-3">
              <span className="h-1.5 w-1.5 rounded-full bg-brand-400" />
              Approve, reject or edit-and-approve in the inbox
            </li>
            <li className="flex items-center gap-3">
              <span className="h-1.5 w-1.5 rounded-full bg-brand-400" />
              Immutable, PII-masked audit trail for every action
            </li>
          </ul>
        </div>
        <p className="text-xs text-slate-500">
          Final-year demo · FastAPI · LangGraph · React
        </p>
      </div>

      <div className="flex w-full items-center justify-center px-4 py-10 lg:w-1/2">
        <div className="w-full max-w-md">
          <div className="lg:hidden">
            <div className="flex items-center gap-3">
              <span className="flex h-10 w-10 items-center justify-center rounded-xl bg-brand-600 text-sm font-black text-white">
                HR
              </span>
              <div>
                <p className="font-semibold text-slate-900">
                  HR Workflow Automation
                </p>
                <p className="text-xs text-slate-500">Human-in-the-loop</p>
              </div>
            </div>
          </div>

          <h2 className="mt-8 text-2xl font-bold text-slate-900">Sign in</h2>
          <p className="mt-1 text-sm text-slate-500">
            Use one of the seeded demo accounts below.
          </p>

          <form className="mt-6 space-y-4" onSubmit={submit}>
            <div>
              <label className="label" htmlFor="email">
                Work email
              </label>
              <input
                id="email"
                type="email"
                autoComplete="username"
                required
                className="input"
                value={email}
                onChange={(event) => setEmail(event.target.value)}
                placeholder="you@company.com"
              />
            </div>
            <div>
              <label className="label" htmlFor="password">
                Password
              </label>
              <input
                id="password"
                type="password"
                autoComplete="current-password"
                required
                minLength={8}
                className="input"
                value={password}
                onChange={(event) => setPassword(event.target.value)}
                placeholder="••••••••"
              />
            </div>

            {error ? (
              <p
                role="alert"
                className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-sm text-rose-700"
              >
                {error}
              </p>
            ) : null}

            <button type="submit" className="btn-primary w-full" disabled={busy}>
              {busy ? "Signing in..." : "Sign in"}
            </button>
          </form>

          <div className="mt-8">
            <p className="text-xs font-semibold uppercase tracking-wide text-slate-400">
              Demo accounts
            </p>
            <div className="mt-2 grid gap-2 sm:grid-cols-2">
              {DEMO_ACCOUNTS.map((account) => (
                <button
                  key={account.email}
                  type="button"
                  onClick={() => useDemo(account)}
                  className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-left transition-colors hover:border-brand-300 hover:bg-brand-50"
                >
                  <p className="text-sm font-semibold text-slate-800">
                    {account.label}
                  </p>
                  <p className="truncate text-xs text-slate-500">{account.email}</p>
                  <p className="mt-1 text-[11px] text-slate-400">{account.note}</p>
                </button>
              ))}
            </div>
          </div>
        </div>
      </div>
    </div>
  );
}
