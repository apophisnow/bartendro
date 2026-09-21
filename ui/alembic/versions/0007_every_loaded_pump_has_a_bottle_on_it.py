"""every loaded pump has a bottle on it

A pump used to hold an ingredient. It holds a *vessel* now, and the vessel
holds the ingredient -- which is the whole of the fix for a jug of vodka that
was relabelled water from the dispensers page and went on charging vodka
prices for a glass of tap water. `dispenser.ingredient_id` survives as a copy
of what is standing on the pump, written in one place and by nothing else.

Every machine in the world is the old shape: an ingredient on the dispenser
row and no vessel anywhere. This gives each of those pumps the vessel it is
now supposed to have, carrying the ingredient it was already loaded with.

**It changes nothing that anybody can see, and that is deliberate.** The rows
are created with no capacity, which is what keeps them inert:

  - `levels.counting()` wants a vessel with a size on it and returns None
    without one, so `state_of` goes on answering OK and every pump goes on
    pouring exactly as it did. That fallback is what an untagged machine has
    always run on.
  - The dispensers page draws a vessel only once somebody has told it
    something -- a size, a shape or a tag -- and none of these has any of the
    three, so no card gains a row.

The trap this is written around: a vessel *with* a capacity and no fill reads
as LEVEL_OUT, not as unknown. Giving these rows the catalogue bottle's size
would have emptied the menu on every machine that upgraded, every pump at
once, until somebody went round saying each one was full. Nobody would have
called that a migration; they would have called it the day the bar broke.

So the size is left unsaid, because it genuinely is: nobody has told this
machine how big its bottles are. It starts counting the first time somebody
says, which is a thing they have to go and do.

No tag. A tag is a row in `tag` pointing at the vessel, and these bottles have
no sticker on them -- their identity is the pump they are standing on, which
is a fair description of an anonymous bottle and is why taking one off throws
it away.

Data only -- no column changes, so no batch block and none of the
constraint-naming rules apply.

Revision ID: 0007
Revises: 0006
"""

from time import time

import sqlalchemy as sa
from alembic import op

revision = "0007"
down_revision = "0006"
branch_labels = None
depends_on = None

#: `glass.service`. See model/glass.py.
IN_SERVICE = "in"


def upgrade():
    now = int(time())
    bind = op.get_bind()

    # A pump at a time, rather than one INSERT..SELECT and one UPDATE to match
    # them up afterwards. Two pumps of the same gin are an ordinary thing to
    # have, and matching on the ingredient cannot tell their two new rows
    # apart -- `dispenser.glass_id` is unique, so the pair would race for the
    # same row and the second would fail the constraint. Creating each vessel
    # and pointing its own pump at it straight away has no such question in it.
    #
    # `ingredient_id != 0` is the loaded test: the column is not nullable and 0
    # is the sentinel for nothing, so a pump nobody has stocked is skipped and
    # stays skipped. `glass_id IS NULL` leaves a bar that already tags its
    # bottles entirely alone.
    loaded = bind.execute(
        sa.text("SELECT id, ingredient_id FROM dispenser"
                "  WHERE ingredient_id IS NOT NULL AND ingredient_id != 0"
                "    AND glass_id IS NULL"
                "  ORDER BY id")
    ).fetchall()

    for dispenser_id, ingredient_id in loaded:
        bind.execute(
            sa.text(
                "INSERT INTO glass (label, capacity_ml, type_id, service,"
                "                   created_at, user_id, claimed_at,"
                "                   ingredient_id, remaining_ml, filled_ml,"
                "                   cost, low_ml, out_ml)"
                " VALUES ('', 0, NULL, :service, :now, NULL, 0,"
                "         :ingredient, 0, 0, 0, 0, 0)"
            ),
            {"service": IN_SERVICE, "now": now, "ingredient": ingredient_id},
        )
        bind.execute(
            sa.text("UPDATE dispenser SET glass_id ="
                    "  (SELECT MAX(id) FROM glass)"
                    " WHERE id = :pump"),
            {"pump": dispenser_id},
        )


def downgrade():
    # Nothing to put back that is worth putting back. The pumps would keep
    # their ingredients -- that column was never dropped -- so undoing this is
    # deleting rows that describe real bottles, on the chance the database is
    # about to be read by older code. Saying so beats guessing which of them
    # were ours.
    pass
