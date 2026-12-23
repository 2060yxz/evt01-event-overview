# EVT-01 活动总览与推进（活动总表 / 单场首页 / 任务表与甘特图 / 阶段与归档）

本仓库是 ClawHunt problem 4563 的交付物。范围：活动总览与推进，不含支付售票、财务凭证入账、跨渠道自动群发，
不含 EVT-02/04/05/06/07/08/09/10 本体（只提供桩与集成点）。全部演示数据虚构。

## 1. 验证环境（均为本仓库实测，非预期值）

| 组件 | 版本 / 来源 |
|---|---|
| Python | 3.11.16（`uv python` 提供的 CPython，`uv run --python 3.11`） |
| PostgreSQL | 16.2（`pgserver` 内嵌二进制，本机直接起库；无 docker、无 root） |
| Node | v20.19.2 |
| npm | 10.9.2（本机验证用；仓库不附带 npm，用系统自带的 npm 即可，`npm -v` 应为 10.x 以上） |
| Playwright | 1.x + Chromium 160（`node node_modules/playwright/cli.js install chromium`） |

docker compose 写法见 `docker-compose.yml`，但**验证记录以本机真实 PG 16.2 的输出为准**（本交付环境无 docker）。

### 1.1 前置依赖（复跑前必须具备，逐项声明）

| 依赖 | 要求 | 由谁提供 | 缺失时的表现 |
|---|---|---|---|
| `uv` | ≥0.4，能执行 `uv run --python 3.11` | 本机安装 | `uv: command not found` |
| Python 3.11 | CPython 3.11.x | `uv` 自动下载（`uv run --python 3.11` 会自行取） | 无 3.11 时该命令报错 |
| PostgreSQL 16.2 | **不需要预先安装**：仓库内 `scripts/pg_up.py` 用 `pgserver` 内嵌二进制在本机起库，把连接串写进 `.pg_uri` | 仓库自带 | 若 `scripts/pg_up.py` 拿不到内嵌二进制，需自备 PG 16 并手工设置 `DATABASE_URL` |
| Node.js + npm | Node ≥18、npm ≥9（实测 v20.19.2 / 10.9.2），仅前端 e2e 需要 | 本机安装 | 只有后端验证时可忽略 |
| Playwright + Chromium | 仅前端 e2e 需要（`node node_modules/playwright/cli.js install chromium`） | 仓库 `frontend/package.json` | 只跑后端 pytest 可忽略 |

说明：`bash scripts/verify.sh` 自己会调 `scripts/pg_up.py` 起库、跑迁移、跑 seed、跑 pytest，因此**不需要 docker、不需要 root、不需要预装 PostgreSQL**；但需要 `uv` 与能下载 Python 3.11 的网络（首次）或本机已有的 3.11。`docker compose up -d db` 只是等价路径，本仓库的验证记录不使用它。

## 2. 起服务

```bash
# 1) 起本机 PostgreSQL 16.2
nohup uv run --python 3.11 python scripts/pg_up.py > .pg.log 2>&1 &
sleep 20
# 2) 建库并导出连接串
export DATABASE_URL="$(uv run --python 3.11 python scripts/make_db.py | tail -1)"
# 3) 迁移 + 种子
cd backend
uv run --python 3.11 alembic upgrade head
uv run --python 3.11 python -m app.seed
# 4) 起 API
uv run --python 3.11 uvicorn app.main:app --reload --port 8099
# 5) 前端
cd ../frontend && npm ci && npm run dev
```

一条命令串起后端验证：`bash scripts/verify.sh`。

## 3. 数据模型与关键设计决定

表（12 张）：`event`（我方角色存 `our_role`，带 CHECK `ck_event_role`）、`event_link`、`event_module_flag`、`task`、`task_dependency`、
`event_transition_log`、`event_outbox`、`receipt`、`cooperation_stub`、`module_stat_stub`，
以及第二轮返工新增的 `event_org`（一场活动的多个参与组织）与 `module_blocker`（各模块上报的阻塞项）。

> 表数说明：2026-12-13 首版为 10 张（当时确实没有 `event_org`，本条更正作废）；
> 2026-12-23 第二轮返工按买家第 2 条新增 `event_org`、按第 6 条新增 `module_blocker`，迁移 `b7a1c4d92e10`，现为 12 张。
> `event.our_role`（活动本身的我方角色）与 `event_org.org_role`（该活动下的参与组织角色）是两个不同的东西，不混用。

