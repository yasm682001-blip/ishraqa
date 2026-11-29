import { hash } from "bcryptjs";
import { deviceHeaders } from "./device";
import { db, saveCachedCollection } from "./offline/db";
import { onlyOwned } from "./offline/ownership";
import { enqueueMutation, syncQueuedOperations } from "./offline/syncEngine";
import type { DashboardStats, PendingUser, Stage, Unit, User } from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
export const tokenKey = "ishraqa_token";
const userIdKey = "ishraqa_user_id";

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message);
  }
}

export function normalizePhone(value: string | null | undefined): string | null {
  if (!value) return null;
  let digits = value
    .replace(/[٠-٩]/g, (digit) => String("٠١٢٣٤٥٦٧٨٩".indexOf(digit)))
    .replace(/[۰-۹]/g, (digit) => String("۰۱۲۳۴۵۶۷۸۹".indexOf(digit)))
    .replace(/\D/g, "");
  if (!digits) return null;
  if (digits.startsWith("00")) digits = digits.slice(2);
  if (digits.length === 11 && digits.startsWith("01")) digits = `20${digits.slice(1)}`;
  return digits;
}

export interface AuditLogRecord {
  id: string;
  actor_id: string | null;
  actor_name: string | null;
  action: string;
  entity_type: string;
  entity_id: string | null;
  device_id: string | null;
  created_at: string;
}

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || !navigator.onLine;
}

function headers(): HeadersInit {
  const token = localStorage.getItem(tokenKey);
  return { ...deviceHeaders(), ...(token ? { Authorization: `Bearer ${token}` } : {}) };
}

async function request<T>(path: string, init: RequestInit = {}): Promise<T> {
  const method = init.method ?? "GET";
  try {
    const response = await fetch(`${API_URL}${path}`, {
      ...init,
      headers: { ...headers(), ...(init.headers ?? {}) }
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null) as { detail?: string } | null;
      throw new ApiError(body?.detail ?? "حدث خطأ أثناء تنفيذ الطلب", response.status);
    }
    return await response.json() as T;
  } catch (error) {
    if (error instanceof ApiError) throw error;
    if (!isNetworkError(error)) throw error;
    if (path === "/api/auth/login" || path === "/api/auth/register") {
      throw new ApiError("يلزم الاتصال بالإنترنت لتسجيل الدخول أو إنشاء الحساب", 503);
    }
    if (method === "GET") return readOffline<T>(path);
    if (!localStorage.getItem(tokenKey) || !localStorage.getItem(userIdKey)) {
      throw new ApiError("يلزم تسجيل الدخول قبل حفظ عملية للمزامنة", 401);
    }
    const payload = init.body ? JSON.parse(String(init.body)) as Record<string, unknown> : {};
    await applyOptimistic(path, method as "POST" | "PATCH" | "DELETE", payload);
    await enqueueMutation(method as "POST" | "PATCH" | "DELETE", path, payload);
    return offlineResult<T>(path, payload);
  }
}

async function readOffline<T>(path: string): Promise<T> {
  const ownerId = localStorage.getItem(userIdKey);
  if (path === "/api/auth/me") {
    const userId = ownerId;
    const user = userId ? await db.users.get(userId) : undefined;
    if (user) return user as T;
    throw new ApiError("لا توجد بيانات حساب محفوظة على هذا الجهاز", 503);
  }
  if (path === "/api/users" || path.startsWith("/api/users?")) return onlyOwned(await db.users.toArray(), ownerId) as T;
  if (path === "/api/v1/admin/pending-users") {
    const users = onlyOwned(await db.users.toArray(), ownerId);
    return users.filter((user) => user.status === "pending") as T;
  }
  if (path === "/api/units") return onlyOwned(await db.units.toArray(), ownerId) as T;
  if (path === "/api/stages") return onlyOwned(await db.stages.toArray(), ownerId) as T;
  if (path === "/api/dashboard") {
    const [allUsers, allUnits, allStages] = await Promise.all([db.users.toArray(), db.units.toArray(), db.stages.toArray()]);
    const users = onlyOwned(allUsers, ownerId);
    const units = onlyOwned(allUnits, ownerId);
    const stages = onlyOwned(allStages, ownerId);
    return {
      users_total: users.length,
      youth_total: users.filter((user) => user.role === "youth").length,
      educators_total: users.filter((user) => user.role === "educator").length,
      units_total: units.length,
      stages_total: stages.length
    } as T;
  }
  throw new ApiError("لا توجد بيانات محفوظة لهذا الطلب أثناء عدم الاتصال", 503);
}

