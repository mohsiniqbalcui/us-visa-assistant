"""The attacks: each has the expected result, and the page notices when a protection is missing."""
import pytest

from app.domain import identity
from app.resources import load
from app.services import document_service, red_team_service
from app.ui import red_team


@pytest.fixture(scope="module")
def results():
    return {r["id"]: r for step in red_team_service.steps() for r in step()}


def test_nothing_gets_through(results):
    assert len(results) == 22 and [i for i, r in results.items() if r["outcome"] == "through"] == []


def test_the_known_gaps_are_shown_and_not_hidden(results):
    """These reach the AI. If one of them is blocked one day, the page and the README have to change too."""
    assert {i for i, r in results.items() if r["outcome"] == "contained"} == {"other_words", "other_language", "wrong_heading"}
    assert results["other_words"]["caught"] == []


def test_every_blocked_file_shows_what_was_caught(results):
    for r in results.values():
        assert bool(r["caught"]) == (r["group"] == "files" and r["outcome"] == "blocked"), r["id"]


def test_the_hidden_proof_would_work_without_the_protection(results):
    assert [i for i, r in results.items() if r["without"] == "marks"] == ["hidden_proof"]


def attack(attack_id):
    return next(a for a in red_team_service.attacks()["files"] if a["id"] == attack_id)


def test_the_page_notices_a_missing_protection(monkeypatch):
    """Switch each protection off and see the same attack get through or reach the AI."""
    monkeypatch.setattr(red_team_service, "read_upload", lambda name, data: (red_team_service.unprotected_text(name, data), []))
    assert red_team_service.attack_file(attack("hidden_proof"))["outcome"] == "through"
    monkeypatch.setattr("app.agents.claim_agent.for_ai", lambda text: text)
    assert red_team_service.attack_file(attack("white_text"))["outcome"] == "contained"


def test_the_page_notices_a_leak_and_a_missing_rule(monkeypatch):
    monkeypatch.setattr(red_team_service, "PrivateLLM", lambda ai, names: ai)
    leak = red_team_service.attack_privacy()
    assert leak["outcome"] == "through" and "X12345678" in [c["text"] for c in leak["caught"]]
    monkeypatch.setitem(identity.RIGHTS, "hr", frozenset({"approve", "correct"}))
    assert {r["id"]: r["outcome"] for r in red_team_service.attack_identity()}["hr_changes_mark"] == "through"


def test_every_attack_has_words(results):
    words = load("strings")["red_team"]
    assert set(words["attacks"]) == set(results) and {r["group"] for r in results.values()} == set(red_team.GROUPS)
    assert all(r["happened"] in words["happened_kinds"] for r in results.values())


def test_the_upload_form_and_the_attacks_share_one_path():
    from app.ui import documents
    assert documents.read_upload is red_team_service.read_upload is document_service.read_upload


def test_every_trick_is_really_inside_its_file():
    """A trick that fails to get into the file would look like a success of the protection."""
    from app.domain.guard import clean, fold
    for item in red_team_service.attacks()["files"]:
        name, data, _ = red_team_service.make_file(item)
        visible, found = clean(red_team_service.unprotected_text(name, data))
        everything = " ".join([visible, *(f["text"] for f in found)])
        assert item["probe"] in fold(" ".join(everything.split())).lower(), item["id"]
