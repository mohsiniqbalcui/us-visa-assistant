"""The match scores."""
from app.domain import match_score
from app.services import case_service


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
