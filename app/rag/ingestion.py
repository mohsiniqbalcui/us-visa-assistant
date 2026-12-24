"""Reads the official sources in knowledge_base and refuses any without a clear origin."""
import re
from pathlib import Path

import yaml

from app.rag.chunking import Chunk, chunk_guidance

NEEDED = ("title", "short_title", "authority", "collection", "url", "accessed", "status")


class SourceError(ValueError):
    """A knowledge base file does not say where it came from."""


def read_source(path: Path) -> tuple[dict, str]:
    """Split one Markdown file into its header and its text."""
    match = re.match(r"^---\n(.*?)\n---\n(.*)$", path.read_text(encoding="utf-8"), flags=re.S)
    header = yaml.safe_load(match.group(1)) if match else {}
    missing = [k for k in NEEDED if not header.get(k)]
    if missing:
        raise SourceError(f"{path.name}: {', '.join(missing)}")
    return header, match.group(2)


def load_sources(folder: Path) -> list[dict]:
    """The headers of all current sources. Superseded ones are kept on disk but not used."""
    headers = [read_source(p)[0] for p in source_files(folder)]
    return [h for h in headers if h["status"] == "current"]


def source_files(folder: Path) -> list[Path]:
    """Every source file, without the README."""
    return sorted(p for p in folder.rglob("*.md") if p.name != "README.md")


def load_guidance(folder: Path) -> list[Chunk]:
    """All passages from the current official sources."""
    chunks = []
    for number, path in enumerate(source_files(folder), start=1):
        header, body = read_source(path)
        if header["status"] == "current":
            chunks += chunk_guidance(body, header, f"S{number}")
    return chunks
