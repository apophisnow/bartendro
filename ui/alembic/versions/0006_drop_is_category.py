"""a node is a node, and any of them can hold others

is_category was carried over from the group tables, where being abstract was a
real distinction: a group had one abstract ingredient and a list of products.
The tree does not work that way. Nothing in resolution ever read the flag --
not resolve, not the descendant walk, not the availability pass -- and every
gesture that could have tripped its one check, that a parent must be a
category, quietly set it first instead. A flag nothing reads and nothing can
refuse is a flag that will mislead whoever finds it next.

Filing a bottle under another bottle is still a mistake, it is just not one
worth a column: it is as visible as any other misplaced row, and as easy to
drag back out.

Revision ID: 0006
Revises: 0005
"""

import sqlalchemy as sa
from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.drop_column("is_category")


def downgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.add_column(sa.Column("is_category", sa.Boolean(), server_default="0"))

    # The old code refuses to file anything under an ingredient without this
    # set, so coming back to it with the column empty would leave the tree
    # uneditable. Anything currently holding something clearly qualifies.
    op.execute("""
        UPDATE ingredient SET is_category = 1
         WHERE id IN (SELECT DISTINCT parent_id FROM ingredient
                       WHERE parent_id IS NOT NULL)
    """)
