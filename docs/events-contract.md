# 活动事件契约（EVT-01 发，其他模块订阅）

本单只负责发事件与落库；事件经由 `event_outbox` 表落地（同事务），
`GET /api/events/{event_id}/events` 是订阅方与验收方的读取口。
"最近一次更新"取各模块（含各模块上报的阻塞项）里最新的一条，见 `summary.updated_at_max`。

## 1. 三类事件（字段固定，新增字段只能追加）

| type | 触发点 | 关键字段 | 订阅方 |
| --- | --- | --- | --- |
| `event.rescheduled` | 活动举办日期改动（含改成/改回「日期待定」） | `event_id`、`old_scheduled_date`（ISO 日期或 null）、`scheduled_date`（ISO 日期或 null）、`operator` | EVT-02、EVT-07、EVT-09 |
| `event.cancelled` | 活动取消 | `event_id`、`reason`、`operator`、`from_status` | EVT-02、EVT-07、EVT-09 |
| `event.archived` | 活动归档（须通过归档闸门） | `event_id`、`from_status`、`operator`、`leftovers`（归档时的未完成项数） | EVT-02、EVT-07、EVT-09 |

## 2. 任务改期是另一个事件，别混用

任务排期改动发 `task.rescheduled`，载荷是
`task_id / new_start / mode(cascade|only_current) / affected（受影响任务数）/ operator`。
发生改期的是**任务**而不是**活动**时不发 `event.rescheduled`：两者订阅方不同
（EVT-03 读任务改期，EVT-02/07/09 读活动改期），混发会让下游把单任务挪动当成整场活动改期。

验证（本仓库实测，`docs/rew-curl-raw.txt` §4）：

```bash
curl -s -X PATCH http://127.0.0.1:8099/api/events/<id> -H 'Content-Type: application/json' \
  -d '{"scheduled_date":"2027-02-02","operator":"qa"}'
# 期望：rescheduled.changed=true，old_scheduled_date=原值，scheduled_date=2027-02-02
curl -s -X PATCH http://127.0.0.1:8099/api/events/<id> -H 'Content-Type: application/json' \
  -d '{"scheduled_date":"2027-02-02"}'
# 期望：rescheduled.changed=false（值没变，不发事件）
curl -s -X PATCH http://127.0.0.1:8099/api/tasks/<task_id>/reschedule -H 'Content-Type: application/json' \
  -d '{"new_start":"2026-12-20T09:00:00+00:00","mode":"only_current"}'
curl -s http://127.0.0.1:8099/api/events/<id>/events   # 期望出现 task.rescheduled，且不新增 event.rescheduled
```

## 3. 活动字段与出参约定

- `scheduled_date` 为 `null` 即「日期待定」；`PATCH /api/events/{id}` 里显式给 `null` 表示改回待定。
- `date_tbd` 是派生布尔（`scheduled_date is null`），只读。
- `city` 建活动时可留空，服务端落「待定」。
- `timezone` 默认 `Asia/Shanghai`，用于前端显示，不参与判定。
- `our_role` 只影响首页区块顺序，不改变可见数字（见 `docs/api-summary-contract.md`）。

## 4. 观察与推送的区别

本单是拉模式：订阅方按 `after` 游标拉 `GET /api/events/{id}/events`，不做推送回调。
需要推送时由接入方在 outbox 上加消费者，本单不改接口。
