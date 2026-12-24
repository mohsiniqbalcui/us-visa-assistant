"""The assessment rules. Plain functions only: answers in, result out. No LLM, no screens, no files.

This is the Python version of rules.js from the earlier profile check page. In a KMM app this folder
is what would move to commonMain. The parts of each test come from USCIS guidance. The points,
cut-offs and the "half must be documented" rule are our own guesses and are labelled so on screen.
"""

# Points for each single-choice answer: 2 = good, 1 = partly there, 0 = a gap.
POINTS = {
    "fit": {"same": 2, "related": 1, "different": 0},
    "specific": {"projects": 2, "area": 1, "title": 0},
    "reach": {"nation": 2, "region": 2, "unsure": 1, "employer": 0, "teaching": 0},
    "proof": {"independent": 2, "own": 1, "none": 0},
    "plan": {"detailed": 2, "draft": 1, "none": 0},
    "progress": {"results": 2, "started": 1, "idea": 0},
    "interest": {"written": 2, "informal": 1, "none": 0},
    "letters": {"independent": 2, "colleagues": 1, "none": 0},
}
# Which part of the test each claim belongs to.
AREA_OF = {"eb2": "eb2", "specific": "p1", "reach": "p1", "proof": "p1", "fit": "p2", "record": "p2",
           "plan": "p2", "progress": "p2", "interest": "p2", "letters": "p2", "waiver": "p3"}
AREAS = ("eb2", "p1", "p2", "p3")
# Questions that need an answer before anything is assessed. Tick-all questions may be left empty.
REQUIRED = ("degree", "years", "fit", "profession", "stem", "specific", "reach", "proof",
            "plan", "progress", "interest", "letters", "birth")


def missing_answers(a: dict) -> list[str]:
    """List the required questions that have no answer yet."""
    return [q for q in REQUIRED if not a.get(q)]


def points(a: dict, question: str) -> int:
    """Score one single-choice question. No answer counts as 0."""
    return POINTS[question].get(a.get(question), 0)


def record_points(a: dict) -> int:
    """Turn the ticked track-record items into 0, 1 or 2 points."""
    count = len(a.get("record") or [])
    return 2 if count >= 3 else 1 if count >= 1 else 0


def waiver_reasons(a: dict) -> int:
    """Count reasons for the waiver. A worker shortage never counts by itself."""
    return len([r for r in a.get("waiver") or [] if r != "shortage"])


def has_advanced_degree(a: dict) -> bool:
    """A master's, a doctorate, or a bachelor's plus 5 years in the specialty."""
    return a.get("degree") in ("doctorate", "masters") or (
        a.get("degree") == "bachelors" and a.get("years") in ("5to9", "10plus") and a.get("fit") != "different")


def needs_exceptional(a: dict) -> bool:
    """Only ask about exceptional ability when the degree route does not clearly work."""
    return bool(a.get("degree")) and (
        not has_advanced_degree(a) or (bool(a.get("profession")) and a["profession"] != "yes"))


def strong_stem(a: dict) -> bool:
    """An advanced degree together with work in a critical technology."""
    return a.get("stem") == "critical" and a.get("degree") in ("doctorate", "masters")


def eligibility(a: dict) -> dict:
    """Gate: does the person qualify for EB-2 at all, before the waiver is looked at?"""
    degree = has_advanced_degree(a)
    met = len(a.get("exceptional") or []) if needs_exceptional(a) else 0
    if degree and a.get("profession") == "yes":
        level, why = "strong", "eb2Degree"
    elif met >= 4 and a.get("fit") != "different":
        level, why = "strong", "eb2Exceptional"
    elif met >= 3 and a.get("fit") != "different":
        level, why = "partial", "eb2ExceptionalEdge"
    elif degree and a.get("profession") == "unsure":
        level, why = "partial", "eb2Occupation"
    else:
        level, why = "weak", "eb2None"
    return {"level": level, "why": why, "score": None, "max": None}


def prong1(a: dict) -> dict:
    """Importance of the proposed work. Up to 6 points."""
    p = [points(a, q) for q in ("specific", "reach", "proof")]
    score = sum(p)
    # Benefit to one employer, or classroom teaching alone, is not enough whatever else is true.
    if p[1] == 0:
        level = "weak"
    elif score >= 5:
        level = "strong"
    else:
        level = "partial" if score >= 3 and p[0] > 0 else "weak"
    return {"level": level, "why": "p1Reach" if p[1] == 0 else "p1Points", "score": score, "max": 6}


def prong2(a: dict) -> dict:
    """Is this person well positioned to do the work? Up to 12 points."""
    # USCIS calls an advanced STEM degree tied to a critical technology an especially positive factor.
    bonus = 1 if strong_stem(a) and a.get("fit") == "same" else 0
    score = min(12, bonus + points(a, "fit") + record_points(a)
                + sum(points(a, q) for q in ("plan", "progress", "interest", "letters")))
    solid = record_points(a) > 0 and points(a, "plan") > 0
    level = "strong" if score >= 9 and solid else "partial" if score >= 5 else "weak"
    return {"level": level, "why": "p2Bonus" if bonus else "p2Points", "score": score, "max": 12}


