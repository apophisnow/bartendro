"""a section can be taken off the menu

The four headings the machine works out for itself -- Popular, Other, Virgin,
Hand Crafted -- have each had a switch since they arrived, because a bar that
does not want a Popular shelf needs a way to say so and there is no row to
delete. A section somebody typed had no such switch: it was on the menu or it
was deleted, and deleting it unfiles every drink under it.

Those are not the same act. Tiki comes off the menu in February and goes back
on in June, and doing that by deleting the section and re-filing eleven drinks
is not a thing anybody should have to know is the way.

    drink_style.shown   INTEGER NOT NULL DEFAULT 1

`1` for every existing row, because every existing section is on the menu --
there has never been a way for one not to be.

**What hiding a section does to its drinks.** They come off the menu with it,
which is the same rule Other already follows: a drink filed under Tiki is on
the menu *because* Tiki is, and there is nowhere else for it to appear. That
differs from Popular, Virgin and Hand Crafted, whose drinks are filed
somewhere else as well and stay on the menu under their own headings -- and
the arranger says which of the two a section is by counting what goes with it.

No `server_default` beyond the one the column carries, and no batch rebuild:
an added column is the one thing SQLite's ALTER does handle.

Revision ID: 0010
Revises: 0009
"""

import sqlalchemy as sa
from alembic import op

revision = "0010"
down_revision = "0009"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("drink_style",
                  sa.Column("shown", sa.Boolean(), nullable=False,
                            server_default="1"))


def downgrade():
    """Every section comes back onto the menu, which is what the old code does.

    There is nowhere else to put the answer: the column is the only record
    that a section was hidden, and the code before this reads every row as
    shown. A machine rolled back has its menu back in full, which is a
    visible change rather than a silent one and is the right way round.
    """
    op.drop_column("drink_style", "shown")
