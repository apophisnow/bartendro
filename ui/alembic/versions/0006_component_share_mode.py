"""say which kind of "or" a mix means

Rows sharing a group covered for each other, and that one behaviour was being
asked to mean three things. "Lemon or lime" can mean use whichever is loaded
and both if both are, or use lemon and fall back to lime only if there is
none, or require both and make nothing without them. A bar wants all three at
different times and the difference matters in the glass.

So the group says which it is. `and` needs every row and gives each its own
share. `or` takes the first one loaded, at its own share, and the rest are
fallbacks. `and_or` is the shared one: whichever are loaded divide the share
between them, and a missing one leaves its part to the others.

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
    with op.batch_alter_table("ingredient_component") as batch:
        batch.add_column(sa.Column("share_mode", sa.String(8), server_default="and"))

    # Anything already grouped meant the sharing kind, which was all a group
    # could mean before this.
    op.execute("UPDATE ingredient_component SET share_mode = 'and_or' WHERE share_group != 0")


def downgrade():
    with op.batch_alter_table("ingredient_component") as batch:
        batch.drop_column("share_mode")
