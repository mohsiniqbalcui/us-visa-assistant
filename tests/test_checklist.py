"""The visa types, their checklists and their sources."""
from datetime import date

import pytest

from app.agents.assessment_agent import breaks_promise_rule
from app.domain import checklist
from app.rag.ingestion import load_sources
from app.resources import load
from app.services.checklist_service import all_visas, make_checklist
from tests.conftest import ROOT

VISAS = all_visas()
CHECKED = [v for v in VISAS.values() if not v.get("full_check")]


def answer_all(visa, value):
    return dict.fromkeys(checklist.item_ids(visa), value)


@pytest.mark.parametrize("visa", CHECKED, ids=lambda v: v["id"])
def test_every_checklist_can_reach_each_result(visa):
    assert checklist.evaluate(visa, {})["state"] == "not_started"
    assert checklist.evaluate(visa, answer_all(visa, "no"))["state"] == "missing"
    assert checklist.evaluate(visa, answer_all(visa, "yes"))["state"] == "claimed"
    done = checklist.evaluate(visa, answer_all(visa, "doc"))
    assert done["state"] == "documented" and not done["steps"]
    # Item ids are used as keys, so they must be unique inside one visa type.
    assert len(set(checklist.item_ids(visa))) == len(checklist.item_ids(visa))


@pytest.mark.parametrize("visa", VISAS.values(), ids=lambda v: v["id"])
def test_every_visa_has_facts_and_official_sources(visa):
    words = load("visas")
    assert visa["kind"] in words["kinds"] and visa["family"] in words["families"]
    sources = [s for s in load_sources(ROOT / "knowledge_base") if visa["id"] in s.get("visas", ["eb2_niw"])]
    assert {"uscis", "regulations"} <= {s["collection"] for s in sources}
    # Every green card type has its row of the Visa Bulletin, and temporary visas have none.
    assert (visa["kind"] == "green_card") == (visa.get("line") in words["bulletin"]["lines"])
    assert not breaks_promise_rule(str(visa))


def test_sources_only_name_known_visas():
    for source in load_sources(ROOT / "knowledge_base"):
        assert set(source.get("visas", [])) <= set(VISAS)


def test_three_of_ten_or_a_major_award():
    visa, plans = VISAS["eb1a"], {"acclaim": "doc", "continue": "doc"}
    two = {**plans, "awards": "doc", "press": "doc"}
    assert checklist.evaluate(visa, two)["state"] == "open"
    assert checklist.evaluate(visa, {**answer_all(visa, "no"), **two})["state"] == "missing"
    assert checklist.evaluate(visa, {**two, "judge": "yes"})["state"] == "claimed"
    assert checklist.evaluate(visa, {**two, "judge": "doc"})["state"] == "documented"
    assert checklist.evaluate(visa, {**plans, "major_award": "doc"})["state"] == "documented"


def test_a_missing_labor_certification_is_named():
    visa = VISAS["eb3_skilled"]
    result = checklist.evaluate(visa, {**answer_all(visa, "doc"), "labor": "no"})
    assert result["state"] == "missing"
    assert [s["item"]["id"] for s in result["steps"] if s["kind"] == "missing"] == ["labor"]


def test_download_shows_answers_and_sources():
    visa = VISAS["h1b"]
    report = make_checklist(visa, {"us_degree": "doc", "cap": "no"}, [{"short_title": "Rule", "url": "https://x.gov"}], date(2026, 12, 24))
    assert "- [x] I have a US bachelor's degree" in report and "Missing: My registration" in report and "https://x.gov" in report


def test_rules_of_other_visas_never_reach_the_niw_check(guidance):
    question = "extraordinary ability, specialty occupation, labor certification for skilled workers"
    assert all("eb2_niw" in c.source.get("visas", ["eb2_niw"]) for c, _ in guidance.search(question, k=50))
    assert {c.source["short_title"] for c, _ in guidance.search(question, k=50, visa="h1b")} == {"8 CFR 214.2(h)(4)", "USCIS H-1B pages"}
    assert len(guidance.search(question, k=500, visa=None)) == len(guidance.store.chunks)
