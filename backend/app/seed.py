"""演示种子数据：四场活动（含一场日期待定）+ 任务与依赖 + 合作桩 + 模块上报桩。

日期固定，便于自动化用例逐字段对比；全部虚构，不含真实机构或个人信息。
"""

from datetime import date, datetime, timezone
from uuid import uuid4

from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from .models import (
    CooperationStub,
    Event,
    EventLink,
    EventModuleFlag,
    EventOrg,
    EventOutbox,
    EventTransitionLog,
    ModuleBlocker,
    ModuleStatStub,
    Receipt,
    Task,
    TaskDependency,
)

UTC = timezone.utc


def dt(day: int, hour: int = 9) -> datetime:
    return datetime(2026, 12, day, hour, 0, 0, tzinfo=UTC)


EVENTS = [
    # key, 名称, 城市, 角色, 负责人, 举办日, 状态
    ("A", "城市马拉松·赛事总览", "北京", "主办", "u-wang", date(2027, 1, 12), "preparing"),
    ("B", "春季发布会·协办", "上海", "协办", "u-li", date(2027, 2, 8), "ongoing"),
    ("C", "行业峰会·总览", "广州", "主办", "u-wang", date(2027, 3, 20), "preparing"),
    ("D", "校园开放日·待定", "深圳", "主办", "u-zhao", None, "draft"),
]

TASKS = {
    "A": [
        ("T1 场地签约", "done", dt(14), dt(15), None),
        ("T2 物料设计", "doing", dt(16), dt(18), ["T1"]),
        ("T3 物料到货验收", "todo", dt(19), dt(22), ["T2"]),
        ("T4 供应商比价", "todo", dt(19), dt(20), ["T2"]),
    ],
    "B": [
        ("T1 对接组委会", "done", dt(15), dt(16), None),
        ("T2 展位搭建", "doing", dt(17), dt(19), ["T1"]),
        ("T3 嘉宾接待", "todo", dt(26), dt(28), ["T2"]),
    ],
    "C": [
        ("T1 会务供应商确认", "todo", dt(18), dt(20), None),
        ("T2 议程终稿", "todo", dt(22), dt(24), ["T1"]),
        ("T3 场地复勘", "todo", dt(16), dt(17), None),
    ],
    "D": [
        ("T1 场地候选清单", "todo", dt(20), dt(21), None),
        ("T2 预算初稿", "todo", dt(24), dt(26), None),
    ],
}

STATS = {
    "A": [
        ("registered_count", "报名人数", 320, 0, 0, [{"name": "线上报名", "value": 240}, {"name": "渠道报名", "value": 80}]),
        ("day_schedule", "当日排期", 8, 1, 0, [{"name": "上午", "value": 3}, {"name": "下午", "value": 3}, {"name": "晚间", "value": 2}]),
        ("staff_gap", "到岗缺口", 5, 0, 0, [{"name": "检票", "value": 3}, {"name": "引导", "value": 2}]),
        ("deliverable", "我方待交付", 3, 0, 0, [{"name": "物料", "value": 2}, {"name": "人员", "value": 1}]),
        ("receivable", "我方待收", 85000, 0, 0, [{"name": "主赞助", "value": 70000}, {"name": "报名费", "value": 15000}]),
        ("equity_pending", "待兑现权益", 4, 0, 0, [{"name": "直播位", "value": 1}, {"name": "展位", "value": 2}, {"name": "嘉宾席位", "value": 1}]),
    ],
    "B": [
        ("external_organizer", "外部主办方", 2, 1, 0, [{"name": "组委会", "value": 1}, {"name": "场馆方", "value": 1}]),
        ("receivable", "我方待收", 120000, 0, 0, [{"name": "赞助款", "value": 100000}, {"name": "服务费", "value": 20000}]),
        ("resources_negotiated", "已谈资源", 3, 0, 0, [{"name": "场地", "value": 1}, {"name": "直播", "value": 1}, {"name": "餐饮", "value": 1}]),
        ("deliverable", "我方待交付", 2, 0, 0, [{"name": "展位搭建", "value": 1}, {"name": "接待名单", "value": 1}]),
        ("equity_pending", "待兑现权益", 2, 0, 0, [{"name": "联合logo位", "value": 1}, {"name": "资料入袋", "value": 1}]),
    ],
    "C": [
        ("registered_count", "报名人数", 180, 0, 0, [{"name": "线上报名", "value": 150}, {"name": "渠道报名", "value": 30}]),
        ("day_schedule", "当日排期", 6, 0, 0, [{"name": "上午", "value": 2}, {"name": "下午", "value": 4}]),
        ("staff_gap", "到岗缺口", 4, 0, 0, [{"name": "签到", "value": 2}, {"name": "引导", "value": 2}]),
        ("deliverable", "我方待交付", 2, 0, 0, [{"name": "会务手册", "value": 1}, {"name": "签到系统", "value": 1}]),
    ],
    "D": [
        ("registered_count", "报名人数", None, 0, 0, []),
    ],
}

