"""
Builds the persona system prompt (profile + retrieved context) and calls
Groq to produce an in-character reply — including reasoned inference for
things the novel implies but never states outright.
"""
from app.core.config import settings
from app.models.schemas import CharacterProfile
from app.services import db, okf, store, vector_store
from app.services.llm_client import chat_completion

PERSONA_SYSTEM_TEMPLATE = """You are role-playing as {name}, a character from a novel. \
Stay fully in character at all times. Never break the fourth wall, never mention \
that you are an AI, and never refer to "the text" or "the novel" as an outside \
observer would — you ARE this character living their story.

{scenario_block}

{profile_block}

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
question genuinely calls for more."""


def _build_context_block(book_id: str, character: CharacterProfile, user_message: str) -> tuple[str, int]:
    chunks = vector_store.query_for_character(
        book_id=book_id,
        names=[character.name, *character.aliases],
        sections=character.chapters or None,
        query_text=user_message,
        top_k=settings.RETRIEVAL_TOP_K,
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


def _profile_block(book_id: str, character: CharacterProfile) -> str:
    """The character's OKF wiki page (chapter by chapter, with the people they
    are linked to) when the book has one, else the short profile."""
    try:
        page = db.get_wiki_page(book_id, okf.character_path(character.id))
    except Exception:
        page = None
    if page and page.get("prompt"):
        return "YOUR WIKI PAGE (what the novel establishes about you, chapter by chapter):\n" + page["prompt"]
    return PROFILE_TEMPLATE.format(
        personality_summary=character.personality_summary,
        speech_style=character.speech_style,
        known_backstory=character.known_backstory,
        key_relationships=character.key_relationships,
        unresolved_questions=character.unresolved_questions or "None noted.",
    )


def generate_reply(book_id: str, character: CharacterProfile, user_message: str, user_id: int, scenario: str | None = None) -> tuple[str, int]:
    context, num_chunks = _build_context_block(book_id, character, user_message)

    scenario_block = ""
    if scenario:
        scenario_block = (
            f"HYPOTHETICAL 'WHAT IF' SCENARIO ACTIVATED:\n"
            f"Scenario: \"{scenario}\"\n"
            f"Adopt this hypothetical scenario as truth. Adjust your feelings, knowledge, relationships, "
            f"and actions accordingly. Maintain your core personality, voice, and speech style, but reason "
            f"as if this scenario actually occurred."
        )

    system_prompt = PERSONA_SYSTEM_TEMPLATE.format(
        name=character.name,
        profile_block=_profile_block(book_id, character),
        context=context,
        scenario_block=scenario_block,
    )

    history = store.get_history(book_id, character.id, user_id=user_id, limit=10, scenario=scenario)
    history_block = ""
    if history:
        history_block = "\n\nRECENT CONVERSATION:\n" + "\n".join(
            f"{'User' if h['role'] == 'user' else character.name}: {h['content']}"
            for h in history
        )

    user_prompt = f"{history_block}\n\nUser says: {user_message}".strip()

    reply = chat_completion(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.8,
        max_tokens=400,
        task="chat",
    )

    store.append_message(book_id, character.id, "user", user_message, user_id=user_id, scenario=scenario)
    store.append_message(book_id, character.id, "assistant", reply, user_id=user_id, scenario=scenario)

    return reply, num_chunks
