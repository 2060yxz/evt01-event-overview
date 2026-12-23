from datetime import date, datetime
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from . import service
from .db import get_db
from .models import (
    TASK_STATUS_LABELS,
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
from .schemas import (
    DependencyCreate,
    EventCreate,
    EventLinkCreate,
    EventLinkPatch,
    EventOrgCreate,
    EventOrgPatch,
    EventPatch,
    EventRead,
    EventStatusChange,
    ModuleBlockerCreate,
    ModuleFlagPatch,
    RescheduleApply,
    ReschedulePreview,
    TaskCreate,
    TaskPatch,
    TaskRead,
)

router = APIRouter(prefix="/api")


def _event_or_404(db: Session, event_id: UUID) -> Event:
    ev = db.get(Event, event_id)
    if ev is None or ev.deleted_at is not None:
        raise HTTPException(404, detail={"code": "event_not_found", "event_id": str(event_id)})
    return ev


def _task_or_404(db: Session, task_id: UUID) -> Task:
    t = db.get(Task, task_id)
    if t is None or t.deleted_at is not None:
        raise HTTPException(404, detail={"code": "task_not_found", "task_id": str(task_id)})
    return t


def _writable(ev: Event) -> None:
    if ev.cancel_reason:
        raise HTTPException(409, detail={"code": "event_cancelled_readonly", "message": "活动已取消，只读"})


# ---------- 活动 ----------
@router.post("/events", response_model=EventRead, status_code=201)
def create_event(payload: EventCreate, db: Session = Depends(get_db)):
    ev = Event(**payload.model_dump(), created_by="stub-user")
    db.add(ev)
    db.flush()
    db.add(EventModuleFlag(event_id=ev.id, competition_page=False, promo_calendar=False))
    db.commit()
    db.refresh(ev)
    return ev


@router.get("/events")
def list_events(
    db: Session = Depends(get_db),
    city: str | None = None,
    our_role: str | None = None,
    owner_id: str | None = None,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    include_undated: bool = Query(default=True, description="为 false 时排除日期待定活动"),
):
    """总表：筛选全部在后端 SQL 层生效；下一待办与逾期现算。

    日期待定（scheduled_date is null）的活动在给定时间区间时被排除，
    除非 include_undated=true（前端「不限时间」视图用）。
    """
    stmt = select(Event).where(Event.deleted_at.is_(None))
    if city:
        stmt = stmt.where(Event.city == city)
    if our_role:
        stmt = stmt.where(Event.our_role == our_role)
    if owner_id:
        stmt = stmt.where(Event.owner_id == owner_id)
    if status:
        stmt = stmt.where(Event.status == status)
    if date_from:
        stmt = stmt.where(Event.scheduled_date.is_not(None), Event.scheduled_date >= date_from)
    if date_to:
        stmt = stmt.where(Event.scheduled_date.is_not(None), Event.scheduled_date <= date_to)
    if (date_from or date_to) and include_undated is False:
        stmt = stmt.where(Event.scheduled_date.is_not(None))
    stmt = stmt.order_by(Event.scheduled_date.asc().nulls_last(), Event.created_at.asc())

    rows = db.scalars(stmt).all()
    out = []
    for ev in rows:
        ntd = service.next_to_do(db, ev.id)
        out.append({
            "id": str(ev.id),
            "name": ev.name,
            "city": ev.city,
            "our_role": ev.our_role,
            "owner_id": ev.owner_id,
            "scheduled_date": ev.scheduled_date.isoformat() if ev.scheduled_date else None,
            "date_tbd": ev.scheduled_date is None,
            "status": ev.status,
            "cancelled": bool(ev.cancel_reason),
            "next_to_do": None if ntd is None else {
                "task_id": str(ntd.id), "title": ntd.title,
                "due_at": ntd.due_at.isoformat() if ntd.due_at else None,
            },
            "overdue": service.overdue_total(db, ev.id),
            "next_step": ev.next_step,
        })
    return {"count": len(out), "items": out}


@router.get("/events/{event_id}")
def get_event(event_id: UUID, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    ntd = service.next_to_do(db, ev.id)
    flags = db.scalars(
        select(EventModuleFlag).where(EventModuleFlag.event_id == ev.id, EventModuleFlag.deleted_at.is_(None))
    ).first()
    return {
        "event": EventRead.model_validate(ev).model_dump(mode="json"),
        "next_to_do": None if ntd is None else {
            "task_id": str(ntd.id), "title": ntd.title,
            "due_at": ntd.due_at.isoformat() if ntd.due_at else None,
        },
        "overdue": service.overdue_total(db, ev.id),
        "links": _link_payloads(db, ev.id),
        "orgs": _org_payloads(db, ev.id),
        "module_flags": _flags_payload(flags),
    }


@router.post("/events/{event_id}/status")
def set_status(event_id: UUID, payload: EventStatusChange, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    ev = service.change_status(db, ev, payload.to_status, payload.reason, payload.operator)
    db.commit()
    return {"id": str(ev.id), "status": ev.status}


@router.post("/events/{event_id}/cancel")
def cancel(event_id: UUID, payload: dict, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    ev = service.cancel_event(db, ev, payload.get("reason"), payload.get("operator", "stub-user"))
    db.commit()
    return {"id": str(ev.id), "status": ev.status, "cancel_reason": ev.cancel_reason}


@router.get("/events/{event_id}/blockers")
def blockers(event_id: UUID, db: Session = Depends(get_db)):
    """阻塞事项与归档遗留是两个口径，分两个键返回。"""
    _event_or_404(db, event_id)
    items = service.list_blockers(db, event_id)
    leftovers = service.list_archive_leftovers(db, event_id)
    return {
        "count": len(items),
        "items": items,
        # 状态为阻塞的任务 + 各模块上报的阻塞项
        "scope": "blocked_tasks_and_module_blockers",
        "archive_leftovers": {"count": len(leftovers), "items": leftovers},
    }


@router.get("/events/{event_id}/events")
def outbox(event_id: UUID, db: Session = Depends(get_db)):
    _event_or_404(db, event_id)
    rows = db.scalars(
        select(EventOutbox).where(EventOutbox.event_id == event_id).order_by(EventOutbox.created_at)
    ).all()
    return {"count": len(rows), "items": [
        {"id": str(r.id), "type": r.event_type, "payload": r.payload,
         "created_at": r.created_at.isoformat()} for r in rows
    ]}


@router.get("/events/{event_id}/receipts")
def receipts(event_id: UUID, db: Session = Depends(get_db)):
    _event_or_404(db, event_id)
    rows = db.execute(
        select(Receipt, EventOutbox.event_type)
        .join(EventOutbox, Receipt.outbox_id == EventOutbox.id)
        .where(EventOutbox.event_id == event_id)
        .order_by(Receipt.received_at)
    ).all()
    return {"count": len(rows), "items": [
        {"subscriber": rec.subscriber, "event_type": etype, "payload": rec.payload,
         "received_at": rec.received_at.isoformat()} for rec, etype in rows
    ]}


@router.get("/events/{event_id}/transition-log")
def transition_log(event_id: UUID, db: Session = Depends(get_db)):
    _event_or_404(db, event_id)
    rows = db.scalars(
        select(EventTransitionLog).where(EventTransitionLog.event_id == event_id)
        .order_by(EventTransitionLog.created_at)
    ).all()
    return {"count": len(rows), "items": [
        {"from": r.from_status, "to": r.to_status, "reason": r.reason,
         "operator": r.operator, "created_at": r.created_at.isoformat()} for r in rows
    ]}


def _link_payloads(db: Session, event_id) -> list[dict]:
    rows = db.scalars(
        select(EventLink).where(EventLink.event_id == event_id, EventLink.deleted_at.is_(None))
        .order_by(EventLink.created_at)
    ).all()
    return [{"id": str(l.id), "kind": l.kind, "title": l.title, "url": l.url,
             "updated_at": l.updated_at.isoformat()} for l in rows]


def _org_payloads(db: Session, event_id) -> list[dict]:
    rows = db.scalars(
        select(EventOrg).where(EventOrg.event_id == event_id, EventOrg.deleted_at.is_(None))
        .order_by(EventOrg.created_at)
    ).all()
    return [{"id": str(o.id), "name": o.name, "org_role": o.org_role, "contact": o.contact,
             "note": o.note, "updated_at": o.updated_at.isoformat()} for o in rows]


def _flags_payload(flag: EventModuleFlag | None) -> dict:
    return {
        "competition_page": bool(flag.competition_page) if flag is not None else False,
        "promo_calendar": bool(flag.promo_calendar) if flag is not None else False,
        "updated_at": flag.updated_at.isoformat() if flag is not None else None,
        "read_by": ["EVT-08", "EVT-07"],
    }


def _flag_row(db: Session, event_id) -> EventModuleFlag:
    flag = db.scalars(
        select(EventModuleFlag).where(EventModuleFlag.event_id == event_id, EventModuleFlag.deleted_at.is_(None))
    ).first()
    if flag is None:
        flag = EventModuleFlag(event_id=event_id, competition_page=False, promo_calendar=False)
        db.add(flag)
        db.flush()
    return flag


@router.patch("/events/{event_id}")
def patch_event(event_id: UUID, payload: EventPatch, db: Session = Depends(get_db)):
    """改活动本身：举办日期、名称、我方角色、负责人、下一步。

    举办日期变化会发 event.rescheduled（供 EVT-02、EVT-07、EVT-09 订阅）；
    任务改期发的是 task.rescheduled，两者不是同一个事件。
    """
    ev = _event_or_404(db, event_id)
    _writable(ev)
    data = payload.model_dump(exclude_unset=True, exclude={"operator"})
    rescheduled = None
    if "scheduled_date" in data:
        rescheduled = service.reschedule_event(db, ev, data.pop("scheduled_date"), payload.operator)
    for field, value in data.items():
        if value is not None:
            setattr(ev, field, value)
    db.commit()
    db.refresh(ev)
    return {
        "id": str(ev.id),
        "event": EventRead.model_validate(ev).model_dump(mode="json"),
        "rescheduled": rescheduled,
        "module_flags": _flags_payload(_flag_row(db, ev.id)),
    }


@router.get("/events/{event_id}/orgs")
def list_orgs(event_id: UUID, db: Session = Depends(get_db)):
    _event_or_404(db, event_id)
    items = _org_payloads(db, event_id)
    return {"count": len(items), "items": items}


@router.post("/events/{event_id}/orgs", status_code=201)
def create_org(event_id: UUID, payload: EventOrgCreate, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    dup = db.scalars(
        select(EventOrg).where(
            EventOrg.event_id == event_id, EventOrg.name == payload.name,
            EventOrg.org_role == payload.org_role, EventOrg.deleted_at.is_(None),
        )
    ).first()
    if dup is not None:
        raise HTTPException(409, detail={"code": "org_exists", "org_id": str(dup.id)})
    org = EventOrg(event_id=event_id, created_by="stub-user", **payload.model_dump())
    db.add(org)
    db.commit()
    db.refresh(org)
    return {"id": str(org.id), "org": _org_payloads(db, event_id)[-1], "event_id": str(event_id)}


@router.patch("/events/{event_id}/orgs/{org_id}")
def patch_org(event_id: UUID, org_id: UUID, payload: EventOrgPatch, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    org = db.get(EventOrg, org_id)
    if org is None or org.deleted_at is not None or org.event_id != event_id:
        raise HTTPException(404, detail={"code": "org_not_found", "org_id": str(org_id)})
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(org, field, value)
    db.commit()
    return {"id": str(org.id), "orgs": _org_payloads(db, event_id)}


@router.delete("/events/{event_id}/orgs/{org_id}")
def delete_org(event_id: UUID, org_id: UUID, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    org = db.get(EventOrg, org_id)
    if org is None or org.deleted_at is not None or org.event_id != event_id:
        raise HTTPException(404, detail={"code": "org_not_found", "org_id": str(org_id)})
    org.deleted_at = service.now_utc()
    db.commit()
    return {"deleted": str(org_id), "orgs": _org_payloads(db, event_id)}


@router.get("/events/{event_id}/links")
def list_links(event_id: UUID, db: Session = Depends(get_db)):
    _event_or_404(db, event_id)
    items = _link_payloads(db, event_id)
    return {"count": len(items), "items": items}


@router.post("/events/{event_id}/links", status_code=201)
def create_link(event_id: UUID, payload: EventLinkCreate, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    link = EventLink(event_id=event_id, created_by="stub-user", **payload.model_dump())
    db.add(link)
    db.commit()
    db.refresh(link)
    return {"id": str(link.id), "link": {"id": str(link.id), **payload.model_dump()}, "event_id": str(event_id)}


@router.patch("/events/{event_id}/links/{link_id}")
def patch_link(event_id: UUID, link_id: UUID, payload: EventLinkPatch, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    link = db.get(EventLink, link_id)
    if link is None or link.deleted_at is not None or link.event_id != event_id:
        raise HTTPException(404, detail={"code": "link_not_found", "link_id": str(link_id)})
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(link, field, value)
    db.commit()
    return {"id": str(link.id), "links": _link_payloads(db, event_id)}


@router.delete("/events/{event_id}/links/{link_id}")
def delete_link(event_id: UUID, link_id: UUID, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    link = db.get(EventLink, link_id)
    if link is None or link.deleted_at is not None or link.event_id != event_id:
        raise HTTPException(404, detail={"code": "link_not_found", "link_id": str(link_id)})
    link.deleted_at = service.now_utc()
    db.commit()
    return {"deleted": str(link_id), "links": _link_payloads(db, event_id)}


@router.get("/events/{event_id}/module-flags")
def get_module_flags(event_id: UUID, db: Session = Depends(get_db)):
    _event_or_404(db, event_id)
    return _flags_payload(_flag_row(db, event_id))


@router.patch("/events/{event_id}/module-flags")
def patch_module_flags(event_id: UUID, payload: ModuleFlagPatch, db: Session = Depends(get_db)):
    """两个功能开关：赛事页（EVT-08 读）、宣发日历（EVT-07 读）。"""
    ev = _event_or_404(db, event_id)
    _writable(ev)
    flag = _flag_row(db, event_id)
    for field, value in payload.model_dump(exclude_unset=True, exclude={"operator"}).items():
        setattr(flag, field, value)
    flag.updated_at = service.now_utc()
    db.commit()
    db.refresh(flag)
    return _flags_payload(flag)


@router.post("/events/{event_id}/module-blockers", status_code=201)
def create_module_blocker(event_id: UUID, payload: ModuleBlockerCreate, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    row = ModuleBlocker(event_id=event_id, created_by="stub-user", **payload.model_dump())
    db.add(row)
    db.commit()
    db.refresh(row)
    return {"id": str(row.id), "module": row.module, "title": row.title,
            "reported_at": row.reported_at.isoformat()}


@router.patch("/events/{event_id}/module-blockers/{blocker_id}")
def resolve_module_blocker(event_id: UUID, blocker_id: UUID, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    row = db.get(ModuleBlocker, blocker_id)
    if row is None or row.event_id != event_id:
        raise HTTPException(404, detail={"code": "blocker_not_found", "blocker_id": str(blocker_id)})
    row.resolved_at = service.now_utc()
    db.commit()
    return {"resolved": str(blocker_id), "blockers": service.list_blockers(db, event_id)}


# ---------- 任务 ----------
def _task_payload(t: Task) -> dict:
    return {
        "id": str(t.id), "event_id": str(t.event_id), "title": t.title, "status": t.status,
        "start_at": t.start_at.isoformat() if t.start_at else None,
        "due_at": t.due_at.isoformat() if t.due_at else None,
        "owner_id": t.owner_id, "is_follow_up": t.is_follow_up,
        "cooperation_ref": t.cooperation_ref, "stage_ref": t.stage_ref, "material_ref": t.material_ref,
        "status_label": TASK_STATUS_LABELS.get(t.status, t.status),
        "updated_at": t.updated_at.isoformat(),
    }


@router.post("/events/{event_id}/tasks", status_code=201)
def create_task(event_id: UUID, payload: TaskCreate, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    _writable(ev)
    data = payload.model_dump(exclude={"event_id"})
    t = Task(event_id=event_id, created_by="stub-user", **data)
    db.add(t)
    db.flush()
    if payload.is_follow_up:
        # 转为跟踪任务同样发事件，供 EVT-02 承接
        service.emit(db, event_id, "task.follow_up_created",
                     {"event_id": str(event_id), "task_id": str(t.id), "owner_id": t.owner_id})
    db.commit()
    db.refresh(t)
    return _task_payload(t)


@router.post("/tasks", status_code=201)
def create_task_flat(payload: TaskCreate, db: Session = Depends(get_db)):
    if payload.event_id is None:
        raise HTTPException(422, detail={"code": "event_id_required"})
    return create_task(payload.event_id, payload, db)


@router.get("/tasks")
def list_tasks(
    db: Session = Depends(get_db),
    event_id: UUID | None = None,
    date_from: datetime | None = None,
    date_to: datetime | None = None,
):
    """表格视图与甘特图共用此端点，返回同一批记录（同一 id、同一 updated_at）。"""
    stmt = select(Task).where(Task.deleted_at.is_(None))
    if event_id:
        stmt = stmt.where(Task.event_id == event_id)
    if date_from:
        stmt = stmt.where(Task.due_at.is_not(None), Task.due_at >= date_from)
    if date_to:
        stmt = stmt.where(Task.start_at.is_not(None), Task.start_at <= date_to)
    rows = db.scalars(stmt.order_by(Task.start_at.asc().nulls_last(), Task.created_at.asc())).all()
    return {"count": len(rows), "items": [_task_payload(t) for t in rows]}


@router.get("/events/{event_id}/gantt")
def gantt(event_id: UUID, db: Session = Depends(get_db)):
    _event_or_404(db, event_id)
    tasks = db.scalars(select(Task).where(Task.event_id == event_id, Task.deleted_at.is_(None))).all()
    deps = db.scalars(
        select(TaskDependency).where(TaskDependency.event_id == event_id, TaskDependency.deleted_at.is_(None))
    ).all()
    return {
        "event_id": str(event_id),
        "tasks": [_task_payload(t) for t in tasks],
        "dependencies": [
            {"predecessor_id": str(d.predecessor_id), "successor_id": str(d.successor_id), "lag_days": d.lag_days}
            for d in deps
        ],
    }


@router.patch("/tasks/{task_id}")
def patch_task(task_id: UUID, payload: TaskPatch, db: Session = Depends(get_db)):
    t = _task_or_404(db, task_id)
    ev = _event_or_404(db, t.event_id)
    _writable(ev)
    for field, value in payload.model_dump(exclude_unset=True).items():
        setattr(t, field, value)
    db.commit()
    db.refresh(t)
    return _task_payload(t)


@router.post("/events/{event_id}/dependencies", status_code=201)
def create_dependency(event_id: UUID, payload: DependencyCreate, db: Session = Depends(get_db)):
    _event_or_404(db, event_id)
    if payload.predecessor_id == payload.successor_id:
        raise HTTPException(422, detail={"code": "self_dependency"})
    # 环检测：新增边后若 successor 可到达 predecessor 则成环
    existing = db.execute(
        select(TaskDependency.predecessor_id, TaskDependency.successor_id)
        .where(TaskDependency.event_id == event_id, TaskDependency.deleted_at.is_(None))
    ).all()
    adj: dict[UUID, list[UUID]] = {}
    for p, s in existing:
        adj.setdefault(p, []).append(s)
    stack, seen = [payload.successor_id], set()
    while stack:
        cur = stack.pop()
        if cur == payload.predecessor_id:
            raise HTTPException(409, detail={"code": "dependency_cycle",
                                             "path": [str(payload.predecessor_id), str(payload.successor_id)]})
        if cur in seen:
            continue
        seen.add(cur)
        stack.extend(adj.get(cur, []))

    d = TaskDependency(event_id=event_id, **payload.model_dump(), created_by="stub-user")
    db.add(d)
    db.commit()
    return {"id": str(d.id)}


@router.post("/tasks/{task_id}/reschedule-preview")
def reschedule_preview(task_id: UUID, payload: ReschedulePreview, db: Session = Depends(get_db)):
    """只读预演：不落库，返回受影响后置节点。"""
    t = _task_or_404(db, task_id)
    _event_or_404(db, t.event_id)
    items = service.preview_reschedule(db, t, payload.new_start)
    return {"task_id": str(t.id), "new_start": payload.new_start.isoformat(),
            "affected_count": len(items), "affected": items}


@router.post("/tasks/{task_id}/reschedule")
def reschedule(task_id: UUID, payload: RescheduleApply, db: Session = Depends(get_db)):
    t = _task_or_404(db, task_id)
    ev = _event_or_404(db, t.event_id)
    _writable(ev)
    result = service.apply_reschedule(db, t, payload.new_start, payload.mode, payload.operator)
    db.commit()
    return result


# ---------- 首页汇总与下钻 ----------
@router.get("/events/{event_id}/summary")
def summary(event_id: UUID, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    return service.build_summary(db, ev)


@router.get("/events/{event_id}/summary/{key}")
def summary_block(event_id: UUID, key: str, db: Session = Depends(get_db)):
    ev = _event_or_404(db, event_id)
    return service.block_detail(db, ev, key)


# ---------- 演示用桩数据（仅 seed 与本单测试使用） ----------
@router.post("/_seed/summary-stub")
def seed_summary_stub(payload: dict, db: Session = Depends(get_db)):
    ev = _event_or_404(db, UUID(payload["event_id"]))
    row = ModuleStatStub(
        event_id=ev.id,
        module=payload["module"],
        name=payload.get("name", payload["module"]),
        value=int(payload.get("value", 0)),
        overdue=int(payload.get("overdue", 0)),
        blocked=int(payload.get("blocked", 0)),
        breakdown=payload.get("breakdown", []),
        connected=bool(payload.get("connected", True)),
    )
    db.add(row)
    db.commit()
    return {"id": str(row.id)}


# ---------- 演示数据重置（仅本单 e2e 与手工演示使用，不做业务逻辑） ----------
@router.post("/_seed/reset")
def seed_reset(db: Session = Depends(get_db)):
    from .seed import seed_all

    events = seed_all(db)
    return {"events": {k: str(v.id) for k, v in events.items()}}
