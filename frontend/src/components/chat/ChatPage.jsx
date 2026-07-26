import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { sendMessage, fetchChatHistory, ApiError } from "../../lib/api.js";
import { useToast } from "../../context/ToastContext.jsx";
import { useSpeech } from "../../hooks/useSpeech.js";
import CharacterRail from "./CharacterRail.jsx";
import MessageBubble from "./MessageBubble.jsx";
import TypingIndicator from "./TypingIndicator.jsx";
import Composer from "./Composer.jsx";
import DossierDrawer from "./DossierDrawer.jsx";
import ScenarioSelector from "./ScenarioSelector.jsx";
import EmptyState from "../ui/EmptyState.jsx";
import Fab from "../ui/Fab.jsx";
import "./chat-page.css";

export default function ChatPage({ bookId, characters, character, messages, onNewMessages, onSelectCharacter, onBackToLibrary }) {
  const toast = useToast();
  const speech = useSpeech();
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [dossierOpen, setDossierOpen] = useState(false);
  const [showScrollTop, setShowScrollTop] = useState(false);
  const [activeScenario, setActiveScenario] = useState(null);
  const scrollRef = useRef(null);

  useEffect(() => {
    setDossierOpen(false);
    setError(null);
    setActiveScenario(null);
  }, [character.id]);

  // Reload chat history when scenario changes
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const history = await fetchChatHistory(bookId, character.id, activeScenario);
        if (cancelled) return;
        const mapped = history.map((h) => ({
          role: h.role,
          content: h.content,
          id: crypto.randomUUID(),
        }));
        onNewMessages(character.id, mapped);
      } catch (e) {
        if (!cancelled) console.error("Failed to load scenario history:", e);
      }
    })();
    return () => { cancelled = true; };
  }, [activeScenario, character.id]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return undefined;
    const onScroll = () => setShowScrollTop(el.scrollTop > 320);
    el.addEventListener("scroll", onScroll);
    return () => el.removeEventListener("scroll", onScroll);
  }, []);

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
      const res = await sendMessage(bookId, character.id, text, activeScenario);
      const replyMsg = {
        role: "assistant",
        content: res.reply,
        chunks: res.used_context_chunks,
        id: crypto.randomUUID(),
      };
      onNewMessages(character.id, [...messages, userMsg, replyMsg]);

      if (speech.autoSpeak) {
        speech.speak(replyMsg.id, res.reply, character.name, character.personality_summary);
      }
    } catch (e2) {
      const msg = e2 instanceof ApiError ? e2.message : "Message delivery failed.";
      setError(msg);
      toast.error(msg, "Message not sent");
    } finally {
      setSending(false);
    }
  };

  return (
    <div className="chat-page">
      <CharacterRail
        characters={characters}
        activeId={character.id}
        onSelect={onSelectCharacter}
        onBackToLibrary={onBackToLibrary}
      />

      <section className="chat-panel">
        <motion.header
          className="chat-header"
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
          key={character.id}
        >
          <div className="chat-header-id">
            <span className="chat-header-avatar">{character.name[0]}</span>
            <div>
              <h2>{character.name}</h2>
              <p className="chat-header-style">{character.speech_style}</p>
            </div>
          </div>
          <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
            <ScenarioSelector
              activeScenario={activeScenario}
              onScenarioChange={setActiveScenario}
            />
            {speech.isSupported && (
              <button
                className={`dossier-toggle ${speech.autoSpeak ? "active" : ""}`}
                onClick={speech.toggleAutoSpeak}
                title={speech.autoSpeak ? "Voice output enabled (click to disable)" : "Enable voice output"}
                style={{ fontSize: "13px" }}
              >
                {speech.autoSpeak ? "🔊 Voice ON" : "🔇 Voice OFF"}
              </button>
            )}
            <button className="dossier-toggle" onClick={() => setDossierOpen((v) => !v)}>
              {dossierOpen ? "Close dossier" : "Dossier"}
            </button>
          </div>
        </motion.header>

        <div className="chat-body">
          <div className="chat-scroll" ref={scrollRef}>
            {messages.length === 0 && (
              <EmptyState
                icon="💬"
                title={`Say hello to ${character.name}`}
                description={`Ask about their past, their motives, or the relationships and secrets implied by the story.`}
              />
            )}

            {messages.map((m) => (
              <MessageBubble
                key={m.id}
                message={m}
                isSupported={speech.isSupported}
                isSpeaking={speech.speakingId === m.id && speech.isPlaying}
                onSpeak={() => speech.speak(m.id, m.content, character.name, character.personality_summary)}
              />
            ))}

            {sending && (
              <div className="bubble-row assistant">
                <div className="bubble assistant is-thinking">
                  <TypingIndicator />
                </div>
              </div>
            )}
          </div>

          <Fab
            show={showScrollTop}
            onClick={() => scrollRef.current?.scrollTo({ top: 0, behavior: "smooth" })}
            label="Scroll to top"
            position="fixed"
            icon={
              <svg viewBox="0 0 16 16" width="14" height="14">
                <path d="M8 13V3m0 0L3.5 7.5M8 3l4.5 4.5" stroke="currentColor" strokeWidth="1.8" fill="none" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            }
          />

          {error && (
            <div className="chat-error" role="alert">
              {error}
            </div>
          )}

          <Composer
            value={draft}
            onChange={setDraft}
            onSubmit={handleSend}
            disabled={sending}
            characterName={character.name}
          />
        </div>
      </section>

      <DossierDrawer character={character} open={dossierOpen} onClose={() => setDossierOpen(false)} />
    </div>
  );
}
