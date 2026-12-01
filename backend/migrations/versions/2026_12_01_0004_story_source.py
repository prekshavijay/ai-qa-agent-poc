"""story source

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-01 16:31:43.139064

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('stories', schema=None) as batch_op:
        batch_op.add_column(sa.Column('source', sa.String(length=32), server_default='manual', nullable=False))
        batch_op.add_column(sa.Column('external_url', sa.String(length=500), nullable=True))



def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('stories', schema=None) as batch_op:
        batch_op.drop_column('external_url')
        batch_op.drop_column('source')

