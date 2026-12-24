"""Splits text into passages small enough for the embedding model."""
import re
from dataclasses import asdict, dataclass

# all-MiniLM-L6-v2 reads at most 256 word pieces, so guidance passages stay near 150 words.
GUIDANCE_WORDS = 150
# Resume passages are shorter, because each bullet point usually makes one claim.
RESUME_WORDS = 30


@dataclass
class Chunk:
    """One passage, together with where it came from."""
    id: str
    text: str
    section: str
    source: dict

    def to_dict(self) -> dict:
        return asdict(self)


def split_long(paragraph: str, limit: int) -> list[str]:
    """Cut a long paragraph at sentence ends. A single huge sentence is cut by words."""
    parts, current = [], []
    for sentence in re.split(r"(?<=[.;!?])\s+", paragraph):
        words = sentence.split()
        while len(words) > limit:
            if current:
                parts.append(" ".join(current))
                current = []
            parts.append(" ".join(words[:limit]))
            words = words[limit:]
        if len(current) + len(words) > limit:
            parts.append(" ".join(current))
            current = []
        current += words
    return [p for p in parts + [" ".join(current)] if p]


def pack(paragraphs: list[str], limit: int) -> list[str]:
    """Join short paragraphs until the limit is reached, so a list stays with its introduction."""
    packed, current, size = [], [], 0
    for paragraph in paragraphs:
        for piece in split_long(paragraph, limit) if len(paragraph.split()) > limit else [paragraph]:
            length = len(piece.split())
            if current and size + length > limit:
                packed.append("\n".join(current))
                current, size = [], 0
            current.append(piece)
            size += length
    return packed + (["\n".join(current)] if current else [])


def chunk_guidance(body: str, source: dict, prefix: str) -> list[Chunk]:
    """Split an official source by its section headings, then by size."""
    chunks = []
    for block in re.split(r"^# ", body, flags=re.M)[1:]:
        section, _, rest = block.partition("\n")
        lines = [line.strip() for line in rest.splitlines() if line.strip()]
        for piece in pack(lines, GUIDANCE_WORDS):
            chunks.append(Chunk(f"{prefix}-{len(chunks) + 1}", piece, section.strip(), source))
    return chunks


def chunk_resume(text: str, filename: str) -> list[Chunk]:
    """Split an uploaded document into short passages, line by line."""
    lines = [re.sub(r"\s+", " ", line).strip(" •·-*\t") for line in text.splitlines()]
    pieces = pack([line for line in lines if len(line) > 2], RESUME_WORDS)
    return [Chunk(f"{filename}#{i + 1}", piece, filename, {"title": filename}) for i, piece in enumerate(pieces)]
