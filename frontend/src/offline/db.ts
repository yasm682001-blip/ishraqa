import Dexie, { type EntityTable } from "dexie";
import type {
  DashboardStats, Domain, DropoutAlert, EducationalResource, Evaluation, Meeting, PointsEntry,
  Stage, Unit, User, Attendance, ZadCompletion, ZadDailyItem, ReviewLog,
  DailyWorshipRecord, ReformerCompassRecord, ScheduleEventRecord, FieldAttendanceRecord,
  QuranProgressRecord, MutunProgressRecord, CurriculumCourse, CurriculumLesson, YouthLessonMastery,
  AcademicProfile, ExamResult, WeeklyStudyPlan, AdminRolesTask, EducatorFollowupRecord, YouthGrowthRecord,
  AppNotification, BadgeProgress, BrotherhoodCompanion, BrotherhoodInteraction, Certificate, LinkedStudent, ParentMessage,
  ParentStudentLink, RewardItem, RewardRedemption, ShariaQuestion, StudentSummary,
  CareNote, HierarchyAssignment, HierarchySnapshot, YouthVentingQuestion
} from "../types";
import type { SyncOperation } from "./operations";
import { onlyOwned } from "./ownership";

export interface SyncJob {
  id?: number;
  method: "POST" | "PATCH" | "DELETE";
  url: string;
  payload: Record<string, unknown>;
  queuedAt: string;
  ownerId: string | null;
  batchOperation?: SyncOperation;
}

class IshraqaDatabase extends Dexie {
  users!: EntityTable<User, "id">;
  units!: EntityTable<Unit, "id">;
  stages!: EntityTable<Stage, "id">;
  meetings!: EntityTable<Meeting, "id">;
  attendance!: EntityTable<Attendance, "id">;
  evaluations!: EntityTable<Evaluation, "id">;
  points!: EntityTable<PointsEntry, "id">;
  dropoutAlerts!: EntityTable<DropoutAlert, "id">;
  domains!: EntityTable<Domain, "id">;
  cached_zad!: EntityTable<ZadDailyItem, "id">;
  zadCompletions!: EntityTable<ZadCompletion, "id">;
  resources!: EntityTable<EducationalResource, "id">;
  reviewLogs!: EntityTable<ReviewLog, "id">;
  dailyWorship!: EntityTable<DailyWorshipRecord, "id">;
  reformerCompass!: EntityTable<ReformerCompassRecord, "id">;
  scheduleEvents!: EntityTable<ScheduleEventRecord, "id">;
  fieldAttendance!: EntityTable<FieldAttendanceRecord, "id">;
  quranProgress!: EntityTable<QuranProgressRecord, "id">;
  mutunProgress!: EntityTable<MutunProgressRecord, "id">;
  curriculumCourses!: EntityTable<CurriculumCourse, "id">;
  curriculumLessons!: EntityTable<CurriculumLesson, "id">;
  lessonMastery!: EntityTable<YouthLessonMastery, "id">;
  academicProfiles!: EntityTable<AcademicProfile, "id">;
  examResults!: EntityTable<ExamResult, "id">;
  weeklyStudyPlans!: EntityTable<WeeklyStudyPlan, "id">;
  adminRolesTasks!: EntityTable<AdminRolesTask, "id">;
  educatorFollowupRecords!: EntityTable<EducatorFollowupRecord, "id">;
  youthGrowthRecords!: EntityTable<YouthGrowthRecord, "id">;
  brotherhoodInteractions!: EntityTable<BrotherhoodInteraction, "id">;
  brotherhoodCompanions!: EntityTable<BrotherhoodCompanion, "id">;
  badges!: EntityTable<BadgeProgress, "id">;
  rewards!: EntityTable<RewardItem, "id">;
  rewardRedemptions!: EntityTable<RewardRedemption, "id">;
  shariaQuestions!: EntityTable<ShariaQuestion, "id">;
  parentLinks!: EntityTable<ParentStudentLink, "id">;
  linkedStudents!: EntityTable<LinkedStudent, "id">;
  parentMessages!: EntityTable<ParentMessage, "id">;
  parentSummaries!: EntityTable<StudentSummary, "id">;
  appNotifications!: EntityTable<AppNotification, "id">;
  certificates!: EntityTable<Certificate, "id">;
  careNotes!: EntityTable<CareNote, "id">;
  hierarchyAssignments!: EntityTable<HierarchyAssignment, "id">;
  hierarchySnapshots!: EntityTable<HierarchySnapshot, "id">;
  ventingQuestions!: EntityTable<YouthVentingQuestion, "id">;
  sync_queue!: EntityTable<SyncJob, "id">;

