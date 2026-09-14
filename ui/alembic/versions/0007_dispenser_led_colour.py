"""a colour for each pump

Every dispenser board drives its own RGB LED and answers to its own address,
so each can be told to hold a different colour. Matching that colour to the
badge on screen says which bottle a drink is waiting on without anyone reading
a label at the back of a machine in a dark room.

Stored per dispenser rather than per ingredient: the light belongs to the pump,
and swapping a bottle between pumps should not carry the colour with it.

Revision ID: 0007
Revises: 0006
"""

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("dispenser") as batch:
        # "#rrggbb", or blank for whatever the firmware does by default.
        batch.add_column(sa.Column("led_color", sa.UnicodeText(), server_default=""))


def downgrade():
    with op.batch_alter_table("dispenser") as batch:
        batch.drop_column("led_color")
