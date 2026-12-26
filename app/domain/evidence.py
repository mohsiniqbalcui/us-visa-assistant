"""The evidence rules: which resume lines make a claim, and whether a document proves it.

Plain functions only: text in, findings out. No LLM, no screens, no files. In a KMM app this moves to commonMain.
The words to look for are in resources/criteria.yaml. What a document must show comes from the official text.
"Proven" only means that an uploaded document says the same. Nobody checks here whether a document is genuine.
"""
import hashlib
import re
from datetime import date

STATUSES = ("proven", "weak", "missing")
# Words in a passage of a long document that are looked at together, and how far the next passage starts.
WINDOW, STEP = 120, 60
# At least this part of the names in a claim must be in the document, or it is about something else. Our guess.
SAME_SUBJECT = 0.5
NUMBER_WORDS = {w: str(n) for n, w in enumerate(
    "two three four five six seven eight nine ten eleven twelve".split(), start=2)}
SCALES = {"thousand": 1e3, "k": 1e3, "million": 1e6, "m": 1e6, "billion": 1e9}
# Words that say nothing about which prize, school or job is meant.
COMMON = frozenset("a an and are as at by for from have has in is it its of on or that the their this to was were with my i "
                   "using who which be been into over per since present now award awards prize published received winner won "
                   "recipient named member elected founder featured degree senior phd doctor doctorate master bachelor science "
                   "university college school institute".split())
# A sentence with one of these words does not show that something is true.
DENIALS = r"\b(no|not|never|none|without|neither|nor)\b"


def matches(patterns: list[str], text: str) -> bool:
    """True when one of the patterns is in the text."""
    return any(re.search(p, text, flags=re.I) for p in patterns)


def says(patterns: list[str], text: str) -> bool:
    """Like matches, but a sentence that denies something, such as "No licenses are recorded", does not count."""
    return any(matches(patterns, s) for s in re.split(r"(?<=[.;!?])\s+", text) if not re.search(DENIALS, s, flags=re.I))


# ---------- Reading claims out of a resume ----------

def resume_lines(text: str) -> list[str]:
    """One entry per bullet point. A line that a PDF broke in two is joined again."""
    lines = []
    for raw in text.splitlines():
        line = re.sub(r"\s+", " ", raw).strip()
        if not line:
            continue
        bullet = re.match(r"[•·▪*\-–]\s*", line)
        line = line[bullet.end():] if bullet else line
        # A line that starts in lower case, or follows a word such as "for", continues the one before it.
        unfinished = lines and re.search(r"\b(a|an|and|at|by|for|from|in|of|on|or|the|to|with)$|,$", lines[-1])
        if lines and not bullet and (line[:1].islower() or unfinished):
            lines[-1] += " " + line
        else:
            lines.append(line)
    # Several sentences in one line are separate claims. Four letters before the dot keep "St. Mary" together.
    return [s.strip() for line in lines for s in re.split(r"(?<=[a-z0-9)]{4}[.;])\s+(?=[A-Z])", line) if len(s.split()) > 1 or len(s) > 2]


def candidate_name(resume: str) -> str:
    """The name on the first line of the resume, or nothing when that line does not look like a name."""
    first = next((line.strip() for line in resume.splitlines() if line.strip()), "")
    words = first.split()
    looks_like_name = 2 <= len(words) <= 4 and all(re.fullmatch(r"[^\W\d_][\w.'’-]*", w) and w[0].isupper() for w in words)
    return first if looks_like_name and not re.search(r"resume|curriculum|vitae|profile", first, flags=re.I) else ""


def claims_in(line: str, criteria: dict) -> list[str]:
    """Which criteria one resume line speaks about. Most lines speak about none."""
    found = [c for c, words in criteria.items() if words.get("claim") and matches(words["claim"], line)
             and not matches(words.get("not", []), line)]
    # A jury member "for an award" did not win it, so some criteria step back for others.
    return [c for c in found if not set(criteria[c].get("unless", [])) & set(found)]


