"""A small wrapper around FAISS: vectors in the index, passages in a list beside it."""
import json
from pathlib import Path

import faiss
import numpy as np

from app.rag.chunking import Chunk

# Sources without a "visas" line are about this visa type, the only one in version 1.0.0.
DEFAULT_VISA = "eb2_niw"
# One thread avoids a crash on Macs when PyTorch is loaded in the same program.
faiss.omp_set_num_threads(1)


class FaissStore:
    """Exact inner-product search. That is fast enough for thousands of passages."""

    def __init__(self, vectors: np.ndarray, chunks: list[Chunk]):
        self.chunks = chunks
        self.index = faiss.IndexFlatIP(vectors.shape[1])
        self.index.add(vectors)

    def search(self, query_vector: np.ndarray, k: int, collections: set[str] | None = None,
               visa: str | None = None) -> list[tuple[Chunk, float]]:
        """The k closest passages, optionally from some collections or about one visa type only."""
        # With a filter, look at everything first and then keep the matching ones.
        depth = len(self.chunks) if collections or visa else min(k, len(self.chunks))
        scores, positions = self.index.search(query_vector.reshape(1, -1), depth)
        hits = [(self.chunks[p], float(s)) for s, p in zip(scores[0], positions[0]) if p >= 0]
        return [h for h in hits if (not collections or h[0].source.get("collection") in collections)
                and (not visa or visa in h[0].source.get("visas", [DEFAULT_VISA]))][:k]

    def save(self, folder: Path, stamp: str) -> None:
        """Write the index and the passages. Only official guidance is ever saved."""
        folder.mkdir(parents=True, exist_ok=True)
        # FAISS gives bytes here, which avoids trouble with spaces or accents in folder names.
        (folder / "guidance.faiss").write_bytes(faiss.serialize_index(self.index).tobytes())
        content = {"stamp": stamp, "chunks": [c.to_dict() for c in self.chunks]}
        (folder / "guidance.json").write_text(json.dumps(content, default=str), encoding="utf-8")

    @classmethod
    def load(cls, folder: Path, stamp: str) -> "FaissStore | None":
        """Read a saved index, or return None if it is missing, damaged or out of date."""
        try:
            content = json.loads((folder / "guidance.json").read_text(encoding="utf-8"))
            if content["stamp"] != stamp:
                return None
            store = cls.__new__(cls)
            store.chunks = [Chunk(**c) for c in content["chunks"]]
            store.index = faiss.deserialize_index(np.frombuffer((folder / "guidance.faiss").read_bytes(), dtype="uint8"))
            return store if store.index.ntotal == len(store.chunks) else None
        except (OSError, ValueError, KeyError, RuntimeError):
            return None
