"""name the alternatives in a mix rather than borrowing a category

0004 let a component point at a category and divide its share between
everything loaded underneath. Sweet and sour as two parts syrup to two parts
"citrus" gave 2:1:1 with lemon and lime plumbed in, which was the point.

But the tree says what a thing *is*, and orange juice is a citrus juice. Filing
one under that category -- a true and ordinary thing to do -- would quietly put
orange in every sour. A mix has to say which ingredients it means, not borrow a
category that was classifying them for another purpose entirely.

So alternatives are named: rows sharing a group divide that group's share
between whichever of them are loaded, weighted by their own parts. Sweet and
sour becomes two parts syrup, then lemon and lime sharing two parts between
them -- 2:1:1 with both, 1:1 with either, and orange juice can be filed
wherever it belongs without touching it.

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
    with op.batch_alter_table("ingredient_component") as batch:
        # Rows sharing a group are alternatives to each other. Zero stands
        # alone, which is what most components are.
        batch.add_column(sa.Column("share_group", sa.Integer(), server_default="0"))
        batch.drop_column("split")


def downgrade():
    with op.batch_alter_table("ingredient_component") as batch:
        batch.add_column(sa.Column("split", sa.Boolean(), server_default="0"))
        batch.drop_column("share_group")
