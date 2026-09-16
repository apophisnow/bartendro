"""the guest's own secret is a PIN

A password at a party is a thing nobody will do, which is why the machine has
always identified a guest by the glass in their hand. The password was there
for the one case a glass cannot cover -- getting your name back without it --
and carried as much friction as a login while buying less.

A PIN does that job better, and does a job the password never did: it is short
enough that somebody will actually set one, and it guards the two things a
found glass could otherwise reach, which are somebody's own blood-alcohol
figure and their own details. Tapping still logs a guest straight in, because a
keypad in front of a drink would undo what a tag is for.

So `ask_for_password` becomes `ask_for_pin`, carrying whatever the bar had set.
A bar that had turned the offer off still has it off.

Nothing is dropped. `user.password_hash` stays exactly where it is -- staff and
admins log in with it, guests who set one before this keep it and can still use
it, and `_fill_in` still refuses to overwrite it. What changes is what the
screens offer.

Revision ID: 0022
Revises: 0021
"""

import sqlalchemy as sa
from alembic import op

revision = "0022"
down_revision = "0021"
branch_labels = None
depends_on = None


def upgrade():
    op.execute(sa.text(
        "UPDATE option SET key = 'ask_for_pin' WHERE key = 'ask_for_password'"))


def downgrade():
    op.execute(sa.text(
        "UPDATE option SET key = 'ask_for_password' WHERE key = 'ask_for_pin'"))
