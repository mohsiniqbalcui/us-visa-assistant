"""Tables for the first version. SQLAlchemy lets the same tables move to PostgreSQL later."""
from datetime import datetime, timezone

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column


def now() -> datetime:
    """The current time in UTC."""
    return datetime.now(timezone.utc)


class Base(DeclarativeBase):
    pass


class Applicant(Base):
    """One profile. It holds no name, e-mail address or passport data."""
    __tablename__ = "applicants"
    id: Mapped[int] = mapped_column(primary_key=True)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    occupation: Mapped[str] = mapped_column(String(255), default="")
    endeavor: Mapped[str] = mapped_column(Text, default="")
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Checklist(Base):
    """The checklist answers for one visa type. A new table, so databases from version 1.0.0 keep working."""
    __tablename__ = "checklists"
    visa: Mapped[str] = mapped_column(String(50), primary_key=True)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now, onupdate=now)


class Assessment(Base):
    """One finished check, kept so that progress can be compared over time."""
    __tablename__ = "assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    applicant_id: Mapped[int] = mapped_column(ForeignKey("applicants.id"))
    readiness: Mapped[str] = mapped_column(String(50))
    levels: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class ReviewEvent(Base):
    """One entry of the review log. Rows are only added. It holds no resume text and no document text."""
    __tablename__ = "review_events"
    id: Mapped[int] = mapped_column(primary_key=True)
    case_id: Mapped[str] = mapped_column(String(50), index=True)
    event: Mapped[dict] = mapped_column(JSON)
