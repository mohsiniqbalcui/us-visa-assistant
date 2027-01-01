"""The steps from a new visitor to a plan, and which of them are done. Plain functions only.

In a KMM app this file moves to commonMain, so every platform shows the same check marks.
"""

STEPS = ("account", "resume", "visa", "questions", "proof", "result", "plan")
# People can go on without these. They never block the next step.
OPTIONAL = ("account", "resume", "proof")


def states(done: set[str], skipped: set[str], steps: tuple[str, ...] = STEPS) -> dict[str, str]:
    """Each step as done, skipped, next or open. Exactly one step is next, until everything is finished."""
    result, found = {}, False
    for number, step in enumerate(steps):
        # Somebody who finished a later step has passed an optional one without it.
        passed = step in OPTIONAL and (step in skipped or any(later in done for later in steps[number + 1:]))
        if step in done:
            result[step] = "done"
        elif passed:
            result[step] = "skipped"
        else:
            result[step] = "open" if found else "next"
            found = True
    return result


def next_step(result: dict[str, str]) -> str | None:
    """The step to do now, or None when nothing is left."""
    return next((step for step, state in result.items() if state == "next"), None)


def neighbour(step: str, steps: tuple[str, ...], distance: int) -> str | None:
    """The step before (-1) or after (1) this one."""
    place = steps.index(step) + distance if step in steps else -1
    return steps[place] if 0 <= place < len(steps) else None


def topics(questions: list[dict], count: int, missing: list[str]) -> list[dict]:
    """For each topic of the questions: how many required ones are still open."""
    return [{"topic": n, "open": [q["id"] for q in questions if q["step"] == n and q["id"] in missing]} for n in range(count)]