统一字段：`id`(UUID)、`created_at`、`created_by`、`updated_at`、`deleted_at`（软删除）；业务表带 `event_id`；
时间存 UTC、展示按 `event.timezone`；金额存整数分。

**不建冗余列**：「下一待办」= 未完成任务按 `due_at` 取最早一条现算（同日按 `created_at` 先创建者）；
「逾期项数」= 逾期任务数 + Σ 各模块上报逾期，现算。因此「改一处、总表与甘特同步」是同一数据源的结构结果，
而不是两处各写一次再对齐。

事件：`event.rescheduled`、`event.cancelled`、`event.archived` 写 `event_outbox`，由桩订阅方
（EVT-02 / EVT-07 / EVT-09）落 `receipt`，投递记录见 `GET /api/events/{id}/events` 与 `/receipts`。

## 4. 接口

| 方法 | 路径 | 说明 |
|---|---|---|
| POST | `/api/events` | 建活动（`name`/`city`/`our_role`/`owner_id` 必填，`scheduled_date` 可空=日期待定） |
| GET | `/api/events` | 总表；筛选 `city`/`our_role`/`owner_id`/`status`/`date_from`/`date_to`/`include_undated`；返回 `next_to_do`、`overdue` |
| GET | `/api/events/{id}` | 单场详情 + 下一待办 + 逾期 |
| POST | `/api/events/{id}/status` | 阶段流转（白名单），归档前跑闸门 |
| POST | `/api/events/{id}/cancel` | 取消（原因必填 422，发 `event.cancelled`） |
| GET | `/api/events/{id}/blockers` | 未处理遗留事项 |
| GET | `/api/events/{id}/events` · `/receipts` · `/transition-log` | 事件、订阅 receipt、流转日志 |
| POST | `/api/events/{id}/tasks` | 建任务；`is_follow_up=true` 时 `owner_id` 与 `due_at` 必填（缺失 422） |
| GET | `/api/tasks` | 表格视图；`event_id`/`date_from`/`date_to` |
| GET | `/api/events/{id}/gantt` | 甘特视图（与表格同一批记录） |
| PATCH | `/api/tasks/{id}` | 改任务（改 `due_at` 即触发总表与甘特同步） |
| POST | `/api/events/{id}/dependencies` | 建依赖（成环返 409 并给路径） |
| POST | `/api/tasks/{id}/reschedule-preview` | 拖动预演，不落库 |
| POST | `/api/tasks/{id}/reschedule` | `mode=cascade|only_current` 落库 |
| GET | `/api/events/{id}/summary` | 首页汇总（按 `our_role` 给区块顺序） |
| GET | `/api/events/{id}/summary/{key}` | 数字下钻（`receivable`、`deliverable`、`registered_count`…） |

### 4.1 返工补齐的接口（第二轮）

| 接口 | 作用 | 备注 |
| --- | --- | --- |
| `PATCH /api/events/{id}` | 改活动（举办日期、名称、我方角色、负责人、下一步） | 日期真变了才发 `event.rescheduled`；给 `null` 即改回「日期待定」 |
| `GET/POST /api/events/{id}/orgs`、`PATCH/DELETE …/orgs/{org_id}` | 参与组织登记（主办方、协办方、承办方、支持单位、其他） | 同活动同角色同名唯一，重名 409 `org_exists` |
| `GET/POST /api/events/{id}/links`、`PATCH/DELETE …/links/{link_id}` | 外部链接（原飞书表格、策划案…） | 活动详情 `links` 直接返回 |
| `GET/PATCH /api/events/{id}/module-flags` | 两个功能开关：赛事页（EVT-08 读）、宣发日历（EVT-07 读） | `read_by` 写明读取方 |
| `POST /api/events/{id}/module-blockers`、`PATCH …/{blocker_id}` | 各模块上报/关闭阻塞项 | 「阻塞事项」的二来源之一 |
| `GET /api/events/{id}/blockers` | 阻塞事项（`blocked` 的任务 + 模块上报） | `archive_leftovers` 是归档闸门的「未完成」口径，两者不混用 |
| `PATCH /api/tasks/{id}` | 加 `cooperation_ref/stage_ref/material_ref`，负责人/起止/状态均可改；出参带 `status_label` 中文 | 取值为对应模块给对方的编号，不复制对方数据 |