  constructor() {
    super("ishraqa_offline");
    this.version(1).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      sync_queue: "++id, method, url, queuedAt"
    });
    this.version(2).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    }).upgrade((transaction) =>
      transaction.table("sync_queue").toCollection().modify((job: SyncJob) => { job.ownerId = null; })
    );
    this.version(3).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
    this.version(4).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      cached_zad: "id, target_date, domain_id, stage_id, content_type, status",
      zadCompletions: "id, user_id, zad_item_id, is_completed, is_favorite, status",
      resources: "id, domain_id, stage_id, resource_type, status",
      reviewLogs: "id, target_type, target_id, reviewer_id, created_at",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
    this.version(5).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      cached_zad: "id, target_date, domain_id, stage_id, content_type, status",
      zadCompletions: "id, user_id, zad_item_id, is_completed, is_favorite, status",
      resources: "id, domain_id, stage_id, resource_type, status",
      reviewLogs: "id, target_type, target_id, reviewer_id, created_at",
      dailyWorship: "id, user_id, log_date, status, updated_at",
      reformerCompass: "id, user_id, log_date, pillar, status",
      scheduleEvents: "id, org_unit_id, start_time, status",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
    this.version(6).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      cached_zad: "id, target_date, domain_id, stage_id, content_type, status",
      zadCompletions: "id, user_id, zad_item_id, is_completed, is_favorite, status",
      resources: "id, domain_id, stage_id, resource_type, status",
      reviewLogs: "id, target_type, target_id, reviewer_id, created_at",
      dailyWorship: "id, user_id, log_date, status, updated_at",
      reformerCompass: "id, user_id, log_date, pillar, status",
      scheduleEvents: "id, org_unit_id, start_time, event_type, is_exam_period, status",
      fieldAttendance: "id, session_id, youth_id, attendance_status, recorded_at, status",
      quranProgress: "id, youth_id, record_date, track_type, status",
      mutunProgress: "id, youth_id, matn_name, record_date, status",
      curriculumCourses: "id, track, stage_id, order_index, status",
      curriculumLessons: "id, course_id, order_index, status",
      lessonMastery: "id, youth_id, lesson_id, status",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
    this.version(7).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      cached_zad: "id, target_date, domain_id, stage_id, content_type, status",
      zadCompletions: "id, user_id, zad_item_id, is_completed, is_favorite, status",
      resources: "id, domain_id, stage_id, resource_type, status",
      reviewLogs: "id, target_type, target_id, reviewer_id, created_at",
      dailyWorship: "id, user_id, log_date, status, updated_at",
      reformerCompass: "id, user_id, log_date, pillar, status",
      scheduleEvents: "id, org_unit_id, start_time, event_type, is_exam_period, status",
      fieldAttendance: "id, session_id, youth_id, attendance_status, recorded_at, status",
      quranProgress: "id, youth_id, record_date, track_type, status",
      mutunProgress: "id, youth_id, matn_name, record_date, status",
      curriculumCourses: "id, track, stage_id, order_index, status",
      curriculumLessons: "id, course_id, order_index, status",
      lessonMastery: "id, youth_id, lesson_id, status",
      academicProfiles: "id, user_id, exam_mode_active, updated_at",
      examResults: "id, user_id, subject, exam_date",
      weeklyStudyPlans: "id, user_id, week_start, exam_mode_active",
      adminRolesTasks: "id, youth_id, assigned_by, due_date, completion_status",
      educatorFollowupRecords: "id, educator_id, supervisor_id, session_date, confidentiality_level",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
    this.version(8).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      cached_zad: "id, target_date, domain_id, stage_id, content_type, status",
      zadCompletions: "id, user_id, zad_item_id, is_completed, is_favorite, status",
      resources: "id, domain_id, stage_id, resource_type, status",
      reviewLogs: "id, target_type, target_id, reviewer_id, created_at",
      dailyWorship: "id, user_id, log_date, status, updated_at",
      reformerCompass: "id, user_id, log_date, pillar, status",
      scheduleEvents: "id, org_unit_id, start_time, event_type, is_exam_period, status",
      fieldAttendance: "id, session_id, youth_id, attendance_status, recorded_at, status",
      quranProgress: "id, youth_id, record_date, track_type, status",
      mutunProgress: "id, youth_id, matn_name, record_date, status",
      curriculumCourses: "id, track, stage_id, order_index, status",
      curriculumLessons: "id, course_id, order_index, status",
      lessonMastery: "id, youth_id, lesson_id, status",
      academicProfiles: "id, user_id, exam_mode_active, updated_at",
      examResults: "id, user_id, subject, exam_date",
      weeklyStudyPlans: "id, user_id, week_start, exam_mode_active",
      adminRolesTasks: "id, youth_id, assigned_by, due_date, completion_status",
      educatorFollowupRecords: "id, educator_id, supervisor_id, session_date, confidentiality_level",
      youthGrowthRecords: "id, youth_id, track, achieved_on",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
    this.version(9).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      cached_zad: "id, target_date, domain_id, stage_id, content_type, status",
      zadCompletions: "id, user_id, zad_item_id, is_completed, is_favorite, status",
      resources: "id, domain_id, stage_id, resource_type, status",
      reviewLogs: "id, target_type, target_id, reviewer_id, created_at",
      dailyWorship: "id, user_id, log_date, status, updated_at",
      reformerCompass: "id, user_id, log_date, pillar, status",
      scheduleEvents: "id, org_unit_id, start_time, event_type, is_exam_period, status",
      fieldAttendance: "id, session_id, youth_id, attendance_status, recorded_at, status",
      quranProgress: "id, youth_id, record_date, track_type, status",
      mutunProgress: "id, youth_id, matn_name, record_date, status",
      curriculumCourses: "id, track, stage_id, order_index, status",
      curriculumLessons: "id, course_id, order_index, status",
      lessonMastery: "id, youth_id, lesson_id, status",
      academicProfiles: "id, user_id, exam_mode_active, updated_at",
      examResults: "id, user_id, subject, exam_date",
      weeklyStudyPlans: "id, user_id, week_start, exam_mode_active",
      adminRolesTasks: "id, youth_id, assigned_by, due_date, completion_status",
      educatorFollowupRecords: "id, educator_id, supervisor_id, session_date, confidentiality_level",
      youthGrowthRecords: "id, youth_id, track, achieved_on",
      brotherhoodInteractions: "id, sender_id, receiver_id, interaction_type, is_resolved, created_at, cache_owner_id",
      brotherhoodCompanions: "id, unit_id, role, cache_owner_id",
      badges: "id, track, threshold_points",
      rewards: "id, status, category, point_cost",
      rewardRedemptions: "id, user_id, status, created_at, cache_owner_id",
      shariaQuestions: "id, review_status, submitted_by, created_at, cache_owner_id",
      parentLinks: "id, parent_id, student_id, status, cache_owner_id",
      linkedStudents: "id, link_id, cache_owner_id",
      parentMessages: "id, student_id, parent_id, created_at, cache_owner_id",
      parentSummaries: "id, cache_owner_id",
      appNotifications: "id, is_read, created_at, cache_owner_id",
      certificates: "id, user_id, created_at, cache_owner_id",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
    this.version(10).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      cached_zad: "id, target_date, domain_id, stage_id, content_type, status",
      zadCompletions: "id, user_id, zad_item_id, is_completed, is_favorite, status",
      resources: "id, domain_id, stage_id, resource_type, status",
      reviewLogs: "id, target_type, target_id, reviewer_id, created_at",
      dailyWorship: "id, user_id, log_date, status, updated_at",
      reformerCompass: "id, user_id, log_date, pillar, status",
      scheduleEvents: "id, org_unit_id, start_time, event_type, is_exam_period, status",
      fieldAttendance: "id, session_id, youth_id, attendance_status, recorded_at, status",
      quranProgress: "id, youth_id, record_date, track_type, status",
      mutunProgress: "id, youth_id, matn_name, record_date, status",
      curriculumCourses: "id, track, stage_id, order_index, status",
      curriculumLessons: "id, course_id, order_index, status",
      lessonMastery: "id, youth_id, lesson_id, status",
      academicProfiles: "id, user_id, exam_mode_active, updated_at",
      examResults: "id, user_id, subject, exam_date",
      weeklyStudyPlans: "id, user_id, week_start, exam_mode_active",
      adminRolesTasks: "id, youth_id, assigned_by, due_date, completion_status",
      educatorFollowupRecords: "id, educator_id, supervisor_id, session_date, confidentiality_level",
      youthGrowthRecords: "id, youth_id, track, achieved_on",
      brotherhoodInteractions: "id, sender_id, receiver_id, interaction_type, is_resolved, created_at, cache_owner_id",
      brotherhoodCompanions: "id, unit_id, role, cache_owner_id",
      badges: "id, track, threshold_points",
      rewards: "id, status, category, point_cost",
      rewardRedemptions: "id, user_id, status, created_at, cache_owner_id",
      shariaQuestions: "id, review_status, submitted_by, created_at, cache_owner_id",
      parentLinks: "id, parent_id, student_id, status, cache_owner_id",
      linkedStudents: "id, link_id, cache_owner_id",
      parentMessages: "id, student_id, parent_id, created_at, cache_owner_id",
      parentSummaries: "id, cache_owner_id",
      appNotifications: "id, is_read, created_at, cache_owner_id",
      certificates: "id, user_id, created_at, cache_owner_id",
      careNotes: "id, unit_id, sender_id, recipient_id, status, created_at, cache_owner_id",
      hierarchyAssignments: "id, unit_id, user_id, cache_owner_id",
      hierarchySnapshots: "id, cache_owner_id",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
    this.version(11).stores({
      users: "id, full_name, email, role, unit_id, stage_id, status",
      units: "id, name, unit_type, parent_id, supervisor_id, status",
      stages: "id, name, order_index, status",
      meetings: "id, unit_id, domain_id, meeting_date, status",
      attendance: "id, session_id, user_id, attendance_status, recorded_at, status",
      evaluations: "id, user_id, evaluator_id, domain_id, evaluated_at, status",
      points: "id, user_id, reference_id, created_at, status",
      dropoutAlerts: "id, user_id, status, alert_type",
      domains: "id, name, order_index",
      cached_zad: "id, target_date, domain_id, stage_id, content_type, status",
      zadCompletions: "id, user_id, zad_item_id, is_completed, is_favorite, status",
      resources: "id, domain_id, stage_id, resource_type, status",
      reviewLogs: "id, target_type, target_id, reviewer_id, created_at",
      dailyWorship: "id, user_id, log_date, status, updated_at",
      reformerCompass: "id, user_id, log_date, pillar, status",
      scheduleEvents: "id, org_unit_id, start_time, event_type, is_exam_period, status",
      fieldAttendance: "id, session_id, youth_id, attendance_status, recorded_at, status",
      quranProgress: "id, youth_id, record_date, track_type, status",
      mutunProgress: "id, youth_id, matn_name, record_date, status",
      curriculumCourses: "id, track, stage_id, order_index, status",
      curriculumLessons: "id, course_id, order_index, status",
      lessonMastery: "id, youth_id, lesson_id, status",
      academicProfiles: "id, user_id, exam_mode_active, updated_at",
      examResults: "id, user_id, subject, exam_date",
      weeklyStudyPlans: "id, user_id, week_start, exam_mode_active",
      adminRolesTasks: "id, youth_id, assigned_by, due_date, completion_status",
      educatorFollowupRecords: "id, educator_id, supervisor_id, session_date, confidentiality_level",
      youthGrowthRecords: "id, youth_id, track, achieved_on",
      brotherhoodInteractions: "id, sender_id, receiver_id, interaction_type, is_resolved, created_at, cache_owner_id",
      brotherhoodCompanions: "id, unit_id, role, cache_owner_id",
      badges: "id, track, threshold_points",
      rewards: "id, status, category, point_cost",
      rewardRedemptions: "id, user_id, status, created_at, cache_owner_id",
      shariaQuestions: "id, review_status, submitted_by, created_at, cache_owner_id",
      parentLinks: "id, parent_id, student_id, status, cache_owner_id",
      linkedStudents: "id, link_id, cache_owner_id",
      parentMessages: "id, student_id, parent_id, created_at, cache_owner_id",
      parentSummaries: "id, cache_owner_id",
      appNotifications: "id, is_read, created_at, cache_owner_id",
      certificates: "id, user_id, created_at, cache_owner_id",
      careNotes: "id, unit_id, sender_id, recipient_id, status, created_at, cache_owner_id",
      hierarchyAssignments: "id, unit_id, user_id, cache_owner_id",
      hierarchySnapshots: "id, cache_owner_id",
      ventingQuestions: "id, client_sync_id, status, category, created_at, cache_owner_id",
      sync_queue: "++id, method, url, queuedAt, ownerId"
    });
}
}

