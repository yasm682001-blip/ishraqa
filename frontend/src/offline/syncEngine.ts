import { Network } from "@capacitor/network";
import { deviceHeaders } from "../device";
import { db } from "./db";
import { sortSyncOperations, type SyncOperation } from "./operations";
import type {
  BrotherhoodInteraction, DailyWorshipRecord, ParentMessage, ParentStudentLink, ReformerCompassRecord,
  RewardRedemption, ScheduleEventRecord, ShariaQuestion, CareNote, HierarchyAssignment, User,
  YouthVentingQuestion
} from "../types";

type SyncListener = (pending: number, syncing: boolean, error: string | null) => void;
const listeners = new Set<SyncListener>();
let syncing = false;
let activeSync: Promise<void> | null = null;
let syncError: string | null = null;
let started = false;

async function notify(): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  const pending = ownerId ? await db.sync_queue.where("ownerId").equals(ownerId).count() : 0;
  for (const listener of listeners) listener(pending, syncing, syncError);
}

export function subscribeSync(listener: SyncListener): () => void {
  listeners.add(listener);
  void notify();
  return () => listeners.delete(listener);
}

export async function enqueueMutation(
  method: "POST" | "PATCH" | "DELETE",
  url: string,
  payload: Record<string, unknown>
): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("يلزم تسجيل الدخول قبل حفظ عملية للمزامنة");
  await db.sync_queue.add({ method, url, payload, queuedAt: new Date().toISOString(), ownerId });
  syncError = null;
  await notify();
  if (navigator.onLine) void syncQueuedOperations();
}

export async function enqueueBatchOperation(operation: SyncOperation): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("يلزم تسجيل الدخول قبل حفظ عملية للمزامنة");
  await db.sync_queue.add({
    method: "POST",
    url: "/api/v1/sync/batch",
    payload: {},
    batchOperation: operation,
    queuedAt: operation.occurred_at,
    ownerId
  });
  syncError = null;
  await notify();
}

export async function syncQueuedOperations(): Promise<void> {
  if (activeSync) {
    await activeSync;
    return;
  }
  if (!navigator.onLine) return;
  const token = localStorage.getItem("ishraqa_token");
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!token || !ownerId) return;
  activeSync = performSync(token, ownerId);
  try {
    await activeSync;
  } finally {
    activeSync = null;
  }
}

