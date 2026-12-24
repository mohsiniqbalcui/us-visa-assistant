"""Searches the official guidance, and compares an uploaded resume with it."""
import hashlib
from pathlib import Path

from app.rag.chunking import Chunk, chunk_resume
from app.rag.faiss_store import DEFAULT_VISA, FaissStore
from app.rag.ingestion import load_guidance, source_files

# Below this similarity a resume passage is not shown as a match. Our guess, tuned by hand.
RESUME_MATCH = {True: 0.25, False: 0.12}
LEGAL = {"uscis", "regulations", "aao_decisions", "evidence_guidance"}


class GuidanceIndex:
    """The saved index of official sources. It never holds anything about an applicant."""

    def __init__(self, embedder, knowledge_dir: Path, index_dir: Path):
        self.embedder = embedder
        stamp = self._stamp(embedder.name, knowledge_dir)
        self.store = FaissStore.load(index_dir, stamp)
        if self.store is None:
            # Something changed, or this is the first start: read and embed the sources again.
            chunks = load_guidance(knowledge_dir)
            vectors = embedder.encode([f"{c.section}\n{c.text}" for c in chunks])
            self.store = FaissStore(vectors, chunks)
            self.store.save(index_dir, stamp)

    @staticmethod
    def _stamp(model: str, folder: Path) -> str:
        """A fingerprint of the model and the sources, so old rules never mix with new ones."""
        digest = hashlib.sha256(model.encode())
        for path in source_files(folder):
            digest.update(path.name.encode() + path.read_bytes())
        return digest.hexdigest()

    def search(self, query: str, k: int = 5, collections: set[str] | None = None,
               visa: str | None = DEFAULT_VISA) -> list[tuple[Chunk, float]]:
        """The passages closest in meaning to the question.

        They come from one visa type, so the rules of different visas never mix. None searches all of them.
        """
        return self.store.search(self.embedder.encode([query])[0], k, collections, visa)


class ResumeIndex:
    """The applicant's own passages. It lives in memory for this visit only and is never saved."""

    def __init__(self, embedder):
        self.embedder = embedder
        self.files: dict[str, list[Chunk]] = {}
        self.store: FaissStore | None = None

    def add(self, filename: str, text: str) -> int:
        """Split one document, embed it and add it to the index. Returns the number of passages."""
        self.files[filename] = chunk_resume(text, filename)
        self._rebuild()
        return len(self.files[filename])

    def remove(self, filename: str) -> None:
        """Forget one document."""
        self.files.pop(filename, None)
        self._rebuild()

    def _rebuild(self) -> None:
        """Make a fresh index from the remaining documents."""
        chunks = [c for group in self.files.values() for c in group]
        self.store = FaissStore(self.embedder.encode([c.text for c in chunks]), chunks) if chunks else None

    def search(self, query: str, k: int = 3) -> list[tuple[Chunk, float]]:
        """The applicant's passages closest in meaning to the question."""
        return self.store.search(self.embedder.encode([query])[0], k) if self.store else []


def compare(resume: ResumeIndex, guidance: GuidanceIndex, claims: dict) -> dict[str, dict]:
    """For each claim, find the closest resume passages and the USCIS passage they relate to.

    A match means "this passage is about the same subject". It is not proof and never changes a score.
    """
    limit = RESUME_MATCH[guidance.embedder.by_meaning]
    matches = {}
    for claim, words in claims.items():
        passages = [{"file": c.section, "text": c.text, "score": round(s, 3)}
                    for c, s in resume.search(words["look_for"], k=2) if s >= limit]
        rule, _ = guidance.search(words["guidance"], k=1, collections={"uscis"})[0]
        matches[claim] = {"passages": passages, "guidance": rule.to_dict()}
    return matches