事件契约见 `docs/events-contract.md`；汇总接口的 OpenAPI 片段与口径见 `docs/api-summary-contract.md`。

## 5. 验收对照

见 `docs/acceptance-index.md`：每条验收 → 接口/页面/测试文件 → 本次实跑的命令与原始输出、截图文件名。

## 6. 边界与不做

- 不做支付售票、财务凭证入账、跨渠道自动群发；不做小程序/原生 app。
- 活动模板复制仅预留 `event.template_source_id`，不实现。
- EVT-02/04/05/06/07/08/09/10 未交付，一律用 `cooperation_stub` / `module_stat_stub` 桩，页面标注「模块未接入·桩数据」。
- 权限按 EVT-09 约定用桩（请求头 `X-Stub-User`），EVT-09 交付后替换 middleware 一处。
- 演示数据全部虚构。

## 7. 截图与录屏索引（AC7 / 返工证据）

截图与录屏均由 `frontend/tests/e2e/evt01.spec.ts` 在真实运行中自动落盘到 `docs/shots/`，
viewport 1600×1000（fullPage 时高度随内容），非人工摆拍。其中 `ac01-总表改期前后对照.png` 与 `ac04-首页两视图.png` 由 ImageMagick montage 把两张原图并排拼接（仅拼接，未改像素），便于一图看对比。

| 文件 | 对应验收条 | 页面 / 场景 |
|---|---|---|
| `docs/shots/ac01-总表改期前.png` | AC1 | 总表：四场活动（含日期待定场）、下一待办、逾期「任务 0 + 模块 1」、待兑现权益 |
| `docs/shots/ac01-总表改期后.png` | AC1 | 同一张总表，广州场下一待办变为 2026-12-18，其余三场逐字段不变 |
| `docs/shots/ac01-甘特同步.png` | AC1 | 广州场甘特图：T3 场地复勘 2026-12-16 → 2026-12-18，与表格同一条记录 |
| `docs/shots/ac02-待定场任务与合作进展.png` | AC2 | 深圳（日期待定）首页：合作进展「深大团委」可见、新建任务后任务列表出现新任务 |
| `docs/shots/ac03-拖动三选对话框.png` | AC3 | 北京场甘特：拖动 T2 后弹出三选（放弃 / 只改当前任务 / 一并调整）与受影响后续节点 T3、T4 |
| `docs/shots/ac04-协办首页与数字下钻.png` | AC4 | 上海（协办）首页：区块顺序「外部主办方 → 我方待收 → 已谈资源」，点数字下钻明细相加一致 |
| `docs/shots/ac04-主办首页与数字下钻.png` | AC4 | 北京（主办）首页：区块顺序「报名人数 → 当日排期 → 到岗缺口 → 我方待交付」，下钻 + 下一步提示 |
| `docs/shots/ac05-归档闸门409与逐条处理.png` | AC5 | 北京场阶段与归档：收尾中 → 归档被拦（409，3 条遗留），逐条关闭/转跟进任务入口 |
| `docs/shots/ac06-筛选与逾期口径.png` | AC6 | 总表按时间区间筛选（2027-01-01～2027-02-01）：仅北京场入选，日期待定场被排除并在旁注说明 |
| `docs/shots/ac01-总表改期前后对照.png` | AC1 | 上面两张原图左右拼接（ImageMagick montage，像素未改）：左改期前、右改期后，同一任务 T3 |
| `docs/shots/ac04-首页两视图.png` | AC4 | 左右拼接：左 北京（主办）优先看报名数→当日排期→到岗缺口→我方待交付；右 上海（协办）优先看外部主办方→我方待收→已谈资源，明细合计与总数一致 |
| `docs/shots/demo.webm` | AC1→AC6 | 全流程录屏（约 45 秒，webm，浏览器可直接播放） |

返工 9 条的界面证据（`tests/e2e/rework.spec.ts`，与上表逐条对应）：

| 截图 | 对应返工条 |
| --- | --- |
| `docs/shots/rew01-新建待定活动.png` | 1 新建入口与「日期待定」草稿 |
| `docs/shots/rew02-参与组织与链接与开关.png` | 2 参与组织；3 外链与两个开关 |
| `docs/shots/rew03-改期与改回待定.png` | 4 活动改期发 `event.rescheduled`、改回待定 |
| `docs/shots/rew04-待收明细下钻.png` | 5 待收/待交/权益/逾期逐个数可点开，分项合计一致 |
| `docs/shots/rew05-任务表字段.png` | 7 关联编号；8 负责人/状态行内可改、状态列中文 |

