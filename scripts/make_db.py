import os
import pathlib
import sys

import psycopg

ROOT = pathlib.Path(__file__).resolve().parents[1]
URI = (ROOT / ".pg_uri").read_text().strip()
DB = os.environ.get("EVT_DB", "evt")

with psycopg.connect(URI, autocommit=True) as c:
    exists = c.execute("select 1 from pg_database where datname = %s", (DB,)).fetchone()
    if not exists:
        c.execute(f'create database "{DB}"')
        print(f"database {DB} created")
    else:
        print(f"database {DB} already exists")

sa_uri = URI.replace("postgresql://", "postgresql+psycopg://", 1).replace("/postgres?", f"/{DB}?", 1)
print(sa_uri)
