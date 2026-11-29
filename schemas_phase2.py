from datetime import date, datetime
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field, model_validator

FieldAttendanceStatus = Literal["present_on_time", "present_late", "excused", "absent"]
QuranTrackType = Literal["new_hifz", "near_revision", "far_revision"]
MasteryStatus = Literal["needs_review", "in_progress", "mastered"]
CurriculumTrack = Literal[
    "aqeedah",
    "seerah",
    "fiqh",
    "tafseer",
    "hadith",
    "intellectual_cultural",
    "transactions_acumen",
    "personal_skills",
]


class FieldAttendanceCreate(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    session_id: str
    youth_id: str
    attendance_status: FieldAttendanceStatus
    mosque_commitment: bool = False
    tools_ready: list[str] = Field(default_factory=list, max_length=20)
    uniform_compliant: bool = False
    notes: str | None = Field(default=None, max_length=1000)


class FieldAttendanceOut(BaseModel):
    id: str
    session_id: str
    youth_id: str
    educator_id: str
    attendance_status: FieldAttendanceStatus
    mosque_commitment: bool
    tools_ready: list[str]
    uniform_compliant: bool
    notes: str | None
    recorded_at: datetime
    youth_full_name: str | None = None
    status: str = "active"
    sync_version: int = 1


class QuranProgressCreate(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    youth_id: str
    record_date: date
    surah_name: str = Field(min_length=2, max_length=80)
    from_ayah: int = Field(ge=1)
    to_ayah: int = Field(ge=1)
    juz_number: int | None = Field(default=None, ge=1, le=30)
    track_type: QuranTrackType
    tajweed_score: float | None = Field(default=None, ge=0, le=10)
    mastery_status: MasteryStatus = "in_progress"
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_ayah_range(self):
        if self.to_ayah < self.from_ayah:
            raise ValueError("يجب أن تكون الآية الأخيرة مساوية للبداية أو بعدها")
        return self


class QuranProgressOut(BaseModel):
    id: str
    youth_id: str
    educator_id: str
    record_date: date
    surah_name: str
    from_ayah: int
    to_ayah: int
    juz_number: int | None
    track_type: QuranTrackType
    tajweed_score: float | None
    mastery_status: MasteryStatus
    notes: str | None
    status: str = "active"
    sync_version: int = 1

    model_config = ConfigDict(from_attributes=True)


class MutunProgressCreate(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    youth_id: str
    record_date: date
    matn_name: str = Field(min_length=2, max_length=180)
    chapter_title: str | None = Field(default=None, max_length=180)
    from_line: int | None = Field(default=None, ge=1)
    to_line: int | None = Field(default=None, ge=1)
    memorized: bool = False
    understood: bool = False
    recitation_passed: bool = False
    notes: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_line_range(self):
        if self.from_line is not None and self.to_line is not None and self.to_line < self.from_line:
            raise ValueError("نهاية الأبيات يجب ألا تسبق بدايتها")
        return self


class MutunProgressOut(BaseModel):
    id: str
    youth_id: str
    educator_id: str
    record_date: date
    matn_name: str
    chapter_title: str | None
    from_line: int | None
    to_line: int | None
    memorized: bool
    understood: bool
    recitation_passed: bool
    notes: str | None
    status: str = "active"
    sync_version: int = 1

    model_config = ConfigDict(from_attributes=True)


class CurriculumCourseCreate(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    title: str = Field(min_length=2, max_length=180)
    track: CurriculumTrack
    description: str | None = Field(default=None, max_length=4000)
    stage_id: str | None = None
    educator_guide: dict[str, object] = Field(default_factory=dict)
    order_index: int = Field(default=0, ge=0)


class CurriculumCourseOut(BaseModel):
    id: str
    title: str
    track: CurriculumTrack
    description: str | None
    stage_id: str | None
    educator_guide: dict[str, object]
    order_index: int
    status: str
    created_at: datetime
    updated_at: datetime


class CurriculumLessonCreate(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    course_id: str
    title: str = Field(min_length=2, max_length=180)
    description: str | None = Field(default=None, max_length=4000)
    daily_benefit: str | None = Field(default=None, max_length=2000)
    content: str | None = Field(default=None, max_length=12000)
    educator_guide: dict[str, object] = Field(default_factory=dict)
    order_index: int = Field(default=0, ge=0)


class CurriculumLessonOut(BaseModel):
    id: str
    course_id: str
    title: str
    description: str | None
    daily_benefit: str | None
    content: str | None
    educator_guide: dict[str, object]
    order_index: int
    status: str
    created_at: datetime
    updated_at: datetime


class CurriculumLessonAttendanceCreate(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    youth_id: str
    lesson_id: str
    attended: bool = True
    summary_text: str | None = Field(default=None, max_length=4000)
    practical_application: str | None = Field(default=None, max_length=4000)


class CurriculumLessonAttendanceOut(BaseModel):
    id: str
    youth_id: str
    lesson_id: str
    attended: bool
    summary_text: str | None
    practical_application: str | None
    educator_approved: bool
    status: str
    updated_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ScheduleEventCreate(BaseModel):
    id: str | None = Field(default=None, max_length=36)
    org_unit_id: str
    title: str = Field(min_length=2, max_length=180)
    event_type: str = Field(min_length=2, max_length=32)
    start_time: datetime
    end_time: datetime
    required_tools: list[str] = Field(default_factory=list, max_length=30)
    is_exam_period: bool = False
    allow_conflicts: bool = False
    device_id: str | None = Field(default=None, max_length=120)

    @model_validator(mode="after")
    def validate_interval(self):
        if self.end_time <= self.start_time:
            raise ValueError("وقت انتهاء الموعد يجب أن يكون بعد وقت بدايته")
        return self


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


class ConflictCheckResult(BaseModel):
    has_conflict: bool
    conflicting_events: list[ScheduleEventOut]
    message: str
