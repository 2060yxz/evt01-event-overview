"""返工第一轮：参与组织、模块阻塞项、任务关联编号

Revision ID: b7a1c4d92e10
Revises: 8e6c7d970156
Create Date: 2026-12-23 15:10:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = 'b7a1c4d92e10'
down_revision: Union[str, Sequence[str], None] = '8e6c7d970156'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    # 一场活动可登记多个参与组织（主办方、协办方…），各视图共用同一个活动编号
    op.create_table(
        'event_org',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('event_id', sa.UUID(), nullable=False),
        sa.Column('name', sa.String(length=200), nullable=False),
        sa.Column('org_role', sa.String(length=16), nullable=False),
        sa.Column('contact', sa.String(length=120), nullable=True),
        sa.Column('note', sa.Text(), nullable=True),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.String(length=64), nullable=False),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('deleted_at', sa.DateTime(timezone=True), nullable=True),
        sa.CheckConstraint(
            "org_role in ('主办方','协办方','承办方','支持单位','其他')", name='ck_event_org_role'
        ),
        sa.ForeignKeyConstraint(['event_id'], ['event.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
        sa.UniqueConstraint('event_id', 'name', 'org_role', name='uq_event_org'),
    )
    op.create_index('ix_event_org_event', 'event_org', ['event_id'])

    # 各模块上报的阻塞项（阻塞事项 = 状态为阻塞的任务 + 这份上报）
    op.create_table(
        'module_blocker',
        sa.Column('id', sa.UUID(), nullable=False),
        sa.Column('event_id', sa.UUID(), nullable=False),
        sa.Column('module', sa.String(length=64), nullable=False),
        sa.Column('title', sa.String(length=200), nullable=False),
        sa.Column('ref_id', sa.String(length=64), nullable=True),
        sa.Column('detail', sa.Text(), nullable=True),
        sa.Column('reported_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('resolved_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('created_by', sa.String(length=64), nullable=False),
        sa.ForeignKeyConstraint(['event_id'], ['event.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id'),
    )
    op.create_index('ix_module_blocker_event', 'module_blocker', ['event_id'])

    # 任务可关联合作 / 环节 / 物料（存对方编号）
    op.add_column('task', sa.Column('cooperation_ref', sa.String(length=64), nullable=True))
    op.add_column('task', sa.Column('stage_ref', sa.String(length=64), nullable=True))
    op.add_column('task', sa.Column('material_ref', sa.String(length=64), nullable=True))


def downgrade() -> None:
    op.drop_column('task', 'material_ref')
    op.drop_column('task', 'stage_ref')
    op.drop_column('task', 'cooperation_ref')
    op.drop_index('ix_module_blocker_event', table_name='module_blocker')
    op.drop_table('module_blocker')
    op.drop_index('ix_event_org_event', table_name='event_org')
    op.drop_table('event_org')
