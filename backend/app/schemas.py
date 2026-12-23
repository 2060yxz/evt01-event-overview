from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Role = Literal["主办", "协办"]
OrgRole = Literal["主办方", "协办方", "承办方", "支持单位", "其他"]
TaskStatus = Literal["todo", "doing", "blocked", "done", "cancelled"]


class EventCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    city: str = Field(min_length=1, max_length=80)
    our_role: Role
    owner_id: str = Field(min_length=1, max_length=64)
    scheduled_date: date | None = None  # 允许 null：日期待定
    timezone: str = "Asia/Shanghai"
    next_step: str | None = None


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    name: str
    city: str
    our_role: str
    owner_id: str
    scheduled_date: date | None
    status: str
    cancel_reason: str | None
    next_step: str | None
    timezone: str
    created_at: datetime
    updated_at: datetime


class EventStatusChange(BaseModel):
    to_status: Literal["draft", "preparing", "ongoing", "wrapping", "archived"]
    reason: str | None = None
    operator: str = "stub-user"


class TaskCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str = Field(min_length=1, max_length=200)
    event_id: UUID | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    owner_id: str | None = None
    cooperation_ref: str | None = Field(default=None, max_length=64)
    stage_ref: str | None = Field(default=None, max_length=64)
    material_ref: str | None = Field(default=None, max_length=64)
    is_follow_up: bool = False

    @model_validator(mode="after")
    def _follow_up_needs_owner_and_due(self):
        if self.is_follow_up:
            if not self.owner_id:
                raise ValueError("跟踪任务必须有负责人 owner_id")
            if not self.due_at:
                raise ValueError("跟踪任务必须有期限 due_at")
        return self


class TaskPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    title: str | None = None
    status: Literal["todo", "doing", "blocked", "done", "cancelled"] | None = None
    start_at: datetime | None = None
    due_at: datetime | None = None
    owner_id: str | None = None
    cooperation_ref: str | None = Field(default=None, max_length=64)
    stage_ref: str | None = Field(default=None, max_length=64)
    material_ref: str | None = Field(default=None, max_length=64)
    is_follow_up: bool | None = None


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    event_id: UUID
    title: str
    status: str
    start_at: datetime | None
    due_at: datetime | None
    owner_id: str | None
    is_follow_up: bool
    updated_at: datetime


class DependencyCreate(BaseModel):
    predecessor_id: UUID
    successor_id: UUID
    lag_days: int = 0


class ReschedulePreview(BaseModel):
    new_start: datetime


class RescheduleApply(BaseModel):
    new_start: datetime
    mode: Literal["cascade", "only_current"]
    operator: str = "stub-user"


class Statement(BaseModel):
    ok: bool = True
    detail: Any = None


class EventPatch(BaseModel):
    """改活动本身。字段给 null 表示清空（scheduled_date=null 即改回「日期待定」）。"""

    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    city: str | None = Field(default=None, min_length=1, max_length=80)
    our_role: Role | None = None
    owner_id: str | None = Field(default=None, min_length=1, max_length=64)
    scheduled_date: date | None = None
    timezone: str | None = None
    next_step: str | None = None
    operator: str = "stub-user"


class EventOrgCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str = Field(min_length=1, max_length=200)
    org_role: OrgRole = "协办方"
    contact: str | None = Field(default=None, max_length=120)
    note: str | None = None


class EventOrgPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str | None = Field(default=None, min_length=1, max_length=200)
    org_role: OrgRole | None = None
    contact: str | None = Field(default=None, max_length=120)
    note: str | None = None


class EventLinkCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str = Field(min_length=1, max_length=32, description="原飞书表格 / 策划案 / 其他")
    title: str = Field(min_length=1, max_length=200)
    url: str = Field(min_length=1, max_length=2000)


class EventLinkPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    kind: str | None = Field(default=None, min_length=1, max_length=32)
    title: str | None = Field(default=None, min_length=1, max_length=200)
    url: str | None = Field(default=None, min_length=1, max_length=2000)


class ModuleFlagPatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    competition_page: bool | None = None
    promo_calendar: bool | None = None
    operator: str = "stub-user"


class ModuleBlockerCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")
    module: str = Field(min_length=1, max_length=64)
    title: str = Field(min_length=1, max_length=200)
    ref_id: str | None = Field(default=None, max_length=64)
    detail: str | None = None


class TaskReadV2(TaskRead):
    cooperation_ref: str | None = None
    stage_ref: str | None = None
    material_ref: str | None = None
    status_label: str | None = None
