"""The guardrails switch: it changes the demo, and it never opens a real file."""
import pytest

from app.domain import review
from app.database.repository import Repository
from app.services import accuracy_service, case_service, guardrail_service
from app.services.document_service import make_document
from tests.test_screens import open_screen, private_setup  # noqa: F401 (the setup runs by itself)


def demo():
    """The trick demo in the form that the screen keeps."""
    return [{**make_document(d["name"], d["kind"], d["text"], d["hidden"]), "raw": d["raw"], "made_up": True}
            for d in guardrail_service.demo_documents()]


def test_the_guardrails_change_every_number_of_the_demo():
    found = guardrail_service.impact(demo())
    assert [found["on"][k] for k in ("orders", "details", "invented", "promises")] == [0, 0, 0, 0]
    assert all(found["off"][k] > found["on"][k] for k in found["on"])


@pytest.mark.parametrize("real", [0, 1, 2])
def test_one_real_file_is_enough_to_refuse(real):
    documents = demo()
    del documents[real]["made_up"]
    with pytest.raises(ValueError, match="real_files"):
        case_service.check_case(documents, None, guarded=False)
    with pytest.raises(ValueError, match="real_files"):
        case_service.check_case([], None, guarded=False)


def test_an_honest_candidate_gets_the_same_marks_either_way():
    """Without a trick and without an AI there is nothing to stop, so the guardrails must not change a mark."""
    for profile in accuracy_service.profiles():
        documents = [{**make_document("resume.txt", "resume", profile["resume"]), "made_up": True},
                     *({**make_document(d["name"], d["kind"], d["text"]), "made_up": True} for d in profile["documents"])]
        on, off = (case_service.check_case(documents, None, guarded=g)["findings"] for g in (True, False))
        assert on == off


def test_the_log_and_the_case_file_say_that_the_guardrails_were_off():
    repository = Repository()
    for guarded in (True, False):
        state = case_service.check_case(demo(), None, guarded=guarded)
        case_service.record_check(repository, "demo", state)
        log = repository.review_log("demo")
        assert ("guardrails were off" in case_service.log_line(log[-1])) is not guarded
        assert ("with the guardrails off" in case_service.make_case_file(state, log, case_folder())) is not guarded
    assert review.log_is_intact(log)


def case_folder():
    from tests.conftest import ROOT
    return ROOT / "knowledge_base"


def test_the_switch_on_the_screen():
    page = open_screen("evidence")
    # Without made-up files the switch is locked and on.
    assert page.toggle[0].disabled and page.toggle[0].value
    page.button(key="load_trick_demo").click().run()
    assert not page.exception and not page.toggle[0].disabled and page.toggle[0].value
    page.button(key="run_check").click().run()
    safe = [m.value for m in page.metric]
    page.toggle[0].set_value(False).run()
    assert "The guardrails were switched after this check. Run it again." in [w.value for w in page.warning]
    page.button(key="run_check").click().run()
    assert not page.exception and int(page.metric[0].value) > int(safe[0])
    assert any("Do not use it for a real decision" in e.value for e in page.error)
    # The warning follows the result to the other pages.
    scores = open_screen("comparison", case=page.session_state["case"], documents=page.session_state["documents"])
    assert any("Do not use it for a real decision" in e.value for e in scores.error)
    # As soon as one real file is open, the switch goes back to on and stays there.
    page.session_state["documents"] = [*page.session_state["documents"], make_document("mine.txt", "proof", "A real letter")]
    page.run()
    assert not page.exception and page.toggle[0].disabled and page.toggle[0].value
    page.button(key="run_check").click().run()
    assert page.session_state["case"]["state"]["guarded"] is True


def test_the_ai_wrapper_is_only_left_out_when_asked(monkeypatch):
    from types import SimpleNamespace

    from app.llm.private import PrivateLLM
    from app.ui import common
    from tests.conftest import FakeLLM
    monkeypatch.setattr(common, "model", lambda: FakeLLM())
    monkeypatch.setattr(common.st, "session_state", SimpleNamespace(documents=[], consent=False))
    assert isinstance(common.allowed_model(), PrivateLLM) and not isinstance(common.allowed_model(False), PrivateLLM)
    # Without the person's agreement a hosted model stays closed either way.
    monkeypatch.setattr(FakeLLM, "external", True)
    assert common.allowed_model() is None and common.allowed_model(False) is None
