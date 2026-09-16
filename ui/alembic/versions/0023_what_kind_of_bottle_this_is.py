"""what kind of bottle this is, as opposed to what it tastes of

`character` has been asked two questions and can only answer one. It records
what a thing tastes of -- which is what the pour arithmetic reads, where sweet
and tart are the two the sweetness and tartness adjustments move -- and it has
also been the only place to ask what kind of bottle something is.

Those come apart on the shelf. `view/ws/drink.py` says so in as many words:

    Bitters are a kind of bottle, not a flavour. Campari tastes bitter and is a
    perfectly good shot; two dashes of Angostura is a seasoning, and nobody
    drinks a measure of it. `character` cannot tell them apart -- it records
    what a thing tastes of, and this machine has Campari down as Tart -- so the
    bar's own shelf is what decides, by the name on the bottle or on the
    category it is filed under.

The shelf deciding meant `re.compile(r'\\bbitters\\b')` against an ingredient's
name, walked up its parents. That is a good workaround for a missing field and
a bad substitute for one: it depends on what a bar happens to have typed, it
cannot be corrected without renaming a bottle, and it says nothing in any other
language.

So `type` is the missing field, and `character` goes back to being about taste.

The backfill is a guess, and deliberately a cheap one -- every row is editable
on the ingredients page afterwards, and the cost of a wrong guess is one bottle
in the wrong group rather than anything that pours:

  - what `character` called a garnish is a garnish, since that was always a
    kind of thing rather than a flavour
  - what the old regex called a seasoning is bitters, so the shots list comes
    out of this migration answering exactly as it went in
  - anything with alcohol in it is alcohol
  - everything else is a mixer

Nothing is dropped. CHARACTER_GARNISH keeps its number and stops being used,
the way 4 already had.

Revision ID: 0023
Revises: 0022
"""

import re

import sqlalchemy as sa
from alembic import op

revision = "0023"
down_revision = "0022"
branch_labels = None
depends_on = None

TYPE_UNKNOWN, TYPE_ALCOHOL, TYPE_MIXER, TYPE_BITTERS, TYPE_GARNISH = 0, 1, 2, 3, 4
CHARACTER_GARNISH = 6

#: The rule this migration exists to retire, kept here to run once against the
#: data it was deciding for. Repeated rather than imported: a migration
#: describes one moment, and must keep working after the code moves on.
SEASONING = re.compile(r"\bbitters\b", re.IGNORECASE)


def _seasoning(node_id, names, parents):
    """Whether this bottle, or anything it is filed under, reads as bitters."""
    seen = set()
    while node_id and node_id not in seen:
        seen.add(node_id)
        if SEASONING.search(names.get(node_id) or ""):
            return True
        node_id = parents.get(node_id)
    return False


def upgrade():
    with op.batch_alter_table("ingredient") as batch:
        batch.add_column(sa.Column("type", sa.Integer(), nullable=False,
                                   server_default="0"))

    conn = op.get_bind()
    rows = conn.execute(sa.text(
        "SELECT id, name, parent_id, abv, character FROM ingredient"
    )).fetchall()

    names = {row[0]: row[1] for row in rows}
    parents = {row[0]: row[2] for row in rows}

    for ingredient_id, _name, _parent, abv, character in rows:
        if character == CHARACTER_GARNISH:
            kind = TYPE_GARNISH
        elif _seasoning(ingredient_id, names, parents):
            kind = TYPE_BITTERS
        elif (abv or 0) > 0:
            kind = TYPE_ALCOHOL
        else:
            kind = TYPE_MIXER
        conn.execute(
            sa.text("UPDATE ingredient SET type = :kind WHERE id = :id"),
            {"kind": kind, "id": ingredient_id},
        )


def downgrade():
    """The column goes; what it knew goes back into `character` where it can.

    Only the garnishes, because they are the only ones `character` has a value
    for. A bar that had filed something as bitters loses that and falls back to
    the name-matching the older code does anyway -- which is the behaviour it
    had before this migration, so nothing is worse off than it was.
    """
    op.execute(sa.text(
        "UPDATE ingredient SET character = %d WHERE type = %d"
        % (CHARACTER_GARNISH, TYPE_GARNISH)))

    with op.batch_alter_table("ingredient") as batch:
        batch.drop_column("type")
