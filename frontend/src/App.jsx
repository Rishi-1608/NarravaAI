import { useEffect, useMemo, useState } from "react";
import { checkHealth, fetchCharacters, ApiError, BASE_URL } from "./lib/api.js";
import { useToast } from "./context/ToastContext.jsx";
import { useTheme } from "./context/ThemeContext.jsx";
import Header from "./components/layout/Header.jsx";
import PageTransition from "./components/layout/PageTransition.jsx";
import AuroraBackground from "./components/ui/AuroraBackground.jsx";
import ConnectionBanner from "./components/ui/ConnectionBanner.jsx";
import CommandPalette from "./components/ui/CommandPalette.jsx";
import UploadPage from "./components/upload/UploadPage.jsx";
import LibraryPage from "./components/library/LibraryPage.jsx";
import ChatPage from "./components/chat/ChatPage.jsx";

export default function App() {
  const toast = useToast();
  const { resolved: theme, setMode } = useTheme();

  const [book, setBook] = useState(null); // { book_id, title, characters }
  const [activeCharacterId, setActiveCharacterId] = useState(null);
  const [messagesByCharacter, setMessagesByCharacter] = useState({});
  const [backendUp, setBackendUp] = useState(null);
  const [retrying, setRetrying] = useState(false);
  const [resumeLoading, setResumeLoading] = useState(false);
  const [resumeError, setResumeError] = useState(null);

  useEffect(() => {
    let cancelled = false;
    checkHealth().then((ok) => !cancelled && setBackendUp(ok));
    const id = setInterval(() => checkHealth().then((ok) => !cancelled && setBackendUp(ok)), 15000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  const view = !book ? "upload" : !activeCharacterId ? "library" : "chat";

  const activeCharacter = useMemo(
    () => book?.characters?.find((c) => c.id === activeCharacterId) ?? null,
    [book, activeCharacterId]
  );

  const handleUploaded = (result) => {
    setBook({ book_id: result.book_id, title: result.title, characters: result.characters });
    setActiveCharacterId(null);
    setMessagesByCharacter({});
  };

  const handleSelectCharacter = (id) => setActiveCharacterId(id);
  const handleBackToLibrary = () => setActiveCharacterId(null);

  const handleChangeBook = () => {
    setBook(null);
    setActiveCharacterId(null);
    setMessagesByCharacter({});
  };

  const handleResume = async (id) => {
    const trimmed = id.trim();
    if (!trimmed) return;
    setResumeError(null);
    setResumeLoading(true);
    // Show the library shell immediately with characters: null so it
    // renders skeleton cards while the real fetch is in flight, instead
    // of blocking on a spinner with nothing visible behind it.
    setBook({ book_id: trimmed, title: `Book ${trimmed}`, characters: null });
    setActiveCharacterId(null);
    setMessagesByCharacter({});
    try {
      const res = await fetchCharacters(trimmed);
      setBook({ book_id: trimmed, title: `Book ${trimmed}`, characters: res.characters });
    } catch (err) {
      setBook(null);
      const msg = err instanceof ApiError ? err.message : "Couldn't find that book.";
      setResumeError(msg);
      toast.error(msg, "Resume failed");
    } finally {
      setResumeLoading(false);
    }
  };

  const handleRetry = async () => {
    setRetrying(true);
    const ok = await checkHealth();
    setBackendUp(ok);
    setRetrying(false);
    if (ok) toast.success("Connected to the backend.", "Back online");
  };

  const breadcrumbs = useMemo(() => {
    const crumbs = [];
    if (book) crumbs.push({ label: book.title, onClick: view !== "library" ? handleBackToLibrary : undefined });
    if (activeCharacter) crumbs.push({ label: activeCharacter.name });
    return crumbs;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book, activeCharacter, view]);

  const commands = useMemo(() => {
    const list = [
      {
        id: "theme-toggle",
        group: "Preferences",
        icon: theme === "dark" ? "☀" : "☾",
        label: theme === "dark" ? "Switch to light theme" : "Switch to dark theme",
        perform: () => setMode(theme === "dark" ? "light" : "dark"),
      },
    ];
    if (book) {
      list.push({
        id: "library",
        group: "Navigate",
        icon: "▦",
        label: "Go to character library",
        hint: book.title,
        perform: handleBackToLibrary,
      });
      list.push({
        id: "change-book",
        group: "Navigate",
        icon: "↺",
        label: "Choose a different book",
        perform: handleChangeBook,
      });
      book.characters?.forEach((c) => {
        list.push({
          id: `char-${c.id}`,
          group: "Characters",
          icon: c.name[0],
          label: `Chat with ${c.name}`,
          perform: () => handleSelectCharacter(c.id),
        });
      });
    }
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book, theme]);

  return (
    <div className="app-shell">
      <AuroraBackground variant={view === "chat" ? "compact" : "full"} />
      <Header breadcrumbs={breadcrumbs} />
      <ConnectionBanner show={backendUp === false} baseUrl={BASE_URL} onRetry={handleRetry} retrying={retrying} />

      <main className="app-main">
        <PageTransition viewKey={view}>
          {view === "upload" && (
            <UploadPage
              onUploaded={handleUploaded}
              onResume={handleResume}
              resumeLoading={resumeLoading}
              resumeError={resumeError}
            />
          )}

          {view === "library" && (
            <LibraryPage book={book} onSelectCharacter={handleSelectCharacter} onChangeBook={handleChangeBook} />
          )}

          {view === "chat" && activeCharacter && (
            <ChatPage
              bookId={book.book_id}
              characters={book.characters}
              character={activeCharacter}
              messages={messagesByCharacter[activeCharacter.id] ?? []}
              onNewMessages={(charId, msgs) =>
                setMessagesByCharacter((prev) => ({ ...prev, [charId]: msgs }))
              }
              onSelectCharacter={handleSelectCharacter}
              onBackToLibrary={handleBackToLibrary}
            />
          )}
        </PageTransition>
      </main>

      <CommandPalette commands={commands} />
    </div>
  );
}
