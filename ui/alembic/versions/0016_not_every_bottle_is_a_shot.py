"""not every bottle is a shot

The shots list works most of it out on its own: nothing without alcohol in it,
and nothing the shelf files under bitters. Between them those cover the mixers
and the seasonings, which is nearly everything that should not be on it.

What they cannot cover is the rest -- the syrup that happens to be 20%, the
liqueur that belongs in a drink and nowhere near a glass on its own. There is
no property of those bottles that says so. Somebody standing behind the bar
knows, and the only honest way to record it is to let them say.

So a switch rather than another inference. False everywhere, because the rules
that exist already gave the right answer for every bottle on the machine when
this was written, and a new column should not silently change what a bar is
offering tonight.

Revision ID: 0016
Revises: 0015
"""

import sqlalchemy as sa
from alembic import op

revision = "0016"
down_revision = "0015"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.add_column(sa.Column("exclude_from_shots", sa.Boolean(),
                                   nullable=False, server_default="0"))


def downgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.drop_column("exclude_from_shots")
