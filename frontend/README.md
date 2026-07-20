# Marginalia — frontend for Novel Character Chat

A React + Vite UI for the FastAPI backend in this project: drop in a novel
PDF, see who lives inside it, and chat with any character in-character.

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
different backend URL, edit `VITE_API_BASE_URL` in `.env`.

## What's wired up
- `POST /upload` — drag-and-drop or click-to-browse PDF upload, with a
  real upload-progress bar plus staged status text for the server-side
  character-extraction + indexing work that follows.
- `GET /books/{book_id}/characters` — powers the "resume" flow on the
  upload screen if you already have a `book_id` from a previous session
  (in-memory storage means IDs die on backend restart, so this only helps
  within the same server run).
- `POST /chat/{book_id}/{character_id}` — the chat panel; each reply shows
  how many retrieved passages (`used_context_chunks`) grounded it.

## Structure
```
src/
  api.js                  API client (all 3 endpoints)
  App.jsx                 view state: upload -> shelf -> chat
  index.css               design tokens + globals
  app.css                 component styles
  components/
    UploadScreen.jsx
    CharacterShelf.jsx
    ChatPanel.jsx          includes the slide-out character dossier rail
```
