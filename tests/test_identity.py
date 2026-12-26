"""Sign-in, roles and what each role may do in the review."""
import pytest

from app.domain import review
from app.domain.identity import User, fits, may, read_accounts, scramble
from app.services.account_service import CLOSED_SECONDS, MAX_TRIES, SignIn, demo_user
from app.services.case_service import log_line
from tests.test_review import KIM, SAM, finding

PASSWORD = "correct horse battery"
ENTRY = f"Sam|attorney|Sam Lee|{scramble(PASSWORD)}"
AUDITOR = User("ana", "Ana Diaz", "auditor")
MARK = finding("awards", "weak")


def decide(user, choice, earlier=None):
    return review.decide(MARK, choice, user, "because", "now", earlier)


def test_a_password_is_never_stored_as_it_is():
    assert PASSWORD not in ENTRY and scramble(PASSWORD) != scramble(PASSWORD)
    assert fits(PASSWORD, scramble(PASSWORD)) and not fits(PASSWORD + " ", scramble(PASSWORD))


def test_the_right_password_opens_the_account():
    service = SignIn(ENTRY)
    assert service.enter(" SAM ", PASSWORD) == SAM and not service.demo
    assert service.enter("sam", "wrong") is None and service.enter("nobody", PASSWORD) is None and service.enter("", "") is None


def test_guessing_closes_the_account_for_a_while():
    time = [0.0]
    service = SignIn(ENTRY, clock=lambda: time[0])
    for _ in range(MAX_TRIES):
        assert service.enter("sam", "guess") is None
    # Even the right password does not work now.
    assert service.enter("sam", PASSWORD) is None
    time[0] = CLOSED_SECONDS + 1
    assert service.enter("sam", PASSWORD) == SAM


@pytest.mark.parametrize("setting", ["sam", "sam|boss|Sam|" + scramble("x"), "sam|hr|Sam|plain password", "sam|hr||" + scramble("x"),
                                     "sam|hr|Sam|zz.zz", "sam|hr|Sam|.", f"{ENTRY};{ENTRY}"])
def test_a_mistake_in_the_setting_lets_nobody_in(setting):
    service = SignIn(setting)
    assert service.broken and not service.demo and service.enter("sam", PASSWORD) is None


def test_several_accounts_and_none():
    assert set(read_accounts(f"{ENTRY};\nkim|hr|Kim Roy|{scramble('x')}")) == {"sam", "kim"}
    assert SignIn("").demo and SignIn("  \n").demo


def test_each_role_can_only_do_its_part():
    assert decide(SAM, "proven")["action"] == "corrected" and decide(KIM, "weak")["action"] == "approved"
    for user, choice in ((KIM, "proven"), (AUDITOR, "weak"), (AUDITOR, "proven"), (None, "weak"), (User("x", "X", "app"), "weak")):
        with pytest.raises(ValueError, match="not_allowed"):
            decide(user, choice)
    assert not may(None, "approve")


def test_hr_cannot_undo_an_attorney():
    by_attorney = decide(SAM, "proven")
    with pytest.raises(ValueError, match="attorney_decided"):
        decide(KIM, "weak", by_attorney)
    assert decide(SAM, "weak", by_attorney)["before"] == "proven"
    assert decide(SAM, "proven", decide(KIM, "weak"))["after"] == "proven"


def test_the_log_says_who_it_was_and_whether_that_was_checked():
    real, demo = decide(SAM, "proven"), decide(demo_user("attorney"), "proven")
    assert (real["user"], real["identity"]) == ("sam", "checked") and "not checked" not in log_line(real)
    assert demo["identity"] == "demo" and "Identity not checked" in log_line(demo)
    # Entries from before the sign-in still open.
    old = {k: v for k, v in real.items() if k not in ("user", "identity")} | {"role": "other"}
    assert "Identity not checked" in log_line(old)
