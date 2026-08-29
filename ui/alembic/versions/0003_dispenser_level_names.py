"""name the dispenser level fields for what they hold

`out` was a tri-state (0 out, 1 ok, 2 low) named like a boolean, so
`if dispenser.out` read as true exactly when the dispenser was *not* out.
`actual` never said actual what. They are now level_state and level_reading.

Revision ID: 0003
Revises: 0002
"""

from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None

COLUMNS = [
    ("dispenser", "out", "level_state"),
    ("dispenser", "actual", "level_reading"),
]


def _rename(pairs):
    for table, old, new in pairs:
        with op.batch_alter_table(table) as batch:
            batch.alter_column(old, new_column_name=new)


def upgrade():
    _rename(COLUMNS)


def downgrade():
    _rename([(t, new, old) for t, old, new in COLUMNS])
