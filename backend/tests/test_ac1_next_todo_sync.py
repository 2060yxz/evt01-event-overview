"""AC1：四场活动含一场日期待定；改第三场一项待办日期 → 总表「下一待办」与甘特同步，其余三场不变。"""

from datetime import datetime, timedelta, timezone


def _snapshot(client, keys_titles, ids):
    ev = client.get("/api/events").json()["items"]
    by_id = {e["id"]: e for e in ev}
    snap = {}
    for key in keys_titles:
        e = by_id[ids[key]]
        tasks = client.get(f"/api/events/{e['id']}/gantt").json()["tasks"]
        snap[key] = {
            "next_to_do": e["next_to_do"],
            "overdue": e["overdue"],
            "tasks": sorted(
                [(t["id"], t["title"], t["status"], t["start_at"], t["due_at"], t["updated_at"]) for t in tasks]
            ),
        }
    return snap


def test_ac1_change_one_task_keeps_other_events_unchanged(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    snapshot_before = _snapshot(client, ["A", "B", "D"], ids)

    # C 场：取甘特里的 T3 场地复勘（C 场最早的未完成任务）
    gantt_c = client.get(f"/api/events/{ids['C']}/gantt").json()
    t3 = next(t for t in gantt_c["tasks"] if t["title"].startswith("T3"))
    old_due = datetime.fromisoformat(t3["due_at"])
    new_due = old_due + timedelta(days=2)

    r = client.patch(f"/api/tasks/{t3['id']}", json={"due_at": new_due.isoformat()})
    assert r.status_code == 200, r.text

    # 1) 总表里 C 的「下一待办」跟着变
    items = {e["id"]: e for e in client.get("/api/events").json()["items"]}
    c = items[ids["C"]]
    assert c["next_to_do"]["task_id"] == t3["id"]
    assert datetime.fromisoformat(c["next_to_do"]["due_at"]) == new_due

    # 2) 甘特接口返回同一任务的新日期
    gantt_after = client.get(f"/api/events/{ids['C']}/gantt").json()
    t3_after = next(t for t in gantt_after["tasks"] if t["id"] == t3["id"])
    assert datetime.fromisoformat(t3_after["due_at"]) == new_due

    # 3) A / B / D 三场逐字段不变（不是只比数量，也不是只证「下一待办存在」）
    snapshot_after = _snapshot(client, ["A", "B", "D"], ids)
    assert snapshot_after == snapshot_before

    # 4) 恰恰不等于「四场一起动了」：C 自己确实变了
    assert snapshot_before.get("C") is None
    assert datetime.fromisoformat(old_due.isoformat()) != new_due


def test_ac1_table_and_gantt_read_same_record(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    gantt = client.get(f"/api/events/{ids['C']}/gantt").json()["tasks"]
    table = client.get("/api/tasks", params={"event_id": ids["C"]}).json()["items"]
    g = sorted((t["id"], t["updated_at"], t["due_at"]) for t in gantt)
    t = sorted((x["id"], x["updated_at"], x["due_at"]) for x in table)
    assert g == t
