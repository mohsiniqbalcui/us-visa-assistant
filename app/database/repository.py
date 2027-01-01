"""The only place that talks to the database."""
from sqlalchemy import Engine, create_engine, delete, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.models import (Applicant, Assessment, Base, Checklist, Member, MemberAssessment, MemberChecklist, MemberProfile,
                                 ReviewEvent)
from app.domain.paths import empty


def make_engine(url: str = "sqlite://") -> Engine:
    """Open a database and make the tables that are missing."""
    if url == "sqlite://":
        # Without an address the data stays in memory. All threads then have to share one connection.
        engine = create_engine(url, poolclass=StaticPool, connect_args={"check_same_thread": False})
    elif is_postgres(url):
        # Hosting services give the address without the name of the driver. Free databases also fall asleep,
        # so each connection is tested before use, and a new one waits a moment for the database to wake up.
        engine = create_engine("postgresql+psycopg://" + url.split("://", 1)[1], pool_pre_ping=True, pool_size=3, max_overflow=2,
                               pool_recycle=300, connect_args={"connect_timeout": 15})
    else:
        engine = create_engine(url)
    Base.metadata.create_all(engine)
    return engine


def is_postgres(url: str) -> bool:
    """True for the address of a PostgreSQL database, in each of its usual forms."""
    return url.split("://", 1)[0].split("+")[0] in ("postgres", "postgresql")


def levels_of(state: dict) -> dict:
    """Only the labels of a result. Document text and quotes are not stored."""
    return {area: value["level"] for area, value in state["result"]["areas"].items()}


# The situation from "Find my visa" is kept like one more checklist, so existing databases need no new column.
SITUATION = "my_situation"


class Repository:
    def __init__(self, url: str = "sqlite://"):
        self.engine = make_engine(url)

    def load_profile(self) -> dict:
        """The saved profile, or an empty one. This version keeps one profile per computer."""
        with Session(self.engine) as db:
            row = db.scalars(select(Applicant)).first()
            return {"answers": dict(row.answers), "occupation": row.occupation, "endeavor": row.endeavor} if row \
                else {"answers": {}, "occupation": "", "endeavor": ""}

    def save_profile(self, profile: dict) -> int:
        """Create or replace the saved profile."""
        with Session(self.engine) as db:
            row = db.scalars(select(Applicant)).first() or Applicant()
            row.answers, row.occupation, row.endeavor = dict(profile["answers"]), profile["occupation"], profile["endeavor"]
            db.add(row)
            db.commit()
            return row.id

    def save_assessment(self, applicant_id: int, state: dict) -> None:
        """Keep only the labels. Document text and quotes are not stored."""
        with Session(self.engine) as db:
            db.add(Assessment(applicant_id=applicant_id, readiness=state["readiness"], levels=levels_of(state)))
            db.commit()

    def load_checklist(self, visa: str) -> dict:
        """The saved answers for one visa type, or none."""
        with Session(self.engine) as db:
            row = db.get(Checklist, visa)
            return dict(row.answers) if row else {}

    def save_checklist(self, visa: str, answers: dict) -> None:
        """Create or replace the answers for one visa type."""
        with Session(self.engine) as db:
            db.merge(Checklist(visa=visa, answers=dict(answers)))
            db.commit()

    def load_situation(self) -> dict:
        """The saved current visa, dates and wishes, or an empty situation. It works for accounts too."""
        return {**empty(), **self.load_checklist(SITUATION)}

    def save_situation(self, situation: dict) -> None:
        """Create or replace the situation."""
        self.save_checklist(SITUATION, situation)

    def history(self) -> list[dict]:
        """Earlier results, newest first."""
        with Session(self.engine) as db:
            rows = db.scalars(select(Assessment).order_by(Assessment.id.desc()).limit(20))
            return [{"when": r.created_at, "readiness": r.readiness, "levels": r.levels} for r in rows]

    def add_review_event(self, case_id: str, event: dict) -> None:
        """Add one entry to the review log. There is no method to change or remove a single entry."""
        with Session(self.engine) as db:
            db.add(ReviewEvent(case_id=case_id, event=dict(event)))
            db.commit()

    def review_log(self, case_id: str) -> list[dict]:
        """Every entry of one case, oldest first."""
        with Session(self.engine) as db:
            rows = db.scalars(select(ReviewEvent).where(ReviewEvent.case_id == case_id).order_by(ReviewEvent.id))
            return [dict(r.event) for r in rows]

    def delete_everything(self) -> None:
        """Remove the profile, the checklists, every result and every review log from this computer."""
        with Session(self.engine) as db:
            db.execute(delete(Assessment))
            db.execute(delete(Applicant))
            db.execute(delete(Checklist))
            db.execute(delete(ReviewEvent))
            db.commit()


class MemberRepository(Repository):
    """The data of one account in the shared database. Every query names the account, so nobody sees another person's data.

    The review log of a case stays in memory for the visit, because it is about a candidate and not about the account.
    """

    def __init__(self, shared: Engine, member_id: int):
        super().__init__()
        self.shared, self.member_id = shared, member_id

    def load_profile(self) -> dict:
        with Session(self.shared) as db:
            row = db.get(MemberProfile, self.member_id)
            return {"answers": {}, "occupation": "", "endeavor": "", **(row.profile if row else {})}

    def save_profile(self, profile: dict) -> int:
        with Session(self.shared) as db:
            db.merge(MemberProfile(member_id=self.member_id, profile={k: profile[k] for k in ("answers", "occupation", "endeavor")}))
            db.commit()
        return self.member_id

    def save_assessment(self, applicant_id: int, state: dict) -> None:
        with Session(self.shared) as db:
            db.add(MemberAssessment(member_id=self.member_id, readiness=state["readiness"], levels=levels_of(state)))
            db.commit()

    def add_history(self, entries: list[dict]) -> None:
        """Take over the results of a visit, oldest first, when somebody makes an account."""
        with Session(self.shared) as db:
            db.add_all(MemberAssessment(member_id=self.member_id, readiness=e["readiness"], levels=dict(e["levels"]), created_at=e["when"])
                       for e in reversed(entries))
            db.commit()

    def load_checklist(self, visa: str) -> dict:
        with Session(self.shared) as db:
            row = db.get(MemberChecklist, (self.member_id, visa))
            return dict(row.answers) if row else {}

    def save_checklist(self, visa: str, answers: dict) -> None:
        with Session(self.shared) as db:
            db.merge(MemberChecklist(member_id=self.member_id, visa=visa, answers=dict(answers)))
            db.commit()

    def history(self) -> list[dict]:
        with Session(self.shared) as db:
            rows = db.scalars(select(MemberAssessment).where(MemberAssessment.member_id == self.member_id).order_by(MemberAssessment.id.desc()).limit(20))
            return [{"when": r.created_at, "readiness": r.readiness, "levels": r.levels} for r in rows]

    def delete_everything(self) -> None:
        """Remove the account and everything that belongs to it."""
        super().delete_everything()
        with Session(self.shared) as db:
            delete_members(db, [self.member_id])
            db.commit()


def delete_members(db: Session, ids: list[int]) -> None:
    """Delete accounts with all their rows. The account itself goes last, because the others point to it."""
    for table in (MemberProfile, MemberChecklist, MemberAssessment):
        db.execute(delete(table).where(table.member_id.in_(ids)))
    db.execute(delete(Member).where(Member.id.in_(ids)))
