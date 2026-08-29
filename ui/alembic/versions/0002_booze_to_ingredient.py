"""rename booze to ingredient

"Booze" is wrong as often as it is right -- orange juice, simple syrup and a
maraschino cherry are all rows in that table -- and "drink_booze" never said
what it held. A drink now simply has ingredients and steps.

Revision ID: 0002
Revises: 0001
"""

from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None

TABLES = [
    ("booze", "ingredient"),
    ("drink_booze", "drink_ingredient"),
    ("booze_group", "ingredient_group"),
    ("booze_group_booze", "ingredient_group_member"),
    ("custom_drink_booze", "custom_drink_ingredient"),
]

# (table after the table renames above, old column, new column)
COLUMNS = [
    ("drink_ingredient", "booze_id", "ingredient_id"),
    ("dispenser", "booze_id", "ingredient_id"),
    ("shot_log", "booze_id", "ingredient_id"),
    ("ingredient_group", "abstract_booze_id", "abstract_ingredient_id"),
    ("ingredient_group_member", "booze_group_id", "ingredient_group_id"),
    ("ingredient_group_member", "booze_id", "ingredient_id"),
    ("custom_drink_ingredient", "booze_id", "ingredient_id"),
]


def _rename_columns(pairs):
    for table, old, new in pairs:
        with op.batch_alter_table(table) as batch:
            batch.alter_column(old, new_column_name=new)


def upgrade():
    # SQLite rewrites references to a renamed table in other tables' foreign
    # key clauses automatically, so the tables move before the columns do.
    for old, new in TABLES:
        op.rename_table(old, new)
    _rename_columns(COLUMNS)

    op.drop_index("drink_booze_drink_ndx", table_name="drink_ingredient")
    op.create_index(
        "drink_ingredient_drink_ndx", "drink_ingredient", ["drink_id"])


def downgrade():
    op.drop_index("drink_ingredient_drink_ndx", table_name="drink_ingredient")
    _rename_columns([(t, new, old) for t, old, new in COLUMNS])
    for old, new in reversed(TABLES):
        op.rename_table(new, old)
    op.create_index("drink_booze_drink_ndx", "drink_booze", ["drink_id"])
