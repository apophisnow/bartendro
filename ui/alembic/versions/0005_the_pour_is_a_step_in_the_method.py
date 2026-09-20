"""the pour is a step in the method

A recipe has always been a procedure -- ice, stirring, straining, garnishing --
and the machine's own pour has always been assumed to come before all of it.
So every step a recipe carried was implicitly a finishing step, and a drink
that begins with preparation could not be written down truthfully. It got
written in the wrong order to compensate, or as instructions that arrive after
the moment they were about: put a shaker under the spout, offered to somebody
already holding a full glass.

This column says where in the method the machine takes its turn. Steps above it
are preparation and steps below are finishing, so the two groups come out of
the ordering that is already there rather than out of a second kind of step.

0 is "pour first", which is what every existing recipe means, so there is no
data to move -- only the column to add and a default to put in it. That is also
why the default is written into the table rather than left to the models: the
rows that exist when this runs are filled by the database, and the rows made
afterwards are filled by either.

One column on `drink`, and no batch block. SQLite does ALTER TABLE ADD COLUMN
natively, so the table is not rebuilt and none of the constraint-naming rules
apply -- which matters here, because `drink` has two foreign keys written in the
anonymous `Column(..., ForeignKey(...))` spelling, and a batch would have
demanded a hand-written copy_from describing the whole table for no gain at
all.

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
    op.add_column(
        "drink",
        sa.Column("steps_before_pour", sa.Integer(), nullable=False,
                  server_default="0"),
    )


def downgrade():
    """Every recipe goes back to pouring before its first step.

    Which is lossy in the way that matters: a recipe whose method was written
    with the pour in the middle keeps all of its steps, and they all become
    finishing steps again. The words survive; the one fact this column held
    does not, because there is nowhere else to put it.
    """
    op.drop_column("drink", "steps_before_pour")
