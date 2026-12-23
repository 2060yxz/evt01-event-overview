# EVT-01 验收对照与复跑（problem 4563 · 返工第 2 版）

本文件把平台的 7 条验收标准（AC1–AC7）与买家 9 条返工意见，逐条落到仓库里的文件、可复跑命令和期望输出。所有输出都在本仓库当前 commit 上实跑过，原始回显见 `docs/`。

## 一条命令复跑全部

```bash
bash scripts/verify.sh                       # 起本机 PostgreSQL 16.2 → alembic upgrade head → seed → pytest -q
cd backend && uv run --python 3.11 pytest -q   # 25 passed
cd frontend && npx playwright test            # 2 passed
```

原始回显：`docs/pytest-rew-raw.txt`、`docs/playwright-rew-raw.txt`、`docs/rew-curl-raw.txt`（接口逐段实跑，首段即生成命令）、`docs/pytest-v-raw.txt`、`docs/playwright-raw.txt`。

环境：Python 3.11.16 / FastAPI / SQLAlchemy 2.0 / Alembic / PostgreSQL 16.2（pgserver 内嵌二进制，无需 docker）/ React 18 + TypeScript + Vite / Chromium。规模：`backend/app/api.py` 34 条路由、`backend/app/models.py` 12 张表。

---

## AC1–AC7 逐条对照

