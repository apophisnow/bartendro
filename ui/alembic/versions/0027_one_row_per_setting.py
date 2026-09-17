"""one row per setting

`option.key` has been indexed and not unique since the first migration, so
nothing has ever stopped the same setting existing twice. Which matters because
the two halves of the machine disagree about which copy is real:
`load_options` walks every row calling setattr, so the last one wins, and
`ws_options_save` reaches for `filter_by(key=...).first()`, so the first one is
what a save writes.

A machine with a duplicated key therefore has a setting that cannot be changed.
The save reports success, writes the low row, and the next boot reads the high
one -- and the operator is left pressing a switch that does nothing, with no
error anywhere to explain it.

Nothing in the tree creates a second row on purpose. `setup_options_table` adds
only keys that are missing, and the save updates in place. The hole is that a
restored backup, an interrupted write or somebody with sqlite3 open can leave
one, and the machine will not say so.

The duplicates that exist are collapsed to the highest id, because that is the
copy the machine is already running on: keeping the one in effect means this
migration changes no behaviour, where keeping the one a save last wrote would
quietly apply settings somebody had given up on.

Revision ID: 0027
Revises: 0026
"""

from alembic import op

revision = "0027"
down_revision = "0026"
branch_labels = None
depends_on = None


def upgrade():
    # The copy load_options would have picked, for every key that has more
    # than one. Everything else goes.
    op.execute("""
        DELETE FROM option
         WHERE id NOT IN (SELECT MAX(id) FROM option GROUP BY key)
    """)

    op.drop_index("options_key_ndx", table_name="option")
    op.create_index("options_key_undx", "option", ["key"], unique=True)


def downgrade():
    """The rule goes; the rows it removed are not coming back.

    Nothing was lost that the machine was reading -- every deleted row was a
    copy being shadowed by a later one -- so there is nothing to restore, and a
    duplicate is simply possible again.
    """
    op.drop_index("options_key_undx", table_name="option")
    op.create_index("options_key_ndx", "option", ["key"], unique=False)