export const db = new IshraqaDatabase();

export async function savePhaseThreeCollection(
  table: "cached_zad" | "zadCompletions" | "resources" | "reviewLogs",
  records: Array<ZadDailyItem | ZadCompletion | EducationalResource | ReviewLog>
): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ²ط·آ¸أ¢â‚¬آ¦ ط·آ·ط¹آ¾ط·آ·ط¢آ³ط·آ·ط¢آ¬ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬â€چ ط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ¯ط·آ·ط¢آ®ط·آ¸ط«â€ ط·آ¸أ¢â‚¬â€چ ط·آ¸أ¢â‚¬â€چط·آ·ط¹آ¾ط·آ·ط¢آ®ط·آ·ط¢آ²ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬آ  ط·آ·ط¢آ¨ط·آ¸ط¸آ¹ط·آ·ط¢آ§ط·آ¸أ¢â‚¬آ ط·آ·ط¢آ§ط·آ·ط¹آ¾ ط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ¹ط·آ¸أ¢â‚¬آ¦ط·آ¸أ¢â‚¬â€چ ط·آ·ط¢آ¯ط·آ¸ط«â€ ط·آ¸أ¢â‚¬آ  ط·آ·ط¢آ§ط·آ·ط¹آ¾ط·آ·ط¢آµط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چ");
  if (table === "zadCompletions") {
    const pending = await db.sync_queue.toArray();
    const pendingIds = new Set(
      pending.flatMap((job) =>
        job.ownerId === ownerId && job.batchOperation?.entity === "zad_completion"
          ? [job.batchOperation.operation_id] : []
      )
    );
    const local = (await db.zadCompletions.toArray()).filter((item) => pendingIds.has(item.id));
    await db.transaction("rw", db.zadCompletions, async () => {
      await db.zadCompletions.clear();
      await db.zadCompletions.bulkPut(
        [...records as ZadCompletion[], ...local].map((item) => ({ ...item, cache_owner_id: ownerId }))
      );
    });
  } else if (table === "cached_zad") {
    await db.transaction("rw", db.cached_zad, async () => {
      await db.cached_zad.clear();
      await db.cached_zad.bulkPut((records as ZadDailyItem[]).map((item) => ({ ...item, cache_owner_id: ownerId })));
    });
  } else if (table === "resources") {
    await db.transaction("rw", db.resources, async () => {
      await db.resources.clear();
      await db.resources.bulkPut((records as EducationalResource[]).map((item) => ({ ...item, cache_owner_id: ownerId })));
    });
  } else {
    await db.transaction("rw", db.reviewLogs, async () => {
      await db.reviewLogs.clear();
      await db.reviewLogs.bulkPut((records as ReviewLog[]).map((item) => ({ ...item, cache_owner_id: ownerId })));
    });
  }
}

