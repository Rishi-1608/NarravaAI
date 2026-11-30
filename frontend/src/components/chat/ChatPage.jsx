import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { streamMessage, fetchChatHistory, createShare, shareUrl, ApiError } from "../../lib/api.js";
import { useReadUntil } from "../../lib/readingProgress.js";
import { useToast } from "../../context/ToastContext.jsx";
import { useSpeech } from "../../hooks/useSpeech.js";
import { sealStyle, initials } from "../../lib/characters.js";
import CharacterRail from "./CharacterRail.jsx";
import MessageBubble from "./MessageBubble.jsx";
import TypingIndicator from "./TypingIndicator.jsx";
import Composer from "./Composer.jsx";
import DossierDrawer from "./DossierDrawer.jsx";
import ScenarioSelector, { ScenarioBanner } from "./ScenarioSelector.jsx";
import SpoilerSelector from "./SpoilerSelector.jsx";
import Icon from "../ui/Icon.jsx";
import Fab from "../ui/Fab.jsx";
import "./chat-page.css";

const STARTERS = [
  "What do you want most, and what's stopping you?",
  "Who in your story do you trust least?",
  "Tell me about the moment everything changed.",
];

export default function ChatPage({ bookId, characters, chapters = [], character, messages, onNewMessages, onSelectCharacter, onBackToLibrary }) {
  const toast = useToast();
  const speech = useSpeech();
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState(null);
  const [dossierOpen, setDossierOpen] = useState(false);
  const [showJump, setShowJump] = useState(false);
  const [activeScenario, setActiveScenario] = useState(null);
  const [streaming, setStreaming] = useState(null); // { id, content } while the reply is being written
  const [readUntil, setReadUntil] = useReadUntil(bookId);
  const scrollRef = useRef(null);

  useEffect(() => {
    setDossierOpen(false);
    setError(null);
    setActiveScenario(null);
  }, [character.id]);

  // Load history for this character (and the active what-if scenario).
  useEffect(() => {
    let cancelled = false;
    fetchChatHistory(bookId, character.id, activeScenario)
      .then((history) => {
        if (cancelled) return;
        onNewMessages(
          character.id,
          history.map((h) => ({ role: h.role, content: h.content, id: crypto.randomUUID() }))
        );
      })
      .catch((e) => !cancelled && console.error("Failed to load history:", e));
    return () => {
      cancelled = true;
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [activeScenario, character.id, bookId]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending, streaming?.content]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return undefined;
    const onScroll = () => setShowJump(el.scrollHeight - el.scrollTop - el.clientHeight > 400);
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => el.removeEventListener("scroll", onScroll);
  }, []);

  const send = async (text) => {
    if (!text || sending) return;
    setError(null);
    setDraft("");
    setSending(true);
    const userMsg = { role: "user", content: text, id: crypto.randomUUID() };
    onNewMessages(character.id, [...messages, userMsg]);

    const replyId = crypto.randomUUID();
    try {
      const reply = await streamMessage(bookId, character.id, text, {
        scenario: activeScenario,
        untilChapter: readUntil,
        onDelta: (soFar) => setStreaming({ id: replyId, content: soFar }),
      });
      const replyMsg = { role: "assistant", content: reply, id: replyId };
      onNewMessages(character.id, [...messages, userMsg, replyMsg]);
      if (speech.autoSpeak) speech.speak(replyMsg.id, reply, character.name, character.personality_summary);
    } catch (e2) {
      const msg = e2 instanceof ApiError ? e2.message : "Your message didn't reach the server. Check the connection and send it again.";
      setError(msg);
      setDraft(text); // give the words back so nothing is lost
    } finally {
      setStreaming(null);
      setSending(false);
    }
  };

  const [sharing, setSharing] = useState(false);
  const handleShare = async () => {
    setSharing(true);
    try {
      const { id } = await createShare(bookId, character.id, activeScenario);
      const url = shareUrl(id);
      try {
        await navigator.clipboard.writeText(url);
        toast.success("Anyone with the link can read this conversation.", "Link copied");
      } catch {
        window.prompt("Copy this link to share the conversation:", url);
      }
    } catch (e) {
      toast.error(e.message || "Couldn't share this conversation.", "Share");
    } finally {
      setSharing(false);
    }
  };

  const handleSend = (e) => {
    e.preventDefault();
    send(draft.trim());
  };

  return (
    <div className="chat" style={sealStyle(character.id)}>
      <CharacterRail characters={characters} activeId={character.id} onSelect={onSelectCharacter} onBackToLibrary={onBackToLibrary} />

      <section className="chat-panel">
        <motion.header key={character.id} className="chat-head" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4, ease: [0.16, 1, 0.3, 1] }}>
          <div className="chat-head-id">
            <span className="seal chat-head-seal">{initials(character.name)}</span>
            <div className="chat-head-copy">
              <h2>{character.name}</h2>
              <p>{character.speech_style}</p>
            </div>
          </div>
          <div className="chat-head-actions">
            <SpoilerSelector chapters={chapters} until={readUntil} onChange={setReadUntil} />
            <ScenarioSelector activeScenario={activeScenario} onScenarioChange={setActiveScenario} />
            {speech.isSupported && (
              <button
                className={`tool-btn ${speech.autoSpeak ? "is-on" : ""}`}
                onClick={speech.toggleAutoSpeak}
                aria-pressed={speech.autoSpeak}
                title={speech.autoSpeak ? "Replies are read aloud" : "Read replies aloud"}
              >
                <Icon name={speech.autoSpeak ? "speaker" : "speakerOff"} size={15} />
                <span>{speech.loading && speech.progress < 100 ? `Voice ${speech.progress}%` : "Voice"}</span>
              </button>
            )}
            {messages.length > 0 && (
              <button className="tool-btn" onClick={handleShare} disabled={sharing} title="Copy a public, read-only link to this conversation">
                <Icon name="upload" size={15} />
                <span>{sharing ? "Sharing…" : "Share"}</span>
              </button>
            )}
            <button className={`tool-btn ${dossierOpen ? "is-on" : ""}`} onClick={() => setDossierOpen((v) => !v)} aria-expanded={dossierOpen}>
              <Icon name="scroll" size={15} />
              <span>Dossier</span>
            </button>
          </div>
        </motion.header>

        <ScenarioBanner scenario={activeScenario} onClear={() => setActiveScenario(null)} />

        <div className="chat-body">
          <div className="chat-scroll" ref={scrollRef}>
            <div className="script">
              {messages.length === 0 && !sending && (
                <motion.div className="script-opening" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}>
                  <span className="label-mono">Scene opens</span>
                  <p className="script-opening-title">
                    <em>{character.name}</em> is listening.
                  </p>
                  <p className="script-opening-sub">Ask about their past, their motives, or what the book only hints at.</p>
                  <div className="starters">
                    {STARTERS.map((s) => (
                      <button key={s} className="starter" onClick={() => send(s)}>
                        {s}
                      </button>
                    ))}
                  </div>
                </motion.div>
              )}

              {messages.map((m) => (
                <MessageBubble
                  key={m.id}
                  message={m}
                  speakerName={character.name}
                  speakerKey={character.id}
                  isSupported={speech.isSupported}
                  isSpeaking={speech.speakingId === m.id && (speech.isPlaying || speech.loading)}
                  onSpeak={() => speech.speak(m.id, m.content, character.name, character.personality_summary)}
                />
              ))}

              {streaming && (
                <MessageBubble
                  key={streaming.id}
                  message={{ role: "assistant", content: streaming.content, id: streaming.id }}
                  speakerName={character.name}
                  speakerKey={character.id}
                />
              )}

              <AnimatePresence>{sending && !streaming && <TypingIndicator key="typing" name={character.name} sealKey={character.id} />}</AnimatePresence>
            </div>
          </div>

          <Fab
            show={showJump}
            onClick={() => scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" })}
            label="Jump to latest"
            icon={<Icon name="arrowUp" size={15} style={{ transform: "rotate(180deg)" }} />}
          />

          <div className="chat-foot">
            {error && (
              <div className="chat-error" role="alert">
                <span>{error}</span>
                <button onClick={() => setError(null)} aria-label="Dismiss">
                  <Icon name="close" size={13} />
                </button>
              </div>
            )}
            <Composer value={draft} onChange={setDraft} onSubmit={handleSend} disabled={sending} characterName={character.name.split(" ")[0]} />
          </div>
        </div>
      </section>

      <DossierDrawer character={character} open={dossierOpen} onClose={() => setDossierOpen(false)} />
    </div>
  );
}
