# -*- coding: utf-8 -*-
"""The schema every test runs on is the schema every machine runs on.

The tests build their database from the models with create_all and never run
a migration; the machines are built by the migration and never see create_all.
Nothing held the two together, and they drifted: six indexes the models did
not know about, two unique constraints the migration did not make, a column
required on one side and optional on the other, and no server defaults on the
model side at all -- so a test could insert a row a real machine would refuse,
or rely on a default a real machine does not have.

So both are built here and compared, table by table, on everything that
changes what the database will accept or how fast it answers: columns, their
affinity, NOT NULL and defaults, keys, constraints, and indexes. Column order
and the spelling SQLite happens to keep are left out -- they change nothing --
and so is a legacy database's history, which 0001 has its own checks for.
"""
import os
import re
import subprocess
import sys
import tempfile

import sqlalchemy as sa

UI = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))


def _affinity(declared):
    """SQLite's own rules for what a declared type means, section 3.1."""
    t = str(declared).upper()
    if 'INT' in t:
        return 'INTEGER'
    if any(s in t for s in ('CHAR', 'CLOB', 'TEXT')):
        return 'TEXT'
    if 'BLOB' in t or not t:
        return 'BLOB'
    if any(s in t for s in ('REAL', 'FLOA', 'DOUB')):
        return 'REAL'
    return 'NUMERIC'


def _default(value):
    """'0', (0) and 0 are one default; so are '' and ('')."""
    if value is None:
        return None
    value = str(value).strip()
    while value.startswith('(') and value.endswith(')'):
        value = value[1:-1].strip()
    return value.strip("'")


def _where(sql):
    match = re.search(r'\bWHERE\b(.*)$', sql or '', re.IGNORECASE | re.DOTALL)
    return re.sub(r'\s+', ' ', match.group(1)).strip() if match else None


def describe(url):
    engine = sa.create_engine(url)
    inspector = sa.inspect(engine)
    with engine.connect() as conn:
        index_sql = dict(conn.execute(sa.text(
            "SELECT name, sql FROM sqlite_master WHERE type = 'index'")).fetchall())
    schema = {}
    for table in inspector.get_table_names():
        if table == 'alembic_version':
            continue
        schema[table] = {
            'columns': {c['name']: (_affinity(c['type']), c['nullable'],
                                    _default(c['default']))
                        for c in inspector.get_columns(table)},
            'primary key': tuple(inspector.get_pk_constraint(table)['constrained_columns']),
            'foreign keys': sorted(
                (tuple(fk['constrained_columns']), fk['referred_table'],
                 tuple(fk['referred_columns']), fk['name'],
                 (fk.get('options') or {}).get('ondelete'))
                for fk in inspector.get_foreign_keys(table)),
            'unique': sorted((u['name'], tuple(u['column_names']))
                             for u in inspector.get_unique_constraints(table)),
            'checks': sorted((c['name'], re.sub(r'\s+', ' ', c['sqltext']))
                             for c in inspector.get_check_constraints(table)),
            'indexes': sorted((i['name'], tuple(i['column_names']), bool(i['unique']),
                               _where(index_sql.get(i['name'])))
                              for i in inspector.get_indexes(table)),
        }
    engine.dispose()
    return schema


def _migrated(path):
    env = dict(os.environ, BARTENDRO_DATABASE_URI='sqlite:///' + path)
    subprocess.run([sys.executable, '-m', 'alembic', 'upgrade', 'head'],
                   cwd=UI, env=env, check=True, capture_output=True)
    return 'sqlite:///' + path


def _from_the_models(path):
    from bartendro import db
    engine = sa.create_engine('sqlite:///' + path)
    db.metadata.create_all(engine)
    engine.dispose()
    return 'sqlite:///' + path


def test_the_models_describe_the_database_the_migration_builds():
    with tempfile.TemporaryDirectory() as scratch:
        migrated = describe(_migrated(os.path.join(scratch, 'migrated.db')))
        modelled = describe(_from_the_models(os.path.join(scratch, 'models.db')))

    assert sorted(modelled) == sorted(migrated), "the two have different tables"

    differences = []
    for table in sorted(migrated):
        for aspect, want in migrated[table].items():
            got = modelled[table][aspect]
            if got != want:
                differences.append("%s %s:\n    migration: %r\n    models:    %r"
                                   % (table, aspect, want, got))
    assert not differences, "\n" + "\n".join(differences)
