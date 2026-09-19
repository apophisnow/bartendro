"""a deleted glass lets go of its pours

Deleting a glass left every pour made into it holding an id that resolves to
nothing. `ws_glass_delete` says so in its own docstring -- "a deleted glass
leaves its pours pointing at nothing" -- and treats it as the price of a
delete that is only meant for a tag entered by mistake. Seven rows on the bar
machine had reached that state.

The same thing was already solved once, for recipes. `pour.drink_id` is
declared ON DELETE SET NULL and `_delete_drink` clears it by hand, because
SQLite honours the declaration only under PRAGMA foreign_keys ON and this
database does not set it -- which it cannot, while `dispenser.ingredient_id`
uses 0 to mean "nothing loaded" and there is no ingredient 0 to point at.

So this does both halves for glasses: the rows that are already orphaned are
cleared here, and the declaration is brought into line with `drink_id` so the
schema says what the endpoint does. The endpoint is what enforces it.

`copy_from` describes `pour` by hand rather than letting the batch rebuild
reflect it, because the point of the exercise is a foreign key's ON DELETE and
that is exactly the kind of thing a rebuild can quietly drop.

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def _pour_table(glass_ondelete):
    """`pour` as it stands, with the one clause this migration is about.

    Written out so the rebuild copies from a description rather than from
    reflection. Both foreign keys that carry an ON DELETE have to be named
    here, or the copy comes back without them.
    """
    return sa.Table(
        "pour",
        sa.MetaData(),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("time", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("drink_id", sa.Integer(),
                  sa.ForeignKey("drink.id", ondelete="SET NULL")),
        sa.Column("drink_name", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("size_ml", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("glass_id", sa.Integer(),
                  sa.ForeignKey("glass.id", ondelete=glass_ondelete)),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id")),
    )


def upgrade():
    # The rows that are already pointing nowhere. Cleared rather than deleted:
    # the pour happened, and what it went into is the only part that is gone.
    op.execute("""
        UPDATE pour SET glass_id = NULL
         WHERE glass_id IS NOT NULL
           AND glass_id NOT IN (SELECT id FROM glass)
    """)

    # `recreate="always"`, and it is not optional. There are no operations
    # inside the block -- the rebuild *is* the change, since an ON DELETE is
    # part of the table's definition and nothing else -- and without this
    # alembic sees an empty batch and skips the copy, leaving the clause off
    # and the migration silently doing only half its job.
    with op.batch_alter_table("pour", copy_from=_pour_table("SET NULL"),
                              recreate="always"):
        pass


def downgrade():
    """The clause goes; the rows it cleared are not coming back.

    Which glass a pour went into was already unknowable -- the glass had been
    deleted -- so there is nothing to restore and nothing that knew it.
    """
    with op.batch_alter_table("pour", copy_from=_pour_table(None),
                              recreate="always"):
        pass
