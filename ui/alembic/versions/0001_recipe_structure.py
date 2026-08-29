"""recipe presentation, instructions, fractional amounts

The Drink model had declared style/image_light/image_dark for some time while
the table had no such columns, so the ORM could not load a drink at all. This
adds those, introduces ordered instruction steps, and widens an ingredient
amount so it can be 1.5 parts or 2.5 oz rather than an integer.

Revision ID: 0001
Revises:
"""

import sqlalchemy as sa
from alembic import op

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


# The legacy drink table was created with `popular integer default f` -- a bare
# identifier where a constant belongs. SQLite tolerated it at creation but
# rejects it when the table is copied, which breaks every future rebuild. The
# table is therefore recreated here with correct defaults rather than altered.
DRINK_COLUMNS = "id, \"desc\", name_id, sugg_size, popular, available"


def upgrade():
    op.execute("""
        CREATE TABLE drink_new (
            id          INTEGER NOT NULL,
            "desc"      TEXT NOT NULL,
            name_id     INTEGER NOT NULL,
            sugg_size   INTEGER NOT NULL DEFAULT 118,
            popular     INTEGER DEFAULT 0,
            available   INTEGER,
            style       TEXT DEFAULT '',
            image_light TEXT DEFAULT '',
            image_dark  TEXT DEFAULT '',
            PRIMARY KEY (id),
            FOREIGN KEY (name_id) REFERENCES drink_name (id)
        )""")
    op.execute("INSERT INTO drink_new (%s) SELECT %s FROM drink"
               % (DRINK_COLUMNS, DRINK_COLUMNS))
    op.execute("DROP TABLE drink")
    op.execute("ALTER TABLE drink_new RENAME TO drink")

    # Instructions. A recipe with no method has no rows here and behaves
    # exactly as it did before.
    op.create_table(
        "drink_step",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("drink_id", sa.Integer(), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("text", sa.UnicodeText(), nullable=False),
        sa.ForeignKeyConstraint(["drink_id"], ["drink.id"]),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("drink_step_drink_ndx", "drink_step", ["drink_id", "seq"])

    # `unit` was written but never read, and the six rows carrying a 1 meant
    # parts just as the other 241 did. Normalise before the column starts
    # carrying meaning.
    op.execute("UPDATE drink_booze SET unit = 0")

    with op.batch_alter_table("drink_booze") as batch:
        batch.alter_column("value", type_=sa.Float(), existing_type=sa.Integer())
        batch.add_column(sa.Column("step_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("manual", sa.Integer(), server_default="0"))
        batch.create_foreign_key(
            "fk_drink_booze_step", "drink_step", ["step_id"], ["id"])
    op.create_index("drink_booze_drink_ndx", "drink_booze", ["drink_id"])


def downgrade():
    op.drop_index("drink_booze_drink_ndx", table_name="drink_booze")
    with op.batch_alter_table("drink_booze") as batch:
        batch.drop_constraint("fk_drink_booze_step", type_="foreignkey")
        batch.drop_column("manual")
        batch.drop_column("step_id")
        batch.alter_column("value", type_=sa.Integer(), existing_type=sa.Float())

    op.drop_index("drink_step_drink_ndx", table_name="drink_step")
    op.drop_table("drink_step")

    op.execute("""
        CREATE TABLE drink_old (
            id        INTEGER NOT NULL,
            "desc"    TEXT NOT NULL,
            name_id   INTEGER NOT NULL,
            sugg_size INTEGER NOT NULL DEFAULT 118,
            popular   INTEGER DEFAULT 0,
            available INTEGER,
            PRIMARY KEY (id),
            FOREIGN KEY (name_id) REFERENCES drink_name (id)
        )""")
    op.execute("INSERT INTO drink_old (%s) SELECT %s FROM drink"
               % (DRINK_COLUMNS, DRINK_COLUMNS))
    op.execute("DROP TABLE drink")
    op.execute("ALTER TABLE drink_old RENAME TO drink")
