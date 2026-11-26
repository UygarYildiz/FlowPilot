"""ajan_notu

Revision ID: c4a1d2e3f5b6
Revises: 5542274f50cf
Create Date: 2026-11-26 14:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = 'c4a1d2e3f5b6'
down_revision: Union[str, Sequence[str], None] = '5542274f50cf'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.add_column('agent_run', sa.Column('note', sa.Text(), nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    op.drop_column('agent_run', 'note')
