"""a style is a thing, not a word typed into each recipe

Style was free text on every drink, so "Classic" and "classic" were two
sections, renaming one meant editing every recipe that carried it, and the
menu could only ever sort them alphabetically -- which put Other in the middle
and Tiki before Whiskey Drinks for no reason anyone chose.

A row instead, with its own order, and drinks pointing at it. Same shape as an
ingredient category and a bottle filed under it, one level deep, which is all
a menu has ever needed.

Drinks also gain a position within their style, so the running order of a menu
is something you arrange rather than something alphabetical order decides.

Revision ID: 0003
Revises: 0002
"""

import sqlalchemy as sa
from alembic import op

revision = "0003"
down_revision = "0002"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "drink_style",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.UnicodeText(), nullable=False),
        sa.Column("sort_order", sa.Integer(), server_default="0"),
        sa.PrimaryKeyConstraint("id"),
    )

    with op.batch_alter_table("drink") as batch:
        batch.add_column(sa.Column("style_id", sa.Integer(), nullable=True))
        batch.add_column(sa.Column("sort_order", sa.Integer(), server_default="0"))

    # One row per spelling that is actually in use, case-insensitively, so
    # "Classic" and "classic" become one style rather than two. The spelling
    # kept is whichever a drink was given first; it is one edit to change now
    # that it is one row.
    op.execute("""
        INSERT INTO drink_style (name, sort_order)
        SELECT TRIM(MIN(style)), 0 FROM drink
         WHERE style IS NOT NULL AND TRIM(style) != ''
      GROUP BY LOWER(TRIM(style))
      ORDER BY LOWER(TRIM(style))
    """)
    op.execute("""
        UPDATE drink SET style_id = (
            SELECT s.id FROM drink_style s
             WHERE LOWER(TRIM(s.name)) = LOWER(TRIM(drink.style))
        )
        WHERE style IS NOT NULL AND TRIM(style) != ''
    """)
    # Alphabetical to begin with, which is where the menu already had them.
    op.execute("""
        UPDATE drink_style SET sort_order = (
            SELECT COUNT(*) FROM drink_style earlier
             WHERE LOWER(earlier.name) < LOWER(drink_style.name)
        )
    """)

    with op.batch_alter_table("drink") as batch:
        batch.drop_column("style")


def downgrade():
    with op.batch_alter_table("drink") as batch:
        batch.add_column(sa.Column("style", sa.UnicodeText(), server_default=""))

    op.execute("""
        UPDATE drink SET style = COALESCE(
            (SELECT s.name FROM drink_style s WHERE s.id = drink.style_id), '')
    """)

    with op.batch_alter_table("drink") as batch:
        batch.drop_column("style_id")
        batch.drop_column("sort_order")

    op.drop_table("drink_style")
