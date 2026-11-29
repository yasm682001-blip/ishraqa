from datetime import date, datetime
from typing import Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

PrayerStatus = Literal["mosque", "on_time", "late", "missed"]


class DailyWorshipCreate(BaseModel):
    id: UUID | None = None
    user_id: UUID | None = None
    log_date: date
    fajr: PrayerStatus = "missed"
    dhuhr: PrayerStatus = "missed"
    asr: PrayerStatus = "missed"
    maghrib: PrayerStatus = "missed"
    isha: PrayerStatus = "missed"
    duha: bool = False
    rawatib: bool = False
    witr_qiyam: bool = False
    morning_adhkar: bool = False
    evening_adhkar: bool = False
    quran_wird: str | None = Field(default=None, max_length=120)
    custom_deeds: list[str] = Field(default_factory=list, max_length=30)
    private_reflection: str | None = Field(default=None, max_length=2000)
    share_with_mentor: bool = False
    device_id: str | None = Field(default=None, max_length=120)


class DailyWorshipOut(BaseModel):
    id: str
    user_id: str
    log_date: date
    fajr: PrayerStatus
    dhuhr: PrayerStatus
    asr: PrayerStatus
    maghrib: PrayerStatus
    isha: PrayerStatus
    duha: bool
    rawatib: bool
    witr_qiyam: bool
    morning_adhkar: bool
    evening_adhkar: bool
    quran_wird: str | None
    custom_deeds: list[str]
    private_reflection: str | None
    share_with_mentor: bool
    device_id: str | None
    sync_version: int
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ReformerCompassCreate(BaseModel):
    id: UUID | None = None
    user_id: UUID | None = None
    log_date: date
    pillar: Literal["self_righteousness", "reforming_others"]
    category: Literal["dawah", "helping_peer", "volunteering", "reconciliation", "home_harmony"]
    title: str = Field(min_length=2, max_length=180)
    impact_details: str | None = Field(default=None, max_length=2000)
    device_id: str | None = Field(default=None, max_length=120)


class ReformerCompassOut(BaseModel):
    id: str
    user_id: str
    log_date: date
    pillar: str
    category: str
    title: str
    impact_details: str | None
    verified_by: str | None
    sync_version: int
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ScheduleEventCreate(BaseModel):
    org_unit_id: UUID
    title: str = Field(min_length=2, max_length=180)
    event_type: str = Field(min_length=2, max_length=32)
    start_time: datetime
    end_time: datetime
    required_tools: list[str] = Field(default_factory=list, max_length=30)
    is_exam_period: bool = False
    device_id: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_interval(self) -> "ScheduleEventCreate":
        if self.end_time <= self.start_time:
            raise ValueError("وقت انتهاء الموعد يجب أن يكون بعد وقت بدايته")
        return self

    model_config = ConfigDict(extra="forbid")


class ScheduleEventOut(BaseModel):
    id: str
    org_unit_id: str
    title: str
    event_type: str
    start_time: datetime
    end_time: datetime
    required_tools_json: str
    is_exam_period: bool
    status: str
    sync_version: int
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class SyncPushOperation(BaseModel):
    entity: Literal["daily_worship_logs", "reformer_compass_logs"]
    operation_id: UUID
    occurred_at: datetime
    payload: dict[str, object]
    action: Literal["upsert", "archive"] = "upsert"


class SyncPushRequest(BaseModel):
    operations: list[SyncPushOperation] = Field(min_length=1, max_length=500)


class SyncPushResult(BaseModel):
    operation_id: str
    entity: str
    record_id: str
    sync_version: int
    status: Literal["created", "updated", "archived"]


class SyncPushResponse(BaseModel):
    results: list[SyncPushResult]
    processed: int


class SyncPullResponse(BaseModel):
    cursor: datetime
    daily_worship_logs: list[DailyWorshipOut]
    reformer_compass_logs: list[ReformerCompassOut]
    schedule_events: list[dict[str, object]]
