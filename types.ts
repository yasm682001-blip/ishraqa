export type Role =
  | "super_admin"
  | "general_supervisor"
  | "sector_supervisor"
  | "branch_supervisor"
  | "educator"
  | "content_editor"
  | "sharia_reviewer"
  | "youth"
  | "parent";

export interface User {
  id: string;
  full_name: string;
  email: string;
  username?: string | null;
  phone: string | null;
  guardian_phone?: string | null;
  role: Role;
  unit_id: string | null;
  stage_id: string | null;
  stage?: "preparatory" | "secondary" | "university" | "graduate" | null;
  birth_date: string | null;
  link_code: string | null;
  avatar_url: string | null;
  status: "active" | "pending" | "archived";
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface PendingUser extends User {
  matching_parent_account: boolean;
}

export interface Unit {
  id: string;
  name: string;
  unit_type: "sector" | "branch" | "group";
  parent_id: string | null;
  supervisor_id: string | null;
  educator_id?: string | null;
  status: "active" | "archived";
  cache_owner_id?: string;
}

export interface HierarchyAssignment {
  id: string;
  unit_id: string;
  user_id: string;
  user_name: string;
  user_role: Role;
  created_at: string;
  cache_owner_id?: string;
}

export interface HierarchyUnit extends Unit {
  supervisor_name: string | null;
  educator_name: string | null;
  group_count: number;
  educator_count: number;
  youth_count: number;
}

export interface HierarchySummary {
  scope_label: string;
  groups_total: number;
  educators_total: number;
  youth_total: number;
  units: HierarchyUnit[];
  assignments: HierarchyAssignment[];
  cache_owner_id?: string;
}

export interface HierarchySnapshot extends HierarchySummary {
  id: string;
}

export type CareNoteCategory = "repeated_absence" | "academic_decline" | "educational_support" | "other";
export type CareNotePriority = "low" | "normal" | "high";
export type CareNoteStatus = "open" | "in_progress" | "resolved";

export interface CareNote {
  id: string;
  unit_id: string;
  unit_name: string;
  youth_id: string | null;
  youth_name: string | null;
  sender_id: string;
  sender_name: string;
  recipient_id: string;
  recipient_name: string;
  category: CareNoteCategory;
  priority: CareNotePriority;
  title: string;
  message: string;
  status: CareNoteStatus;
  resolution_note: string | null;
  resolved_at: string | null;
  created_at: string;
  cache_owner_id?: string;
}

export interface Stage {
  id: string;
  name: string;
  description: string | null;
  order_index: number;
  status: "active" | "archived";
  cache_owner_id?: string;
}

export interface DashboardStats {
  users_total: number;
  youth_total: number;
  educators_total: number;
  units_total: number;
  stages_total: number;
}

export type PrayerStatus = "mosque" | "on_time" | "late" | "missed";

export interface DailyWorshipRecord {
  id: string;
  user_id: string;
  log_date: string;
  fajr: PrayerStatus;
  dhuhr: PrayerStatus;
  asr: PrayerStatus;
  maghrib: PrayerStatus;
  isha: PrayerStatus;
  duha: boolean;
  rawatib: boolean;
  witr_qiyam: boolean;
  morning_adhkar: boolean;
  evening_adhkar: boolean;
  quran_wird: string | null;
  custom_deeds: string[];
  private_reflection: string | null;
  share_with_mentor: boolean;
  device_id?: string | null;
  sync_version: number;
  status?: "active" | "archived";
  created_at?: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface ReformerCompassRecord {
  id: string;
  user_id: string;
  log_date: string;
  pillar: "self_righteousness" | "reforming_others";
  category: "dawah" | "helping_peer" | "volunteering" | "reconciliation" | "home_harmony";
  title: string;
  impact_details: string | null;
  verified_by: string | null;
  sync_version: number;
  created_at: string;
  updated_at?: string;
  status?: "active" | "archived";
  cache_owner_id?: string;
}

export interface AcademicProfile {
  id: string;
  user_id: string;
  school_name: string | null;
  academic_stage: string;
  major: string | null;
  goal_for_season: string | null;
  exam_mode_active: boolean;
  notes: string | null;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface ExamResult {
  id: string;
  user_id: string;
  subject: string;
  exam_name: string | null;
  score: number;
  max_score: number;
  exam_date: string;
  notes: string | null;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface WeeklyStudyPlan {
  id: string;
  user_id: string;
  week_start: string;
  plan_json: string;
  exam_mode_active: boolean;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export type AdminTaskStatus = "pending" | "in_progress" | "completed";

export interface AdminRolesTask {
  id: string;
  youth_id: string;
  assigned_by: string;
  role_title: string;
  task_description: string;
  due_date: string | null;
  completion_status: AdminTaskStatus;
  discipline_score: number | null;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface YouthGrowthRecord {
  id: string;
  youth_id: string;
  track: "intellectual_cultural" | "transactions_acumen" | "personal_skills";
  title: string;
  details: string | null;
  achieved_on: string;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface EducatorFollowupRecord {
  id: string;
  educator_id: string;
  supervisor_id: string;
  session_date: string;
  self_balance_notes: string | null;
  training_needs: string | null;
  group_challenges: string | null;
  action_plan: string | null;
  confidentiality_level: "supervisor" | "shared";
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface ScheduleEventRecord {
  id: string;
  org_unit_id: string;
  title: string;
  event_type: string;
  start_time: string;
  end_time: string;
  required_tools_json: string;
  is_exam_period: boolean;
  status?: "active" | "archived";
  created_at?: string;
  updated_at?: string;
  sync_version?: number;
  cache_owner_id?: string;
}

export type FieldAttendanceStatus = "present_on_time" | "present_late" | "excused" | "absent";

export interface FieldAttendanceRecord {
  id: string;
  session_id: string;
  youth_id: string;
  educator_id: string;
  attendance_status: FieldAttendanceStatus;
  mosque_commitment: boolean;
  tools_ready: string[];
  uniform_compliant: boolean;
  notes: string | null;
  recorded_at: string;
  youth_full_name?: string | null;
  status: "active" | "archived";
  sync_version: number;
  cache_owner_id?: string;
}

export type QuranTrackType = "new_hifz" | "near_revision" | "far_revision";
export type MasteryStatus = "needs_review" | "in_progress" | "mastered";

export interface QuranProgressRecord {
  id: string;
  youth_id: string;
  educator_id: string;
  record_date: string;
  surah_name: string;
  from_ayah: number;
  to_ayah: number;
  juz_number: number | null;
  track_type: QuranTrackType;
  tajweed_score: number | null;
  mastery_status: MasteryStatus;
  notes: string | null;
  status: "active" | "archived";
  sync_version: number;
  cache_owner_id?: string;
}

export interface MutunProgressRecord {
  id: string;
  youth_id: string;
  educator_id: string;
  record_date: string;
  matn_name: string;
  chapter_title: string | null;
  from_line: number | null;
  to_line: number | null;
  memorized: boolean;
  understood: boolean;
  recitation_passed: boolean;
  notes: string | null;
  status: "active" | "archived";
  sync_version: number;
  cache_owner_id?: string;
}

export type CurriculumTrack =
  | "aqeedah"
  | "seerah"
  | "fiqh"
  | "tafseer"
  | "hadith"
  | "intellectual_cultural"
  | "transactions_acumen"
  | "personal_skills";

export interface CurriculumCourse {
  id: string;
  title: string;
  track: CurriculumTrack;
  description: string | null;
  stage_id: string | null;
  educator_guide: Record<string, unknown>;
  order_index: number;
  status: "active" | "archived";
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface CurriculumLesson {
  id: string;
  course_id: string;
  title: string;
  description: string | null;
  daily_benefit: string | null;
  content: string | null;
  educator_guide: Record<string, unknown>;
  order_index: number;
  status: "active" | "archived";
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface YouthLessonMastery {
  id: string;
  youth_id: string;
  lesson_id: string;
  attended: boolean;
  summary_text: string | null;
  practical_application: string | null;
  educator_approved: boolean;
  status: "active" | "archived";
  updated_at: string;
  cache_owner_id?: string;
}

export interface PhaseOneDashboard {
  worship: {
    logged_users: number;
    prayers_recorded: number;
    prayer_total: number;
    deeds_done: number;
    deeds_total: number;
    completion_rate: number;
    today_log: DailyWorshipRecord | null;
  };
  compass: {
    self_righteousness: number;
    reforming_others: number;
    recent: Array<{ id: string; title: string; pillar: ReformerCompassRecord["pillar"]; log_date: string }>;
  };
  upcoming_events: ScheduleEventRecord[];
}

export type MeetingType = "weekly" | "lesson" | "sports" | "trip" | "course";
export type AttendanceStatus = "present" | "late" | "excused" | "absent";

export interface Domain {
  id: string;
  name: string;
  order_index: number;
  cache_owner_id?: string;
}

export interface Meeting {
  id: string;
  unit_id: string;
  domain_id: string;
  title: string;
  meeting_type: MeetingType;
  meeting_date: string;
  start_time: string;
  end_time: string;
  supervisor_id: string;
  status: string;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface Attendance {
  id: string;
  session_id: string;
  user_id: string;
  attendance_status: AttendanceStatus;
  educator_notes: string | null;
  recorded_at: string;
  status: string;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface Evaluation {
  id: string;
  user_id: string;
  evaluator_id: string;
  domain_id: string;
  period: "weekly" | "monthly";
  score: number;
  notes: string | null;
  strengths: string | null;
  improvements: string | null;
  evaluated_at: string;
  status: string;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface PointsEntry {
  id: string;
  user_id: string;
  points: number;
  track?: "worship_mosque" | "quran_sciences" | "academic_admin" | "brotherhood_compass" | "general";
  reason: string;
  reference_id: string | null;
  status: string;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface DropoutAlert {
  id: string;
  user_id: string;
  alert_type: "absence_streak" | "low_attendance";
  reason: string;
  attendance_rate: number | null;
  consecutive_absences: number;
  status: "new" | "contacted" | "resolved";
  contacted_at: string | null;
  contact_notes: string | null;
  created_at: string;
  cache_owner_id?: string;
}

export interface LeaderboardEntry {
  user_id: string;
  full_name: string;
  unit_id: string | null;
  points: number;
}

export type ZadContentType =
  | "ayah"
  | "hadith"
  | "educational_benefit"
  | "reflection_question"
  | "daily_challenge"
  | "reading_treasure"
  | "story_stance";
export type ApprovalStatus = "draft" | "pending_review" | "approved" | "scheduled" | "archived";
export type ResourceType = "article" | "pdf" | "video" | "educator_guide" | "activity_plan";

export interface ZadDailyItem {
  id: string;
  target_date: string;
  domain_id: string;
  stage_id: string | null;
  content_type: ZadContentType;
  title: string;
  main_text: string;
  explanation: string | null;
  practical_application: string | null;
  verified_source: string | null;
  hadith_grade: string | null;
  points_reward: number;
  status: ApprovalStatus;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface ZadCompletion {
  id: string;
  user_id: string;
  zad_item_id: string;
  reflection_answer: string | null;
  share_with_educator: boolean;
  challenge_note: string | null;
  is_favorite: boolean;
  is_completed: boolean;
  completed_at: string | null;
  educator_verified: boolean;
  status: "active" | "archived";
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface EducationalResource {
  id: string;
  title: string;
  description: string | null;
  domain_id: string;
  stage_id: string | null;
  resource_type: ResourceType;
  external_url: string | null;
  storage_key: string | null;
  file_url: string | null;
  author: string | null;
  status: ApprovalStatus;
  created_at: string;
  updated_at: string;
  cache_owner_id?: string;
}

export interface ReviewLog {
  id: string;
  target_type: "zad_item" | "resource";
  target_id: string;
  reviewer_id: string;
  decision: "approved" | "needs_revision" | "rejected";
  notes: string | null;
  created_at: string;
  cache_owner_id?: string;
}

export interface ReportRow {
  unit_id: string;
  unit_name: string;
  youth_count: number;
  attendance_records: number;
  attendance_rate: number;
  zad_completions: number;
  zad_completion_rate: number;
  average_evaluation: number | null;
  dropout_alerts: number;
}

export type ParentLinkStatus = "pending" | "active" | "archived";
export type ParentRelationship = "أب" | "أم" | "ولي أمر";

export interface ParentStudentLink {
  id: string;
  parent_id: string;
  student_id: string;
  link_code: string;
  relationship: ParentRelationship;
  status: ParentLinkStatus;
  auto_linked?: boolean;
  created_at: string;
  parent_name?: string;
  cache_owner_id?: string;
}

export interface LinkedStudent {
  id: string;
  full_name: string;
  stage_id: string | null;
  unit_id: string | null;
  link_id: string;
  relationship: ParentRelationship;
  cache_owner_id?: string;
}

export interface ParentMessage {
  id: string;
  parent_id: string;
  educator_id: string;
  student_id: string;
  sender_id: string;
  message: string;
  is_absence_request: boolean;
  absence_date: string | null;
  is_read: boolean;
  created_at: string;
  cache_owner_id?: string;
}

export interface AppNotification {
  id: string;
  title: string;
  message: string;
  type: string;
  action_url: string | null;
  is_read: boolean;
  created_at: string;
  cache_owner_id?: string;
}

export interface Certificate {
  id: string;
  user_id: string;
  title: string;
  reason: string;
  issued_by: string;
  verification_code: string;
  created_at: string;
  status: string;
  cache_owner_id?: string;
}

export interface StudentSummary {
  id: string;
  full_name: string;
  stage_id: string | null;
  unit_id: string | null;
  attendance_rate: number;
  points_total: number;
  average_evaluation: number | null;
  zad_completed: number;
  zad_total: number;
  attendance: Array<{
    id: string;
    title: string;
    meeting_date: string;
    attendance_status: AttendanceStatus;
  }>;
  evaluations: Array<{
    id: string;
    domain_id: string;
    period: "weekly" | "monthly";
    score: number;
    notes: string | null;
    strengths: string | null;
    improvements: string | null;
    evaluated_at: string;
  }>;
  points: Array<{ id: string; points: number; reason: string; created_at: string }>;
  certificates: Certificate[];
  academic_profile?: {
    academic_stage: string;
    major: string | null;
    exam_mode_active: boolean;
    goal_for_season: string | null;
    average_exam_score?: number | null;
  } | null;
  quran_progress?: Array<{ surah_name: string; mastery_status: MasteryStatus; record_date: string }>;
  mutun_progress?: Array<{ matn_name: string; memorized: boolean; understood: boolean; recitation_passed: boolean; record_date: string }>;
  reformer_compass?: Array<{ title: string; category: ReformerCompassRecord["category"]; log_date: string }>;
  brotherhood_count?: number;
  cache_owner_id?: string;
}

export type BrotherhoodInteractionType = "dua" | "check_in" | "congrats" | "support_request";

export interface BrotherhoodCompanion {
  id: string;
  full_name: string;
  role: "youth" | "educator";
  unit_id: string | null;
  cache_owner_id?: string;
}

export interface BrotherhoodInteraction {
  id: string;
  sender_id: string;
  receiver_id: string;
  interaction_type: BrotherhoodInteractionType;
  message: string;
  is_resolved: boolean;
  created_at: string;
  updated_at?: string;
  cache_owner_id?: string;
}

export interface BadgeProgress {
  id: string;
  name: string;
  track: string;
  description: string;
  icon: string | null;
  threshold_points: number;
  track_points: number;
  earned: boolean;
  awarded_at: string | null;
  cache_owner_id?: string;
}

export interface GamificationSummary {
  user_id: string;
  total_points: number;
  track_points: Record<string, number>;
  badges: BadgeProgress[];
}

export interface RewardItem {
  id: string;
  title: string;
  description: string;
  category: string;
  point_cost: number;
  stock_remaining: number | null;
  status: string;
  created_at: string;
  cache_owner_id?: string;
}

export interface RewardRedemption {
  id: string;
  user_id: string;
  reward_id: string;
  reward_title: string;
  point_cost: number;
  status: "pending" | "approved" | "rejected";
  request_note: string | null;
  reviewed_by: string | null;
  reviewed_at: string | null;
  review_notes: string | null;
  created_at: string;
  cache_owner_id?: string;
}

export type ShariaReviewStatus = "pending_review" | "approved" | "needs_revision" | "rejected";

export interface ShariaQuestion {
  id: string;
  question: string;
  answer: string | null;
  domain_id: string | null;
  stage_id: string | null;
  submitted_by: string;
  reviewed_by: string | null;
  review_status: ShariaReviewStatus;
  review_notes: string | null;
  created_at: string;
  updated_at?: string;
  cache_owner_id?: string;
}

export interface ArchiveEntry {
  entity: string;
  id: string;
  title: string;
  status: string;
  created_at: string;
}
