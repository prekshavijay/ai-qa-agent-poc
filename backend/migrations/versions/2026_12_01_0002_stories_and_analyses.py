"""stories and analyses

Revision ID: 0002
Revises: 0001
Create Date: 2026-12-01 16:06:02.158846

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0002'
down_revision: Union[str, Sequence[str], None] = '0001'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('stories',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('story_id', sa.String(length=100), nullable=False),
    sa.Column('project_id', sa.String(length=100), nullable=True),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('acceptance_criteria', sa.JSON(), nullable=False),
    sa.Column('latest_analysis_version', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('stories', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_stories_story_id'), ['story_id'], unique=True)

    op.create_table('story_analyses',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('story_record_id', sa.Integer(), nullable=False),
    sa.Column('version_number', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=300), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('acceptance_criteria', sa.JSON(), nullable=False),
    sa.Column('analysis_status', sa.String(length=32), nullable=False),
    sa.Column('provider', sa.String(length=100), nullable=False),
    sa.Column('result', sa.JSON(), nullable=False),
    sa.Column('fingerprint', sa.String(length=64), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['story_record_id'], ['stories.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('story_record_id', 'version_number', name='uq_story_analyses_story_version')
    )
    with op.batch_alter_table('story_analyses', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_story_analyses_story_record_id'), ['story_record_id'], unique=False)

    op.create_table('story_requirements',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('analysis_id', sa.Integer(), nullable=False),
    sa.Column('requirement_id', sa.String(length=64), nullable=False),
    sa.Column('kind', sa.String(length=32), nullable=False),
    sa.Column('description', sa.Text(), nullable=False),
    sa.Column('priority', sa.String(length=16), nullable=False),
    sa.Column('testability_status', sa.String(length=32), nullable=False),
    sa.Column('source_acceptance_criterion', sa.Text(), nullable=True),
    sa.Column('category', sa.String(length=64), nullable=True),
    sa.ForeignKeyConstraint(['analysis_id'], ['story_analyses.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('analysis_id', 'requirement_id', name='uq_story_requirements_analysis_req')
    )
    with op.batch_alter_table('story_requirements', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_story_requirements_analysis_id'), ['analysis_id'], unique=False)

    with op.batch_alter_table('test_case_records', schema=None) as batch_op:
        batch_op.add_column(sa.Column('source_analysis_version', sa.Integer(), nullable=True))



def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('test_case_records', schema=None) as batch_op:
        batch_op.drop_column('source_analysis_version')

    with op.batch_alter_table('story_requirements', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_story_requirements_analysis_id'))

    op.drop_table('story_requirements')
    with op.batch_alter_table('story_analyses', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_story_analyses_story_record_id'))

    op.drop_table('story_analyses')
    with op.batch_alter_table('stories', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_stories_story_id'))

    op.drop_table('stories')
