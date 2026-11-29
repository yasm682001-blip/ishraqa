import type { EntityTable } from "dexie";
import { deviceHeaders } from "./device";
import { db } from "./offline/db";
import { enqueueMutation } from "./offline/syncEngine";
import type {
  AcademicProfile,
  AdminRolesTask,
  EducatorFollowupRecord,
  ExamResult,
  ReformerCompassRecord,
  User,
  WeeklyStudyPlan,
  YouthGrowthRecord,
} from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const tokenKey = "ishraqa_token";
const ownerKey = "ishraqa_user_id";

export interface PhaseThreeWorkspace {
  compass: ReformerCompassRecord[];
  profiles: AcademicProfile[];
  examResults: ExamResult[];
  studyPlans: WeeklyStudyPlan[];
  adminTasks: AdminRolesTask[];
  growthRecords: YouthGrowthRecord[];
  educatorFollowups: EducatorFollowupRecord[];
}

function currentOwner(): string {
  const ownerId = localStorage.getItem(ownerKey);
  if (!ownerId) throw new Error("يلزم تسجيل الدخول لاستخدام أدوات المرحلة الثالثة");
  return ownerId;
}

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || !navigator.onLine;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...deviceHeaders(),
      Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}`,
      ...(init?.headers ?? {}),
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? `تعذر تنفيذ الطلب (${response.status})`);
  }
  return await response.json() as T;
}

type CachedRecord = { id: string; cache_owner_id?: string };

async function cacheRecords<T extends CachedRecord>(table: EntityTable<T, "id">, records: T[]): Promise<void> {
  const ownerId = currentOwner();
  await table.bulkPut(records.map((record) => ({ ...record, cache_owner_id: ownerId })));
}

async function cachedRecords<T extends CachedRecord>(table: EntityTable<T, "id">): Promise<T[]> {
  const ownerId = currentOwner();
  return (await table.toArray()).filter((record) => record.cache_owner_id === ownerId);
}

async function loadList<T extends CachedRecord>(
  path: string,
  table: EntityTable<T, "id">,
): Promise<T[]> {
  try {
    const records = await request<T[]>(path);
    const ownerId = currentOwner();
    const [cached, jobs] = await Promise.all([
      cachedRecords(table),
      db.sync_queue.where("ownerId").equals(ownerId).toArray(),
    ]);
    const pendingIds = new Set(jobs.flatMap((job) => {
      const payloadId = job.payload.id;
      const pathParts = job.url.split("?")[0].split("/").filter(Boolean);
      const finalPart = pathParts.at(-1);
      const pathId = finalPart === "verify" ? pathParts.at(-2) : finalPart;
      return typeof payloadId === "string" ? [payloadId] : pathId ? [pathId] : [];
    }));
    await cacheRecords(table, records.filter((record) => !pendingIds.has(record.id)));
    const merged = new Map(records.map((record) => [record.id, record]));
    for (const record of cached) {
      if (pendingIds.has(record.id)) merged.set(record.id, record);
    }
    return [...merged.values()];
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    return cachedRecords(table);
  }
}

function queryFor(userId?: string, key = "user_id"): string {
  return userId ? `?${key}=${encodeURIComponent(userId)}` : "";
}

export async function loadPhaseThreeWorkspace(
  user: User,
  targetUserId?: string,
): Promise<PhaseThreeWorkspace> {
  const targetId = targetUserId ?? (user.role === "youth" ? user.id : undefined);
  const canLoadFollowups = [
    "super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator",
  ].includes(user.role);
  const [
    compass,
    profiles,
    examResults,
    studyPlans,
    adminTasks,
    growthRecords,
    educatorFollowups,
  ] = await Promise.all([
    loadList<ReformerCompassRecord>(
      `/api/v1/reformers-compass${queryFor(targetId)}`,
      db.reformerCompass,
    ),
    loadList<AcademicProfile>(
      `/api/v1/academic-profiles${queryFor(targetId)}`,
      db.academicProfiles,
    ),
    loadList<ExamResult>(`/api/v1/exam-results${queryFor(targetId)}`, db.examResults),
    loadList<WeeklyStudyPlan>(
      `/api/v1/weekly-study-plans${queryFor(targetId)}`,
      db.weeklyStudyPlans,
    ),
    loadList<AdminRolesTask>(
      `/api/v1/admin-roles-tasks${queryFor(targetId, "youth_id")}`,
      db.adminRolesTasks,
    ),
    loadList<YouthGrowthRecord>(
      `/api/v1/youth-growth-records${queryFor(targetId, "youth_id")}`,
      db.youthGrowthRecords,
    ),
    canLoadFollowups
      ? loadList<EducatorFollowupRecord>("/api/v1/educator-followup", db.educatorFollowupRecords)
      : Promise.resolve([] as EducatorFollowupRecord[]),
  ]);
  return {
    compass,
    profiles,
    examResults,
    studyPlans,
    adminTasks,
    growthRecords,
    educatorFollowups,
  };
}

async function mutate<T extends CachedRecord>(
  method: "POST" | "PATCH",
  path: string,
  payload: object,
  table: EntityTable<T, "id">,
  optimistic: T,
): Promise<T> {
  let saved: T;
  const body = JSON.stringify(payload);
  try {
    saved = await request<T>(path, {
      method,
      headers: { "Content-Type": "application/json" },
      body,
    });
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const queuedPayload: Record<string, unknown> = {};
    for (const [key, value] of Object.entries(JSON.parse(body) as object)) queuedPayload[key] = value;
    await enqueueMutation(method, path, queuedPayload);
    saved = optimistic;
  }
  await cacheRecords(table, [saved]);
  return { ...saved, cache_owner_id: currentOwner() };
}

export async function saveAcademicProfile(
  userId: string,
  changes: Pick<AcademicProfile, "school_name" | "academic_stage" | "major" | "goal_for_season" | "exam_mode_active" | "notes">,
  previous?: AcademicProfile,
): Promise<AcademicProfile> {
  const now = new Date().toISOString();
  const profile: AcademicProfile = {
    id: previous?.id ?? crypto.randomUUID(),
    user_id: userId,
    ...changes,
    created_at: previous?.created_at ?? now,
    updated_at: now,
  };
  return mutate("POST", "/api/v1/academic-profiles", profile, db.academicProfiles, profile);
}

export async function addCompassLog(
  userId: string,
  input: Pick<ReformerCompassRecord, "log_date" | "pillar" | "category" | "title" | "impact_details">,
): Promise<ReformerCompassRecord> {
  const now = new Date().toISOString();
  const record: ReformerCompassRecord = {
    id: crypto.randomUUID(),
    user_id: userId,
    ...input,
    verified_by: null,
    sync_version: 1,
    created_at: now,
    updated_at: now,
    status: "active",
  };
  return mutate("POST", "/api/v1/reformers-compass", record, db.reformerCompass, record);
}

export async function verifyCompassLog(
  record: ReformerCompassRecord,
  reviewerId: string,
): Promise<ReformerCompassRecord> {
  const updated = { ...record, verified_by: reviewerId, updated_at: new Date().toISOString() };
  const saved = await mutate(
    "POST",
    `/api/v1/reformers-compass/${record.id}/verify`,
    {},
    db.reformerCompass,
    updated,
  );
  const referenceId = `reformer-compass:${record.id}`;
  if (!(await db.points.where("reference_id").equals(referenceId).first())) {
    await db.points.put({
      id: crypto.randomUUID(),
      user_id: record.user_id,
      points: 3,
      reason: "اعتماد مبادرة إصلاح وأثر",
      reference_id: referenceId,
      status: "active",
      created_at: new Date().toISOString(),
      updated_at: new Date().toISOString(),
      cache_owner_id: currentOwner(),
    });
  }
  return saved;
}

export async function addExamResult(
  userId: string,
  input: Pick<ExamResult, "subject" | "exam_name" | "score" | "max_score" | "exam_date" | "notes">,
): Promise<ExamResult> {
  const now = new Date().toISOString();
  const result: ExamResult = {
    id: crypto.randomUUID(),
    user_id: userId,
    ...input,
    created_at: now,
    updated_at: now,
  };
  return mutate("POST", "/api/v1/exam-results", result, db.examResults, result);
}

export async function saveWeeklyStudyPlan(
  userId: string,
  weekStart: string,
  planJson: string,
  previous?: WeeklyStudyPlan,
  examModeActive = false,
): Promise<WeeklyStudyPlan> {
  const now = new Date().toISOString();
  const plan: WeeklyStudyPlan = {
    id: previous?.id ?? crypto.randomUUID(),
    user_id: userId,
    week_start: weekStart,
    plan_json: planJson,
    exam_mode_active: examModeActive,
    created_at: previous?.created_at ?? now,
    updated_at: now,
  };
  const method = previous ? "PATCH" : "POST";
  const path = previous ? `/api/v1/weekly-study-plans/${plan.id}` : "/api/v1/weekly-study-plans";
  return mutate(method, path, plan, db.weeklyStudyPlans, plan);
}

export async function saveAdminTask(
  youthId: string,
  actorId: string,
  input: Pick<AdminRolesTask, "role_title" | "task_description" | "due_date" | "completion_status" | "discipline_score">,
  previous?: AdminRolesTask,
): Promise<AdminRolesTask> {
  const now = new Date().toISOString();
  const task: AdminRolesTask = {
    id: previous?.id ?? crypto.randomUUID(),
    youth_id: youthId,
    assigned_by: actorId,
    ...input,
    created_at: previous?.created_at ?? now,
    updated_at: now,
  };
  const method = previous ? "PATCH" : "POST";
  const path = previous ? `/api/v1/admin-roles-tasks/${task.id}` : "/api/v1/admin-roles-tasks";
  return mutate(method, path, task, db.adminRolesTasks, task);
}

export async function addYouthGrowthRecord(
  youthId: string,
  input: Pick<YouthGrowthRecord, "track" | "title" | "details" | "achieved_on">,
): Promise<YouthGrowthRecord> {
  const now = new Date().toISOString();
  const record: YouthGrowthRecord = {
    id: crypto.randomUUID(),
    youth_id: youthId,
    ...input,
    created_at: now,
    updated_at: now,
  };
  return mutate("POST", "/api/v1/youth-growth-records", record, db.youthGrowthRecords, record);
}

export async function addEducatorFollowup(
  educatorId: string,
  supervisorId: string,
  input: Pick<EducatorFollowupRecord, "session_date" | "self_balance_notes" | "training_needs" | "group_challenges" | "action_plan" | "confidentiality_level">,
): Promise<EducatorFollowupRecord> {
  const now = new Date().toISOString();
  const record: EducatorFollowupRecord = {
    id: crypto.randomUUID(),
    educator_id: educatorId,
    supervisor_id: supervisorId,
    ...input,
    created_at: now,
    updated_at: now,
  };
  return mutate("POST", "/api/v1/educator-followup", record, db.educatorFollowupRecords, record);
}
