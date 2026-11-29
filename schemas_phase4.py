from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, EmailStr, Field, field_validator

RelationshipType = Literal["أب", "أم", "ولي أمر"]
LinkStatus = Literal["pending", "active", "archived"]


class ParentLinkCreate(BaseModel):
    id: str | None = Field(default=None, min_length=1, max_length=36)
    link_code: str = Field(min_length=8, max_length=12, pattern=r"^[A-Z0-9]+$")
    relationship: RelationshipType


class ParentLinkUpdate(BaseModel):
    status: Literal["active", "archived"]


class ParentLinkOut(BaseModel):
    id: str
    parent_id: str
    student_id: str
    link_code: str
    relationship: str
    status: str
    auto_linked: bool = False
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ParentLinkRequestOut(ParentLinkOut):
    parent_name: str


class ParentMessageCreate(BaseModel):
    id: str | None = Field(default=None, min_length=1, max_length=36)
    student_id: str
    parent_id: str | None = None
    message: str = Field(min_length=1, max_length=4000)
    is_absence_request: bool = False
    absence_date: date | None = None


class ParentMessageOut(BaseModel):
    id: str
    parent_id: str
    educator_id: str
    student_id: str
    sender_id: str
    message: str
    is_absence_request: bool
    absence_date: date | None
    is_read: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class NotificationOut(BaseModel):
    id: str
    title: str
    message: str
    type: str
    action_url: str | None
    is_read: bool
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class CertificateCreate(BaseModel):
    user_id: str
    title: str = Field(min_length=2, max_length=180)
    reason: str = Field(min_length=2, max_length=500)


class CertificateOut(BaseModel):
    id: str
    user_id: str
    title: str
    reason: str
    issued_by: str
    verification_code: str
    created_at: datetime
    status: str
    model_config = ConfigDict(from_attributes=True)


class CertificateVerification(BaseModel):
    valid: bool
    student_name: str | None
    title: str | None
    reason: str | None
    issued_at: datetime | None


class StudentSummary(BaseModel):
    id: str
    full_name: str
    stage_id: str | None
    unit_id: str | None
    attendance_rate: float
    points_total: int
    average_evaluation: float | None
    zad_completed: int
    zad_total: int
    attendance: list[dict[str, object]]
    evaluations: list[dict[str, object]]
    points: list[dict[str, object]]
    certificates: list[CertificateOut]
    academic_profile: dict[str, object] | None = None
    quran_progress: list[dict[str, object]] = Field(default_factory=list)
    mutun_progress: list[dict[str, object]] = Field(default_factory=list)
    reformer_compass: list[dict[str, object]] = Field(default_factory=list)
    brotherhood_count: int = 0


class BulkImportUser(BaseModel):
    full_name: str = Field(min_length=2, max_length=160)
    email: EmailStr
    password: str = Field(min_length=8, max_length=128)
    phone: str | None = Field(default=None, max_length=32)
    birth_date: date | None = None
    unit_id: str = Field(min_length=1, max_length=36)
    stage_id: str | None = Field(default=None, max_length=36)

    @field_validator("password")
    @classmethod
    def validate_password_bytes(cls, password: str) -> str:
        if len(password.encode("utf-8")) > 72:
            raise ValueError("كلمة المرور يجب ألا تتجاوز 72 بايتًا")
        return password


class BulkImportResult(BaseModel):
    imported: int
    users: list[dict[str, object]]


class ArchiveEntryOut(BaseModel):
    entity: str
    id: str
    title: str
    status: str
    created_at: datetime


BrotherhoodInteractionType = Literal["dua", "check_in", "congrats", "support_request"]


class BrotherhoodInteractionCreate(BaseModel):
    id: str | None = Field(default=None, min_length=1, max_length=36)
    receiver_id: str
    interaction_type: BrotherhoodInteractionType
    message: str = Field(min_length=2, max_length=1000)


class BrotherhoodInteractionUpdate(BaseModel):
    is_resolved: bool


class BrotherhoodInteractionOut(BaseModel):
    id: str
    sender_id: str
    receiver_id: str
    interaction_type: BrotherhoodInteractionType
    message: str
    is_resolved: bool
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class BrotherhoodCompanionOut(BaseModel):
    id: str
    full_name: str
    role: Literal["youth", "educator"]
    unit_id: str | None


class BadgeProgressOut(BaseModel):
    id: str
    name: str
    track: str
    description: str
    icon: str | None
    threshold_points: int
    track_points: int
    earned: bool
    awarded_at: datetime | None


class GamificationSummaryOut(BaseModel):
    user_id: str
    total_points: int
    track_points: dict[str, int]
    badges: list[BadgeProgressOut]


class RewardItemCreate(BaseModel):
    title: str = Field(min_length=2, max_length=160)
    description: str = Field(min_length=2, max_length=4000)
    category: str = Field(min_length=2, max_length=40)
    point_cost: int = Field(gt=0, le=100000)
    stock_remaining: int | None = Field(default=None, ge=0)


class RewardItemOut(BaseModel):
    id: str
    title: str
    description: str
    category: str
    point_cost: int
    stock_remaining: int | None
    status: str
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class RewardRedemptionCreate(BaseModel):
    id: str | None = Field(default=None, min_length=1, max_length=36)
    reward_id: str
    request_note: str | None = Field(default=None, max_length=1000)


class RewardRedemptionReview(BaseModel):
    status: Literal["approved", "rejected"]
    review_notes: str | None = Field(default=None, max_length=1000)


class RewardRedemptionOut(BaseModel):
    id: str
    user_id: str
    reward_id: str
    reward_title: str
    point_cost: int
    status: str
    request_note: str | None
    reviewed_by: str | None
    reviewed_at: datetime | None
    review_notes: str | None
    created_at: datetime


class ShariaQuestionCreate(BaseModel):
    id: str | None = Field(default=None, min_length=1, max_length=36)
    question: str = Field(min_length=5, max_length=4000)
    domain_id: str | None = None
    stage_id: str | None = None


class ShariaQuestionReview(BaseModel):
    answer: str | None = Field(default=None, min_length=5, max_length=10000)
    review_status: Literal["approved", "needs_revision", "rejected"]
    review_notes: str | None = Field(default=None, max_length=2000)


class ShariaQuestionOut(BaseModel):
    id: str
    question: str
    answer: str | None
    domain_id: str | None
    stage_id: str | None
    submitted_by: str
    reviewed_by: str | None
    review_status: str
    review_notes: str | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)
