"""Turns text into numbers, so that similar meaning gives similar numbers."""
import logging
import re
import zlib

import numpy as np

log = logging.getLogger(__name__)


class SentenceTransformerEmbedder:
    """The real embedder. The model is downloaded once and then runs on this computer."""
    by_meaning = True

    def __init__(self, model_name: str):
        # Imported here because PyTorch takes a few seconds to load.
        from sentence_transformers import SentenceTransformer
        self.name = model_name
        self.model = SentenceTransformer(model_name, device="cpu")

    def encode(self, texts: list[str]) -> np.ndarray:
        """Normalised vectors, so an inner product in FAISS equals cosine similarity."""
        return np.asarray(self.model.encode(texts, normalize_embeddings=True, show_progress_bar=False), dtype="float32")


class WordMatchEmbedder:
    """Backup for when the model cannot be downloaded. It matches shared words, not meaning."""
    by_meaning = False
    name = "word-match"
    size = 2048
    common = frozenset("a an and are as at be by for from has have in is it its of on or that the their this to was "
                       "were will with not what which who does do how i my me can".split())

    def encode(self, texts: list[str]) -> np.ndarray:
        """Count words into a fixed number of slots, then normalise."""
        vectors = np.zeros((len(texts), self.size), dtype="float32")
        for row, text in enumerate(texts):
            for word in re.findall(r"[a-z0-9]+", text.lower()):
                if word not in self.common:
                    vectors[row, zlib.crc32(word[:6].encode()) % self.size] += 1.0
        norms = np.linalg.norm(vectors, axis=1, keepdims=True)
        return vectors / np.where(norms == 0, 1, norms)


def make_embedder(model_name: str):
    """Load the real model, or fall back to word matching and say so in the log and on screen."""
    try:
        return SentenceTransformerEmbedder(model_name)
    except Exception as error:  # the model library raises many types when offline
        log.warning("Embedding model %s is not available (%s). Using word matching.", model_name, error)
        return WordMatchEmbedder()
