"""debats et comptes rendus

Revision ID: 0003
Revises: 0002
Create Date: 2026-11-04 12:45:33.258815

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
    op.create_table('sitting',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('parliament_id', sa.Integer(), nullable=False),
    sa.Column('legislature_id', sa.Integer(), nullable=True),
    sa.Column('source_id', sa.String(length=64), nullable=False),
    sa.Column('report_source_id', sa.String(length=64), nullable=True),
    sa.Column('date', sa.Date(), nullable=True),
    sa.Column('number', sa.Integer(), nullable=True),
    sa.Column('day_number', sa.Integer(), nullable=True),
    sa.Column('session_label', sa.Text(), nullable=True),
    sa.Column('president_name', sa.Text(), nullable=True),
    sa.Column('report_status', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['legislature_id'], ['legislature.id'], ),
    sa.ForeignKeyConstraint(['parliament_id'], ['parliament.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parliament_id', 'source_id', name='uq_sitting_source')
    )
    with op.batch_alter_table('sitting', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_sitting_date'), ['date'], unique=False)
        batch_op.create_index(batch_op.f('ix_sitting_legislature_id'), ['legislature_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_sitting_parliament_id'), ['parliament_id'], unique=False)

    op.create_table('agenda_item',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('parliament_id', sa.Integer(), nullable=False),
    sa.Column('sitting_id', sa.Integer(), nullable=False),
    sa.Column('parent_id', sa.Integer(), nullable=True),
    sa.Column('source_id', sa.String(length=128), nullable=False),
    sa.Column('position', sa.Integer(), nullable=True),
    sa.Column('level', sa.Integer(), nullable=True),
    sa.Column('code', sa.Text(), nullable=True),
    sa.Column('title', sa.Text(), nullable=True),
    sa.Column('dossier_id', sa.Integer(), nullable=True),
    sa.Column('dossier_link_method', sa.Enum('source', 'seance', 'seance_titre', name='linkmethod', native_enum=False, length=16), nullable=True),
    sa.ForeignKeyConstraint(['dossier_id'], ['dossier.id'], ),
    sa.ForeignKeyConstraint(['parent_id'], ['agenda_item.id'], ),
    sa.ForeignKeyConstraint(['parliament_id'], ['parliament.id'], ),
    sa.ForeignKeyConstraint(['sitting_id'], ['sitting.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parliament_id', 'source_id', name='uq_agenda_item_source')
    )
    with op.batch_alter_table('agenda_item', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_agenda_item_dossier_id'), ['dossier_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_agenda_item_parent_id'), ['parent_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_agenda_item_parliament_id'), ['parliament_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_agenda_item_sitting_id'), ['sitting_id'], unique=False)

    op.create_table('speech',
    sa.Column('id', sa.BigInteger().with_variant(sa.Integer(), 'sqlite'), nullable=False),
    sa.Column('parliament_id', sa.Integer(), nullable=False),
    sa.Column('sitting_id', sa.Integer(), nullable=False),
    sa.Column('agenda_item_id', sa.Integer(), nullable=True),
    sa.Column('source_id', sa.String(length=128), nullable=False),
    sa.Column('position', sa.Integer(), nullable=True),
    sa.Column('member_id', sa.Integer(), nullable=True),
    sa.Column('speaker_source_id', sa.String(length=64), nullable=True),
    sa.Column('speaker_name', sa.Text(), nullable=True),
    sa.Column('speaker_role', sa.Text(), nullable=True),
    sa.Column('group_id', sa.Integer(), nullable=True),
    sa.Column('presiding', sa.Boolean(), nullable=False),
    sa.Column('kind', sa.Enum('speech', 'interruption', 'vote_procedure', 'procedure', name='speechkind', native_enum=False, length=16), nullable=False),
    sa.Column('code', sa.Text(), nullable=True),
    sa.Column('text', sa.Text(), nullable=False),
    sa.Column('video_time_s', sa.Float(), nullable=True),
    sa.Column('article_ref', sa.Text(), nullable=True),
    sa.Column('amendment_ref', sa.Text(), nullable=True),
    sa.ForeignKeyConstraint(['agenda_item_id'], ['agenda_item.id'], ),
    sa.ForeignKeyConstraint(['group_id'], ['political_group.id'], ),
    sa.ForeignKeyConstraint(['member_id'], ['member.id'], ),
    sa.ForeignKeyConstraint(['parliament_id'], ['parliament.id'], ),
    sa.ForeignKeyConstraint(['sitting_id'], ['sitting.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parliament_id', 'source_id', name='uq_speech_source')
    )
    with op.batch_alter_table('speech', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_speech_agenda_item_id'), ['agenda_item_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_speech_group_id'), ['group_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_speech_member_id'), ['member_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_speech_parliament_id'), ['parliament_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_speech_sitting_id'), ['sitting_id'], unique=False)

    with op.batch_alter_table('vote_event', schema=None) as batch_op:
        batch_op.add_column(sa.Column('sitting_id', sa.Integer(), nullable=True))
        batch_op.create_index(batch_op.f('ix_vote_event_sitting_id'), ['sitting_id'], unique=False)
        batch_op.create_foreign_key('fk_vote_event_sitting_id', 'sitting', ['sitting_id'], ['id'])



def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('vote_event', schema=None) as batch_op:
        batch_op.drop_constraint('fk_vote_event_sitting_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_vote_event_sitting_id'))
        batch_op.drop_column('sitting_id')

    with op.batch_alter_table('speech', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_speech_sitting_id'))
        batch_op.drop_index(batch_op.f('ix_speech_parliament_id'))
        batch_op.drop_index(batch_op.f('ix_speech_member_id'))
        batch_op.drop_index(batch_op.f('ix_speech_group_id'))
        batch_op.drop_index(batch_op.f('ix_speech_agenda_item_id'))

    op.drop_table('speech')
    with op.batch_alter_table('agenda_item', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_agenda_item_sitting_id'))
        batch_op.drop_index(batch_op.f('ix_agenda_item_parliament_id'))
        batch_op.drop_index(batch_op.f('ix_agenda_item_parent_id'))
        batch_op.drop_index(batch_op.f('ix_agenda_item_dossier_id'))

    op.drop_table('agenda_item')
    with op.batch_alter_table('sitting', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_sitting_parliament_id'))
        batch_op.drop_index(batch_op.f('ix_sitting_legislature_id'))
        batch_op.drop_index(batch_op.f('ix_sitting_date'))

    op.drop_table('sitting')
