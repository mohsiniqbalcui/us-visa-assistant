"""Tables for the first version. SQLAlchemy lets the same tables move to PostgreSQL later."""
from datetime import date, datetime, timezone

from sqlalchemy import JSON, Date, DateTime, ForeignKey, String, Text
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


class Member(Base):
    """One account of an applicant. It holds a user name and a scrambled password, and no real name or e-mail address."""
    __tablename__ = "members"
    id: Mapped[int] = mapped_column(primary_key=True)
    username: Mapped[str] = mapped_column(String(50), unique=True)
    secret: Mapped[str] = mapped_column(String(200))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)
    # Accounts that nobody uses are deleted after a while, see member_service.
    seen_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class MemberProfile(Base):
    """The answers of one account. New tables, so databases from earlier versions keep working."""
    __tablename__ = "member_profiles"
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"), primary_key=True)
    profile: Mapped[dict] = mapped_column(JSON, default=dict)


class MemberChecklist(Base):
    """The checklist answers of one account for one visa type."""
    __tablename__ = "member_checklists"
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"), primary_key=True)
    visa: Mapped[str] = mapped_column(String(50), primary_key=True)
    answers: Mapped[dict] = mapped_column(JSON, default=dict)


class MemberAssessment(Base):
    """One finished check of one account. Only the labels are kept, never the text of a document."""
    __tablename__ = "member_assessments"
    id: Mapped[int] = mapped_column(primary_key=True)
    member_id: Mapped[int] = mapped_column(ForeignKey("members.id"), index=True)
    readiness: Mapped[str] = mapped_column(String(50))
    levels: Mapped[dict] = mapped_column(JSON)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=now)


class UsageCount(Base):
    """How often something happened on one day. There is no person, no visit, no address and no free text in this table."""
    __tablename__ = "usage_counts"
    day: Mapped[date] = mapped_column(Date, primary_key=True)
    event: Mapped[str] = mapped_column(String(30), primary_key=True)
    item: Mapped[str] = mapped_column(String(50), primary_key=True)
    count: Mapped[int] = mapped_column(default=0)
