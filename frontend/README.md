# NarravaAI — frontend for Novel Character Chat

A completely rebuilt React + Vite UI for the same FastAPI backend: drop in
a novel PDF, see who lives inside it, and hold a real conversation with
any character in-character.

This is a from-scratch visual and architectural redesign. **No backend
code, routes, or contracts changed** — `src/lib/api.js` calls the exact
same four endpoints the previous frontend did.

## Run it

```bash
npm install
npm run dev
```

Then open **http://localhost:5173**.

This must run on port 5173 — the backend's CORS allow-list
(`app/core/config.py` → `ALLOWED_ORIGINS`) only permits
`http://localhost:5173` and `http://127.0.0.1:5173`. `vite.config.js` pins
the port so `npm run dev` always lands there.

Make sure the backend is running first:
```bash
uvicorn app.main:app --reload
```
It's expected at `http://127.0.0.1:8000` by default. To point at a
different backend URL, set `VITE_API_BASE_URL` in a `.env` file.

## What's wired up

- `POST /upload` — drag-and-drop or click-to-browse PDF upload, with a
  real upload-progress bar and a staged status timeline for the
  server-side character-extraction + indexing work that follows.
- `GET /books/{book_id}/characters` — powers the "resume" flow on the
  upload screen if you already have a `book_id` from a previous session.
- `POST /chat/{book_id}/{character_id}` — the chat panel; each reply shows
  how many retrieved passages (`used_context_chunks`) grounded it.
- `GET /health` — polled every 15s; a connection banner appears only when
  the backend can't be reached, with a one-click retry.

## Design system

**Direction:** "Ink & Signal" — a literary product rendered as a modern
AI console. Indigo (`--signal-*`) is the AI's voice; amber (`--amber-*`,
"marginalia") is the human annotation layer used sparingly for notes and
highlights. Every color, radius, spacing value, shadow, and font is a
token in `src/styles/tokens.css`, remapped per theme under
`[data-theme="dark"]` — nothing is hardcoded in components.

- **Type:** Newsreader (display serif, headings) · Sora (UI sans, body/
  controls) · IBM Plex Mono (utility — book IDs, timestamps, stat stamps).
- **Signature motif:** `InkUnderline` — a hand-drawn stroke that draws
  itself on mount, reused under the hero heading and as a recurring
  accent.
- **Theme:** light/dark/system, persisted to `localStorage`, switched
  with a circular reveal via the View Transitions API (graceful no-op
  fallback when unsupported or `prefers-reduced-motion` is set).
- **Command palette:** `⌘K` / `Ctrl+K` — jump to any character, switch
  books, or toggle theme without touching the mouse.

## Structure

```
src/
  main.jsx                     mounts ThemeProvider + ToastProvider
  App.jsx                      view state machine: upload → library → chat
  lib/api.js                   API client (unchanged contracts)
  context/
    ThemeContext.jsx           light/dark/system + animated switch
    ToastContext.jsx           toast queue
  styles/
    tokens.css                 design tokens (colors, type, spacing, motion)
    animations.css             shared keyframes + reduced-motion guard
    base.css                   resets, scrollbar, focus ring, shared utilities
    app-shell.css               top-level layout
  components/
    ui/                        Button, Toast, ThemeToggle, CommandPalette,
                                AuroraBackground, ProgressBar, Skeleton,
                                EmptyState, ConnectionBanner, Fab, InkUnderline
    layout/                    Header (breadcrumbs), PageTransition
    upload/                    UploadPage, Dropzone, StageTimeline, ResumePanel
    library/                   LibraryPage, CharacterCard (character grid)
    chat/                      ChatPage, CharacterRail, MessageBubble,
                                TypingIndicator, Composer, DossierDrawer
```

## Notes on scope

The original brief listed patterns like tables, pagination, and auth
pages as general redesign targets. This app genuinely has three screens
(upload, library, chat) with no tabular data, no paginated lists, and no
login flow — so those patterns weren't fabricated. Everything that *does*
apply to this app's real surface area (forms, cards, drawers, toasts,
command palette, empty/error/loading states, full theme system) is
implemented in full.
