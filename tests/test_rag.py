"""Sources, passages, FAISS and the comparison with a resume."""
import pytest

from app.rag.chunking import GUIDANCE_WORDS, chunk_resume, pack
from app.rag.embeddings import WordMatchEmbedder
from app.rag.ingestion import SourceError, load_guidance, read_source
from app.rag.retrieval import GuidanceIndex, compare
from tests.conftest import ROOT


def test_every_passage_has_an_official_origin():
    chunks = load_guidance(ROOT / "knowledge_base")
    assert len(chunks) > 30 and len({c.id for c in chunks}) == len(chunks)
    for chunk in chunks:
        assert len(chunk.text.split()) <= GUIDANCE_WORDS and chunk.section
        assert chunk.source["url"].startswith("https://")


def test_a_source_without_an_origin_is_refused(tmp_path):
    (tmp_path / "blog.md").write_text("---\ntitle: A blog\n---\n# One\ntext")
    with pytest.raises(SourceError):
        read_source(tmp_path / "blog.md")


def test_long_text_is_split_without_losing_words():
    text = " ".join(f"w{i}" for i in range(400))
    assert " ".join(pack([text], 150)).split() == text.split()


def test_search_finds_the_right_section(guidance):
    hits = guidance.search("Is a national labor shortage enough for the third prong?", k=3)
    assert any("Third Prong" in chunk.section for chunk, _ in hits)


def test_saved_index_is_reused_and_rebuilt_after_a_change(tmp_path):
    folder, index = tmp_path / "kb", tmp_path / "index"
    folder.mkdir()
    header = "---\ntitle: T\nshort_title: T\nauthority: A\ncollection: uscis\nurl: https://example.gov\naccessed: '2026-12-24'\nstatus: {}\n---\n"
    (folder / "a.md").write_text(header.format("current") + "# One\nold rule text")

    class Counting(WordMatchEmbedder):
        calls = 0

        def encode(self, texts):
            Counting.calls += 1
            return super().encode(texts)

    GuidanceIndex(Counting(), folder, index)
    GuidanceIndex(Counting(), folder, index)
    assert Counting.calls == 1
    # A superseded rule disappears from the search.
    (folder / "a.md").write_text(header.format("superseded") + "# One\nold rule text")
    (folder / "b.md").write_text(header.format("current") + "# One\nnew rule text")
    texts = [c.text for c, _ in GuidanceIndex(Counting(), folder, index).search("rule", k=5)]
    assert texts == ["new rule text"]


def test_resume_is_compared_with_the_guidance(resume, guidance, words):
    matches = compare(resume, guidance, words["claims"])
    assert "12 peer reviewed articles" in matches["record"]["passages"][0]["text"]
    assert matches["record"]["guidance"]["source"]["collection"] == "uscis"


def test_resume_never_reaches_the_saved_index(resume, guidance):
    assert all("battery engineer" not in c.text for c in guidance.store.chunks)
    resume.remove("resume.pdf")
    assert resume.search("battery") == []


def test_resume_bullets_are_cleaned():
    assert chunk_resume("• Led a team\n\n-  Built  apps", "cv.txt")[0].text == "Led a team\nBuilt apps"
