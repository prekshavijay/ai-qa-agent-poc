"""story refinements

Revision ID: 0003
Revises: 0002
Create Date: 2026-12-01 16:24:58.418432

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0003'
down_revision: Union[str, Sequence[str], None] = '0002'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('story_refinements',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('refinement_id', sa.String(length=64), nullable=False),
    sa.Column('story_record_id', sa.Integer(), nullable=False),
    sa.Column('base_analysis_version', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('provider', sa.String(length=100), nullable=False),
    sa.Column('provider_note', sa.Text(), nullable=False),
    sa.Column('original', sa.JSON(), nullable=False),
    sa.Column('reviewers', sa.JSON(), nullable=False),
    sa.Column('findings', sa.JSON(), nullable=False),
    sa.Column('proposal', sa.JSON(), nullable=False),
    sa.Column('applied_analysis_version', sa.Integer(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['story_record_id'], ['stories.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('story_refinements', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_story_refinements_refinement_id'), ['refinement_id'], unique=True)
        batch_op.create_index(batch_op.f('ix_story_refinements_story_record_id'), ['story_record_id'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('story_refinements', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_story_refinements_story_record_id'))
        batch_op.drop_index(batch_op.f('ix_story_refinements_refinement_id'))

    op.drop_table('story_refinements')
