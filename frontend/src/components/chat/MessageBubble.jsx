import { motion } from "framer-motion";

export default function MessageBubble({ message, onSpeak, isSpeaking, isSupported }) {
  const isUser = message.role === "user";

  return (
    <motion.div
      className={`bubble-row ${message.role}`}
      initial={{ opacity: 0, y: 10, scale: 0.98 }}
      animate={{ opacity: 1, y: 0, scale: 1 }}
      transition={{ duration: 0.28, ease: [0.16, 1, 0.3, 1] }}
    >
      <div className={`bubble ${message.role}`}>
        <p>{message.content}</p>
        {!isUser && (
          <div className="bubble-footer" style={{ display: "flex", alignItems: "center", justifyContent: "space-between", gap: "8px", marginTop: "4px" }}>
            <span className="chunk-stamp" title="Retrieved text passages used to ground this reply">
              {message.chunks > 0
                ? `${message.chunks} passage${message.chunks === 1 ? "" : "s"} consulted`
                : "Reasoning from character profile"}
            </span>

            {isSupported && onSpeak && (
              <button
                className={`speech-btn ${isSpeaking ? "playing" : ""}`}
                onClick={onSpeak}
                title={isSpeaking ? "Stop speaking" : "Listen to character voice"}
                style={{
                  background: "none",
                  border: "none",
                  cursor: "pointer",
                  fontSize: "12px",
                  padding: "2px 6px",
                  borderRadius: "4px",
                  opacity: 0.8,
                  transition: "opacity 0.2s, color 0.2s"
                }}
              >
                {isSpeaking ? "🔊 Stop" : "🔊 Listen"}
              </button>
            )}
          </div>
        )}
      </div>
    </motion.div>
  );
}
