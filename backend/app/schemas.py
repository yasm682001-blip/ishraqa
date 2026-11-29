from datetime import date, datetime, time
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator, model_validator

Role = Literal[
    "super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator",
    "content_editor", "sharia_reviewer", "youth", "parent",
]
UnitType = Literal["sector", "branch", "group"]

# --- Phase 2: Smart Schedule & Conflict Detector ---


class ScheduleEventCreate(BaseModel):
    id: str | None = None
    org_unit_id: str
    title: str = Field(min_length=2, max_length=180)
    event_type: str = Field(min_length=2, max_length=32)
    start_time: datetime
    end_time: datetime
    required_tools_json: str = Field(default_factory=list)
    is_exam_period: bool = False
    educator_id: str | None = None


class ScheduleEventOut(BaseModel):
    id: str
    org_unit_id: str
    title: str
    event_type: str
    start_time: datetime
    end_time: datetime
    required_tools_json: str
    is_exam_period: bool
    educator_id: str | None = None
    model_config = ConfigDict(from_attributes=True)


class ConflictCheckResult(BaseModel):
    has_conflict: bool
    conflicting_events: list[ScheduleEventOut]
    message: str


class UserCreate(BaseModel):
    id: str | None = None
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    username: str | None = Field(default=None, min_length=3, max_length=80)
    password: str | None = Field(default=None, min_length=8, max_length=128)
    password_hash: str | None = Field(default=None, min_length=60, max_length=60)
    phone: str | None = Field(default=None, max_length=32)
    guardian_phone: str | None = Field(default=None, max_length=32)
    role: Role | None = None
    unit_id: str | None = None
    stage_id: str | None = None
    stage: Literal["preparatory", "secondary", "university", "graduate"] | None = None
    birth_date: date | None = None
    avatar_url: str | None = None

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, password: str | None) -> str | None:
        if password is not None and len(password.encode("utf-8")) > 72:
            raise ValueError("كلمة المرور يجب ألا تتجاوز 72 بايتًا")
        return password

    @model_validator(mode="after")
    def require_one_password_representation(self):
        if (self.password is None) == (self.password_hash is None):
            raise ValueError("يجب إرسال كلمة المرور أو تجزئتها، وليس كليهما")
        return self


class UserUpdate(BaseModel):
    full_name: str | None = Field(default=None, min_length=2, max_length=160)
    username: str | None = Field(default=None, min_length=3, max_length=80)
    phone: str | None = Field(default=None, max_length=32)
    guardian_phone: str | None = Field(default=None, max_length=32)
    role: Role | None = None
    unit_id: str | None = None
    stage_id: str | None = None
    stage: Literal["preparatory", "secondary", "university", "graduate"] | None = None
    birth_date: date | None = None
    avatar_url: str | None = None
    status: Literal["active", "archived"] | None = None


class UserContactUpdate(BaseModel):
    phone: str | None = Field(default=None, max_length=32)
    guardian_phone: str | None = Field(default=None, max_length=32)

    @model_validator(mode="after")
    def require_contact_change(self):
        if not self.model_fields_set:
            raise ValueError("أرسل رقمًا واحدًا على الأقل لتحديث بيانات التواصل")
        return self


class LoginRequest(BaseModel):
    email: str | None = None
    username: str | None = None
    identifier: str | None = None
    password: str

    @model_validator(mode="after")
    def require_login_identifier(self):
        if not (self.email or self.username or self.identifier):
            raise ValueError("أدخل اسم المستخدم أو البريد الإلكتروني")
        return self


class AuditLogOut(BaseModel):
    id: str
    actor_id: str | None
    actor_name: str | None
    action: str
    entity_type: str
    entity_id: str | None
    device_id: str | None
    created_at: datetime


class UserOut(BaseModel):
    id: str
    full_name: str
    email: EmailStr
    username: str | None = None
    phone: str | None
    guardian_phone: str | None = None
    role: str
    unit_id: str | None
    stage_id: str | None
    stage: str | None = None
    birth_date: date | None
    link_code: str | None
    avatar_url: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PendingUserOut(UserOut):
    matching_parent_account: bool = False


