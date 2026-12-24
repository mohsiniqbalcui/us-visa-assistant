"""The agents. Each one is a workflow step with a single job, not an independent program."""
from functools import lru_cache
from pathlib import Path

PROMPTS = Path(__file__).resolve().parent.parent / "prompts"


@lru_cache
def prompt(name: str) -> str:
    """Read one prompt file from app/prompts."""
    return (PROMPTS / f"{name}.txt").read_text(encoding="utf-8")
