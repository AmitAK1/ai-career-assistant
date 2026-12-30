import { useState, type FormEvent } from "react";
import { api, type User } from "./api";

const FIELD = "mt-1 w-full rounded-lg border border-gray-400 px-3 py-2.5 focus:outline-2 focus:outline-brand";

export function Login({ onLogin }: { onLogin: (user: User) => void }) {
  const [mode, setMode] = useState<"login" | "register">("login");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const form = new FormData(event.currentTarget);
    setBusy(true);
    setError("");
    try {
      onLogin(await api.enter(mode, String(form.get("username")).trim(), String(form.get("password"))));
    } catch (problem) {
      setError((problem as Error).message);
      setBusy(false);
    }
  }

  const isNew = mode === "register";
  return (
    <main className="flex min-h-full items-center justify-center p-4">
      <form onSubmit={submit} className="w-full max-w-sm rounded-2xl bg-white p-7 shadow-sm">
        <h1 className="text-2xl font-semibold text-brand">Alumnx Assistant</h1>
        <p className="mt-1 text-gray-600">Ask about Alumnx programs and find jobs.</p>
        <label className="mt-6 block text-sm font-medium">
          Username
          <input name="username" required minLength={3} maxLength={30} pattern="[A-Za-z0-9_.\-]+"
            title="Letters, numbers, dot, dash and underscore" autoComplete="username" autoCapitalize="none"
            className={FIELD} />
        </label>
        <label className="mt-4 block text-sm font-medium">
          Password
          <input name="password" type="password" required minLength={8} maxLength={128}
            autoComplete={isNew ? "new-password" : "current-password"} className={FIELD} />
        </label>
        {isNew && <p className="mt-1 text-sm text-gray-600">At least 8 characters.</p>}
        {error && <p role="alert" className="mt-4 rounded-lg bg-red-50 px-3 py-2 text-sm text-red-800">{error}</p>}
        <button disabled={busy}
          className="mt-6 w-full rounded-lg bg-brand py-2.5 font-medium text-white hover:bg-[#064c44] disabled:opacity-60">
          {isNew ? "Create account" : "Log in"}
        </button>
        <button type="button" onClick={() => { setMode(isNew ? "login" : "register"); setError(""); }}
          className="mt-3 w-full py-2 text-sm text-brand underline-offset-2 hover:underline">
          {isNew ? "I already have an account" : "Create a new account"}
        </button>
      </form>
    </main>
  );
}
