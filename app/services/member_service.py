"""Accounts for applicants who want to keep their history. They exist only when a PostgreSQL database is set up.

An account has a user name and a password, and nothing else about the person. That is why a lost password cannot be reset.
"""
import re
import time
from collections.abc import Callable
from datetime import timedelta
from threading import Lock

from sqlalchemy import Engine, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database.models import Member, now
from app.database.repository import SITUATION, MemberRepository, delete_members
from app.domain.identity import MIN_PASSWORD, fits, scramble
from app.services.account_service import CLOSED_SECONDS, MAX_TRIES

USERNAME = re.compile(r"[a-z0-9][a-z0-9._-]{2,29}")
# An account that nobody opens for this long is deleted with everything in it.
UNUSED_DAYS = 365
# The hosted app is public. More new accounts than this in one hour are not normal use.
NEW_PER_HOUR = 30
# Compared when the user name is unknown, so a wrong name takes as long as a wrong password.
_NOBODY = scramble("nobody has this password", b"0" * 16)


class MemberError(ValueError):
    """The account cannot be made or opened. The message is the key of the explanation on screen."""


class Members:
    """One object for the whole app, so the count of wrong passwords holds for every browser window."""

    def __init__(self, engine: Engine, clock: Callable[[], float] = time.monotonic):
        self.engine, self._clock, self._lock = engine, clock, Lock()
        self._tries: dict[str, tuple[int, float]] = {}  # username -> wrong passwords in a row, and the time of the last one
        self._made: list[float] = []  # when the latest accounts were made
        self.forget_unused()

    def join(self, username: str, password: str, again: str) -> int:
        """Make an account and return its number."""
        username = username.strip().lower()
        if not USERNAME.fullmatch(username):
            raise MemberError("bad_name")
        if len(password) < MIN_PASSWORD:
            raise MemberError("short_password")
        if password != again:
            raise MemberError("different")
        with self._lock:
            self._made = [t for t in self._made if self._clock() - t < 3600]
            if len(self._made) >= NEW_PER_HOUR:
                raise MemberError("too_many")
            self._made.append(self._clock())
        with Session(self.engine) as db:
            member = Member(username=username, secret=scramble(password))
            db.add(member)
            try:
                db.commit()
            except IntegrityError:
                raise MemberError("name_taken") from None
            return member.id

    def enter(self, username: str, password: str) -> int:
        """The number of the account. A wrong name, a wrong password and a closed account give the same answer."""
        username = username.strip().lower()
        with Session(self.engine) as db:
            member = db.scalars(select(Member).where(Member.username == username)).first()
            # One at a time: many guesses at once can then neither skip the limit nor use up the memory.
            with self._lock:
                right = fits(password, member.secret if member else _NOBODY)
                count, last = self._tries.get(username, (0, 0.0))
                if count and self._clock() - last >= CLOSED_SECONDS:
                    count = 0
                if member is None or count >= MAX_TRIES:
                    raise MemberError("wrong")
                if not right:
                    self._tries[username] = (count + 1, self._clock())
                    raise MemberError("wrong")
                self._tries.pop(username, None)
            member.seen_at = now()
            db.commit()
            return member.id

    def exists(self, member_id: int) -> bool:
        """False after the account was deleted, for example in another window."""
        with Session(self.engine) as db:
            return db.get(Member, member_id) is not None

    def data(self, member_id: int) -> MemberRepository:
        """The saved data of one account."""
        return MemberRepository(self.engine, member_id)

    def forget_unused(self) -> int:
        """Delete accounts that nobody opened for a year. It runs at every start of the app."""
        with Session(self.engine) as db:
            old = list(db.scalars(select(Member.id).where(Member.seen_at < now() - timedelta(days=UNUSED_DAYS))))
            if old:
                delete_members(db, old)
                db.commit()
            return len(old)


def bring_along(visit, member: MemberRepository, visas: list[str]) -> None:
    """Copy the answers and results of this visit into a new account, so nobody has to start again."""
    member.save_profile(visit.load_profile())
    # The situation travels the same way as the checklists.
    for visa in [*visas, SITUATION]:
        if answers := visit.load_checklist(visa):
            member.save_checklist(visa, answers)
    member.add_history(visit.history())