| 验收标准 | 落点（文件:行） | 用例 | 期望输出 |
|---|---|---|---|
| **AC1** 录入四场活动（其中一场举办日期待定）；在第三场活动里改掉一项待办的日期 → 总表「下一待办」随之更新、甘特图同步变化，其余三场日期保持原值 | `PATCH /api/tasks/{id}` `backend/app/api.py:501`；总表 `backend/app/api.py:79` 的 next_to_do 由 `backend/app/service.py:46` 现算；甘特 `backend/app/api.py:484` 与表格 `backend/app/api.py:465` 读同一条 task 记录 | `backend/tests/test_ac1_next_todo_sync.py`：`test_ac1_change_one_task_keeps_other_events_unchanged`（按 (event_id,task_id) 建索引快照四场，含日期待定的 D 场，改 C 场一条任务 due_at +2 天后断言 C 的 next_to_do 变新值、同一 id 新日期同时出现在表格与甘特、A/B/D 快照逐字段相等）、`test_ac1_table_and_gantt_read_same_record`（两接口同 id 同 updated_at） | 2 passed；seed 四场：A 北京 主办、B 上海 协办、C 广州 主办（改期对象）、D 深圳 主办 日期待定 |
| **AC2** 举办日期待定的活动仍能新建任务，首页仍能看到合作进展 | `event.scheduled_date` 可空 `backend/app/models.py:33`；`POST /api/events/{id}/tasks` `backend/app/api.py:441`；首页 `GET /api/events/{id}/summary` `backend/app/api.py:564` 不读 scheduled_date | `backend/tests/test_ac2_undated_event.py` 3 条 | 待定场建任务 201 且可见；summary 的 cooperation.progress 非空可展开；前端显示「日期待定」；待定场只在「不限时间」筛选里出现（README 有意行为说明） |
| **AC3** 在甘特图拖动一项有后续依赖的任务：系统列出受影响的后续节点；选「一并调整」则后续节点顺延，选「只改当前任务」则后续不动，选「放弃」则恢复原日期；表格视图读到的是同一条记录 | 预览 `POST /api/tasks/{id}/reschedule-preview` `backend/app/api.py:543`（只读不落库）；闭包计算 `backend/app/service.py:217` `downstream_closure`、`service.py:249` `preview_reschedule`；落库 `backend/app/api.py:553` → `service.py:289` `apply_reschedule`（mode=cascade 整体平移 / only_current 只写当前且违反依赖的后置标 blocked / cancel 前端回滚不落库）；三选对话框 `frontend/src/pages/Gantt.tsx:236–242`，受影响节点列表 `Gantt.tsx:222–232` | `backend/tests/test_ac3_reschedule.py` 4 条：`test_ac3_preview_lists_downstream_only`（A→B→C 链 + A→D 旁支，预览只列本场后置节点）、`test_ac3_cascade_moves_whole_chain`、`test_ac3_only_current_keeps_successors_and_flags_them`、`test_ac3_cancel_path_makes_no_write` | 4 passed；表格 `GET /api/tasks?event_id=` 读回同 id 与新日期；依赖环 409 并给环路径；跨活动依赖不支持 |
| **AC4** 协办、主办两种首页视图的优先显示内容符合范围描述；首页每个数字点开能看到组成明细，「我方待收」「我方待交」可分别点开；「下一步」为空时出现补充提示 | summary 一次返回固定 9 键 `backend/app/api.py:564` → `backend/app/service.py:396` `build_summary`；顺序由 `service.py:357` `role_order` 按活动我方角色调整，两种角色都返回全部 9 键；下钻 `GET /api/events/{id}/summary/{key}` `backend/app/api.py:570` → `service.py:458` `block_detail`，receivable（我方待收）/deliverable（我方待交付）/equity_pending（待兑现权益）/overdue_total（逾期合计）四个键全部可点开且 value 等于 breakdown 分项之和；前端「查看组成明细」`frontend/src/pages/EventHome.tsx:340`，下钻请求 `EventHome.tsx:44`；「下一步」为空提示 `frontend/src/pages/EventHome.tsx:408–412` | `backend/tests/test_ac4_summary.py` 4 条：`test_ac4_role_orders`、`test_ac4_every_number_has_breakdown_that_adds_up`、`test_ac4_receivable_and_deliverable_open_separately`、`test_ac4_unconnected_module_is_not_counted_as_zero` | 4 passed；未接入模块标 connected=false，不按 0 计 |
| **AC5** 活动按 草稿→筹备中→举办中→收尾中→已归档 流转；取消活动必须填写原因并发出取消事件；有未处理的遗留事项时不能归档，逐条关闭或转为带负责人和期限的跟进任务后才能归档，归档时发出归档事件 | 状态机白名单 `backend/app/service.py:29` `TRANSITIONS`（archived 终态，DB 侧 CHECK 兜底）；取消 `backend/app/api.py:163` → `service.py:128` `cancel_event`（缺 cancel_reason 返 422，写 event.cancelled）；归档闸门 `service.py:192` `list_archive_leftovers`（全部未完成任务）；`GET /api/events/{id}/blockers` `backend/app/api.py:171` 同时返回阻塞事项与归档遗留两个口径；归档成功发 event.archived `service.py:123`；流转日志 `GET /api/events/{id}/transition-log` `backend/app/api.py:213` | `backend/tests/test_ac5_lifecycle.py` 3 条：`test_ac5_full_lifecycle_and_archive_gate`、`test_ac5_cancel_requires_reason_and_emits_event`、`test_ac5_follow_up_task_requires_owner_and_due` | 3 passed；带遗留归档 409 并列条目；归档成功后 outbox 有 event.archived、receipt 有订阅方、transition_log 含操作人与时间；取消后只读、已归档不可回退 |
| **AC6** 总表按城市、时间、我方角色、负责人筛选结果正确；逾期项数等于逾期任务数加各模块上报的逾期数 | 筛选全在后端 SQL 层 `backend/app/api.py:79` `list_events`：city / our_role / owner_id / status / date_from / date_to / include_undated，前端不做二次过滤；逾期口径 `service.py:63` `overdue_task_count`（任务侧 status≠done 且 due_at<now）+ `service.py:74` `module_overdue`（各模块按统一契约上报），相加得 `service.py:89` `overdue_total`，分项在 breakdown，未接入模块不计入 | `backend/tests/test_ac6_filter_overdue.py` 2 条：`test_ac6_filters`（城市/我方角色/负责人/时间四种筛选的结果集合）、`test_ac6_overdue_is_tasks_plus_module_reports`（桩模块上报 2 与 3、任务侧 4 条逾期 → 总数 9，分项相加等于总数） | 2 passed；「最近一次更新」取各模块 updated_at 最大值，未接入模块标未接入 |
| **AC7** 提供关键页面截图或录屏 | `docs/shots/` 16 张 PNG + `docs/shots/demo.webm`；自动落盘脚本 `frontend/tests/e2e/evt01.spec.ts`、`frontend/tests/e2e/rework.spec.ts`；截图与验收条的对应表在 README §7 | `frontend/tests/e2e/evt01.spec.ts`（全流程含 AC1 改期联动 / AC3 拖动三选 / AC4 两视图 / AC5 归档闸门 / AC6 筛选）、`frontend/tests/e2e/rework.spec.ts`（返工 9 条） | 2 passed（1.1m）；文件名：ac01-总表改期前/后/甘特同步/改期前后对照、ac02-待定场任务与合作进展、ac03-拖动三选对话框、ac04-协办首页与数字下钻、ac04-主办首页与数字下钻、ac04-首页两视图、ac05-归档闸门409与逐条处理、ac06-筛选与逾期口径、demo.webm |

