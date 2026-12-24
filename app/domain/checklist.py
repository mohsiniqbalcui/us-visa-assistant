"""The checklist rules for every visa type. Plain functions only: answers in, result out. No LLM, no screens.

The items come from the regulations and are listed in resources/visas.yaml. In a KMM app this file moves to commonMain.
A finished checklist never means that a petition will succeed. It only shows what is still missing.
"""

# The answers a person can give for one item. "doc" means yes, and a document proves it.
ANSWERS = ("no", "yes", "doc")
HAS = ("yes", "doc")
# All results, from nothing answered to everything documented.
STATES = ("not_started", "missing", "open", "claimed", "documented")


def group_items(group: dict) -> list[dict]:
    """The items of one group, with the one that can replace the whole group first."""
    return ([group["instead"]] if group.get("instead") else []) + group["items"]


def item_ids(visa: dict) -> list[str]:
    """Every item id of one visa type."""
    return [item["id"] for group in visa.get("groups", []) for item in group_items(group)]


def check_group(group: dict, answers: dict) -> dict:
    """Is this group met, still open, or missing something?"""
    ids = [item["id"] for item in group["items"]]
    need = len(ids) if group["need"] == "all" else group["need"]
    met = [i for i in ids if answers.get(i) in HAS]
    proven = [i for i in ids if answers.get(i) == "doc"]
    unanswered = [i for i in ids if answers.get(i) not in ANSWERS]
    # One special item, such as a major award, can stand in for the whole group.
    instead = answers.get(group["instead"]["id"]) if group.get("instead") else None
    if instead == "doc" or len(proven) >= need:
        state = "documented"
    elif instead == "yes" or len(met) >= need:
        state = "claimed"
    elif len(met) + len(unanswered) >= need:
        # The open answers could still be enough.
        state = "open"
    else:
        state = "missing"
    return {"title": group["title"], "state": state, "need": need, "met": len(met), "proven": len(proven), "of": len(ids),
            "instead": instead in HAS}


def next_steps(group: dict, result: dict, answers: dict) -> list[dict]:
    """What to do for one group: get what is missing, then add documents for what is claimed."""
    if result["state"] == "documented":
        return []
    steps = []
    if result["state"] != "claimed":
        # When every item is needed, name each "no". Otherwise say how many more are needed.
        if result["need"] == result["of"]:
            steps += [{"kind": "missing", "item": i} for i in group["items"] if answers.get(i["id"]) == "no"]
        elif result["state"] == "missing":
            steps.append({"kind": "more", "count": result["need"] - result["met"], "group": group["title"]})
    steps += [{"kind": "document", "item": i} for i in group_items(group) if answers.get(i["id"]) == "yes"]
    return steps


def evaluate(visa: dict, answers: dict) -> dict:
    """Run the whole checklist of one visa type."""
    groups = [check_group(g, answers) for g in visa["groups"]]
    states = {g["state"] for g in groups}
    if not any(answers.get(i) in ANSWERS for i in item_ids(visa)):
        state = "not_started"
    else:
        # Every group is required, so the weakest one decides.
        state = next(s for s in ("missing", "open", "claimed", "documented") if s in states)
    steps = [step for group, result in zip(visa["groups"], groups) for step in next_steps(group, result, answers)]
    # Missing items come before documents.
    return {"state": state, "groups": groups, "steps": sorted(steps, key=lambda s: s["kind"] == "document")}
