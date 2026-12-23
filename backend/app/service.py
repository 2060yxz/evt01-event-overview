"""领域逻辑：状态机、下一待办、逾期聚合、依赖闭包、首页汇总。

所有数字现算，不建冗余列 —— AC1 的「改一处、总表与甘特同步」与 AC6 的逾期口径
都靠这一条保证，而不是靠两处写回再对齐。
"""

from __future__ import annotations

from collections import deque
from datetime import datetime, timedelta, timezone
from uuid import UUID

from fastapi import HTTPException
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from .models import (
    CooperationStub,
    Event,
    EventOutbox,
    EventTransitionLog,
    ModuleBlocker,
    ModuleStatStub,
    Receipt,
    Task,
    TaskDependency,
)

TRANSITIONS: dict[str, set[str]] = {
    "draft": {"preparing"},
    "preparing": {"ongoing"},
    "ongoing": {"wrapping"},
    "wrapping": {"archived"},
    "archived": set(),
}

OPEN_TASK_STATUSES = ("todo", "doing", "blocked")
SUBSCRIBERS = ("EVT-02", "EVT-07", "EVT-09")  # 本单只发事件，订阅方用桩接收并落 receipt


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


# ---------- 下一待办（现算，不落列） ----------
def next_to_do(db: Session, event_id: UUID) -> Task | None:
    """未完成任务里 due_at 最早的一条；同日按 created_at 先创建者。"""
    stmt = (
        select(Task)
        .where(
            Task.event_id == event_id,
            Task.deleted_at.is_(None),
            Task.status.in_(OPEN_TASK_STATUSES),
            Task.due_at.is_not(None),
        )
        .order_by(Task.due_at.asc(), Task.created_at.asc())
        .limit(1)
    )
    return db.scalars(stmt).first()


# ---------- 逾期（任务侧 + 各模块上报，现算） ----------
def overdue_task_count(db: Session, event_id: UUID) -> int:
    stmt = select(func.count()).select_from(Task).where(
        Task.event_id == event_id,
        Task.deleted_at.is_(None),
        Task.status.in_(OPEN_TASK_STATUSES),
        Task.due_at.is_not(None),
        Task.due_at < now_utc(),
    )
    return int(db.scalar(stmt) or 0)


def module_overdue(db: Session, event_id: UUID) -> tuple[int, list[dict]]:
    rows = db.scalars(
        select(ModuleStatStub).where(ModuleStatStub.event_id == event_id).order_by(ModuleStatStub.module)
    ).all()
    total = 0
    detail: list[dict] = []
    for r in rows:
        if not r.connected:
            detail.append({"module": r.module, "name": r.name, "overdue": None, "connected": False})
            continue
        total += r.overdue
        detail.append({"module": r.module, "name": r.name, "overdue": r.overdue, "connected": True})
    return total, detail


def overdue_total(db: Session, event_id: UUID) -> dict:
    t = overdue_task_count(db, event_id)
    m, detail = module_overdue(db, event_id)
    return {"task_overdue": t, "module_overdue": m, "total": t + m, "breakdown": detail}


# ---------- 状态机 ----------
def change_status(db: Session, event: Event, to_status: str, reason: str | None, operator: str) -> Event:
    if event.cancel_reason:
        raise HTTPException(409, detail={"code": "event_cancelled_readonly", "message": "活动已取消，只读"})
    if event.status == "archived":
        raise HTTPException(409, detail={"code": "archived_is_terminal", "message": "已归档不可再流转"})
    allowed = TRANSITIONS.get(event.status, set())
    if to_status not in allowed:
        raise HTTPException(
            409,
            detail={"code": "illegal_transition", "from": event.status, "to": to_status,
                    "allowed": sorted(allowed)},
        )
    if to_status == "archived":
        blockers = list_archive_leftovers(db, event.id)
        if blockers:
            raise HTTPException(
                409,
                detail={"code": "archive_blocked",
                        "message": "有未处理遗留事项，须逐条关闭或转为带负责人与期限的跟踪任务",
                        "items": blockers},
            )

    from_status = event.status
    event.status = to_status
    db.add(EventTransitionLog(event_id=event.id, from_status=from_status, to_status=to_status,
                              reason=reason, operator=operator))
    if to_status == "archived":
        emit(db, event.id, "event.archived", {"event_id": str(event.id), "from": from_status})
    db.flush()
    return event


