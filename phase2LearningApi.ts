import { db } from "./offline/db";
import { deviceHeaders } from "./device";
import { enqueueMutation } from "./offline/syncEngine";
import { onlyOwned } from "./offline/ownership";
import type {
  CurriculumCourse,
  CurriculumLesson,
  FieldAttendanceRecord,
  FieldAttendanceStatus,
  MutunProgressRecord,
  QuranProgressRecord,
  ScheduleEventRecord,
  YouthLessonMastery
} from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const tokenKey = "ishraqa_token";
const userIdKey = "ishraqa_user_id";

export interface FieldAttendanceDraft {
  id: string;
  session_id: string;
  youth_id: string;
  attendance_status: FieldAttendanceStatus;
  mosque_commitment: boolean;
  tools_ready: string[];
  uniform_compliant: boolean;
  notes: string | null;
}

export type QuranProgressDraft = Omit<QuranProgressRecord,
  "educator_id" | "status" | "sync_version" | "cache_owner_id">;
export type MutunProgressDraft = Omit<MutunProgressRecord,
  "educator_id" | "status" | "sync_version" | "cache_owner_id">;

export interface ScheduleDraft {
  id: string;
  org_unit_id: string;
  title: string;
  event_type: string;
  start_time: string;
  end_time: string;
  required_tools: string[];
  is_exam_period: boolean;
  allow_conflicts: boolean;
}

export interface ScheduleConflictResult {
  has_conflict: boolean;
  conflicting_events: ScheduleEventRecord[];
  message: string;
}

