import { useRef, useEffect, useMemo, useState } from "react";
import {
  checkHealth,
  fetchCharacters,
  createGroup,
  listGroups,
  ApiError,
  BASE_URL,
  isAuthenticated,
  getUsername,
  logout as apiLogout,
  fetchBooks,
  fetchChatHistory,
  deleteBook,
  fetchAllCharacters,
  fetchUniversalGroup,
} from "./lib/api.js";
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
import GroupChatPage from "./components/chat/GroupChatPage.jsx";
import AuthPage from "./components/auth/AuthPage.jsx";
import SharedChatPage from "./components/share/SharedChatPage.jsx";

export default function App() {
  const toast = useToast();
  const { resolved: theme, setMode } = useTheme();

  const [user, setUser] = useState(() => (isAuthenticated() ? { username: getUsername() } : null));
  const [booksList, setBooksList] = useState([]);
  const [book, setBook] = useState(null); // { book_id, title, characters }
  const [activeCharacterId, setActiveCharacterId] = useState(null);
  const [messagesByCharacter, setMessagesByCharacter] = useState({});
  const [groups, setGroups] = useState([]);
  const [activeGroupId, setActiveGroupId] = useState(null);
  const [activeGroup, setActiveGroup] = useState(null);
  const [allCharacters, setAllCharacters] = useState([]);
  const [backendUp, setBackendUp] = useState(null);
  const [retrying, setRetrying] = useState(false);
  const [resumeLoading, setResumeLoading] = useState(false);
  const [resumeError, setResumeError] = useState(null);
  // Upload callbacks outlive the render that created them (the user may be in a
  // chat by the time a book finishes), so they read the current book from here.
  const bookRef = useRef(book);
  bookRef.current = book;

  useEffect(() => {
    let cancelled = false;
    checkHealth().then((ok) => !cancelled && setBackendUp(ok));
    const id = setInterval(() => checkHealth().then((ok) => !cancelled && setBackendUp(ok)), 15000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
  }, []);

  const loadAllCharacters = () => {
    if (!user) return;
    fetchAllCharacters()
      .then((res) => setAllCharacters(res))
      .catch((err) => console.error("Could not load characters list", err));
  };

  const loadBooksList = () => {
    if (!user) return;
    fetchBooks()
      .then((res) => {
        setBooksList(res);
        loadAllCharacters();
      })
      .catch((err) => console.error("Could not load books list", err));
  };

  useEffect(() => {
    loadBooksList();
  }, [user]);

  // Fetch character chat history when switching characters
  useEffect(() => {
    if (!book?.book_id || !activeCharacterId || !user) return;

    let cancelled = false;
    fetchChatHistory(book.book_id, activeCharacterId)
      .then((history) => {
        if (cancelled) return;
        const formatted = history.map((h, i) => ({
          role: h.role,
          content: h.content,
          id: `hist-${i}-${Date.now()}`
        }));
        setMessagesByCharacter((prev) => ({ ...prev, [activeCharacterId]: formatted }));
      })
      .catch((err) => {
        console.error("Could not fetch chat history:", err);
      });

    return () => {
      cancelled = true;
    };
  }, [book?.book_id, activeCharacterId, user]);

  // Fetch this book's existing group chats whenever we land on a book.
  useEffect(() => {
    if (!book?.book_id) {
      setGroups([]);
      return;
    }
    let cancelled = false;
    listGroups(book.book_id)
      .then((res) => !cancelled && setGroups(res))
      .catch(() => !cancelled && setGroups([]));
    return () => {
      cancelled = true;
    };
  }, [book?.book_id]);

  // Resolve activeGroup dynamically (for per-book groups and universal groups)
  useEffect(() => {
    if (!activeGroupId) {
      setActiveGroup(null);
      return;
    }
    let cancelled = false;
    const found = groups.find((g) => g.group_id === activeGroupId);
    if (found) {
      setActiveGroup(found);
      return;
    }
    fetchUniversalGroup(activeGroupId)
      .then((res) => {
        if (!cancelled) setActiveGroup(res);
      })
      .catch((err) => {
        console.error("Could not fetch active universal group details:", err);
      });

    return () => {
      cancelled = true;
    };
  }, [activeGroupId, groups]);

  // While a book is still being read, its cast grows: keep refreshing it.
  useEffect(() => {
    if (!book?.book_id || book.status !== "reading") return;
    const bookId = book.book_id;
    let cancelled = false;
    const id = setInterval(async () => {
      try {
        const res = await fetchCharacters(bookId);
        if (cancelled) return;
        setBook((prev) =>
          prev?.book_id === bookId
            ? { ...prev, characters: res.characters, status: res.status, progress: res.progress, message: res.message, has_wiki: res.has_wiki, chapters: res.chapters }
            : prev
        );
        if (res.status !== "reading") loadBooksList();
      } catch (err) {
        console.error("Could not refresh characters:", err);
      }
    }, 5000);
    return () => {
      cancelled = true;
      clearInterval(id);
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book?.book_id, book?.status]);

  // A character found early can be merged into another one later; if it was
  // open (and never chatted with), go back to the cast instead of a blank page.
  useEffect(() => {
    if (activeCharacterId && book?.characters && !book.characters.some((c) => c.id === activeCharacterId)) {
      setActiveCharacterId(null);
      toast.info("That character turned out to be someone already in the cast.", "Cast updated");
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book?.characters, activeCharacterId]);

  const view = activeGroupId ? "group" : !book ? "upload" : !activeCharacterId ? "library" : "chat";

  // Each view starts at the top; chat views are fixed-height and must not inherit a scroll offset.
  useEffect(() => {
    window.scrollTo({ top: 0, behavior: "instant" });
  }, [view]);

  const activeCharacter = useMemo(
    () => book?.characters?.find((c) => c.id === activeCharacterId) ?? null,
    [book, activeCharacterId]
  );

  const handleLogout = async () => {
    await apiLogout();
    setUser(null);
    setBook(null);
    setActiveCharacterId(null);
    setActiveGroupId(null);
    setMessagesByCharacter({});
    setGroups([]);
    setBooksList([]);
    toast.info("You have logged out.", "Logged out");
  };

  const handleUploaded = (result) => {
    loadBooksList();
    const current = bookRef.current;
    if (current?.book_id === result.book_id) {
      // Already reading or chatting in this book: just complete its cast.
      setBook((prev) => (prev?.book_id === result.book_id ? { ...prev, characters: result.characters, status: "ready", progress: null, has_wiki: true } : prev));
      return;
    }
    if (current) return; // busy with another book; it's on the shelf now
    setBook({ book_id: result.book_id, title: result.title, characters: result.characters, status: "ready", has_wiki: true });
    setActiveCharacterId(null);
    setActiveGroupId(null);
    setMessagesByCharacter({});
  };

  const handleSelectCharacter = (id) => {
    setActiveGroupId(null);
    setActiveCharacterId(id);
  };
  const handleSelectGroup = (id) => {
    setActiveCharacterId(null);
    setActiveGroupId(id);
  };
  const handleBackToLibrary = () => {
    setActiveCharacterId(null);
    setActiveGroupId(null);
  };

  const handleCreateGroup = async (characterIds) => {
    try {
      const res = await createGroup(book.book_id, characterIds);
      setGroups((prev) => [...prev, res]);
      setActiveCharacterId(null);
      setActiveGroupId(res.group_id);
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Couldn't start the group chat.";
      toast.error(msg, "Group chat failed");
    }
  };

  const handleGroupUpdated = (updated) => {
    setGroups((prev) => prev.map((g) => (g.group_id === updated.group_id ? { ...g, ...updated } : g)));
  };

  const handleChangeBook = () => {
    setBook(null);
    setActiveCharacterId(null);
    setActiveGroupId(null);
    setMessagesByCharacter({});
    setGroups([]);
  };

  const handleResume = async (id) => {
    const trimmed = id.trim();
    if (!trimmed) return;
    setResumeError(null);
    setResumeLoading(true);
    // Show the library shell immediately with characters: null so it
    // renders skeleton cards while the real fetch is in flight, instead
    // of blocking on a spinner with nothing visible behind it.
    const knownTitle = booksList.find((b) => b.id === trimmed)?.title || "Opening book…";
    setBook({ book_id: trimmed, title: knownTitle, characters: null });
    setActiveCharacterId(null);
    setActiveGroupId(null);
    setMessagesByCharacter({});
    try {
      const res = await fetchCharacters(trimmed);
      setBook({
        book_id: trimmed,
        title: booksList.find((b) => b.id === trimmed)?.title || `Book ${trimmed}`,
        characters: res.characters,
        status: res.status,
        progress: res.progress,
        message: res.message,
        has_wiki: res.has_wiki, chapters: res.chapters,
      });
    } catch (err) {
      setBook(null);
      const msg = err instanceof ApiError ? err.message : "Couldn't find that book.";
      setResumeError(msg);
      toast.error(msg, "Resume failed");
    } finally {
      setResumeLoading(false);
    }
  };

  const handleDeleteBook = async (id) => {
    try {
      await deleteBook(id);
      toast.success("Manuscript deleted from your shelf.", "Book deleted");
      if (book?.book_id === id) {
        setBook(null);
      }
      loadBooksList();
    } catch (err) {
      const msg = err instanceof ApiError ? err.message : "Couldn't delete book.";
      toast.error(msg, "Delete failed");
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
    if (book) {
      crumbs.push({ label: book.title, onClick: view !== "library" ? handleBackToLibrary : undefined });
    } else if (activeGroupId) {
      crumbs.push({ label: "Universe", onClick: handleBackToLibrary });
    }
    if (activeCharacter) crumbs.push({ label: activeCharacter.name });
    if (activeGroup) crumbs.push({ label: activeGroup.name });
    return crumbs;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book, activeCharacter, activeGroup, view, activeGroupId]);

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
      groups.forEach((g) => {
        list.push({
          id: `group-${g.group_id}`,
          group: "Group chats",
          icon: "◎",
          label: `Open group: ${g.name}`,
          perform: () => handleSelectGroup(g.group_id),
        });
      });
    }
    return list;
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [book, theme, groups]);

  const shareId = new URLSearchParams(window.location.search).get("share");
  if (shareId) return <SharedChatPage shareId={shareId} />;

  if (!user) {
    return (
      <div className="app-shell auth-shell">
        <AuroraBackground variant="full" />
        <Header breadcrumbs={[]} />
        <ConnectionBanner show={backendUp === false} baseUrl={BASE_URL} onRetry={handleRetry} retrying={retrying} />
        <main className="app-main">
          <AuthPage onAuthSuccess={(res) => setUser({ username: res.username })} />
        </main>
      </div>
    );
  }

  return (
    <div className={`app-shell ${view === "chat" || view === "group" ? "is-fixed" : ""}`}>
      <AuroraBackground variant={view === "chat" || view === "group" ? "compact" : "full"} />
      <Header breadcrumbs={breadcrumbs} user={user} onLogout={handleLogout} />
      <ConnectionBanner show={backendUp === false} baseUrl={BASE_URL} onRetry={handleRetry} retrying={retrying} />

      <main className="app-main">
        <PageTransition viewKey={view}>
          {view === "upload" && (
            <UploadPage
              onUploaded={handleUploaded}
              onBookAvailable={loadBooksList}
              onResume={handleResume}
              onDeleteBook={handleDeleteBook}
              onResumeGroup={(g) => {
                setBook(null);
                setActiveCharacterId(null);
                setActiveGroupId(g.group_id);
              }}
              resumeLoading={resumeLoading}
              resumeError={resumeError}
              books={booksList}
            />
          )}

          {view === "library" && (
            <LibraryPage
              book={book}
              groups={groups}
              onSelectCharacter={handleSelectCharacter}
              onSelectGroup={handleSelectGroup}
              onCreateGroup={handleCreateGroup}
              onChangeBook={handleChangeBook}
              onWikiBuilt={() => setBook((prev) => (prev ? { ...prev, has_wiki: true } : prev))}
            />
          )}

          {view === "chat" && activeCharacter && (
            <ChatPage
              bookId={book.book_id}
              characters={book.characters}
              chapters={book.chapters || []}
              character={activeCharacter}
              messages={messagesByCharacter[activeCharacter.id] ?? []}
              onNewMessages={(charId, msgs) =>
                setMessagesByCharacter((prev) => ({ ...prev, [charId]: msgs }))
              }
              onSelectCharacter={handleSelectCharacter}
              onBackToLibrary={handleBackToLibrary}
            />
          )}

          {view === "group" && activeGroup && (
            <GroupChatPage
              bookId={activeGroup.book_id}
              allCharacters={activeGroup.book_id ? book?.characters || [] : allCharacters}
              chapters={activeGroup.book_id ? book?.chapters || [] : []}
              group={activeGroup}
              onGroupUpdated={handleGroupUpdated}
              onBackToLibrary={handleBackToLibrary}
            />
          )}
        </PageTransition>
      </main>

      <CommandPalette commands={commands} />
    </div>
  );
}
