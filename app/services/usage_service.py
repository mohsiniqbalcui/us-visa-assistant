"""Counts what people use, without knowing who they are. Only fixed names from our own resource files can be counted."""
import logging
from datetime import date, timedelta

from sqlalchemy import Engine, func, select, update
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from app.database.models import UsageCount, now
from app.resources import load
from app.services.checklist_service import all_visas

log = logging.getLogger(__name__)
# A smaller number is not shown exactly, because it could point to one person who told somebody about their visit.
LEAST = 5


def names(event: str) -> dict[str, str]:
    """Everything that can be counted for one event, with the words for the screen."""
    if event == "visa":
        return {key: visa["name"] for key, visa in all_visas().items()}
    if event == "gap":
        return {key: gap["title"] for key, gap in load("questionnaire")["gaps"].items()}
    if event == "missing":
        return {key: words["label"] for key, words in load("criteria")["criteria"].items()}
    if event == "result":
        return {key: words["title"] for key, words in load("strings")["readiness"].items()}
    raise ValueError(f"unknown event: {event}")


class Usage:
    def __init__(self, engine: Engine):
        self.engine = engine

    def add(self, event: str, items: list[str], day: date | None = None) -> None:
        """Add one to each counter. A problem with the database never stops the person's own work."""
        known, day = names(event), day or now().date()
        try:
            # A fixed order, so two visitors who count the same things never wait for each other.
            for item in sorted(set(items) & set(known)):
                self._add_one(event, item, day)
        except SQLAlchemyError as error:
            log.warning("A usage number was not counted (%s).", type(error).__name__)

    def _add_one(self, event: str, item: str, day: date) -> None:
        """Let the database do the sum, so two visitors at the same moment both count."""
        plus_one = update(UsageCount).where(UsageCount.day == day, UsageCount.event == event, UsageCount.item == item).values(count=UsageCount.count + 1)
        with Session(self.engine) as db:
            if not db.execute(plus_one).rowcount:
                try:
                    db.add(UsageCount(day=day, event=event, item=item, count=1))
                    db.flush()
                except IntegrityError:
                    # Somebody else made the counter in the meantime.
                    db.rollback()
                    db.execute(plus_one)
            db.commit()

    def totals(self, event: str, days: int) -> dict[str, int]:
        """The sums of the last days, largest first."""
        total = func.sum(UsageCount.count)
        with Session(self.engine) as db:
            rows = db.execute(select(UsageCount.item, total).where(UsageCount.event == event, UsageCount.day > now().date() - timedelta(days=days))
                              .group_by(UsageCount.item).order_by(total.desc(), UsageCount.item))
            return {item: int(count) for item, count in rows}

    def since(self) -> date | None:
        """The first day with a number."""
        with Session(self.engine) as db:
            return db.scalar(select(func.min(UsageCount.day)))
