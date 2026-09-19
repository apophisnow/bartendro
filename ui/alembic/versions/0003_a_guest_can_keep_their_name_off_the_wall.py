"""a guest can keep their name off the wall

The board in the room says who ordered what, which is a bartender saying it out
loud and is most of the fun of having one. It is also a thing somebody can
reasonably not want, and the only person who can judge that is them.

Off by default, because a feed of anonymous drinks is not a feed and because a
setting that changes what a machine already does is a setting nobody asked for.
The people who want it will go and find it.

Only the public board. The reports behind a staff login still say who poured
what: that is the machine's record of its own night, and a guest opting out of
a wall display is not opting out of being served.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("user") as batch:
        batch.add_column(sa.Column("hide_on_wall", sa.Boolean(),
                                   nullable=False, server_default="0"))


def downgrade():
    with op.batch_alter_table("user") as batch:
        batch.drop_column("hide_on_wall")
