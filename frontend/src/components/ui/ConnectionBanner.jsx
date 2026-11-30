import { AnimatePresence, motion } from "framer-motion";
import Button from "./Button.jsx";
import "./connection-banner.css";

export default function ConnectionBanner({ show, baseUrl, onRetry, retrying }) {
  return (
    <AnimatePresence>
      {show && (
        <motion.div
          className="connection-banner"
          initial={{ y: -60, opacity: 0 }}
          animate={{ y: 0, opacity: 1 }}
          exit={{ y: -60, opacity: 0 }}
          transition={{ type: "spring", stiffness: 340, damping: 30 }}
          role="alert"
        >
          <span className="connection-dot" aria-hidden="true" />
          {/localhost|127\.0\.0\.1/.test(baseUrl) ? (
            <p>
              Can&apos;t reach the backend at <code className="font-mono">{baseUrl}</code>. Start it with{" "}
              <code className="font-mono">uvicorn app.main:app --reload</code>.
            </p>
          ) : (
            <p>
              The server is waking up. Free hosting puts it to sleep when nobody has used it for a while, and it
              takes up to a minute to start. This page keeps trying.
            </p>
          )}
          <Button size="sm" variant="secondary" onClick={onRetry} loading={retrying}>
            Retry
          </Button>
        </motion.div>
      )}
    </AnimatePresence>
  );
}
