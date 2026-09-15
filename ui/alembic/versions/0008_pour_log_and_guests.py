"""one pour log, and someone to attribute it to

drink_log and shot_log were two tables for one event -- shot_log's own
docstring said it should have been in drink_log and that a schema change had
been avoided. They are replaced by `pour`, plus `pour_ingredient` for what
actually left the bottles.

That second table is the point. The report used to work out ingredient volumes
by joining the log to the recipe *as it stands now*, which meant editing a
recipe rewrote last month's history -- and it reported every drink ingredient
as zero millilitres anyway, since drink_log recorded only a total. The pour
endpoint already computes the real per-ingredient amounts, after substitution
and after a mix is divided between its parts, and then threw them away.

`glass` and `user` arrive with it. A glass carries an NFC tag, a guest swipes
it, and the pour is logged to them. Those columns are nullable and unused for
now, but they belong to the history table, and adding them later would mean
migrating history rather than creating it.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "glass",
        sa.Column("id", sa.Integer(), primary_key=True),
        # As the reader reports it. Unique: one tag is one glass.
        sa.Column("nfc_uid", sa.UnicodeText(), nullable=False, unique=True),
        sa.Column("label", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("capacity_ml", sa.Integer(), nullable=False, server_default="0"),
        # Kept rather than deleted, so pours attributed to it stay attributed.
        sa.Column("retired", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "user",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False, unique=True),
        sa.Column("role", sa.UnicodeText(), nullable=False, server_default="guest"),
        # Null means there is no password, not that it is blank. Only a guest
        # may be in that state -- they are normally known by the glass instead.
        sa.Column("password_hash", sa.UnicodeText(), nullable=True),
        sa.Column("photo", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("last_seen", sa.Integer(), nullable=False, server_default="0"),
    )

    op.create_table(
        "pour",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("time", sa.Integer(), nullable=False, server_default="0"),
        # SET NULL rather than a dangling id: deleting a recipe used to leave
        # log rows pointing at nothing, which dropped them from the breakdown
        # while they still counted in the total.
        sa.Column("drink_id", sa.Integer(),
                  sa.ForeignKey("drink.id", ondelete="SET NULL"), nullable=True),
        # What it was called at the time, so a rename or a delete does not
        # take the history with it.
        sa.Column("drink_name", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("size_ml", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("glass_id", sa.Integer(), sa.ForeignKey("glass.id"), nullable=True),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id"), nullable=True),
    )
    op.create_index("ix_pour_time", "pour", ["time"])
    op.create_index("ix_pour_user", "pour", ["user_id"])

    op.create_table(
        "pour_ingredient",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("pour_id", sa.Integer(),
                  sa.ForeignKey("pour.id"), nullable=False),
        sa.Column("ingredient_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=False),
        sa.Column("ml", sa.Float(), nullable=False, server_default="0"),
    )
    op.create_index("ix_pour_ingredient_pour", "pour_ingredient", ["pour_id"])

    _carry_the_history_over()

    op.drop_table("drink_log")
    op.drop_table("shot_log")


def _carry_the_history_over():
    """Move drink_log and shot_log into pour, as faithfully as each allows.

    A drink pour keeps its recipe, name and size, but gets no ingredient lines:
    that detail was never recorded, and inventing it from today's recipe is the
    guesswork this migration exists to stop. So historical drinks contribute
    nothing to ingredient volumes, which is the truth about what was kept.

    A shot carries over whole -- ingredient and millilitres both -- because
    shot_log happened to record exactly the two things a pour line needs.
    """

    conn = op.get_bind()

    conn.execute(sa.text("""
        INSERT INTO pour (time, drink_id, drink_name, size_ml)
        SELECT l.time,
               CASE WHEN d.id IS NULL THEN NULL ELSE l.drink_id END,
               -- A name, even a placeholder one, for a row whose recipe was
               -- already gone. An empty name means "no recipe", which is how a
               -- shot is written -- so leaving it blank would quietly turn
               -- every drink of a deleted recipe into a shot.
               COALESCE(n.name, '(deleted recipe)'),
               l.size
          FROM drink_log l
          LEFT JOIN drink d ON d.id = l.drink_id
          LEFT JOIN drink_name n ON n.id = d.name_id
    """))

    for shot in conn.execute(sa.text(
            "SELECT ingredient_id, time, size FROM shot_log")).fetchall():
        # lastrowid rather than inserted_primary_key: the latter is only
        # populated for an insert() construct, and raises on a textual one.
        pour_id = conn.execute(
            sa.text("INSERT INTO pour (time, drink_id, drink_name, size_ml) "
                    "VALUES (:time, NULL, '', :size)"),
            {"time": shot.time, "size": shot.size},
        ).lastrowid
        conn.execute(
            sa.text("INSERT INTO pour_ingredient (pour_id, ingredient_id, ml) "
                    "VALUES (:pour, :ingredient, :ml)"),
            {"pour": pour_id, "ingredient": shot.ingredient_id, "ml": shot.size},
        )


def downgrade():
    """Put the two tables back, with what fits in them.

    Lossy on purpose, and the loss is the whole reason for going forward: a
    custom pour belongs to neither table, and a drink's ingredient lines have
    nowhere to go. Shots come back intact.
    """

    op.create_table(
        "drink_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("drink_id", sa.Integer(), sa.ForeignKey("drink.id"), nullable=False),
        sa.Column("time", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("size", sa.Integer(), nullable=False, server_default="-1"),
    )
    op.create_table(
        "shot_log",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ingredient_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=False),
        sa.Column("time", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("size", sa.Integer(), nullable=False, server_default="-1"),
    )

    conn = op.get_bind()
    conn.execute(sa.text("""
        INSERT INTO drink_log (drink_id, time, size)
        SELECT drink_id, time, size_ml FROM pour WHERE drink_id IS NOT NULL
    """))
    # A shot is the one-line pour of no particular recipe. A custom mix has
    # more than one line and is simply dropped: shot_log cannot hold it.
    conn.execute(sa.text("""
        INSERT INTO shot_log (ingredient_id, time, size)
        SELECT pi.ingredient_id, p.time, pi.ml
          FROM pour p
          JOIN pour_ingredient pi ON pi.pour_id = p.id
         WHERE p.drink_id IS NULL
           AND (SELECT COUNT(*) FROM pour_ingredient x WHERE x.pour_id = p.id) = 1
    """))

    op.drop_index("ix_pour_ingredient_pour", "pour_ingredient")
    op.drop_table("pour_ingredient")
    op.drop_index("ix_pour_user", "pour")
    op.drop_index("ix_pour_time", "pour")
    op.drop_table("pour")
    op.drop_table("user")
    op.drop_table("glass")
