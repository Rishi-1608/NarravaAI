from types import SimpleNamespace

from app.services import okf


def _sections():
    return [
        SimpleNamespace(idx=1, title="The River", kind="content", part="", summary="A bridge is held.", start_page=0, end_page=1),
        SimpleNamespace(idx=2, title="The Snow", kind="content", part="", summary="A ridge is taken.", start_page=1, end_page=2),
    ]


def _cast():
    return [
        {"name": "Asha", "aliases": [], "personality_summary": "Steady.", "speech_style": "Plain.",
         "_sections": [1, 2], "_central": True,
         "_notes": [
             (1, {"known_backstory": "Held the bridge", "key_relationships": "Trusts Ravi", "personality_summary": ""}),
             (2, {"known_backstory": "Was wounded at the ridge", "key_relationships": "", "personality_summary": "",
                  "unresolved_questions": "Why did she stay?"}),
         ]},
        {"name": "Ravi", "aliases": [], "personality_summary": "Bold.", "speech_style": "Loud.",
         "_sections": [2], "_central": True, "_notes": [(2, {"known_backstory": "Took the ridge"})]},
    ]


def test_build_makes_linked_pages():
    pages = {p.path: p for p in okf.build({"title": "Book"}, _sections(), _cast(), ["asha", "ravi"])}
    assert "index.md" in pages and "timeline.md" in pages
    asha = pages["characters/asha.md"]
    assert "Held the bridge" in asha.content and "Was wounded at the ridge" in asha.content
    assert "[[characters/ravi|Ravi]]" in asha.content          # relationship link
    assert asha.prompt and "[[" not in asha.prompt              # plain text for the prompt


def test_page_until_hides_later_chapters():
    pages = {p.path: p for p in okf.build({"title": "Book"}, _sections(), _cast(), ["asha", "ravi"])}
    content = pages["characters/asha.md"].content
    early = okf.page_until(content, 1)
    assert "Held the bridge" in early
    assert "Was wounded at the ridge" not in early
    assert "Why did she stay" not in early                     # open questions hint at the whole book
    assert "Was wounded at the ridge" in okf.page_until(content, 2)


def test_render_prompt_budget_and_people():
    pages = {p.path: p for p in okf.build({"title": "Book"}, _sections(), _cast(), ["asha", "ravi"])}
    prompt = okf.render_prompt(pages["characters/asha.md"].content, {"ravi": ("Ravi", "Bold.")}, "asha", max_chars=60)
    body, _, people = prompt.partition("PEOPLE IN YOUR LIFE:")
    assert len(body) < 120
    assert "Ravi: Bold." in people


def test_build_from_profiles(sqlite_db, book, user):
    from app.services import store

    chars = list(store.get_book(book, user_id=user["id"])["characters"].values())
    pages = okf.build_from_profiles({"title": "Two Heroes"}, sqlite_db.get_chapters(book), chars)
    paths = {p.path for p in pages}
    assert {"characters/asha.md", "characters/ravi.md", "index.md"} <= paths
    assert not any(p.startswith("chapters/000") for p in paths)   # skipped sections get no page