class TokenOut(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class StageCreate(BaseModel):
    name: str = Field(min_length=2, max_length=120)
    description: str | None = None
    order_index: int = 0


class StageUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=120)
    description: str | None = None
    order_index: int | None = None
    status: Literal["active", "archived"] | None = None


class StageOut(BaseModel):
    id: str
    name: str
    description: str | None
    order_index: int
    status: str
    model_config = ConfigDict(from_attributes=True)


class UnitCreate(BaseModel):
    id: str | None = None
    name: str = Field(min_length=2, max_length=160)
    unit_type: UnitType
    parent_id: str | None = None
    supervisor_id: str | None = None
    educator_id: str | None = None


class UnitUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=2, max_length=160)
    parent_id: str | None = None
    supervisor_id: str | None = None
    educator_id: str | None = None
    status: Literal["active", "archived"] | None = None


class UnitOut(BaseModel):
    id: str
    name: str
    unit_type: str
    parent_id: str | None
    supervisor_id: str | None
    educator_id: str | None = None
    status: str
    model_config = ConfigDict(from_attributes=True)


class HierarchyAssignmentCreate(BaseModel):
    id: str | None = None
    unit_id: str
    user_id: str


class HierarchyAssignmentOut(BaseModel):
    id: str
    unit_id: str
    user_id: str
    user_name: str
    user_role: str
    created_at: datetime


class HierarchyUnitOut(BaseModel):
    id: str
    name: str
    unit_type: UnitType
    parent_id: str | None
    supervisor_id: str | None
    educator_id: str | None
    supervisor_name: str | None
    educator_name: str | None
    group_count: int
    educator_count: int
    youth_count: int


class HierarchySummaryOut(BaseModel):
    scope_label: str
    groups_total: int
    educators_total: int
    youth_total: int
    units: list[HierarchyUnitOut]
    assignments: list[HierarchyAssignmentOut]


CareNoteCategory = Literal["repeated_absence", "academic_decline", "educational_support", "other"]
CareNotePriority = Literal["low", "normal", "high"]
CareNoteStatus = Literal["open", "in_progress", "resolved"]


class CareNoteCreate(BaseModel):
    id: str | None = None
    unit_id: str
    youth_id: str | None = None
    category: CareNoteCategory
    priority: CareNotePriority = "normal"
    title: str = Field(min_length=2, max_length=160)
    message: str = Field(min_length=2, max_length=3000)


class CareNoteUpdate(BaseModel):
    status: CareNoteStatus
    resolution_note: str | None = Field(default=None, max_length=2000)


class CareNoteOut(BaseModel):
    id: str
    unit_id: str
    unit_name: str
    youth_id: str | None
    youth_name: str | None
    sender_id: str
    sender_name: str
    recipient_id: str
    recipient_name: str
    category: CareNoteCategory
    priority: CareNotePriority
    title: str
    message: str
    status: CareNoteStatus
    resolution_note: str | None
    resolved_at: datetime | None
    created_at: datetime


MeetingType = Literal["weekly", "lesson", "sports", "trip", "course"]
AttendanceStatus = Literal["present", "late", "excused", "absent"]
PeriodType = Literal["weekly", "monthly"]
AlertStatus = Literal["new", "contacted", "resolved"]
SyncEntity = Literal["session", "attendance", "evaluation", "points", "zad_completion"]


class SessionMeetingCreate(BaseModel):
    id: str | None = None
    unit_id: str
    domain_id: str
    title: str = Field(min_length=2, max_length=180)
    meeting_type: MeetingType
    meeting_date: date
    start_time: time
    end_time: time
    supervisor_id: str | None = None


