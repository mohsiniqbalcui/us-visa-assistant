"""The only place that talks to the database."""
from sqlalchemy import create_engine, delete, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database.models import Applicant, Assessment, Base, Checklist, ReviewEvent


class Repository:

    def __init__(self, url: str = "sqlite://"):
        # Without an address the data stays in memory. All threads then have to share one connection.
        memory = {"poolclass": StaticPool, "connect_args": {"check_same_thread": False}} if url == "sqlite://" else {}
        self.engine = create_engine(url, **memory)
        Base.metadata.create_all(self.engine)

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
        levels = {area: value["level"] for area, value in state["result"]["areas"].items()}
        with Session(self.engine) as db:
            db.add(Assessment(applicant_id=applicant_id, readiness=state["readiness"], levels=levels))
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
