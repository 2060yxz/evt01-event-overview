"""AC2：举办日期待定的活动仍能新建任务，首页仍能看到合作进展（合作数据为桩）。"""

from datetime import datetime, timezone


def test_ac2_undated_event_accepts_tasks(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    r = client.post(f"/api/events/{ids['D']}/tasks",
                    json={"title": "T3 补一个待定场任务", "due_at": "2026-12-30T09:00:00+00:00"})
    assert r.status_code == 201, r.text
    tasks = client.get("/api/tasks", params={"event_id": ids["D"]}).json()["items"]
    assert any(t["title"].startswith("T3") for t in tasks)


def test_ac2_undated_event_shows_cooperation_progress(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    summary = client.get(f"/api/events/{ids['D']}/summary").json()
    assert len(summary["cooperation"]) == 3
    assert [c["status"] for c in summary["cooperation"]].count("已完成") == 1
    # next_step 为空 —— 前端据此显示「请负责人补充下一步」
    assert summary["next_step"] is None


def test_ac2_undated_excluded_from_dated_filter(client, seeded):
    all_items = client.get("/api/events", params={"include_undated": True}).json()["items"]
    dated = client.get("/api/events",
                       params={"date_from": "2027-01-01", "include_undated": False}).json()["items"]
    assert len(all_items) == 4
    assert len(dated) == 3
    assert all(x["scheduled_date"] is not None for x in dated)
    assert any(x["date_tbd"] for x in all_items)
