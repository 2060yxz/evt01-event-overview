#!/usr/bin/env bash
# 一条命令串起后端起库、迁移、种子、测试；输出每一步的真实命令与原始结果。
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
cd "$ROOT"

echo "== 环境 =="
uv run --python 3.11 python -c 'import sys, platform; print("python", sys.version.split()[0], platform.machine())'
node -v
npm -v 2>/dev/null || node tools/npm/bin/npm-cli.js -v 2>/dev/null || echo "npm: 未装上（本机验证用的是 npm 10.9.2）"

echo "== 起本机 PostgreSQL 16.2（pgserver 内嵌二进制，无 docker/无 root）=="
if [ ! -f .pg_uri ]; then
  nohup uv run --python 3.11 python scripts/pg_up.py > .pg.log 2>&1 &
  sleep 20
fi
cat .pg.log | tail -3

echo "== 建库 =="
DB_URI="$(uv run --python 3.11 python scripts/make_db.py | tail -1)"
export DATABASE_URL="$DB_URI"
echo "DATABASE_URL=$DATABASE_URL"

cd backend
echo "== alembic upgrade head =="
uv run --python 3.11 alembic upgrade head

echo "== seed =="
uv run --python 3.11 python -m app.seed

echo "== pytest =="
uv run --python 3.11 pytest -q
