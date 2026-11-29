from datetime import date, datetime
from typing import Literal

from pydantic import AnyHttpUrl, BaseModel, ConfigDict, Field

ZadType = Literal[
    "ayah", "hadith", "educational_benefit", "reflection_question",
    "daily_challenge", "reading_treasure", "story_stance",
]
ApprovalStatus = Literal["draft", "pending_review", "approved", "scheduled", "archived"]
ResourceType = Literal["article", "pdf", "video", "educator_guide", "activity_plan"]
ReviewDecision = Literal["approved", "needs_revision", "rejected"]

# ---- Reformer's Compass schemas ----

ReformerCompassCategory = Literal[
    "dawah", "helping_peer", "volunteering", "reconciliation", "home_harmony"
]

ReformerCompassPillar = Literal["self_righteousness", "reforming_others"]


class ReformerCompassLogCreate(BaseModel):
    id: str | None = None
    user_id: str
    log_date: date
    pillar: ReformerCompassPillar
    category: ReformerCompassCategory
    title: str = Field(min_length=2, max_length=180)
    impact_details: str | None = Field(default=None, max_length=30000)
    verified_by: str | None = None

    model_config = ConfigDict(from_attributes=True)


class ReformerCompassLogOut(BaseModel):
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
    updated_at: datetime
    cache_owner_id: str | None = None

    model_config = ConfigDict(from_attributes=True)


# ---- Academic Excellence schemas ----

class AcademicProfileCreate(BaseModel):
    id: str | None = None
    user_id: str
    school_name: str | None = None
    academic_stage: str
    major: str | None = None
    goal_for_season: str | None = None
    exam_mode_active: bool = False
    notes: str | None = None

    model_config = ConfigDict(from_attributes=True)


class AcademicProfileUpdate(BaseModel):
    school_name: str | None = None
    academic_stage: str | None = None
    major: str | None = None
    goal_for_season: str | None = None
    exam_mode_active: bool | None = None
    notes: str | None = None

    model_config = ConfigDict(from_attributes=True)


class AcademicProfileOut(BaseModel):
    id: str
    user_id: str
    school_name: str | None
    academic_stage: str
    major: str | None
    goal_for_season: str | None
    exam_mode_active: bool
    notes: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ExamResultCreate(BaseModel):
    id: str | None = None
    user_id: str
    subject: str = Field(min_length=1, max_length=120)
    exam_name: str | None = None
    score: float = Field(ge=0)
    max_score: float = Field(gt=0)
    exam_date: date
    notes: str | None = None

    model_config = ConfigDict(from_attributes=True)


class ExamResultOut(BaseModel):
    id: str
    user_id: str
    subject: str
    exam_name: str | None
    score: float
    max_score: float
    exam_date: date
    notes: str | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class WeeklyStudyPlanCreate(BaseModel):
    id: str | None = None
    user_id: str
    week_start: date
    plan_json: str = Field(default="{}", description="JSON map of subjects -> hours/plan")
    exam_mode_active: bool = False

    model_config = ConfigDict(from_attributes=True)


class WeeklyStudyPlanUpdate(BaseModel):
    week_start: date | None = None
    plan_json: str | None = None
    exam_mode_active: bool | None = None

    model_config = ConfigDict(from_attributes=True)


class WeeklyStudyPlanOut(BaseModel):
    id: str
    user_id: str
    week_start: date
    plan_json: str
    exam_mode_active: bool
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- Admin Roles & Tasks schemas ----

class AdminRolesTaskCreate(BaseModel):
    id: str | None = None
    youth_id: str
    assigned_by: str
    role_title: str
    task_description: str
    due_date: date | None = None
    completion_status: Literal["pending", "in_progress", "completed"] = "pending"
    discipline_score: float | None = Field(default=None, ge=0, le=100)

    model_config = ConfigDict(from_attributes=True)


class AdminRolesTaskUpdate(BaseModel):
    role_title: str | None = None
    task_description: str | None = None
    due_date: date | None = None
    completion_status: Literal["pending", "in_progress", "completed"] | None = None
    discipline_score: float | None = Field(default=None, ge=0, le=100)

    model_config = ConfigDict(from_attributes=True)


class AdminRolesTaskOut(BaseModel):
    id: str
    youth_id: str
    assigned_by: str
    role_title: str
    task_description: str
    due_date: date | None
    completion_status: str
    discipline_score: float | None
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


YouthGrowthTrack = Literal["intellectual_cultural", "transactions_acumen", "personal_skills"]


class YouthGrowthRecordCreate(BaseModel):
    id: str | None = None
    youth_id: str
    track: YouthGrowthTrack
    title: str = Field(min_length=2, max_length=180)
    details: str | None = Field(default=None, max_length=10000)
    achieved_on: date


class YouthGrowthRecordUpdate(BaseModel):
    track: YouthGrowthTrack | None = None
    title: str | None = Field(default=None, min_length=2, max_length=180)
    details: str | None = Field(default=None, max_length=10000)
    achieved_on: date | None = None