async function performSync(token: string, ownerId: string): Promise<void> {
  syncing = true;
  syncError = null;
  await notify();
  try {
    const jobs = await db.sync_queue.where("ownerId").equals(ownerId).sortBy("id");
    const batchJobs = jobs.filter((job) => job.url === "/api/v1/sync/batch" && job.batchOperation);
    if (batchJobs.length) {
      const operations = sortSyncOperations(batchJobs.map((job) => job.batchOperation!));
      const response = await fetch(`${import.meta.env.VITE_API_URL ?? "http://localhost:8000"}/api/v1/sync/batch`, {
        method: "POST",
        headers: { "Content-Type": "application/json", ...deviceHeaders(), Authorization: `Bearer ${token}` },
        body: JSON.stringify({ operations })
      });
      if (!response.ok) throw new Error(`تعذرت مزامنة العمليات الجماعية: ${await response.text()}`);
      await response.json();
      await db.sync_queue.bulkDelete(batchJobs.flatMap((job) => job.id === undefined ? [] : [job.id]));
      await notify();
    }
    for (const job of jobs) {
      if (job.url === "/api/v1/sync/batch") continue;
      const response = await fetch(`${import.meta.env.VITE_API_URL ?? "http://localhost:8000"}${job.url}`, {
        method: job.method,
        headers: { "Content-Type": "application/json", ...deviceHeaders(), Authorization: `Bearer ${token}` },
        body: JSON.stringify(job.payload)
      });
      if (!response.ok) {
        const detail = await response.text();
        throw new Error(`تعذرت مزامنة عملية ${job.url}: ${detail}`);
      }
      const result = response.status === 204
        ? {} as { id?: string; link_code?: string; [key: string]: unknown }
        : await response.json() as { id?: string; link_code?: string; [key: string]: unknown };
      if (result.id && job.url === "/api/v1/parent/links") {
        const queuedId = job.payload.id;
        if (typeof queuedId === "string" && queuedId !== result.id) await db.parentLinks.delete(queuedId);
        await db.parentLinks.put({ ...result, cache_owner_id: ownerId } as ParentStudentLink);
      }
      if (result.id && job.url === "/api/v1/parent/messages") {
        await db.parentMessages.put({ ...result, cache_owner_id: ownerId } as ParentMessage);
      }
      if (result.id && job.url.startsWith("/api/v1/brotherhood/interactions")) {
        await db.brotherhoodInteractions.put({ ...result, cache_owner_id: ownerId } as BrotherhoodInteraction);
      }
      if (result.id && job.url.startsWith("/api/v1/rewards/redemptions")) {
        await db.rewardRedemptions.put({ ...result, cache_owner_id: ownerId } as RewardRedemption);
      }
      if (result.id && job.url.startsWith("/api/v1/sharia-qa")) {
        await db.shariaQuestions.put({ ...result, cache_owner_id: ownerId } as ShariaQuestion);
      }
      if (result.id && job.url === "/api/v1/youth-venting/questions") {
        const clientSyncId = job.payload.client_sync_id;
        if (typeof clientSyncId === "string") {
          const local = await db.ventingQuestions
            .where("client_sync_id").equals(clientSyncId)
            .filter((record) => record.cache_owner_id === ownerId)
            .first();
          if (local && local.id !== result.id) await db.ventingQuestions.delete(local.id);
        }
        await db.ventingQuestions.put({ ...result, cache_owner_id: ownerId } as YouthVentingQuestion);
      }
      if (
        job.method === "PATCH"
        && job.url.startsWith("/api/v1/youth-venting/questions/")
        && result.id
      ) {
        await db.ventingQuestions.put({ ...result, cache_owner_id: ownerId } as YouthVentingQuestion);
      }
      if (result.id && job.url === "/api/v1/care-notes") {
        await db.careNotes.put({ ...result, cache_owner_id: ownerId } as CareNote);
      }
      if (result.id && job.url === "/api/v1/hierarchy/assignments") {
        const queuedId = job.payload.id;
        if (typeof queuedId === "string" && queuedId !== result.id) {
          await db.hierarchyAssignments.delete(queuedId);
        }
        await db.hierarchyAssignments.put({ ...result, cache_owner_id: ownerId } as HierarchyAssignment);
        const snapshot = await db.hierarchySnapshots.get("current");
        if (snapshot?.cache_owner_id === ownerId) {
          const assignments = snapshot.assignments.filter((item) => item.id !== queuedId && item.id !== result.id);
          await db.hierarchySnapshots.put({
            ...snapshot,
            assignments: [...assignments, { ...result, cache_owner_id: ownerId } as HierarchyAssignment],
          });
        }
      }
      if (job.method === "PATCH" && job.url.startsWith("/api/v1/care-notes/") && result.id) {
        await db.careNotes.put({ ...result, cache_owner_id: ownerId } as CareNote);
      }
      if (job.method === "DELETE" && job.url.startsWith("/api/v1/hierarchy/assignments/")) {
        const assignmentId = job.url.split("/").pop();
        if (assignmentId) {
          await db.hierarchyAssignments.delete(assignmentId);
          const snapshot = await db.hierarchySnapshots.get("current");
          if (snapshot?.cache_owner_id === ownerId) {
            await db.hierarchySnapshots.put({
              ...snapshot,
              assignments: snapshot.assignments.filter((item) => item.id !== assignmentId),
            });
          }
        }
      }
      if (result.id && job.url === "/api/users") {
        const cached = await db.users.get(result.id);
        if (cached) await db.users.put({ ...cached, ...result });
      }
      if (result.id && job.url === "/api/auth/me") {
        await db.users.put({ ...result, cache_owner_id: ownerId } as User);
      }
      const approvalMatch = job.url.match(/^\/api\/v1\/admin\/pending-users\/([^/?]+)\/approve$/);
      if (approvalMatch && result.id) {
        const cached = await db.users.get(approvalMatch[1]);
        if (cached) await db.users.put({ ...cached, ...result, cache_owner_id: ownerId });
      }
      if (result.id && job.url === "/api/units") {
        const cached = await db.units.get(result.id);
        if (cached) await db.units.put({ ...cached, ...result });
      }
      if (result.id && job.url === "/api/stages") {
        const cached = await db.stages.get(result.id);
        if (cached) await db.stages.put({ ...cached, ...result });
      }
      if (job.id !== undefined) await db.sync_queue.delete(job.id);
    }
    await pullPhaseOneData(token, ownerId);
  } catch (error) {
    syncError = error instanceof Error ? error.message : "تعذرت مزامنة البيانات";
  } finally {
    syncing = false;
    await notify();
  }

  async function pullPhaseOneData(token: string, ownerId: string): Promise<void> {
    const cursorKey = `ishraqa_sync_cursor_${ownerId}`;
    const since = localStorage.getItem(cursorKey);
    const query = since ? `?since=${encodeURIComponent(since)}` : "";
    const response = await fetch(
      `${import.meta.env.VITE_API_URL ?? "http://localhost:8000"}/api/v1/sync/pull${query}`,
      { headers: { ...deviceHeaders(), Authorization: `Bearer ${token}` } }
    );
    if (!response.ok) throw new Error(`تعذر تنزيل التغييرات المتزامنة: ${await response.text()}`);
    const pulled = await response.json() as {
      cursor: string;
      daily_worship_logs: DailyWorshipRecord[];
      reformer_compass_logs: ReformerCompassRecord[];
      schedule_events: ScheduleEventRecord[];
    };
    await db.transaction("rw", db.dailyWorship, db.reformerCompass, db.scheduleEvents, async () => {
      for (const record of pulled.daily_worship_logs) {
        const current = await db.dailyWorship.get(record.id);
        if (!current || current.sync_version <= record.sync_version) {
          await db.dailyWorship.put({ ...record, cache_owner_id: ownerId });
        }
      }
      for (const record of pulled.reformer_compass_logs) {
        const current = await db.reformerCompass.get(record.id);
        if (!current || current.sync_version <= record.sync_version) {
          await db.reformerCompass.put({ ...record, cache_owner_id: ownerId });
        }
      }
      for (const record of pulled.schedule_events) {
        await db.scheduleEvents.put({ ...record, cache_owner_id: ownerId });
      }
    });
    localStorage.setItem(cursorKey, pulled.cursor);
  }
}

export function startSyncEngine(): void {
  if (started) return;
  started = true;
  window.addEventListener("online", () => void syncQueuedOperations());
  window.addEventListener("focus", () => void syncQueuedOperations());
  void Network.addListener("networkStatusChange", ({ connected }) => {
    if (connected) void syncQueuedOperations();
  });
  if (navigator.onLine) void syncQueuedOperations();
}
