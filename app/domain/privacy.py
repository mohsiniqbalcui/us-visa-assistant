"""Finds personal details in a text and puts a neutral word in their place, before a language model reads it.

Plain functions only. The candidate's name stays readable, so the model can tell whose document it reads. Other people are hidden.
Each detail gets its own marker, such as [id-number-1]. When the model quotes a marker, the app puts the real words back.
"""
import re
from collections import Counter

from app.domain.evidence import candidate_name

_DATE = r"(?:\d{1,2}[./ -]{1,2}(?:\d{1,2}|[A-Za-z]{3,9})[.,/ -]{1,2}\d{2,4}|[A-Za-z]{3,9}\.? \d{1,2}(?:st|nd|rd|th)?,? \d{4}|\d{4}-\d{2}-\d{2}|\d{4})"
_STREET = r"(?:Street|St|Avenue|Ave|Road|Rd|Boulevard|Blvd|Lane|Ln|Drive|Dr|Court|Ct|Terrace|Highway|Hwy)"

# In this order, because a passport number could also look like a phone number.
# When a pattern has a group called "value", only that part is hidden and the words around it stay.
PATTERNS = {
    "email": re.compile(r"\S+@\S+\.\S+"),
    "link": re.compile(r"(?:https?://|www\.)\S+"),
    "ssn": re.compile(r"\b\d{3}-\d{2}-\d{4}\b"),
    "alien-number": re.compile(r"\bA[-# ]{0,2}\d{8,9}\b"),
    "receipt-number": re.compile(r"\b(?:EAC|WAC|LIN|SRC|MSC|IOE|NBC|YSC)[- ]?\d{10}\b"),
    "id-number": re.compile(r"\b(?:passport|national id|civil id|identity card|id card|iqama|driver'?s licen[cs]e|tax id|social security|ssn)\b"
                            r"[ \t]*(?:number|no\.?|num\.?|#)?[ \t]*[:#-]?[ \t]*(?P<value>(?=(?:[A-Z-]*\d){4})[A-Z0-9][A-Z0-9-]{5,19})\b", re.I),
    "birth-date": re.compile(rf"\b(?:date of birth|birth date|birthday|d\.?o\.?b\.?|born(?: on| in)?)[ \t]*[:-]?[ \t]*(?P<value>{_DATE})\b", re.I),
    # These only count with a colon, as in a form, because "nationality" alone is a normal word.
    "personal": re.compile(r"\b(?:place of birth|nationality|citizenship|marital status|gender|sex|religion|father'?s name|mother'?s name|spouse)"
                           r"[ \t]*:[ \t]*(?P<value>[^\n;|]{1,60})", re.I),
    "address": re.compile(r"\baddress[ \t]*:[ \t]*(?P<value>[^\n]{3,120})|\bP\.? ?O\.? Box \d+", re.I),
    # A street without the word "address" needs its capital letters, or "2 papers on the road" would match.
    "street": re.compile(rf"\b(?!(?:19|20)\d\d\b)\d{{1,5}}[A-Za-z]? (?:[A-Z][\w'.-]* ){{1,4}}{_STREET}\b(?:\.?,? (?:Apt|Unit|Suite|Flat)\.? ?\w+)?"),
    "phone": re.compile(r"(?<!\w)\+?\(?\d[\d\s().-]{8,}\d(?!\w)"),
    # Other people, such as the writer of a letter, are only found by their title.
    "person": re.compile(r"\b(?:Dr|Prof|Professor|Mr|Mrs|Ms|Miss)\b\.? (?:[A-Z]\. ?)?(?P<value>[A-Z][\w'’-]+(?: [A-Z][\w'’-]+){0,2})"),
}


def is_phone(value: str) -> bool:
    """A phone number has nine digits or more. A range such as 2016 - 2021 is not one."""
    return not re.fullmatch(r"\s*(19|20)\d\d\s*[-.]+\s*(19|20)\d\d\s*", value) and len(re.sub(r"\D", "", value)) >= 9


def known_name(resume: str) -> str:
    """The candidate's name: the first line of the resume, or a line such as "Name: Lena Hartwig"."""
    labelled = re.search(r"^\s*(?:full )?name\s*:\s*(.+)$", resume, flags=re.I | re.M)
    return candidate_name(resume) or (candidate_name(labelled.group(1)) if labelled else "")


class Hider:
    """Hides the details of one request and can put them back into the reply. Make a new one for each request.

    names are the candidates, whose own names are not hidden.
    """

    def __init__(self, names: list[str] = ()):
        self.surnames = {n.split()[-1].lower() for n in names if n}
        self.originals: dict[str, str] = {}  # marker -> the real words, in the order they were found

    def _marker(self, kind: str, value: str) -> str:
        """The marker for one detail. The same words always get the same marker, so the model can still connect them."""
        for marker, original in self.originals.items():
            if original == value and marker.startswith(f"[{kind}-"):
                return marker
        marker = f"[{kind}-{sum(m.startswith(f'[{kind}-') and m[len(kind) + 2:-1].isdigit() for m in self.originals) + 1}]"
        self.originals[marker] = value
        return marker

    def _hide(self, kind: str, pattern: re.Pattern, text: str) -> str:
        def replace(match: re.Match) -> str:
            part = "value" if match.groupdict().get("value") else 0
            value = match.group(part)
            if kind == "phone" and not is_phone(value):
                return value
            # "Ms Hartwig" can be the candidate, and that name stays.
            if kind == "person" and value.split()[-1].lower() in self.surnames:
                return match.group(0)
            before, after = text[match.start():match.start(part)], text[match.end(part):match.end()]
            return before + self._marker(kind, value) + after
        return pattern.sub(replace, text)

    def hide(self, text: str) -> str:
        """The text as the model may see it."""
        for kind, pattern in PATTERNS.items():
            text = self._hide(kind, pattern, text)
        return text

    def restore(self, value):
        """Put the real words back into a reply. Works on texts, lists and dictionaries."""
        if isinstance(value, str):
            # The last marker may hold an earlier one, such as a phone number inside an address.
            for marker, original in reversed(self.originals.items()):
                value = value.replace(marker, original)
            return value
        if isinstance(value, list):
            return [self.restore(v) for v in value]
        if isinstance(value, dict):
            return {k: self.restore(v) for k, v in value.items()}
        return value

    def counts(self) -> dict[str, int]:
        """How many different details of each kind were hidden."""
        return dict(Counter(re.sub(r"-\d+\]$", "", marker)[1:] for marker in self.originals))
