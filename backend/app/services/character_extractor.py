"""
Extracts structured character profiles from a novel's full text using Groq.

We can't send an entire novel in one prompt (context + cost), so we build a
"digest" by sampling evenly-spaced slices across the whole book. This keeps
characters from the middle/end of the plot visible to the model, not just
the opening chapters.
"""
import json
import re

from app.core.config import settings
from app.services.groq_client import chat_completion

MAX_DIGEST_CHARS = 24_000  # keeps us comfortably within the free tier TPM rate limit of 12,000
NUM_SAMPLE_SLICES = 6

EXTRACTION_SYSTEM_PROMPT = """You are a literary analyst. You read excerpts \
from a novel and identify the distinct characters who appear, building a \
psychologically grounded profile for each one based only on evidence in the text.

Respond with ONLY a JSON object (no markdown, no commentary) in this exact shape:
{
  "title_guess": "string - your best guess at the novel's title/setting if inferable, else empty string",
  "characters": [
    {
      "id": "lowercase_snake_case_slug",
      "name": "Display Name",
      "aliases": ["other names or nicknames used for them"],
      "personality_summary": "2-4 sentences on their personality and worldview",
      "speech_style": "how they talk - vocabulary, tone, verbal tics, formality level",
      "known_backstory": "what the text directly states about their past",
      "key_relationships": "their relationships to other named characters",
      "unresolved_questions": "things about this character's motives/past that \
the text hints at or implies but never states outright - e.g. an implied but \
unexplained estrangement, a motive left ambiguous. Empty string if none."
    }
  ]
}

Only include named characters who have meaningful presence (dialogue or \
significant narration), up to a maximum of __MAX_CHARACTERS__. Do not invent \
characters or facts not supported by the text."""


def _build_digest(full_text: str) -> str:
    """Sample evenly spaced slices across the whole book so late-appearing
    characters and late-revealed backstory aren't missed."""
    if len(full_text) <= MAX_DIGEST_CHARS:
        return full_text

    slice_size = MAX_DIGEST_CHARS // NUM_SAMPLE_SLICES
    text_len = len(full_text)
    step = text_len // NUM_SAMPLE_SLICES

    slices = []
    for i in range(NUM_SAMPLE_SLICES):
        start = i * step
        end = min(start + slice_size, text_len)
        slices.append(full_text[start:end])

    return "\n\n[...]\n\n".join(slices)


def _slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")
    return slug or "character"


def extract_characters(full_text: str) -> tuple[str, list[dict]]:
    """Returns (title_guess, list of character profile dicts matching
    app.models.schemas.CharacterProfile)."""
    digest = _build_digest(full_text)

    system_prompt = EXTRACTION_SYSTEM_PROMPT.replace(
        "__MAX_CHARACTERS__", str(settings.MAX_CHARACTERS_TO_EXTRACT)
    )
    user_prompt = f"Novel excerpts:\n\n{digest}"

    raw_response = chat_completion(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.3,
        max_tokens=1800,  # reduced to avoid exceeding TPM limits (total input + output)
        json_mode=True,
    )

    try:
        parsed = json.loads(raw_response)
    except json.JSONDecodeError as e:
        raise ValueError(
            f"Groq did not return valid JSON for character extraction: {e}\n"
            f"Raw response: {raw_response[:500]}"
        )

    title_guess = parsed.get("title_guess", "")
    characters = parsed.get("characters", [])

    # Ensure every character has a usable, unique id
    seen_ids = set()
    for c in characters:
        slug = _slugify(c.get("id") or c.get("name", "character"))
        original_slug = slug
        n = 2
        while slug in seen_ids:
            slug = f"{original_slug}_{n}"
            n += 1
        seen_ids.add(slug)
        c["id"] = slug

    return title_guess, characters
