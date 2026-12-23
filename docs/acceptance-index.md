# EVT-01 验收索引（problem 4563）

每条验收 → 落点（接口/页面）→ 用例文件 → 本次实跑证据。证据只写真实运行结果；未跑到的标【待跑】。

实跑命令（后端，2026-12-24 本机，返工第 2 版）：

```
$ cd backend && export DATABASE_URL="$(cat ../.pg_uri)"   # 由 scripts/pg_up.py + scripts/make_db.py 生成
$ uv run --python 3.11 pytest -v
============================= test session starts ==============================
platform linux -- Python 3.11.16, pytest-9.2.0, pluggy-1.7.0 -- /home/rakazo/clawhunt/4563/repo/.venv/bin/python
cachedir: .pytest_cache
rootdir: /home/rakazo/work/4563-rework
configfile: pyproject.toml
plugins: anyio-4.16.0, platformdirs-4.14.10
collecting ... collected 25 items

tests/test_ac1_next_todo_sync.py::test_ac1_change_one_task_keeps_other_events_unchanged PASSED [  4%]
tests/test_ac1_next_todo_sync.py::test_ac1_table_and_gantt_read_same_record PASSED [  8%]
tests/test_ac2_undated_event.py::test_ac2_undated_event_accepts_tasks PASSED [ 12%]
tests/test_ac2_undated_event.py::test_ac2_undated_event_shows_cooperation_progress PASSED [ 16%]
tests/test_ac2_undated_event.py::test_ac2_undated_excluded_from_dated_filter PASSED [ 20%]
tests/test_ac3_reschedule.py::test_ac3_preview_lists_downstream_only PASSED [ 24%]
tests/test_ac3_reschedule.py::test_ac3_cascade_moves_whole_chain PASSED  [ 28%]
tests/test_ac3_reschedule.py::test_ac3_only_current_keeps_successors_and_flags_them PASSED [ 32%]
tests/test_ac3_reschedule.py::test_ac3_cancel_path_makes_no_write PASSED [ 36%]
tests/test_ac4_summary.py::test_ac4_role_orders PASSED                   [ 40%]
tests/test_ac4_summary.py::test_ac4_every_number_has_breakdown_that_adds_up PASSED [ 44%]
tests/test_ac4_summary.py::test_ac4_receivable_and_deliverable_open_separately PASSED [ 48%]
tests/test_ac4_summary.py::test_ac4_unconnected_module_is_not_counted_as_zero PASSED [ 52%]
tests/test_ac5_lifecycle.py::test_ac5_full_lifecycle_and_archive_gate PASSED [ 56%]
tests/test_ac5_lifecycle.py::test_ac5_cancel_requires_reason_and_emits_event PASSED [ 60%]
tests/test_ac5_lifecycle.py::test_ac5_follow_up_task_requires_owner_and_due PASSED [ 64%]
tests/test_ac6_filter_overdue.py::test_ac6_filters PASSED                [ 68%]
tests/test_ac6_filter_overdue.py::test_ac6_overdue_is_tasks_plus_module_reports PASSED [ 72%]
tests/test_ac7_rework.py::test_create_event_with_undated_schedule PASSED [ 76%]
tests/test_ac7_rework.py::test_event_orgs_crud_and_share_one_event_id PASSED [ 80%]
tests/test_ac7_rework.py::test_event_links_and_module_flags PASSED       [ 84%]
tests/test_ac7_rework.py::test_event_reschedule_emits_event_rescheduled_and_task_reschedule_is_separate PASSED [ 88%]
tests/test_ac7_rework.py::test_blockers_scope_is_blocked_tasks_plus_module_reports PASSED [ 92%]
tests/test_ac7_rework.py::test_summary_drilldown_receivable_deliverable_equity_overdue PASSED [ 96%]
tests/test_ac7_rework.py::test_task_fields_owner_dates_status_and_refs PASSED [100%]

=============================== warnings summary ===============================
../../../clawhunt/4563/repo/.venv/lib/python3.11/site-packages/platformdirs/api.py:441
  /home/rakazo/clawhunt/4563/repo/.venv/lib/python3.11/site-packages/platformdirs/api.py:441: RuntimeDirWarning: XDG_RUNTIME_DIR is not set, falling back to /tmp/runtime-1000
    return Path(self.user_runtime_dir)

../../../clawhunt/4563/repo/.venv/lib/python3.11/site-packages/fastapi/testclient.py:1
  /home/rakazo/clawhunt/4563/repo/.venv/lib/python3.11/site-packages/fastapi/testclient.py:1: StarletteDeprecationWarning: Using `httpx` with `starlette.testclient` is deprecated; install `httpx2` instead.
    from starlette.testclient import TestClient as TestClient  # noqa

-- Docs: https://docs.pytest.org/en/stable/how-to/capture-warnings.html
======================== 25 passed, 2 warnings in 2.46s ========================
```

