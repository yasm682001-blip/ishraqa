import { db, readCachedPhaseThreeData, savePhaseThreeCollection } from "./offline/db";
import { deviceHeaders } from "./device";
import { enqueueBatchOperation } from "./offline/syncEngine";
import type {
  ApprovalStatus, EducationalResource, ReportRow, ResourceType, ReviewLog, ZadCompletion,
  ZadDailyItem, ZadContentType, User
} from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const tokenKey = "ishraqa_token";
const userIdKey = "ishraqa_user_id";

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || !navigator.onLine;
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...deviceHeaders(),
      Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}`,
      ...(init?.headers ?? {})
    }
  });
  if (!response.ok) throw new Error(`تعذر تنفيذ الطلب: ${await response.text()}`);
  return await response.json() as T;
}

async function cachedGet<T>(path: string, fallback: (data: Awaited<ReturnType<typeof readCachedPhaseThreeData>>) => T): Promise<T> {
  try {
    return await request<T>(path);
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    return fallback(await readCachedPhaseThreeData());
  }
}

export async function loadPhaseThreeData(user: User): Promise<{
  items: ZadDailyItem[];
  completions: ZadCompletion[];
  resources: EducationalResource[];
}> {
  const [items, resources, completions] = await Promise.all([
    cachedGet<ZadDailyItem[]>("/api/v1/zad/items", (data) => data.items),
    cachedGet<EducationalResource[]>("/api/v1/resources", (data) => data.resources),
    ["youth", "super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"].includes(user.role)
      ? cachedGet<ZadCompletion[]>("/api/v1/zad/completions", (data) => data.completions)
      : Promise.resolve([] as ZadCompletion[])
  ]);
  await Promise.all([
    savePhaseThreeCollection("cached_zad", items),
    savePhaseThreeCollection("resources", resources),
    savePhaseThreeCollection("zadCompletions", completions)
  ]);
  return { items, completions, resources };
}

export type CompletionUpdate = Pick<
  ZadCompletion,
  "reflection_answer" | "share_with_educator" | "challenge_note" | "is_favorite" | "is_completed"
>;

export async function saveZadCompletion(
  item: ZadDailyItem,
  changes: CompletionUpdate
): Promise<ZadCompletion> {
  const ownerId = localStorage.getItem(userIdKey);
  if (!ownerId || !localStorage.getItem(tokenKey)) throw new Error("يلزم تسجيل الدخول لحفظ إتمام زاد الطريق");
  const previous = await db.zadCompletions.where("zad_item_id").equals(item.id)
    .filter((entry) => entry.user_id === ownerId && entry.cache_owner_id === ownerId).first();
  const id = previous?.id ?? crypto.randomUUID();
  const payload = {
    id,
    user_id: ownerId,
    zad_item_id: item.id,
    ...changes,
  };
  let result: ZadCompletion | null = null;
  try {
    const response = await fetch(`${API_URL}/api/v1/zad/completions`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        ...deviceHeaders(),
        Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}`,
      },
      body: JSON.stringify(payload),
    });
    if (!response.ok) throw new Error(`تعذر حفظ إتمام مادة زاد: ${await response.text()}`);
    result = await response.json() as ZadCompletion;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    await enqueueBatchOperation({
      entity: "zad_completion",
      operation_id: id,
      occurred_at: new Date().toISOString(),
      payload,
    });
  }
  const now = new Date().toISOString();
  const completion: ZadCompletion = {
    ...(previous ?? {}),
    ...payload,
    id: result?.id ?? previous?.id ?? id,
    user_id: result?.user_id ?? ownerId,
    zad_item_id: result?.zad_item_id ?? item.id,
    is_completed: result?.is_completed ?? previous?.is_completed ?? changes.is_completed,
    is_favorite: result?.is_favorite ?? changes.is_favorite,
    reflection_answer: result?.reflection_answer ?? changes.reflection_answer,
    challenge_note: result?.challenge_note ?? changes.challenge_note,
    share_with_educator: result?.share_with_educator ?? changes.share_with_educator,
    status: result?.status ?? previous?.status ?? "active",
    created_at: result?.created_at ?? previous?.created_at ?? now,
    updated_at: result?.updated_at ?? now,
    completed_at: result?.completed_at ?? previous?.completed_at ?? (changes.is_completed ? now : null),
    educator_verified: result?.educator_verified ?? previous?.educator_verified ?? false,
    cache_owner_id: ownerId,
  };
  await db.zadCompletions.put(completion);
  if (!result && changes.is_completed && !previous?.is_completed && item.points_reward > 0) {
    const existing = await db.points.where("reference_id").equals(id)
      .filter((entry) => entry.cache_owner_id === ownerId).first();
    if (!existing) {
      await db.points.put({
        id: crypto.randomUUID(),
        user_id: ownerId,
        points: item.points_reward,
        reason: `إتمام زاد الطريق: ${item.title}`,
        reference_id: id,
        status: "active",
        created_at: now,
        updated_at: now,
        cache_owner_id: ownerId,
      });
    }
  }
  return completion;
}

