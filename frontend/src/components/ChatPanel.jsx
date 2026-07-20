import { useEffect, useRef, useState } from "react";
import { sendMessage, ApiError } from "../api.js";

function DossierRail({ character, open, onClose }) {
  return (
    <aside className={`dossier-rail ${open ? "is-open" : ""}`} aria-hidden={!open}>
      <div className="dossier-rail-inner">
        <div className="dossier-rail-head">
          <span className="eyebrow">Marginalia</span>
          <button className="icon-btn" onClick={onClose} aria-label="Close dossier">
            ×
          </button>
        </div>
        <h3>{character.name}</h3>
        {character.aliases?.length > 0 && (
          <p className="dossier-aliases">also called {character.aliases.join(", ")}</p>
        )}

        <dl className="dossier-notes">
          <div>
            <dt>Personality</dt>
            <dd>{character.personality_summary}</dd>
          </div>
          <div>
            <dt>Speech style</dt>
            <dd>{character.speech_style}</dd>
          </div>
          <div>
            <dt>Known backstory</dt>
            <dd>{character.known_backstory}</dd>
          </div>
          <div>
            <dt>Key relationships</dt>
            <dd>{character.key_relationships}</dd>
          </div>
          {character.unresolved_questions && (
            <div className="dossier-note-marginal">
              <dt>Left unsaid by the text</dt>
              <dd>{character.unresolved_questions}</dd>
            </div>
          )}
        </dl>
      </div>
    </aside>
  );
}

export default function ChatPanel({ bookId, character, messages, onNewMessages }) {
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [dossierOpen, setDossierOpen] = useState(false);
  const scrollRef = useRef(null);

  useEffect(() => {
    setDossierOpen(false);
  }, [character.id]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending]);

  const handleSend = async (e) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || sending) return;

    setError(null);
    setDraft("");
    setSending(true);
    const userMsg = { role: "user", content: text, id: crypto.randomUUID() };
    onNewMessages(character.id, [...messages, userMsg]);

    try {
      const res = await sendMessage(bookId, character.id, text);
      const replyMsg = {
        role: "assistant",
        content: res.reply,
        chunks: res.used_context_chunks,
        id: crypto.randomUUID(),
      };
      onNewMessages(character.id, [...messages, userMsg, replyMsg]);
    } catch (e2) {
      const msg = e2 instanceof ApiError ? e2.message : "That message didn't get through.";
      setError(msg);
    } finally {
      setSending(false);
    }
  };

  return (
    <section className="chat-panel">
      <header className="chat-header">
        <div className="chat-header-id">
          <span className="pin pin-brass" aria-hidden="true">
            {character.name[0]}
          </span>
          <div>
            <h2>{character.name}</h2>
            <p className="chat-header-style">{character.speech_style}</p>
          </div>
        </div>
        <button className="dossier-toggle" onClick={() => setDossierOpen((v) => !v)}>
          Dossier {dossierOpen ? "▸" : "◂"}
        </button>
      </header>

      <div className="chat-body">
        <div className="chat-scroll" ref={scrollRef}>
          {messages.length === 0 && (
            <div className="chat-empty">
              <p>
                The page is blank. Ask <strong>{character.name}</strong> something —
                even something the book never says outright.
              </p>
            </div>
          )}

          {messages.map((m) => (
            <div key={m.id} className={`bubble-row ${m.role}`}>
              <div className={`bubble ${m.role}`}>
                <p>{m.content}</p>
                {m.role === "assistant" && (
                  <span className="chunk-stamp" title="Passages retrieved from the novel to ground this reply">
                    {m.chunks > 0
                      ? `${m.chunks} passage${m.chunks === 1 ? "" : "s"} consulted`
                      : "answered from character alone"}
                  </span>
                )}
              </div>
            </div>
          ))}

          {sending && (
            <div className="bubble-row assistant">
              <div className="bubble assistant is-thinking">
                <span className="ink-dot" />
                <span className="ink-dot" />
                <span className="ink-dot" />
              </div>
            </div>
          )}
        </div>

        {error && (
          <div className="chat-error" role="alert">
            {error}
          </div>
        )}

        <form className="chat-input-row" onSubmit={handleSend}>
          <input
            type="text"
            value={draft}
            onChange={(e) => setDraft(e.target.value)}
            placeholder={`Write to ${character.name}…`}
            disabled={sending}
            aria-label={`Message to ${character.name}`}
          />
          <button type="submit" className="send-btn" disabled={sending || !draft.trim()} aria-label="Send message">
            ✒︎
          </button>
        </form>
      </div>

      <DossierRail character={character} open={dossierOpen} onClose={() => setDossierOpen(false)} />
    </section>
  );
}
