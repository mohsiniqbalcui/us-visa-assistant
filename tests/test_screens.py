"""Opens every screen the way Streamlit does and checks that none of them fails."""
from dataclasses import replace

import pytest
from streamlit.testing.v1 import AppTest

from app.config import Settings
from app.rag.embeddings import WordMatchEmbedder
from app.rag.retrieval import ResumeIndex
from app.ui import common
from tests.conftest import RESUME, ROOT, STRONG, WEAK


@pytest.fixture(autouse=True)
def private_setup(tmp_path, monkeypatch, guidance):
    """Use a temporary database, no model and no download."""
    settings = Settings("groq", "", "m", "h", "e", f"sqlite:///{tmp_path / 'a.db'}", True, ROOT / "knowledge_base", tmp_path)
    monkeypatch.setattr(common, "settings", lambda: settings)
    monkeypatch.setattr(common, "guidance", lambda: guidance)
    monkeypatch.setattr(common, "model", lambda: None)
    common.saved_repository.clear()


SCREEN = """
import streamlit as st
from app.ui import {name}, common
common.start_session()
home = st.Page(lambda: None, title="x", url_path="x")
st.session_state.pages = dict.fromkeys(("home", "profile", "documents", "assessment", "plan", "ask"), home)
st.navigation([home])
{name}.show()
"""


def open_screen(name, answers=None, documents=(), result=None):
    app = AppTest.from_string(SCREEN.format(name=name), default_timeout=30)
    resume = ResumeIndex(WordMatchEmbedder())
    for document in documents:
        resume.add(document["name"], document["text"])
    app.session_state["profile"] = {"answers": dict(answers or {}), "occupation": "", "endeavor": ""}
    app.session_state["documents"] = list(documents)
    app.session_state["resume"] = resume
    app.session_state["result"] = result
    app.session_state["consent"] = False
    app.run()
    assert not app.exception, app.exception
    return app


@pytest.mark.parametrize("name", ["dashboard", "profile", "documents", "assessment", "plan", "ask"])
def test_empty_screens_open(name):
    open_screen(name)


def test_an_answer_is_saved():
    app = open_screen("profile")
    app.radio(key="w_degree").set_value("masters").run()
    assert common.repository().load_profile()["answers"]["degree"] == "masters"


def test_hosted_visitors_do_not_share_answers(monkeypatch):
    hosted = replace(common.settings(), save_data=False)
    monkeypatch.setattr(common, "settings", lambda: hosted)
    first = open_screen("profile")
    first.radio(key="w_degree").set_value("masters").run()
    assert first.session_state["repository"].load_profile()["answers"]["degree"] == "masters"
    # A second visitor starts empty, and nothing is written to the shared file.
    second = open_screen("dashboard")
    assert second.session_state["repository"].load_profile()["answers"] == {}
    assert common.saved_repository().load_profile()["answers"] == {}


@pytest.mark.parametrize("answers", [STRONG, WEAK])
def test_assessment_then_plan(answers):
    files = [{"name": "cv.pdf", "kind": "resume", "text": RESUME, "passages": 2, "claims": [], "quotes": [], "degree": None}]
    open_screen("documents", answers, files)
    app = open_screen("assessment", answers, files)
    app.button[0].click().run()
    assert not app.exception and "Profile development recommended" in [s.value for s in app.subheader]
    plan = open_screen("plan", answers, files, app.session_state["result"])
    # Picking a gap runs the rules again.
    plan.multiselect[0].select("record").run()
    assert not plan.exception
    assert common.repository().history()


def test_question_without_a_model_shows_sources():
    app = open_screen("ask")
    app.text_input[0].set_value("What is national importance?")
    app.button[0].click().run()
    assert not app.exception and len(app.expander) == 5
