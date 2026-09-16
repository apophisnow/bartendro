"""which pump actually served it

The pour log says what left a bottle and how much. It has never said which
bottle, and nothing downstream could work it out: a bar may have two pumps of
the same gin plumbed in, exactly one of them pours, and which one is decided
inside the pour lock from levels read a moment earlier. By the time anything
else looks, that choice is gone.

Which was survivable while the answer was only of historical interest. It stops
being survivable next, because counting a vessel down means knowing which vessel
the liquid left -- and pricing a pour from the bottle that served it means the
same thing. Both are questions about a pump, asked of a log that recorded only
an ingredient.

So the mixer reports what it chose and the pour line writes it down, alongside
the strength and the price it already snapshots for the same reason: the
catalogue describes the machine now, and none of these questions is about now.

Null for an ingredient nobody pumped -- a garnish, an egg white -- and for every
row written before this existed. Nothing reads it yet.

Revision ID: 0025
Revises: 0024
"""

import sqlalchemy as sa
from alembic import op

revision = "0025"
down_revision = "0024"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("pour_ingredient") as batch:
        batch.add_column(sa.Column("dispenser_id", sa.Integer(),
                                   nullable=True))
        # Named, because batch mode copies a table by rebuilding it from its
        # constraints and an anonymous one has nothing to copy it by. See 0024.
        batch.create_foreign_key("pour_ingredient_dispenser_fk", "dispenser",
                                 ["dispenser_id"], ["id"])


def downgrade():
    with op.batch_alter_table("pour_ingredient") as batch:
        batch.drop_column("dispenser_id")
