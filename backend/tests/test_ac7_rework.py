"""返工补齐项（订单 4563 第一轮返工 9 条中可由接口验证的部分）。

编号对应买家反馈：1 建活动入口、2 参与组织、3 外部链接与两个开关、4 活动改期事件、
5 待收/待交分别可点、6 阻塞事项口径、7 任务关联合作/环节/物料、8 任务负责人与状态。
"""

from datetime import date, datetime, timezone

from app.models import EventOutbox


def _eid(seeded, key):
    return str(seeded[key].id)


def test_create_event_with_undated_schedule(client, seeded):
    """订单第 1 条：日期可以先填「待定」建草稿。"""
    r = client.post("/api/events", json={
        "name": "年度答谢会", "city": "北京", "our_role": "主办",
        "owner_id": "u-wang", "scheduled_date": None,
    })
    assert r.status_code == 201, r.text
    body = r.json()
    assert body["scheduled_date"] is None
    got = client.get(f"/api/events/{body['id']}").json()["event"]
    assert got["name"] == "年度答谢会" and got["status"] == "draft"
    assert client.get(f"/api/events/{body['id']}/module-flags").json()["competition_page"] is False


def test_event_orgs_crud_and_share_one_event_id(client, seeded):
    """订单第 2 条：一场活动可登记多个参与组织，各视图共用同一个活动编号。"""
    eid = _eid(seeded, "A")
    created = []
    for name, role in (("市体育局", "主办方"), ("赛事运营公司", "承办方"), ("裁判组", "支持单位")):
        r = client.post(f"/api/events/{eid}/orgs", json={"name": name, "org_role": role})
        assert r.status_code == 201, r.text
        created.append(r.json()["id"])
    items = client.get(f"/api/events/{eid}/orgs").json()["items"]
    assert [x["name"] for x in items][-3:] == ["市体育局", "赛事运营公司", "裁判组"]
    # 同一活动编号下，首页/任务表/甘特读到的 event_id 一致
    assert {x["event_id"] for x in client.get(f"/api/tasks?event_id={eid}").json()["items"]} == {eid}
    assert client.get(f"/api/events/{eid}/gantt").json()["event_id"] == eid
    # 重名同角色被拒
    dup = client.post(f"/api/events/{eid}/orgs", json={"name": "裁判组", "org_role": "支持单位"})
    assert dup.status_code == 409 and dup.json()["detail"]["code"] == "org_exists"
    # 改与删
    assert client.patch(f"/api/events/{eid}/orgs/{created[2]}", json={"contact": "李老师"}).status_code == 200
    assert client.delete(f"/api/events/{eid}/orgs/{created[2]}").status_code == 200
    assert len(client.get(f"/api/events/{eid}/orgs").json()["items"]) >= 2


def test_event_links_and_module_flags(client, seeded):
    """订单第 3 条：活动上可保存外部链接；两个开关供 EVT-08、EVT-07 读取。"""
    eid = _eid(seeded, "D")
    r = client.post(f"/api/events/{eid}/links", json={
        "kind": "策划案", "title": "峰会策划案 v2", "url": "https://example.com/doc/c-plan"})
    assert r.status_code == 201, r.text
    lid = r.json()["id"]
    links = client.get(f"/api/events/{eid}/links").json()["items"]
    assert any(x["id"] == lid and x["kind"] == "策划案" for x in links)
    assert client.patch(f"/api/events/{eid}/links/{lid}", json={"title": "峰会策划案 v2.1"}).status_code == 200
    # 活动详情里带链接（首页可直接打开）
    assert any(x["title"] == "峰会策划案 v2.1" for x in client.get(f"/api/events/{eid}").json()["links"])
    # 两个开关：默认关，改完能读回
    flags = client.get(f"/api/events/{eid}/module-flags").json()
    assert flags["competition_page"] is False and flags["promo_calendar"] is False
    assert flags["read_by"] == ["EVT-08", "EVT-07"]
    patched = client.patch(f"/api/events/{eid}/module-flags",
                           json={"competition_page": True, "promo_calendar": True})
    assert patched.status_code == 200
    assert patched.json()["competition_page"] is True and patched.json()["promo_calendar"] is True
    assert client.get(f"/api/events/{eid}").json()["module_flags"]["promo_calendar"] is True
    assert client.delete(f"/api/events/{eid}/links/{lid}").status_code == 200


