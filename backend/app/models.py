import uuid
from datetime import date, datetime, time, timezone

from sqlalchemy import Boolean, Date, DateTime, Float, ForeignKey, Index, Integer, String, Text, Time, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, synonym

from app.core.database import Base


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class RecordMixin:
    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    device_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sync_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class UserProfile(RecordMixin, Base):
    __tablename__ = "user_profiles"
    __table_args__ = (
        Index(
            "uq_user_profiles_single_super_admin",
            "role",
            unique=True,
            sqlite_where=text("role = 'super_admin'"),
            postgresql_where=text("role = 'super_admin'"),
        ),
    )

    full_name: Mapped[str] = mapped_column(String(160), nullable=False)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    username: Mapped[str | None] = mapped_column(String(80), unique=True, index=True, nullable=True)
    phone: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    guardian_phone: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    password_hash: Mapped[str] = mapped_column(String(255), nullable=False)
    role: Mapped[str] = mapped_column(String(32), default="youth", nullable=False, index=True)
    unit_id: Mapped[str | None] = mapped_column(ForeignKey("organizational_units.id"), nullable=True, index=True)
    org_unit_id = synonym("unit_id")
    stage_id: Mapped[str | None] = mapped_column(ForeignKey("educational_stages.id"), nullable=True)
    stage: Mapped[str | None] = mapped_column(String(24), nullable=True)
    birth_date: Mapped[datetime | None] = mapped_column(Date, nullable=True)
    link_code: Mapped[str | None] = mapped_column(String(12), unique=True, index=True, nullable=True)
    avatar_url: Mapped[str | None] = mapped_column(String(500), nullable=True)


class OrganizationalUnit(RecordMixin, Base):
    __tablename__ = "organizational_units"

    name: Mapped[str] = mapped_column(String(160), nullable=False)
    unit_type: Mapped[str] = mapped_column(String(20), nullable=False, index=True)
    parent_id: Mapped[str | None] = mapped_column(ForeignKey("organizational_units.id"), nullable=True, index=True)
    supervisor_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    educator_id: Mapped[str | None] = mapped_column(String(36), nullable=True)


class UnitSupervisorAssignment(RecordMixin, Base):
    __tablename__ = "unit_supervisor_assignments"
    __table_args__ = (
        UniqueConstraint("unit_id", "user_id", name="uq_unit_supervisor_assignment"),
        Index("ix_unit_supervisor_assignments_user_id", "user_id"),
    )

    unit_id: Mapped[str] = mapped_column(ForeignKey("organizational_units.id"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)


class CareNote(RecordMixin, Base):
    __tablename__ = "care_notes"
    __table_args__ = (
        Index("ix_care_notes_recipient_status", "recipient_id", "status"),
    )

    unit_id: Mapped[str] = mapped_column(ForeignKey("organizational_units.id"), index=True, nullable=False)
    youth_id: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id"), nullable=True)
    sender_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    recipient_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    priority: Mapped[str] = mapped_column(String(16), default="normal", nullable=False)
    title: Mapped[str] = mapped_column(String(160), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="open", nullable=False)
    resolution_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class Domain(Base):
    __tablename__ = "domains"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    name: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    order_index: Mapped[int] = mapped_column(default=0, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    device_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sync_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class EducationalStage(RecordMixin, Base):
    __tablename__ = "educational_stages"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    order_index: Mapped[int] = mapped_column(default=0, nullable=False)


class AuditLog(Base):
    __tablename__ = "audit_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    user_id: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id"), nullable=True)
    action: Mapped[str] = mapped_column(String(80), nullable=False)
    target_table: Mapped[str] = mapped_column(String(80), nullable=False)
    target_id: Mapped[str | None] = mapped_column(String(36), nullable=True)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    device_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sync_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    actor_id = synonym("user_id")
    entity_type = synonym("target_table")
    entity_id = synonym("target_id")


