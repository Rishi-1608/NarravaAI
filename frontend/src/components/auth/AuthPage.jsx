import { useState } from "react";
import { motion } from "framer-motion";
import { login, signup, ApiError } from "../../lib/api.js";
import { useToast } from "../../context/ToastContext.jsx";
import Button from "../ui/Button.jsx";
import Icon from "../ui/Icon.jsx";
import ScriptDemo from "./ScriptDemo.jsx";
import "./auth-page.css";

const ease = [0.16, 1, 0.3, 1];

export default function AuthPage({ onAuthSuccess }) {
  const toast = useToast();
  const [isLogin, setIsLogin] = useState(true);
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    const u = username.trim();
    const p = password;

    if (!u || !p) return setError("Enter a username and password.");
    if (u.length < 3) return setError("Usernames need at least 3 characters.");
    if (p.length < 6) return setError("Passwords need at least 6 characters.");

    setError(null);
    setLoading(true);
    try {
      const result = isLogin ? await login(u, p) : await signup(u, p);
      toast.success(
        isLogin ? `Welcome back, ${result.username}.` : `Your shelf is ready, ${result.username}.`,
        isLogin ? "Signed in" : "Account created"
      );
      onAuthSuccess(result);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Couldn't reach the server. Check that the backend is running.";
      setError(msg);
    } finally {
      setLoading(false);
    }
  };

  const toggleMode = () => {
    setIsLogin((prev) => !prev);
    setError(null);
    setPassword("");
  };

  return (
    <div className="auth-spread">
      <motion.section
        className="auth-folio auth-folio-left"
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, ease }}
      >
        <span className="eyebrow-badge">Novels, given a voice</span>
        <h1 className="auth-headline">
          Every book is full of people waiting to be <em className="foil-text">asked.</em>
        </h1>
        <p className="auth-lede">
          Upload a novel. NarravaAI reads it, finds its cast, and lets you question any of them —
          in their own voice, grounded in the pages they live on.
        </p>
        <ScriptDemo />
      </motion.section>

      <motion.section
        className="auth-folio auth-folio-right"
        initial={{ opacity: 0, y: 24 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.8, delay: 0.12, ease }}
      >
        <div className="bookplate auth-plate">
          <span className="bookplate-corner tl" aria-hidden="true" />
          <span className="bookplate-corner tr" aria-hidden="true" />
          <span className="bookplate-corner bl" aria-hidden="true" />
          <span className="bookplate-corner br" aria-hidden="true" />

          <p className="label-mono auth-plate-label">Ex libris</p>
          <h2 className="auth-plate-title">{isLogin ? "Open your shelf" : "Start a shelf"}</h2>
          <p className="auth-plate-sub">
            {isLogin ? "Your books, characters and conversations are where you left them." : "One account keeps every book and conversation together."}
          </p>

          <form className="auth-form" onSubmit={handleSubmit} noValidate>
            <label className="field">
              <span className="field-label">Username</span>
              <input
                type="text"
                disabled={loading}
                value={username}
                onChange={(e) => setUsername(e.target.value)}
                autoComplete="username"
                autoFocus
              />
            </label>

            <label className="field">
              <span className="field-label">Password</span>
              <span className="field-with-action">
                <input
                  type={showPassword ? "text" : "password"}
                  disabled={loading}
                  value={password}
                  onChange={(e) => setPassword(e.target.value)}
                  autoComplete={isLogin ? "current-password" : "new-password"}
                />
                <button
                  type="button"
                  className="field-action"
                  onClick={() => setShowPassword((v) => !v)}
                  aria-label={showPassword ? "Hide password" : "Show password"}
                >
                  <Icon name={showPassword ? "eyeOff" : "eye"} size={16} />
                </button>
              </span>
            </label>

            {error && (
              <motion.p
                className="form-error"
                role="alert"
                initial={{ opacity: 0, y: -4 }}
                animate={{ opacity: 1, y: 0 }}
              >
                {error}
              </motion.p>
            )}

            <Button type="submit" variant="primary" size="lg" className="auth-submit" loading={loading}>
              {isLogin ? "Sign in" : "Create account"}
            </Button>
          </form>

          <p className="auth-switch">
            {isLogin ? "New here?" : "Already have a shelf?"}{" "}
            <button type="button" onClick={toggleMode} disabled={loading}>
              {isLogin ? "Create an account" : "Sign in"}
            </button>
          </p>
        </div>
      </motion.section>
    </div>
  );
}