function ownerId(): string {
  const owner = localStorage.getItem(userIdKey);
  if (!owner || !localStorage.getItem(tokenKey)) {
    throw new Error("يلزم تسجيل الدخول لاستخدام وحدات المرحلة الثانية");
  }
  return owner;
}

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || !navigator.onLine;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...(init?.body ? { "Content-Type": "application/json" } : {}),
      ...deviceHeaders(),
      Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}`,
      ...init?.headers
    }
  });
  if (!response.ok) {
    const body = await response.text();
    throw new Error(`تعذر تنفيذ الطلب: ${body}`);
  }
  return await response.json() as T;
}

function postOptions(payload: object): RequestInit {
  return { method: "POST", body: JSON.stringify(payload) };
}

function localRecord<T extends { id: string }>(
  payload: T,
  owner: string
): T & { cache_owner_id: string } {
  return { ...payload, cache_owner_id: owner };
}

export async function loadFieldAttendance(
  filters: { session_id?: string; youth_id?: string } = {}
): Promise<FieldAttendanceRecord[]> {
  const owner = ownerId();
  const params = new URLSearchParams(filters);
  try {
    const records = await request<FieldAttendanceRecord[]>(`/api/v1/field-attendance?${params}`);
    await db.fieldAttendance.bulkPut(records.map((record) => localRecord(record, owner)));
    return records;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    return onlyOwned(await db.fieldAttendance.toArray(), owner).filter((record) =>
      (!filters.session_id || record.session_id === filters.session_id) &&
      (!filters.youth_id || record.youth_id === filters.youth_id)
    );
  }
}

export async function saveFieldAttendance(
  draft: FieldAttendanceDraft
): Promise<FieldAttendanceRecord> {
  const owner = ownerId();
  const now = new Date().toISOString();
  let record: FieldAttendanceRecord;
  try {
    if (!navigator.onLine) throw new TypeError("offline");
    const saved = await request<FieldAttendanceRecord>("/api/v1/field-attendance", postOptions(draft));
    record = { ...saved, cache_owner_id: owner };
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    await enqueueMutation("POST", "/api/v1/field-attendance", draft as unknown as Record<string, unknown>);
    const previous = await db.fieldAttendance.get(draft.id);
    record = {
      ...previous,
      ...draft,
      educator_id: owner,
      youth_full_name: previous?.youth_full_name,
      recorded_at: now,
      status: "active",
      sync_version: (previous?.sync_version ?? 0) + 1,
      cache_owner_id: owner
    };
  }
  await db.fieldAttendance.put(record);
  return record;
}

export async function loadQuranProgress(youthId: string): Promise<QuranProgressRecord[]> {
  const owner = ownerId();
  try {
    const records = await request<QuranProgressRecord[]>(
      `/api/v1/quran?youth_id=${encodeURIComponent(youthId)}`
    );
    await db.quranProgress.bulkPut(records.map((record) => localRecord(record, owner)));
    return records;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    return onlyOwned(await db.quranProgress.toArray(), owner)
      .filter((record) => record.youth_id === youthId && record.status === "active")
      .sort((left, right) => right.record_date.localeCompare(left.record_date));
  }
}

export async function saveQuranProgress(draft: QuranProgressDraft): Promise<QuranProgressRecord> {
  const owner = ownerId();
  let record: QuranProgressRecord;
  try {
    if (!navigator.onLine) throw new TypeError("offline");
    record = {
      ...(await request<QuranProgressRecord>("/api/v1/quran", postOptions(draft))),
      cache_owner_id: owner
    };
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    await enqueueMutation("POST", "/api/v1/quran", draft as unknown as Record<string, unknown>);
    const previous = await db.quranProgress.get(draft.id);
    record = {
      ...previous,
      ...draft,
      educator_id: owner,
      status: "active",
      sync_version: (previous?.sync_version ?? 0) + 1,
      cache_owner_id: owner
    };
  }
  await db.quranProgress.put(record);
  return record;
}

export async function loadMutunProgress(youthId: string): Promise<MutunProgressRecord[]> {
  const owner = ownerId();
  try {
    const records = await request<MutunProgressRecord[]>(
      `/api/v1/mutun?youth_id=${encodeURIComponent(youthId)}`
    );
    await db.mutunProgress.bulkPut(records.map((record) => localRecord(record, owner)));
    return records;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    return onlyOwned(await db.mutunProgress.toArray(), owner)
      .filter((record) => record.youth_id === youthId && record.status === "active")
      .sort((left, right) => right.record_date.localeCompare(left.record_date));
  }
}

export async function saveMutunProgress(draft: MutunProgressDraft): Promise<MutunProgressRecord> {
  const owner = ownerId();
  let record: MutunProgressRecord;
  try {
    if (!navigator.onLine) throw new TypeError("offline");
    record = {
      ...(await request<MutunProgressRecord>("/api/v1/mutun", postOptions(draft))),
      cache_owner_id: owner
    };
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    await enqueueMutation("POST", "/api/v1/mutun", draft as unknown as Record<string, unknown>);
    const previous = await db.mutunProgress.get(draft.id);
    record = {
      ...previous,
      ...draft,
      educator_id: owner,
      status: "active",
      sync_version: (previous?.sync_version ?? 0) + 1,
      cache_owner_id: owner
    };
  }
  await db.mutunProgress.put(record);
  return record;
}

export async function loadCurriculumData(): Promise<{
  courses: CurriculumCourse[];
  lessons: CurriculumLesson[];
}> {
  const owner = ownerId();
  try {
    const courses = await request<CurriculumCourse[]>("/api/v1/curriculum/courses");
    const lessonsByCourse = await Promise.all(courses.map((course) =>
      request<CurriculumLesson[]>(`/api/v1/curriculum/lessons?course_id=${encodeURIComponent(course.id)}`)
    ));
    const lessons = lessonsByCourse.flat();
    await db.transaction("rw", db.curriculumCourses, db.curriculumLessons, async () => {
      await db.curriculumCourses.bulkPut(courses.map((course) => localRecord(course, owner)));
      await db.curriculumLessons.bulkPut(lessons.map((lesson) => localRecord(lesson, owner)));
    });
    return { courses, lessons };
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const [courses, lessons] = await Promise.all([
      db.curriculumCourses.toArray(), db.curriculumLessons.toArray()
    ]);
    return {
      courses: onlyOwned(courses, owner).filter((course) => course.status === "active"),
      lessons: onlyOwned(lessons, owner).filter((lesson) => lesson.status === "active")
    };
  }
}

export async function loadLessonMastery(
  lessonId: string,
  youthId: string
): Promise<YouthLessonMastery | null> {
  const owner = ownerId();
  try {
    const records = await request<YouthLessonMastery[]>(
      `/api/v1/curriculum/lessons/${encodeURIComponent(lessonId)}/mastery?youth_id=${encodeURIComponent(youthId)}`
    );
    await db.lessonMastery.bulkPut(records.map((record) => localRecord(record, owner)));
    return records[0] ?? null;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    return onlyOwned(await db.lessonMastery.toArray(), owner)
      .find((record) => record.lesson_id === lessonId && record.youth_id === youthId) ?? null;
  }
}

export async function saveLessonMastery(
  payload: Omit<YouthLessonMastery, "educator_approved" | "status" | "updated_at" | "cache_owner_id">
): Promise<YouthLessonMastery> {
  const owner = ownerId();
  const now = new Date().toISOString();
  let record: YouthLessonMastery;
  try {
    if (!navigator.onLine) throw new TypeError("offline");
    record = {
      ...(await request<YouthLessonMastery>("/api/v1/curriculum/mastery", postOptions(payload))),
      cache_owner_id: owner
    };
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    await enqueueMutation("POST", "/api/v1/curriculum/mastery", payload);
    const previous = await db.lessonMastery.get(payload.id);
    record = {
      ...previous,
      ...payload,
      educator_approved: previous?.educator_approved ?? false,
      status: "active",
      updated_at: now,
      cache_owner_id: owner
    };
  }
  await db.lessonMastery.put(record);
  return record;
}

export async function approveLessonMastery(id: string): Promise<YouthLessonMastery> {
  const owner = ownerId();
  const path = `/api/v1/curriculum/mastery/${encodeURIComponent(id)}/approve`;
  try {
    if (!navigator.onLine) throw new TypeError("offline");
    const record = await request<YouthLessonMastery>(path, { method: "PATCH" });
    const owned = { ...record, cache_owner_id: owner };
    await db.lessonMastery.put(owned);
    return owned;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const record = await db.lessonMastery.get(id);
    if (!record || record.cache_owner_id !== owner) throw new Error("متابعة الدرس غير محفوظة على هذا الجهاز");
    await enqueueMutation("PATCH", path, {});
    const updated = { ...record, educator_approved: true, updated_at: new Date().toISOString() };
    await db.lessonMastery.put(updated);
    return updated;
  }
}

export async function loadSchedule(): Promise<ScheduleEventRecord[]> {
  const owner = ownerId();
  try {
    const records = await request<ScheduleEventRecord[]>("/api/v1/schedule");
    await db.scheduleEvents.bulkPut(records.map((record) => localRecord(record, owner)));
    return records;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    return onlyOwned(await db.scheduleEvents.toArray(), owner)
      .filter((record) => record.status === "active")
      .sort((left, right) => left.start_time.localeCompare(right.start_time));
  }
}

export async function checkScheduleConflicts(
  draft: Pick<ScheduleDraft, "org_unit_id" | "start_time" | "end_time">
): Promise<ScheduleConflictResult> {
  const owner = ownerId();
  const params = new URLSearchParams(draft);
  try {
    return await request<ScheduleConflictResult>(`/api/v1/schedule/conflicts?${params}`);
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const events = onlyOwned(await db.scheduleEvents.toArray(), owner).filter((event) =>
      event.status === "active" &&
      event.org_unit_id === draft.org_unit_id &&
      event.start_time < draft.end_time &&
      event.end_time > draft.start_time
    );
    return {
      has_conflict: events.length > 0,
      conflicting_events: events,
      message: events.length ? "يوجد تعارض في هذا التوقيت" : "لا يوجد تعارض في التوقيت المحدد"
    };
  }
}

export async function saveScheduleEvent(draft: ScheduleDraft): Promise<ScheduleEventRecord> {
  const owner = ownerId();
  const now = new Date().toISOString();
  let record: ScheduleEventRecord;
  try {
    if (!navigator.onLine) throw new TypeError("offline");
    record = {
      ...(await request<ScheduleEventRecord>("/api/v1/schedule", postOptions(draft))),
      cache_owner_id: owner
    };
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    await enqueueMutation("POST", "/api/v1/schedule", draft as unknown as Record<string, unknown>);
    const previous = await db.scheduleEvents.get(draft.id);
    record = {
      ...previous,
      id: draft.id,
      org_unit_id: draft.org_unit_id,
      title: draft.title,
      event_type: draft.event_type,
      start_time: draft.start_time,
      end_time: draft.end_time,
      required_tools_json: JSON.stringify(draft.required_tools),
      is_exam_period: draft.is_exam_period,
      status: "active",
      sync_version: (previous?.sync_version ?? 0) + 1,
      created_at: previous?.created_at ?? now,
      updated_at: now,
      cache_owner_id: owner
    };
  }
  await db.scheduleEvents.put(record);
  return record;
}