class YouthGrowthRecordOut(BaseModel):
    id: str
    youth_id: str
    track: str
    title: str
    details: str | None
    achieved_on: date
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


# ---- Educator Mentorship schemas ----

class EducatorFollowupRecordCreate(BaseModel):
    id: str | None = None
    educator_id: str
    supervisor_id: str
    session_date: date
    self_balance_notes: str | None = None
    training_needs: str | None = None
    group_challenges: str | None = None
    action_plan: str | None = None
    confidentiality_level: Literal["supervisor", "shared"] = "supervisor"

    model_config = ConfigDict(from_attributes=True)


class EducatorFollowupRecordUpdate(BaseModel):
    self_balance_notes: str | None = None
    training_needs: str | None = None
    group_challenges: str | None = None
    action_plan: str | None = None
    confidentiality_level: Literal["supervisor", "shared"] | None = None

    model_config = ConfigDict(from_attributes=True)


class EducatorFollowupRecordOut(BaseModel):
    id: str
    educator_id: str
    supervisor_id: str
    session_date: date
    self_balance_notes: str | None
    training_needs: str | None
    group_challenges: str | None
    action_plan: str | None
    confidentiality_level: str
    created_at: datetime
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ZadDailyCreate(BaseModel):
    id: str | None = None
    target_date: date
    domain_id: str
    stage_id: str | None = None
    content_type: ZadType
    title: str = Field(min_length=2, max_length=200)
    main_text: str = Field(min_length=1, max_length=30000)
    explanation: str | None = Field(default=None, max_length=30000)
    practical_application: str | None = Field(default=None, max_length=10000)
    verified_source: str | None = Field(default=None, max_length=500)
    hadith_grade: str | None = Field(default=None, max_length=120)
    points_reward: int = Field(default=0, ge=0, le=1000)


class ZadDailyUpdate(BaseModel):
    target_date: date | None = None
    domain_id: str | None = None
    stage_id: str | None = None
    content_type: ZadType | None = None
    title: str | None = Field(default=None, min_length=2, max_length=200)
    main_text: str | None = Field(default=None, min_length=1, max_length=30000)
    explanation: str | None = Field(default=None, max_length=30000)
    practical_application: str | None = Field(default=None, max_length=10000)
    verified_source: str | None = Field(default=None, max_length=500)
    hadith_grade: str | None = Field(default=None, max_length=120)
    points_reward: int | None = Field(default=None, ge=0, le=1000)


class ZadDailyOut(BaseModel):
    id: str
    target_date: date
    domain_id: str
    stage_id: str | None
    content_type: str
    title: str
    main_text: str
    explanation: str | None
    practical_application: str | None
    verified_source: str | None
    hadith_grade: str | None
    points_reward: int
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ZadCompletionCreate(BaseModel):
    id: str | None = None
    user_id: str | None = None
    zad_item_id: str
    reflection_answer: str | None = Field(default=None, max_length=10000)
    share_with_educator: bool = False
    challenge_note: str | None = Field(default=None, max_length=10000)
    is_favorite: bool = False
    is_completed: bool = False


class ZadCompletionOut(BaseModel):
    id: str
    user_id: str
    zad_item_id: str
    reflection_answer: str | None
    share_with_educator: bool
    challenge_note: str | None
    is_favorite: bool
    is_completed: bool
    completed_at: datetime | None
    educator_verified: bool
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ResourceCreate(BaseModel):
    id: str | None = None
    title: str = Field(min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    domain_id: str
    stage_id: str | None = None
    resource_type: ResourceType
    external_url: AnyHttpUrl | None = None
    storage_key: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}\.pdf$")
    author: str | None = Field(default=None, max_length=160)


class ResourceUpdate(BaseModel):
    title: str | None = Field(default=None, min_length=2, max_length=200)
    description: str | None = Field(default=None, max_length=20000)
    domain_id: str | None = None
    stage_id: str | None = None
    resource_type: ResourceType | None = None
    external_url: AnyHttpUrl | None = None
    storage_key: str | None = Field(default=None, pattern=r"^[0-9a-f]{32}\.pdf$")
    author: str | None = Field(default=None, max_length=160)


class ResourceOut(BaseModel):
    id: str
    title: str
    description: str | None
    domain_id: str
    stage_id: str | None
    resource_type: str
    external_url: str | None
    storage_key: str | None
    file_url: str | None = None
    author: str | None
    status: str
    created_at: datetime
    updated_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ReviewCreate(BaseModel):
    decision: ReviewDecision
    notes: str | None = Field(default=None, max_length=10000)


class ReviewLogOut(BaseModel):
    id: str
    target_type: str
    target_id: str
    reviewer_id: str
    decision: str
    notes: str | None
    created_at: datetime
    model_config = ConfigDict(from_attributes=True)


class ReportRow(BaseModel):
    unit_id: str
    unit_name: str
    youth_count: int
    attendance_records: int
    attendance_rate: float
    zad_completions: int
    zad_completion_rate: float
    average_evaluation: float | None
    dropout_alerts: int