def cancel_event(db: Session, event: Event, reason: str | None, operator: str) -> Event:
    """取消活动：原因必填、发出取消事件；取消后活动只读（不可再流转、不可改任务）。"""
    if not reason or not reason.strip():
        raise HTTPException(422, detail={"code": "cancel_reason_required", "message": "取消活动必须填写原因"})
    if event.status == "archived":
        raise HTTPException(409, detail={"code": "archived_is_terminal"})
    from_status = event.status
    event.cancel_reason = reason.strip()
    db.add(EventTransitionLog(event_id=event.id, from_status=from_status, to_status="cancelled",
                              reason=reason.strip(), operator=operator))
    emit(db, event.id, "event.cancelled", {"event_id": str(event.id), "reason": reason.strip()})
    db.flush()
    return event


def emit(db: Session, event_id: UUID, event_type: str, payload: dict) -> EventOutbox:
    ob = EventOutbox(event_id=event_id, event_type=event_type, payload=payload)
    db.add(ob)
    db.flush()
    for sub in SUBSCRIBERS:
        db.add(Receipt(outbox_id=ob.id, subscriber=sub, payload={"event_type": event_type, **payload}))
    db.flush()
    return ob


def list_blockers(db: Session, event_id: UUID) -> list[dict]:
    """阻塞事项：状态为阻塞的任务 + 各模块上报的阻塞项（两条来源，各带来源字段）。"""
    rows = db.scalars(
        select(Task).where(
            Task.event_id == event_id,
            Task.deleted_at.is_(None),
            Task.status == "blocked",
            Task.is_follow_up.is_(False),
        ).order_by(Task.due_at.asc().nulls_last(), Task.created_at.asc())
    ).all()
    out: list[dict] = []
    for t in rows:
        out.append({
            "source": "task",
            "task_id": str(t.id),
            "title": t.title,
            "status": t.status,
            "due_at": t.due_at.isoformat() if t.due_at else None,
            "owner_id": t.owner_id,
            "updated_at": t.updated_at.isoformat(),
        })
    mb = db.scalars(
        select(ModuleBlocker)
        .where(ModuleBlocker.event_id == event_id, ModuleBlocker.resolved_at.is_(None))
        .order_by(ModuleBlocker.reported_at.asc())
    ).all()
    for b in mb:
        out.append({
            "source": "module",
            "blocker_id": str(b.id),
            "module": b.module,
            "title": b.title,
            "ref_id": b.ref_id,
            "detail": b.detail,
            "reported_at": b.reported_at.isoformat(),
        })
    return out


def list_archive_leftovers(db: Session, event_id: UUID) -> list[dict]:
    """归档闸门的遗留项口径：所有未完成任务（含待开始/进行中），与「阻塞事项」不是同一个口径。"""
    rows = db.scalars(
        select(Task).where(
            Task.event_id == event_id,
            Task.deleted_at.is_(None),
            Task.status.in_(OPEN_TASK_STATUSES),
            # 已转为跟进任务（带负责人与期限）的条目视为已处理，不再作为归档闸门的遗留项
            Task.is_follow_up.is_(False),
        ).order_by(Task.due_at.asc().nulls_last(), Task.created_at.asc())
    ).all()
    out = []
    for t in rows:
        out.append({
            "task_id": str(t.id),
            "title": t.title,
            "status": t.status,
            "due_at": t.due_at.isoformat() if t.due_at else None,
            "owner_id": t.owner_id,
            "kind": "blocked_task" if t.status == "blocked" else ("follow_up" if t.is_follow_up else "open_task"),
        })
    return out


