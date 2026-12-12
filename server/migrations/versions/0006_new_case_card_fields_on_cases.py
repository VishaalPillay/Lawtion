"""new-case card fields on cases

Revision ID: 0006
Revises: 0005
Create Date: 2026-12-13 02:25:09.857954

New columns only: the other side's own phone, the allegations in the lawyer's words, the
advance agreed at filing, and the history of later edits. Existing cases get their advance
from the fee on record, or else from a payment noted "Advance".
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision: str = "0006"
down_revision: str | None = "0005"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("cases", sa.Column("opposite_party_phone", sa.String(length=20), nullable=True))
    op.add_column(
        "cases",
        sa.Column(
            "allegations",
            postgresql.ARRAY(sa.Text()),
            server_default=sa.text("'{}'"),
            nullable=False,
        ),
    )
    op.add_column("cases", sa.Column("advance_paise", sa.BigInteger(), nullable=True))
    op.add_column(
        "cases",
        sa.Column(
            "corrections",
            postgresql.JSONB(astext_type=sa.Text()),
            server_default=sa.text("'[]'"),
            nullable=False,
        ),
    )
    op.execute(
        """
        UPDATE cases SET advance_paise = COALESCE(
            (SELECT f.advance_paise FROM fee_agreement f
              WHERE f.case_id = cases.id AND f.superseded_at IS NULL),
            (SELECT -SUM(l.amount_paise) FROM ledger_entry l
              WHERE l.case_id = cases.id AND l.kind = 'payment' AND l.note = 'Advance')
        )
        """
    )


def downgrade() -> None:
    op.drop_column("cases", "corrections")
    op.drop_column("cases", "advance_paise")
    op.drop_column("cases", "allegations")
    op.drop_column("cases", "opposite_party_phone")
