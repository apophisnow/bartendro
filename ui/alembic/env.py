"""Alembic environment for bartendro.

The database lives alongside this directory as bartendro.db, exactly where the
application expects it, so the URL is derived here rather than hard-coded into
alembic.ini. Set BARTENDRO_DB to point migrations at a different file.

Importing the bartendro package pulls in the models and therefore db.metadata,
which is what autogenerate compares against. That import is safe without
hardware: the serial driver is only opened by bartendro_server.py.
"""

import os
import sys
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool

# The app lives one level up from alembic/, and is imported as a package.
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

config = context.config

if config.config_file_name is not None:
    fileConfig(config.config_file_name)

DB_PATH = os.environ.get("BARTENDRO_DB", "bartendro.db")
config.set_main_option("sqlalchemy.url", "sqlite:///%s" % DB_PATH)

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


def run_migrations_online():
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )

    with connectable.connect() as connection:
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