# ---------- 依赖闭包（预览与落库共用同一个函数） ----------
def downstream_closure(db: Session, event_id: UUID, task_id: UUID, depth_limit: int = 50) -> list[dict]:
    edges = db.execute(
        select(TaskDependency.predecessor_id, TaskDependency.successor_id)
        .where(TaskDependency.event_id == event_id, TaskDependency.deleted_at.is_(None))
    ).all()
    adj: dict[UUID, list[UUID]] = {}
    for pred, succ in edges:
        adj.setdefault(pred, []).append(succ)

    seen: dict[UUID, int] = {}
    q: deque[tuple[UUID, int]] = deque([(task_id, 0)])
    while q:
        cur, depth = q.popleft()
        if depth >= depth_limit:
            continue
        for succ in adj.get(cur, []):
            nd = depth + 1
            if succ in seen and seen[succ] <= nd:
                continue
            seen[succ] = nd
            q.append((succ, nd))
    seen.pop(task_id, None)
    return [{"task_id": k, "depth": v} for k, v in sorted(seen.items(), key=lambda kv: kv[1])]


def _dur(task: Task, default_days: int = 1) -> timedelta:
    if task.start_at and task.due_at:
        d = task.due_at - task.start_at
        return d if d > timedelta(0) else timedelta(days=default_days)
    return timedelta(days=default_days)


def preview_reschedule(db: Session, task: Task, new_start: datetime) -> list[dict]:
    """不落库：按依赖闭包逐级推算受影响后置节点。"""
    closure = downstream_closure(db, task.event_id, task.id)
    lag_by_pair = {
        (p, s): lag
        for p, s, lag in db.execute(
            select(TaskDependency.predecessor_id, TaskDependency.successor_id, TaskDependency.lag_days)
            .where(TaskDependency.event_id == task.event_id, TaskDependency.deleted_at.is_(None))
        ).all()
    }
    tasks = {t.id: t for t in db.scalars(select(Task).where(Task.event_id == task.event_id)).all()}
    shifted: dict[UUID, datetime] = {task.id: new_start}
    out: list[dict] = []

    for item in closure:
        tid = item["task_id"]
        t = tasks.get(tid)
        if t is None:
            continue
        preds = [p for (p, s) in lag_by_pair if s == tid]
        base: datetime | None = None
        for p in preds:
            if p in shifted and p in tasks:
                lag = lag_by_pair[(p, tid)]
                cand = shifted[p] + _dur(tasks[p]) + timedelta(days=lag)
                base = cand if base is None else max(base, cand)
        new_s = base if base is not None else (t.start_at or new_start)
        shifted[tid] = new_s
        out.append({
            "task_id": str(tid),
            "title": t.title,
            "depth": item["depth"],
            "old_start": t.start_at.isoformat() if t.start_at else None,
            "old_end": t.due_at.isoformat() if t.due_at else None,
            "new_start": new_s.isoformat(),
            "new_end": (new_s + _dur(t)).isoformat(),
        })
    return out


