import { useEffect, useRef, useState } from "react";
import { AnimatePresence, motion } from "framer-motion";
import { sendGroupMessage, fetchGroup, addGroupMembers, sendUniversalGroupMessage, fetchUniversalGroup, ApiError } from "../../lib/api.js";
import { useReadUntil } from "../../lib/readingProgress.js";
import SpoilerSelector from "./SpoilerSelector.jsx";
import { useToast } from "../../context/ToastContext.jsx";
import { initials, sealStyle, prefersReducedMotion } from "../../lib/characters.js";
import MessageBubble from "./MessageBubble.jsx";
import GroupMemberPicker from "./GroupMemberPicker.jsx";
import ScenarioSelector, { ScenarioBanner } from "./ScenarioSelector.jsx";
import TypingIndicator from "./TypingIndicator.jsx";
import Composer from "./Composer.jsx";
import Icon from "../ui/Icon.jsx";
import Fab from "../ui/Fab.jsx";
import "./chat-page.css";
import "./group-chat.css";

const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

export default function GroupChatPage({ bookId, allCharacters, chapters = [], group, onGroupUpdated, onBackToLibrary }) {
  const [readUntil, setReadUntil] = useReadUntil(bookId);
  const toast = useToast();
  const [characterIds, setCharacterIds] = useState(group.character_ids || []);
  const [messages, setMessages] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [typingAs, setTypingAs] = useState(null); // { name, key }
  const [error, setError] = useState(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [showJump, setShowJump] = useState(false);
  const [activeScenario, setActiveScenario] = useState(null);
  const scrollRef = useRef(null);

  const members = allCharacters.filter(
    (c) => group.characters?.some((gc) => gc.book_id === c.book_id && gc.character_id === c.id) || (bookId && characterIds.includes(c.id))
  );
  const keyFor = (characterId) => {
    const m = members.find((c) => c.id === characterId);
    return m ? (bookId ? m.id : `${m.book_id}:${m.id}`) : characterId;
  };

  useEffect(() => {
    let cancelled = false;
    setLoadingHistory(true);
    setError(null);
    const load = bookId ? fetchGroup(bookId, group.group_id) : fetchUniversalGroup(group.group_id, activeScenario);
    load
      .then((res) => {
        if (cancelled) return;
        if (res.character_ids) setCharacterIds(res.character_ids);
        setMessages(
          res.messages.map((m) => ({ id: crypto.randomUUID(), role: m.role, characterId: m.character_id, characterName: m.character_name, content: m.content }))
        );
      })
      .catch((err) => console.error("Failed to load group history:", err))
      .finally(() => !cancelled && setLoadingHistory(false));
    return () => {
      cancelled = true;
    };
  }, [bookId, group.group_id, activeScenario]);

  useEffect(() => {
    scrollRef.current?.scrollTo({ top: scrollRef.current.scrollHeight, behavior: "smooth" });
  }, [messages, sending, typingAs]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return undefined;
    const onScroll = () => setShowJump(el.scrollHeight - el.scrollTop - el.clientHeight > 400);
    el.addEventListener("scroll", onScroll, { passive: true });
    return () => el.removeEventListener("scroll", onScroll);
  }, []);

  // Reveal each speaker in turn so the scene plays out like a conversation.
  const revealTurns = async (turns) => {
    const fast = prefersReducedMotion();
    for (const t of turns) {
      setTypingAs({ name: t.character_name, key: keyFor(t.character_id) });
      if (!fast) await sleep(650 + Math.random() * 450);
      setTypingAs(null);
      setMessages((prev) => [
        ...prev,
        { id: crypto.randomUUID(), role: "character", characterId: t.character_id, characterName: t.character_name, content: t.reply, chunks: t.used_context_chunks, fresh: true },
      ]);
      if (!fast) await sleep(Math.min(1800, t.reply.split(/\s+/).length * 34) + 250);
    }
  };

  const handleSend = async (e) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || sending || typingAs) return;
    setError(null);
    setDraft("");
    setSending(true);
    setMessages((prev) => [...prev, { id: crypto.randomUUID(), role: "user", content: text }]);
    try {
      const res = bookId ? await sendGroupMessage(bookId, group.group_id, text, readUntil) : await sendUniversalGroupMessage(group.group_id, text, activeScenario);
      setSending(false);
      await revealTurns(res.messages);
    } catch (e2) {
      setSending(false);
      setDraft(text);
      setError(e2 instanceof ApiError ? e2.message : "Your message didn't reach the server. Check the connection and send it again.");
    }
  };

  const handleAddMembers = async (newIds) => {
    setPickerOpen(false);
    if (!newIds.length) return;
    try {
      const updated = await addGroupMembers(bookId, group.group_id, newIds);
      setCharacterIds(updated.character_ids);
      onGroupUpdated?.(updated);
      const names = allCharacters.filter((c) => newIds.includes(c.id)).map((c) => c.name);
      toast.success(`${names.join(", ")} joined the scene.`, "Scene updated");
    } catch (e2) {
      toast.error(e2 instanceof ApiError ? e2.message : "Couldn't add those characters.", "Not added");
    }
  };

  // Hide the seal when the same character speaks twice in a row.
  let prevSpeaker = null;

  return (
    <div className="chat chat-group">
      <section className="chat-panel">
        <motion.header className="chat-head" initial={{ opacity: 0, y: -8 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.4 }}>
          <div className="chat-head-id">
            <button className="rail-back" onClick={onBackToLibrary} aria-label="Back" title="Back">
              <Icon name="back" size={16} />
            </button>
            <span className="group-seals" aria-hidden="true">
              {members.slice(0, 4).map((m) => (
                <span key={`${m.book_id}:${m.id}`} className="seal group-seal" style={sealStyle(bookId ? m.id : `${m.book_id}:${m.id}`)} title={m.name}>
                  {initials(m.name)}
                </span>
              ))}
            </span>
            <div className="chat-head-copy">
              <h2>{group.name}</h2>
              <p>{members.map((m) => m.name).join(" · ") || "Loading the cast…"}</p>
            </div>
          </div>
          <div className="chat-head-actions">
            {!bookId && <ScenarioSelector activeScenario={activeScenario} onScenarioChange={setActiveScenario} />}
            {bookId && <SpoilerSelector chapters={chapters} until={readUntil} onChange={setReadUntil} />}
            {bookId && (
              <button className="tool-btn" onClick={() => setPickerOpen(true)}>
                <Icon name="plus" size={15} />
                <span>Add character</span>
              </button>
            )}
          </div>
        </motion.header>

        <ScenarioBanner scenario={activeScenario} onClear={() => setActiveScenario(null)} />

        <div className="chat-body">
          <div className="chat-scroll" ref={scrollRef}>
            <div className="script">
              {!loadingHistory && messages.length === 0 && !sending && (
                <motion.div className="script-opening" initial={{ opacity: 0, y: 12 }} animate={{ opacity: 1, y: 0 }} transition={{ duration: 0.6 }}>
                  <span className="label-mono">Scene opens</span>
                  <p className="script-opening-title">
                    <em>{members.length}</em> characters, one room.
                  </p>
                  <p className="script-opening-sub">Say something to the group. Whoever it concerns will answer — the others may weigh in.</p>
                </motion.div>
              )}

              {messages.map((m) => {
                const sameAsPrev = m.role !== "user" && prevSpeaker === m.characterId;
                prevSpeaker = m.role === "user" ? null : m.characterId;
                return (
                  <MessageBubble
                    key={m.id}
                    message={m}
                    speakerName={m.characterName || "Someone"}
                    speakerKey={keyFor(m.characterId)}
                    showSeal={!sameAsPrev}
                  />
                );
              })}

              <AnimatePresence>
                {sending && !typingAs && <TypingIndicator key="deciding" />}
                {typingAs && <TypingIndicator key={`t-${typingAs.name}`} name={typingAs.name} sealKey={typingAs.key} />}
              </AnimatePresence>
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
            <Composer value={draft} onChange={setDraft} onSubmit={handleSend} disabled={sending || !!typingAs} characterName="the room" />
          </div>
        </div>
      </section>

      <GroupMemberPicker
        open={pickerOpen}
        title="Bring someone into the scene"
        confirmLabel="Add to scene"
        allCharacters={allCharacters}
        excludeIds={characterIds}
        minSelect={1}
        onConfirm={handleAddMembers}
        onClose={() => setPickerOpen(false)}
      />
    </div>
  );
}
