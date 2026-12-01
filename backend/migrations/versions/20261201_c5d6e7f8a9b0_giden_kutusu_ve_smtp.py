"""giden_kutusu_ve_smtp

Revision ID: c5d6e7f8a9b0
Revises: b4c5d6e7f8a9
Create Date: 2026-12-01 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers, used by Alembic.
revision: str = "c5d6e7f8a9b0"
down_revision: str | Sequence[str] | None = "b4c5d6e7f8a9"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("mailbox", sa.Column("smtp_host", sa.String(length=255), nullable=True))
    op.add_column("mailbox", sa.Column("smtp_port", sa.Integer(), nullable=True))
    op.add_column(
        "mailbox",
        sa.Column("smtp_security", sa.String(length=16), nullable=False, server_default="ssl"),
    )
    op.add_column("mailbox", sa.Column("from_address", sa.String(length=320), nullable=True))

    op.create_table(
        "outbound_email",
        sa.Column("id", sa.Uuid(), primary_key=True, nullable=False),
        sa.Column(
            "proposal_id",
            sa.Uuid(),
            sa.ForeignKey("proposal.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "email_id",
            sa.Uuid(),
            sa.ForeignKey("email.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "mailbox_id",
            sa.Uuid(),
            sa.ForeignKey("mailbox.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "to_addrs",
            postgresql.ARRAY(sa.String(length=320)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column(
            "cc_addrs",
            postgresql.ARRAY(sa.String(length=320)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("subject", sa.Text(), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("message_id", sa.String(length=998), nullable=False, unique=True),
        sa.Column("in_reply_to", sa.String(length=998), nullable=True),
        sa.Column("references", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="queued"),
        sa.Column("mode", sa.String(length=16), nullable=False),
        sa.Column(
            "actual_recipients",
            postgresql.ARRAY(sa.String(length=320)),
            nullable=False,
            server_default="{}",
        ),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("next_attempt_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_outbound_email_email_id", "outbound_email", ["email_id"])
    op.create_index(
        "ix_outbound_email_status_next", "outbound_email", ["status", "next_attempt_at"]
    )


def downgrade() -> None:
    op.drop_index("ix_outbound_email_status_next", table_name="outbound_email")
    op.drop_index("ix_outbound_email_email_id", table_name="outbound_email")
    op.drop_table("outbound_email")
    op.drop_column("mailbox", "from_address")
    op.drop_column("mailbox", "smtp_security")
    op.drop_column("mailbox", "smtp_port")
    op.drop_column("mailbox", "smtp_host")