def find_claims(resume: str, criteria: dict) -> list[dict]:
    """Every claim in the resume, in the order of the resume. A line that stands there twice counts once."""
    name = candidate_name(resume)
    return [{"criterion": c, "text": line, "found_by": "rules"}
            for line in dict.fromkeys(resume_lines(resume)) if line != name for c in claims_in(line, criteria)]


def add_claims(claims: list[dict], extra: list[dict]) -> list[dict]:
    """Add claims that the AI found, unless the rules already have the same line for the same criterion."""
    result = list(claims)
    for claim in extra:
        same = any(c["criterion"] == claim["criterion"] and (claim["text"].lower() in c["text"].lower()
                   or c["text"].lower() in claim["text"].lower()) for c in result)
        if not same:
            result.append(claim)
    return result


# ---------- Comparing a claim with a document ----------

def numbers(text: str) -> set[float]:
    """The amounts in a text, without years. "Two", "2" and "$2.1 million" all become plain numbers."""
    text = re.sub(r"\b(" + "|".join(NUMBER_WORDS) + r")\b", lambda m: NUMBER_WORDS[m.group(0).lower()], text, flags=re.I)
    found = set()
    for value, scale in re.findall(r"(?<![\w.])\$?(\d[\d,]*(?:\.\d+)?)(?:\s?(thousand|million|billion|k|m)\b)?", text, flags=re.I):
        plain = value.replace(",", "").rstrip(".")
        if not scale and re.fullmatch(r"(19|20)\d\d", value):
            continue
        found.add(float(plain) * SCALES.get(scale.lower(), 1))
    return found


def years(text: str) -> set[int]:
    """The calendar years in a text."""
    return {int(y) for y in re.findall(r"\b(?:19|20)\d\d\b(?!,\d)", text)}


def key_words(text: str, name: str = "") -> set[str]:
    """The names in a claim, such as the prize or the school. Without names, its other meaningful words."""
    own = set(re.findall(r"\w+", name.lower()))
    words = re.findall(r"[^\W\d_][\w'’-]*", text)
    # The first word has a capital letter anyway, so it is only kept when it is all capitals.
    capital = {w.lower() for i, w in enumerate(words) if w[0].isupper() and (i > 0 or w.isupper())}
    names = {w for w in capital if len(w) > 2} - COMMON - own
    return names or {w.lower() for w in words if len(w) > 3} - COMMON - own


def overlap(claim: str, passage: str, name: str) -> float:
    """How many of the names in the claim are also in the passage, from 0 to 1."""
    wanted = key_words(claim, name)
    there = set(re.findall(r"[^\W\d_][\w'’-]*", passage.lower()))
    return len(wanted & there) / len(wanted) if wanted else 0.0


def windows(text: str) -> list[str]:
    """Overlapping passages, so a detail on page 9 is not mixed with one on page 1."""
    words = text.split()
    return [" ".join(words[i:i + WINDOW]) for i in range(0, max(len(words) - STEP, 1), STEP)]


def same_years(claim: str, passage: str) -> bool:
    """A single year must be there. For a period, the start and either the end or "since" must be there."""
    wanted, there = years(claim), years(passage)
    if len(wanted) > 1 and min(wanted) in there and re.search(r"\b(since|to date|present)\b", passage, flags=re.I):
        return True
    return wanted <= there


def judge(claim: str, passage: str, document: dict, words: dict, name: str) -> str:
    """Why this document does not prove the claim yet, or "confirmed" when nothing is missing."""
    surname = name.split()[-1].lower() if name else ""
    if document["kind"] == "own" and not words.get("own_word_counts"):
        return "own_word"
    if surname and document["kind"] != "own" and surname not in document["text"].lower():
        return "name_missing"
    if not numbers(claim) <= numbers(passage):
        return "numbers_differ"
    if not same_years(claim, passage):
        return "years_differ"
    # Words such as "finalist" speak against "winner", unless the claim itself says so.
    if words.get("against") and matches(words["against"], passage) and not matches(words["against"], claim):
        return "speaks_against"
    if words.get("shows") and not says(words["shows"], document["text"]):
        return "quality_missing"
    return "confirmed"