class SessionMeeting(RecordMixin, Base):
    __tablename__ = "session_meetings"

    unit_id: Mapped[str] = mapped_column(ForeignKey("organizational_units.id"), index=True, nullable=False)
    domain_id: Mapped[str] = mapped_column(ForeignKey("domains.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    meeting_type: Mapped[str] = mapped_column(String(32), nullable=False)
    meeting_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    start_time: Mapped[time] = mapped_column(Time, nullable=False)
    end_time: Mapped[time] = mapped_column(Time, nullable=False)
    supervisor_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)


class AttendanceRecord(RecordMixin, Base):
    __tablename__ = "attendance_records"
    __table_args__ = (
        UniqueConstraint("session_id", "user_id", name="uq_attendance_session_user"),
    )

    session_id: Mapped[str] = mapped_column(ForeignKey("session_meetings.id"), index=True, nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    attendance_status: Mapped[str] = mapped_column(String(20), nullable=False)
    educator_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class Evaluation(RecordMixin, Base):
    __tablename__ = "evaluations"

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    evaluator_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    domain_id: Mapped[str] = mapped_column(ForeignKey("domains.id"), index=True, nullable=False)
    period: Mapped[str] = mapped_column(String(20), nullable=False)
    score: Mapped[int] = mapped_column(nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    strengths: Mapped[str | None] = mapped_column(Text, nullable=True)
    improvements: Mapped[str | None] = mapped_column(Text, nullable=True)
    evaluated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class PointsLedger(RecordMixin, Base):
    __tablename__ = "points_ledger"

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    points: Mapped[int] = mapped_column(nullable=False)
    track: Mapped[str] = mapped_column(String(32), default="general", nullable=False)
    reason: Mapped[str] = mapped_column(String(240), nullable=False)
    reference_id: Mapped[str | None] = mapped_column(String(36), unique=True, nullable=True)


class DropoutAlert(RecordMixin, Base):
    __tablename__ = "dropout_alerts"
    __table_args__ = (
        Index(
            "uq_dropout_alert_active_type",
            "user_id",
            "alert_type",
            unique=True,
            sqlite_where=text("status IN ('new', 'contacted')"),
            postgresql_where=text("status IN ('new', 'contacted')"),
        ),
    )

    status: Mapped[str] = mapped_column(String(20), default="new", nullable=False)
    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    alert_type: Mapped[str] = mapped_column(String(32), nullable=False)
    reason: Mapped[str] = mapped_column(String(240), nullable=False)
    attendance_rate: Mapped[float | None] = mapped_column(nullable=True)
    consecutive_absences: Mapped[int] = mapped_column(default=0, nullable=False)
    contacted_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    contact_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ZadDailyItem(RecordMixin, Base):
    __tablename__ = "zad_daily_items"

    target_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    domain_id: Mapped[str] = mapped_column(ForeignKey("domains.id"), index=True, nullable=False)
    stage_id: Mapped[str | None] = mapped_column(ForeignKey("educational_stages.id"), index=True, nullable=True)
    content_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    main_text: Mapped[str] = mapped_column(Text, nullable=False)
    explanation: Mapped[str | None] = mapped_column(Text, nullable=True)
    practical_application: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_source: Mapped[str | None] = mapped_column(String(500), nullable=True)
    hadith_grade: Mapped[str | None] = mapped_column(String(120), nullable=True)
    points_reward: Mapped[int] = mapped_column(default=0, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False, index=True)


class ZadCompletion(RecordMixin, Base):
    __tablename__ = "zad_completions"
    __table_args__ = (
        UniqueConstraint("user_id", "zad_item_id", name="uq_zad_completion_user_item"),
    )

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    zad_item_id: Mapped[str] = mapped_column(ForeignKey("zad_daily_items.id"), index=True, nullable=False)
    reflection_answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    share_with_educator: Mapped[bool] = mapped_column(default=False, nullable=False)
    challenge_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_favorite: Mapped[bool] = mapped_column(default=False, nullable=False)
    is_completed: Mapped[bool] = mapped_column(default=False, nullable=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    educator_verified: Mapped[bool] = mapped_column(default=False, nullable=False)


class EducationalResource(RecordMixin, Base):
    __tablename__ = "educational_resources"

    title: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    domain_id: Mapped[str] = mapped_column(ForeignKey("domains.id"), index=True, nullable=False)
    stage_id: Mapped[str | None] = mapped_column(ForeignKey("educational_stages.id"), index=True, nullable=True)
    resource_type: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    external_url: Mapped[str | None] = mapped_column(String(1000), nullable=True)
    storage_key: Mapped[str | None] = mapped_column(String(64), nullable=True)
    author: Mapped[str | None] = mapped_column(String(160), nullable=True)
    status: Mapped[str] = mapped_column(String(24), default="draft", nullable=False, index=True)


class ReviewLog(Base):
    __tablename__ = "review_logs"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=lambda: str(uuid.uuid4()))
    target_type: Mapped[str] = mapped_column(String(24), index=True, nullable=False)
    target_id: Mapped[str] = mapped_column(String(36), index=True, nullable=False)
    reviewer_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    decision: Mapped[str] = mapped_column(String(24), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    created_by: Mapped[str | None] = mapped_column(String(36), nullable=True)
    status: Mapped[str] = mapped_column(String(20), default="active", nullable=False)
    device_id: Mapped[str | None] = mapped_column(String(120), nullable=True)
    sync_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)


class ParentStudentLink(RecordMixin, Base):
    __tablename__ = "parent_student_links"
    __table_args__ = (
        UniqueConstraint("parent_id", "student_id", name="uq_parent_student_link"),
        Index("ix_parent_student_links_parent_status", "parent_id", "status"),
        Index("ix_parent_student_links_student_status", "student_id", "status"),
    )

    parent_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    youth_id = synonym("student_id")
    link_code: Mapped[str] = mapped_column(String(12), nullable=False)
    relationship: Mapped[str] = mapped_column(String(24), nullable=False)
    relationship_type = synonym("relationship")
    visibility_settings_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", nullable=False)
    auto_linked: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ParentMessage(RecordMixin, Base):
    __tablename__ = "parent_messages"
    __table_args__ = (
        Index("ix_parent_messages_conversation", "parent_id", "student_id", "created_at"),
    )

    parent_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    educator_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    student_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    sender_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_absence_request: Mapped[bool] = mapped_column(default=False, nullable=False)
    absence_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    is_read: Mapped[bool] = mapped_column(default=False, nullable=False)


class Notification(RecordMixin, Base):
    __tablename__ = "notifications"
    __table_args__ = (
        Index("ix_notifications_user_read_created", "user_id", "is_read", "created_at"),
    )

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    message: Mapped[str] = mapped_column(String(500), nullable=False)
    type: Mapped[str] = mapped_column(String(32), nullable=False)
    action_url: Mapped[str | None] = mapped_column(String(500), nullable=True)
    is_read: Mapped[bool] = mapped_column(default=False, nullable=False)


class CertificateIssued(RecordMixin, Base):
    __tablename__ = "certificates_issued"

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    reason: Mapped[str] = mapped_column(String(500), nullable=False)
    issued_by: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    verification_code: Mapped[str] = mapped_column(String(24), unique=True, index=True, nullable=False)


class DailyWorshipLog(RecordMixin, Base):
    __tablename__ = "daily_worship_logs"
    __table_args__ = (UniqueConstraint("user_id", "log_date", name="uq_daily_worship_user_date"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    log_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    fajr: Mapped[str] = mapped_column(String(20), default="missed", nullable=False)
    dhuhr: Mapped[str] = mapped_column(String(20), default="missed", nullable=False)
    asr: Mapped[str] = mapped_column(String(20), default="missed", nullable=False)
    maghrib: Mapped[str] = mapped_column(String(20), default="missed", nullable=False)
    isha: Mapped[str] = mapped_column(String(20), default="missed", nullable=False)
    duha: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    rawatib: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    witr_qiyam: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    morning_adhkar: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    evening_adhkar: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    quran_wird: Mapped[str | None] = mapped_column(String(120), nullable=True)
    custom_deeds_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    private_reflection: Mapped[str | None] = mapped_column(Text, nullable=True)
    share_with_mentor: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class FieldAttendanceLog(RecordMixin, Base):
    __tablename__ = "field_attendance_logs"
    __table_args__ = (UniqueConstraint("session_id", "youth_id", name="uq_field_attendance_session_youth"),)

    session_id: Mapped[str] = mapped_column(ForeignKey("session_meetings.id"), index=True, nullable=False)
    youth_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    educator_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    attendance_status: Mapped[str] = mapped_column(String(24), nullable=False)
    mosque_commitment: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    tools_ready: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    uniform_compliant: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class QuranProgress(RecordMixin, Base):
    __tablename__ = "quran_progress"

    youth_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    educator_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    record_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    surah_name: Mapped[str] = mapped_column(String(80), nullable=False)
    from_ayah: Mapped[int] = mapped_column(Integer, nullable=False)
    to_ayah: Mapped[int] = mapped_column(Integer, nullable=False)
    juz_number: Mapped[int | None] = mapped_column(Integer, nullable=True)
    track_type: Mapped[str] = mapped_column(String(24), nullable=False)
    tajweed_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    mastery_status: Mapped[str] = mapped_column(String(24), nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class MutunProgress(RecordMixin, Base):
    __tablename__ = "mutun_progress"

    youth_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    educator_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    record_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    matn_name: Mapped[str] = mapped_column(String(180), nullable=False)
    chapter_title: Mapped[str | None] = mapped_column(String(180), nullable=True)
    from_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    to_line: Mapped[int | None] = mapped_column(Integer, nullable=True)
    memorized: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    understood: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    recitation_passed: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class CurriculumCourse(RecordMixin, Base):
    __tablename__ = "curriculum_courses"

    title: Mapped[str] = mapped_column(String(180), nullable=False)
    track: Mapped[str] = mapped_column(String(40), index=True, nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    stage_id: Mapped[str | None] = mapped_column(ForeignKey("educational_stages.id"), nullable=True)
    educator_guide_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class CurriculumLesson(RecordMixin, Base):
    __tablename__ = "curriculum_lessons"

    course_id: Mapped[str] = mapped_column(ForeignKey("curriculum_courses.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    daily_benefit: Mapped[str | None] = mapped_column(Text, nullable=True)
    content: Mapped[str | None] = mapped_column(Text, nullable=True)
    educator_guide_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    order_index: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class YouthLessonMastery(RecordMixin, Base):
    __tablename__ = "youth_lesson_mastery"
    __table_args__ = (UniqueConstraint("youth_id", "lesson_id", name="uq_youth_lesson_mastery"),)

    youth_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    lesson_id: Mapped[str] = mapped_column(ForeignKey("curriculum_lessons.id"), index=True, nullable=False)
    attended: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    summary_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    practical_application: Mapped[str | None] = mapped_column(Text, nullable=True)
    educator_approved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AcademicProfile(RecordMixin, Base):
    __tablename__ = "academic_profiles"
    __table_args__ = (UniqueConstraint("user_id", name="uq_academic_profile_user"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    school_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    academic_stage: Mapped[str] = mapped_column(String(24), nullable=False)
    major: Mapped[str | None] = mapped_column(String(120), nullable=True)
    goal_for_season: Mapped[str | None] = mapped_column(Text, nullable=True)
    exam_mode_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class ExamResult(RecordMixin, Base):
    __tablename__ = "exam_results"

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    subject: Mapped[str] = mapped_column(String(120), nullable=False)
    exam_name: Mapped[str | None] = mapped_column(String(180), nullable=True)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    max_score: Mapped[float] = mapped_column(Float, nullable=False)
    exam_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class WeeklyStudyPlan(RecordMixin, Base):
    __tablename__ = "weekly_study_plans"

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    week_start: Mapped[date] = mapped_column(Date, nullable=False)
    plan_json: Mapped[str] = mapped_column(Text, default="{}", nullable=False)
    exam_mode_active: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class AdminRolesTask(RecordMixin, Base):
    __tablename__ = "admin_roles_tasks"

    youth_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    assigned_by: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    role_title: Mapped[str] = mapped_column(String(160), nullable=False)
    task_description: Mapped[str] = mapped_column(Text, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completion_status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False)
    discipline_score: Mapped[float | None] = mapped_column(Float, nullable=True)


class YouthGrowthRecord(RecordMixin, Base):
    __tablename__ = "youth_growth_records"

    youth_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    track: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    details: Mapped[str | None] = mapped_column(Text, nullable=True)
    achieved_on: Mapped[date] = mapped_column(Date, nullable=False)


class ReformerCompassLog(RecordMixin, Base):
    __tablename__ = "reformer_compass_logs"

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    log_date: Mapped[date] = mapped_column(Date, index=True, nullable=False)
    pillar: Mapped[str] = mapped_column(String(32), nullable=False)
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    impact_details: Mapped[str | None] = mapped_column(Text, nullable=True)
    verified_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id"), nullable=True)


class EducatorFollowupRecord(RecordMixin, Base):
    __tablename__ = "educator_followup_records"

    educator_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    supervisor_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    session_date: Mapped[date] = mapped_column(Date, nullable=False)
    self_balance_notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    training_needs: Mapped[str | None] = mapped_column(Text, nullable=True)
    group_challenges: Mapped[str | None] = mapped_column(Text, nullable=True)
    action_plan: Mapped[str | None] = mapped_column(Text, nullable=True)
    confidentiality_level: Mapped[str] = mapped_column(String(24), default="supervisor", nullable=False)


class BrotherhoodInteraction(RecordMixin, Base):
    __tablename__ = "brotherhood_interactions"

    sender_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    receiver_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    interaction_type: Mapped[str] = mapped_column(String(24), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_resolved: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class RewardItem(RecordMixin, Base):
    __tablename__ = "reward_items"

    title: Mapped[str] = mapped_column(String(160), unique=True, nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(40), nullable=False)
    point_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    stock_remaining: Mapped[int | None] = mapped_column(Integer, nullable=True)


class RewardRedemption(RecordMixin, Base):
    __tablename__ = "reward_redemptions"

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    reward_id: Mapped[str] = mapped_column(ForeignKey("reward_items.id"), index=True, nullable=False)
    point_cost: Mapped[int] = mapped_column(Integer, nullable=False)
    status: Mapped[str] = mapped_column(String(24), default="pending", nullable=False, index=True)
    request_note: Mapped[str | None] = mapped_column(Text, nullable=True)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id"), nullable=True)
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class Badge(RecordMixin, Base):
    __tablename__ = "badges"

    name: Mapped[str] = mapped_column(String(120), unique=True, nullable=False)
    track: Mapped[str] = mapped_column(String(40), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False)
    icon: Mapped[str | None] = mapped_column(String(80), nullable=True)
    threshold_points: Mapped[int] = mapped_column(Integer, default=0, nullable=False)


class UserBadge(RecordMixin, Base):
    __tablename__ = "user_badges"
    __table_args__ = (UniqueConstraint("user_id", "badge_id", name="uq_user_badge"),)

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    badge_id: Mapped[str] = mapped_column(ForeignKey("badges.id"), index=True, nullable=False)
    awarded_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id"), nullable=True)
    awarded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utc_now, nullable=False)


class ScheduleEvent(RecordMixin, Base):
    __tablename__ = "schedule_events"

    org_unit_id: Mapped[str] = mapped_column(ForeignKey("organizational_units.id"), index=True, nullable=False)
    title: Mapped[str] = mapped_column(String(180), nullable=False)
    event_type: Mapped[str] = mapped_column(String(32), nullable=False)
    start_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True, nullable=False)
    end_time: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    required_tools_json: Mapped[str] = mapped_column(Text, default="[]", nullable=False)
    is_exam_period: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)


class ShariaQABank(RecordMixin, Base):
    __tablename__ = "sharia_qa_bank"

    question: Mapped[str] = mapped_column(Text, nullable=False)
    answer: Mapped[str | None] = mapped_column(Text, nullable=True)
    domain_id: Mapped[str | None] = mapped_column(ForeignKey("domains.id"), nullable=True)
    stage_id: Mapped[str | None] = mapped_column(ForeignKey("educational_stages.id"), nullable=True)
    submitted_by: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), nullable=False)
    reviewed_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id"), nullable=True)
    review_status: Mapped[str] = mapped_column(String(24), default="pending_review", nullable=False)
    review_notes: Mapped[str | None] = mapped_column(Text, nullable=True)


class YouthVentingQuestion(RecordMixin, Base):
    __tablename__ = "youth_venting_questions"
    __table_args__ = (
        UniqueConstraint("user_id", "client_sync_id", name="uq_youth_venting_client_sync"),
        Index("ix_youth_venting_unit_status_created", "unit_id", "status", "created_at"),
    )

    user_id: Mapped[str] = mapped_column(ForeignKey("user_profiles.id"), index=True, nullable=False)
    unit_id: Mapped[str] = mapped_column(ForeignKey("organizational_units.id"), nullable=False)
    client_sync_id: Mapped[str] = mapped_column(String(80), nullable=False)
    category: Mapped[str] = mapped_column(String(32), index=True, nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    is_anonymous: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    status: Mapped[str] = mapped_column(String(20), default="pending", index=True, nullable=False)
    reply: Mapped[str | None] = mapped_column(Text, nullable=True)
    replied_by: Mapped[str | None] = mapped_column(ForeignKey("user_profiles.id"), nullable=True)
    replied_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


# Compatibility aliases keep the new domain vocabulary available without duplicating
# the users, organization, parent links, or daily Zad tables already used by phases 1–4.
OrgUnit = OrganizationalUnit
User = UserProfile
ParentYouthLink = ParentStudentLink
ZadDailyContent = ZadDailyItem
