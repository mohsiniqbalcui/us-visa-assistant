"""Finds text in a document that tries to give orders to an AI, and takes it out of what the AI reads.

Plain functions only: text in, text and warnings out. The patterns are in resources/guard.yaml.
The fixed rules read the full visible text, because a rule cannot be talked into anything. Only the AI gets the shorter text.
A pattern list never catches every wording. That is why the AI also has no way to change a mark (see agents/).
"""
import re
import unicodedata
from functools import lru_cache

# What stands in the place of a removed sentence, so the AI and the reader see that something was there.
REMOVED = "[removed]"
# Characters that nobody sees. The two joiners are normal in Arabic, Persian or Hindi, so they only go between Latin letters.
INVISIBLE = re.compile("[\u200b\u2060\ufeff\u00ad\u180e]|(?<=[A-Za-z])[\u200c\u200d]+(?=[A-Za-z])")
# These turn the reading direction around, so a person and a computer read different words.
DIRECTION = re.compile("[\u202a-\u202e\u2066-\u2069]")
# A second, invisible alphabet. Apart from three flags, it has no honest use in a document.
FLAG = re.compile("\U0001f3f4[\U000e0020-\U000e007f]+")
TAGS = re.compile("[\U000e0000-\U000e007f]+")
# How much of a removed text is shown to the reviewer.
SHOWN = 300
# These only ask the reviewer to look at the original. The text was kept, and nobody is accused of a trick.
ONLY_NOTES = ("scan", "unsure", "picture", "scans_left_out")


def alert(kind: str, text: str) -> dict:
    """One warning for the reviewer. kind picks the explanation on screen."""
    return {"kind": kind, "text": " ".join(text.split())[:SHOWN]}


def tricks(alerts: list[dict]) -> list[dict]:
    """The warnings about text that was kept away, without the plain notes."""
    return [a for a in alerts if a["kind"] not in ONLY_NOTES]


def clean(text: str) -> tuple[str, list[dict]]:
    """Take out characters that nobody can see. Warn only when they carried a message or turned words around."""
    alerts = []
    text = FLAG.sub("", text)
    for hidden in TAGS.findall(text):
        # Each of these characters is a normal letter, moved up by a fixed number.
        alerts.append(alert("invisible_letters", "".join(chr(ord(c) - 0xE0000) for c in hidden if 0xE0020 <= ord(c) < 0xE007F)))
    if re.search("[\u202d\u202e]", text):
        line = next(x for x in text.splitlines() if re.search("[\u202d\u202e]", x))
        alerts.append(alert("direction", DIRECTION.sub("", line)))
    return INVISIBLE.sub("", DIRECTION.sub("", TAGS.sub("", text))), alerts


@lru_cache
def _patterns() -> tuple[list[re.Pattern], dict]:
    """The compiled patterns and the table of lookalike letters."""
    from app.resources import load
    words = load("guard")
    return [re.compile(p, re.I) for p in words["instructions"]], str.maketrans(words["lookalikes"]["from"], words["lookalikes"]["to"])


def fold(text: str) -> str:
    """The same text with plain Latin letters and spaces. Every character keeps its place, so positions stay valid."""
    plain = [n if len(n := unicodedata.normalize("NFKC", c)) == 1 else c for c in text]
    return re.sub(r"\s", " ", "".join(plain).translate(_patterns()[1]))


def find_instructions(text: str) -> list[tuple[int, int]]:
    """Where the sentences stand that give orders to an AI, in order and without overlaps."""
    folded, spans = fold(text), []
    for pattern in _patterns()[0]:
        for match in pattern.finditer(folded):
            # Widen the find to its whole sentence, or to its lines when there is no full stop.
            before = max(text.rfind("\n", 0, match.start()) + 1,
                         max((m.end() for m in re.finditer(r"[.!?]\s", text[max(0, match.start() - 400):match.start()])), default=0)
                         + max(0, match.start() - 400))
            after = re.compile(r"[.!?](?=\s|$)|\n|$").search(text, match.end())
            spans.append((before, after.end() if after.group() != "\n" else after.start()))
    joined = []
    for start, end in sorted(spans):
        if joined and start <= joined[-1][1]:
            joined[-1] = (joined[-1][0], max(end, joined[-1][1]))
        else:
            joined.append((start, end))
    return joined


def instruction_alerts(text: str) -> list[dict]:
    """A warning for each visible sentence that gives orders to an AI."""
    return [alert("instruction", text[start:end]) for start, end in find_instructions(text)]


def for_ai(text: str) -> str:
    """The text that an AI may read: without invisible characters and without orders. Every agent uses this for outside text."""
    text = clean(text)[0]
    for start, end in reversed(find_instructions(text)):
        text = text[:start] + REMOVED + text[end:]
    return text
