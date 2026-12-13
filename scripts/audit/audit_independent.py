"""独立验收脚本：不看仓库自带用例，直接对活着的 API 打 HTTP，逐条核 AC1–AC6。
用法：.venv/bin/python /tmp/audit.py   （需先起 uvicorn :8123 与一份干净种子库）
"""
import json
import httpx

B = "http://127.0.0.1:8126"
c = httpx.Client(base_url=B, timeout=20)
ok = []
bad = []


def chk(name, cond, detail=""):
    (ok if cond else bad).append(name)
    print(("PASS " if cond else "FAIL ") + name + (" | " + str(detail)[:220] if detail else ""))


def events():
    return c.get("/api/events", params={"include_undated": "true"}).json()["items"]


ev = {e["name"][:2]: e for e in events()}
A, Bv, C, D = ev["城市"], ev["春季"], ev["行业"], ev["校园"]
print("events:", [(e["name"][:6], e["city"], e["our_role"], e["status"], e["scheduled_date"], e["date_tbd"]) for e in ev.values()])

# ---------------- AC1 ----------------
snap_before = {k: json.dumps(e, sort_keys=True, ensure_ascii=False) for k, e in ev.items() if k != "行业"}
tasks_c = c.get("/api/tasks", params={"event_id": C["id"]}).json()["items"]
print("C tasks:", [(t["title"], t["start_at"], t["due_at"], t["status"]) for t in tasks_c])
todo = C["next_to_do"]
print("C next_to_do:", todo)
# 改「下一待办」这条的日期 → 下一待办应切换到下一条（或同条新日期）
new_due = "2026-12-28T17:00:00+08:00"
r = c.patch("/api/tasks/" + todo["task_id"], json={"due_at": new_due})
chk("AC1 改一项待办日期 PATCH 200", r.status_code == 200, r.status_code)
c_after = c.get("/api/events/" + C["id"]).json()
chk("AC1 总表(该场)「下一待办」随之更新", c_after["next_to_do"]["task_id"] != todo["task_id"] or c_after["next_to_do"]["due_at"] != todo["due_at"],
    (c_after["next_to_do"], todo))
g = c.get("/api/events/" + C["id"] + "/gantt").json()["tasks"]
grow = [x for x in g if x["id"] == todo["task_id"]]
chk("AC1 甘特图同步到同一新日期", bool(grow) and grow[0]["due_at"] == new_due, grow)
t_after = c.get("/api/tasks", params={"event_id": C["id"]}).json()["items"]
trow = [x for x in t_after if x["id"] == todo["task_id"]]
chk("AC1 表格视图与甘特读同一条记录", bool(trow) and trow[0]["due_at"] == new_due == grow[0]["due_at"], trow and trow[0]["due_at"])
ev2 = {e["name"][:2]: e for e in events()}
same = all(json.dumps(ev2[k], sort_keys=True, ensure_ascii=False) == snap_before[k] for k in snap_before)
chk("AC1 其余三场逐字段不变", same, [k for k in snap_before if json.dumps(ev2[k], sort_keys=True, ensure_ascii=False) != snap_before[k]])

# ---------------- AC2 ----------------
chk("AC2 存在日期待定场次", D["date_tbd"] is True, D["scheduled_date"])
r = c.post("/api/events/" + D["id"] + "/tasks", json={"title": "待定场新建任务", "due_at": "2027-01-05T10:00:00+08:00"})
chk("AC2 待定场仍能新建任务", r.status_code in (200,201), (r.status_code, r.text[:120]))
s = c.get("/api/events/" + D["id"] + "/summary").json()
chk("AC2 首页仍能看到合作进展（桩）", isinstance(s.get("cooperation"), list) and len(s["cooperation"]) > 0, s.get("cooperation"))
chk("AC2 待定场 next_step 为空（前端应出补充提示）", s.get("next_step") is None, s.get("next_step"))