def apply_reschedule(db: Session, task: Task, new_start: datetime, mode: str, operator: str) -> dict:
    old_start = task.start_at
    delta = (new_start - old_start) if old_start else timedelta(0)
    preview = preview_reschedule(db, task, new_start)

    task.start_at = new_start
    if task.due_at:
        task.due_at = task.due_at + delta
    db.flush()

    moved: list[dict] = []
    blocked: list[dict] = []
    if mode == "cascade":
        by_id = {t.id: t for t in db.scalars(select(Task).where(Task.event_id == task.event_id)).all()}
        for item in preview:
            t = by_id.get(UUID(item["task_id"]))
            if t is None:
                continue
            new_s = datetime.fromisoformat(item["new_start"])
            t.start_at = new_s
            t.due_at = new_s + _dur(t)
            moved.append({"task_id": str(t.id), "title": t.title,
                          "start_at": t.start_at.isoformat(), "due_at": t.due_at.isoformat()})
    else:  # only_current：后置不动；违反依赖的标记 blocked 并给出提示
        by_id = {t.id: t for t in db.scalars(select(Task).where(Task.event_id == task.event_id)).all()}
        for item in preview:
            t = by_id.get(UUID(item["task_id"]))
            if t is None:
                continue
            if t.start_at and datetime.fromisoformat(item["new_start"]) and t.start_at < datetime.fromisoformat(item["new_start"]):
                t.status = "blocked"
                blocked.append({"task_id": str(t.id), "title": t.title,
                                "reason": "前置已后移，后置起点早于前置结束"})

    emit(db, task.event_id, "task.rescheduled",
         {"event_id": str(task.event_id), "task_id": str(task.id), "mode": mode,
          "new_start": new_start.isoformat(), "operator": operator})
    db.flush()
    return {"mode": mode, "moved": moved, "blocked": blocked, "preview": preview,
            "task": {"id": str(task.id),
                     "start_at": task.start_at.isoformat() if task.start_at else None,
                     "due_at": task.due_at.isoformat() if task.due_at else None}}


# ---------- 首页汇总 ----------
# 角色只决定先后顺序；每个数字在任何角色下都在，且都能点开看组成明细。
BLOCK_KEYS = [
    "external_organizer", "receivable", "resources_negotiated",
    "registered_count", "day_schedule", "staff_gap", "deliverable",
]
ROLE_FIRST = {
    "协办": ["external_organizer", "receivable", "resources_negotiated"],
    "主办": ["registered_count", "day_schedule", "staff_gap", "deliverable"],
}
COMPUTED_KEYS = ["equity_pending", "overdue_total"]
BLOCK_NAMES = {
    "external_organizer": "外部主办方",
    "receivable": "我方待收",
    "resources_negotiated": "已谈资源",
    "registered_count": "报名人数",
    "day_schedule": "当日排期",
    "staff_gap": "到岗缺口",
    "deliverable": "我方待交付",
    "equity_pending": "待兑现权益",
    "overdue_total": "逾期合计",
}


def role_order(role: str) -> list[str]:
    first = ROLE_FIRST.get(role, [])
    return first + [k for k in BLOCK_KEYS if k not in first] + COMPUTED_KEYS


def overdue_items(db: Session, event: Event) -> dict:
    """逾期合计的组成：任务侧逐条 + 各模块上报数，两段分开列。"""
    now = now_utc()
    rows = db.scalars(
        select(Task).where(
            Task.event_id == event.id,
            Task.deleted_at.is_(None),
            Task.status.in_(OPEN_TASK_STATUSES),
            Task.due_at.is_not(None),
            Task.due_at < now,
        ).order_by(Task.due_at.asc())
    ).all()
    task_items = [{
        "label": t.title,
        "value": 1,
        "task_id": str(t.id),
        "due_at": t.due_at.isoformat() if t.due_at else None,
        "owner_id": t.owner_id,
    } for t in rows]
    m_total, m_detail = module_overdue(db, event.id)
    module_items = [{
        "label": f"{d['name']}（{d['module']}）",
        "value": d["overdue"],
        "module": d["module"],
        "connected": d["connected"],
    } for d in m_detail if (d["overdue"] or 0) > 0 or d["connected"] is False]
    return {
        "task_overdue": len(task_items),
        "module_overdue": m_total,
        "total": len(task_items) + m_total,
        "items": task_items + module_items,
    }


