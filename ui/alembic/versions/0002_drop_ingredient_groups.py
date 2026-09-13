"""the substitution tables the ingredient tree replaced

A group was an abstract ingredient and an ordered list of products that could
stand in for it -- a parent and its children, spread across three tables. The
tree says that directly, and the data moved across when it arrived.

The tables stayed behind so that change could be stepped back. Nothing is
deployed but the one machine and the collapse to a single baseline took that
possibility with it, so what is left is two tables no model declares, three
endpoints nothing calls, and a query in the old drink page that would raise an
AttributeError if anything ever reached it -- it asks a group for
`ingredient_group_members`, and the relationship has been called `members` for
as long as it has existed.

Dropped conditionally: the baseline no longer creates them, so a database
built from scratch arrives here with nothing to do.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade():
    op.execute("DROP TABLE IF EXISTS ingredient_group_member")
    op.execute("DROP TABLE IF EXISTS ingredient_group")


def downgrade():
    # Recreates the shape but not the contents. The groups were folded into
    # ingredient.parent_id and nothing has written one since; anything coming
    # back this way wants the tree it was migrated into, not an empty pair of
    # tables pretending the history is still there.
    op.execute("""
        CREATE TABLE ingredient_group (
            id INTEGER NOT NULL,
            abstract_ingredient_id INTEGER NOT NULL,
            name TEXT NOT NULL,
            PRIMARY KEY (id),
            FOREIGN KEY(abstract_ingredient_id) REFERENCES ingredient (id)
        )
    """)
    op.execute("""
        CREATE TABLE ingredient_group_member (
            id INTEGER NOT NULL,
            ingredient_group_id INTEGER NOT NULL,
            ingredient_id INTEGER NOT NULL,
            sequence INTEGER,
            PRIMARY KEY (id),
            FOREIGN KEY(ingredient_group_id) REFERENCES ingredient_group (id),
            FOREIGN KEY(ingredient_id) REFERENCES ingredient (id)
        )
    """)
