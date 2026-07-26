import { useState } from "react";
import { motion } from "framer-motion";
import { login, signup, ApiError } from "../../lib/api.js";
import { useToast } from "../../context/ToastContext.jsx";
import Button from "../ui/Button.jsx";
import InkUnderline from "../ui/InkUnderline.jsx";
import "./auth-page.css";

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

    if (!u || !p) {
      setError("Please fill in all fields.");
      return;
    }

    if (u.length < 3) {
      setError("Username must be at least 3 characters.");
      return;
    }

    if (p.length < 6) {
      setError("Password must be at least 6 characters.");
      return;
    }

    setError(null);
    setLoading(true);

    try {
      let result;
      if (isLogin) {
        result = await login(u, p);
        toast.success(`Welcome back, ${result.username}!`, "Logged in");
      } else {
        result = await signup(u, p);
        toast.success(`Account created successfully as ${result.username}!`, "Signed up");
      }
      onAuthSuccess(result);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Authentication failed.";
      setError(msg);
      toast.error(msg, isLogin ? "Login failed" : "Sign up failed");
    } finally {
      setLoading(false);
    }
  };

  const toggleMode = () => {
    setIsLogin((prev) => !prev);
    setError(null);
    setUsername("");
    setPassword("");
  };

  return (
    <div className="auth-container">
      <motion.div
        className="auth-card-wrapper"
        initial={{ opacity: 0, y: 30 }}
        animate={{ opacity: 1, y: 0 }}
        transition={{ duration: 0.6, ease: [0.16, 1, 0.3, 1] }}
      >
        <div className="auth-brand">
          <span className="auth-logo-badge">NarravaAI</span>
          <h1 className="auth-title">
            {isLogin ? "Sign in to" : "Create an"} <em>Account</em>
          </h1>
          <InkUnderline width={120} delay={300} className="auth-underline" />
          <p className="auth-subtitle">
            {isLogin
              ? "Access your novels, characters, and conversation logs."
              : "Start indexing your novel manuscripts and chat with their characters."}
          </p>
        </div>

        <form className="auth-form" onSubmit={handleSubmit}>
          {error && (
            <motion.div
              className="auth-error-banner"
              initial={{ opacity: 0, scale: 0.95 }}
              animate={{ opacity: 1, scale: 1 }}
              transition={{ duration: 0.2 }}
            >
              <span>{error}</span>
            </motion.div>
          )}

          <div className="auth-field">
            <label htmlFor="username">Username</label>
            <input
              id="username"
              type="text"
              required
              disabled={loading}
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="Enter your username"
              autoComplete="username"
            />
          </div>

          <div className="auth-field">
            <label htmlFor="password">Password</label>
            <div className="auth-password-input-wrapper">
              <input
                id="password"
                type={showPassword ? "text" : "password"}
                required
                disabled={loading}
                value={password}
                onChange={(e) => setPassword(e.target.value)}
                placeholder="••••••••"
                autoComplete={isLogin ? "current-password" : "new-password"}
              />
              <button
                type="button"
                className="auth-password-toggle"
                onClick={() => setShowPassword(!showPassword)}
                tabIndex="-1"
                aria-label={showPassword ? "Hide password" : "Show password"}
              >
                {showPassword ? (
                  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M17.94 17.94A10.07 10.07 0 0 1 12 20c-7 0-11-8-11-8a18.45 18.45 0 0 1 5.06-5.94M9.9 4.24A9.12 9.12 0 0 1 12 4c7 0 11 8 11 8a18.5 18.5 0 0 1-2.16 3.19m-6.72-1.07a3 3 0 1 1-4.24-4.24" />
                    <line x1="1" y1="1" x2="23" y2="23" />
                  </svg>
                ) : (
                  <svg viewBox="0 0 24 24" width="16" height="16" fill="none" stroke="currentColor" strokeWidth="2" strokeLinecap="round" strokeLinejoin="round">
                    <path d="M1 12s4-8 11-8 11 8 11 8-4 8-11 8-11-8-11-8z" />
                    <circle cx="12" cy="12" r="3" />
                  </svg>
                )}
              </button>
            </div>
          </div>

          <Button
            type="submit"
            variant="primary"
            className="auth-submit-btn"
            loading={loading}
          >
            {isLogin ? "Sign In" : "Sign Up"}
          </Button>
        </form>

        <div className="auth-footer">
          <span>
            {isLogin ? "New to NarravaAI?" : "Already have an account?"}
          </span>
          <button type="button" className="auth-mode-toggle" onClick={toggleMode} disabled={loading}>
            {isLogin ? "Create an account" : "Sign in here"}
          </button>
        </div>
      </motion.div>
    </div>
  );
}