def build_summary(db: Session, event: Event) -> dict:
    stats = {
        s.module: s
        for s in db.scalars(select(ModuleStatStub).where(ModuleStatStub.event_id == event.id)).all()
    }
    coop = db.scalars(
        select(CooperationStub).where(CooperationStub.event_id == event.id).order_by(CooperationStub.created_at)
    ).all()

    order = role_order(event.our_role)
    blocks = []
    for key in order:
        if key == "overdue_total":
            ov = overdue_items(db, event)
            blocks.append({
                "key": key, "name": BLOCK_NAMES[key], "value": ov["total"],
                "breakdown": [{"label": "任务逾期", "value": ov["task_overdue"]},
                              {"label": "各模块上报", "value": ov["module_overdue"]}],
                "connected": True, "link": f"/api/events/{event.id}/summary/{key}",
            })
            continue
        s = stats.get(key)
        if s is None:
            blocks.append({"key": key, "name": BLOCK_NAMES[key], "value": None,
                           "breakdown": [], "connected": False, "link": f"/api/events/{event.id}/summary/{key}"})
            continue
        blocks.append({
            "key": key,
            "name": BLOCK_NAMES[key] if key in BLOCK_NAMES else s.name,
            "value": s.value,
            "breakdown": s.breakdown or [],
            "connected": s.connected,
            "link": f"/api/events/{event.id}/summary/{key}",
        })

    # 最近一次更新 = 各模块（含模块上报的阻塞项）里最新的一条
    marks = [s.updated_at for s in stats.values()]
    marks += [b.reported_at for b in db.scalars(
        select(ModuleBlocker).where(ModuleBlocker.event_id == event.id, ModuleBlocker.resolved_at.is_(None))
    ).all()]
    updated_at_max = (max(marks) if marks else event.updated_at).isoformat()

    return {
        "event_id": str(event.id),
        "our_role": event.our_role,
        "role_order": order,
        "status": event.status,
        "scheduled_date": event.scheduled_date.isoformat() if event.scheduled_date else None,
        "city": event.city,
        "timezone": event.timezone,
        "blocks": blocks,
        "cooperation": [
            {"counterparty": c.counterparty, "item": c.item, "status": c.status, "note": c.note} for c in coop
        ],
        "blockers": list_blockers(db, event.id),
        "blockers_scope": "状态为阻塞的任务 + 各模块上报的阻塞项；归档闸门另用 list_archive_leftovers 口径",
        "overdue": overdue_total(db, event.id),
        "next_step": event.next_step,
        "updated_at_max": updated_at_max,
    }


def block_detail(db: Session, event: Event, key: str) -> dict:
    if key == "overdue_total":
        ov = overdue_items(db, event)
        return {
            "key": key,
            "name": BLOCK_NAMES[key],
            "value": ov["total"],
            "breakdown": [{"label": "任务逾期", "value": ov["task_overdue"]},
                          {"label": "各模块上报", "value": ov["module_overdue"]}],
            "items": ov["items"],
            "sum_of_breakdown": ov["total"],
            "connected": True,
            "updated_at": event.updated_at.isoformat(),
        }
    s = db.scalars(
        select(ModuleStatStub).where(ModuleStatStub.event_id == event.id, ModuleStatStub.module == key)
    ).first()
    if s is None:
        raise HTTPException(404, detail={"code": "block_not_found", "key": key})
    return {
        "key": key,
        "name": BLOCK_NAMES.get(key, s.name),
        "value": s.value,
        "breakdown": s.breakdown or [],
        "items": s.breakdown or [],
        "sum_of_breakdown": sum(int(x.get("value", 0)) for x in (s.breakdown or [])),
        "connected": s.connected,
        "updated_at": s.updated_at.isoformat(),
    }


def reschedule_event(db: Session, event: Event, new_date, operator: str) -> dict:
    """改活动举办日期：只有真的变了才发事件（event.rescheduled）。"""
    old = event.scheduled_date
    if old == new_date:
        return {"changed": False, "scheduled_date": None if new_date is None else new_date.isoformat()}
    event.scheduled_date = new_date
    emit(db, event.id, "event.rescheduled", {
        "event_id": str(event.id),
        "old_scheduled_date": old.isoformat() if old else None,
        "scheduled_date": new_date.isoformat() if new_date else None,
        "operator": operator,
    })
    db.flush()
    return {"changed": True, "old_scheduled_date": old.isoformat() if old else None,
            "scheduled_date": None if new_date is None else new_date.isoformat()}
