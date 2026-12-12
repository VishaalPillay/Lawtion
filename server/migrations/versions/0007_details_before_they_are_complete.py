"""keep a detail given before the rest of it: a fee with no kind, a phone with no name

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-13 02:50:00.000000

Two columns become nullable and the fee's CHECK allows no kind; no row changes. ARCHITECTURE §13.
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

CHECK = "ck_fee_agreement_amount_for_kind"


def upgrade() -> None:
    op.alter_column("client", "name", existing_type=sa.String(length=200), nullable=True)
    op.alter_column("fee_agreement", "kind", existing_type=sa.String(length=32), nullable=True)
    op.drop_constraint(CHECK, "fee_agreement", type_="check")
    op.create_check_constraint(
        CHECK,
        "fee_agreement",
        "CASE WHEN kind IS NULL THEN COALESCE(appearance_fee_paise, total_paise, 0) > 0"
        " WHEN kind = 'per_appearance' THEN COALESCE(appearance_fee_paise, 0) > 0"
        " ELSE COALESCE(total_paise, 0) > 0 END",
    )


def downgrade() -> None:
    # The old shape cannot hold these: a fee with no kind goes, a missing name becomes blank.
    op.execute("DELETE FROM fee_agreement WHERE kind IS NULL")
    op.execute("UPDATE client SET name = '' WHERE name IS NULL")
    op.drop_constraint(CHECK, "fee_agreement", type_="check")
    op.create_check_constraint(
        CHECK,
        "fee_agreement",
        "(kind = 'per_appearance' AND appearance_fee_paise > 0)"
        " OR (kind IN ('fixed', 'per_stage') AND total_paise > 0)",
    )
    op.alter_column("fee_agreement", "kind", existing_type=sa.String(length=32), nullable=False)
    op.alter_column("client", "name", existing_type=sa.String(length=200), nullable=False)
