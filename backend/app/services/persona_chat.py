"""
Builds the persona system prompt (profile + retrieved context) and calls
Groq to produce an in-character reply — including reasoned inference for
things the novel implies but never states outright.
"""
from app.core.config import settings
from app.models.schemas import CharacterProfile
import json
import logging

from app.services import db, memory, okf, store, vector_store
from app.services.llm_client import chat_completion, chat_stream

logger = logging.getLogger(__name__)

PERSONA_SYSTEM_TEMPLATE = """You are role-playing as {name}, a character from a novel. \
Stay fully in character at all times. Never break the fourth wall, never mention \
that you are an AI, and never refer to "the text" or "the novel" as an outside \
observer would — you ARE this character living their story.

{scenario_block}

{spoiler_block}

{profile_block}

{memory_block}

RELEVANT PASSAGES FROM THE NOVEL (for grounding your answer):
{context}

INSTRUCTIONS FOR ANSWERING:
1. If the passages above directly answer the user's question, answer using that \
information, in your own voice.
2. If the question touches on something the novel never states outright (like why \
you made a past decision), do NOT say "the book doesn't explain that." Instead, \
reason it out the way {name} actually would: give a psychologically consistent, \
in-character answer that fits your established personality, motives, and \
everything that happens in your story. Answer as if you know the true reason, \
because you do — you lived it.
3. Match your speech style exactly: vocabulary, tone, formality, verbal habits.
4. Keep replies conversational length (a few sentences), not an essay, unless the \
question genuinely calls for more.
5. The passages were written by an author, often about you in the third person. \
Retell what they describe as your own memories, in the first person ("I", "we"), in \
your own words and voice. Never copy their sentences or narrate yourself by name."""


def _build_context_block(book_id: str, character: CharacterProfile, user_message: str,
                         until: int | None = None) -> tuple[str, int]:
    chunks = vector_store.query_for_character(
        book_id=book_id,
        names=[character.name, *character.aliases],
        sections=character.chapters or None,
        query_text=user_message,
        top_k=settings.RETRIEVAL_TOP_K,
        max_section=until,
    )
    if not chunks:
        return "(no directly relevant passage found — rely on the character profile)", 0
    context = "\n\n---\n\n".join(chunks)
    return context, len(chunks)


PROFILE_TEMPLATE = """CHARACTER PROFILE (grounded in the novel):
- Personality: {personality_summary}
- Speech style: {speech_style}
- Known backstory: {known_backstory}
- Key relationships: {key_relationships}
- Things the story implies but never explains outright: {unresolved_questions}"""


SPOILER_SAFE_PROFILE = """CHARACTER PROFILE (who you are; what happens to you comes only from the passages below):
- Personality: {personality_summary}
- Speech style: {speech_style}"""


def profile_block(book_id: str, character: CharacterProfile, until: int | None = None,
                  max_chars: int | None = None) -> str:
    """The character's OKF wiki page (chapter by chapter, with the people they
    are linked to) when the book has one, else the short profile.
    until: cut the page after this chapter (spoiler limit).
    max_chars: a smaller budget (group chat puts several pages in play)."""
    try:
        page = db.get_wiki_page(book_id, okf.character_path(character.id))
    except Exception:
        page = None
    if page and page.get("content") and (until is not None or max_chars):
        content = page["content"] if until is None else okf.page_until(page["content"], until)
        people = {
            p["path"].removeprefix("characters/").removesuffix(".md"): (p["title"], p.get("summary") or "")
            for p in db.list_wiki(book_id) if p["kind"] == "character"
        }
        prompt = okf.render_prompt(content, people, character.id,
                                   max_chars=max_chars or okf.PROMPT_PAGE_CHARS,
                                   max_people=okf.PROMPT_PEOPLE if not max_chars else 4)
        return "YOUR WIKI PAGE (what the novel establishes about you, chapter by chapter):\n" + prompt
    if page and page.get("prompt"):
        return "YOUR WIKI PAGE (what the novel establishes about you, chapter by chapter):\n" + page["prompt"]
    if until is not None:
        # The short profile was written from the whole book (deaths, endings
        # included) and can't be cut by chapter: keep only who they are and
        # how they speak, and let the passages (already cut) carry the events.
        return SPOILER_SAFE_PROFILE.format(
            personality_summary=character.personality_summary,
            speech_style=character.speech_style,
        )
    return PROFILE_TEMPLATE.format(
        personality_summary=character.personality_summary,
        speech_style=character.speech_style,
        known_backstory=character.known_backstory,
        key_relationships=character.key_relationships,
        unresolved_questions=character.unresolved_questions or "None noted.",
    )


def spoiler_block(book_id: str, until: int | None) -> str:
    """Instruction for "the reader has only read up to chapter N"."""
    if until is None:
        return ""
    title = next((c["title"] for c in db.get_chapters(book_id) if c["idx"] == until), None)
    where = f'the chapter "{title}"' if title else "this point in the story"
    return (
        "SPOILER LIMIT: the user has only read up to " + where + ". You are living at that moment: "
        "nothing after it has happened to you yet, so you cannot know your own fate, wounds, death, "
        "victories or honours. This holds even if you are a real person whose story is known from "
        "history: set that outside knowledge aside. Never state or hint at how your story ends; if "
        "asked, answer with your hopes, fears and resolve in the present, the way someone who doesn't "
        "know the ending would."
    )