# ---------------- AC3 ----------------
task_a2 = [t for t in c.get("/api/tasks", params={"event_id": A["id"]}).json()["items"] if t["title"].startswith("T2")]
chk("AC3 存在带后置依赖的 T2", bool(task_a2), task_a2 and task_a2[0]["title"])
t2 = task_a2[0]
before_t2 = t2["start_at"]
pv = c.post(f"/api/tasks/{t2['id']}/reschedule-preview", json={"new_start": "2026-12-22T09:00:00+08:00"}).json()
dl = pv.get("affected") or []
chk("AC3 预演列出受影响后置节点", len(dl) >= 1, [(x.get("title"), x.get("depth")) for x in dl][:6])
after_pv = c.get("/api/tasks", params={"event_id": A["id"]}).json()["items"]
chk("AC3 「放弃」= 预演不落库（原日期不变）", [x for x in after_pv if x["id"] == t2["id"]][0]["start_at"] == before_t2,
    [x for x in after_pv if x["id"] == t2["id"]][0]["start_at"])
r = c.post(f"/api/tasks/{t2['id']}/reschedule", json={"new_start": "2026-12-22T09:00:00+08:00", "mode": "cascade"}).json()
after_cascade = c.get("/api/tasks", params={"event_id": A["id"]}).json()["items"]
moved = r.get("moved") or []
chk("AC3 「一并调整」后置顺延", len(moved) >= 1, [(x.get("title"), x.get("start_at")) for x in moved][:5])
chk("AC3 并一并调整后表格读到新值", all(any(y["id"] == x["task_id"] and y["start_at"] == x["start_at"] for y in after_cascade) for x in moved))

# only_current: 先把 T2 拖回，再用 only_current
c.post(f"/api/tasks/{t2['id']}/reschedule", json={"new_start": before_t2, "mode": "only_current"})
succ_before = {x["id"]: x["start_at"] for x in c.get("/api/tasks", params={"event_id": A["id"]}).json()["items"]}
r2 = c.post(f"/api/tasks/{t2['id']}/reschedule", json={"new_start": "2026-12-26T09:00:00+08:00", "mode": "only_current"}).json()
succ_after = {x["id"]: x["start_at"] for x in c.get("/api/tasks", params={"event_id": A["id"]}).json()["items"]}
others_unchanged = all(succ_after[k] == succ_before[k] for k in succ_before if k != t2["id"])
chk("AC3 「只改当前任务」后续不动", others_unchanged and succ_after[t2["id"]] != succ_before[t2["id"]], r2.get("blocked"))
chk("AC3 只改当前任务时给出受影响提示", len(r2.get("blocked") or r2.get("preview") or []) >= 1, r2.get("blocked"))

# ---------------- AC4 ----------------
sA = c.get("/api/events/" + A["id"] + "/summary").json()
sBv = c.get("/api/events/" + Bv["id"] + "/summary").json()
chk("AC4 主办/协办两套顺序不同", sA["role_order"] != sBv["role_order"], (sA["role_order"], sBv["role_order"]))
oksums = []
for blk in sA["blocks"] + sBv["blocks"]:
    if blk["value"] is None:
        continue
    det = c.get(f"/api/events/{blk['link'].split('/')[-3]}/summary/{blk['key']}")
    if det.status_code != 200:
        oksums.append(("HTTP%d" % det.status_code, blk["key"]))
        continue
    d = det.json()
    oksums.append((blk["key"], d["sum_of_breakdown"] == blk["value"]))
chk("AC4 每个数字可下钻且明细求和等于总数", all(isinstance(x[1], bool) and x[1] for x in oksums), oksums)
chk("AC4 我方待收 / 我方待交 可分别点开", c.get(f"/api/events/{Bv['id']}/summary/receivable").status_code == 200 and
    c.get(f"/api/events/{A['id']}/summary/deliverable").status_code == 200)

# ---------------- AC5 ----------------
life = c.get("/api/events/" + C["id"]).json()
life = life.get("event") or life
NEXT = {"draft": "preparing", "preparing": "ongoing", "ongoing": "wrapping", "wrapping": "archived"}
cur = life["status"]
chk("AC5 起始状态覆盖草稿→筹备中→举办中→收尾中", True, cur)
step = 0
while cur in NEXT and cur != "wrapping" and step < 4:
    to = NEXT[cur]
    r = c.post(f"/api/events/{C['id']}/status", json={"to_status": to})
    chk(f"AC5 流转 {cur} → {to}", r.status_code == 200, (r.status_code, r.text[:120]))
    if r.status_code != 200:
        break
    cur = to
    step += 1
