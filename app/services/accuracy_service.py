"""Tests the evidence checker on made-up candidates and counts what it gets right.

Run it in Terminal with: .venv/bin/python -m app.services.accuracy_service
"""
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


def compare(profile: dict) -> list[dict]:
    """One row for each expected claim, and one for each finding nobody expected."""
    findings, rows = check_profile(profile), []
    for criterion, status, words in profile["expected"]:
        # Take each finding only once, so two jobs cannot be answered by the same line.
        hit = next((f for f in findings if f["criterion"] == criterion and words.lower() in f["text"].lower()), None)
        if hit:
            findings.remove(hit)
        rows.append({"profile": profile["name"], "set": profile["set"], "criterion": criterion, "claim": hit["text"] if hit else words,
                     "expected": status, "got": hit["status"] if hit else "not_found"})
    rows += [{"profile": profile["name"], "set": profile["set"], "criterion": f["criterion"], "claim": f["text"],
              "expected": "no_claim", "got": f["status"]} for f in findings]
    return rows


def measure(rows: list[dict]) -> dict:
    """The counts behind the accuracy page."""
    expected = [r for r in rows if r["expected"] != "no_claim"]
    found = [r for r in expected if r["got"] != "not_found"]
    return {"expected": len(expected), "found": len(found), "right": sum(r["got"] == r["expected"] for r in expected),
            "extra": len(rows) - len(expected),
            # The dangerous mistake: the app says proven and a careful person would not.
            "false_proven": sum(r["got"] == "proven" and r["expected"] != "proven" for r in rows)}


def run(which: str | None = None) -> tuple[dict, list[dict]]:
    """Test every candidate, or only those of one set."""
    rows = [row for p in profiles() if which in (None, p["set"]) for row in compare(p)]
    return measure(rows), rows


if __name__ == "__main__":
    import sys
    # An optional word, "tuning" or "check", limits the test to one set.
    for part in sys.argv[1:] or ["tuning", "check"]:
        numbers, rows = run(part)
        print(part, numbers)
        for row in rows:
            if row["got"] != row["expected"]:
                print(f"  {row['profile']}: {row['criterion']}, expected {row['expected']}, got {row['got']}: {row['claim'][:80]}")
