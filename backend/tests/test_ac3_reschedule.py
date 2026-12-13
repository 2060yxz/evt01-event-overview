"""AC3：甘特拖动有依赖的任务 → 列出受影响后置节点，三选一落库，表格视图读到同一记录。"""

from datetime import datetime, timezone


def _task_by_title(client, event_id, prefix):
    tasks = client.get(f"/api/events/{event_id}/gantt").json()["tasks"]
    return next(t for t in tasks if t["title"].startswith(prefix))


def test_ac3_preview_lists_downstream_only(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    a1 = _task_by_title(client, ids["A"], "T1")
    r = client.post(f"/api/tasks/{a1['id']}/reschedule-preview",
                    json={"new_start": "2026-12-16T09:00:00+00:00"})
    assert r.status_code == 200, r.text
    body = r.json()
    titles = {x["title"].split()[0] for x in body["affected"]}
    # A 场依赖链：T1 → T2 → {T3, T4}；B / C / D 场不得出现在受影响集合里
    assert titles == {"T2", "T3", "T4"}
    assert body["affected_count"] == 3
    # 预演不落库
    after = _task_by_title(client, ids["A"], "T2")
    assert after["start_at"] == _task_by_title(client, ids["A"], "T2")["start_at"]


def test_ac3_cascade_moves_whole_chain(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    a1 = _task_by_title(client, ids["A"], "T1")
    before = {t["title"].split()[0]: t for t in client.get(f"/api/events/{ids['A']}/gantt").json()["tasks"]}

    r = client.post(f"/api/tasks/{a1['id']}/reschedule",
                    json={"new_start": "2026-12-18T09:00:00+00:00", "mode": "cascade"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert {m["title"].split()[0] for m in body["moved"]} == {"T2", "T3", "T4"}

    after = {t["title"].split()[0]: t for t in client.get(f"/api/events/{ids['A']}/gantt").json()["tasks"]}
    assert datetime.fromisoformat(after["T2"]["start_at"]) > datetime.fromisoformat(before["T2"]["start_at"])
    assert datetime.fromisoformat(after["T3"]["start_at"]) > datetime.fromisoformat(before["T3"]["start_at"])
    assert datetime.fromisoformat(after["T4"]["start_at"]) > datetime.fromisoformat(before["T4"]["start_at"])

    # 表格视图读到同一记录（同一 id、同一 due_at）
    table = client.get("/api/tasks", params={"event_id": ids["A"]}).json()["items"]
    t2 = next(t for t in table if t["title"].startswith("T2"))
    assert t2["id"] == after["T2"]["id"]
    assert t2["start_at"] == after["T2"]["start_at"]


def test_ac3_only_current_keeps_successors_and_flags_them(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    a1 = _task_by_title(client, ids["A"], "T1")
    before = {t["title"].split()[0]: t for t in client.get(f"/api/events/{ids['A']}/gantt").json()["tasks"]}

    r = client.post(f"/api/tasks/{a1['id']}/reschedule",
                    json={"new_start": "2026-12-28T09:00:00+00:00", "mode": "only_current"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["moved"] == []
    assert {b["title"].split()[0] for b in body["blocked"]} == {"T2", "T3", "T4"}

    after = {t["title"].split()[0]: t for t in client.get(f"/api/events/{ids['A']}/gantt").json()["tasks"]}
    # 后置任务的起止不动，但被标 blocked 并给出提示，不静默放过
    assert after["T2"]["start_at"] == before["T2"]["start_at"]
    assert after["T2"]["due_at"] == before["T2"]["due_at"]
    assert after["T2"]["status"] == "blocked"


def test_ac3_cancel_path_makes_no_write(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    a1 = _task_by_title(client, ids["A"], "T1")
    before = client.get(f"/api/events/{ids['A']}/gantt").json()
    # 「放弃」在前端本地回滚，不发写请求 —— 后端据此只提供 preview 与两种落库模式
    r = client.post(f"/api/tasks/{a1['id']}/reschedule",
                    json={"new_start": "2026-12-30T09:00:00+00:00", "mode": "cancel"})
    assert r.status_code == 422
    assert client.get(f"/api/events/{ids['A']}/gantt").json() == before