export async function readCachedPhaseThreeData(): Promise<{
  items: ZadDailyItem[];
  completions: ZadCompletion[];
  resources: EducationalResource[];
  reviews: ReviewLog[];
}> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  const [items, completions, resources, reviews] = await Promise.all([
    db.cached_zad.toArray(),
    db.zadCompletions.toArray(),
    db.resources.toArray(),
    db.reviewLogs.toArray(),
  ]);
  return {
    items: onlyOwned(items, ownerId),
    completions: onlyOwned(completions, ownerId),
    resources: onlyOwned(resources, ownerId),
    reviews: onlyOwned(reviews, ownerId),
  };
}

export async function saveCachedCollection<T extends User | Unit | Stage>(
  table: "users" | "units" | "stages",
  records: T[]
): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ²ط·آ¸أ¢â‚¬آ¦ ط·آ·ط¹آ¾ط·آ·ط¢آ³ط·آ·ط¢آ¬ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬â€چ ط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ¯ط·آ·ط¢آ®ط·آ¸ط«â€ ط·آ¸أ¢â‚¬â€چ ط·آ¸أ¢â‚¬â€چط·آ·ط¹آ¾ط·آ·ط¢آ®ط·آ·ط¢آ²ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬آ  ط·آ·ط¢آ¨ط·آ¸ط¸آ¹ط·آ·ط¢آ§ط·آ¸أ¢â‚¬آ ط·آ·ط¢آ§ط·آ·ط¹آ¾ ط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ¹ط·آ¸أ¢â‚¬آ¦ط·آ¸أ¢â‚¬â€چ ط·آ·ط¢آ¯ط·آ¸ط«â€ ط·آ¸أ¢â‚¬آ  ط·آ·ط¢آ§ط·آ·ط¹آ¾ط·آ·ط¢آµط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چ");
  await db.transaction("rw", db.users, db.units, db.stages, async () => {
    if (table === "users") {
      await db.users.clear();
      await db.users.bulkPut((records as User[]).map((item) => ({ ...item, cache_owner_id: ownerId })));
    } else if (table === "units") {
      await db.units.clear();
      await db.units.bulkPut((records as Unit[]).map((item) => ({ ...item, cache_owner_id: ownerId })));
    } else {
      await db.stages.clear();
      await db.stages.bulkPut((records as Stage[]).map((item) => ({ ...item, cache_owner_id: ownerId })));
    }
  });
}