环境：Python 3.11.16 / PostgreSQL 16.2（`scripts/pg_up.py` 内嵌二进制起库，不需预装 PostgreSQL、不需 docker）/ Node v20.19.2 / npm 10.9.2。
前置依赖逐项声明见 README §1.1；一条命令复跑：`bash scripts/verify.sh`。
本索引覆盖 7 个测试文件共 25 条用例：test_ac1_next_todo_sync(2) + test_ac2_undated_event(3) + test_ac3_reschedule(4) + test_ac4_summary(4) + test_ac5_lifecycle(3) + test_ac6_filter_overdue(2) + test_ac7_rework(7)。

| 验收 | 落点 | 用例 | 证据 |
|---|---|---|---|
| AC1 四场活动（含一场日期待定）；改第三场待办日期 → 总表「下一待办」与甘特同步、其余三场不变 | `PATCH /api/tasks/{id}`、`GET /api/events`、`GET /api/events/{id}/gantt` | `test_ac1_change_one_task_keeps_other_events_unchanged`、`test_ac1_table_and_gantt_read_same_record` | 2 passed；A/B/D 三场「下一待办+逾期+任务全字段」快照逐字段相等 |
| AC2 日期待定活动仍能建任务、首页仍见合作进展 | `POST /api/events/{id}/tasks`、`GET /api/events/{id}/summary` | `test_ac2_*`（3 条） | 3 passed；D 场 3 条合作桩、`next_step=null` |
| AC3 甘特拖有依赖任务 → 列受影响后置节点 + 三选一 + 表格读同一记录 | `/reschedule-preview`、`/reschedule`、`GET /api/tasks` | `test_ac3_*`（4 条） | 4 passed；A→{T2→{T3,T4}} 只列本场 3 个后置；cascade 全动、only_current 不动并标 blocked、cancel 不落库 |
| AC4 协办/主办两套首页顺序；数字可下钻；待收/待交分别可点；下一步为空有提示 | `GET /api/events/{id}/summary`、`/summary/{key}` | `test_ac4_*`（4 条） | 4 passed；两种角色顺序按 `role_order`；每个数字 breakdown 求和等于总数；未接入模块不按 0 计 |
| AC5 阶段流转、取消须填原因并发事件、遗留未清不能归档、逐条处理后归档发事件 | `/status`、`/cancel`、`/blockers`、`/receipts`、`/transition-log` | `test_ac5_*`（3 条） | 3 passed；归档被 409 拦并列条目；关闭后归档成功，`event.archived` + 3 个 receipt + 日志含操作人与时间 |
| AC6 总表四维筛选；逾期 = 任务侧 + 模块上报 | `GET /api/events` 筛选参数 | `test_ac6_*`（2 条） | 2 passed；城市/角色/负责人/时间四组集合断言；4 逾期任务 + 2 + 3 = 9，未接入模块不计入 |
| AC7 关键页面截图或录屏 | 总表 / 单场首页（两视图）/ 任务表 / 甘特图 / 归档闸门 | `frontend/tests/e2e/evt01.spec.ts`（自动落盘） | 16 张 PNG（含 2 张并排拼接）+ 1 段 webm，实跑 `1 passed (47.7s)`；文件名：ac01-总表改期前/后/甘特同步、ac01-总表改期前后对照、ac02-待定场任务与合作进展、ac03-拖动三选对话框、ac04-主办/协办首页与数字下钻、ac04-首页两视图、ac05-归档闸门409与逐条处理、ac06-筛选与逾期口径、rew01-新建待定活动、rew02-参与组织与链接与开关、rew03-改期与改回待定、rew04-待收明细下钻、rew05-任务表字段、demo.webm；逐张对应见 README §7（返工 9 条截图对应见 README §9） |
