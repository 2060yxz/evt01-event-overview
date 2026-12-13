"""AC6：总表按城市/时间/我方角色/负责人筛选；逾期项数 = 逾期任务数 + 各模块上报逾期数（模块为桩）。"""


def test_ac6_filters(client, seeded):
    def names(**params):
        items = client.get("/api/events", params=params).json()["items"]
        return sorted(x["city"] for x in items)

    assert names(city="上海") == ["上海"]
    assert names(our_role="主办") == ["北京", "广州", "深圳"]
    assert names(owner_id="u-wang") == ["北京", "广州"]
    assert names(date_from="2027-02-01", date_to="2027-03-31") == ["上海", "广州"]
    assert names(city="广州", our_role="主办", owner_id="u-wang") == ["广州"]
    assert names(city="广州", our_role="协办") == []


def test_ac6_overdue_is_tasks_plus_module_reports(client, seeded):
    ev = client.post("/api/events", json={
        "name": "逾期口径校验场", "city": "杭州", "our_role": "主办", "owner_id": "u-qa",
    }).json()
    eid = ev["id"]

    # 任务侧 4 条逾期（3 条 todo/doing，1 条已完成不计）
    for i in range(4):
        client.post(f"/api/events/{eid}/tasks",
                    json={"title": f"逾期任务{i}", "due_at": "2026-12-01T09:00:00+00:00"})
    r = client.post(f"/api/events/{eid}/tasks",
                    json={"title": "已完成的旧任务", "due_at": "2026-12-01T09:00:00+00:00"})
    client.patch(f"/api/tasks/{r.json()['id']}", json={"status": "done"})
    client.post(f"/api/events/{eid}/tasks",
                json={"title": "未来任务", "due_at": "2027-06-01T09:00:00+00:00"})

    # 模块侧上报 2 与 3，另有一个未接入模块（不计入，不按 0 计）
    client.post("/api/_seed/summary-stub", json={
        "event_id": eid, "module": "promo_overdue", "name": "宣发逾期",
        "value": 2, "overdue": 2, "breakdown": [{"name": "海报", "value": 1}, {"name": "短视频", "value": 1}],
    })
    client.post("/api/_seed/summary-stub", json={
        "event_id": eid, "module": "checkin_overdue", "name": "签到逾期",
        "value": 3, "overdue": 3, "breakdown": [{"name": "闸机", "value": 2}, {"name": "志愿者", "value": 1}],
    })
    client.post("/api/_seed/summary-stub", json={
        "event_id": eid, "module": "staff_gap", "name": "到岗缺口",
        "value": 0, "overdue": 0, "connected": False,
    })

    od = client.get(f"/api/events/{eid}").json()["overdue"]
    assert od["task_overdue"] == 4
    assert od["module_overdue"] == 5
    assert od["total"] == 9

    per_module = {x["module"]: x["overdue"] for x in od["breakdown"]}
    assert per_module["promo_overdue"] == 2
    assert per_module["checkin_overdue"] == 3
    assert per_module["staff_gap"] is None  # 未接入：不计入、也不按 0 计

    # 分项相加等于总数（不硬编码之外的中间量）
    connected_sum = sum(v for v in per_module.values() if v is not None)
    assert od["task_overdue"] + connected_sum == od["total"]

    # 总表里同一场读到同一个数
    row = next(x for x in client.get("/api/events").json()["items"] if x["id"] == eid)
    assert row["overdue"]["total"] == 9