export async function saveActivityCollection<T extends Meeting | Attendance | Evaluation | PointsEntry | DropoutAlert | Domain>(
  table: "meetings" | "attendance" | "evaluations" | "points" | "dropoutAlerts" | "domains",
  records: T[]
): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ²ط·آ¸أ¢â‚¬آ¦ ط·آ·ط¹آ¾ط·آ·ط¢آ³ط·آ·ط¢آ¬ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬â€چ ط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ¯ط·آ·ط¢آ®ط·آ¸ط«â€ ط·آ¸أ¢â‚¬â€چ ط·آ¸أ¢â‚¬â€چط·آ·ط¹آ¾ط·آ·ط¢آ®ط·آ·ط¢آ²ط·آ¸ط¸آ¹ط·آ¸أ¢â‚¬آ  ط·آ·ط¢آ¨ط·آ¸ط¸آ¹ط·آ·ط¢آ§ط·آ¸أ¢â‚¬آ ط·آ·ط¢آ§ط·آ·ط¹آ¾ ط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چط·آ·ط¢آ¹ط·آ¸أ¢â‚¬آ¦ط·آ¸أ¢â‚¬â€چ ط·آ·ط¢آ¯ط·آ¸ط«â€ ط·آ¸أ¢â‚¬آ  ط·آ·ط¢آ§ط·آ·ط¹آ¾ط·آ·ط¢آµط·آ·ط¢آ§ط·آ¸أ¢â‚¬â€چ");
  const pending = await db.sync_queue.toArray();
  const entityByTable = {
    meetings: "session",
    attendance: "attendance",
    evaluations: "evaluation",
    points: "points",
    dropoutAlerts: null,
    domains: null
  } as const;
  const pendingIds = new Set(
    pending.flatMap((job) =>
      job.ownerId === ownerId && job.batchOperation?.entity === entityByTable[table]
        ? [job.batchOperation.operation_id] : []
    )
  );
  const stores = [db.meetings, db.attendance, db.evaluations, db.points, db.dropoutAlerts, db.domains];
  await db.transaction("rw", stores, async () => {
    if (table === "meetings") {
      const local = (await db.meetings.toArray()).filter((item) => pendingIds.has(item.id));
      await db.meetings.clear();
      await db.meetings.bulkPut([...records as Meeting[], ...local].map((item) => ({ ...item, cache_owner_id: ownerId })));
    } else if (table === "attendance") {
      const local = (await db.attendance.toArray()).filter((item) => pendingIds.has(item.id));
      await db.attendance.clear();
      await db.attendance.bulkPut([...records as Attendance[], ...local].map((item) => ({ ...item, cache_owner_id: ownerId })));
    } else if (table === "evaluations") {
      const local = (await db.evaluations.toArray()).filter((item) => pendingIds.has(item.id));
      await db.evaluations.clear();
      await db.evaluations.bulkPut([...records as Evaluation[], ...local].map((item) => ({ ...item, cache_owner_id: ownerId })));
    } else if (table === "points") {
      const local = (await db.points.toArray()).filter((item) => pendingIds.has(item.id));
      await db.points.clear();
      await db.points.bulkPut([...records as PointsEntry[], ...local].map((item) => ({ ...item, cache_owner_id: ownerId })));
    } else if (table === "dropoutAlerts") {
      await db.dropoutAlerts.clear();
      await db.dropoutAlerts.bulkPut((records as DropoutAlert[]).map((item) => ({ ...item, cache_owner_id: ownerId })));
    } else {
      await db.domains.clear();
      await db.domains.bulkPut((records as Domain[]).map((item) => ({ ...item, cache_owner_id: ownerId })));
    }
  });
}