---

## 买家 9 条返工意见 → 落点 → 可复核处

| # | 返工要点 | 落点 | 可复核处 |
|---|---|---|---|
| 1 | 举办日期可先填「待定」建草稿；页面上没有创建活动入口 | `frontend/src/pages/EventList.tsx:166` 新建活动面板（活动名/我方角色/负责人必填，城市与日期可空）；`POST /api/events` `backend/app/api.py:67` 收 `scheduled_date=null` | `docs/rew-curl-raw.txt` §1（HTTP 201、status=draft、scheduled_date=null）；`backend/tests/test_ac7_rework.py::test_create_event_with_undated_schedule`；截图 `docs/shots/rew01-新建待定活动.png` |
| 2 | 一场活动登记多个参与组织，各视图共用同一个活动编号 | `event_org` 表 `backend/app/models.py:197`；`GET/POST/PATCH/DELETE /api/events/{id}/orgs` `backend/app/api.py:290–338`，唯一约束 (event_id,name,org_role)，重名 409 `org_exists`；总表/任务表/甘特仍只认 event_id | `docs/rew-curl-raw.txt` §2（三次 201 → count=3 → 重名 409 → DELETE 后 count 减 1）；`test_event_orgs_crud_and_share_one_event_id`；截图 `rew02-参与组织与链接与开关.png` |
| 3 | 活动上可保存外部链接；两个功能开关（赛事页、宣发日历）要能改、能返回 | `/api/events/{id}/links` 四件套 `backend/app/api.py:341–383`；`GET/PATCH /api/events/{id}/module-flags` `backend/app/api.py:384–402`，回包带 `read_by=["EVT-08","EVT-07"]`；活动详情 `GET /api/events/{id}` 直接返回 links 与 module_flags | `docs/rew-curl-raw.txt` §3（201 + 两个开关 true）；`test_event_links_and_module_flags`；截图 `rew02-参与组织与链接与开关.png` |
| 4 | 活动改期要发事件；任务改期不能占用同名事件 | `PATCH /api/events/{id}` `backend/app/api.py:264` → `service.py:489` `reschedule_event`：举办日期真变了才发 `event.rescheduled`，载荷 event_id / old_scheduled_date / scheduled_date / operator，改回「待定」同样发事件且 new 记 null，值没变则 changed=false 不发；任务改期改发 `task.rescheduled` | `docs/rew-curl-raw.txt` §4（changed=true → 同值再发 changed=false → 任务改期后 event.rescheduled 条数不变）；`test_event_reschedule_emits_event_rescheduled_and_task_reschedule_is_separate`；字段说明 `docs/events-contract.md`；截图 `rew03-改期与改回待定.png` |
| 5 | 每个数字可点开看组成明细；「我方待收」「我方待交」可分别点开；权益与逾期也要能点；角色只决定先后顺序 | summary 固定 9 键全返回、`role_order` 只调顺序；`/summary/{key}` 对 receivable / deliverable / equity_pending / overdue_total 全可下钻，value == sum_of_breakdown | `docs/rew-curl-raw.txt` §5（两角色键序 + 4 行 ok）；`test_summary_drilldown_receivable_deliverable_equity_overdue`、`test_ac4_role_orders`；截图 `rew04-待收明细下钻.png` |
| 6 | 「阻塞事项」= 状态为阻塞的任务 + 各模块上报的阻塞项；「最近一次更新」取各模块最新；归档遗留另算 | `service.py:153` `list_blockers` 改为该口径（status=blocked 的任务 + module_blocker 未关闭项，每条带 source=task\|module）；归档闸门改用 `service.py:192` `list_archive_leftovers`；`GET /api/events/{id}/blockers` 同时返回 items 与 archive_leftovers | `docs/rew-curl-raw.txt` §6；`test_blockers_scope_is_blocked_tasks_plus_module_reports`；截图 `rew04-待收明细下钻.png` 右栏（阻塞事项 · EVT-07 宣发日历未回填 · 编号 PRO-01 · 上报时间） |
| 7 | 任务可关联合作/环节/物料（存对方编号） | `task.cooperation_ref` / `stage_ref` / `material_ref` 三列 `backend/app/models.py:93`（迁移 `backend/migrations/versions/b7a1c4d92e10_rework_orgs_blockers_task_refs.py`）；建任务与 `PATCH /api/tasks/{id}` 都可写，只存对方编号、不复制对方数据 | `docs/rew-curl-raw.txt` §7；`test_task_fields_owner_dates_status_and_refs`；截图 `rew05-任务表字段.png` 首行右侧 COOP-7 / STAGE-2 / MAT-31 |
| 8 | 任务有一名负责人、起止时间、状态（待开始/进行中/阻塞/已完成/已取消）；状态列显示中文 | 任务表行内可改 `frontend/src/pages/TaskTable.tsx:100–140`；`PATCH /api/tasks/{id}` `backend/app/api.py:501` 写 owner_id / start_at / status；出参带中文 status_label `backend/app/api.py:436`（映射表 `backend/app/models.py:24`）；新建任务表单加负责人 | `docs/rew-curl-raw.txt` §7；`test_task_fields_owner_dates_status_and_refs`；截图 `rew05-任务表字段.png` |
| 9 | 汇总接口约定文档（OpenAPI 片段：计数项、逾期数、阻塞项、最近更新时间）+ 改期/取消/归档三类事件字段说明 | `docs/api-summary-contract.md`（三条路径、四个 schema、各键枚举/单位/meaning、6 条口径、末尾可直接重放的 shell）；`docs/events-contract.md`（三类事件触发点/字段/订阅方，task.rescheduled 单独成节说明为何不能混用） | 两文件内均带复跑命令与预期输出；README §4.1 接口表、§9 返工对照表 |

---

## 明确不做与边界

- 事件只做拉模式：落 `event_outbox`，订阅方按 after 游标拉 `GET /api/events/{id}/events`；本单不实现推送回调（订单未要求）。
- 无登录态与多租户：接口未加鉴权（原范围未含），接入账号体系请另开工单。
- 模块数据仍是桩：`module_stat_stub` / `cooperation_stub` 由 seed 与 `POST /api/_seed/summary-stub` 写入，EVT-02/04/05/06/07/08 真接入时替换；未接入的模块页面显示「未接入·桩数据」，不拿 0 冒充真实值。
- 组织角色为固定 5 值（主办方/协办方/承办方/支持单位/其他），要自由文本需改枚举。
- 迁移只新增（2 张表 + task 三列），无删列改名，旧数据可直接 `alembic upgrade head`。
- 本仓库不含真实生产数据、凭证或隐私信息。
