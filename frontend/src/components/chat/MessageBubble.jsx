import { motion } from "framer-motion";
import InkText from "../ui/InkText.jsx";
import Icon from "../ui/Icon.jsx";
import { initials, sealStyle } from "../../lib/characters.js";

/**
 * One line of the script. Character lines: seal + small-caps speaker name +
 * text that inks in when fresh. User lines: quiet, right-aligned.
 * Shared by 1:1 and group chat.
 */
export default function MessageBubble({ message, speakerName, speakerKey, onSpeak, isSpeaking, isSupported, showSeal = true }) {
  const isUser = message.role === "user";

  if (isUser) {
    return (
      <motion.div
        className="line line-user"
        initial={{ opacity: 0, y: 8, x: 8 }}
        animate={{ opacity: 1, y: 0, x: 0 }}
        transition={{ duration: 0.35, ease: [0.16, 1, 0.3, 1] }}
      >
        <span className="label-mono line-you">You</span>
        <p className="line-user-text">{message.content}</p>
      </motion.div>
    );
  }

  const chunks = message.chunks;
  return (
    <motion.div
      className="line line-character"
      initial={{ opacity: 0, y: 10 }}
      animate={{ opacity: 1, y: 0 }}
      transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}
    >
      {showSeal ? (
        <span className="seal line-seal" style={sealStyle(speakerKey || speakerName)} aria-hidden="true">
          {initials(speakerName)}
        </span>
      ) : (
        <span className="line-seal-spacer" aria-hidden="true" />
      )}
      <div className="line-content">
        <span className="speaker-name">{speakerName}</span>
        {message.fresh ? (
          <InkText text={message.content} className="line-text" startDelay={80} />
        ) : (
          <p className="line-text">{message.content}</p>
        )}
        <div className="line-meta">
          {typeof chunks === "number" && (
            <span className="label-mono line-stamp" title="Passages from the book used to ground this reply">
              {chunks > 0 ? `${chunks} passage${chunks === 1 ? "" : "s"} consulted` : "From their profile"}
            </span>
          )}
          {isSupported && onSpeak && (
            <button className={`line-action ${isSpeaking ? "is-active" : ""}`} onClick={onSpeak} aria-label={isSpeaking ? "Stop reading aloud" : "Read aloud"}>
              <Icon name={isSpeaking ? "speakerOff" : "speaker"} size={14} />
              <span>{isSpeaking ? "Stop" : "Listen"}</span>
            </button>
          )}
        </div>
      </div>
    </motion.div>
  );
}
