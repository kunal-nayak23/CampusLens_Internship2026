"""Structured RBU facts: exact information that should be looked up, not searched for.

Trust model (same as documents)
-------------------------------
* Every row starts `pending`. Only `verified` rows (and not expired) are used in answers.
* Each row records where it came from: the knowledge-base document it was taken from and/or
  the official page URL, plus how it was created (csv, document extraction, manual).
* Nothing here is ever filled from general knowledge: rows come from an admin's CSV, from an
  admin-triggered extraction of a stored document (checked against that document's text),
  or from a deterministic parse of a stored document.

Plain SQLAlchemy types only, so the same models work on PostgreSQL later.
"""
from datetime import date, datetime

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, declared_attr, mapped_column

from app.db.base import Base
from app.models._common import utcnow


class FactMixin:
    id: Mapped[int] = mapped_column(primary_key=True)

    @declared_attr
    def source_document_id(cls) -> Mapped[int | None]:  # noqa: N805
        return mapped_column(ForeignKey("documents.id", ondelete="SET NULL"), nullable=True, index=True)

    source_url: Mapped[str | None] = mapped_column(String(512), nullable=True)
    evidence: Mapped[str | None] = mapped_column(Text, nullable=True)  # the passage the row was taken from
    origin: Mapped[str] = mapped_column(String(32), default="manual")  # manual | csv | extracted | parsed
    academic_year: Mapped[str | None] = mapped_column(String(16), nullable=True)
    effective_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    # pending | verified | rejected
    verification_status: Mapped[str] = mapped_column(String(16), default="pending", index=True)

    @declared_attr
    def verified_by(cls) -> Mapped[int | None]:  # noqa: N805
        return mapped_column(ForeignKey("users.id"), nullable=True)

    verified_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), default=utcnow, onupdate=utcnow)


class FeeEntry(FactMixin, Base):
    __tablename__ = "fact_fees"
    school: Mapped[str | None] = mapped_column(String(128), nullable=True)
    programme: Mapped[str] = mapped_column(String(160))
    level: Mapped[str | None] = mapped_column(String(32), nullable=True)          # UG | PG | PhD
    year_of_study: Mapped[str | None] = mapped_column(String(32), nullable=True)  # e.g. "first year"
    tuition: Mapped[int | None] = mapped_column(Integer, nullable=True)           # rupees
    development: Mapped[int | None] = mapped_column(Integer, nullable=True)
    caution_money: Mapped[int | None] = mapped_column(Integer, nullable=True)
    other: Mapped[int | None] = mapped_column(Integer, nullable=True)
    total: Mapped[int | None] = mapped_column(Integer, nullable=True)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Building(FactMixin, Base):
    __tablename__ = "fact_buildings"
    name: Mapped[str] = mapped_column(String(160))
    aliases: Mapped[str | None] = mapped_column(Text, nullable=True)      # comma separated, used to match signs
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    landmarks: Mapped[str | None] = mapped_column(Text, nullable=True)    # nearby features from a verified map
    map_reference: Mapped[str | None] = mapped_column(String(255), nullable=True)


class Office(FactMixin, Base):
    __tablename__ = "fact_offices"
    name: Mapped[str] = mapped_column(String(160))
    kind: Mapped[str | None] = mapped_column(String(32), nullable=True)   # office | department | cell | hostel | library ...
    department: Mapped[str | None] = mapped_column(String(160), nullable=True)
    building: Mapped[str | None] = mapped_column(String(160), nullable=True)
    floor: Mapped[str | None] = mapped_column(String(32), nullable=True)
    room: Mapped[str | None] = mapped_column(String(32), nullable=True)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    extension: Mapped[str | None] = mapped_column(String(32), nullable=True)
    hours: Mapped[str | None] = mapped_column(String(160), nullable=True)
    responsibilities: Mapped[str | None] = mapped_column(Text, nullable=True)


class Person(FactMixin, Base):
    """Faculty / HODs / office holders, only as officially published."""
    __tablename__ = "fact_people"
    name: Mapped[str] = mapped_column(String(160))
    designation: Mapped[str | None] = mapped_column(String(160), nullable=True)
    department: Mapped[str | None] = mapped_column(String(160), nullable=True)
    is_hod: Mapped[bool | None] = mapped_column(Boolean, nullable=True, default=False)
    email: Mapped[str | None] = mapped_column(String(160), nullable=True)
    phone: Mapped[str | None] = mapped_column(String(64), nullable=True)
    office: Mapped[str | None] = mapped_column(String(160), nullable=True)


class CalendarEvent(FactMixin, Base):
    __tablename__ = "fact_calendar"
    title: Mapped[str] = mapped_column(String(255))
    category: Mapped[str | None] = mapped_column(String(32), nullable=True)  # term | exam | holiday | deadline | event
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    end_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    programme: Mapped[str | None] = mapped_column(String(160), nullable=True)
    semester: Mapped[str | None] = mapped_column(String(32), nullable=True)


class ScholarshipTier(FactMixin, Base):
    __tablename__ = "fact_scholarships"
    scheme: Mapped[str] = mapped_column(String(160))
    programme: Mapped[str | None] = mapped_column(String(160), nullable=True)
    basis: Mapped[str | None] = mapped_column(String(160), nullable=True)      # e.g. "JEE Main percentile"
    criterion: Mapped[str | None] = mapped_column(String(255), nullable=True)  # e.g. ">= 95"
    benefit: Mapped[str | None] = mapped_column(String(160), nullable=True)    # e.g. "70% of academic fee"
    cap: Mapped[str | None] = mapped_column(String(160), nullable=True)
    conditions: Mapped[str | None] = mapped_column(Text, nullable=True)


class CampusFact(FactMixin, Base):
    """Anything exact that has no dedicated table yet (hostel rules, library timings ...)."""
    __tablename__ = "fact_general"
    category: Mapped[str] = mapped_column(String(64), default="general")
    subject: Mapped[str] = mapped_column(String(160))     # e.g. "Girls' Hostel"
    attribute: Mapped[str] = mapped_column(String(160))   # e.g. "entry closing time"
    value: Mapped[str] = mapped_column(Text)
