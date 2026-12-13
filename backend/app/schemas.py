from datetime import date, datetime
from typing import Any, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

Role = Literal["主办", "协办"]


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
