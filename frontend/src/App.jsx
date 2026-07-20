import { useEffect, useMemo, useState } from "react";
import UploadScreen from "./components/UploadScreen.jsx";
import CharacterShelf from "./components/CharacterShelf.jsx";
import ChatPanel from "./components/ChatPanel.jsx";
import { fetchCharacters, checkHealth, ApiError, BASE_URL } from "./api.js";

export default function App() {
  const [book, setBook] = useState(null); // { book_id, title, characters }
  const [activeCharacterId, setActiveCharacterId] = useState(null);
  const [messagesByCharacter, setMessagesByCharacter] = useState({});
  const [resumeId, setResumeId] = useState("");
  const [resumeError, setResumeError] = useState(null);
  const [resumeLoading, setResumeLoading] = useState(false);
  const [backendUp, setBackendUp] = useState(null);

  useEffect(() => {
    let cancelled = false;
    checkHealth().then((ok) => !cancelled && setBackendUp(ok));
    const id = setInterval(() => checkHealth().then((ok) => !cancelled && setBackendUp(ok)), 15000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  const activeCharacter = useMemo(
    () => book?.characters.find((c) => c.id === activeCharacterId) ?? null,
    [book, activeCharacterId]
  );

  const handleUploaded = (result) => {
    setBook({ book_id: result.book_id, title: result.title, characters: result.characters });
    setActiveCharacterId(result.characters[0]?.id ?? null);
    setMessagesByCharacter({});
  };

  const handleResume = async (e) => {
    e.preventDefault();
    const id = resumeId.trim();
    if (!id) return;
    setResumeError(null);
    setResumeLoading(true);
    try {
      const res = await fetchCharacters(id);
      setBook({ book_id: id, title: `Book ${id}`, characters: res.characters });
      setActiveCharacterId(res.characters[0]?.id ?? null);
      setMessagesByCharacter({});
    } catch (err) {
      setResumeError(err instanceof ApiError ? err.message : "Couldn't find that book.");
    } finally {
      setResumeLoading(false);
    }
  };

  const handleChangeBook = () => {
    setBook(null);
    setActiveCharacterId(null);
    setMessagesByCharacter({});
  };

  return (
    <div className="app-shell">
      <div className={`status-bar ${backendUp === false ? "is-down" : ""}`}>
        <span className="status-dot" aria-hidden="true" />
        {backendUp === false
          ? `Can't reach the backend at ${BASE_URL} — start it with "uvicorn app.main:app --reload"`
          : `Connected to ${BASE_URL}`}
      </div>

      {!book && (
        <>
          <UploadScreen onUploaded={handleUploaded} />
          <form className="resume-row" onSubmit={handleResume}>
            <span>Already have a book open elsewhere?</span>
            <input
              value={resumeId}
              onChange={(e) => setResumeId(e.target.value)}
              placeholder="paste a book_id to resume"
            />
            <button type="submit" disabled={resumeLoading}>
              {resumeLoading ? "Looking…" : "Resume"}
            </button>
            {resumeError && <span className="resume-error">{resumeError}</span>}
          </form>
        </>
      )}

      {book && activeCharacter && (
        <div className="reading-room">
          <CharacterShelf
            characters={book.characters}
            activeId={activeCharacterId}
            onSelect={setActiveCharacterId}
            bookTitle={book.title}
            onChangeBook={handleChangeBook}
          />
          <ChatPanel
            bookId={book.book_id}
            character={activeCharacter}
            messages={messagesByCharacter[activeCharacter.id] ?? []}
            onNewMessages={(charId, msgs) =>
              setMessagesByCharacter((prev) => ({ ...prev, [charId]: msgs }))
            }
          />
        </div>
      )}
    </div>
  );
}
