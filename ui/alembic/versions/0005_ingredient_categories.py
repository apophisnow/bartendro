"""categories live on the ingredient, not in a separate table

An ingredient group was only ever an abstract ingredient plus the products
that satisfy it, which is a parent and its children written across three
tables. Saying so directly lets a category be used in a recipe, edited beside
the ingredient it describes, and nested -- so Eagle Rare sits under Bourbon
under Whiskey, and a recipe asking for Whiskey finds it without anyone listing
it in the Whiskey group by hand.

Revision ID: 0005
Revises: 0004
"""

import sqlalchemy as sa
from alembic import op

revision = "0005"
down_revision = "0004"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("ingredient") as batch:
        # Can a recipe name this and have something else poured for it.
        batch.add_column(sa.Column("is_category", sa.Boolean(), server_default="0"))
        # The category this sits under, if any.
        batch.add_column(sa.Column("parent_id", sa.Integer(), nullable=True))
        # Preference order among siblings; lowest is poured first.
        batch.add_column(sa.Column("substitute_rank", sa.Integer(), server_default="0"))
        # A specific bottle that should never stand in for its category --
        # the good stuff, kept for when a recipe asks for it by name.
        batch.add_column(sa.Column("can_substitute", sa.Boolean(), server_default="1"))

    conn = op.get_bind()

    # Every ingredient heading a group becomes a category.
    conn.execute(sa.text("""
        UPDATE ingredient SET is_category = 1
         WHERE id IN (SELECT abstract_ingredient_id FROM ingredient_group)
    """))

    # Each member gets a parent. Where a member was listed in several groups,
    # the lowest group id wins and the rest are dropped: a tree has one parent,
    # and the flat table was being used to fake the nesting this replaces.
    conn.execute(sa.text("""
        UPDATE ingredient
           SET parent_id = (
                 SELECT g.abstract_ingredient_id
                   FROM ingredient_group_member m
                   JOIN ingredient_group g ON g.id = m.ingredient_group_id
                  WHERE m.ingredient_id = ingredient.id
               ORDER BY g.id
                  LIMIT 1
               ),
               substitute_rank = COALESCE((
                 SELECT m.sequence
                   FROM ingredient_group_member m
                   JOIN ingredient_group g ON g.id = m.ingredient_group_id
                  WHERE m.ingredient_id = ingredient.id
               ORDER BY g.id
                  LIMIT 1
               ), 0)
         WHERE id IN (SELECT ingredient_id FROM ingredient_group_member)
    """))

    # An ingredient cannot be its own parent, which the old table allowed.
    conn.execute(sa.text("UPDATE ingredient SET parent_id = NULL WHERE parent_id = id"))

    # The group tables are left in place. Nothing reads them after this, and
    # keeping them means the downgrade below is a real undo rather than a
    # promise -- they can be dropped once this has run on a real machine.


def downgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.drop_column("can_substitute")
        batch.drop_column("substitute_rank")
        batch.drop_column("parent_id")
        batch.drop_column("is_category")
