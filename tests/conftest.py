"""Shared test helpers. Tests use no internet, no Groq key and no downloaded model."""
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from app.rag.embeddings import WordMatchEmbedder  # noqa: E402
from app.rag.retrieval import GuidanceIndex, ResumeIndex  # noqa: E402
from app.resources import load  # noqa: E402

# The three made-up profiles from the earlier page.
STRONG = dict(degree="doctorate", years="5to9", fit="same", profession="yes", stem="critical", specific="projects", reach="nation",
              proof="independent", record=["articles", "patents", "grants", "used"], plan="detailed", progress="results",
              interest="written", letters="independent", waiver=["unique", "urgent"], birth="other")
MIDDLE = dict(degree="masters", years="5to9", fit="same", profession="yes", stem="no", specific="projects", reach="region", proof="own",
              record=["articles", "used"], plan="draft", progress="started", interest="informal", letters="colleagues",
              waiver=["benefit"], birth="other")
WEAK = dict(degree="bachelors", years="under5", fit="same", profession="yes", stem="other", exceptional=["record"], specific="title",
            reach="employer", proof="none", record=[], plan="none", progress="idea", interest="none", letters="colleagues",
            waiver=["shortage"], birth="india")
RESUME = """Senior battery engineer
PhD in Materials Science, Example University, 2017
Published 12 peer reviewed articles with 340 citations on solid state batteries
Launched a pilot production line that is used by three independent companies
Won a national research grant from an energy agency in 2021"""


@pytest.fixture(scope="session")
def words():
    return load("questionnaire")


@pytest.fixture(scope="session")
def guidance(tmp_path_factory):
    return GuidanceIndex(WordMatchEmbedder(), ROOT / "knowledge_base", tmp_path_factory.mktemp("index"))


@pytest.fixture
def resume(guidance):
    index = ResumeIndex(guidance.embedder)
    index.add("resume.pdf", RESUME)
    return index


class FakeLLM:
    """Stands in for the model and returns prepared replies in order."""
    name, external = "fake", False

    def __init__(self, *replies):
        self.replies, self.inputs = list(replies), []

    def structured(self, system, user, shape):
        self.inputs.append(user)
        reply = self.replies.pop(0)
        if isinstance(reply, Exception):
            raise reply
        return shape.model_validate(reply(user) if callable(reply) else reply)
