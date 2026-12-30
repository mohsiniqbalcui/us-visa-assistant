"""Reads the small job market summary that the Databricks notebook writes. The full official files never reach the app."""
import json
from functools import lru_cache
from pathlib import Path

from app.config import ROOT

# The notebook databricks/job_market_insights.py writes this file. Replace it to refresh the page.
SUMMARY = ROOT / "app" / "resources" / "job_market.json"
VERSION = 1
PROGRAMS = ("perm", "lca")


@lru_cache
def read_summary(path: Path = SUMMARY) -> dict | None:
    """The summary, or None when there is none yet or when it has another shape than this version of the app knows."""
    try:
        found = json.loads(path.read_text(encoding="utf-8"))
        usable = found["version"] == VERSION and all(found["programs"][p]["occupations"] and found["programs"][p]["all"] for p in PROGRAMS)
    except (OSError, ValueError, KeyError, TypeError):
        return None
    return found if usable else None


def occupations(summary: dict, program: str) -> dict[str, dict]:
    """The occupations of one program by their code, largest first."""
    return {o["soc_code"]: o for o in summary["programs"][program]["occupations"]}


def share_certified(decisions: dict[str, int]) -> float | None:
    """Certified cases as a part of all decisions, without those that the employer took back."""
    decided = decisions.get("certified", 0) + decisions.get("denied", 0)
    return decisions.get("certified", 0) / decided if decided else None
