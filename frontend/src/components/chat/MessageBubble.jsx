import { motion } from "framer-motion";

export default function MessageBubble({ message }) {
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
          <span className="chunk-stamp" title="Retrieved text passages used to ground this reply">
            {message.chunks > 0
              ? `${message.chunks} passage${message.chunks === 1 ? "" : "s"} consulted`
              : "Reasoning from character profile"}
          </span>
        )}
      </div>
    </motion.div>
  );
}
