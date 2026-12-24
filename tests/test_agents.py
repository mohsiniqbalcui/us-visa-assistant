"""The workflow, the quality check and the promises the app must never make."""
import pytest

from app.agents.assessment_agent import breaks_promise_rule
from app.agents.document_agent import read_document
from app.agents.question_agent import answer
from app.agents.research_agent import stale
from app.domain import rules
from app.llm.base import LLMError
from app.services.assessment_service import assess
from app.services.report_service import make_report
from tests.conftest import RESUME, STRONG, WEAK, FakeLLM

ENDEAVOR = "I will build and license a lower cost solid state battery process for grid storage. " * 3


def profile(answers):
    return {"answers": answers, "occupation": "Engineer", "endeavor": ENDEAVOR}


def explanation(text="Your work reaches a whole field.", source=None):
    """A model reply that cites the first source it was given, unless told otherwise."""
    def reply(user):
        first = source or user.split('<source id="')[1].split('"')[0]
        return {"areas": [{"area": a, "explanation": text, "citations": [first]} for a in rules.AREAS], "questions": ["Who uses it?"]}
    return reply


def test_missing_answers_stop_the_workflow(guidance, resume, words):
    steps = []
    state = assess(profile({"degree": "masters"}), [], guidance, resume, None, words, steps.append)
    assert state["readiness"] == "not_assessed" and steps == ["intake"]


def test_full_run_without_a_model(guidance, resume, words):
    documents = [{"name": "resume.pdf", "kind": "resume", "claims": [], "quotes": [], "degree": "doctorate"}]
    state = assess(profile(STRONG), documents, guidance, resume, None, words)
    status = {row["claim"]: row["status"] for row in state["evidence"]}
    # A resume helps to find passages, but it is not proof.
    assert status["record"] == "resume" and state["documented"] == [] and state["readiness"] == "develop"
    assert "No AI model was used" in make_report(state, words, None)


def test_full_run_with_proof_and_a_model(guidance, resume, words):
    documents = [{"name": "proof.pdf", "kind": "proof", "claims": list(rules.AREA_OF), "quotes": [], "degree": None}]
    state = assess(profile(STRONG), documents, guidance, resume, FakeLLM(explanation()), words)
    assert state["readiness"] == "ready" and set(state["explanations"]) == set(rules.AREAS)
    report = make_report(state, words, "fake")
    assert state["sources"][0]["source"]["url"] in report and "proof.pdf" in report


def test_bad_draft_is_sent_back_once(guidance, resume, words):
    llm = FakeLLM(explanation("You have an 80% chance of approval."), explanation())
    state = assess(profile(WEAK), [], guidance, resume, llm, words)
    assert "promises or predicts" in llm.inputs[1] and len(state["explanations"]) == 4


def test_invented_source_is_never_shown(guidance, resume, words):
    llm = FakeLLM(explanation(source="S9-99"), explanation(source="S9-99"))
    state = assess(profile(WEAK), [], guidance, resume, llm, words)
    assert state["explanations"] == {} and len(state["problems"]) == 4 and state["plan"]


def test_model_failure_still_gives_a_result(guidance, resume, words):
    state = assess(profile(WEAK), [], guidance, resume, FakeLLM(LLMError("busy")), words)
    assert state["ai_error"] == "busy" and state["readiness"] == "develop"


@pytest.mark.parametrize("text", ["Approval is guaranteed.", "You have a 90% chance.", "USCIS will approve this.",
                                  "Your petition will likely be approved.", "The odds of success are good."])
def test_promises_are_blocked(text):
    assert breaks_promise_rule(text)


@pytest.mark.parametrize("text", ["28.6 percent of visas go to this group.", "Officers look at the evidence as a whole."])
def test_normal_text_is_allowed(text):
    assert not breaks_promise_rule(text)


def test_invented_quotes_are_dropped(words):
    facts = [{"claim": "record", "statement": "Articles", "quote": "Published 12 peer reviewed articles"},
             {"claim": "record", "statement": "Prize", "quote": "Won the Nobel Prize in Physics"}]
    llm = FakeLLM({"highest_degree": "doctorate", "field_of_study": None, "years_experience": None, "facts": facts})
    found = read_document(llm, RESUME + "\nme@example.com +965 5555 1234", words["claims"])
    assert len(found["quotes"]) == 1 and found["dropped"] == 1
    assert "example.com" not in llm.inputs[0] and "5555" not in llm.inputs[0]


def test_answers_must_cite_a_found_passage(guidance, resume):
    good = FakeLLM(lambda user: {"covered": True, "answer": "It must reach a field.", "citations": [user.split('id="')[1].split('"')[0]]})
    bad = FakeLLM({"covered": True, "answer": "Trust me.", "citations": []})
    assert answer("What is national importance?", guidance, resume, good, True)["status"] == "answered"
    assert "applicant_passage" in good.inputs[0]
    found = answer("What is national importance?", guidance, resume, bad, False)
    assert found["status"] == "rejected" and found["answer"] == "" and found["sources"]


def test_old_sources_are_named():
    from datetime import date
    header = {"short_title": "Rule", "accessed": "2026-12-24"}
    assert stale([header], date(2027, 1, 10)) == [] and stale([header], date(2027, 3, 1)) == ["Rule"]
