import { db, readCachedPhaseTwoData, saveActivityCollection } from "./offline/db";
import { deviceHeaders } from "./device";
import { enqueueBatchOperation, enqueueMutation, syncQueuedOperations } from "./offline/syncEngine";
import type {
  Attendance, AttendanceStatus, Domain, DropoutAlert, Evaluation, LeaderboardEntry, Meeting,
  MeetingType, PointsEntry
} from "./types";
import type { SyncEntity, SyncOperation } from "./offline/operations";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const tokenKey = "ishraqa_token";
const userIdKey = "ishraqa_user_id";

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || !navigator.onLine;
}

async function get<T>(path: string): Promise<T> {
  try {
    const response = await fetch(`${API_URL}${path}`, {
      headers: { ...deviceHeaders(), Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}` }
    });
    if (!response.ok) throw new Error(`تعذر تحميل ${path}: ${await response.text()}`);
    return await response.json() as T;
  } catch (error) {
    if (isNetworkError(error)) return readCachedPath<T>(path);
    throw error;
  }
}

async function readCachedPath<T>(path: string): Promise<T> {
  const cached = await readCachedPhaseTwoData();
  const query = new URLSearchParams(path.split("?")[1] ?? "");
  const active = <Item extends { status: string }>(records: Item[]) =>
    records.filter((item) => item.status === "active");
  if (path === "/api/v1/domains") return cached.domains as T;
  if (path.startsWith("/api/v1/sessions")) return active(cached.meetings)
    .filter((item) => !query.get("unit_id") || item.unit_id === query.get("unit_id")) as T;
  if (path.startsWith("/api/v1/attendance")) return active(cached.attendance)
    .filter((item) => (!query.get("session_id") || item.session_id === query.get("session_id")) &&
      (!query.get("user_id") || item.user_id === query.get("user_id"))) as T;
  if (path.startsWith("/api/v1/evaluations")) return active(cached.evaluations)
    .filter((item) => !query.get("user_id") || item.user_id === query.get("user_id")) as T;
  if (path.startsWith("/api/v1/points")) return active(cached.points)
    .filter((item) => !query.get("user_id") || item.user_id === query.get("user_id")) as T;
  if (path.startsWith("/api/v1/leaderboard")) return cached.leaderboard as T;
  if (path.startsWith("/api/v1/dropout-alerts")) {
    return cached.dropoutAlerts.filter((item) => item.status === "new" || item.status === "contacted") as T;
  }
  throw new Error("لا توجد بيانات محفوظة لهذا الطلب");
}

async function write<T>(
  entity: SyncEntity,
  path: string,
  id: string,
  payload: Record<string, unknown>
): Promise<T | null> {
  try {
    const response = await fetch(`${API_URL}${path}`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...deviceHeaders(),
        Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}`
      },
      body: JSON.stringify(payload)
    });
    if (!response.ok) throw new Error(`تعذر حفظ العملية: ${await response.text()}`);
    return await response.json() as T;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    if (!localStorage.getItem(tokenKey) || !localStorage.getItem(userIdKey)) {
      throw new Error("يلزم تسجيل الدخول قبل حفظ بيانات دون اتصال");
    }
    const operation: SyncOperation = {
      entity,
      operation_id: id,
      occurred_at: new Date().toISOString(),
      payload
    };
    await enqueueBatchOperation(operation);
    return null;
  }
}

export async function loadPhaseTwoData(): Promise<{
  domains: Domain[];
  meetings: Meeting[];
  attendance: Attendance[];
  evaluations: Evaluation[];
  points: PointsEntry[];
  dropoutAlerts: DropoutAlert[];
  leaderboard: LeaderboardEntry[];
}> {
  if (navigator.onLine) await syncQueuedOperations();
  const [domains, meetings, attendance, evaluations, points, leaderboard] = await Promise.all([
    get<Domain[]>("/api/v1/domains"),
    get<Meeting[]>("/api/v1/sessions"),
    get<Attendance[]>("/api/v1/attendance"),
    get<Evaluation[]>("/api/v1/evaluations"),
    get<PointsEntry[]>("/api/v1/points"),
    get<LeaderboardEntry[]>("/api/v1/leaderboard")
  ]);
  const cachedUserId = localStorage.getItem("ishraqa_user_id");
  const cachedUser = cachedUserId ? await db.users.get(cachedUserId) : undefined;
  const dropoutAlerts = cachedUser && ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"].includes(cachedUser.role)
    ? await get<DropoutAlert[]>("/api/v1/dropout-alerts")
    : [];
  await Promise.all([
    saveActivityCollection("domains", domains),
    saveActivityCollection("meetings", meetings),
    saveActivityCollection("attendance", attendance),
    saveActivityCollection("evaluations", evaluations),
    saveActivityCollection("points", points),
    saveActivityCollection("dropoutAlerts", dropoutAlerts)
  ]);
  return { domains, meetings, attendance, evaluations, points, dropoutAlerts, leaderboard };
}

export async function createMeeting(payload: Omit<Meeting, "status" | "created_at" | "updated_at">): Promise<Meeting> {
  const result = await write<Meeting>("session", "/api/v1/sessions", payload.id, payload as unknown as Record<string, unknown>);
  const now = new Date().toISOString();
  const meeting: Meeting = result
    ? { ...result, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined }
    : { ...payload, status: "active", created_at: now, updated_at: now, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined };
  await db.meetings.put(meeting);
  return meeting;
}

