"""AC5：状态流转、取消须填原因并发事件、有遗留不能归档、逐条处理后归档并发归档事件。"""


def _walk(client, event_id, targets, reason=None):
    for t in targets:
        r = client.post(f"/api/events/{event_id}/status", json={"to_status": t, "reason": reason,
                                                              "operator": "qa-user"})
        assert r.status_code == 200, (t, r.text)


def test_ac5_full_lifecycle_and_archive_gate(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    eid = ids["D"]

    # 非法跳转：draft 不能直接归档
    r = client.post(f"/api/events/{eid}/status", json={"to_status": "archived"})
    assert r.status_code == 409
    assert r.json()["detail"]["code"] == "illegal_transition"

    _walk(client, eid, ["preparing", "ongoing", "wrapping"])

    # 有未处理遗留：归档被拦，且逐条列出
    r = client.post(f"/api/events/{eid}/status", json={"to_status": "archived", "operator": "qa-user"})
    assert r.status_code == 409
    detail = r.json()["detail"]
    assert detail["code"] == "archive_blocked"
    assert len(detail["items"]) >= 1
    # 归档闸门用「遗留项」口径，与「阻塞事项」是两个口径
    body = client.get(f"/api/events/{eid}/blockers").json()
    leftovers = body["archive_leftovers"]["items"]
    assert len(leftovers) == len(detail["items"])

    # 逐条关闭
    for b in leftovers:
        rr = client.patch(f"/api/tasks/{b['task_id']}", json={"status": "cancelled"})
        assert rr.status_code == 200

    # 归档通过
    r = client.post(f"/api/events/{eid}/status", json={"to_status": "archived", "operator": "qa-user"})
    assert r.status_code == 200
    assert r.json()["status"] == "archived"

    # 归档事件已发出，且订阅方 receipt 有记录
    outbox = client.get(f"/api/events/{eid}/events").json()["items"]
    assert any(x["type"] == "event.archived" for x in outbox)
    receipts = client.get(f"/api/events/{eid}/receipts").json()["items"]
    subs = {x["subscriber"] for x in receipts if x["event_type"] == "event.archived"}
    assert subs == {"EVT-02", "EVT-07", "EVT-09"}

    # 流转日志有操作人与时间
    log = client.get(f"/api/events/{eid}/transition-log").json()["items"]
    assert log[-1]["to"] == "archived" and log[-1]["operator"] == "qa-user" and log[-1]["created_at"]

    # 已归档为终态
    r = client.post(f"/api/events/{eid}/status", json={"to_status": "wrapping"})
    assert r.status_code == 409


def test_ac5_cancel_requires_reason_and_emits_event(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    eid = ids["A"]

    r = client.post(f"/api/events/{eid}/cancel", json={})
    assert r.status_code == 422
    assert r.json()["detail"]["code"] == "cancel_reason_required"

    r = client.post(f"/api/events/{eid}/cancel", json={"reason": "客户预算取消", "operator": "qa-user"})
    assert r.status_code == 200
    outbox = client.get(f"/api/events/{eid}/events").json()["items"]
    assert any(x["type"] == "event.cancelled" and x["payload"]["reason"] == "客户预算取消" for x in outbox)

    # 取消后活动只读
    tasks = client.get("/api/tasks", params={"event_id": eid}).json()["items"]
    rr = client.patch(f"/api/tasks/{tasks[0]['id']}", json={"status": "done"})
    assert rr.status_code == 409
    assert rr.json()["detail"]["code"] == "event_cancelled_readonly"


def test_ac5_follow_up_task_requires_owner_and_due(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    eid = ids["D"]

    r = client.post(f"/api/events/{eid}/tasks", json={"title": "跟进:物料尾款", "is_follow_up": True})
    assert r.status_code == 422

    r = client.post(f"/api/events/{eid}/tasks",
                    json={"title": "跟进:物料尾款", "is_follow_up": True, "owner_id": "u-wang"})
    assert r.status_code == 422

    r = client.post(f"/api/events/{eid}/tasks",
                    json={"title": "跟进:物料尾款", "is_follow_up": True,
                          "owner_id": "u-wang", "due_at": "2026-12-31T09:00:00+00:00"})
    assert r.status_code == 201
    # 带负责人与期限的跟进任务视为已处理：不再作为归档闸门的遗留项
    blockers = client.get(f"/api/events/{eid}/blockers").json()["items"]
    assert all(b["kind"] != "follow_up" for b in blockers)
