"""demandeur du scrutin et mises au point

Revision ID: 0004
Revises: 0003
Create Date: 2026-12-17 18:00:00

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = '0004'
down_revision: Union[str, Sequence[str], None] = '0003'
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None

VOTE_POSITION = sa.Enum('for', 'against', 'abstention', 'not_voting', name='voteposition', native_enum=False, length=16)


def upgrade() -> None:
    """Upgrade schema."""
    with op.batch_alter_table('vote_event', schema=None) as batch_op:
        batch_op.add_column(sa.Column('requester', sa.Text(), nullable=True))
    with op.batch_alter_table('individual_vote', schema=None) as batch_op:
        batch_op.add_column(sa.Column('intended_position', VOTE_POSITION, nullable=True))


def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('individual_vote', schema=None) as batch_op:
        batch_op.drop_column('intended_position')
    with op.batch_alter_table('vote_event', schema=None) as batch_op:
        batch_op.drop_column('requester')
