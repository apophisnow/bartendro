"""a pump you point at rather than colour

Each pump could be given a colour of its own, shown on its LED and repeated as
a badge beside the ingredient on the menu. The idea was that a bottle on screen
and a glow at the back of the machine would be recognisably the same thing.

It did not work, for three reasons that compound.

Fifteen colours is fifteen things to remember, and nobody remembers them. The
palette had to space hues right round the wheel to keep neighbours apart, which
means the colours are arbitrary -- there is no reason gin is the teal one, so
there is nothing to learn, only a lookup table held in somebody's head.

A bar swaps bottles between pumps all evening. The colour belongs to the pump
and the thing anybody is actually looking for is the bottle, so every swap made
the mapping stale in exactly the situation it was supposed to help with.

And the colours live in the boards' own memory, so a power cycle forgot the lot
and a swapped board came back showing the last machine's. There was a button to
push them all again, which is a button that exists because the feature does not
hold.

What the feature was for -- which of these fifteen identical pumps is the one on
screen -- is answered better by pointing: everything else goes dark for twenty
seconds and the answer is the only thing still lit. Asked and answered in the
same moment, nothing to remember, nothing to go stale, and nothing to restore
after a power cycle. See `point_at_dispenser` in view/ws/dispenser.py.

The column goes. What is lost is a set of colours nobody could name.

Revision ID: 0028
Revises: 0027
"""

import sqlalchemy as sa
from alembic import op

revision = "0028"
down_revision = "0027"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("dispenser") as batch:
        batch.drop_column("led_color")


def downgrade():
    """The column comes back empty.

    Which is the honest outcome: every pump goes back to the stock animations,
    which is what a pump with no colour set has always shown, and is where a
    machine that never pressed the button already was.
    """
    with op.batch_alter_table("dispenser") as batch:
        batch.add_column(sa.Column("led_color", sa.UnicodeText(),
                                   server_default=""))