async function applyOptimistic(
  path: string,
  method: "POST" | "PATCH" | "DELETE",
  payload: Record<string, unknown>
): Promise<void> {
  const now = new Date().toISOString();
  const ownerId = localStorage.getItem(userIdKey) ?? undefined;
  if (path === "/api/units" && method === "POST") {
    await db.units.put({ status: "active", ...payload, cache_owner_id: ownerId } as unknown as Unit);
  }
  if (path === "/api/stages" && method === "POST") {
    await db.stages.put({ status: "active", ...payload, cache_owner_id: ownerId } as unknown as Stage);
  }
  if (path === "/api/users" && method === "POST") {
    const profile = { ...payload };
    delete profile.password;
    delete profile.password_hash;
    await db.users.put({ status: "active", created_at: now, updated_at: now, link_code: null, ...profile, cache_owner_id: ownerId } as unknown as User);
  }
  if (path === "/api/auth/me" && method === "PATCH") {
    const user = ownerId ? await db.users.get(ownerId) : undefined;
    if (!user || user.cache_owner_id !== ownerId) {
      throw new ApiError("لا توجد بيانات ملف محفوظة لتحديثها أثناء عدم الاتصال", 503);
    }
    await db.users.put({ ...user, ...payload, updated_at: now });
  }
  const approvalMatch = path.match(/^\/api\/v1\/admin\/pending-users\/([^/?]+)\/approve$/);
  if (approvalMatch && method === "POST") {
    const pending = await db.users.get(approvalMatch[1]);
    if (!pending || pending.cache_owner_id !== ownerId || pending.status !== "pending") {
      throw new ApiError("لا يوجد طلب محفوظ لاعتماده أثناء عدم الاتصال", 404);
    }
    await db.users.put({ ...pending, status: "active", updated_at: now });
  }
  const match = path.match(/^\/api\/(users|units|stages)\/([^/?]+)$/);
  if (match && method === "PATCH") {
    const table = match[1] as "users" | "units" | "stages";
    await db[table].update(match[2], payload);
  }
}

function offlineResult<T>(path: string, payload: Record<string, unknown>): T {
  const safePayload = { ...payload };
  delete safePayload.password;
  delete safePayload.password_hash;
  const id = typeof safePayload.id === "string" ? safePayload.id : "";
  const now = new Date().toISOString();
  const base = { ...safePayload, id, status: safePayload.status ?? "active", created_at: now, updated_at: now };
  if (path === "/api/units") return { ...base, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined } as T;
  if (path === "/api/stages") return { ...base, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined } as T;
  if (path === "/api/users") return { ...base, link_code: null, cache_owner_id: localStorage.getItem(userIdKey) ?? undefined } as T;
  return {} as T;
}

export async function login(identifier: string, password: string): Promise<{ access_token: string; user: User }> {
  const data = await request<{ access_token: string; user: User }>("/api/auth/login", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ identifier, password })
  });
  localStorage.setItem(userIdKey, data.user.id);
  localStorage.setItem(tokenKey, data.access_token);
  await db.users.put({ ...data.user, cache_owner_id: data.user.id });
  if (navigator.onLine) void syncQueuedOperations();
  return data;
}

export async function register(
  full_name: string,
  email: string,
  password: string,
  role: "youth" | "parent" = "youth",
  phone?: string,
  guardian_phone?: string,
): Promise<User> {
  const data = await request<{ access_token: string; user: User }>("/api/auth/register", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      full_name, email, password, role,
      phone: normalizePhone(phone),
      guardian_phone: normalizePhone(guardian_phone),
    })
  });
  if (data.user.status === "pending") return data.user;
  localStorage.setItem(userIdKey, data.user.id);
  localStorage.setItem(tokenKey, data.access_token);
  await db.users.put({ ...data.user, cache_owner_id: data.user.id });
  if (navigator.onLine) void syncQueuedOperations();
  return data.user;
}

