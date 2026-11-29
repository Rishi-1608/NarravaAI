"""
Extracts structured character profiles from a novel's digest using Groq.

We can't send an entire novel in one prompt (context + cost), so the caller
(upload.py) provides a pre-built *digest* — evenly-sampled slices across
the book — assembled during PDF extraction so we never have to hold the
full novel text again at this stage.

The previous ``extract_characters(full_text)`` entry point is kept for
backward compatibility but delegates to the new digest-based function.
"""
import json
import re

from app.core.config import settings
from app.services.llm_client import chat_completion

# Digest size reduced from 24k -> 16k to lower peak memory.
# 6 slices × ~2,700 chars each still covers the full arc of a book.
MAX_DIGEST_CHARS = 16_000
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
    characters and late-revealed backstory aren't missed.

    .. deprecated::
        Prefer passing a pre-built digest from ``pdf_parser.extract_and_chunk_pdf``
        to ``extract_characters_from_digest`` instead — that avoids holding
        ``full_text`` in memory at this stage.
    """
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


def _extract_from_digest(digest: str) -> tuple[str, list[dict]]:
    """Core extraction logic — takes a digest string and returns
    (title_guess, list of character profile dicts)."""
    system_prompt = EXTRACTION_SYSTEM_PROMPT.replace(
        "__MAX_CHARACTERS__", str(settings.MAX_CHARACTERS_TO_EXTRACT)
    )
    user_prompt = f"Novel excerpts:\n\n{digest}"

    raw_response = chat_completion(
        system_prompt=system_prompt,
        user_prompt=user_prompt,
        temperature=0.3,
        max_tokens=1800,
        task="extraction",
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


def extract_characters_from_digest(digest: str) -> tuple[str, list[dict]]:
    """Primary entry point — accepts a pre-built digest string from
    ``pdf_parser.extract_and_chunk_pdf`` so the full novel text is never
    held in memory at this stage."""
    return _extract_from_digest(digest)


def extract_characters(full_text: str) -> tuple[str, list[dict]]:
    """Legacy entry point — builds the digest from full_text.

    Kept for backward compatibility (tests, scripts) but the upload
    router should prefer ``extract_characters_from_digest``.
    """
    digest = _build_digest(full_text)
    return _extract_from_digest(digest)
