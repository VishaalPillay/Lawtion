"""Postgres schema. Every row carries `workspace_id` (multi-tenant from day one).

Change a model -> `uv run alembic revision --autogenerate -m "..."` -> review the
generated migration -> commit both.
"""

import uuid
from datetime import date, datetime
from enum import StrEnum

from sqlalchemy import (
    DDL,
    BigInteger,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Enum,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
    event,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship

from lawtion.domain.schemas import (
    CaseType,
    ContactRole,
    ExtractionSource,
    FeeKind,
    Language,
    LedgerKind,
    OurSide,
    Outcome,
    PaymentMethod,
    TaskOwner,
)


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
    # Gap-free receipt numbers: taken with UPDATE ... RETURNING inside the payment's
    # transaction, so two payments can never share one.
    next_receipt_no: Mapped[int] = mapped_column(Integer, default=1, server_default="1")


class Client(TimestampMixin, Base):
    __tablename__ = "client"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    # Null until known: a phone can be given before the name.
    name: Mapped[str | None] = mapped_column(String(200))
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
    our_side: Mapped[OurSide | None] = mapped_column(_enum(OurSide, "our_side"))
    case_type: Mapped[CaseType | None] = mapped_column(_enum(CaseType, "case_type"))
    opposite_advocate: Mapped[str | None] = mapped_column(String(200))
    opposite_advocate_phone: Mapped[str | None] = mapped_column(String(20))
    opposite_party_phone: Mapped[str | None] = mapped_column(String(20))  # never messaged
    # The lawyer's own words. Read and written with the case, never queried one by one.
    allegations: Mapped[list[str]] = mapped_column(
        ARRAY(Text), default=list, server_default=text("'{}'")
    )
    # The advance agreed at filing, kept even with no fee on record. Whether it was paid is
    # the ledger's to say (a payment noted "Advance").
    advance_paise: Mapped[int | None] = mapped_column(BigInteger)
    # Edits made after filing: {field, from, to, at}, oldest first.
    corrections: Mapped[list[dict[str, object]]] = mapped_column(
        JSONB, default=list, server_default=text("'[]'")
    )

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
    # False on a day the lawyer did not appear (a boycott, a proxy): no fee is charged.
    appeared: Mapped[bool] = mapped_column(Boolean, default=True, server_default=text("true"))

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


class CaseContact(TimestampMixin, Base):
    """Someone else connected to a case (family, surety, witness). The primary client stays
    `cases.client_id`: the one who gets messages and pays."""

    __tablename__ = "case_contact"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cases.id", ondelete="CASCADE"), index=True
    )
    client_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("client.id", ondelete="CASCADE"))
    role: Mapped[ContactRole] = mapped_column(_enum(ContactRole, "contact_role"))
    relation: Mapped[str | None] = mapped_column(String(100))

    client: Mapped[Client] = relationship()

    __table_args__ = (UniqueConstraint("case_id", "client_id", name="uq_case_contact_person"),)


class FeeAgreement(TimestampMixin, Base):
    """The fee agreed for a case. Versioned: a change closes the current row
    (`superseded_at`) and adds a new one, so old bills still explain themselves. No kind: an
    amount whose kind isn't clear yet, so nothing is charged."""

    __tablename__ = "fee_agreement"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    case_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("cases.id", ondelete="CASCADE"), index=True
    )
    kind: Mapped[FeeKind | None] = mapped_column(_enum(FeeKind, "fee_kind"))
    appearance_fee_paise: Mapped[int | None] = mapped_column(BigInteger)
    total_paise: Mapped[int | None] = mapped_column(BigInteger)
    advance_paise: Mapped[int | None] = mapped_column(BigInteger)
    effective_from: Mapped[date] = mapped_column(Date)
    superseded_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    __table_args__ = (
        Index(
            "uq_fee_agreement_current",
            "case_id",
            unique=True,
            postgresql_where=text("superseded_at IS NULL"),
        ),
        CheckConstraint(
            "CASE WHEN kind IS NULL THEN COALESCE(appearance_fee_paise, total_paise, 0) > 0"
            " WHEN kind = 'per_appearance' THEN COALESCE(appearance_fee_paise, 0) > 0"
            " ELSE COALESCE(total_paise, 0) > 0 END",
            name="ck_fee_agreement_amount_for_kind",
        ),
    )


