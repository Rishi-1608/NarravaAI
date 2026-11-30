from app.services import vector_store

from conftest import make_character


def test_search_prefers_the_characters_own_chapter(book):
    found = vector_store.query_for_character(book, ["Asha"], "the bridge at night", top_k=2, sections=[1])
    assert found and all("Asha" in f for f in found)


def test_spoiler_limit_never_returns_later_chapters(book):
    found = vector_store.query_for_character(book, ["Ravi"], "snow ridge", top_k=4, sections=[2], max_section=1)
    assert found, "falls back to earlier passages"
    assert not any("snow" in f.lower() for f in found)


def test_upsert_keeps_chats_and_deletes_only_unused(sqlite_db, book, user):
    db = sqlite_db
    db.append_message(book, "asha", "user", "hello", user_id=user["id"])
    # Re-publish the cast with Asha's profile improved and a new character.
    db.save_characters(book, [
        make_character("asha", "Asha", [1], personality="Steady and kind."),
        make_character("meera", "Meera", [2]),
    ])
    deleted = db.delete_unused_characters(book, ["asha", "ravi"])
    assert deleted == ["ravi"] or set(deleted) == {"ravi"}
    assert db.get_history(book, "asha", user_id=user["id"])          # chat survived the upsert
    ids = {c.id for c in db.get_characters(book, user_id=user["id"])} if _takes_user() else None
    if ids is not None:
        assert ids == {"asha", "meera"}


def _takes_user():
    import inspect

    from app.services import db
    return "user_id" in inspect.signature(db.get_characters).parameters
