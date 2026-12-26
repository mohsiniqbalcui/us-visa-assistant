"""The match scores, the human review and its log."""
import copy

import pytest

from app.database.repository import Repository
from app.domain import match_score, review
from app.domain.identity import User
from app.services import case_service
from app.services.accuracy_service import check_profile, profiles
from tests.conftest import ROOT

SAM, KIM = User("sam", "Sam Lee", "attorney"), User("kim", "Kim Roy", "hr")


def finding(criterion, status, text="x", number=0):
    return {"id": f"{criterion}{number}", "criterion": criterion, "status": status, "text": text, "reason": "confirmed", "file": "", "passage": ""}


def test_no_evidence_gives_zero_and_full_evidence_gives_100():
    empty = case_service.scores([])
    full = case_service.scores([finding(c, "proven") for c in case_service.criteria()])
    assert [s["score"] for s in empty["separate"].values()] == [0, 0, 0] and empty["combined"] == 0
    assert [s["score"] for s in full["separate"].values()] == [100, 100, 100] and full["combined"] == 100


def test_each_visa_keeps_its_own_score_and_the_average_stands_apart():
    result = case_service.scores([finding("advanced", "proven"), finding("opinion", "weak")])
    # NIW: 1 of 4 parts. O-1A: half of one of three petition points, in one of 2 parts.
    assert {v: s["score"] for v, s in result["separate"].items()} == {"eb2_niw": 25, "eb1a": 0, "o1a": 8}
    assert result["combined"] == 11


def test_a_claim_without_a_document_counts_nothing():
    assert case_service.scores([finding("awards", "missing")])["combined"] == 0


def test_a_bachelor_needs_five_years_of_work():
    degree = finding("bachelor", "proven")
    job = lambda status, line, n=0: finding("experience", status, line, n)  # noqa: E731
    assert match_score.bachelor_and_years([degree]) == "none"
    assert match_score.bachelor_and_years([degree, job("proven", "2016 - 2019")]) == "none"
    assert match_score.bachelor_and_years([degree, job("proven", "2016 - 2019"), job("proven", "2019 - 2021", 1)]) == "proven"
    # Two jobs at the same time do not count twice.
    assert match_score.bachelor_and_years([degree, job("proven", "2016 - 2019"), job("proven", "2016 - 2019", 1)]) == "none"
    assert match_score.bachelor_and_years([degree, job("proven", "2016 - 2019"), job("missing", "2019 - 2024", 1)]) == "missing"


def test_points_without_a_document_test_are_left_to_a_person():
    eb1a = case_service.scores([])["separate"]["eb1a"]
    assert any("continued over time" in p for p in eb1a["for_a_person"])


@pytest.fixture
def case():
    """One made-up candidate with an empty log in memory."""
    profile = profiles()[0]
    state = {"name": "Lena Hartwig", "documents": profile["documents"], "findings": check_profile(profile)}
    repository = Repository()
    case_service.record_check(repository, "c", state)
    return state, repository


def test_a_correction_changes_the_score_and_the_log(case):
    state, repository = case
    judge = next(f for f in state["findings"] if f["criterion"] == "judge")
    before = case_service.scores(state["findings"])
    case_service.record_decision(repository, "c", judge, "proven", SAM, "I saw the editor's letter.")
    log = repository.review_log("c")
    after = case_service.scores(review.reviewed(state["findings"], log))
    assert after["separate"]["eb1a"]["score"] > before["separate"]["eb1a"]["score"]
    assert after["separate"]["eb2_niw"] == before["separate"]["eb2_niw"]
    # A second thought is a new entry. The first one stays.
    case_service.record_decision(repository, "c", judge, "not_a_claim", SAM, "Wrong person.")
    log = repository.review_log("c")
    assert [e["action"] for e in log] == ["checked", "corrected", "corrected"] and log[2]["before"] == "proven"
    assert judge["id"] not in {f["id"] for f in review.reviewed(state["findings"], log)}


def test_a_sign_in_and_a_reason_are_needed(case):
    state, repository = case
    first = state["findings"][0]
    with pytest.raises(ValueError, match="not_allowed"):
        case_service.record_decision(repository, "c", first, first["status"], None, "")
    with pytest.raises(ValueError, match="note_missing"):
        case_service.record_decision(repository, "c", first, "missing", SAM, "")
    case_service.record_decision(repository, "c", first, first["status"], KIM, "")
    assert repository.review_log("c")[-1]["action"] == "approved" and review.progress(state["findings"], repository.review_log("c"))[0] == 1


def test_a_changed_log_is_noticed(case):
    state, repository = case
    for f in state["findings"][:3]:
        case_service.record_decision(repository, "c", f, f["status"], KIM, "")
    log = repository.review_log("c")
    assert review.log_is_intact(log)
    changed = copy.deepcopy(log)
    changed[1]["after"] = "weak"
    assert not review.log_is_intact(changed) and not review.log_is_intact(log[:1] + log[2:]) and not review.log_is_intact(log[::-1])
    repository.delete_everything()
    assert repository.review_log("c") == []


def test_the_case_file_says_draft_until_everything_is_reviewed(case):
    state, repository = case
    write = lambda: case_service.make_case_file(state, repository.review_log("c"), ROOT / "knowledge_base")  # noqa: E731
    assert "Draft. 0 of" in write() and "Combined match score" in write() and "not a chance of approval" in write()
    for f in state["findings"]:
        case_service.record_decision(repository, "c", f, f["status"], SAM, "")
    assert "Reviewed. All" in write() and "Sam Lee (Attorney) approved" in write()
