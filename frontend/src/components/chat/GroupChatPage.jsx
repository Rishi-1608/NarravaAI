import { useEffect, useRef, useState } from "react";
import { motion } from "framer-motion";
import { sendGroupMessage, fetchGroup, addGroupMembers, sendUniversalGroupMessage, fetchUniversalGroup, ApiError } from "../../lib/api.js";
import { useToast } from "../../context/ToastContext.jsx";
import GroupMessageBubble from "./GroupMessageBubble.jsx";
import GroupMemberPicker from "./GroupMemberPicker.jsx";
import ScenarioSelector from "./ScenarioSelector.jsx";
import TypingIndicator from "./TypingIndicator.jsx";
import Composer from "./Composer.jsx";
import EmptyState from "../ui/EmptyState.jsx";
import Fab from "../ui/Fab.jsx";
import "./chat-page.css";
import "./group-chat.css";

const PALETTES = [
  ["#5B4FE8", "#8B7FFF"],
  ["#D89A3D", "#F2CD8A"],
  ["#1F9C82", "#6FD4B7"],
  ["#E1483D", "#F0968E"],
];

function initials(name) {
  return name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((w) => w[0]?.toUpperCase())
    .join("");
}

function paletteFor(id) {
  let hash = 0;
  for (let i = 0; i < id.length; i++) hash = (hash * 31 + id.charCodeAt(i)) >>> 0;
  return PALETTES[hash % PALETTES.length];
}

function sleep(ms) {
  return new Promise((resolve) => setTimeout(resolve, ms));
}

export default function GroupChatPage({ bookId, allCharacters, group, onGroupUpdated, onBackToLibrary }) {
  const toast = useToast();
  const [characterIds, setCharacterIds] = useState(group.character_ids || []);
  const [messages, setMessages] = useState([]);
  const [loadingHistory, setLoadingHistory] = useState(true);
  const [draft, setDraft] = useState("");
  const [sending, setSending] = useState(false);
  const [typingAs, setTypingAs] = useState(null);
  const [error, setError] = useState(null);
  const [pickerOpen, setPickerOpen] = useState(false);
  const [showScrollTop, setShowScrollTop] = useState(false);
  const [activeScenario, setActiveScenario] = useState(null);
  const scrollRef = useRef(null);

  const members = allCharacters.filter((c) =>
    group.characters?.some((gc) => gc.book_id === c.book_id && gc.character_id === c.id) ||
    characterIds.includes(c.id)
  );

  useEffect(() => {
    let cancelled = false;
    setLoadingHistory(true);
    setError(null);

    const loadHistory = bookId
      ? fetchGroup(bookId, group.group_id)
      : fetchUniversalGroup(group.group_id, activeScenario);

    loadHistory
      .then((res) => {
        if (cancelled) return;
        if (res.character_ids) {
          setCharacterIds(res.character_ids);
        }
        setMessages(
          res.messages.map((m) => ({
            id: crypto.randomUUID(),
            role: m.role,
            characterId: m.character_id,
            characterName: m.character_name,
            content: m.content,
          }))
        );
      })
      .catch((err) => {
        console.error("Failed to load group history:", err);
      })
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
    const onScroll = () => setShowScrollTop(el.scrollTop > 320);
    el.addEventListener("scroll", onScroll);
    return () => el.removeEventListener("scroll", onScroll);
  }, []);

  const revealTurns = async (turns) => {
    for (const t of turns) {
      setTypingAs(t.character_name);
      await sleep(520 + Math.random() * 420);
      setTypingAs(null);
      setMessages((prev) => [
        ...prev,
        {
          id: crypto.randomUUID(),
          role: "character",
          characterId: t.character_id,
          characterName: t.character_name,
          content: t.reply,
          chunks: t.used_context_chunks,
        },
      ]);
      await sleep(180);
    }
  };

  const handleSend = async (e) => {
    e.preventDefault();
    const text = draft.trim();
    if (!text || sending) return;

    setError(null);
    setDraft("");
    setSending(true);
    setMessages((prev) => [...prev, { id: crypto.randomUUID(), role: "user", content: text }]);

    try {
      const res = bookId
        ? await sendGroupMessage(bookId, group.group_id, text)
        : await sendUniversalGroupMessage(group.group_id, text, activeScenario);
      setSending(false);
      await revealTurns(res.messages);
    } catch (e2) {
      setSending(false);
      const msg = e2 instanceof ApiError ? e2.message : "Message delivery failed.";
      setError(msg);
      toast.error(msg, "Message not sent");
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
      toast.success(`${names.join(", ")} joined the chat.`, "Group updated");
    } catch (e2) {
      const msg = e2 instanceof ApiError ? e2.message : "Couldn't add members.";
      toast.error(msg, "Failed to add");
    }
  };

  return (
    <div className="chat-page group-chat-page">
      <section className="chat-panel group-chat-panel">
        <motion.header
          className="chat-header"
          initial={{ opacity: 0, y: -8 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3 }}
        >
          <div className="chat-header-id">
            <button className="rail-back group-back" onClick={onBackToLibrary} aria-label="Back to library" title="Back to library">
              <svg viewBox="0 0 16 16" width="14" height="14">
                <path d="M12 3 5 8l7 5" stroke="currentColor" strokeWidth="1.7" fill="none" strokeLinecap="round" strokeLinejoin="round" />
              </svg>
            </button>
            <div className="group-avatar-stack">
              {members.slice(0, 4).map((m) => {
                const [from, to] = paletteFor(m.id);
                return (
                  <span key={m.id} className="chat-header-avatar group-stack-avatar" style={{ background: `linear-gradient(155deg, ${from}, ${to})` }} title={m.name}>
                    {initials(m.name)}
                  </span>
                );
              })}
            </div>
            <div>
              <h2>{group.name}</h2>
              <p className="chat-header-style">{members.map((m) => m.name).join(", ")}</p>
            </div>
          </div>
          <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
            <ScenarioSelector
              activeScenario={activeScenario}
              onScenarioChange={setActiveScenario}
            />
            <button className="dossier-toggle" onClick={() => setPickerOpen(true)}>
              + Add character
            </button>
          </div>
        </motion.header>

        <div className="chat-body">
          <div className="chat-scroll" ref={scrollRef}>
            {!loadingHistory && messages.length === 0 && (
              <EmptyState
                icon="🗨️"
                title={`Say hello to the group`}
                description={`${members.map((m) => m.name).join(", ")} will each jump in when they have something to say.`}
              />
            )}

            {messages.map((m) => (
              <GroupMessageBubble key={m.id} message={m} />
            ))}

            {sending && !typingAs && (
              <div className="bubble-row assistant">
                <div className="bubble assistant is-thinking">
                  <TypingIndicator />
                </div>
              </div>
            )}

            {typingAs && (
              <div className="bubble-row assistant group-row">
                <span className="group-bubble-avatar" style={{ background: `linear-gradient(155deg, ${paletteFor(typingAs)[0]}, ${paletteFor(typingAs)[1]})` }}>
                  {initials(typingAs)}
                </span>
                <div className="bubble assistant is-thinking">
                  <span className="group-bubble-name">{typingAs}</span>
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
            disabled={sending || !!typingAs}
            characterName="the group"
          />
        </div>
      </section>

      <GroupMemberPicker
        open={pickerOpen}
        title="Add characters to this chat"
        confirmLabel="Add to group"
        allCharacters={allCharacters}
        excludeIds={characterIds}
        minSelect={1}
        onConfirm={handleAddMembers}
        onClose={() => setPickerOpen(false)}
      />
    </div>
  );
}
