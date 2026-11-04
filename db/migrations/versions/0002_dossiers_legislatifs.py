"""dossiers legislatifs

Revision ID: 0002
Revises: 0001
Create Date: 2026-11-04 12:24:27.660735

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
    op.create_table('dossier',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('parliament_id', sa.Integer(), nullable=False),
    sa.Column('legislature_id', sa.Integer(), nullable=True),
    sa.Column('source_id', sa.String(length=64), nullable=False),
    sa.Column('title', sa.Text(), nullable=False),
    sa.Column('procedure', sa.Text(), nullable=True),
    sa.Column('url_path', sa.Text(), nullable=True),
    sa.Column('last_step_code', sa.Text(), nullable=True),
    sa.Column('last_step_date', sa.Date(), nullable=True),
    sa.Column('promulgation_date', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['legislature_id'], ['legislature.id'], ),
    sa.ForeignKeyConstraint(['parliament_id'], ['parliament.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parliament_id', 'source_id', name='uq_dossier_source')
    )
    with op.batch_alter_table('dossier', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_dossier_legislature_id'), ['legislature_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_dossier_parliament_id'), ['parliament_id'], unique=False)

    op.create_table('document',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('parliament_id', sa.Integer(), nullable=False),
    sa.Column('dossier_id', sa.Integer(), nullable=True),
    sa.Column('legislature_id', sa.Integer(), nullable=True),
    sa.Column('source_id', sa.String(length=64), nullable=False),
    sa.Column('type', sa.Text(), nullable=True),
    sa.Column('subtype', sa.Text(), nullable=True),
    sa.Column('title', sa.Text(), nullable=True),
    sa.Column('short_title', sa.Text(), nullable=True),
    sa.Column('number', sa.Text(), nullable=True),
    sa.Column('deposit_date', sa.Date(), nullable=True),
    sa.ForeignKeyConstraint(['dossier_id'], ['dossier.id'], ),
    sa.ForeignKeyConstraint(['legislature_id'], ['legislature.id'], ),
    sa.ForeignKeyConstraint(['parliament_id'], ['parliament.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parliament_id', 'source_id', name='uq_document_source')
    )
    with op.batch_alter_table('document', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_document_dossier_id'), ['dossier_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_document_parliament_id'), ['parliament_id'], unique=False)

    op.create_table('document_author',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('parliament_id', sa.Integer(), nullable=False),
    sa.Column('document_id', sa.Integer(), nullable=False),
    sa.Column('member_id', sa.Integer(), nullable=True),
    sa.Column('actor_source_id', sa.String(length=64), nullable=False),
    sa.Column('role', sa.Text(), nullable=False),
    sa.Column('source_id', sa.Text(), nullable=False),
    sa.ForeignKeyConstraint(['document_id'], ['document.id'], ),
    sa.ForeignKeyConstraint(['member_id'], ['member.id'], ),
    sa.ForeignKeyConstraint(['parliament_id'], ['parliament.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parliament_id', 'source_id', name='uq_document_author_source')
    )
    with op.batch_alter_table('document_author', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_document_author_document_id'), ['document_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_document_author_member_id'), ['member_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_document_author_parliament_id'), ['parliament_id'], unique=False)

    op.create_table('dossier_step',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('parliament_id', sa.Integer(), nullable=False),
    sa.Column('dossier_id', sa.Integer(), nullable=False),
    sa.Column('parent_id', sa.Integer(), nullable=True),
    sa.Column('source_id', sa.String(length=64), nullable=False),
    sa.Column('code', sa.Text(), nullable=False),
    sa.Column('label', sa.Text(), nullable=True),
    sa.Column('date', sa.Date(), nullable=True),
    sa.Column('organ_source_id', sa.Text(), nullable=True),
    sa.Column('document_id', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['document_id'], ['document.id'], ),
    sa.ForeignKeyConstraint(['dossier_id'], ['dossier.id'], ),
    sa.ForeignKeyConstraint(['parent_id'], ['dossier_step.id'], ),
    sa.ForeignKeyConstraint(['parliament_id'], ['parliament.id'], ),
    sa.PrimaryKeyConstraint('id'),
    sa.UniqueConstraint('parliament_id', 'source_id', name='uq_dossier_step_source')
    )
    with op.batch_alter_table('dossier_step', schema=None) as batch_op:
        batch_op.create_index(batch_op.f('ix_dossier_step_dossier_id'), ['dossier_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_dossier_step_parent_id'), ['parent_id'], unique=False)
        batch_op.create_index(batch_op.f('ix_dossier_step_parliament_id'), ['parliament_id'], unique=False)

    with op.batch_alter_table('vote_event', schema=None) as batch_op:
        batch_op.add_column(sa.Column('subject_kind', sa.Enum('amendement', 'article', 'ensemble', 'motion', 'autre', name='subjectkind', native_enum=False, length=16), nullable=True))
        batch_op.add_column(sa.Column('dossier_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('dossier_step_id', sa.Integer(), nullable=True))
        batch_op.add_column(sa.Column('dossier_link_method', sa.Enum('source', 'seance', 'seance_titre', name='linkmethod', native_enum=False, length=16), nullable=True))
        batch_op.create_index(batch_op.f('ix_vote_event_dossier_id'), ['dossier_id'], unique=False)
        batch_op.create_foreign_key('fk_vote_event_dossier_step_id', 'dossier_step', ['dossier_step_id'], ['id'])
        batch_op.create_foreign_key('fk_vote_event_dossier_id', 'dossier', ['dossier_id'], ['id'])



def downgrade() -> None:
    """Downgrade schema."""
    with op.batch_alter_table('vote_event', schema=None) as batch_op:
        batch_op.drop_constraint('fk_vote_event_dossier_id', type_='foreignkey')
        batch_op.drop_constraint('fk_vote_event_dossier_step_id', type_='foreignkey')
        batch_op.drop_index(batch_op.f('ix_vote_event_dossier_id'))
        batch_op.drop_column('dossier_link_method')
        batch_op.drop_column('dossier_step_id')
        batch_op.drop_column('dossier_id')
        batch_op.drop_column('subject_kind')

    with op.batch_alter_table('dossier_step', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_dossier_step_parliament_id'))
        batch_op.drop_index(batch_op.f('ix_dossier_step_parent_id'))
        batch_op.drop_index(batch_op.f('ix_dossier_step_dossier_id'))

    op.drop_table('dossier_step')
    with op.batch_alter_table('document_author', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_document_author_parliament_id'))
        batch_op.drop_index(batch_op.f('ix_document_author_member_id'))
        batch_op.drop_index(batch_op.f('ix_document_author_document_id'))

    op.drop_table('document_author')
    with op.batch_alter_table('document', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_document_parliament_id'))
        batch_op.drop_index(batch_op.f('ix_document_dossier_id'))

    op.drop_table('document')
    with op.batch_alter_table('dossier', schema=None) as batch_op:
        batch_op.drop_index(batch_op.f('ix_dossier_parliament_id'))
        batch_op.drop_index(batch_op.f('ix_dossier_legislature_id'))

    op.drop_table('dossier')
