"""The evidence rules, the agents around them and the accuracy test."""
from typing import get_args

import pytest

from app.domain import evidence
from app.domain.models import CriterionId
from app.llm.base import LLMError
from app.services import accuracy_service, case_service
from tests.conftest import ROOT, FakeLLM

CRITERIA = case_service.criteria()
KNOWLEDGE = ROOT / "knowledge_base"


def check(line, document, kind="proof"):
    """The first finding for one resume line and one document. The candidate is always Ana Bell."""
    resume = f"Ana Bell\n{line}"
    found = evidence.check_all(evidence.find_claims(resume, CRITERIA), [{"name": "a.pdf", "kind": kind, "text": document}], CRITERIA, "Ana Bell")
    return found[0]["status"], found[0]["reason"]


PRIZE = "Winner of the Orion Prize, 2021"


@pytest.mark.parametrize("line,document,kind,expected", [
    (PRIZE, "Orion Prize 2021. Winner Ana Bell, chosen by an international jury.", "proof", ("proven", "confirmed")),
    (PRIZE, "I won the Orion Prize in 2021, chosen by an international jury.", "own", ("weak", "own_word")),
    (PRIZE, "Orion Prize 2021. Winner Jan Kowal, chosen by an international jury.", "proof", ("weak", "name_missing")),
    (PRIZE, "Orion Prize 2019. Winner Ana Bell, chosen by an international jury.", "proof", ("weak", "years_differ")),
    (PRIZE, "Orion Prize 2021. Finalist Ana Bell, chosen by an international jury.", "proof", ("weak", "speaks_against")),
    (PRIZE, "Orion Prize 2021. Winner Ana Bell.", "proof", ("weak", "quality_missing")),
    (PRIZE, "Comet Medal 2021. Winner Ana Bell, chosen by an international jury.", "proof", ("missing", "no_document")),
    ("Published 32 articles", "Ana Bell published 19 articles in journals.", "proof", ("weak", "numbers_differ")),
    ("Inventor of 3 patents", "3 patents of Ana Bell. No license is recorded.", "proof", ("weak", "quality_missing")),
    ("PhD in Physics, Orion University, 2021", "Orion University. Ana Bell is enrolled in the PhD in Physics, expected 2021.", "proof", ("weak", "speaks_against")),
])
def test_each_reason(line, document, kind, expected):
    assert check(line, document, kind) == expected


def test_numbers_and_years_are_read_in_every_form():
    assert evidence.numbers("two patents, $2.1 million, 1,250 citations since 2019") == {2, 2100000, 1250}
    assert evidence.years("2016 - 2021, 2019") == {2016, 2019, 2021}


def test_broken_lines_and_sentences():
    assert evidence.resume_lines("• Invented a filter that is\nused by 60 villages\n• Won the Tesla Award for\nMaterials") == \
        ["Invented a filter that is used by 60 villages", "Won the Tesla Award for Materials"]
    assert evidence.resume_lines("Nurse, St. Brennan Hospital") == ["Nurse, St. Brennan Hospital"]


def test_a_repeated_line_counts_once():
    # Two findings with the same id would break the Reviewer screen.
    assert len(evidence.find_claims(f"Ana Bell\n{PRIZE}\n{PRIZE}", CRITERIA)) == 1


def test_details_from_different_pages_are_not_mixed():
    # The prize is on the first page and the year of something else is far behind it.
    document = "Orion Prize. Winner Ana Bell, international jury. " + "word " * 400 + "Annual meeting 2021."
    assert check(PRIZE, document)[0] == "weak"


def test_a_new_document_needs_a_new_review():
    first = evidence.finding({"criterion": "awards", "text": "x", "found_by": "rules"}, {"reason": "no_document", "file": "", "passage": ""})
    second = evidence.finding({"criterion": "awards", "text": "x", "found_by": "rules"}, {"reason": "confirmed", "file": "a", "passage": "b"})
    assert first["id"] != second["id"]


def test_every_criterion_has_official_text_and_a_known_visa():
    paths = case_service.paths()
    assert set(get_args(CriterionId)) == {c for c, w in CRITERIA.items() if w.get("claim")}
    for criterion, words in CRITERIA.items():
        sources = case_service.sources_for(criterion, KNOWLEDGE)
        assert sources and set(sources) <= set(paths) and all(s["text"] and s["url"].startswith("https://") for s in sources.values())
        # Every visa that counts a point also shows its official text.
        used_by = {v for v, p in paths.items() if any(criterion in linked for linked in p["items"].values())}
        assert used_by <= set(sources), criterion


def documents(text="Orion Prize 2021. Winner Ana Bell, chosen by an international jury."):
    return [{"name": "cv.txt", "kind": "resume", "text": f"Ana Bell\n{PRIZE}\nShaped the field of quiet pumps in 2020"},
            {"name": "a.pdf", "kind": "proof", "text": text}]


def test_the_ai_can_add_claims_but_not_invent_them():
    llm = FakeLLM({"claims": [{"criterion": "contributions", "quote": "Shaped the field of quiet pumps in 2020"},
                              {"criterion": "awards", "quote": "Won the Nobel Prize in Physics"},
                              {"criterion": "awards", "quote": PRIZE}]}, {"doubts": []})
    state = case_service.check_case(documents(), llm)
    assert [(f["criterion"], f["found_by"], f["status"]) for f in state["findings"]] == \
        [("awards", "rules", "proven"), ("contributions", "ai", "missing")]
    assert state["dropped"] == 1 and state["ai_checked"]


def test_the_second_agent_raises_doubts_but_changes_nothing():
    first_id = case_service.check_case(documents(), None)["findings"][0]["id"]
    llm = FakeLLM({"claims": []}, {"doubts": [{"finding": first_id, "reason": "The seal is missing."}, {"finding": "made-up", "reason": "x"}]})
    state = case_service.check_case(documents(), llm)
    assert state["doubts"] == {first_id: "The seal is missing."} and state["findings"][0]["status"] == "proven"


def test_a_model_failure_keeps_the_result_of_the_rules():
    state = case_service.check_case(documents(), FakeLLM(LLMError("busy")))
    assert state["ai_error"] == "busy" and state["findings"][0]["status"] == "proven" and not state["ai_checked"]


def test_contact_details_never_reach_the_model():
    files = documents()
    files[0]["text"] += "\nme@example.com"
    llm = FakeLLM({"claims": []}, {"doubts": []})
    case_service.check_case(files, llm)
    assert "example.com" not in "".join(llm.inputs)


def test_accuracy_does_not_get_worse():
    # These are the results of the day the rules were written. A change of the rules must not lower them.
    check_set, _ = accuracy_service.run("check")
    tuning_set, _ = accuracy_service.run("tuning")
    assert check_set["right"] >= 48 and check_set["false_proven"] <= 1 and check_set["expected"] == 49
    assert tuning_set["right"] >= 49 and tuning_set["false_proven"] == 0 and len(accuracy_service.profiles()) == 20
