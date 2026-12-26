"""Loads the made-up candidates and runs the evidence rules on them."""
from functools import lru_cache
from pathlib import Path

import yaml

from app.domain.evidence import candidate_name, check_all, find_claims
from app.resources import load

PROFILES = Path(__file__).resolve().parent.parent.parent / "evaluation" / "test_profiles.yaml"


@lru_cache
def profiles() -> list[dict]:
    """The made-up candidates with their expected results."""
    return yaml.safe_load(PROFILES.read_text(encoding="utf-8"))


def check_profile(profile: dict) -> list[dict]:
    """Run the same rules as the app on one candidate. No AI is used, so every run gives the same result."""
    criteria = load("criteria")["criteria"]
    name = candidate_name(profile["resume"])
    return check_all(find_claims(profile["resume"], criteria), profile["documents"], criteria, name)
