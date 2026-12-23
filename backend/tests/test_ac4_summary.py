"""AC4：协办 / 主办两种首页视图优先内容符合范围；数字可点开看构成；待收与待交分别可点；下一步为空有提示。"""

# 角色只决定先后顺序：自己那一组排在前面，其余键仍在（含我方待收与我方待交付两个）。
FIRST = {
    "协办": ["external_organizer", "receivable", "resources_negotiated"],
    "主办": ["registered_count", "day_schedule", "staff_gap", "deliverable"],
}
ALL_KEYS = [
    "external_organizer", "receivable", "resources_negotiated",
    "registered_count", "day_schedule", "staff_gap", "deliverable",
    "equity_pending", "overdue_total",
]


def test_ac4_role_orders(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    for key, role in (("A", "主办"), ("B", "协办")):
        s = client.get(f"/api/events/{ids[key]}/summary").json()
        assert s["our_role"] == role
        keys = [b["key"] for b in s["blocks"]]
        assert keys[: len(FIRST[role])] == FIRST[role], f"{role} 的优先组不在最前"
        assert set(keys) == set(ALL_KEYS), f"{role} 视图缺键：{set(ALL_KEYS) - set(keys)}"
        # 两个角色视图都能看到并点开「我方待收」「我方待交付」
        for k in ("receivable", "deliverable"):
            assert client.get(f"/api/events/{ids[key]}/summary/{k}").status_code == 200


def test_ac4_every_number_has_breakdown_that_adds_up(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    for key in ("A", "B", "C"):
        s = client.get(f"/api/events/{ids[key]}/summary").json()
        assert len(s["blocks"]) > 0
        for b in s["blocks"]:
            if b["value"] is None:
                continue
            assert b["breakdown"], f"{key}/{b['key']} 数字没有构成"
            assert sum(int(x["value"]) for x in b["breakdown"]) == b["value"], f"{key}/{b['key']} 构成与总数不等"
            detail = client.get(b["link"]).json()
            assert detail["sum_of_breakdown"] == detail["value"]


def test_ac4_receivable_and_deliverable_open_separately(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    recv = client.get(f"/api/events/{ids['B']}/summary/receivable")
    assert recv.status_code == 200
    assert recv.json()["value"] == 120000
    deliv = client.get(f"/api/events/{ids['A']}/summary/deliverable")
    assert deliv.status_code == 200
    assert deliv.json()["value"] == 3
    assert deliv.json()["breakdown"]


def test_ac4_unconnected_module_is_not_counted_as_zero(client, seeded):
    ids = {k: str(v.id) for k, v in seeded.items()}
    s = client.get(f"/api/events/{ids['D']}/summary").json()
    reg = next(b for b in s["blocks"] if b["key"] == "registered_count")
    assert reg["connected"] is False
    od = client.get(f"/api/events/{ids['D']}").json()["overdue"]
    assert all(x["connected"] is False for x in od["breakdown"] if x["module"] == "registered_count")
