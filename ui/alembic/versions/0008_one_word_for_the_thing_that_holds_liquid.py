"""one word for the thing that holds liquid

`glass` has held bottles on pumps since the `container` table folded into it,
and the name has been wrong ever since. Five words were in use for one object
-- vessel, container, glass, jug, bottle -- roughly one per layer of the
stack, which is why reading across two of them was work. The table is the
bottom of that stack and so it goes first.

Renames, no shape changes. Every column keeps its type, its nullability and
its default, and no row is added, removed or altered. What moves is:

    glass            -> vessel
    glass_type       -> vessel_type
    tag.glass_id     -> tag.vessel_id
    refill.glass_id  -> refill.vessel_id
    pour.glass_id    -> pour.vessel_id
    dispenser.glass_id -> dispenser.vessel_id

and the constraints and indexes named after the old word with them.

**Why every referencing table is rebuilt by hand** rather than through
`batch_alter_table(...).alter_column(new_column_name=...)`. Batch mode copies
a table from a description, and the descriptions it can reflect are missing
exactly the things that matter here:

  - `tag_is_one_thing` is a CHECK, and reflection cannot see a CHECK at all.
    Worse, it mentions `glass_id` in its *text*, and nothing in alembic
    rewrites the text of a check when a column is renamed under it -- so the
    obliging version of this migration produces a table whose check names a
    column that is not there. SQLite accepts that DDL and then refuses every
    insert.
  - `tag_uid_live_undx` is partial, and reflection cannot see a `WHERE`
    clause either.
  - `pour.glass_id` carries `ON DELETE SET NULL`, which migration 0002 exists
    to add and which a reflected rebuild drops on the floor.
  - `dispenser_glass_fk` and `tag_glass_undx` are named after the old word,
    and a rename carries the name through unchanged. A constraint called
    `dispenser_glass_fk` on a column called `vessel_id` is the next reader's
    problem.

So each one is written out in the shape it is meant to end in, the rows are
copied across by name, and the old table is dropped. Longer, and there is
nothing in it that reflection has to be trusted with.

**SQLite rewrites foreign keys on a table rename.** Since 3.25,
`ALTER TABLE glass RENAME TO vessel` also rewrites `REFERENCES glass` in every
other table that names it. That is helpful and it is also why the tables below
are rebuilt *after* the rename rather than before: they arrive already
pointing at `vessel`, and the definitions here say so.

Verify with `.schema` against a populated database, not an empty one. An empty
schema will not tell you that the check constraint came through, and an empty
schema is not what anybody is running.

Revision ID: 0008
Revises: 0007
"""

import sqlalchemy as sa
from alembic import op

revision = "0008"
down_revision = "0007"
branch_labels = None
depends_on = None


def _meta(*targets):
    """A metadata holding stubs for the tables a definition points at.

    These are built one table at a time and then actually created, rather than
    handed to batch mode, so every foreign key has to resolve against
    something: `sa.MetaData()` on its own gives
    `NoReferencedTableError: could not find table 'vessel'`. A stub with an
    `id` is all the target a foreign key needs, and only the named table is
    ever created -- `Table.create` emits one statement, not the metadata.

    Never the table's own name among them, which would collide.
    """
    meta = sa.MetaData()
    for name in targets:
        sa.Table(name, meta, sa.Column("id", sa.Integer(), primary_key=True))
    return meta


