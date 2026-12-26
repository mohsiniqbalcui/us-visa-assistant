"""The match scores: how far the evidence covers the points of each visa. Plain functions only.

A score counts evidence against a checklist. It is not a chance of approval, because an officer weighs the quality of
everything together. The points per status and the averages are our own guesses and are labelled so on screen.
"""
from app.domain.evidence import years_worked

# A proven point counts fully and a weak one half. A claim without a document counts nothing.
POINTS = {"proven": 1.0, "weak": 0.5, "missing": 0.0}
# Best first. "none" means that nobody claimed the point at all.
ORDER = ("proven", "weak", "missing", "none")
YEARS_NEEDED = 5


def best_status(findings: list[dict], criteria: list[str]) -> str:
    """The best status among the findings for some criteria."""
    found = {f["status"] for f in findings if f["criterion"] in criteria}
    return next((s for s in ORDER if s in found), "none")


def bachelor_and_years(findings: list[dict]) -> str:
    """A bachelor's degree only counts together with 5 years of work, so the weaker of the two decides."""
    degree = best_status(findings, ["bachelor"])
    if degree == "none":
        return "none"
    if years_worked(findings, ("proven",)) >= YEARS_NEEDED:
        work = "proven"
    elif years_worked(findings, ("proven", "weak")) >= YEARS_NEEDED:
        work = "weak"
    elif years_worked(findings, ("proven", "weak", "missing")) >= YEARS_NEEDED:
        work = "missing"
    else:
        work = "none"
    return max(degree, work, key=ORDER.index)


def score_path(groups: list[dict], links: dict, findings: list[dict]) -> dict:
    """The score of one visa: the average of its groups, from 0 to 100."""
    results, for_a_person = [], []
    for group in groups:
        items = []
        for item in group["items"]:
            if item["id"] not in links:
                # Nothing in a document can settle this point by itself, so it is not scored.
                for_a_person.append(item["text"])
                continue
            criteria = links[item["id"]]
            status = bachelor_and_years(findings) if criteria == ["bachelor", "experience"] else best_status(findings, criteria)
            items.append({"id": item["id"], "text": item["text"], "status": status})
        if group.get("instead"):
            for_a_person.append(group["instead"]["text"])
        if not items:
            continue
        need = len(items) if group["need"] == "all" else min(group["need"], len(items))
        # Only the best points count, so a third prize never makes up for a missing plan.
        points = sorted((POINTS.get(i["status"], 0.0) for i in items), reverse=True)[:need]
        results.append({"title": group["title"], "need": need, "items": items, "covered": sum(points) / need,
                        "proven": sum(i["status"] == "proven" for i in items)})
    score = round(100 * sum(g["covered"] for g in results) / len(results)) if results else 0
    return {"score": score, "groups": results, "for_a_person": for_a_person,
            "complete": sum(g["proven"] >= g["need"] for g in results)}


def score_all(paths: dict, findings: list[dict]) -> dict:
    """The separate score of every visa. paths holds "groups" and "items" for each one."""
    return {key: score_path(path["groups"], path["items"], findings) for key, path in paths.items()}


def combined(scores: dict) -> int:
    """One number for all visas together: their plain average. It never replaces the separate scores."""
    return round(sum(s["score"] for s in scores.values()) / len(scores)) if scores else 0
