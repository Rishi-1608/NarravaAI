import { useEffect, useState } from "react";
import { fetchShare } from "../../lib/api.js";
import MessageBubble from "../chat/MessageBubble.jsx";
import AuroraBackground from "../ui/AuroraBackground.jsx";
import "../chat/chat-page.css";
import "./shared-chat.css";

/** A conversation someone shared: public, read-only, no login. */
export default function SharedChatPage({ shareId }) {
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);

  useEffect(() => {
    fetchShare(shareId).then(setData).catch((e) => setError(e.message));
  }, [shareId]);

  useEffect(() => {
    if (data) document.title = `${data.character_name} · ${data.book_title} — Narrava`;
  }, [data]);

  return (
    <div className="app-shell shared-shell">
      <AuroraBackground variant="full" />
      <main className="shared-main">
        {error && <p className="shared-muted">{error}</p>}
        {!error && !data && <p className="shared-muted">Opening the conversation…</p>}
        {data && (
          <>
            <header className="shared-head">
              <span className="label-mono">A conversation from</span>
              <h1>
                <em>{data.book_title}</em>
              </h1>
              <p>
                with <strong>{data.character_name}</strong>
                {data.scenario ? ` · what if: ${data.scenario}` : ""}
              </p>
            </header>
            <div className="script shared-script">
              {data.messages.map((m, i) => (
                <MessageBubble
                  key={i}
                  message={{ role: m.role, content: m.content, id: String(i) }}
                  speakerName={data.character_name}
                  speakerKey={data.character_id}
                />
              ))}
            </div>
            <footer className="shared-foot">
              <a className="pill-btn" href={window.location.pathname}>
                Talk to the characters in your own books
              </a>
            </footer>
          </>
        )}
      </main>
    </div>
  );
}