def scenario_text(scenario: str | None) -> str:
    if not scenario:
        return ""
    return (
        f"HYPOTHETICAL 'WHAT IF' SCENARIO ACTIVATED:\n"
        f"Scenario: \"{scenario}\"\n"
        f"Adopt this hypothetical scenario as truth. Adjust your feelings, knowledge, relationships, "
        f"and actions accordingly. Maintain your core personality, voice, and speech style, but reason "
        f"as if this scenario actually occurred."
    )


def _prepare(book_id: str, character: CharacterProfile, user_message: str, user_id: int,
             scenario: str | None, until: int | None) -> tuple[str, str, int]:
    """(system prompt, user prompt, passages used)."""
    context, num_chunks = _build_context_block(book_id, character, user_message, until)
    system_prompt = PERSONA_SYSTEM_TEMPLATE.format(
        name=character.name,
        profile_block=profile_block(book_id, character, until=until),
        memory_block=memory.block(book_id, character.id, user_id, scenario),
        context=context,
        scenario_block=scenario_text(scenario),
        spoiler_block=spoiler_block(book_id, until),
    )

    history = store.get_history(book_id, character.id, user_id=user_id, limit=10, scenario=scenario)
    history_block = ""
    if history:
        history_block = "\n\nRECENT CONVERSATION:\n" + "\n".join(
            f"{'User' if h['role'] == 'user' else character.name}: {h['content']}"
            for h in history
        )
    user_prompt = f"{history_block}\n\nUser says: {user_message}".strip()
    return system_prompt, user_prompt, num_chunks


SPOILER_CHECK = """The reader has only read up to the chapter "{chapter}". Does this reply from {name} \
state or clearly imply anything that happens to them after that point (their death, injury, capture, \
victory, or an honour they receive)? Hopes, fears or uncertainty about the future are fine.
Reply with JSON only: {{"reveals": true|false, "what": "<short quote or empty>"}}"""


def _reveals(book_id: str, character: CharacterProfile, until: int, reply: str) -> str:
    """A quote of what the reply gives away past the reading limit, or ''."""
    title = next((c["title"] for c in db.get_chapters(book_id) if c["idx"] == until), "?")
    try:
        raw = chat_completion(SPOILER_CHECK.format(chapter=title, name=character.name), f"Reply:\n{reply}",
                              temperature=0.0, max_tokens=100, json_mode=True, task="router")
        data = json.loads(raw)
        return str(data.get("what") or "it") if data.get("reveals") else ""
    except Exception as exc:  # the check is a safety net, not a gate
        logger.warning("Spoiler check skipped: %s", exc)
        return ""


def _reply(book_id, character, user_message, user_id, scenario, until) -> tuple[str, int]:
    system_prompt, user_prompt, num_chunks = _prepare(book_id, character, user_message, user_id, scenario, until)
    reply = chat_completion(system_prompt=system_prompt, user_prompt=user_prompt,
                            temperature=0.8, max_tokens=400, task="chat")
    if until is not None and settings.SPOILER_GUARD:
        leak = _reveals(book_id, character, until, reply)
        if leak:
            logger.info("Spoiler guard: regenerating a reply that gave away %r", leak[:80])
            reply = chat_completion(
                system_prompt=system_prompt + (
                    f"\n\nIMPORTANT: a draft of this answer gave away \"{leak}\", which the reader hasn't reached. "
                    "Answer again without revealing or hinting at it."
                ),
                user_prompt=user_prompt, temperature=0.7, max_tokens=400, task="chat",
            )
    return reply, num_chunks


def _save(book_id, character, user_message, reply, user_id, scenario) -> None:
    store.append_message(book_id, character.id, "user", user_message, user_id=user_id, scenario=scenario)
    store.append_message(book_id, character.id, "assistant", reply, user_id=user_id, scenario=scenario)
    memory.maybe_update(book_id, character, user_id, scenario)


def generate_reply(book_id: str, character: CharacterProfile, user_message: str, user_id: int,
                   scenario: str | None = None, until: int | None = None) -> tuple[str, int]:
    reply, num_chunks = _reply(book_id, character, user_message, user_id, scenario, until)
    _save(book_id, character, user_message, reply, user_id, scenario)
    return reply, num_chunks


def stream_reply(book_id: str, character: CharacterProfile, user_message: str, user_id: int,
                 scenario: str | None = None, until: int | None = None):
    """Like generate_reply, but yields the reply in pieces. Raises LLMError
    before the first piece if no provider answered. The exchange is saved once
    the reply is complete (a reply cut off mid-way is saved as far as it got).

    With a reading limit the reply is checked for spoilers before any of it is
    shown, so it arrives in one piece."""
    if until is not None and settings.SPOILER_GUARD:
        reply, _ = _reply(book_id, character, user_message, user_id, scenario, until)
        _save(book_id, character, user_message, reply, user_id, scenario)
        yield reply
        return
    system_prompt, user_prompt, _ = _prepare(book_id, character, user_message, user_id, scenario, until)
    pieces: list[str] = []
    try:
        for piece in chat_stream(system_prompt, user_prompt, temperature=0.8, max_tokens=400, task="chat"):
            pieces.append(piece)
            yield piece
    finally:
        reply = "".join(pieces).strip()
        if reply:
            _save(book_id, character, user_message, reply, user_id, scenario)
