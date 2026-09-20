"""other was never a section

The menu has always shown the drinks nobody filed under a heading called Other.
In 2013 the section was free text typed into each recipe, so a bar that typed
that word got a section of the same name as well -- and 0001 dutifully turned it
into a row alongside Classics and Tiki. Two headings, one word, and no way to
tell from the menu which drinks were filed and which were merely left.

Other is worked out now, like Popular: the heading is a setting and the drinks
under it are the ones pointing at no section at all. So the row is in the way
twice over. It is a place a drink can be filed again, which is the muddle
coming straight back, and its name collides with the heading the arranger draws
-- and that screen refuses two headings with one name, so the row would leave
the menu unsaveable until somebody noticed why.

A section actually called Popular is the other half of the same problem and not
the same case: somebody chose that word and put drinks under it deliberately.
Renamed rather than emptied, so the grouping survives and the menu has one
Popular heading rather than two it cannot save.

Rows only, no columns: no batch block, and none of the constraint-naming rules
that go with one.

Revision ID: 0004
Revises: 0003
"""

from alembic import op

revision = "0004"
down_revision = "0003"
branch_labels = None
depends_on = None


def upgrade():
    # Unfiled first, then the row. The other order leaves drinks holding an id
    # that resolves to nothing, and nothing would say so: 0001 adds style_id
    # without a foreign key, and this database does not turn foreign keys on.
    #
    # Trimmed and case-insensitively, the way every other comparison of a
    # section name in this schema is made -- "Other", "other" and " Other "
    # were all one heading on the menu and are all one thing here.
    op.execute("""
        UPDATE drink SET style_id = NULL
         WHERE style_id IN (SELECT id FROM drink_style
                             WHERE LOWER(TRIM(name)) = 'other')
    """)
    # The gap this leaves in sort_order is harmless: sections are ordered by
    # the value and not by counting, and the first arrangement renumbers them
    # densely anyway.
    op.execute("DELETE FROM drink_style WHERE LOWER(TRIM(name)) = 'other'")

    op.execute("""
        UPDATE drink_style SET name = 'Popular drinks'
         WHERE LOWER(TRIM(name)) = 'popular'
    """)


def downgrade():
    """Nothing to undo.

    Which recipes were filed under Other is not recoverable -- the row is gone
    and so is the membership. Putting an empty section back would restore the
    collision without restoring the information, and Other was the menu's word
    for "no section" before it was ever a row: there is nothing here that a bar
    would want back.
    """
