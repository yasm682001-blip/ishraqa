import type { EntityTable } from "dexie";
import { deviceHeaders } from "./device";
import { db, type SyncJob } from "./offline/db";
import { enqueueMutation } from "./offline/syncEngine";
import type {
  BrotherhoodCompanion,
  BrotherhoodInteraction,
  GamificationSummary,
  RewardItem,
  RewardRedemption,
  ShariaQuestion,
  ShariaReviewStatus,
  User,
} from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const tokenKey = "ishraqa_token";
const ownerKey = "ishraqa_user_id";

export interface PhaseFourWorkspace {
  companions: BrotherhoodCompanion[];
  interactions: BrotherhoodInteraction[];
  rewards: RewardItem[];
  redemptions: RewardRedemption[];
  questions: ShariaQuestion[];
  gamification: GamificationSummary;
}

function currentOwner(): string {
  const ownerId = localStorage.getItem(ownerKey);
  if (!ownerId) throw new Error("يلزم تسجيل الدخول لاستخدام وحدات المرحلة الرابعة");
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

async function cachedRecords<T extends CachedRecord>(table: EntityTable<T, "id">): Promise<T[]> {
  const ownerId = currentOwner();
  return (await table.toArray()).filter((record) => record.cache_owner_id === ownerId);
}

function pendingRecordIds(jobs: SyncJob[]): Set<string> {
  return new Set(jobs.flatMap((job) => {
    const payloadId = job.payload.id;
    const parts = job.url.split("?")[0].split("/").filter(Boolean);
    const last = parts.at(-1);
    const pathId = ["review", "resolve"].includes(last ?? "") ? parts.at(-2) : last;
    return typeof payloadId === "string" ? [payloadId] : pathId ? [pathId] : [];
  }));
}

async function loadList<T extends CachedRecord>(
  path: string,
  table: EntityTable<T, "id">,
): Promise<T[]> {
  try {
    const records = await request<T[]>(path);
    const ownerId = currentOwner();
    const [cached, jobs]: [T[], SyncJob[]] = await Promise.all([
      cachedRecords(table),
      db.sync_queue.where("ownerId").equals(ownerId).toArray(),
    ]);
    const pendingIds = pendingRecordIds(jobs);
    await table.bulkPut(records
      .filter((record) => !pendingIds.has(record.id))
      .map((record) => ({ ...record, cache_owner_id: ownerId })));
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

async function mutate<T extends CachedRecord>(
  method: "POST" | "PATCH",
  path: string,
  payload: object,
  table: EntityTable<T, "id">,
  optimistic: T,
): Promise<T> {
  currentOwner();
  const body = JSON.stringify(payload);
  let saved: T;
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
  const ownerId = currentOwner();
  const owned = { ...saved, cache_owner_id: ownerId };
  await table.put(owned);
  return owned;
}

export async function loadGamificationSummary(userId: string): Promise<GamificationSummary> {
  const ownerId = currentOwner();
  try {
    const summary = await request<GamificationSummary>(
      `/api/v1/gamification/summary?user_id=${encodeURIComponent(userId)}`,
    );
    await db.badges.bulkPut(summary.badges.map((badge) => ({ ...badge, cache_owner_id: ownerId })));
    return summary;
  } catch (error) {
    if (!isNetworkError(error)) throw error;
    const [points, badges] = await Promise.all([db.points.toArray(), cachedRecords(db.badges)]);
    const trackPoints: Record<string, number> = {
      worship_mosque: 0,
      quran_sciences: 0,
      academic_admin: 0,
      brotherhood_compass: 0,
      general: 0,
    };
    for (const entry of points) {
      if (entry.user_id === userId && entry.status === "active") {
        const track = entry.track ?? "general";
        trackPoints[track] = (trackPoints[track] ?? 0) + entry.points;
      }
    }
    const total = Object.values(trackPoints).reduce((sum, points) => sum + points, 0);
    return {
      user_id: userId,
      total_points: total,
      track_points: trackPoints,
      badges: badges.map((badge) => {
        const earned = badge.earned || trackPoints[badge.track] >= badge.threshold_points;
        return { ...badge, track_points: trackPoints[badge.track] ?? badge.track_points, earned };
      }),
    };
  }
}

export async function loadPhaseFourWorkspace(
  user: User,
  targetUserId?: string,
): Promise<PhaseFourWorkspace> {
  const targetId = targetUserId ?? (user.role === "youth" ? user.id : "");
  const emptyGamification: GamificationSummary = {
    user_id: "",
    total_points: 0,
    track_points: {},
    badges: [],
  };
  const [companions, interactions, rewards, redemptions, questions, gamification] = await Promise.all([
    loadList("/api/v1/brotherhood/companions", db.brotherhoodCompanions),
    loadList("/api/v1/brotherhood/interactions", db.brotherhoodInteractions),
    loadList("/api/v1/rewards", db.rewards),
    loadList(
      user.role === "youth"
        ? `/api/v1/rewards/redemptions?user_id=${encodeURIComponent(user.id)}`
        : "/api/v1/rewards/redemptions",
      db.rewardRedemptions,
    ),
    loadList("/api/v1/sharia-qa", db.shariaQuestions),
    targetId ? loadGamificationSummary(targetId) : Promise.resolve(emptyGamification),
  ]);
  return { companions, interactions, rewards, redemptions, questions, gamification };
}

export async function sendBrotherhoodCard(
  receiverId: string,
  interactionType: BrotherhoodInteraction["interaction_type"],
  message: string,
): Promise<BrotherhoodInteraction> {
  const ownerId = currentOwner();
  const now = new Date().toISOString();
  const record: BrotherhoodInteraction = {
    id: crypto.randomUUID(),
    sender_id: ownerId,
    receiver_id: receiverId,
    interaction_type: interactionType,
    message,
    is_resolved: false,
    created_at: now,
    updated_at: now,
  };
  return mutate("POST", "/api/v1/brotherhood/interactions", {
    id: record.id,
    receiver_id: receiverId,
    interaction_type: interactionType,
    message,
  }, db.brotherhoodInteractions, record);
}

export async function resolveSupportRequest(
  interaction: BrotherhoodInteraction,
): Promise<BrotherhoodInteraction> {
  const updated = { ...interaction, is_resolved: true, updated_at: new Date().toISOString() };
  return mutate(
    "PATCH",
    `/api/v1/brotherhood/interactions/${interaction.id}`,
    { is_resolved: true },
    db.brotherhoodInteractions,
    updated,
  );
}

export async function requestReward(
  reward: RewardItem,
  requestNote: string,
): Promise<RewardRedemption> {
  const ownerId = currentOwner();
  const now = new Date().toISOString();
  const record: RewardRedemption = {
    id: crypto.randomUUID(),
    user_id: ownerId,
    reward_id: reward.id,
    reward_title: reward.title,
    point_cost: reward.point_cost,
    status: "pending",
    request_note: requestNote || null,
    reviewed_by: null,
    reviewed_at: null,
    review_notes: null,
    created_at: now,
  };
  return mutate("POST", "/api/v1/rewards/redemptions", {
    id: record.id,
    reward_id: reward.id,
    request_note: record.request_note,
  }, db.rewardRedemptions, record);
}

export async function reviewReward(
  redemption: RewardRedemption,
  status: "approved" | "rejected",
  reviewNotes: string,
): Promise<RewardRedemption> {
  const ownerId = currentOwner();
  const updated = {
    ...redemption,
    status,
    reviewed_by: ownerId,
    reviewed_at: new Date().toISOString(),
    review_notes: reviewNotes || null,
  };
  return mutate("PATCH", `/api/v1/rewards/redemptions/${redemption.id}`, {
    status,
    review_notes: updated.review_notes,
  }, db.rewardRedemptions, updated);
}

export async function askShariaQuestion(
  question: string,
  domainId: string | null,
  stageId: string | null,
): Promise<ShariaQuestion> {
  const ownerId = currentOwner();
  const now = new Date().toISOString();
  const record: ShariaQuestion = {
    id: crypto.randomUUID(),
    question,
    answer: null,
    domain_id: domainId,
    stage_id: stageId,
    submitted_by: ownerId,
    reviewed_by: null,
    review_status: "pending_review",
    review_notes: null,
    created_at: now,
    updated_at: now,
  };
  return mutate("POST", "/api/v1/sharia-qa", {
    id: record.id,
    question,
    domain_id: domainId,
    stage_id: stageId,
  }, db.shariaQuestions, record);
}

export async function reviewShariaQuestion(
  question: ShariaQuestion,
  answer: string,
  status: Exclude<ShariaReviewStatus, "pending_review">,
  notes: string,
): Promise<ShariaQuestion> {
  const ownerId = currentOwner();
  const updated = {
    ...question,
    answer: answer || null,
    review_status: status,
    review_notes: notes || null,
    reviewed_by: ownerId,
    updated_at: new Date().toISOString(),
  };
  return mutate("POST", `/api/v1/sharia-qa/${question.id}/review`, {
    answer: updated.answer,
    review_status: status,
    review_notes: updated.review_notes,
  }, db.shariaQuestions, updated);
}
