"""Signs reviewers in. Accounts come from the REVIEWERS setting, because the hosted app has no shared database.

Make an entry for a new reviewer with: .venv/bin/python -m app.services.account_service
"""
import time
from collections.abc import Callable
from threading import Lock

from app.domain.identity import MIN_PASSWORD, RIGHTS, Account, User, fits, read_accounts, scramble

# After this many wrong passwords in a row, an account is closed for a while.
MAX_TRIES, CLOSED_SECONDS = 5, 300
# A forgotten open screen signs itself out after this time without a click.
IDLE_SECONDS = 30 * 60
# Compared when the user name is unknown, so a wrong name takes as long as a wrong password.
_NOBODY = scramble("nobody has this password", b"0" * 16)


class SignIn:
    """One object for the whole app, so opening a new browser window does not reset the count of wrong passwords."""

    def __init__(self, setting: str, clock: Callable[[], float] = time.monotonic):
        self.accounts: dict[str, Account] = {}
        self.broken = ""  # which entry of the setting has a mistake
        try:
            self.accounts = read_accounts(setting)
        except ValueError as error:
            self.broken = str(error)
        self._tries: dict[str, tuple[int, float]] = {}  # username -> wrong passwords in a row, and the time of the last one
        self._clock, self._lock = clock, Lock()

    @property
    def demo(self) -> bool:
        """Without any account the reviewer screen offers demo accounts. A broken setting never opens them."""
        return not self.accounts and not self.broken

    def enter(self, username: str, password: str) -> User | None:
        """The user, or None. The caller cannot tell a wrong name, a wrong password and a closed account apart."""
        username = username.strip().lower()
        account = self.accounts.get(username)
        # One at a time: many guesses at once can then neither skip the limit nor use up the memory.
        with self._lock:
            right = fits(password, account.secret if account else _NOBODY)
            if account is None:
                return None
            count, last = self._tries.get(username, (0, 0.0))
            if count and self._clock() - last >= CLOSED_SECONDS:
                count = 0
            if count >= MAX_TRIES:
                return None
            if not right:
                self._tries[username] = (count + 1, self._clock())
                return None
            self._tries.pop(username, None)
        return User(account.username, account.name, account.role)


def demo_user(role: str) -> User:
    """A demo account. Its decisions are marked in the log, because nobody checked who it is."""
    from app.resources import text
    if role not in RIGHTS:
        raise ValueError("unknown role")
    return User(f"demo-{role}", text("signin.demo_name", role=text(f"review.roles.{role}")), role, checked=False)


def main() -> None:
    """Ask for the details on the command line and print the entry for the setting."""
    from getpass import getpass

    from app.resources import text
    username, name = input(text("signin.setup.username")).strip(), input(text("signin.setup.name")).strip()
    role = input(text("signin.setup.role", roles=", ".join(RIGHTS))).strip().lower()
    # getpass does not show the password while it is typed.
    password = getpass(text("signin.setup.password", count=MIN_PASSWORD))
    if len(password) < MIN_PASSWORD or password != getpass(text("signin.setup.again")):
        raise SystemExit(text("signin.setup.bad_password", count=MIN_PASSWORD))
    entry = "|".join([username, role, name, scramble(password)])
    try:
        read_accounts(entry)
    except ValueError:
        raise SystemExit(text("signin.setup.bad_entry")) from None
    print(text("signin.setup.done"), f'\nREVIEWERS="{entry}"')


if __name__ == "__main__":
    main()