def test_event_reschedule_emits_event_rescheduled_and_task_reschedule_is_separate(client, seeded, db):
    """订单第 4 条：活动改期发事件；任务改期用另外的事件名。"""
    eid = _eid(seeded, "A")
    ev = seeded["A"]
    old = ev.scheduled_date
    r = client.patch(f"/api/events/{eid}", json={"scheduled_date": "2027-02-02", "operator": "qa-user"})
    assert r.status_code == 200, r.text
    body = r.json()
    assert body["rescheduled"]["changed"] is True
    assert body["rescheduled"]["old_scheduled_date"] == old.isoformat()
    assert body["rescheduled"]["scheduled_date"] == "2027-02-02"
    outbox = [o for o in db.query(EventOutbox).filter(EventOutbox.event_id == ev.id).all()
              if o.event_type == "event.rescheduled"]
    assert outbox and outbox[-1].payload["scheduled_date"] == "2027-02-02"
    assert outbox[-1].payload["old_scheduled_date"] == old.isoformat()

    # 改成同一个日期不再发事件
    again = client.patch(f"/api/events/{eid}", json={"scheduled_date": "2027-02-02"})
    assert again.json()["rescheduled"]["changed"] is False

    # 日期待定：给 null 也要能改回去
    cleared = client.patch(f"/api/events/{eid}", json={"scheduled_date": None})
    assert cleared.json()["event"]["scheduled_date"] is None

    # 任务改期发 task.rescheduled，不能再借 event.rescheduled
    tid = client.get(f"/api/tasks?event_id={eid}").json()["items"][0]["id"]
    rr = client.post(f"/api/tasks/{tid}/reschedule", json={
        "new_start": "2026-12-20T09:00:00+00:00", "mode": "only_current", "operator": "qa-user"})
    assert rr.status_code == 200, rr.text
    types = [o.event_type for o in db.query(EventOutbox).filter(EventOutbox.event_id == ev.id).all()]
    assert "task.rescheduled" in types
    # 上面唯一一条改的是活动日期，任务改期没有伪造出第二条 event.rescheduled
    assert types.count("event.rescheduled") == 2  # 2027-02-02 与 null 两次真实改期


def test_blockers_scope_is_blocked_tasks_plus_module_reports(client, seeded):
    """订单第 6 条：阻塞事项 = 状态为阻塞的任务 + 各模块上报的阻塞项；归档遗留另算。"""
    eid = _eid(seeded, "A")
    tasks = client.get(f"/api/tasks?event_id={eid}").json()["items"]
    blocked_task = tasks[0]["id"]
    assert client.patch(f"/api/tasks/{blocked_task}", json={"status": "blocked"}).status_code == 200
    r = client.post(f"/api/events/{eid}/module-blockers", json={
        "module": "EVT-05", "title": "物料到货延迟", "ref_id": "MAT-07", "detail": "供应商改期"})
    assert r.status_code == 201, r.text
    body = client.get(f"/api/events/{eid}/blockers").json()
    assert body["scope"] == "blocked_tasks_and_module_blockers"
    sources = {x["source"] for x in body["items"]}
    assert sources == {"task", "module"}
    assert any(x["title"] == "物料到货延迟" for x in body["items"])
    # 非阻塞的未完成任务不进程阻塞事项
    assert all(x.get("status") != "doing" for x in body["items"])
    # 归档遗留仍是全部未完成
    assert body["archive_leftovers"]["count"] >= body["count"]
    # 模块阻塞项可关闭
    bid = [x for x in body["items"] if x["source"] == "module"][0]["blocker_id"]
    assert client.patch(f"/api/events/{eid}/module-blockers/{bid}").status_code == 200
    after = client.get(f"/api/events/{eid}/blockers").json()["items"]
    assert not any(x.get("blocker_id") == bid for x in after)


def test_summary_drilldown_receivable_deliverable_equity_overdue(client, seeded):
    """订单第 5 条：每个数字可点开看组成明细，待收与待交分别可点，权益与逾期也能点开。"""
    for key in ("A", "B"):
        eid = _eid(seeded, key)
        s = client.get(f"/api/events/{eid}/summary").json()
        by_key = {b["key"]: b for b in s["blocks"]}
        for k in ("receivable", "deliverable", "equity_pending", "overdue_total"):
            assert k in by_key, f"{key} 缺 {k}"
            d = client.get(f"/api/events/{eid}/summary/{k}")
            assert d.status_code == 200, (key, k, d.text)
            body = d.json()
            assert body["value"] == by_key[k]["value"]
            if body["items"]:
                assert sum(int(x["value"]) for x in body["items"]) == body["value"]
        assert by_key["receivable"]["value"] != by_key["deliverable"]["value"]
    # 逾期合计给出逐条任务与各模块两段
    ov = client.get(f"/api/events/{_eid(seeded, 'A')}/summary/overdue_total").json()
    labels = {x["label"] for x in ov["breakdown"]}
    assert {"任务逾期", "各模块上报"} <= labels


def test_task_fields_owner_dates_status_and_refs(client, seeded):
    """订单第 7、8 条：任务关联合作/环节/物料；负责人、起止、状态都能改，状态列给中文。"""
    eid = _eid(seeded, "C")
    r = client.post(f"/api/events/{eid}/tasks", json={
        "title": "T9 物料清单", "owner_id": "u-li",
        "start_at": "2027-03-01T09:00:00+00:00", "due_at": "2027-03-03T09:00:00+00:00",
        "cooperation_ref": "COOP-12", "stage_ref": "STAGE-3", "material_ref": "MAT-88",
    })
    assert r.status_code == 201, r.text
    t = r.json()
    assert t["owner_id"] == "u-li" and t["status_label"] == "待开始"
    assert (t["cooperation_ref"], t["stage_ref"], t["material_ref"]) == ("COOP-12", "STAGE-3", "MAT-88")

    p = client.patch(f"/api/tasks/{t['id']}", json={
        "owner_id": "u-zhao", "status": "blocked", "start_at": "2027-03-02T09:00:00+00:00"})
    assert p.status_code == 200
    assert p.json()["owner_id"] == "u-zhao" and p.json()["status_label"] == "阻塞"
    assert p.json()["start_at"].startswith("2027-03-02")

    row = [x for x in client.get(f"/api/tasks?event_id={eid}").json()["items"] if x["id"] == t["id"]][0]
    assert row["status_label"] == "阻塞" and row["material_ref"] == "MAT-88"