export interface CachedPhaseTwoData {
  meetings: Meeting[];
  attendance: Attendance[];
  evaluations: Evaluation[];
  points: PointsEntry[];
  dropoutAlerts: DropoutAlert[];
  domains: Domain[];
  leaderboard: Array<{ user_id: string; full_name: string; unit_id: string | null; points: number }>;
  stats: DashboardStats;
}

export async function readCachedPhaseTwoData(): Promise<CachedPhaseTwoData> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  const [meetings, attendance, evaluations, points, dropoutAlerts, domains, users, units, stages] = await Promise.all([
    db.meetings.toArray(), db.attendance.toArray(), db.evaluations.toArray(), db.points.toArray(),
    db.dropoutAlerts.toArray(), db.domains.toArray(), db.users.toArray(), db.units.toArray(), db.stages.toArray()
  ]);
  const scopedMeetings = onlyOwned(meetings, ownerId);
  const scopedAttendance = onlyOwned(attendance, ownerId);
  const scopedEvaluations = onlyOwned(evaluations, ownerId);
  const scopedPoints = onlyOwned(points, ownerId);
  const scopedAlerts = onlyOwned(dropoutAlerts, ownerId);
  const scopedDomains = onlyOwned(domains, ownerId);
  const scopedUsers = onlyOwned(users, ownerId);
  const scopedUnits = onlyOwned(units, ownerId);
  const scopedStages = onlyOwned(stages, ownerId);
  const totals = new Map<string, number>();
  for (const entry of scopedPoints.filter((item) => item.status === "active")) {
    totals.set(entry.user_id, (totals.get(entry.user_id) ?? 0) + entry.points);
  }
  const leaderboard = scopedUsers.filter((user) => user.role === "youth").map((user) => ({
    user_id: user.id, full_name: user.full_name, unit_id: user.unit_id, points: totals.get(user.id) ?? 0
  })).sort((left, right) => right.points - left.points || left.full_name.localeCompare(right.full_name));
  return {
    meetings: scopedMeetings,
    attendance: scopedAttendance,
    evaluations: scopedEvaluations,
    points: scopedPoints,
    dropoutAlerts: scopedAlerts,
    domains: scopedDomains,
    leaderboard,
    stats: {
      users_total: scopedUsers.filter((item) => item.status === "active").length,
      youth_total: scopedUsers.filter((item) => item.status === "active" && item.role === "youth").length,
      educators_total: scopedUsers.filter((item) => item.status === "active" && item.role === "educator").length,
      units_total: scopedUnits.filter((item) => item.status === "active").length,
      stages_total: scopedStages.filter((item) => item.status === "active").length
    }
  };
}
