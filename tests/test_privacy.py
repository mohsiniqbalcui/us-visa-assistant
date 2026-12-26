"""Personal details: hidden before the model, and put back afterwards."""
import pytest

from app.agents import claim_agent
from app.domain.models import GroundedAnswer
from app.domain.privacy import PATTERNS, Hider, known_name
from app.llm.private import PrivateLLM
from app.rag.ingestion import read_source
from app.resources import load
from app.services import case_service
from app.services.accuracy_service import profiles
from tests.conftest import ROOT, FakeLLM

SECRET = """Lena Hartwig
Date of birth: 14 March 1988
Nationality: German
Passport No: C01X00T478
A-number A123456789, receipt IOE0912345678, SSN 123-45-6789
Address: 12 Example Lane, Hamburg
Office at 45 Old Mill Road, Apt 7
lena.hartwig@example.com, +965 5555 1234, https://linkedin.com/in/lena-hartwig
LENA HARTWIG won the Volta Award in 2021. Ms Hartwig works with Dr Kwame Osei.
Certificate for Hartwig, Lena"""
PRIVATE = ["1988", "german", "c01x00t478", "a123456789", "0912345678", "123-45-6789", "example", "hamburg",
           "old mill", "5555", "linkedin", "osei"]


def test_every_detail_is_hidden_and_comes_back():
    hider = Hider([known_name(SECRET)])
    safe = hider.hide(SECRET)
    assert [p for p in PRIVATE if p in safe.lower()] == []
    # What the check needs is still there.
    assert "won the Volta Award in 2021" in safe and "Date of birth: [birth-date-1]" in safe
    assert safe.startswith("Lena Hartwig") and "LENA HARTWIG won" in safe and "Ms Hartwig works with Dr [person-1]" in safe
    assert hider.restore(safe) == SECRET
    assert hider.restore({"a": [safe, 3]}) == {"a": [SECRET, 3]}


def test_the_same_person_keeps_the_same_marker():
    safe = Hider(["Lena Hartwig"]).hide("Dr Osei wrote to Ms Hartwig. Dr Osei met Dr Lind. Hartwig agreed.")
    assert safe == "Dr [person-1] wrote to Ms Hartwig. Dr [person-1] met Dr [person-2]. Hartwig agreed."


def test_more_than_nine_details_do_not_mix():
    text = " and ".join(f"Dr Person{chr(65 + n)}" for n in range(12))
    hider = Hider()
    assert hider.restore(hider.hide(text)) == text and hider.counts() == {"person": 12}


@pytest.mark.parametrize("text", ["Won 3 prizes and led 12 people from 2016 - 2021", "Born from an idea in the field of law", "Raised 1,200,000 dollars",
                                  "8 CFR 204.5(k)(3)(ii)", "Wrote 2 papers on the road to fusion", "Improved the address book of the city",
                                  "Used MS Excel and Ms. pacman"])
def test_normal_text_stays(text):
    assert Hider(["Ada Field"]).hide(text) == text


def test_official_sources_stay_as_they_are():
    for file in (ROOT / "knowledge_base").rglob("*.md"):
        if file.name != "README.md":
            body = read_source(file)[1]
            assert Hider().hide(body) == body, file.name


def test_the_name_of_every_sample_candidate_stays():
    for profile in profiles():
        name = known_name(profile["resume"])
        surname = name.split()[-1]
        for part in [profile["resume"], *(d["text"] for d in profile["documents"])]:
            assert Hider([name]).hide(part).count(surname) == part.count(surname)


def test_a_name_on_a_labelled_line_is_found():
    assert known_name("Curriculum Vitae\nName: Lena Hartwig") == "Lena Hartwig" and known_name("Curriculum Vitae\nwork") == ""


def test_quotes_still_match_after_hiding():
    """The model only sees a marker for the other person, and the claim that comes back has the real words."""
    resume = "Lena Hartwig\nDr Osei nominated Lena Hartwig for the Ohm Lecture"

    def reply(user):
        line = next(x for x in user.splitlines() if "Ohm" in x)
        assert "Osei" not in line and "Lena Hartwig" in line
        return {"claims": [{"criterion": "leading", "quote": line}]}
    state = claim_agent.run({"resume": resume}, PrivateLLM(FakeLLM(reply), ["Lena Hartwig"]), case_service.criteria())
    assert state["dropped"] == 0 and "Dr Osei nominated Lena Hartwig for the Ohm Lecture" in [c["text"] for c in state["claims"]]


def test_the_model_is_told_about_markers_only_when_needed():
    class Spy(FakeLLM):
        def structured(self, system, user, shape):
            self.system = system
            return super().structured(system, user, shape)
    answer = {"covered": True, "answer": "x", "citations": []}
    spy = Spy(answer, answer)
    private = PrivateLLM(spy, ["Lena Hartwig"])
    private.structured("Rules.", "Nothing here", GroundedAnswer)
    assert spy.system == "Rules."
    private.structured("Rules.", "Lena Hartwig met Dr Osei", GroundedAnswer)
    assert "copy the marker exactly" in spy.system and spy.inputs[1] == "Lena Hartwig met Dr [person-1]"


def test_every_kind_has_words():
    assert set(load("strings")["privacy"]["kinds"]) == set(PATTERNS)
