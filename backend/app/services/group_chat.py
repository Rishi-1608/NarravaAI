"""
Group chat orchestration.

Unlike 1:1 chat, a group has multiple characters who may or may not
respond to any given message — the same way a real group chat has some
people jump in and others stay quiet. This module:

1. Asks a lightweight "router" call to decide WHO speaks (and in what
   order) for the current turn, based on the group's members, the
   conversation so far, and the new message.
2. Generates each chosen character's reply one at a time, feeding
   already-said replies from *this same turn* into the next
   character's prompt so they can react to each other, not just to
   the user.
3. Persists everything (user message + each character reply) to the
   shared group history.

Each character still gets their own RAG lookup against the novel, same
as 1:1 chat, so their answers stay grounded in the source text.
"""
import json
import logging

from app.core.config import settings
from app.models.schemas import CharacterProfile
from app.services import store, vector_store
from app.services import persona_chat
from app.services.llm_client import chat_completion

# Several characters answer in one turn on Groq's ~8k tokens/minute free tier,
# so each gets a shorter wiki page than a one-on-one chat does.
GROUP_PROFILE_CHARS = 2000

logger = logging.getLogger(__name__)

MAX_SPEAKERS_PER_TURN = 3

ROUTER_SYSTEM_PROMPT = """You are the invisible narrator deciding which characters in a group chat \
naturally speak up in response to the newest message — the way a real group chat has only some \
people jump in, not everyone every time.

GROUP MEMBERS:
{members}

RECENT CONVERSATION:
{history}

Given the newest message, decide who would realistically respond right now. Consider who was \
addressed by name, whose personality or history makes them react strongly, and who would \
plausibly stay quiet because it doesn't concern them. Prefer 1-{max_speakers} speakers, rarely \
all members at once. Return them in the order they'd naturally speak (fastest/loudest reactor \
first).

Respond with ONLY compact JSON, nothing else, no markdown fences:
{{"speakers": ["character_id", ...]}}"""

GROUP_PERSONA_SYSTEM_TEMPLATE = """You are role-playing as {name}, a character from a novel, currently \
taking part in a GROUP conversation with the user and other characters from the same story. Stay \
fully in character at all times. Never break the fourth wall, never mention that you are an AI, \
and never refer to "the text" or "the novel" as an outside observer would.

{scenario_block}

{spoiler_block}

{profile_block}

OTHER PEOPLE IN THIS GROUP CHAT RIGHT NOW:
{other_members}

RELEVANT PASSAGES FROM THE NOVEL (for grounding your answer):
{context}

RECENT GROUP CONVERSATION (oldest to newest; may include the user and other characters):
{history}

{turn_so_far}

INSTRUCTIONS FOR ANSWERING:
1. This is a real group chat — address the user and other characters naturally. React to what \
someone just said if it's relevant; you don't need to repeat what they already covered.
2. If someone else already answered well, you can agree, disagree, add a different angle, or just \
chime in briefly — the way a real person in a group chat would, not with an identical answer.
3. If the question touches on something the novel never states outright, reason it out the way \
{name} actually would, in character, as if you know the true reason — because you lived it.
4. Match your speech style exactly, and stay clearly distinguishable from the other characters in \
the room.
5. Keep replies conversational and chat-sized — a sentence or a few, like a real group message, \
not an essay."""


def _format_members(characters: list[CharacterProfile], exclude_id: str | None = None) -> str:
    lines = [
        f"- {c.name} ({c.id}): {c.personality_summary}"
        for c in characters
        if c.id != exclude_id
    ]
    return "\n".join(lines) if lines else "(no one else yet)"


def _format_history(entries: list[dict], limit: int = 16) -> str:
    if not entries:
        return "(no messages yet)"
    lines = []
    for h in entries[-limit:]:
        speaker = "User" if h["role"] == "user" else (h.get("character_name") or "Someone")
        lines.append(f"{speaker}: {h['content']}")
    return "\n".join(lines)


def _decide_speakers(
    characters: list[CharacterProfile], history: list[dict], user_message: str
) -> list[str]:
    valid_ids = {c.id for c in characters}
    if len(characters) == 1:
        return [characters[0].id]

    system_prompt = ROUTER_SYSTEM_PROMPT.format(
        members=_format_members(characters),
        history=_format_history(history),
        max_speakers=MAX_SPEAKERS_PER_TURN,
    )

    speakers: list[str] = []
    try:
        raw = chat_completion(
            system_prompt=system_prompt,
            user_prompt=f"Newest message from the user: {user_message}",
            temperature=0.4,
            max_tokens=150,
            task="router",
            json_mode=True,
        )
        parsed = json.loads(raw)
        speakers = [s for s in parsed.get("speakers", []) if s in valid_ids]
    except Exception as exc:
        logger.warning("Group router call failed (%s) — falling back", exc)

    if not speakers:
        # Fallback: anyone directly named in the message, else just the first member
        lower_msg = user_message.lower()
        named = [c.id for c in characters if c.name.lower() in lower_msg]
        speakers = named or [characters[0].id]

    return speakers[:MAX_SPEAKERS_PER_TURN]


