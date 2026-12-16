"""Persist the transaction model score independently of fused risk."""

from __future__ import annotations

import sqlalchemy as sa
from alembic import op

revision = "0002_fraud_probability"
down_revision = "0001_initial"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "transaction_scores",
        sa.Column("fraud_probability", sa.Float(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("transaction_scores", "fraud_probability")
