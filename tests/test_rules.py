"""The fixed rules and the plan."""
from app.domain import roadmap, rules
from tests.conftest import MIDDLE, STRONG, WEAK


def everything(answers):
    return set(rules.strong_claims(answers))


def test_three_sample_profiles():
    assert rules.evaluate(STRONG, everything(STRONG))["readiness"] == "ready"
    assert rules.evaluate(MIDDLE, everything(MIDDLE))["readiness"] == "develop"
    assert rules.evaluate(WEAK)["readiness"] == "develop"


def test_strong_answers_without_documents_are_not_strong_evidence():
    result = rules.evaluate(STRONG)
    assert {v["level"] for v in result["areas"].values()} == {"partial"}
    assert result["readiness"] == "develop"


def test_no_publications_does_not_block_a_strong_result():
    answers = {**STRONG, "record": ["used", "growth", "media"], "degree": "bachelors", "years": "5to9"}
    assert rules.evaluate(answers, everything(answers))["readiness"] == "ready"


def test_benefit_to_one_employer_is_always_a_gap():
    assert rules.prong1({**STRONG, "reach": "employer"})["level"] == "weak"


def test_worker_shortage_never_counts():
    assert rules.waiver_reasons({"waiver": ["shortage"]}) == 0


def test_legal_history_needs_an_attorney():
    answers = {**STRONG, "history": ["denied"]}
    assert rules.evaluate(answers, everything(answers))["readiness"] == "attorney"


def test_contradictions_are_found():
    answers = {**STRONG, "plan": "none", "proof": "none"}
    found = rules.contradictions(answers, "short text", "masters")
    assert {"resultsNoPlan", "reachNoProof", "specificShort", "cvDegree"} <= set(found)


def test_plan_covers_every_gap_and_missing_document(words):
    result = rules.evaluate(WEAK)
    plan = roadmap.build_plan(result, words["gaps"])
    assert len(plan) == len(result["gaps"]) + len(result["undocumented"])
    assert plan[-1]["key"] == "eb2None" and roadmap.months_to_wait(result, plan) == 18


def test_closing_every_gap_gives_the_top_result():
    result = rules.evaluate(WEAK)
    claims = {g["claim"] for g in result["gaps"]} | set(result["undocumented"])
    assert roadmap.simulate(WEAK, set(), list(claims))["readiness"] == "ready"
    assert WEAK["record"] == []  # the real answers stay as they were


def test_every_rule_key_has_a_text(words):
    every_gap = {"eb2None", "occupationNo", "occupationUnsure", "exceptionalEdge", "specific", "reach", "reachTeaching", "reachUnsure",
                 "proof", "fit", "plan", "progress", "interest", "letters", "record", "waiver", "shortage"}
    assert every_gap <= set(words["gaps"])
    assert set(rules.AREA_OF) == set(words["claims"]) == set(roadmap.FIXES)
    assert set(rules.REQUIRED) == {q["id"] for q in words["questions"] if not q["many"]}