def generate_group_reply(
    book_id: str,
    group_id: str,
    characters: list[CharacterProfile],
    user_message: str,
    user_id: int,
    until: int | None = None,
) -> list[dict]:
    """Returns a list of {character_id, character_name, reply, used_context_chunks},
    one entry per character who chose to speak this turn (may be empty in theory,
    though _decide_speakers always guarantees at least one)."""
    by_id = {c.id: c for c in characters}

    history = store.get_group_history(group_id, user_id=user_id, limit=30)
    speaker_ids = _decide_speakers(characters, history, user_message)

    store.append_group_message(group_id, role="user", content=user_message)

    turn_transcript: list[str] = []
    results: list[dict] = []

    for cid in speaker_ids:
        character = by_id.get(cid)
        if not character:
            continue

        chunks = vector_store.query_for_character(
            book_id=book_id,
            names=[character.name, *character.aliases],
            sections=character.chapters or None,
            query_text=user_message,
            top_k=settings.RETRIEVAL_TOP_K,
            max_section=until,
        )
        context = (
            "\n\n---\n\n".join(chunks)
            if chunks
            else "(no directly relevant passage found — rely on the character profile)"
        )

        turn_so_far = ""
        if turn_transcript:
            turn_so_far = (
                "ALREADY SAID IN THIS EXACT TURN (react to these if it makes sense to):\n"
                + "\n".join(turn_transcript)
            )

        system_prompt = GROUP_PERSONA_SYSTEM_TEMPLATE.format(
            name=character.name,
            profile_block=persona_chat.profile_block(
                character.book_id or book_id, character, until=until, max_chars=GROUP_PROFILE_CHARS
            ),
            spoiler_block=persona_chat.spoiler_block(book_id, until) if until is not None else "",
            other_members=_format_members(characters, exclude_id=character.id),
            context=context,
            history=_format_history(history),
            turn_so_far=turn_so_far,
            scenario_block="",
        )

        reply = chat_completion(
            system_prompt=system_prompt,
            user_prompt=f"User says: {user_message}",
            temperature=0.85,
            max_tokens=300,
            task="group_chat",
        )

        turn_transcript.append(f"{character.name}: {reply}")
        store.append_group_message(
            group_id,
            role="character",
            content=reply,
            character_id=character.id,
            character_name=character.name,
        )

        results.append(
            {
                "character_id": character.id,
                "character_name": character.name,
                "reply": reply,
                "used_context_chunks": len(chunks),
            }
        )

    return results


def generate_group_reply_v2(
    group_id: str,
    characters: list[CharacterProfile],
    user_message: str,
    user_id: int,
    scenario: str | None = None,
) -> list[dict]:
    by_id = {c.id: c for c in characters}
    book_id, until = "", None  # cross-book scene: no single book, so no spoiler limit

    history = store.get_group_history(group_id, user_id=user_id, limit=30, scenario=scenario)
    speaker_ids = _decide_speakers(characters, history, user_message)

    store.append_group_message(group_id, role="user", content=user_message, scenario=scenario)

    turn_transcript: list[str] = []
    results: list[dict] = []

    for cid in speaker_ids:
        character = by_id.get(cid)
        if not character:
            continue

        chunks = vector_store.query_for_character(
            book_id=character.book_id or "",
            names=[character.name, *character.aliases],
            sections=character.chapters or None,
            query_text=user_message,
            top_k=settings.RETRIEVAL_TOP_K,
            max_section=until,
        )
        context = (
            "\n\n---\n\n".join(chunks)
            if chunks
            else "(no directly relevant passage found — rely on the character profile)"
        )

        turn_so_far = ""
        if turn_transcript:
            turn_so_far = (
                "ALREADY SAID IN THIS EXACT TURN (react to these if it makes sense to):\n"
                + "\n".join(turn_transcript)
            )

        scenario_block = ""
        if scenario:
            scenario_block = (
                f"HYPOTHETICAL 'WHAT IF' SCENARIO ACTIVATED:\n"
                f"Scenario: \"{scenario}\"\n"
                f"Adopt this hypothetical scenario as truth. Adjust your feelings, knowledge, relationships, "
                f"and actions accordingly. Maintain your core personality, voice, and speech style, but reason "
                f"as if this scenario actually occurred."
            )

        system_prompt = GROUP_PERSONA_SYSTEM_TEMPLATE.format(
            name=character.name,
            profile_block=persona_chat.profile_block(
                character.book_id or book_id, character, until=until, max_chars=GROUP_PROFILE_CHARS
            ),
            spoiler_block=persona_chat.spoiler_block(book_id, until) if until is not None else "",
            other_members=_format_members(characters, exclude_id=character.id),
            context=context,
            history=_format_history(history),
            turn_so_far=turn_so_far,
            scenario_block=scenario_block,
        )

        reply = chat_completion(
            system_prompt=system_prompt,
            user_prompt=f"User says: {user_message}",
            temperature=0.85,
            max_tokens=300,
            task="group_chat",
        )

        turn_transcript.append(f"{character.name}: {reply}")
        store.append_group_message(
            group_id,
            role="character",
            content=reply,
            character_id=character.id,
            character_name=character.name,
            scenario=scenario,
        )

        results.append(
            {
                "character_id": character.id,
                "character_name": character.name,
                "reply": reply,
                "used_context_chunks": len(chunks),
            }
        )

    return results
