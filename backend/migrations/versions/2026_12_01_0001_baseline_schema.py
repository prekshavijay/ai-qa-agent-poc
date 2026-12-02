"""baseline schema

Revision ID: 0001
Revises: 
Create Date: 2026-12-01 16:03:44.746164

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision: str = '0001'
down_revision: Union[str, Sequence[str], None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    """Upgrade schema."""
    op.create_table('qa_execution_runs',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('run_id', sa.String(length=64), nullable=False),
    sa.Column('story_id', sa.String(length=100), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('trigger_source', sa.String(length=32), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('total_test_cases', sa.Integer(), nullable=False),
    sa.Column('passed_count', sa.Integer(), nullable=False),
    sa.Column('failed_count', sa.Integer(), nullable=False),
    sa.Column('blocked_count', sa.Integer(), nullable=False),
    sa.Column('not_run_count', sa.Integer(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('qa_execution_runs', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_qa_execution_runs_run_id'), ['run_id'], unique=True)
        batch_op.create_index(batch_op.f('ix_qa_execution_runs_status'), ['status'], unique=False)
        batch_op.create_index(batch_op.f('ix_qa_execution_runs_story_id'), ['story_id'], unique=False)

    op.create_table('test_case_records',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('test_case_id', sa.String(length=64), nullable=False),
    sa.Column('story_id', sa.String(length=100), nullable=False),
    sa.Column('requirement_id', sa.String(length=64), nullable=False),
    sa.Column('acceptance_criterion_id', sa.String(length=64), nullable=True),
    sa.Column('current_version', sa.Integer(), nullable=False),
    sa.Column('review_status', sa.String(length=32), nullable=False),
    sa.Column('linked_requirement_ids', sa.JSON(), nullable=False),
    sa.Column('linked_acceptance_criterion_ids', sa.JSON(), nullable=False),
    sa.Column('generation_fingerprint', sa.String(length=64), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('story_id', 'test_case_id', name='uq_test_case_records_story_test_case')
    )
    with op.batch_alter_table('test_case_records', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_test_case_records_generation_fingerprint'), ['generation_fingerprint'], unique=False)
        batch_op.create_index(batch_op.f('ix_test_case_records_review_status'), ['review_status'], unique=False)
        batch_op.create_index(batch_op.f('ix_test_case_records_story_id'), ['story_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_test_case_records_test_case_id'), ['test_case_id'], unique=False)

    op.create_table('test_case_versions',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('test_case_record_id', sa.Integer(), nullable=False),
    sa.Column('version_number', sa.Integer(), nullable=False),
    sa.Column('title', sa.String(length=500), nullable=False),
    sa.Column('objective', sa.Text(), nullable=False),
    sa.Column('test_type', sa.String(length=32), nullable=False),
    sa.Column('priority', sa.String(length=32), nullable=False),
    sa.Column('preconditions', sa.JSON(), nullable=False),
    sa.Column('test_data', sa.JSON(), nullable=False),
    sa.Column('steps', sa.JSON(), nullable=False),
    sa.Column('expected_result', sa.Text(), nullable=False),
    sa.Column('automation_suitability', sa.String(length=32), nullable=False),
    sa.Column('assumptions', sa.JSON(), nullable=False),
    sa.Column('needs_clarification', sa.Boolean(), nullable=False),
    sa.Column('is_approved_snapshot', sa.Boolean(), nullable=False),
    sa.Column('is_original', sa.Boolean(), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['test_case_record_id'], ['test_case_records.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('test_case_record_id', 'version_number', name='uq_test_case_versions_record_version')
    )
    with op.batch_alter_table('test_case_versions', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_test_case_versions_test_case_record_id'), ['test_case_record_id'], unique=False)

    op.create_table('automation_mappings',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('mapping_id', sa.String(length=64), nullable=False),
    sa.Column('story_id', sa.String(length=100), nullable=False),
    sa.Column('test_case_id', sa.String(length=64), nullable=False),
    sa.Column('test_case_record_id', sa.Integer(), nullable=False),
    sa.Column('approved_version_id', sa.Integer(), nullable=False),
    sa.Column('framework', sa.String(length=32), nullable=False),
    sa.Column('script_path', sa.String(length=500), nullable=False),
    sa.Column('test_identifier', sa.String(length=500), nullable=False),
    sa.Column('mapping_status', sa.String(length=32), nullable=False),
    sa.Column('automation_type', sa.String(length=32), nullable=False),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['approved_version_id'], ['test_case_versions.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['test_case_record_id'], ['test_case_records.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('automation_mappings', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_automation_mappings_approved_version_id'), ['approved_version_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_automation_mappings_mapping_id'), ['mapping_id'], unique=True)
        batch_op.create_index(batch_op.f('ix_automation_mappings_mapping_status'), ['mapping_status'], unique=False)
        batch_op.create_index(batch_op.f('ix_automation_mappings_story_id'), ['story_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_automation_mappings_test_case_id'), ['test_case_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_automation_mappings_test_case_record_id'), ['test_case_record_id'], unique=False)

    op.create_table('qa_execution_results',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('execution_run_id', sa.Integer(), nullable=False),
    sa.Column('test_case_id', sa.String(length=64), nullable=False),
    sa.Column('test_case_record_id', sa.Integer(), nullable=False),
    sa.Column('approved_version_id', sa.Integer(), nullable=False),
    sa.Column('status', sa.String(length=32), nullable=False),
    sa.Column('actual_result', sa.Text(), nullable=True),
    sa.Column('error_details', sa.Text(), nullable=True),
    sa.Column('evidence', sa.JSON(), nullable=False),
    sa.Column('started_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('completed_at', sa.DateTime(timezone=True), nullable=True),
    sa.Column('duration_seconds', sa.Float(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['approved_version_id'], ['test_case_versions.id'], ondelete='RESTRICT'),
    sa.ForeignKeyConstraint(['execution_run_id'], ['qa_execution_runs.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['test_case_record_id'], ['test_case_records.id'], ondelete='RESTRICT'),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('execution_run_id', 'test_case_id', name='uq_qa_execution_results_run_case')
    )
    with op.batch_alter_table('qa_execution_results', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_qa_execution_results_approved_version_id'), ['approved_version_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_qa_execution_results_execution_run_id'), ['execution_run_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_qa_execution_results_test_case_id'), ['test_case_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_qa_execution_results_test_case_record_id'), ['test_case_record_id'], unique=False)

    op.create_table('test_case_reviews',
    sa.Column('id', sa.Integer(), autoincrement=True, nullable=False),
    sa.Column('test_case_record_id', sa.Integer(), nullable=False),
    sa.Column('version_id', sa.Integer(), nullable=False),
    sa.Column('review_action', sa.String(length=32), nullable=False),
    sa.Column('reviewer_id', sa.String(length=100), nullable=True),
    sa.Column('comments', sa.Text(), nullable=True),
    sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('CURRENT_TIMESTAMP'), nullable=False),
    sa.ForeignKeyConstraint(['test_case_record_id'], ['test_case_records.id'], ondelete='CASCADE'),
    sa.ForeignKeyConstraint(['version_id'], ['test_case_versions.id'], ondelete='CASCADE'),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('test_case_reviews', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_test_case_reviews_test_case_record_id'), ['test_case_record_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_test_case_reviews_version_id'), ['version_id'], unique=False)



def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('test_case_reviews', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_test_case_reviews_version_id'))
        batch_op.drop_index(batch_op.f('ix_test_case_reviews_test_case_record_id'))

    op.drop_table('test_case_reviews')
    with op.batch_alter_table('qa_execution_results', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_qa_execution_results_test_case_record_id'))
        batch_op.drop_index(batch_op.f('ix_qa_execution_results_test_case_id'))
        batch_op.drop_index(batch_op.f('ix_qa_execution_results_execution_run_id'))
        batch_op.drop_index(batch_op.f('ix_qa_execution_results_approved_version_id'))

    op.drop_table('qa_execution_results')
    with op.batch_alter_table('automation_mappings', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_automation_mappings_test_case_record_id'))
        batch_op.drop_index(batch_op.f('ix_automation_mappings_test_case_id'))
        batch_op.drop_index(batch_op.f('ix_automation_mappings_story_id'))
        batch_op.drop_index(batch_op.f('ix_automation_mappings_mapping_status'))
        batch_op.drop_index(batch_op.f('ix_automation_mappings_mapping_id'))
        batch_op.drop_index(batch_op.f('ix_automation_mappings_approved_version_id'))

    op.drop_table('automation_mappings')
    with op.batch_alter_table('test_case_versions', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_test_case_versions_test_case_record_id'))

    op.drop_table('test_case_versions')
    with op.batch_alter_table('test_case_records', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_test_case_records_test_case_id'))
        batch_op.drop_index(batch_op.f('ix_test_case_records_story_id'))
        batch_op.drop_index(batch_op.f('ix_test_case_records_review_status'))
        batch_op.drop_index(batch_op.f('ix_test_case_records_generation_fingerprint'))

    op.drop_table('test_case_records')
    with op.batch_alter_table('qa_execution_runs', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_qa_execution_runs_story_id'))
        batch_op.drop_index(batch_op.f('ix_qa_execution_runs_status'))
        batch_op.drop_index(batch_op.f('ix_qa_execution_runs_run_id'))

    op.drop_table('qa_execution_runs')