export async function createZadItem(payload: {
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
}): Promise<ZadDailyItem> {
  return request("/api/v1/zad/items", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function updateZadItem(itemId: string, payload: Record<string, unknown>): Promise<ZadDailyItem> {
  return request(`/api/v1/zad/items/${itemId}`, {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function submitZadItem(itemId: string): Promise<ZadDailyItem> {
  return request(`/api/v1/zad/items/${itemId}/submit`, { method: "POST" });
}

export async function scheduleZadItem(itemId: string): Promise<ZadDailyItem> {
  return request(`/api/v1/zad/items/${itemId}/schedule`, { method: "POST" });
}

export async function submitResource(resourceId: string): Promise<EducationalResource> {
  return request(`/api/v1/resources/${resourceId}/submit`, { method: "POST" });
}

export async function scheduleResource(resourceId: string): Promise<EducationalResource> {
  return request(`/api/v1/resources/${resourceId}/schedule`, { method: "POST" });
}

export async function loadReviews(
  targetType: "zad_item" | "resource",
  targetId: string
): Promise<ReviewLog[]> {
  const query = new URLSearchParams({ target_type: targetType, target_id: targetId });
  return request(`/api/v1/reviews?${query}`);
}

export async function reviewItem(
  targetType: "zad_item" | "resource",
  itemId: string,
  decision: ReviewLog["decision"],
  notes: string
): Promise<ZadDailyItem | EducationalResource> {
  const route = targetType === "zad_item" ? "zad/items" : "resources";
  return request(`/api/v1/${route}/${itemId}/review`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ decision, notes }),
  });
}

export async function createResource(payload: {
  title: string;
  description: string | null;
  domain_id: string;
  stage_id: string | null;
  resource_type: ResourceType;
  external_url: string | null;
  storage_key: string | null;
  author: string | null;
}): Promise<EducationalResource> {
  return request("/api/v1/resources", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
}

export async function uploadResource(file: File): Promise<{ storage_key: string; file_url: string }> {
  const body = new FormData();
  body.append("file", file);
  return request("/api/v1/resources/upload", { method: "POST", body });
}

export async function openResourceFile(path: string): Promise<void> {
  const response = await fetch(`${API_URL}${path}`, {
    headers: { ...deviceHeaders(), Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}` },
  });
  if (!response.ok) throw new Error(`تعذر فتح الملف: ${await response.text()}`);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = "ishraqa-resource.pdf";
  link.click();
  URL.revokeObjectURL(url);
}

export async function loadReport(
  fromDate: string,
  toDate: string,
  unitId: string
): Promise<ReportRow[]> {
  const query = new URLSearchParams({ from_date: fromDate, to_date: toDate });
  if (unitId) query.set("unit_id", unitId);
  return request(`/api/v1/reports/summary?${query}`);
}

export async function downloadReport(
  format: "xlsx" | "pdf",
  fromDate: string,
  toDate: string,
  unitId: string
): Promise<void> {
  const query = new URLSearchParams({ format, from_date: fromDate, to_date: toDate });
  if (unitId) query.set("unit_id", unitId);
  const response = await fetch(`${API_URL}/api/v1/reports/export?${query}`, {
    headers: { ...deviceHeaders(), Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}` },
  });
  if (!response.ok) throw new Error(`تعذر تصدير التقرير: ${await response.text()}`);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = format === "xlsx" ? "ishraqa-report.xlsx" : "ishraqa-report.pdf";
  link.click();
  URL.revokeObjectURL(url);
}

export const approvalLabels: Record<ApprovalStatus, string> = {
  draft: "مسودة",
  pending_review: "بانتظار المراجعة",
  approved: "معتمد",
  scheduled: "مجدول",
  archived: "مؤرشف",
};
