"""some ingredients are made rather than poured

Sweet and sour mix is equal parts simple syrup and citrus. A bar with simple
syrup, lemon juice and lime juice plumbed in can make it in the glass, and
should, rather than reporting every sour as unmakeable because no bottle is
labelled "sweet and sour".

This is not substitution. A substitute stands in one for one -- pour the Eagle
Rare where the recipe said Bourbon. A composition is a different thing
entirely: one line of a recipe becomes several pours in proportion, and it is
a property of the ingredient rather than of any recipe, so it is written once
and every sour benefits.

The parts are relative and nothing else, because what a recipe asks for sets
the volume: 30 ml of sweet and sour is 15 ml of syrup and 15 ml of citrus, and
the same row has to answer for 45 ml too.

Revision ID: 0004
Revises: 0003
"""

import sqlalchemy as sa
from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "ingredient_component",
        sa.Column("id", sa.Integer(), nullable=False),
        # What is being made.
        sa.Column("ingredient_id", sa.Integer(), nullable=False),
        # What goes into it. May be a category, in which case `split` decides
        # whether one of its members is chosen or all of them share the work.
        sa.Column("component_id", sa.Integer(), nullable=False),
        sa.Column("parts", sa.Float(), server_default="1"),
        # Divide these parts evenly between everything loaded underneath.
        # Citrus with lemon and lime both plumbed is half of each; with only
        # one, that one does all of it.
        sa.Column("split", sa.Boolean(), server_default="0"),
        sa.Column("sequence", sa.Integer(), server_default="0"),
        sa.ForeignKeyConstraint(["ingredient_id"], ["ingredient.id"]),
        sa.ForeignKeyConstraint(["component_id"], ["ingredient.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    with op.batch_alter_table("ingredient_component", schema=None) as batch:
        batch.create_index("ingredient_component_ndx", ["ingredient_id"], unique=False)


def downgrade():
    with op.batch_alter_table("ingredient_component", schema=None) as batch:
        batch.drop_index("ingredient_component_ndx")
    op.drop_table("ingredient_component")
