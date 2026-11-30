"""Postgres schema. Every row carries `workspace_id` (multi-tenant from day one).

Change a model -> `uv run alembic revision --autogenerate -m "..."` -> review the
generated migration -> commit both.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from lawtion.domain.schemas import ExtractionSource, Language, Outcome, TaskOwner


class Base(DeclarativeBase):
    pass


def _enum(enum_cls: type[StrEnum], name: str) -> Enum:
    # VARCHAR + CHECK instead of native PG enums: adding a value needs no ALTER TYPE dance.
    return Enum(
        enum_cls,
        name=name,
        native_enum=False,
        length=32,
        values_callable=lambda e: [m.value for m in e],
    )


class TimestampMixin:
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Workspace(TimestampMixin, Base):
    __tablename__ = "workspace"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    kind: Mapped[str] = mapped_column(String(16), default="demo")  # demo | real
    name: Mapped[str] = mapped_column(String(200))
    ai_consent: Mapped[bool] = mapped_column(Boolean, default=False)


class Client(TimestampMixin, Base):
    __tablename__ = "client"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    name: Mapped[str] = mapped_column(String(200))
    phone_e164: Mapped[str | None] = mapped_column(String(20))
    preferred_language: Mapped[Language] = mapped_column(
        _enum(Language, "language"), default=Language.en
    )


class Case(TimestampMixin, Base):
    __tablename__ = "cases"  # "case" is an SQL keyword

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    case_number: Mapped[str | None] = mapped_column(String(100))
    case_number_norm: Mapped[str | None] = mapped_column(String(100))
    petitioner: Mapped[str] = mapped_column(String(300))
    respondent: Mapped[str] = mapped_column(String(300))
    title: Mapped[str] = mapped_column(String(400))  # e.g. "Ramesh vs Suresh"
    category: Mapped[str | None] = mapped_column(String(100))
    court_name: Mapped[str | None] = mapped_column(String(200))
    court_hall: Mapped[str | None] = mapped_column(String(50))
    client_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("client.id", ondelete="SET NULL")
    )
    status: Mapped[str] = mapped_column(String(16), default="active")
    # Denormalised from the latest saved hearing (or set by hand for a new case), so lists
    # sort and search without joining every hearing.
    next_date: Mapped[date | None] = mapped_column(Date, index=True)
    next_purpose: Mapped[str | None] = mapped_column(String(300))
    last_outcome: Mapped[Outcome | None] = mapped_column(_enum(Outcome, "outcome"))
    # Item number on the cause list for the next hearing. A new date has a new list, so
    # saving a hearing replaces it (unknown until the lawyer says it).
    next_item_no: Mapped[int | None] = mapped_column(Integer)

    client: Mapped[Client | None] = relationship()
    hearings: Mapped[list["HearingEntry"]] = relationship(back_populates="case")

    __table_args__ = (
        # Fuzzy matching on case numbers and party names (pg_trgm, created in migration 0001).
        Index(
            "ix_cases_case_number_norm_trgm",
            "case_number_norm",
            postgresql_using="gin",
            postgresql_ops={"case_number_norm": "gin_trgm_ops"},
        ),
        Index(
            "ix_cases_title_trgm",
            "title",
            postgresql_using="gin",
            postgresql_ops={"title": "gin_trgm_ops"},
        ),
    )


class HearingEntry(TimestampMixin, Base):
    """A confirmed hearing. Only ever written by POST /api/hearings."""

    __tablename__ = "hearing_entry"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cases.id", ondelete="CASCADE"), index=True
    )
    hearing_date: Mapped[date] = mapped_column(Date)
    outcome: Mapped[Outcome] = mapped_column(_enum(Outcome, "outcome"))
    next_date: Mapped[date | None] = mapped_column(Date, index=True)
    next_purpose: Mapped[str | None] = mapped_column(String(300))
    directions: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    raw_transcript: Mapped[str] = mapped_column(Text)
    input_language: Mapped[Language] = mapped_column(_enum(Language, "language"))
    stt_provider: Mapped[str | None] = mapped_column(String(32))
    extraction_source: Mapped[ExtractionSource] = mapped_column(
        _enum(ExtractionSource, "extraction_source")
    )
    corrections: Mapped[list[dict[str, object]]] = mapped_column(JSONB, default=list)
    confirmed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))

    case: Mapped[Case] = relationship(back_populates="hearings")
    tasks: Mapped[list["Task"]] = relationship(back_populates="hearing")


class Task(TimestampMixin, Base):
    __tablename__ = "task"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cases.id", ondelete="CASCADE"), index=True
    )
    hearing_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hearing_entry.id", ondelete="CASCADE")
    )
    owner: Mapped[TaskOwner] = mapped_column(_enum(TaskOwner, "task_owner"))
    description: Mapped[str] = mapped_column(Text)
    due_before: Mapped[date | None] = mapped_column(Date)
    status: Mapped[str] = mapped_column(String(16), default="open", index=True)  # open | done

    hearing: Mapped[HearingEntry | None] = relationship(back_populates="tasks")


class ClientMessage(TimestampMixin, Base):
    __tablename__ = "client_message"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    hearing_entry_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("hearing_entry.id", ondelete="CASCADE"), index=True
    )
    language: Mapped[Language] = mapped_column(_enum(Language, "language"))
    body: Mapped[str] = mapped_column(Text)
    gloss_en: Mapped[str | None] = mapped_column(Text)
    source: Mapped[str] = mapped_column(String(16))  # template | translated
    shared_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
