"""启动本机内嵌 PostgreSQL 16.2（pgserver 二进制，无 docker、无 root），把连接串写入 .pg_uri。

用法：nohup uv run --python 3.11 python scripts/pg_up.py > .pg.log 2>&1 &
"""

import pathlib
import sys
import time

import pgserver

ROOT = pathlib.Path(__file__).resolve().parents[1]
DATA = pathlib.Path.home() / ".cache" / "evt-pg"
DATA.mkdir(parents=True, exist_ok=True)

srv = pgserver.get_server(str(DATA))
uri = srv.get_uri()
(ROOT / ".pg_uri").write_text(uri + "\n")
print("PG up:", srv.psql("show server_version;").strip(), flush=True)
print("URI written to .pg_uri", flush=True)
sys.stdout.flush()
while True:
    time.sleep(3600)
