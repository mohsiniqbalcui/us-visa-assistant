"""Sorts an uploaded file by type and finds files that were added twice. Plain functions only: text in, answer out.

The type is a suggestion from fixed words. The person can always change it, and it never decides what a file proves.
"""
import hashlib
import re

from app.domain.evidence import candidate_name

# The first words of a file say most about its type.
TOP = 400
# Two files count as nearly the same when they share this part of their word groups. Our guess.
NEARLY = 0.8
GROUP = 4


def document_type(text: str, settings: dict, filename: str = "", claims: int = 0) -> str:
    """The most likely type, or "other" when the words do not say enough.

    claims is the number of different achievements in the text. Many of them below a name are the mark of a resume.
    """
    # The file name counts like a title, because people often write what the file is.
    top, points = f"{re.sub(r'[_.-]+', ' ', filename)}\n{text[:TOP]}", {}
    for name, kind in settings["types"].items():
        points[name] = 3 * sum(bool(re.search(p, top, flags=re.I)) for p in kind["title"]) + sum(bool(re.search(p, text, flags=re.I)) for p in kind["words"])
    if candidate_name(text) and claims > 1:
        points["resume"] += 3 + min(claims, 4)
    # A text about "I" and "my" is the person's own word, unless the writer recommends or confirms somebody.
    if own_voice(text) and not points["letter"]:
        points["plan"] += 8
    best = max(points, key=points.get)
    return best if points[best] >= settings["least_points"] else "other"


def own_voice(text: str) -> bool:
    """True when the writer speaks about themselves at least twice."""
    return len(re.findall(r"\bI\b(?!\.)|\b[Mm]y\b", text)) > 1


def part_of(kind: str, text: str, names: list[str], settings: dict) -> str:
    """Where a file belongs: resume, proof or own.

    An unknown file that speaks about the candidate by name comes from somebody else, so it is proof.
    Any other unknown file goes to own, because that never counts as proof.
    """
    if kind in settings["types"]:
        return settings["types"][kind]["part"]
    named = any(re.search(rf"\b{re.escape(n.split()[-1])}\b", text, flags=re.I) for n in names if n)
    return "proof" if named and not own_voice(text) else "own"


def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text.lower())


def fingerprint(text: str) -> str:
    """Equal for two files with the same words, also when one is a PDF and the other one a Word file."""
    return hashlib.sha256(" ".join(_words(text)).encode()).hexdigest()


def likeness(one: str, other: str) -> float:
    """How much two texts have in common, from 0 to 1. It compares groups of words, so the order counts too."""
    a, b = ({tuple(w[i:i + GROUP]) for i in range(max(1, len(w) - GROUP + 1))} for w in (_words(one), _words(other)))
    return len(a & b) / len(a | b) if a | b else 0.0


def find_twin(text: str, documents: list[dict]) -> tuple[str, str]:
    """The earlier file that is the same ("same") or nearly the same ("nearly"), and its name. Both are empty when there is none."""
    mark = fingerprint(text)
    for document in documents:
        if fingerprint(document["text"]) == mark:
            return "same", document["name"]
    closest = max(documents, key=lambda d: likeness(text, d["text"]), default=None)
    if closest and likeness(text, closest["text"]) >= NEARLY:
        return "nearly", closest["name"]
    return "", ""
