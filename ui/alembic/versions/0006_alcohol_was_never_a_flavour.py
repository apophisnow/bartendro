"""alcohol was never a flavour

`character` says what an ingredient tastes of, and one of the things it could
say was "Alcohol". That made every bottle carrying alcohol choose between two
true statements. Marked Alcohol, a sweet liqueur was a spirit the strength
control would scale and the sweetness control could not reach. Marked Sweet, it
became a bottle the machine did not think had any alcohol in it at all -- which
on this bar was Cointreau, Amaretto, Grand Marnier, Midori, both vermouths,
Campari and eighteen others: twenty-five bottles with alcohol in them that the
strength control would not touch.

The axis was never needed for the question. `abv` says how much alcohol is in
the bottle, in a number, and cannot be in two minds about it. So the flavour
axis keeps flavours and the arithmetic reads the strength off the strength.

Two values are cleared:

  1  Alcohol, for the reason above. Every row carrying it is left with the
     flavour unset, which now reads as "do not adjust this one" rather than as
     "nobody knows what it tastes like". Where such a row had no kind of bottle
     recorded either, it is filed as an Alcohol *kind* first -- that is the
     column the claim belongs in, and dropping the claim entirely would lose
     the one thing somebody actually told us.

  6  Garnish, retired long ago when a garnish became a kind of bottle rather
     than a flavour. One row was still holding it, with TYPE_GARNISH already
     set beside it, so there is nothing in it to preserve.

An ingredient marked Alcohol with an abv of 0 is the one case that loses
something: it stops being scaled by the strength control. It was already
contributing nothing to the blood-alcohol estimate, which reads abv too, so
the row was half-broken before this and the repair is to type in a number.
None exist on the machine this was written for.

Data only -- no column changes, so no batch block and none of the
constraint-naming rules apply.

Revision ID: 0006
Revises: 0005
"""

from alembic import op

revision = "0006"
down_revision = "0005"
branch_labels = None
depends_on = None

#: Retired values of `ingredient.character`. See the module docstring.
CHARACTER_ALCOHOL = 1
CHARACTER_GARNISH = 6

#: `ingredient.type`, which is where "this is a spirit" belongs.
TYPE_UNKNOWN = 0
TYPE_ALCOHOL = 1


def upgrade():
    # The kind first, so the claim is moved before the place it was made in is
    # cleared. Only where nothing has been said about the kind: a bottle
    # already filed as a Mixer or as Bitters has been classified by somebody
    # looking at a shelf, and that answer is better than this one.
    op.execute(
        "UPDATE ingredient SET type = %d"
        "  WHERE character = %d AND (type IS NULL OR type = %d)"
        % (TYPE_ALCOHOL, CHARACTER_ALCOHOL, TYPE_UNKNOWN)
    )
    op.execute(
        "UPDATE ingredient SET character = 0 WHERE character IN (%d, %d)"
        % (CHARACTER_ALCOHOL, CHARACTER_GARNISH)
    )


def downgrade():
    # Nothing to put back. Which rows were marked Alcohol is not recoverable
    # from what is left -- every bottle with an abv above zero is a candidate,
    # and that is a different set from the one somebody had typed in. Saying so
    # beats writing a downgrade that guesses.
    pass