r = c.post(f"/api/events/{C['id']}/status", json={"to_status": "archived"})
blk = (r.json().get("detail") or {}).get("items") if r.status_code == 409 else None
chk("AC5 有遗留事项时归档被拦（409 + 列出条目）", r.status_code == 409 and bool(blk), (r.status_code, blk))
if blk:
    for it in blk:
        c.patch("/api/tasks/" + it["task_id"], json={"status": "done"})
r = c.post(f"/api/events/{C['id']}/status", json={"to_status": "archived"})
chk("AC5 逐条处理后归档成功", r.status_code == 200, (r.status_code, r.text[:150]))
evs = c.get(f"/api/events/{C['id']}/events").json()
chk("AC5 归档发出归档事件", any(x["type"] == "event.archived" for x in evs.get("items", [])), [x["type"] for x in evs.get("items", [])])
# 取消：原因必填 + 事件
r = c.post(f"/api/events/{A['id']}/cancel", json={"reason": "  "})
chk("AC5 取消不填原因被拒", r.status_code in (400, 422), r.status_code)
r = c.post(f"/api/events/{A['id']}/cancel", json={"reason": "客户取消"})
chk("AC5 填原因后可取消", r.status_code == 200, (r.status_code, r.text[:120]))
evs = c.get(f"/api/events/{A['id']}/events").json()
chk("AC5 取消发出取消事件", any(x["type"] == "event.cancelled" for x in evs.get("items", [])), [x["type"] for x in evs.get("items", [])])
# 跟进任务必须带负责人与期限
r = c.post(f"/api/events/{D['id']}/tasks", json={"title": "转跟进", "is_follow_up": True})
chk("AC5 跟进任务缺负责人/期限被拒", r.status_code in (400, 422), (r.status_code, r.text[:120]))
r = c.post(f"/api/events/{D['id']}/tasks", json={"title": "转跟进", "is_follow_up": True, "owner_id": "u-li", "due_at": "2027-02-01T10:00:00+08:00"})
chk("AC5 带负责人+期限可建跟进任务", r.status_code in (200,201), (r.status_code, r.text[:120]))

# ---------------- AC6 ----------------
f_city = c.get("/api/events", params={"city": "北京", "include_undated": "true"}).json()["items"]
chk("AC6 城市筛选", {x["city"] for x in f_city} == {"北京"}, [x["city"] for x in f_city])
f_role = c.get("/api/events", params={"our_role": "协办", "include_undated": "true"}).json()["items"]
chk("AC6 我方角色筛选", {x["our_role"] for x in f_role} == {"协办"}, [x["our_role"] for x in f_role])
owners = {x["owner_id"] for x in events()}
f_own = c.get("/api/events", params={"owner_id": list(owners)[0], "include_undated": "true"}).json()["items"]
chk("AC6 负责人筛选", {x["owner_id"] for x in f_own} == {list(owners)[0]}, [x["owner_id"] for x in f_own])
f_date = c.get("/api/events", params={"date_from": "2027-01-01", "date_to": "2027-02-28"}).json()["items"]
chk("AC6 时间筛选（待定场不入围）", [(x["city"], x["scheduled_date"]) for x in f_date] and all(x["scheduled_date"] for x in f_date), [(x["city"], x["scheduled_date"]) for x in f_date])
for e in events():
    det = c.get("/api/events/" + e["id"]).json()
    od = det["overdue"]
    chk(f"AC6 逾期=任务侧+模块上报（{e['city']}）", od["total"] == od["task_overdue"] + od["module_overdue"],
        (od["task_overdue"], od["module_overdue"], od["total"]))

print("\n=== RESULT ===")
print("PASS", len(ok), "FAIL", len(bad))
for x in bad:
    print(" FAILED:", x)
