# Novel Character Chat — Backend

Upload a novel PDF, get back a list of its characters, and chat with any of
them in-character — including reasoned, in-character answers for things the
novel implies but never states outright (e.g. *why* a character left their
spouse), grounded in a character profile extracted from the text plus
retrieved passages relevant to the question.

No database yet — book/character/chat data lives in memory (`app/services/store.py`)
so we can nail down the API shape via Swagger first, then swap in Postgres later
without changing the routers.

## Stack
- **FastAPI** — backend framework
- **Groq** (Llama 3.3 70B by default) — character extraction + in-character chat
- **PyMuPDF** — PDF text extraction
- **ChromaDB** + **sentence-transformers** (local, free embeddings) — retrieval
- (Coming later) **Postgres** — persistence for books/characters/chat history

## Setup

```bash
cd mystic_tales_backend
python3 -m venv venv
source venv/bin/activate        # Windows: venv\Scripts\activate

pip install -r requirements.txt

cp .env.example .env
# then edit .env and paste your Groq API key
```

Get a free Groq API key at https://console.groq.com/keys

## Run

```bash
uvicorn app.main:app --reload
```

Then open **http://127.0.0.1:8000/docs** — that's the interactive Swagger UI.

## Testing the flow in Swagger

1. **`POST /upload`** — click "Try it out", choose a novel PDF, execute.
   You'll get back a `book_id` and a list of extracted `characters` (each with
   an `id`, personality summary, speech style, backstory, etc). **Copy the
   `book_id`** and one character's `id` — you'll need them next.

   > First run will download the sentence-transformers embedding model
   > (~90MB) — that's normal, only happens once.

   > Character extraction + indexing can take 10–30 seconds depending on
   > book length — it's making a Groq call and embedding every chunk.

2. **`GET /books/{book_id}/characters`** — paste your `book_id` to confirm
   the character list persisted (in memory) correctly.

3. **`POST /chat/{book_id}/{character_id}`** — paste your `book_id` and a
   character's `id` in the path, and in the request body:
   ```json
   { "message": "Why did you really leave your wife?" }
   ```
   Execute, and you should get back an in-character reply that reasons out
   the answer from the character's established personality/backstory even
   if the novel never states it directly.

4. Send a few more messages to the same character/book — conversation
   history is kept (in memory) so later replies stay consistent with earlier
   ones in the same chat.

## What's stubbed for now (by design, per our plan)
- **No database** — everything resets when the server restarts. This is
  intentional until we confirm the JSON shapes are right, per your call to
  hold off on DB integration.
- **No auth / multi-user isolation** — fine for local dev + Swagger testing.

## Project layout
```
app/
  core/config.py          # env-driven settings (Groq key/model, chunk sizes, etc.)
  models/schemas.py        # Pydantic request/response models
  services/
    pdf_parser.py          # PDF -> text -> chunks
    character_extractor.py # Groq call: text -> structured character profiles
    vector_store.py        # Chroma + sentence-transformers retrieval
    persona_chat.py         # builds the in-character system prompt, calls Groq
    store.py                # TEMPORARY in-memory storage (swap for DB later)
  routers/
    upload.py              # POST /upload
    characters.py          # GET /books/{book_id}/characters
    chat.py                 # POST /chat/{book_id}/{character_id}
  main.py                  # FastAPI app + CORS (allows Vite dev server on :5173)
```

## Next steps (once Swagger output looks right)
- Wire up Postgres in `store.py` (books, characters, chat_messages tables).
- Build the React + Vite frontend against these same endpoints.
- Add streaming responses for chat (Groq supports streaming; nicer UX for React).
