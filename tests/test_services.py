"""File reading, the Groq request, saved data and the resource files."""
import io
import json
import tomllib

import docx
import groq
import httpx
import pymupdf
import pytest

from app.database.repository import Repository
from app.domain.models import Explanations, GroundedAnswer
from app.llm.base import LLMError, strict_schema
from app.llm.groq_client import GroqLLM
from app.resources import load
from app.services.cv_parser import DocumentError, extract_text, hide_contact_details
from tests.conftest import RESUME, ROOT


def groq_with(status: int, body: dict, seen: list | None = None) -> GroqLLM:
    """A real Groq client whose network calls are answered here."""
    def handle(request):
        if seen is not None:
            seen.append(json.loads(request.content))
        return httpx.Response(status, json=body)
    client = groq.Groq(api_key="test", max_retries=0, http_client=httpx.Client(transport=httpx.MockTransport(handle)))
    return GroqLLM("test", "openai/gpt-oss-120b", client)


def test_groq_request_uses_strict_json():
    seen = []
    content = json.dumps({"covered": True, "answer": "Yes", "citations": ["S1-1"]})
    body = {"id": "1", "object": "chat.completion", "created": 1, "model": "m",
            "choices": [{"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": content}}]}
    assert groq_with(200, body, seen).structured("s", "u", GroundedAnswer).answer == "Yes"
    form = seen[0]["response_format"]["json_schema"]
    assert form["strict"] is True and form["schema"]["additionalProperties"] is False


@pytest.mark.parametrize("status,kind", [(401, "bad_key"), (429, "busy"), (404, "no_model"), (400, "failed"), (500, "failed")])
def test_groq_errors_have_a_plain_message(status, kind):
    with pytest.raises(LLMError) as error:
        groq_with(status, {"error": {"message": "x"}}).structured("s", "u", GroundedAnswer)
    assert error.value.kind == kind and load("strings")["ai_errors"][kind]


def test_schema_has_no_references():
    schema = strict_schema(Explanations)
    assert "$ref" not in json.dumps(schema)
    assert schema["properties"]["areas"]["items"]["required"] == ["area", "explanation", "citations"]


def test_pdf_and_word_files_are_read():
    pdf = pymupdf.open()
    pdf.new_page().insert_text((50, 50), RESUME)
    assert "340 citations" in extract_text("cv.PDF", pdf.tobytes())
    word, buffer = docx.Document(), io.BytesIO()
    word.add_paragraph(RESUME)
    word.add_table(1, 1).cell(0, 0).text = "Kotlin"
    word.save(buffer)
    assert "Kotlin" in extract_text("cv.docx", buffer.getvalue())


@pytest.mark.parametrize("name,data,kind", [("a.exe", b"x", "wrong_type"), ("a.pdf", b"broken", "unreadable"), ("a.txt", b"few words", "no_text")])
def test_bad_files_are_explained(name, data, kind):
    with pytest.raises(DocumentError) as error:
        extract_text(name, data)
    assert error.value.kind == kind and load("strings")["document_errors"][kind]


def test_contact_details_are_hidden_but_years_stay():
    text = hide_contact_details("a@b.com +965 5555 1234 https://x.y 2016 - 2021, 1,200,000 users")
    assert text == "[email] [phone] [link] 2016 - 2021, 1,200,000 users"


def test_profile_is_saved_and_deleted(tmp_path):
    repository = Repository(f"sqlite:///{tmp_path / 'a.db'}")
    number = repository.save_profile({"answers": {"degree": "masters"}, "occupation": "x", "endeavor": "y"})
    assert repository.save_profile({"answers": {"degree": "none"}, "occupation": "x", "endeavor": "y"}) == number
    assert repository.load_profile()["answers"] == {"degree": "none"}
    repository.delete_everything()
    assert repository.load_profile()["answers"] == {} and repository.history() == []


def test_theme_matches_the_color_file():
    theme = tomllib.loads((ROOT / ".streamlit" / "config.toml").read_text())["theme"]
    colors = load("colors")["theme"]
    assert [theme[k] for k in ("primaryColor", "backgroundColor", "secondaryBackgroundColor", "textColor")] == \
        [colors[k] for k in ("primary", "background", "surface", "text")]