export async function updateMyContacts(payload: { phone?: string | null; guardian_phone?: string | null }): Promise<User> {
  const normalized = {
    ...(Object.prototype.hasOwnProperty.call(payload, "phone") ? { phone: normalizePhone(payload.phone) } : {}),
    ...(Object.prototype.hasOwnProperty.call(payload, "guardian_phone") ? { guardian_phone: normalizePhone(payload.guardian_phone) } : {}),
  };
  const updated = await request<User>("/api/auth/me", {
    method: "PATCH",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(normalized)
  });
  if (updated.id) {
    const ownerId = localStorage.getItem(userIdKey);
    await db.users.put({ ...updated, ...(ownerId ? { cache_owner_id: ownerId } : {}) });
    return updated;
  }
  const ownerId = localStorage.getItem(userIdKey);
  const cached = ownerId ? await db.users.get(ownerId) : undefined;
  if (cached) return cached;
  throw new ApiError("تعذر تحديث بيانات التواصل", 503);
}

export async function loadPendingUsers(): Promise<PendingUser[]> {
  const pending = await request<PendingUser[]>("/api/v1/admin/pending-users");
  const ownerId = localStorage.getItem(userIdKey);
  if (ownerId) {
    await Promise.all(pending.map((user) => db.users.put({ ...user, cache_owner_id: ownerId })));
  }
  return pending;
}

export async function approvePendingUser(userId: string): Promise<User> {
  const approved = await request<User>(`/api/v1/admin/pending-users/${userId}/approve`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({})
  });
  if (approved.id) {
    const ownerId = localStorage.getItem(userIdKey);
    await db.users.put({ ...approved, ...(ownerId ? { cache_owner_id: ownerId } : {}) });
    return approved;
  }
  const cached = await db.users.get(userId);
  if (cached) return cached;
  throw new ApiError("تمت إضافة طلب الاعتماد للمزامنة، لكن لا توجد بيانات محفوظة للعرض", 503);
}

export async function loadData(): Promise<{ user: User; units: Unit[]; stages: Stage[]; users: User[]; stats: DashboardStats }> {
  const [user, units, stages, users, stats] = await Promise.all([
    request<User>("/api/auth/me"),
    request<Unit[]>("/api/units"),
    request<Stage[]>("/api/stages"),
    request<User[]>("/api/users"),
    request<DashboardStats>("/api/dashboard")
  ]);
  await Promise.all([
    db.users.put({ ...user, cache_owner_id: user.id }),
    saveCachedCollection("units", units),
    saveCachedCollection("stages", stages),
    saveCachedCollection("users", users)
  ]);
  return { user, units, stages, users, stats };
}

export function loadAuditLogs(limit = 100): Promise<AuditLogRecord[]> {
  return request<AuditLogRecord[]>(`/api/audit-logs?limit=${limit}`);
}

export function createUnit(payload: Omit<Unit, "status">): Promise<Unit> {
  return request<Unit>("/api/units", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  });
}

export function updateUnit(unitId: string, payload: Pick<Unit, "supervisor_id">): Promise<Unit> {
  return request<Unit>(`/api/units/${unitId}`, {
    method: "PATCH", headers: { "Content-Type": "application/json" }, body: JSON.stringify(payload)
  });
}

export async function createUser(payload: {
  id: string; full_name: string; email: string; password: string; role: "youth" | "educator" | "parent";
  unit_id: string | null; stage_id: string | null; phone?: string | null; guardian_phone?: string | null;
}): Promise<User> {
  if (new TextEncoder().encode(payload.password).length > 72) {
    throw new Error("كلمة المرور يجب ألا تتجاوز 72 بايتًا");
  }
  const password_hash = await hash(payload.password, 12);
  const profile = {
    id: payload.id,
    full_name: payload.full_name,
    email: payload.email,
    role: payload.role,
    phone: normalizePhone(payload.phone),
    guardian_phone: payload.role === "youth" ? normalizePhone(payload.guardian_phone) : null,
    unit_id: payload.role === "parent" ? null : payload.unit_id,
    stage_id: payload.role === "parent" ? null : payload.stage_id
  };
  return request<User>("/api/users", {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ ...profile, password_hash })
  });
}
