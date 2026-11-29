import { enqueueMutation } from "./offline/syncEngine";
import { db } from "./offline/db";
import { deviceHeaders } from "./device";
import type {
  AppNotification,
  ArchiveEntry,
  Certificate,
  LinkedStudent,
  ParentMessage,
  ParentRelationship,
  ParentStudentLink,
  StudentSummary,
  User,
} from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const tokenKey = "ishraqa_token";
const userIdKey = "ishraqa_user_id";

function currentOwnerId(): string | null {
  return localStorage.getItem(userIdKey);
}

async function cacheOwned<T extends { id: string; cache_owner_id?: string }>(
  table: { put: (record: T) => Promise<unknown> },
  records: T[],
): Promise<T[]> {
  const ownerId = currentOwnerId();
  if (!ownerId) return records;
  const owned = records.map((record) => ({ ...record, cache_owner_id: ownerId }));
  await Promise.all(owned.map((record) => table.put(record)));
  return owned;
}

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || !navigator.onLine;
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, {
    ...init,
    headers: {
      ...deviceHeaders(),
      Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}`,
      ...(init.headers ?? {}),
    },
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    const detail = typeof body?.detail === "string"
      ? body.detail
      : body?.detail ? JSON.stringify(body.detail) : "حدث خطأ أثناء تنفيذ الطلب";
    throw new Error(detail);
  }
  return await response.json() as T;
}

function jsonBody(payload: object): RequestInit {
  return {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  };
}

export async function loadNotifications(): Promise<AppNotification[]> {
  try {
    return await cacheOwned(db.appNotifications, await request<AppNotification[]>("/api/v1/notifications?limit=50"));
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    return (await db.appNotifications.toArray()).filter((item) => item.cache_owner_id === ownerId);
  }
}

export async function markNotificationRead(id: string): Promise<AppNotification> {
  try {
    return await request(`/api/v1/notifications/${id}/read`, { method: "POST" });
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    const notification = await db.appNotifications.get(id);
    if (!notification || notification.cache_owner_id !== ownerId || !ownerId) throw error;
    const updated = { ...notification, is_read: true };
    await db.appNotifications.put(updated);
    await enqueueMutation("POST", `/api/v1/notifications/${id}/read`, {});
    return updated;
  }
}

export async function markAllNotificationsRead(): Promise<{ updated: number }> {
  try {
    return await request("/api/v1/notifications/read-all", { method: "POST" });
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    const notifications = (await db.appNotifications.toArray())
      .filter((item) => item.cache_owner_id === ownerId && !item.is_read);
    await Promise.all(notifications.map((item) => db.appNotifications.put({ ...item, is_read: true })));
    await enqueueMutation("POST", "/api/v1/notifications/read-all", {});
    return { updated: notifications.length };
  }
}

export async function loadParentLinks(): Promise<ParentStudentLink[]> {
  try {
    return await cacheOwned(db.parentLinks, await request<ParentStudentLink[]>("/api/v1/parent/links"));
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    return (await db.parentLinks.toArray()).filter((item) =>
      item.cache_owner_id === ownerId && item.status !== "archived"
    );
  }
}

export async function loadLinkedStudents(): Promise<LinkedStudent[]> {
  try {
    return await cacheOwned(db.linkedStudents, await request<LinkedStudent[]>("/api/v1/parent/students"));
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    return (await db.linkedStudents.toArray()).filter((item) => item.cache_owner_id === ownerId);
  }
}

export async function requestParentLink(linkCode: string, relationship: ParentRelationship): Promise<ParentStudentLink> {
  const payload = { id: crypto.randomUUID(), link_code: linkCode, relationship };
  try {
    const link = await request<ParentStudentLink>("/api/v1/parent/links", jsonBody(payload));
    await cacheOwned(db.parentLinks, [link]);
    return link;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    if (!localStorage.getItem(tokenKey) || !ownerId) throw new Error("يلزم تسجيل الدخول قبل حفظ طلب الربط");
    const link: ParentStudentLink = {
      ...payload,
      parent_id: ownerId,
      student_id: "",
      status: "pending",
      created_at: new Date().toISOString(),
    };
    await enqueueMutation("POST", "/api/v1/parent/links", payload);
    await cacheOwned(db.parentLinks, [link]);
    return link;
  }
}

export async function loadLinkRequests(): Promise<ParentStudentLink[]> {
  try {
    return await cacheOwned(db.parentLinks, await request<ParentStudentLink[]>("/api/v1/parent/link-requests"));
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    return (await db.parentLinks.toArray()).filter((item) =>
      item.cache_owner_id === ownerId && item.status !== "archived"
    );
  }
}

export async function decideParentLink(id: string, status: "active" | "archived"): Promise<ParentStudentLink> {
  const payload = { status };
  try {
    const link = await request<ParentStudentLink>(`/api/v1/parent/links/${id}`, {
      method: "PATCH",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    await cacheOwned(db.parentLinks, [link]);
    return link;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    const cached = await db.parentLinks.get(id);
    if (!cached || cached.cache_owner_id !== ownerId || !ownerId) throw error;
    const updated = { ...cached, status };
    await enqueueMutation("PATCH", `/api/v1/parent/links/${id}`, payload);
    await db.parentLinks.put(updated);
    return updated;
  }
}

export async function loadStudentSummary(studentId: string): Promise<StudentSummary> {
  try {
    return await cacheOwned(
      db.parentSummaries,
      [await request<StudentSummary>(`/api/v1/parent/students/${studentId}/summary`)],
    ).then(([summary]) => summary);
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    const summary = await db.parentSummaries.get(studentId);
    if (summary?.cache_owner_id === ownerId) return summary;
    throw new Error("لا يوجد ملخص محفوظ لهذا الابن على الجهاز");
  }
}

export async function loadStudentParents(studentId: string): Promise<ParentStudentLink[]> {
  try {
    return await cacheOwned(
      db.parentLinks,
      await request<ParentStudentLink[]>(`/api/v1/parent/students/${studentId}/links`),
    );
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    return (await db.parentLinks.toArray()).filter((item) =>
      item.cache_owner_id === ownerId && item.student_id === studentId && item.status !== "archived"
    );
  }
}

export async function loadParentMessages(studentId: string, parentId?: string): Promise<ParentMessage[]> {
  const query = new URLSearchParams({ student_id: studentId });
  if (parentId) query.set("parent_id", parentId);
  try {
    const records = await request<ParentMessage[]>(`/api/v1/parent/messages?${query}`);
    const ownerId = currentOwnerId();
    if (!ownerId) return records;
    const [cached, jobs] = await Promise.all([
      db.parentMessages.toArray(),
      db.sync_queue.where("ownerId").equals(ownerId).toArray(),
    ]);
    const pendingIds = new Set(jobs.flatMap((job) =>
      job.url === "/api/v1/parent/messages" && typeof job.payload.id === "string"
        ? [job.payload.id]
        : []
    ));
    const ownedRecords = await cacheOwned(db.parentMessages, records);
    const merged = new Map(ownedRecords.map((record) => [record.id, record]));
    for (const record of cached) {
      if (record.cache_owner_id === ownerId && record.student_id === studentId && pendingIds.has(record.id)) {
        merged.set(record.id, record);
      }
    }
    return [...merged.values()].sort((left, right) => left.created_at.localeCompare(right.created_at));
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = currentOwnerId();
    return (await db.parentMessages.toArray())
      .filter((item) => item.cache_owner_id === ownerId && item.student_id === studentId)
      .sort((left, right) => left.created_at.localeCompare(right.created_at));
  }
}

export async function sendParentMessage(payload: {
  student_id: string;
  parent_id?: string;
  message: string;
  is_absence_request: boolean;
  absence_date: string | null;
}): Promise<ParentMessage> {
  const id = crypto.randomUUID();
  const messagePayload = { ...payload, id };
  try {
    const sent = await request<ParentMessage>("/api/v1/parent/messages", jsonBody(messagePayload));
    await cacheOwned(db.parentMessages, [sent]);
    return sent;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const ownerId = localStorage.getItem("ishraqa_user_id");
    if (!localStorage.getItem(tokenKey) || !ownerId) {
      throw new Error("يلزم تسجيل الدخول قبل حفظ الرسالة");
    }
    await enqueueMutation("POST", "/api/v1/parent/messages", messagePayload);
    const queuedMessage: ParentMessage = {
      ...messagePayload,
      parent_id: payload.parent_id ?? ownerId,
      educator_id: "",
      sender_id: ownerId,
      is_read: false,
      created_at: new Date().toISOString(),
    };
    await cacheOwned(db.parentMessages, [queuedMessage]);
    return queuedMessage;
  }
}

export function loadCertificates(userId?: string): Promise<Certificate[]> {
  const query = userId ? `?user_id=${encodeURIComponent(userId)}` : "";
  return request(`/api/v1/certificates${query}`);
}

export function issueCertificate(payload: Pick<Certificate, "user_id" | "title" | "reason">): Promise<Certificate> {
  return request("/api/v1/certificates", jsonBody(payload));
}

export async function importYouth(file: File): Promise<{
  imported: number;
  users: Array<Pick<User, "id" | "full_name" | "email" | "link_code">>;
}> {
  const form = new FormData();
  form.append("file", file);
  return request("/api/v1/users/bulk-import", { method: "POST", body: form });
}

export async function downloadImportTemplate(): Promise<void> {
  const response = await fetch(`${API_URL}/api/v1/users/bulk-import/template.csv`, {
    headers: { ...deviceHeaders(), Authorization: `Bearer ${localStorage.getItem(tokenKey) ?? ""}` },
  });
  if (!response.ok) throw new Error(`تعذر تنزيل النموذج: ${await response.text()}`);
  const url = URL.createObjectURL(await response.blob());
  const anchor = document.createElement("a");
  anchor.href = url;
  anchor.download = "ishraqa-youth-template.csv";
  anchor.click();
  URL.revokeObjectURL(url);
}

export type ArchiveEntity =
  | "users" | "units" | "stages" | "sessions" | "attendance" | "evaluations"
  | "points" | "zad-completions" | "parent-links" | "parent-messages"
  | "notifications" | "certificates";

export function loadArchived(entity: ArchiveEntity): Promise<ArchiveEntry[]> {
  return request(`/api/v1/archive/${entity}`);
}

export function restoreArchived(entity: ArchiveEntity, id: string): Promise<ArchiveEntry> {
  return request(`/api/v1/archive/${entity}/${id}/restore`, { method: "POST" });
}