## 8. 验证原始输出

| 文件 | 内容 |
|---|---|
| `docs/verify-raw.txt` | `bash scripts/verify.sh` 全文（起库 → 迁移 → seed → pytest） |
| `docs/pytest-raw.txt` | `pytest -q` 全文（含 warnings 与耗时，25 passed） |
| `docs/pytest-v-raw.txt` | `pytest -v` 全文（25 条用例全名，7 个测试文件） |
| `docs/playwright-raw.txt` | `npx playwright test` 全文（首版 evt01.spec.ts 单条，1 passed） |
| `docs/playwright-rew-raw.txt` | 返工后两条 e2e（evt01.spec.ts + rework.spec.ts），2 passed |
| `docs/curl-raw.txt` | 打活服务的 `curl /api/events` 与 `/healthz` 原文 |
| `docs/versions-raw.txt` | 版本串（Python / Node / npm / PostgreSQL） |
| `docs/pytest-rew-raw.txt` | 返工时点（2026-12-23）`pytest -q` 汇总输出，25 passed |
| `docs/ac3-ac4-ac6-raw.txt` | AC3/AC4/AC6 三个测试文件逐条 PASSED 回显（`pytest -v`，10 条） |
| `docs/verify-independent-2026-12-13.md` | 2026-12-13 第三方环境独立复验记录（首版 18 条时点，含 12-24 时点补注） |


## 9. 第一轮返工对照（订单 4563 反馈 9 条）

| # | 反馈要点 | 落点 | 复验 |
| --- | --- | --- | --- |
| 1 | 活动总表无新建入口；日期要先填「待定」建草稿 | `frontend/src/pages/EventList.tsx` 新建面板（活动名/我方角色/负责人必填、城市可空、日期可空）；`POST /api/events` 收 `scheduled_date=null` | `docs/rew-curl-raw.txt` §1 |
| 2 | 一场活动要登记多个参与组织，各视图共用同一活动编号 | `event_org` 表 + `/orgs` 四件套；首页「参与组织」面板；总表/任务表/甘特仍只认 `event_id` | §2、`backend/tests/test_ac7_rework.py::test_event_orgs_crud_and_share_one_event_id` |
| 3 | 外部链接与「赛事页」「宣发日历」两开关要能编辑并返回 | `/links` 四件套 + `/module-flags` 读写；活动详情带 `links`、`module_flags` | §3 |
| 4 | 活动改举办日期要发事件；任务改期不能占用同名事件 | `PATCH /api/events/{id}` → `event.rescheduled`（带 old/new）；任务改期改发 `task.rescheduled` | §4、`test_event_reschedule_emits_event_rescheduled_and_task_reschedule_is_separate` |
| 5 | 每个数字可点开看组成；待收与待交分别可点；权益与逾期也要能点；角色只决定先后顺序 | `summary` 9 个区块全返回、`role_order` 只调顺序；`/summary/{key}` 对 `receivable/deliverable/equity_pending/overdue_total` 全可下钻 | §5、`test_summary_drilldown_receivable_deliverable_equity_overdue`、`test_ac4_role_orders` |
| 6 | 阻塞事项口径应为「阻塞状态的任务 + 各模块上报」 | `service.list_blockers` 改为该口径；归档闸门改用 `list_archive_leftovers` | §6、`test_blockers_scope_is_blocked_tasks_plus_module_reports` |
| 7 | 任务要能关联合作/环节/物料 | `task.cooperation_ref/stage_ref/material_ref` + 建任务表单三格 | §7 |
| 8 | 任务负责人、开始时间、状态要能改，状态列中文 | 任务表行内可改 `owner_id/status/start_at`；`TASK_STATUS_LABELS` 出中文 `status_label` | §7、`test_task_fields_owner_dates_status_and_refs` |
| 9 | 首页汇总缺 OpenAPI 片段与事件字段说明 | `docs/api-summary-contract.md`（YAML 片段 + 口径 + 复跑）、`docs/events-contract.md`（三类事件字段与订阅方） | 两文件内复跑命令 |

复跑：`docs/rew-curl-raw.txt` 的生成命令可直接重放（起 8099 端口的 API 后逐段执行）。
