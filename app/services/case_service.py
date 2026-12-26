"""One candidate's case: runs the check, finds the official text for each point, and scores it."""
from collections.abc import Callable
from functools import lru_cache
from pathlib import Path

from app.domain import match_score
from app.rag.ingestion import read_source
from app.resources import load
from app.services.checklist_service import all_visas
from app.workflows.evidence_graph import build_graph


def criteria() -> dict:
    """Every point the checker knows, by its id."""
    return load("criteria")["criteria"]


def paths() -> dict:
    """The visas that are compared. EB-1A and O-1A take their groups from visas.yaml, so they exist only once."""
    visas = all_visas()
    return {key: {**path, "name": visas[key]["name"], "groups": path.get("groups") or visas[key]["groups"]}
            for key, path in load("criteria")["paths"].items()}


def check_case(documents: list[dict], llm, on_step: Callable[[str], None] = lambda step: None) -> dict:
    """Run the agents on the uploaded files and report each finished step."""
    state = {"resume": "\n".join(d["text"] for d in documents if d["kind"] == "resume"),
             "documents": [{k: d[k] for k in ("name", "kind", "text")} for d in documents if d["kind"] != "resume"]}
    for update in build_graph(llm, criteria()).stream(dict(state), stream_mode="updates"):
        for step, values in update.items():
            state.update(values or {})
            on_step(step.removesuffix("_step"))
    return state


@lru_cache
def official_text(folder: Path, file: str, start: str) -> dict:
    """The line of an official source that starts with these words, and where it comes from."""
    source, body = read_source(folder / file)
    line = next(line for line in body.splitlines() if line.startswith(start))
    return {"text": line.removeprefix("- "), "title": source["short_title"], "url": source["url"], "accessed": str(source["accessed"])}


def sources_for(criterion: str, folder: Path) -> dict[str, dict]:
    """The official passage for one point, for each visa that uses it."""
    return {visa: official_text(folder, file, start) for visa, (file, start) in criteria()[criterion]["sources"].items()}


def scores(findings: list[dict]) -> dict:
    """The separate scores by visa, and next to them the combined one."""
    separate = match_score.score_all(paths(), findings)
    return {"separate": separate, "combined": match_score.combined(separate)}
