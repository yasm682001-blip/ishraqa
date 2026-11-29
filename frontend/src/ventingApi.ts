import { deviceHeaders } from "./device";
import { db } from "./offline/db";
import { onlyOwned } from "./offline/ownership";
import { enqueueMutation } from "./offline/syncEngine";
import type { User, YouthVentingCategory, YouthVentingQuestion, YouthVentingStatus } from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

export interface VentingFilters {
  status: YouthVentingStatus | "all";
  category: YouthVentingCategory | "all";
}

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || !navigator.onLine;
}

function requireOwner(user: User): string {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId || ownerId !== user.id || !localStorage.getItem("ishraqa_token")) {
    throw new Error("انتهت جلسة الدخول؛ سجّل الدخول مجددًا لحماية بياناتك");
  }
  return ownerId;
}

async function request<T>(path: string, method: "GET" | "POST" | "PATCH", payload?: Record<string, unknown>): Promise<T> {
  const token = localStorage.getItem("ishraqa_token");
  const response = await fetch(`${API_URL}${path}`, {
    method,
    headers: {
      "Content-Type": "application/json",
      ...deviceHeaders(),
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    ...(payload ? { body: JSON.stringify(payload) } : {}),
  });
  if (!response.ok) {
    const body = await response.json().catch(() => null) as { detail?: string } | null;
    throw new Error(body?.detail ?? "تعذر تنفيذ الطلب");
  }
  return await response.json() as T;
}

function filterQuestions(records: YouthVentingQuestion[], filters: VentingFilters): YouthVentingQuestion[] {
  return records
    .filter((record) => filters.status === "all" || record.status === filters.status)
    .filter((record) => filters.category === "all" || record.category === filters.category)
    .sort((left, right) => right.created_at.localeCompare(left.created_at));
}

async function saveServerQuestions(user: User, records: YouthVentingQuestion[]): Promise<YouthVentingQuestion[]> {
  const cached = records.map((record) => ({ ...record, cache_owner_id: user.id }));
  await db.transaction("rw", db.ventingQuestions, async () => {
    for (const record of cached) {
      const duplicate = await db.ventingQuestions
        .where("client_sync_id").equals(record.client_sync_id)
        .filter((local) => local.cache_owner_id === user.id)
        .first();
      if (duplicate && duplicate.id !== record.id) await db.ventingQuestions.delete(duplicate.id);
      await db.ventingQuestions.put(record);
    }
  });
  return cached;
}

export async function listVentingQuestions(user: User, filters: VentingFilters): Promise<YouthVentingQuestion[]> {
  const ownerId = requireOwner(user);
  const params = new URLSearchParams();
  if (filters.status !== "all") params.set("status", filters.status);
  if (filters.category !== "all") params.set("category", filters.category);
  params.set("limit", "200");

  try {
    const serverRecords = await request<YouthVentingQuestion[]>(
      `/api/v1/youth-venting/questions?${params.toString()}`,
      "GET",
    );
    await saveServerQuestions(user, serverRecords);
  } catch (error) {
    if (!isNetworkError(error)) throw error;
  }

  const localRecords = onlyOwned(await db.ventingQuestions.toArray(), ownerId);
  return filterQuestions(localRecords, filters);
}

export async function submitVentingQuestion(
  user: User,
  input: { category: YouthVentingCategory; message: string; is_anonymous: boolean },
): Promise<YouthVentingQuestion> {
  const ownerId = requireOwner(user);
  if (user.role !== "youth") throw new Error("إرسال الرسائل متاح للشباب فقط");
  if (!user.unit_id) throw new Error("يلزم إسنادك إلى مجموعة قبل إرسال الرسالة");

  const clientSyncId = globalThis.crypto?.randomUUID?.()
    ?? `vent-${Date.now()}-${Math.random().toString(36).slice(2)}`;
  const now = new Date().toISOString();
  const localRecord: YouthVentingQuestion = {
    id: clientSyncId,
    client_sync_id: clientSyncId,
    unit_id: user.unit_id,
    unit_name: "مجموعتي",
    category: input.category,
    message: input.message.trim(),
    is_anonymous: input.is_anonymous,
    sender_display_name: "أنت",
    status: "pending",
    reply: null,
    replied_by: null,
    replied_by_name: null,
    replied_at: null,
    created_at: now,
    updated_at: now,
    cache_owner_id: ownerId,
  };
  await db.ventingQuestions.put(localRecord);

  try {
    const saved = await request<YouthVentingQuestion>("/api/v1/youth-venting/questions", "POST", {
      client_sync_id: clientSyncId,
      category: input.category,
      message: input.message.trim(),
      is_anonymous: input.is_anonymous,
    });
    await db.transaction("rw", db.ventingQuestions, async () => {
      if (saved.id !== localRecord.id) await db.ventingQuestions.delete(localRecord.id);
      await db.ventingQuestions.put({ ...saved, cache_owner_id: ownerId });
    });
    return { ...saved, cache_owner_id: ownerId };
  } catch (error) {
    if (isNetworkError(error)) {
      await enqueueMutation("POST", "/api/v1/youth-venting/questions", {
        client_sync_id: clientSyncId,
        category: input.category,
        message: input.message.trim(),
        is_anonymous: input.is_anonymous,
      });
      return localRecord;
    }
    await db.ventingQuestions.delete(localRecord.id);
    throw error;
  }
}

export async function replyToVentingQuestion(
  user: User,
  question: YouthVentingQuestion,
  message: string,
): Promise<YouthVentingQuestion> {
  const ownerId = requireOwner(user);
  if (question.cache_owner_id !== ownerId) throw new Error("لا يمكن تعديل رسالة خارج نطاق حسابك");
  const cleanMessage = message.trim();
  if (cleanMessage.length < 2) throw new Error("اكتب ردًا من حرفين على الأقل");

  try {
    const updated = await request<YouthVentingQuestion>(
      `/api/v1/youth-venting/questions/${encodeURIComponent(question.id)}/reply`,
      "PATCH",
      { message: cleanMessage },
    );
    const owned = { ...updated, cache_owner_id: ownerId };
    await db.ventingQuestions.put(owned);
    return owned;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const now = new Date().toISOString();
    const optimistic: YouthVentingQuestion = {
      ...question,
      reply: cleanMessage,
      status: "answered",
      replied_by: user.id,
      replied_by_name: user.full_name,
      replied_at: now,
      updated_at: now,
      cache_owner_id: ownerId,
    };
    await db.ventingQuestions.put(optimistic);
    await enqueueMutation("PATCH", `/api/v1/youth-venting/questions/${encodeURIComponent(question.id)}/reply`, {
      message: cleanMessage,
    });
    return optimistic;
  }
}

export async function archiveVentingQuestion(
  user: User,
  question: YouthVentingQuestion,
): Promise<YouthVentingQuestion> {
  const ownerId = requireOwner(user);
  if (question.cache_owner_id !== ownerId) throw new Error("لا يمكن تعديل رسالة خارج نطاق حسابك");

  try {
    const updated = await request<YouthVentingQuestion>(
      `/api/v1/youth-venting/questions/${encodeURIComponent(question.id)}/archive`,
      "PATCH",
    );
    const owned = { ...updated, cache_owner_id: ownerId };
    await db.ventingQuestions.put(owned);
    return owned;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const optimistic: YouthVentingQuestion = {
      ...question,
      status: "archived",
      updated_at: new Date().toISOString(),
      cache_owner_id: ownerId,
    };
    await db.ventingQuestions.put(optimistic);
    await enqueueMutation("PATCH", `/api/v1/youth-venting/questions/${encodeURIComponent(question.id)}/archive`, {});
    return optimistic;
  }
}

export async function getUnansweredVentingCount(user: User): Promise<number> {
  const ownerId = requireOwner(user);
  if (!["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"].includes(user.role)) {
    return 0;
  }
  try {
    const result = await request<{ count: number }>("/api/v1/youth-venting/unanswered-count", "GET");
    return result.count;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const localRecords = onlyOwned(await db.ventingQuestions.toArray(), ownerId);
    return localRecords.filter((record) => record.status === "pending").length;
  }
}