def _vessel_type():
    """`vessel_type` as it is meant to end up.

    Rebuilt only to rename `glass_type_name_undx`. The rename of the table
    itself leaves the constraint's name inside the CREATE TABLE text, and a
    constraint named after the old word on a table named after the new one is
    the sort of loose end this migration is about.
    """
    return sa.Table(
        "vessel_type", sa.MetaData(),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.UnicodeText(), nullable=False),
        sa.Column("capacity_ml", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("low_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("out_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint("name", name="vessel_type_name_undx"),
    )


def _tag(column, vessel_table, undx, check):
    """`tag`, with the vessel column named either way.

    Both directions are written from one description so the upgrade and the
    downgrade cannot drift: the check constraint's text is built from the same
    column name the column is given, which is the mistake this guards against.
    """
    return sa.Table(
        "tag", _meta(vessel_table, "user"),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("uid", sa.UnicodeText(), nullable=False),
        sa.Column(column, sa.Integer(), sa.ForeignKey("%s.id" % vessel_table)),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id")),
        sa.Column("retired", sa.Boolean(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
        sa.UniqueConstraint(column, name=undx),
        # Exactly one. Written from `column` rather than spelled out, so it
        # cannot end up naming the column the table no longer has.
        sa.CheckConstraint(
            "(%s IS NOT NULL) + (user_id IS NOT NULL) = 1" % column, name=check),
    )


def _refill(column, vessel_table):
    return sa.Table(
        "refill", _meta(vessel_table, "dispenser", "ingredient", "user"),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(column, sa.Integer(), sa.ForeignKey("%s.id" % vessel_table)),
        sa.Column("dispenser_id", sa.Integer(), sa.ForeignKey("dispenser.id")),
        sa.Column("ingredient_id", sa.Integer(), sa.ForeignKey("ingredient.id")),
        sa.Column("volume_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("capacity_ml", sa.Float(), nullable=False, server_default="0"),
        sa.Column("cost", sa.Float(), nullable=False, server_default="0"),
        sa.Column("at", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("by_user_id", sa.Integer(), sa.ForeignKey("user.id")),
    )


def _pour(column, vessel_table):
    """`pour`, with both ON DELETE clauses written out.

    `drink_id` has one too and is nothing to do with this rename -- it is here
    because a rebuild that does not mention it loses it, which is the whole
    lesson of 0002.
    """
    return sa.Table(
        "pour", _meta(vessel_table, "drink", "user"),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("time", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("drink_id", sa.Integer(),
                  sa.ForeignKey("drink.id", ondelete="SET NULL")),
        sa.Column("drink_name", sa.UnicodeText(), nullable=False, server_default=""),
        sa.Column("size_ml", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(column, sa.Integer(),
                  sa.ForeignKey("%s.id" % vessel_table, ondelete="SET NULL")),
        sa.Column("user_id", sa.Integer(), sa.ForeignKey("user.id")),
    )


def _dispenser(column, vessel_table, fk):
    """`dispenser`, whose vessel pointer is a named foreign key.

    `ingredient_id` stays `nullable=False` with 0 for "nothing loaded". It is
    not this migration's business, and it is the reason `PRAGMA foreign_keys`
    is never turned on -- there is no ingredient row 0 for it to point at.
    """
    return sa.Table(
        "dispenser", _meta(vessel_table, "ingredient"),
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("ingredient_id", sa.Integer(),
                  sa.ForeignKey("ingredient.id"), nullable=False),
        sa.Column("level_reading", sa.Integer(), server_default="0"),
        sa.Column("level_state", sa.Integer(), server_default="0"),
        sa.Column(column, sa.Integer()),
        sa.ForeignKeyConstraint([column], ["%s.id" % vessel_table], name=fk),
    )


def _swap(table, columns, becomes):
    """Replace `table` with `becomes`, copying every row across by name.

    **The new table is built under a temporary name and renamed into place**,
    rather than the old one being moved aside first. The obvious way round is
    wrong, and wrong in a way that a row count will not show: SQLite rewrites
    foreign keys on a rename, so `ALTER TABLE dispenser RENAME TO
    _old_dispenser` also rewrote `refill.dispenser_id` to point at
    `_old_dispenser` -- and then `_old_dispenser` was dropped, leaving `refill`
    naming a table that does not exist. Caught by reading `.schema refill`
    after the fact and by nothing else.

    This way round, the only rename is of `_new_<table>`, which nothing has
    ever referenced, so nothing is rewritten. That makes the calls below
    order-independent, which is the property worth having: any ordering rule
    subtle enough to need a comment is one the next migration gets wrong.

    Dropping a table other tables still reference is fine here only because
    this database never sets `PRAGMA foreign_keys` -- see model/pour.py. With
    it on, the drop would have to come after the referrers.

    The columns are listed explicitly rather than `SELECT *`, which copies by
    position and would quietly survive a column being inserted into the middle
    of one of these definitions.
    """
    new = "_new_%s" % table
    becomes.name = new
    becomes.create(op.get_bind())
    op.execute("INSERT INTO %s (%s) SELECT %s FROM %s"
               % (new, ", ".join(columns[1]), ", ".join(columns[0]), table))
    op.drop_table(table)
    op.rename_table(new, table)


#: The columns of each table, old spelling and new, in one order so the INSERT
#: and the SELECT line up. Only the vessel pointer differs between the two.
_TAG = (["id", "uid", "glass_id", "user_id", "retired", "created_at"],
        ["id", "uid", "vessel_id", "user_id", "retired", "created_at"])
_REFILL = (["id", "glass_id", "dispenser_id", "ingredient_id", "volume_ml",
            "capacity_ml", "cost", "at", "by_user_id"],
           ["id", "vessel_id", "dispenser_id", "ingredient_id", "volume_ml",
            "capacity_ml", "cost", "at", "by_user_id"])
_POUR = (["id", "time", "drink_id", "drink_name", "size_ml", "glass_id", "user_id"],
         ["id", "time", "drink_id", "drink_name", "size_ml", "vessel_id", "user_id"])
_DISPENSER = (["id", "ingredient_id", "level_reading", "level_state", "glass_id"],
              ["id", "ingredient_id", "level_reading", "level_state", "vessel_id"])


def upgrade():
    # The indexes first, and the ones over the column being renamed have to go
    # before it does -- a copy would otherwise rebuild them against a column on
    # its way out. `tag_uid_live_undx` is not over it and goes anyway, because
    # its table is about to be replaced underneath it.
    op.drop_index("tag_uid_live_undx", table_name="tag")
    op.drop_index("ix_refill_glass", table_name="refill")
    op.drop_index("dispenser_glass_undx", table_name="dispenser")

    # The two tables. SQLite rewrites `REFERENCES glass` in tag, refill, pour
    # and dispenser as it goes, so everything rebuilt below arrives pointing at
    # `vessel` already.
    op.rename_table("glass", "vessel")
    op.rename_table("glass_type", "vessel_type")
    with op.batch_alter_table("vessel_type", copy_from=_vessel_type(),
                              recreate="always"):
        pass

    _swap("tag", _TAG,
          _tag("vessel_id", "vessel", "tag_vessel_undx", "tag_is_one_thing"))
    _swap("refill", _REFILL, _refill("vessel_id", "vessel"))
    _swap("pour", _POUR, _pour("vessel_id", "vessel"))
    _swap("dispenser", _DISPENSER,
          _dispenser("vessel_id", "vessel", "dispenser_vessel_fk"))

    op.create_index("tag_uid_live_undx", "tag", ["uid"], unique=True,
                    sqlite_where=sa.text("retired = 0"))
    op.create_index("ix_refill_vessel", "refill", ["vessel_id", "at"])
    op.create_index("dispenser_vessel_undx", "dispenser", ["vessel_id"],
                    unique=True)


def downgrade():
    """Back to `glass`, which is a real thing to want: a machine rolled back to
    the previous release runs code that knows no other name."""
    op.drop_index("dispenser_vessel_undx", table_name="dispenser")
    op.drop_index("ix_refill_vessel", table_name="refill")
    op.drop_index("tag_uid_live_undx", table_name="tag")

    _swap("dispenser", (_DISPENSER[1], _DISPENSER[0]),
          _dispenser("glass_id", "vessel", "dispenser_glass_fk"))
    _swap("pour", (_POUR[1], _POUR[0]), _pour("glass_id", "vessel"))
    _swap("refill", (_REFILL[1], _REFILL[0]), _refill("glass_id", "vessel"))
    _swap("tag", (_TAG[1], _TAG[0]),
          _tag("glass_id", "vessel", "tag_glass_undx", "tag_is_one_thing"))

    # After the columns, so the rebuilds above are all done while the table is
    # still called `vessel` and their foreign keys resolve.
    with op.batch_alter_table("vessel_type", copy_from=sa.Table(
            "vessel_type", sa.MetaData(),
            sa.Column("id", sa.Integer(), primary_key=True),
            sa.Column("name", sa.UnicodeText(), nullable=False),
            sa.Column("capacity_ml", sa.Integer(), nullable=False, server_default="0"),
            sa.Column("low_ml", sa.Float(), nullable=False, server_default="0"),
            sa.Column("out_ml", sa.Float(), nullable=False, server_default="0"),
            sa.Column("created_at", sa.Integer(), nullable=False, server_default="0"),
            sa.UniqueConstraint("name", name="glass_type_name_undx"),
    ), recreate="always"):
        pass
    op.rename_table("vessel_type", "glass_type")
    op.rename_table("vessel", "glass")

    op.create_index("tag_uid_live_undx", "tag", ["uid"], unique=True,
                    sqlite_where=sa.text("retired = 0"))
    op.create_index("ix_refill_glass", "refill", ["glass_id", "at"])
    op.create_index("dispenser_glass_undx", "dispenser", ["glass_id"],
                    unique=True)
