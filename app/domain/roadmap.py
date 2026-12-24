"""Turns gaps into a dated plan and lets people try out improvements. Plain functions only."""
from app.domain import rules

# Rough time for each gap, in months. These are our guesses, not USCIS figures.
MONTHS = {"weeks": 3, "weeks to months": 3, "months": 6, "months to years": 12}
# Reaching EB-2 itself usually means more study or more years of work, so it gets the longest band.
SLOWEST = {"eb2None": 18}
MILESTONES = (3, 6, 12, 18)
# The answer that closes each gap, used by the "what if" screen.
FIXES = {
    "eb2": {"degree": "masters", "profession": "yes"},
    "specific": {"specific": "projects"}, "reach": {"reach": "nation"}, "proof": {"proof": "independent"},
    "fit": {"fit": "same"}, "plan": {"plan": "detailed"}, "progress": {"progress": "results"},
    "interest": {"interest": "written"}, "letters": {"letters": "independent"},
    "record": {"record": ["articles", "grants", "used"]}, "waiver": {"waiver": ["unique", "benefit"]},
}


def build_plan(result: dict, gap_texts: dict) -> list[dict]:
    """One step per gap and one per undocumented claim, sorted by month and then by seriousness."""
    steps = [{"kind": "gap", "key": g["key"], "claim": g["claim"], "area": g["area"], "severity": g["severity"],
              "month": SLOWEST.get(g["key"], MONTHS[gap_texts[g["key"]]["time"]])} for g in result["gaps"]]
    steps += [{"kind": "document", "key": c, "claim": c, "area": rules.AREA_OF[c], "severity": 1, "month": 3}
              for c in result["undocumented"]]
    return sorted(steps, key=lambda s: (s["month"], -s["severity"]))


def months_to_wait(result: dict, plan: list[dict]) -> int:
    """The longest step among the parts that are not strong yet. 0 means no wait shows."""
    open_areas = {k for k, v in result["areas"].items() if v["level"] != "strong"}
    # A gap with severity 1 is only half open, so it does not set the overall wait unless it is all there is.
    serious = [s["month"] for s in plan if s["area"] in open_areas and s["severity"] >= 2]
    anything = [s["month"] for s in plan if s["area"] in open_areas]
    return max(serious or anything or [0])


def simulate(answers: dict, documented: set[str], closed: list[str]) -> dict:
    """Run the same rules as if the chosen claims were fixed and documented."""
    changed = dict(answers)
    for claim in closed:
        for question, value in FIXES[claim].items():
            # Tick-all answers keep what the person already has and add to it.
            changed[question] = sorted(set(answers.get(question) or []) | set(value)) if isinstance(value, list) else value
    return rules.evaluate(changed, set(documented) | set(closed))