export async function saveAttendance(
  sessionId: string,
  entries: Array<{ id: string; user_id: string; attendance_status: AttendanceStatus; educator_notes: string | null }>
): Promise<Attendance[]> {
  const records = entries.map((entry) => ({
    ...entry,
    session_id: sessionId,
    educator_notes: entry.educator_notes ?? null,
    recorded_at: new Date().toISOString()
  }));
  try {
    const response = await fetch(`${API_URL}/api/v1/sessions/${sessionId}/attendance/bulk`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...deviceHeaders(),
        Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}`
      },
      body: JSON.stringify({ records })
    });
    if (!response.ok) throw new Error(`تعذر حفظ الحضور: ${await response.text()}`);
    const saved = (await response.json() as Attendance[]).map((item) => ({
      ...item, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined
    }));
    await db.attendance.bulkPut(saved);
    return saved;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    if (!localStorage.getItem(tokenKey) || !localStorage.getItem(userIdKey)) {
      throw new Error("يلزم تسجيل الدخول قبل حفظ الحضور دون اتصال");
    }
    const cachedMeet = await db.meetings.get(sessionId);
    if (!cachedMeet || cachedMeet.cache_owner_id !== localStorage.getItem(userIdKey)) {
      throw new Error("اللقاء غير محفوظ على هذا الجهاز");
    }
    const cachedNow = new Date().toISOString();
    for (const record of records) {
      const operation: SyncOperation = {
        entity: "attendance",
        operation_id: record.id,
        occurred_at: record.recorded_at,
        payload: record
      };
      await enqueueBatchOperation(operation);
      const cached: Attendance = {
        ...record, status: "active", created_at: cachedNow, updated_at: cachedNow,
        cache_owner_id: localStorage.getItem(userIdKey) ?? undefined
      };
      await db.attendance.put(cached);
      const points = record.attendance_status === "present" ? 2 : record.attendance_status === "late" ? 1 : 0;
      const ownerId = localStorage.getItem(userIdKey);
      const previous = await db.points.where("reference_id").equals(record.id)
        .filter((entry) => entry.cache_owner_id === ownerId).first();
      if (points > 0) {
        await db.points.put({
          id: previous?.id ?? crypto.randomUUID(), user_id: record.user_id, points,
          reason: record.attendance_status === "present" ? "نقاط حضور لقاء" : "نقاط الالتزام بالحضور بعد التأخر",
          reference_id: record.id, status: "active", created_at: cachedNow, updated_at: cachedNow,
          cache_owner_id: localStorage.getItem(userIdKey) ?? undefined
        });
      } else if (previous) {
        await db.points.update(previous.id, { status: "archived" });
      }
    }
    return records.map((record) => ({
      ...record, status: "active", created_at: cachedNow, updated_at: cachedNow,
      cache_owner_id: localStorage.getItem(userIdKey) ?? undefined
    }));
  }
}

export async function createEvaluation(
  payload: Omit<Evaluation, "evaluator_id" | "status" | "created_at" | "updated_at">
): Promise<Evaluation> {
  const result = await write<Evaluation>("evaluation", "/api/v1/evaluations", payload.id, payload as unknown as Record<string, unknown>);
  const now = new Date().toISOString();
  const record: Evaluation = result ?? {
    ...payload, evaluator_id: localStorage.getItem(userIdKey) ?? "", status: "active", created_at: now, updated_at: now,
    cache_owner_id: localStorage.getItem(userIdKey) ?? undefined
  };
  await db.evaluations.put({ ...record, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined });
  return record;
}

export async function createPoints(
  payload: Omit<PointsEntry, "status" | "created_at" | "updated_at" | "reference_id"> & { reference_id?: string | null }
): Promise<PointsEntry> {
  const result = await write<PointsEntry>("points", "/api/v1/points", payload.id, payload as unknown as Record<string, unknown>);
  const now = new Date().toISOString();
  const record: PointsEntry = result ?? {
    ...payload, reference_id: payload.reference_id ?? null, status: "active", created_at: now, updated_at: now,
    cache_owner_id: localStorage.getItem(userIdKey) ?? undefined
  };
  await db.points.put({ ...record, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined });
  return record;
}

export async function updateAlert(alertId: string, status: DropoutAlert["status"], contact_notes: string): Promise<void> {
  const path = `/api/v1/dropout-alerts/${alertId}`;
  try {
    const response = await fetch(`${API_URL}${path}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json", ...deviceHeaders(), Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}` },
      body: JSON.stringify({ status, contact_notes })
    });
    if (!response.ok) throw new Error(`تعذر تحديث التنبيه: ${await response.text()}`);
    const alert = await response.json() as DropoutAlert;
    await db.dropoutAlerts.put({ ...alert, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined });
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const alert = await db.dropoutAlerts.get(alertId);
    if (!alert) throw new Error("التنبيه غير محفوظ على هذا الجهاز");
    await enqueueMutation("PATCH", path, { status, contact_notes });
    await db.dropoutAlerts.update(alertId, {
      status,
      contact_notes,
      contacted_at: status === "contacted" ? new Date().toISOString() : alert.contacted_at
    });
  }
}

export const meetingTypes: Array<{ value: MeetingType; label: string }> = [
  { value: "weekly", label: "لقاء أسبوعي" },
  { value: "lesson", label: "درس علمي" },
  { value: "sports", label: "نشاط رياضي" },
  { value: "trip", label: "رحلة" },
  { value: "course", label: "دورة" }
];