class SessionMeetingOut(BaseModel):
    id: str
    unit_id: str
    domain_id: str
    title: str
    meeting_type: str
    meeting_date: date
    start_time: time
    end_time: time
    supervisor_id: str
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class AttendanceCreate(BaseModel):
    id: str | None = None
    session_id: str
    user_id: str
    attendance_status: AttendanceStatus
    educator_notes: str | None = None
    recorded_at: datetime | None = None


class AttendanceOut(BaseModel):
    id: str
    session_id: str
    user_id: str
    attendance_status: str
    educator_notes: str | None
    recorded_at: datetime
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class BulkAttendanceCreate(BaseModel):
    records: list[AttendanceCreate] = Field(min_length=1, max_length=500)


class EvaluationCreate(BaseModel):
    id: str | None = None
    user_id: str
    domain_id: str
    period: PeriodType
    score: int = Field(ge=1, le=10)
    notes: str | None = None
    strengths: str | None = None
    improvements: str | None = None
    evaluated_at: datetime | None = None


class EvaluationOut(BaseModel):
    id: str
    user_id: str
    evaluator_id: str
    domain_id: str
    period: str
    score: int
    notes: str | None
    strengths: str | None
    improvements: str | None
    evaluated_at: datetime
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class PointsCreate(BaseModel):
    id: str | None = None
    user_id: str
    points: int = Field(ne=0, ge=-10000, le=10000)
    track: Literal["worship_mosque", "quran_sciences", "academic_admin", "brotherhood_compass", "general"] = "general"
    reason: str = Field(min_length=2, max_length=240)
    reference_id: str | None = None


class PointsOut(BaseModel):
    id: str
    user_id: str
    points: int
    track: str
    reason: str
    reference_id: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class DropoutAlertUpdate(BaseModel):
    status: AlertStatus
    contact_notes: str | None = None


class DropoutAlertOut(BaseModel):
    id: str
    user_id: str
    alert_type: str
    reason: str
    attendance_rate: float | None
    consecutive_absences: int
    status: str
    contacted_at: datetime | None
    contact_notes: str | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class SyncOperation(BaseModel):
    entity: SyncEntity
    operation_id: str = Field(min_length=1, max_length=36)
    occurred_at: datetime
    payload: dict[str, object]


class SyncBatch(BaseModel):
    operations: list[SyncOperation] = Field(min_length=1, max_length=1000)


class SyncResult(BaseModel):
    operation_id: str
    entity: SyncEntity
    record_id: str
    status: Literal["created", "updated", "unchanged"]


class SyncBatchOut(BaseModel):
    results: list[SyncResult]
    processed: int


VentingCategory = Literal["feelings", "religious", "life_advice", "study_stress", "general"]
VentingStatus = Literal["pending", "answered", "archived"]


class YouthVentingQuestionCreate(BaseModel):
    client_sync_id: str = Field(min_length=8, max_length=80)
    category: VentingCategory
    message: str = Field(min_length=3, max_length=4000)
    is_anonymous: bool = False

    @field_validator("client_sync_id")
    @classmethod
    def normalize_client_sync_id(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 8:
            raise ValueError("معرّف المزامنة غير صالح")
        return value

    @field_validator("message")
    @classmethod
    def normalize_venting_message(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 3:
            raise ValueError("اكتب رسالة من ثلاثة أحرف على الأقل")
        return value


class YouthVentingReply(BaseModel):
    message: str = Field(min_length=2, max_length=4000)

    @field_validator("message")
    @classmethod
    def normalize_reply_message(cls, value: str) -> str:
        value = value.strip()
        if len(value) < 2:
            raise ValueError("اكتب ردًا من حرفين على الأقل")
        return value


class YouthVentingQuestionOut(BaseModel):
    id: str
    client_sync_id: str
    unit_id: str
    unit_name: str
    category: VentingCategory
    message: str
    is_anonymous: bool
    sender_display_name: str
    status: VentingStatus
    reply: str | None
    replied_by: str | None
    replied_by_name: str | None
    replied_at: datetime | None
    created_at: datetime
    updated_at: datetime