# The closer a reason is to a proof, the later it stands here.
REASONS = ("no_document", "own_word", "name_missing", "numbers_differ", "years_differ", "speaks_against", "quality_missing", "confirmed")


def check_claim(claim: dict, documents: list[dict], criteria: dict, name: str) -> dict:
    """Compare one claim with every document and keep the best support."""
    words = criteria[claim["criterion"]]
    best = {"reason": "no_document", "file": "", "passage": ""}
    best_rank = (0, 0.0)
    for document in documents:
        for passage in windows(document["text"]):
            if not matches(words["document"], passage):
                continue
            shared = overlap(claim["text"], passage, name)
            if shared < SAME_SUBJECT:
                continue
            reason = judge(claim["text"], passage, document, words, name)
            rank = (REASONS.index(reason), shared)
            if rank > best_rank:
                best, best_rank = {"reason": reason, "file": document["name"], "passage": passage}, rank
    return finding(claim, best)


def finding(claim: dict, support: dict) -> dict:
    """One line of the result. Its id changes when the claim or its support changes, so an old review never sticks."""
    reason = support["reason"]
    status = "missing" if reason == "no_document" else "proven" if reason == "confirmed" else "weak"
    parts = "|".join([claim["criterion"], claim["text"], status, reason, support["file"], support["passage"]])
    return {**claim, **support, "status": status, "id": hashlib.sha256(parts.encode()).hexdigest()[:12]}


def from_documents(documents: list[dict], criteria: dict, claimed: set[str], name: str) -> list[dict]:
    """Points that stand in a document and not on the resume, such as an agent's contract or a business plan."""
    results = []
    for criterion, words in criteria.items():
        if not words.get("from_document") or criterion in claimed:
            continue
        best, best_rank = None, -1
        for document in documents:
            sentence = next((s for s in re.split(r"(?<=[.!?])\s+", " ".join(document["text"].split()))
                             if matches(words["from_document"], s)), None)
            if sentence is None:
                continue
            # The sentence comes from the document itself, so only the source and the quality are left to check.
            reason = judge("", sentence, document, words, name)
            if REASONS.index(reason) > best_rank:
                best_rank = REASONS.index(reason)
                best = finding({"criterion": criterion, "text": sentence, "found_by": "document"},
                               {"reason": reason, "file": document["name"], "passage": sentence})
        if best:
            results.append(best)
    return results


def check_all(claims: list[dict], documents: list[dict], criteria: dict, name: str) -> list[dict]:
    """Every claim with its status, then the points that only the documents show."""
    results = [check_claim(c, documents, criteria, name) for c in claims]
    return results + from_documents(documents, criteria, {c["criterion"] for c in claims}, name)


def unused_documents(findings: list[dict], documents: list[dict]) -> list[str]:
    """Documents that support nothing. The resume may leave out what they show."""
    used = {f["file"] for f in findings}
    return [d["name"] for d in documents if d["name"] not in used]


def years_worked(findings: list[dict], statuses: tuple, today: date | None = None) -> int:
    """Years covered by the jobs with one of these statuses. Two jobs at the same time count once."""
    covered, stated = set(), 0
    for f in findings:
        if f["criterion"] != "experience" or f["status"] not in statuses:
            continue
        span = sorted(years(f["text"]))
        if len(span) == 1 and re.search(r"\b(present|now|today)\b", f["text"], flags=re.I):
            span.append((today or date.today()).year)
        if len(span) > 1:
            covered |= set(range(span[0], span[-1]))
        else:
            # A line such as "8 years of experience" has no dates.
            stated = max([stated, *(int(n) for n in numbers(f["text"]))])
    return max(len(covered), stated)
