"""Which visa types are worth a look for one person, and how much time is left. Plain functions only: facts in, list out.

There is no score and no chance of approval here. A visa type lands in one of three groups, and every group has its reasons.
The groups and their order are our own guesses. In a KMM app this file moves to commonMain.
"""
import re
from datetime import date, timedelta

from app.domain.evidence import years_worked

# From "look at this first" down to "not now".
BANDS = ("first", "check", "later")
# A person on most work visas may have up to this long after the job ends, 8 CFR 214.1(l)(2).
GRACE_DAYS = 60
# From here on the screen asks the person to act now, or to plan. USCIS takes most extensions up to 6 months early.
URGENT_DAYS, SOON_DAYS = 60, 183
# The points of each list that a resume can speak about, by the ids in criteria.yaml.
EB1A = ("awards", "members", "press", "judge", "contributions", "articles", "exhibitions", "leading", "salary", "commercial")
O1A = ("awards", "members", "press", "judge", "contributions", "articles", "leading", "salary")
RESEARCH = ("awards", "members", "press", "judge", "contributions", "articles")
DENIAL = r"\b(not|never|no|don'?t|doesn'?t)\b"


def empty() -> dict:
    """The situation of a person who has told us nothing yet."""
    return {"status": "", "expiry": "", "job_end": "", "facts": [], "goals": [], "wish": "",
            # Which steps of the guide were reached or skipped, see journey.py.
            "reached": [], "skipped": []}


def read_wishes(wish: str, goals: dict) -> list[str]:
    """The goals that the person's own words speak about. A sentence such as "I do not want a company" is no wish for one."""
    found = []
    for sentence in re.split(r"[.;!?\n]+|\bbut\b", wish):
        denied = re.search(DENIAL, sentence, flags=re.I)
        found += [key for key, goal in goals.items() if (not denied or goal.get("denial") == "counts")
                  and any(re.search(p, sentence, flags=re.I) for p in goal["words"])]
    return [key for key in goals if key in found]


def record(claims: list[dict]) -> dict:
    """What the resume says, as far as the visa types need it. None of it is proof."""
    found = {c["criterion"] for c in claims}
    # Nothing here is compared with documents, so every claim has the same status.
    years = years_worked([{**c, "status": "missing"} for c in claims], ("missing",))
    return {"claims": found, "years": years}


def check_basis(rule: str, resume: dict | None) -> tuple[str, dict]:
    """Does the resume name what this visa type starts from? yes, part, no or unknown, with the numbers for the reason."""
    if rule == "none":
        return "yes", {}
    if resume is None:
        return "unknown", {}
    claims, years = resume["claims"], resume["years"]
    if rule == "advanced":
        return ("yes" if "advanced" in claims or ("bachelor" in claims and years >= 5) else "no"), {}
    if rule == "degree":
        return ("yes" if claims & {"advanced", "bachelor"} else "no"), {}
    if rule == "two_years":
        return ("yes" if years >= 2 else "no"), {"years": years}
    points, need = {"eb1a": (EB1A, 3), "o1a": (O1A, 3), "research": (RESEARCH, 2)}[rule]
    count = len(claims & set(points))
    return ("yes" if count >= need else "part" if count else "no"), {"count": count, "need": need}


def look_at(key: str, visa: dict, green: bool, situation: dict, resume: dict | None) -> dict:
    """One visa type: its group, and the reasons for and against it."""
    basis, numbers = check_basis(visa["basis"], resume)
    missing = [f for f in visa["needs"] if f not in situation["facts"]]
    gives = {goal: visa["gives"][goal] for goal in situation["goals"]}
    # The home residence rule stands in the way of H, L and every green card, and of a change to O-1 inside the US.
    held = "two_year" in situation["facts"] and situation["status"] == "j1"
    if basis == "no" or missing:
        band = "later"
    elif basis == "yes" and not held and "no" not in gives.values():
        band = "first"
    else:
        band = "check"
    return {"visa": key, "band": band, "green": green, "basis": basis, "numbers": numbers, "missing": missing, "gives": gives, "held": held}


def suggest(visas: dict, kinds: dict[str, str], situation: dict, resume: dict | None, same: str = "") -> list[dict]:
    """Every visa type except the one the person already has, best group first. kinds says which ones are green cards."""
    results = [look_at(key, visa, kinds[key] == "green_card", situation, resume) for key, visa in visas.items() if key != same]
    worth = {"yes": 2, "part": 1, "no": 0}
    # Inside a group, the visa type that gives more of the wished rights comes first. The order of paths.yaml breaks a tie.
    return sorted(results, key=lambda r: (BANDS.index(r["band"]), -sum(worth[g] for g in r["gives"].values()), r["basis"] != "yes"))


def clock(situation: dict, grace: bool, today: date) -> dict:
    """How much time is left. After a job ends, the earlier of the two dates counts."""
    days = [date.fromisoformat(situation["expiry"])] if situation["expiry"] else []
    ended = bool(situation["job_end"]) and grace
    if ended:
        days.append(date.fromisoformat(situation["job_end"]) + timedelta(days=GRACE_DAYS))
    if not days:
        return {"state": "unknown", "days": None, "deadline": None, "by_job": False}
    deadline = min(days)
    left = (deadline - today).days
    state = "past" if left < 0 else "urgent" if left <= URGENT_DAYS else "soon" if left <= SOON_DAYS else "time"
    return {"state": state, "days": left, "deadline": deadline, "by_job": ended and deadline == days[-1]}


def route(result: dict, inside: bool) -> list[str]:
    """The steps of a switch, as keys of the texts in strings.yaml."""
    if not result["green"]:
        steps = ["petition_change" if inside and not result["held"] else "petition", "wait" if inside and not result["held"] else "embassy"]
        return (["cap"] if result["visa"] == "h1b" else []) + steps
    first = ["labor"] if result["visa"] in ("eb2_perm", "eb3_professional", "eb3_skilled") else []
    filed = "i140_self" if result["visa"] in ("eb2_niw", "eb1a") else "i140"
    return first + [filed, "line", "inside_or_embassy" if inside else "embassy_green"] + (["keep_status"] if inside else [])
