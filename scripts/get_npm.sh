#!/usr/bin/env bash
# 本机没有 npm 时用它取一份（npm 10.9.2 官方 tarball，node 直接跑）
set -euo pipefail
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
mkdir -p "$ROOT/tools"
curl -sSL -o /tmp/npm.tgz https://registry.npmjs.org/npm/-/npm-10.9.2.tgz
rm -rf "$ROOT/tools/npm" && mkdir -p "$ROOT/tools/npm" && tar xzf /tmp/npm.tgz -C "$ROOT/tools/npm" --strip-components=1
node "$ROOT/tools/npm/bin/npm-cli.js" -v
