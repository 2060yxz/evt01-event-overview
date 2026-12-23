# 独立复验记录（2026-12-13，非仓库自带用例）

目的：不采信仓库自述与自带用例的结论，由第三方环境从公开仓库重新安装、重跑，并直接对活着的 API 逐条核 AC1–AC6。

> **时点说明（2026-12-24 补注）**：本文件记录的是 **2026-12-13 首版交付（commit 5bf9bc5）** 的独立复验，当时的用例数为 18 条。2026-12-23 第二轮返工新增 `test_ac7_rework.py`（7 条），现共 **7 个测试文件 25 条用例**；当前时点的原始输出见 `docs/pytest-raw.txt`（25 passed）、`docs/pytest-v-raw.txt`（25 条全名）、`docs/verify-raw.txt`（25 passed）、`docs/playwright-rew-raw.txt`（2 passed）。本文件其余内容为 12-13 那次复验的原文，不随后续改动重写。

## 1. 复验环境（第三方机器，非交付机）

| 组件 | 版本 / 来源 |
|---|---|
| 系统 | Debian trixie（无 root、无 docker、无 systemd） |
| Python | 3.11.16（`uv` 下载的 CPython） |
| PostgreSQL | 16.2（`pgserver` 内嵌二进制，`scripts/pg_up.py` 起库） |
| Node / npm | v20.19.2 / 10.8.2（nodejs.org 官方二进制） |
| Playwright | 1.66.0 + Chromium 160（`npx playwright install chromium`） |

命令（全部在本仓库根目录执行）：

```bash
git clone https://github.com/2060yxz/evt01-event-overview && cd evt01
bash scripts/verify.sh                 # 起库→迁移→seed→pytest
cd frontend && npm ci && npx tsc --noEmit && npm run build
npx vite --port 5173 --host 127.0.0.1 &      # 前端
npx playwright test                           # E2E 全流程
```

## 2. 结果

| 项 | 结果 |
|---|---|
| `scripts/verify.sh` | 起库 16.2 成功、`alembic upgrade head` 成功、seed 四场 + 12 任务、`18 passed`（1.82s） |
| 独立 HTTP 复验（自写脚本，38 项断言，覆盖 AC1–AC6） | 38 PASS / 0 FAIL（明细见 §3） |
| `npm ci`（用本仓库 `package-lock.json`） | **修复前失败**：只装 7 个空壳、`vite: not found`（lock 条目指向 `../../tooling/node_modules`、无 resolved/integrity）→ 已重生成 lock，修复后 `added 29 packages` 正常 |
| `npx tsc --noEmit` | **修复前 6 处类型错误**（Route 联合未收窄、`styles.css` 无声明、`Array.at` 需 ES2022、缺 `@types/node`）→ 修复后 0 错误 |
| `npm run build` | `vite v8.4.2` 构建成功：`dist/index.html 0.41 kB`、`css 5.01 kB`、`js 251.42 kB` |
| `npx playwright test` | `1 passed (57.1s)`（真实 Chromium、viewport 1600×1000、含真实拖拽） |
| README 表数 | **修复前写「11 张」并含 `event_org`**，实际 models 与迁移均 10 张、`event_org` 全仓仅 README 命中 → 已改为 10 张并说明 `our_role` + `CHECK ck_event_role` |

## 3. 独立断言明细（直接打 HTTP，不看自带用例）

- AC1：改第三场（广州）一条待办的 `due_at` → 该场 `next_to_do` 立即切到新的最早一条；甘特与表格读到同一记录同一新日期；北京/上海/深圳三场事件 JSON 逐字段与改前完全相等。（5 项全 PASS）
- AC2：日期待定场可新建任务（201）；首页 `cooperation` 返回 3 条桩数据；`next_step=null`（前端据此出补充提示）。（4 项全 PASS）
- AC3：`reschedule-preview` 列出受影响后置 T3/T4（depth=1）且**不落库**（原日期不变）；`mode=cascade` 后置顺延并可在表格读到新值；`mode=only_current` 后置日期不动且返回 blocked 提示（「前置已后移，后置起点早于前置结束」）。（5 项全 PASS）
- AC4：主办顺序 `registered_count → day_schedule → staff_gap → deliverable`，协办顺序 `external_organizer → receivable → resources_negotiated`；7 个区块逐一下钻，`sum_of_breakdown == value` 全部成立；`receivable`、`deliverable` 可分别打开。（3 项全 PASS）
- AC5：`preparing → ongoing → wrapping` 逐级 200；有遗留事项时归档 409 并列出条目；逐条处理后归档 200 且 outbox 出现 `event.archived`；取消不填原因 422、填写后 200 且 outbox 出现 `event.cancelled`；跟进任务缺 `owner_id`/`due_at` 422、补全后 201。（8 项全 PASS）
- AC6：城市/我方角色/负责人/时间区间四组筛选集合断言通过（待定场不入时间区间）；四场 `overdue.total == task_overdue + module_overdue` 全部成立。（6 项全 PASS）

## 4. 本次修复（相对 5bf9bc5）

1. `frontend/package-lock.json`：由本仓库自身依赖重新生成（73 条 `resolved`、0 条 `../../tooling`），`npm ci` 从干净目录可用。
2. `frontend/src/App.tsx`：`route.id` 前加 `route.name !== 'list'` 收窄联合类型（行为不变）。
3. `frontend/tsconfig.json`：`target/lib` → ES2022、`types: ["node","vite/client"]`。
4. `frontend/src/vite-env.d.ts`：补 `vite/client` 类型引用（解决 CSS 副作用导入报错）。
5. `frontend/package.json`：补 `@types/node`（devDependency）。
6. `README.md`：表数 11 → 10，删 `event_org`，注明角色存 `event.our_role`。

修复后复跑：`npm ci` 正常 → `tsc --noEmit` 0 错 → `npm run build` 成功 → `playwright test` 1 passed → `pytest` 18 passed。
