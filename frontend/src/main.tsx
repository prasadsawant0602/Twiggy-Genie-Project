import { useState, useMemo, type FormEvent } from "react";
import { createRoot } from "react-dom/client";
import {
  ArrowRight,
  Eye,
  EyeOff,
  LockKeyhole,
  Mail,
  Sparkles,
} from "lucide-react";
import { client, safeError } from "./api";
import Workspace from "./Workspace";
import "@fontsource-variable/dm-sans";
import "@fontsource-variable/fraunces";
import "./style.css";
import feast from "./feast.jpg";

import { Fields, Logo, preferences } from "./Profile";
function App() {
  const [token, setToken] = useState(sessionStorage.getItem("session") ?? "");
  const [signup, mode] = useState(false),
    [visible, show] = useState(false),
    [busy, wait] = useState(false),
    [error, warn] = useState("");
  function end(reason: string) {
    sessionStorage.removeItem("session");
    sessionStorage.removeItem("thread");
    setToken("");
    mode(false);
    show(false);
    warn(reason);
  }
  const api = useMemo(
    () => client(token, () => end("Session expired. Please sign in again.")),
    [token],
  );
  async function enter(e: FormEvent<HTMLFormElement>) {
    e.preventDefault();
    wait(true);
    warn("");
    const data = new FormData(e.currentTarget);
    try {
      const { token } = await api.json<{ token: string }>(
        "auth/" + (signup ? "signup" : "login"),
        {
          email: data.get("email"),
          password: data.get("password"),
          ...(signup ? preferences(data) : {}),
        },
      );
      sessionStorage.setItem("session", token);
      setToken(token);
    } catch (e) {
      warn(safeError(e));
    } finally {
      wait(false);
    }
  }
  if (token) return <Workspace api={api} end={end} />;
  return (
    <main className="entry">
      <section>
        <Logo />
        <form onSubmit={enter}>
          <div className="eyebrow">
            <Sparkles size={16} /> Your AI food assistant
          </div>
          <h1>
            {signup ? "Let’s get started" : "Welcome back"}
            <i>.</i>
          </h1>
          <p>
            {signup
              ? "Set your preferences for personalised suggestions."
              : "Sign in to pick up where you left off."}
          </p>
          <label>
            Email address
            <span className="field">
              <Mail />
              <input
                required
                name="email"
                autoComplete="email"
                type="email"
                placeholder="you@example.com"
              />
            </span>
          </label>
          <label>
            Password
            <span className="field">
              <LockKeyhole />
              <input
                required
                minLength={12}
                maxLength={128}
                name="password"
                autoComplete={signup ? "new-password" : "current-password"}
                type={visible ? "text" : "password"}
                placeholder={
                  signup ? "At least 12 characters" : "Enter your password"
                }
              />
              <button
                type="button"
                aria-label={visible ? "Hide password" : "Show password"}
                onClick={() => show(!visible)}
              >
                {visible ? <EyeOff /> : <Eye />}
              </button>
            </span>
          </label>
          {signup && <Fields />}
          {error && <p role="alert">{error}</p>}
          <button disabled={busy} className="primary">
            {busy ? "One moment…" : signup ? "Create account" : "Sign in"}{" "}
            <ArrowRight size={19} />
          </button>
          <div className="text-center">
            {signup ? "Already a member?" : "New to Twiggy Genie?"}{" "}
            <button
              type="button"
              className="link"
              onClick={() => {
                mode(!signup);
                warn("");
                show(false);
              }}
            >
              {signup ? "Sign in" : "Create account"}
            </button>
          </div>
        </form>
        <small>Simulation only · No payments or real deliveries</small>
      </section>
      <aside>
        <img src={feast} alt="" />
        <div className="stamp">
          <Sparkles /> Made for
          <br /> cravings
        </div>
      </aside>
    </main>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