class LedgerEntry(Base):
    """One rupee movement, append-only (ARCHITECTURE §10.1). Charges positive, payments and
    write-offs negative, so a case's balance is SUM(amount_paise). A mistake gets a
    `reversal` row; rows are never updated (a trigger refuses) and only go with the
    workspace."""

    __tablename__ = "ledger_entry"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspace.id", ondelete="CASCADE"))
    case_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("cases.id", ondelete="CASCADE"))
    # No ON DELETE action: SET NULL would UPDATE a ledger row, which the trigger refuses.
    # Deleting the workspace removes these rows in the same statement; a client with money
    # on record cannot be deleted on their own.
    client_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("client.id"))
    kind: Mapped[LedgerKind] = mapped_column(_enum(LedgerKind, "ledger_kind"))
    amount_paise: Mapped[int] = mapped_column(BigInteger)
    occurred_on: Mapped[date] = mapped_column(Date)
    recorded_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )
    hearing_entry_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("hearing_entry.id", ondelete="CASCADE")
    )
    reverses_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("ledger_entry.id", ondelete="CASCADE")
    )
    method: Mapped[PaymentMethod | None] = mapped_column(_enum(PaymentMethod, "payment_method"))
    receipt_no: Mapped[int | None] = mapped_column(Integer)
    note: Mapped[str | None] = mapped_column(String(300))
    action_id: Mapped[uuid.UUID | None] = mapped_column()

    __table_args__ = (
        Index("ix_ledger_entry_workspace_case", "workspace_id", "case_id"),
        CheckConstraint(
            "(kind IN ('appearance_fee', 'stage_fee', 'fixed_fee') AND amount_paise > 0)"
            " OR (kind IN ('payment', 'write_off') AND amount_paise < 0)"
            " OR (kind = 'reversal' AND amount_paise <> 0)",
            name="ck_ledger_entry_sign_for_kind",
        ),
        Index(
            "uq_ledger_entry_appearance_fee",
            "hearing_entry_id",
            unique=True,
            postgresql_where=text("kind = 'appearance_fee'"),
        ),
        Index(
            "uq_ledger_entry_receipt_no",
            "workspace_id",
            "receipt_no",
            unique=True,
            postgresql_where=text("receipt_no IS NOT NULL"),
        ),
        Index(
            "uq_ledger_entry_action_id",
            "workspace_id",
            "action_id",
            unique=True,
            postgresql_where=text("action_id IS NOT NULL"),
        ),
        Index("uq_ledger_entry_reverses_id", "reverses_id", unique=True),
    )


# Append-only: refuse any UPDATE of a ledger row. Migration 0004 runs the same two
# statements; this covers `create_all` (the tests). One statement each: asyncpg prepares
# what it runs, and a prepared statement holds one command.
LEDGER_NO_UPDATE = (
    """
CREATE OR REPLACE FUNCTION ledger_entry_no_update() RETURNS trigger AS $$
BEGIN
  RAISE EXCEPTION 'ledger_entry rows are append-only: add a reversal instead';
END;
$$ LANGUAGE plpgsql
""",
    """
CREATE TRIGGER ledger_entry_no_update BEFORE UPDATE ON ledger_entry
  FOR EACH ROW EXECUTE FUNCTION ledger_entry_no_update()
""",
)
for _statement in LEDGER_NO_UPDATE:
    event.listen(LedgerEntry.__table__, "after_create", DDL(_statement))


class PushSubscription(TimestampMixin, Base):
    """One phone's web-push subscription (ARCHITECTURE §12). Added only by the lawyer's own
    tap in Settings; removed when they turn notifications off or the push service says the
    subscription is gone (HTTP 404/410). Demo workspaces get pushes only through this."""

    __tablename__ = "push_subscription"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("workspace.id", ondelete="CASCADE"), index=True
    )
    endpoint: Mapped[str] = mapped_column(Text, unique=True)
    p256dh: Mapped[str] = mapped_column(String(200))
    auth: Mapped[str] = mapped_column(String(100))
    device_label: Mapped[str | None] = mapped_column(String(80))
    last_ok_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    fail_count: Mapped[int] = mapped_column(Integer, default=0, server_default="0")


class NotificationStatus(StrEnum):
    pending = "pending"
    sent = "sent"
    failed = "failed"
    skipped = "skipped"


class Notification(Base):
    """A push the scheduler owes the lawyer (ARCHITECTURE §12.2). `dedup_key` makes planning
    idempotent: each tick may try to plan it again, only the first insert counts. The payload
    carries no names (lock screens are public): only where to open the app."""

    __tablename__ = "notification"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    workspace_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("workspace.id", ondelete="CASCADE"))
    kind: Mapped[str] = mapped_column(String(32))
    dedup_key: Mapped[str] = mapped_column(String(200))
    due_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    status: Mapped[NotificationStatus] = mapped_column(
        _enum(NotificationStatus, "notification_status"), default=NotificationStatus.pending
    )
    attempts: Mapped[int] = mapped_column(Integer, default=0, server_default="0")
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_error: Mapped[str | None] = mapped_column(String(64))  # a status code, never text
    payload: Mapped[dict[str, str]] = mapped_column(JSONB, default=dict)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint("workspace_id", "dedup_key", name="uq_notification_dedup"),
        Index("ix_notification_due", "due_at", postgresql_where=text("status = 'pending'")),
    )
