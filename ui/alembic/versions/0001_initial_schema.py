"""the schema, as one piece

Seven migrations collapsed into the schema they were walking towards. They
described a decade of renames -- booze to ingredient, out to level_state, a
substitution table folded into a parent column -- against databases that no
longer exist anywhere. Nothing is deployed but this machine, so the history is
of no use to anyone and every fresh install was replaying it to arrive here.

Written out from the models, so the two are the same thing by construction
rather than by anyone remembering to keep them level. What the old chain left
behind goes with it: an index still called booze_name_ndx, a foreign key
called fk_drink_booze_step, tables rebuilt as `IF NOT EXISTS "drink"` by
batch operations, and two tables -- wanted_drink_list and
custom_drink_ingredient -- that no model declares and no code has mentioned in
years.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table('drink_name',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.UnicodeText(), nullable=False),
    sa.Column('sortname', sa.UnicodeText(), nullable=False),
    sa.Column('is_common', sa.Integer(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('ingredient',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('name', sa.UnicodeText(), nullable=False),
    sa.Column('brand', sa.UnicodeText(), nullable=True),
    sa.Column('desc', sa.UnicodeText(), nullable=False),
    sa.Column('abv', sa.Integer(), nullable=True),
    sa.Column('character', sa.Integer(), nullable=True),
    sa.Column('image_light', sa.UnicodeText(), nullable=True),
    sa.Column('image_dark', sa.UnicodeText(), nullable=True),
    sa.Column('external', sa.Boolean(), nullable=True),
    sa.Column('parent_id', sa.Integer(), nullable=True),
    sa.Column('substitute_rank', sa.Integer(), nullable=True),
    sa.Column('can_substitute', sa.Boolean(), nullable=True),
    sa.ForeignKeyConstraint(['parent_id'], ['ingredient.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('ingredient', schema=None) as batch_op:
        batch_op.create_index('ingredient_name_ndx', ['name'], unique=False)

    op.create_table('option',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('key', sa.UnicodeText(), nullable=False),
    sa.Column('value', sa.UnicodeText(), nullable=True),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('option', schema=None) as batch_op:
        batch_op.create_index('options_key_ndx', ['key'], unique=False)

    op.create_table('version',
    sa.Column('schema', sa.Integer(), nullable=False),
    sa.PrimaryKeyConstraint('schema')
    )
    op.create_table('dispenser',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ingredient_id', sa.Integer(), nullable=False),
    sa.Column('level_reading', sa.Integer(), nullable=True),
    sa.Column('level_state', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['ingredient_id'], ['ingredient.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('drink',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('desc', sa.UnicodeText(), nullable=False),
    sa.Column('name_id', sa.Integer(), nullable=False),
    sa.Column('sugg_size', sa.Integer(), nullable=True),
    sa.Column('style', sa.UnicodeText(), nullable=True),
    sa.Column('image_light', sa.UnicodeText(), nullable=True),
    sa.Column('image_dark', sa.UnicodeText(), nullable=True),
    sa.Column('popular', sa.Boolean(), nullable=True),
    sa.Column('available', sa.Boolean(), nullable=True),
    sa.ForeignKeyConstraint(['name_id'], ['drink_name.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('ingredient_group',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('abstract_ingredient_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.UnicodeText(), nullable=False),
    sa.ForeignKeyConstraint(['abstract_ingredient_id'], ['ingredient.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('shot_log',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ingredient_id', sa.Integer(), nullable=False),
    sa.Column('time', sa.Integer(), nullable=False),
    sa.Column('size', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['ingredient_id'], ['ingredient.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('custom_drink',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('drink_id', sa.Integer(), nullable=False),
    sa.Column('name', sa.UnicodeText(), nullable=False),
    sa.ForeignKeyConstraint(['drink_id'], ['drink.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('drink_log',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('drink_id', sa.Integer(), nullable=False),
    sa.Column('time', sa.Integer(), nullable=False),
    sa.Column('size', sa.Integer(), nullable=False),
    sa.ForeignKeyConstraint(['drink_id'], ['drink.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('drink_step',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('drink_id', sa.Integer(), nullable=False),
    sa.Column('seq', sa.Integer(), nullable=False),
    sa.Column('text', sa.UnicodeText(), nullable=False),
    sa.ForeignKeyConstraint(['drink_id'], ['drink.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('drink_step', schema=None) as batch_op:
        batch_op.create_index('drink_step_drink_ndx', ['drink_id', 'seq'], unique=False)

    op.create_table('ingredient_group_member',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('ingredient_group_id', sa.Integer(), nullable=False),
    sa.Column('ingredient_id', sa.Integer(), nullable=False),
    sa.Column('sequence', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['ingredient_group_id'], ['ingredient_group.id'], ),
    sa.ForeignKeyConstraint(['ingredient_id'], ['ingredient.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    op.create_table('drink_ingredient',
    sa.Column('id', sa.Integer(), nullable=False),
    sa.Column('drink_id', sa.Integer(), nullable=False),
    sa.Column('ingredient_id', sa.Integer(), nullable=False),
    sa.Column('value', sa.Float(), nullable=True),
    sa.Column('unit', sa.Integer(), nullable=True),
    sa.Column('step_id', sa.Integer(), nullable=True),
    sa.Column('manual', sa.Integer(), nullable=True),
    sa.ForeignKeyConstraint(['drink_id'], ['drink.id'], ),
    sa.ForeignKeyConstraint(['ingredient_id'], ['ingredient.id'], ),
    sa.ForeignKeyConstraint(['step_id'], ['drink_step.id'], ),
    sa.PrimaryKeyConstraint('id')
    )
    with op.batch_alter_table('drink_ingredient', schema=None) as batch_op:
        batch_op.create_index('drink_ingredient_drink_ndx', ['drink_id'], unique=False)


def downgrade():
    with op.batch_alter_table('drink_ingredient', schema=None) as batch_op:
        batch_op.drop_index('drink_ingredient_drink_ndx')

    op.drop_table('drink_ingredient')
    op.drop_table('ingredient_group_member')
    with op.batch_alter_table('drink_step', schema=None) as batch_op:
        batch_op.drop_index('drink_step_drink_ndx')

    op.drop_table('drink_step')
    op.drop_table('drink_log')
    op.drop_table('custom_drink')
    op.drop_table('shot_log')
    op.drop_table('ingredient_group')
    op.drop_table('drink')
    op.drop_table('dispenser')
    op.drop_table('version')
    with op.batch_alter_table('option', schema=None) as batch_op:
        batch_op.drop_index('options_key_ndx')

    op.drop_table('option')
    with op.batch_alter_table('ingredient', schema=None) as batch_op:
        batch_op.drop_index('ingredient_name_ndx')

    op.drop_table('ingredient')
    op.drop_table('drink_name')
