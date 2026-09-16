"""a retired tag lets go of its number

0018 made `tag.uid` unique across the whole table so that one number means one
thing, and gave a tag a `retired` flag so a band cut off at the end of a night
stops answering without taking its history with it.

Those two do not agree. `tag_for` only ever looks at tags that are not retired,
so a retired row is invisible to every question the application asks -- but it
still holds its uid against the unique constraint. Retire a band and enter that
same sticker on a glass, and the lookup says the number is free while the
database says it is taken: an IntegrityError and a 500, rather than either
working or refusing.

Retiring is what made this reachable, so it is settled here rather than worked
around there. A number that has been let go should be enterable again -- a band
cut off and re-tagged with the same sticker is the ordinary case, not an edge
one -- so uniqueness follows the lookup and applies to live tags only.

A partial unique index is how SQLite says that. Retired rows keep their uid and
their history and stop competing for it.

Revision ID: 0021
Revises: 0020
"""

import sqlalchemy as sa
from alembic import op

revision = "0021"
down_revision = "0020"
branch_labels = None
depends_on = None


def upgrade():
    # The table has to be rebuilt to lose a constraint: SQLite cannot drop one
    # in place, which is what batch_alter_table is for.
    with op.batch_alter_table("tag") as batch:
        batch.drop_constraint("tag_uid_undx", type_="unique")

    op.create_index("tag_uid_live_undx", "tag", ["uid"], unique=True,
                    sqlite_where=sa.text("retired = 0"))


def downgrade():
    """Put the whole-table constraint back, if nothing stops it.

    Two rows sharing a uid are legal after this migration and illegal before
    it, so a database that has actually reused a number cannot step back. That
    is a refusal rather than a silent choice about which row to discard: the
    rows are a tag's history, and picking one to delete is not a downgrade's
    decision to make.
    """
    op.drop_index("tag_uid_live_undx", table_name="tag")

    clashes = op.get_bind().execute(sa.text(
        "SELECT uid FROM tag GROUP BY uid HAVING COUNT(*) > 1"
    )).fetchall()
    if clashes:
        raise RuntimeError(
            "cannot step back to 0020: these tag numbers are on more than one "
            "row, which 0020's constraint forbids -- %s"
            % ", ".join(row[0] for row in clashes))

    with op.batch_alter_table("tag") as batch:
        batch.create_unique_constraint("tag_uid_undx", ["uid"])