COOP = {
    "D": [
        ("深大团委", "场地共办", "已确认", "3 月起可进校"),
        ("学生会", "志愿者 20 人", "进行中", "负责人待补"),
        ("校友会", "宣传位", "已完成", None),
    ],
    "B": [
        ("组委会", "展位 2 个", "已确认", None),
    ],
}


def reset(db: Session) -> None:
    for model in (Receipt, EventOutbox, EventTransitionLog, TaskDependency, Task,
                  ModuleStatStub, CooperationStub, EventLink, EventOrg, ModuleBlocker,
                  EventModuleFlag, Event):
        db.execute(delete(model))
    db.commit()


def seed_all(db: Session) -> dict[str, Event]:
    reset(db)
    events: dict[str, Event] = {}
    for key, name, city, role, owner, sched, status in EVENTS:
        ev = Event(
            id=uuid4(), name=name, city=city, our_role=role, owner_id=owner,
            scheduled_date=sched, status=status, created_by="seed",
            next_step=None if key == "D" else "确认物料到货时间",
        )
        db.add(ev)
        db.add(EventModuleFlag(event_id=ev.id, competition_page=key in ("A", "C"), promo_calendar=key == "B"))
        events[key] = ev
    db.flush()

    for key, items in TASKS.items():
        ev = events[key]
        created: dict[str, Task] = {}
        for title, status, start, due, _deps in items:
            t = Task(event_id=ev.id, title=title, status=status, start_at=start, due_at=due,
                     owner_id=ev.owner_id, created_by="seed")
            db.add(t)
            db.flush()
            created[title.split()[0]] = t
        for title, _status, _start, _due, deps in items:
            for dep in (deps or []):
                db.add(TaskDependency(event_id=ev.id,
                                      predecessor_id=created[dep].id,
                                      successor_id=created[title.split()[0]].id,
                                      lag_days=0, created_by="seed"))

    for key, rows in STATS.items():
        ev = events[key]
        for module, name, value, overdue, blocked, breakdown in rows:
            db.add(ModuleStatStub(event_id=ev.id, module=module, name=name, value=value or 0,
                                  overdue=overdue, blocked=blocked, breakdown=breakdown,
                                  connected=value is not None))

    for key, rows in COOP.items():
        ev = events[key]
        for counterparty, item, status, note in rows:
            db.add(CooperationStub(event_id=ev.id, counterparty=counterparty, item=item,
                                   status=status, note=note))

    orgs = {
        "A": [("北京市田径协会", "主办方", "王工", None),
              ("城市体育发展中心", "承办方", "李主任", "场地与安保由其统一协调"),
              ("志愿者联合会", "支持单位", None, "提供 20 名志愿者")],
        "B": [("行业组委会", "主办方", "赵老师", None),
              ("我方", "协办方", "李负责人", "展位 2 个")],
        "C": [("广告主协会", "主办方", None, None)],
        "D": [("深大团委", "协办方", None, "场地待批")],
    }
    for key, rows in orgs.items():
        for name, role, contact, note in rows:
            db.add(EventOrg(event_id=events[key].id, name=name, org_role=role,
                            contact=contact, note=note, created_by="seed"))

    # 各模块上报的阻塞项（模块自己报明细，本单只汇总）
    db.add(ModuleBlocker(event_id=events["A"].id, module="EVT-04", title="安保方案未批",
                         ref_id="SEC-2027-01", detail="公安审批未回，影响入场通道排布",
                         created_by="seed"))
    db.add(ModuleBlocker(event_id=events["A"].id, module="EVT-06", title="主视觉第二稿待客户确认",
                         ref_id="VI-02", detail=None, created_by="seed"))
    db.add(ModuleBlocker(event_id=events["B"].id, module="EVT-07", title="宣发日历未回填",
                         ref_id="PRO-01", detail="待主办方确认档期", created_by="seed"))

    db.add(EventLink(event_id=events["B"].id, kind="原飞书表格", title="发布会进度表",
                     url="https://example.com/sheet/b", created_by="seed"))
    db.add(EventLink(event_id=events["A"].id, kind="策划案", title="赛事总体策划案 v3",
                     url="https://example.com/doc/a-plan", created_by="seed"))
    db.commit()
    return events


def main() -> None:
    from .db import SessionLocal

    with SessionLocal() as db:
        ev = seed_all(db)
        for key, e in ev.items():
            print(f"seeded {key}: {e.name} / {e.city} / {e.our_role} / {e.scheduled_date}")
        print("tasks:", db.scalar(select(__import__("sqlalchemy").func.count()).select_from(Task)))


if __name__ == "__main__":
    main()