def prong3(a: dict, p1: dict, p2: dict) -> dict:
    """On balance, does waiving the job offer help the United States?"""
    both_strong = p1["level"] == p2["level"] == "strong"
    stem = strong_stem(a) and both_strong
    total = waiver_reasons(a) + (1 if stem else 0)
    level = "strong" if total >= 2 else "partial" if total == 1 else "weak"
    # Officers only reach prong 3 after the first two are met, so it cannot be strong before then.
    blocked = level == "strong" and not both_strong
    return {"level": "partial" if blocked else level,
            "why": "p3Blocked" if blocked else "p3Stem" if stem else "p3Points",
            "score": min(total, 2), "max": 2}


def strong_claims(a: dict) -> list[str]:
    """The claims this person answers strongly on. These are the ones that need documents."""
    claims = ["eb2"] if eligibility(a)["level"] == "strong" else []
    claims += [q for q in POINTS if points(a, q) == 2]
    if record_points(a) == 2:
        claims.append("record")
    if waiver_reasons(a) >= 2:
        claims.append("waiver")
    return claims


def limit_by_documents(area: str, result: dict, claims: list[str], documented: set[str]) -> dict:
    """A part is only "strong" when at least half of its strong claims have a document (our guess)."""
    mine = [c for c in claims if AREA_OF[c] == area]
    backed = [c for c in mine if c in documented]
    if result["level"] == "strong" and mine and len(backed) * 2 < len(mine):
        return {**result, "level": "partial", "why": "notDocumented"}
    return result


def find_gaps(a: dict) -> list[dict]:
    """List what is missing, most serious first. Each key matches a text in questionnaire.yaml."""
    gaps = []

    def add(key: str, area: str, severity: int, claim: str):
        gaps.append({"key": key, "area": area, "severity": severity, "claim": claim})

    # EB-2 gaps.
    why = eligibility(a)["why"]
    if why == "eb2None":
        wrong_job = a.get("profession") == "no" and has_advanced_degree(a)
        add("occupationNo" if wrong_job else "eb2None", "eb2", 3, "eb2")
    elif why == "eb2Occupation":
        add("occupationUnsure", "eb2", 2, "eb2")
    elif why == "eb2ExceptionalEdge":
        add("exceptionalEdge", "eb2", 2, "eb2")
    # Single-choice questions with fewer than 2 points.
    for q in ("specific", "reach", "proof", "fit", "plan", "progress", "interest", "letters"):
        value = points(a, q)
        if value == 2:
            continue
        key = q
        if q == "reach":
            key = "reachTeaching" if a.get("reach") == "teaching" else "reachUnsure" if value == 1 else "reach"
        add(key, AREA_OF[q], 3 if q == "reach" and value == 0 else 2 - value, q)
    # Track record and waiver reasons.
    if record_points(a) < 2:
        add("record", "p2", 2 - record_points(a), "record")
    if waiver_reasons(a) < 2:
        add("waiver", "p3", 2 - waiver_reasons(a), "waiver")
    if "shortage" in (a.get("waiver") or []):
        add("shortage", "p3", 1, "waiver")
    return sorted(gaps, key=lambda g: -g["severity"])


def attorney_flags(a: dict) -> list[str]:
    """Points that need legal interpretation, so the app names them and does not decide them."""
    flags = []
    if a.get("profession") == "unsure":
        flags.append("occupationUnsure")
    if eligibility(a)["why"] in ("eb2Exceptional", "eb2ExceptionalEdge"):
        flags.append("exceptional")
    return flags + list(a.get("history") or [])


def contradictions(a: dict, endeavor: str = "", cv_degree: str | None = None) -> list[str]:
    """Answers that do not fit together, or do not fit the resume."""
    found = []
    if a.get("degree") in ("bachelors", "masters", "doctorate") and a.get("years") == "na":
        found.append("degreeYears")
    if a.get("degree") == "none" and a.get("years") not in (None, "na"):
        found.append("noDegreeYears")
    if a.get("progress") == "results" and a.get("plan") == "none":
        found.append("resultsNoPlan")
    if a.get("reach") in ("nation", "region") and a.get("proof") == "none":
        found.append("reachNoProof")
    if a.get("specific") == "projects" and len(endeavor.split()) < 25:
        found.append("specificShort")
    if a.get("reach") == "employer" and "self" in (a.get("waiver") or []):
        found.append("selfEmployer")
    if cv_degree and a.get("degree") and cv_degree != a["degree"]:
        found.append("cvDegree")
    return found


def readiness(areas: dict, flags: list[str]) -> str:
    """The overall label. All four parts are required, so the weakest one decides."""
    levels = {k: v["level"] for k, v in areas.items()}
    # Anything weak, or any prong only partly there, means build first.
    if "weak" in levels.values() or any(levels[k] != "strong" for k in ("p1", "p2", "p3")):
        return "develop"
    # The prongs hold up, but a legal question or the EB-2 gate still needs a lawyer.
    if flags or levels["eb2"] != "strong":
        return "attorney"
    return "ready"


def evaluate(a: dict, documented: set[str] = frozenset()) -> dict:
    """Run every rule. documented holds the claims that have at least one confirmed document."""
    claims = strong_claims(a)
    eb2 = limit_by_documents("eb2", eligibility(a), claims, documented)
    p1 = limit_by_documents("p1", prong1(a), claims, documented)
    p2 = limit_by_documents("p2", prong2(a), claims, documented)
    p3 = limit_by_documents("p3", prong3(a, p1, p2), claims, documented)
    areas = {"eb2": eb2, "p1": p1, "p2": p2, "p3": p3}
    flags = attorney_flags(a)
    return {"readiness": readiness(areas, flags), "areas": areas, "strengths": claims, "gaps": find_gaps(a),
            "flags": flags, "undocumented": [c for c in claims if c not in documented]}
