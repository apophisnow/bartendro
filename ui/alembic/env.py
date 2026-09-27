"""Alembic environment for bartendro.

The database lives alongside this directory as bartendro.db, exactly where the
application expects it, so the URL is derived here rather than hard-coded into
alembic.ini.

To point migrations somewhere else, set BARTENDRO_DATABASE_URI -- the same
variable the application reads, so the two cannot disagree about which database
is being worked on. BARTENDRO_DB still takes a bare path, for the scripts that
already use it.

Importing the bartendro package pulls in the models and therefore db.metadata,
which is what autogenerate compares against. That import is safe without
hardware: the serial driver is only opened by bartendro_server.py.
"""

import os
import sys
from logging.config import fileConfig

from alembic import context
import sqlalchemy as sa
from sqlalchemy import engine_from_config, pool

# The app lives one level up from alembic/, and is imported as a package.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# The application's variable wins, so that pointing one at a scratch copy and
# forgetting the other cannot migrate the real database instead.
DATABASE_URI = os.environ.get("BARTENDRO_DATABASE_URI")
if not DATABASE_URI:
    DATABASE_URI = "sqlite:///%s" % os.environ.get("BARTENDRO_DB", "bartendro.db")
config.set_main_option("sqlalchemy.url", DATABASE_URI)

# Model metadata, for `alembic revision --autogenerate`.
os.environ.setdefault("BARTENDRO_SOFTWARE_ONLY", "1")
from bartendro import db  # noqa: E402

target_metadata = db.metadata


def run_migrations_offline():
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


#: Revisions that were folded into 0001 before anything was released. The
#: last of them is the schema 0001 now writes but for two indexes on `pour`,
#: which 0008 lost by rebuilding the table and never putting back -- so a
#: database stamped with it is given those and restamped, and is then exactly
#: what 0001 writes. The ones before it are not: each is a schema this chain
#: no longer knows how to finish.
FOLDED_INTO_0001 = "0010"
FOLDED_PARTWAY = ("0002", "0003", "0004", "0005", "0006", "0007", "0008", "0009")


def _restamp_the_folded(connection):
    """Bring a database at the old last revision to 0001, which it all but is.

    Here rather than as a step for somebody to remember on the one machine
    that needs it: deploy.sh runs `alembic upgrade head`, and alembic refuses
    a stamp it cannot find before any migration gets a say.
    """
    # Its own transaction, finished before alembic starts one. Merely asking
    # opens a transaction on this connection; left open, alembic finds it,
    # takes it for the caller's, and never commits -- and every row the
    # migration writes is rolled back when the connection closes, while the
    # tables it created stay, because SQLite does not roll back DDL here. It
    # exits 0 having done half its work.
    with connection.begin():
        if not sa.inspect(connection).has_table("alembic_version"):
            return
        stamps = [row[0] for row in connection.execute(
            sa.text("SELECT version_num FROM alembic_version"))]
        if stamps == [FOLDED_INTO_0001]:
            connection.execute(sa.text(
                "CREATE INDEX IF NOT EXISTS ix_pour_time ON pour (time)"))
            connection.execute(sa.text(
                "CREATE INDEX IF NOT EXISTS ix_pour_user ON pour (user_id)"))
            connection.execute(
                sa.text("UPDATE alembic_version SET version_num = '0001'"))
            return
    if any(stamp in FOLDED_PARTWAY for stamp in stamps):
        raise SystemExit(
            "This database is at revision %s, part of a chain that was folded "
            "into 0001 before release. Nothing can finish it from there; start "
            "from bartendro.db.default, or from a copy taken before it was "
            "migrated." % ", ".join(stamps))


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
        _restamp_the_folded(connection)
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            # SQLite cannot ALTER a column, so anything beyond adding one is
            # done by rebuilding the table. Batch mode makes that automatic.
            render_as_batch=True,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()
