"""money and intake: fee agreements, the ledger, case contacts, new-case fields

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-12 12:00:00

Adds nullable columns and new tables only, so existing rows need no backfill.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0004"
down_revision: str | None = "0003"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


# Append-only ledger: refuse any UPDATE (the same SQL as LEDGER_NO_UPDATE in models.py,
# copied so this migration never changes with the models).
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


def _enum(name: str, *values: str) -> sa.Enum:
    return sa.Enum(*values, name=name, native_enum=False, length=32)


def _created_at() -> sa.Column[object]:
    return sa.Column(
        "created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False
    )


def upgrade() -> None:
    op.add_column(
        "workspace",
        sa.Column("next_receipt_no", sa.Integer(), server_default="1", nullable=False),
    )
    op.add_column(
        "cases",
        sa.Column(
            "our_side",
            _enum("our_side", "petitioner", "respondent", "complainant", "accused", "other"),
            nullable=True,
        ),
    )
    op.add_column(
        "cases",
        sa.Column("case_type", _enum("case_type", "criminal", "civil", "family"), nullable=True),
    )
    op.add_column("cases", sa.Column("opposite_advocate", sa.String(length=200), nullable=True))
    op.add_column(
        "cases", sa.Column("opposite_advocate_phone", sa.String(length=20), nullable=True)
    )
    op.add_column(
        "hearing_entry",
        sa.Column("appeared", sa.Boolean(), server_default=sa.text("true"), nullable=False),
    )

    op.create_table(
        "case_contact",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=False),
        sa.Column(
            "role", _enum("contact_role", "family", "surety", "witness", "other"), nullable=False
        ),
        sa.Column("relation", sa.String(length=100), nullable=True),
        _created_at(),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["client_id"], ["client.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("case_id", "client_id", name="uq_case_contact_person"),
    )
    op.create_index(
        op.f("ix_case_contact_workspace_id"), "case_contact", ["workspace_id"], unique=False
    )
    op.create_index(op.f("ix_case_contact_case_id"), "case_contact", ["case_id"], unique=False)

    op.create_table(
        "fee_agreement",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column(
            "kind", _enum("fee_kind", "per_appearance", "per_stage", "fixed"), nullable=False
        ),
        sa.Column("appearance_fee_paise", sa.BigInteger(), nullable=True),
        sa.Column("total_paise", sa.BigInteger(), nullable=True),
        sa.Column("advance_paise", sa.BigInteger(), nullable=True),
        sa.Column("effective_from", sa.Date(), nullable=False),
        sa.Column("superseded_at", sa.DateTime(timezone=True), nullable=True),
        _created_at(),
        sa.CheckConstraint(
            "(kind = 'per_appearance' AND appearance_fee_paise > 0)"
            " OR (kind IN ('fixed', 'per_stage') AND total_paise > 0)",
            name="ck_fee_agreement_amount_for_kind",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        op.f("ix_fee_agreement_workspace_id"), "fee_agreement", ["workspace_id"], unique=False
    )
    op.create_index(op.f("ix_fee_agreement_case_id"), "fee_agreement", ["case_id"], unique=False)
    op.create_index(
        "uq_fee_agreement_current",
        "fee_agreement",
        ["case_id"],
        unique=True,
        postgresql_where=sa.text("superseded_at IS NULL"),
    )

    op.create_table(
        "ledger_entry",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("workspace_id", sa.Uuid(), nullable=False),
        sa.Column("case_id", sa.Uuid(), nullable=False),
        sa.Column("client_id", sa.Uuid(), nullable=True),
        sa.Column(
            "kind",
            _enum(
                "ledger_kind",
                "appearance_fee",
                "stage_fee",
                "fixed_fee",
                "payment",
                "write_off",
                "reversal",
            ),
            nullable=False,
        ),
        sa.Column("amount_paise", sa.BigInteger(), nullable=False),
        sa.Column("occurred_on", sa.Date(), nullable=False),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("hearing_entry_id", sa.Uuid(), nullable=True),
        sa.Column("reverses_id", sa.Uuid(), nullable=True),
        sa.Column(
            "method",
            _enum("payment_method", "cash", "upi", "bank", "cheque", "other"),
            nullable=True,
        ),
        sa.Column("receipt_no", sa.Integer(), nullable=True),
        sa.Column("note", sa.String(length=300), nullable=True),
        sa.Column("action_id", sa.Uuid(), nullable=True),
        sa.CheckConstraint(
            "(kind IN ('appearance_fee', 'stage_fee', 'fixed_fee') AND amount_paise > 0)"
            " OR (kind IN ('payment', 'write_off') AND amount_paise < 0)"
            " OR (kind = 'reversal' AND amount_paise <> 0)",
            name="ck_ledger_entry_sign_for_kind",
        ),
        sa.ForeignKeyConstraint(["case_id"], ["cases.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["client_id"], ["client.id"]),
        sa.ForeignKeyConstraint(["hearing_entry_id"], ["hearing_entry.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["reverses_id"], ["ledger_entry.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workspace_id"], ["workspace.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_ledger_entry_workspace_case", "ledger_entry", ["workspace_id", "case_id"], unique=False
    )
    op.create_index(
        "uq_ledger_entry_appearance_fee",
        "ledger_entry",
        ["hearing_entry_id"],
        unique=True,
        postgresql_where=sa.text("kind = 'appearance_fee'"),
    )
    op.create_index(
        "uq_ledger_entry_receipt_no",
        "ledger_entry",
        ["workspace_id", "receipt_no"],
        unique=True,
        postgresql_where=sa.text("receipt_no IS NOT NULL"),
    )
    op.create_index(
        "uq_ledger_entry_action_id",
        "ledger_entry",
        ["workspace_id", "action_id"],
        unique=True,
        postgresql_where=sa.text("action_id IS NOT NULL"),
    )
    op.create_index("uq_ledger_entry_reverses_id", "ledger_entry", ["reverses_id"], unique=True)
    for statement in LEDGER_NO_UPDATE:
        op.execute(statement)


def downgrade() -> None:
    op.execute("DROP TRIGGER IF EXISTS ledger_entry_no_update ON ledger_entry")
    op.execute("DROP FUNCTION IF EXISTS ledger_entry_no_update()")
    op.drop_table("ledger_entry")
    op.drop_table("fee_agreement")
    op.drop_table("case_contact")
    op.drop_column("hearing_entry", "appeared")
    op.drop_column("cases", "opposite_advocate_phone")
    op.drop_column("cases", "opposite_advocate")
    op.drop_column("cases", "case_type")
    op.drop_column("cases", "our_side")
    op.drop_column("workspace", "next_receipt_no")
