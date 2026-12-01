"""oneri_duzenleme

Revision ID: b4c5d6e7f8a9
Revises: a3b4c5d6e7f8
Create Date: 2026-12-01 17:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "b4c5d6e7f8a9"
down_revision: str | Sequence[str] | None = "a3b4c5d6e7f8"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column(
        "proposal",
        sa.Column("original_payload", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
    )
    op.add_column(
        "proposal",
        sa.Column("version", sa.Integer(), nullable=False, server_default="1"),
    )
    op.add_column("proposal", sa.Column("edited_by", sa.String(length=320), nullable=True))
    op.add_column("proposal", sa.Column("edited_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("proposal", "edited_at")
    op.drop_column("proposal", "edited_by")
    op.drop_column("proposal", "version")
    op.drop_column("proposal", "original_payload")
