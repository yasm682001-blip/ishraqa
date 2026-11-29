import { deviceHeaders } from "./device";
import { db } from "./offline/db";
import { onlyOwned } from "./offline/ownership";
import { enqueueMutation } from "./offline/syncEngine";
import type {
  CareNote, CareNoteStatus, HierarchyAssignment, HierarchySnapshot, HierarchySummary, HierarchyUnit, Unit, User
} from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";

function authHeaders(): HeadersInit {
  const token = localStorage.getItem("ishraqa_token");
  return {
    ...deviceHeaders(),
    ...(token ? { Authorization: `Bearer ${token}` } : {}),
    "Content-Type": "application/json",
  };
}

function isNetworkError(error: unknown): boolean {
  return error instanceof TypeError || !navigator.onLine;
}

function calculateHierarchy(units: Unit[], users: User[], assignments: HierarchyAssignment[], actor: User): HierarchySummary {
  const children = new Map<string, string[]>();
  const unitById = new Map(units.map((unit) => [unit.id, unit]));
  for (const unit of units) {
    if (unit.parent_id) children.set(unit.parent_id, [...(children.get(unit.parent_id) ?? []), unit.id]);
  }
  const enriched: HierarchyUnit[] = units.map((unit) => {
    const descendants = new Set([unit.id]);
    const pending = [unit.id];
    while (pending.length) {
      for (const childId of children.get(pending.pop()!) ?? []) {
        if (!descendants.has(childId)) {
          descendants.add(childId);
          pending.push(childId);
        }
      }
    }
    const descendantUnits = [...descendants].flatMap((id) => unitById.has(id) ? [unitById.get(id)!] : []);
    const descendantUsers = users.filter((person) => person.unit_id && descendants.has(person.unit_id));
    const supervisor = users.find((person) => person.id === unit.supervisor_id);
    const educator = users.find((person) => person.id === (unit.educator_id ?? unit.supervisor_id));
    return {
      ...unit,
      supervisor_name: supervisor?.full_name ?? null,
      educator_name: educator?.role === "educator" ? educator.full_name : null,
      group_count: descendantUnits.filter((item) => item.unit_type === "group").length,
      educator_count: descendantUsers.filter((person) => person.role === "educator").length,
      youth_count: descendantUsers.filter((person) => person.role === "youth").length,
    };
  });
  const scopeNames: Partial<Record<User["role"], string>> = {
    super_admin: "إشراف المنظومة",
    general_supervisor: "الإشراف العام",
    sector_supervisor: "إشراف القطاع",
    branch_supervisor: "إشراف الشعبة",
    educator: "إشراف المجموعة",
  };
  const unitName = units.find((unit) => unit.id === actor.unit_id)?.name;
  return {
    scope_label: [scopeNames[actor.role] ?? "نطاق الإشراف", unitName].filter(Boolean).join(" · "),
    groups_total: units.filter((unit) => unit.unit_type === "group").length,
    educators_total: users.filter((person) => person.role === "educator").length,
    youth_total: users.filter((person) => person.role === "youth").length,
    units: enriched,
    assignments,
  };
}

async function mergePendingAssignments(assignments: HierarchyAssignment[], ownerId: string): Promise<HierarchyAssignment[]> {
  const pending = (await db.sync_queue.toArray()).filter((job) => job.ownerId === ownerId);
  const merged = new Map(assignments.map((item) => [item.id, item]));
  for (const job of pending) {
    if (job.url === "/api/v1/hierarchy/assignments" && job.method === "POST") {
      const id = typeof job.payload.id === "string" ? job.payload.id : "";
      const local = id ? await db.hierarchyAssignments.get(id) : undefined;
      if (local) merged.set(local.id, local);
    } else if (job.method === "DELETE" && job.url.startsWith("/api/v1/hierarchy/assignments/")) {
      merged.delete(job.url.split("/").pop() ?? "");
    }
  }
  return [...merged.values()];
}

export async function loadHierarchy(actor: User, fallbackUnits: Unit[], fallbackUsers: User[]): Promise<HierarchySummary> {
  const ownerId = actor.id;
  if (navigator.onLine) {
    try {
      const response = await fetch(`${API_URL}/api/v1/hierarchy`, { headers: authHeaders() });
      if (!response.ok) throw new Error(`تعذر تحميل الهيكل الإشرافي: ${await response.text()}`);
      const result = await response.json() as HierarchySummary;
      const assignments = await mergePendingAssignments(result.assignments, ownerId);
      const snapshot = { ...result, assignments, cache_owner_id: ownerId };
      await db.transaction("rw", db.hierarchySnapshots, db.hierarchyAssignments, async () => {
        await db.hierarchySnapshots.put({ ...snapshot, id: "current" } as HierarchySnapshot);
        await db.hierarchyAssignments.where("cache_owner_id").equals(ownerId).delete();
        await db.hierarchyAssignments.bulkPut(assignments.map((item) => ({ ...item, cache_owner_id: ownerId })));
      });
      return snapshot;
    } catch (error) {
      if (!isNetworkError(error)) throw error;
    }
  }
  const [snapshot, cachedUnits, cachedUsers, cachedAssignments] = await Promise.all([
    db.hierarchySnapshots.get("current"),
    db.units.toArray(),
    db.users.toArray(),
    db.hierarchyAssignments.toArray(),
  ]);
  if (snapshot?.cache_owner_id === ownerId) {
    const assignments = await mergePendingAssignments(snapshot.assignments, ownerId);
    return { ...snapshot, assignments };
  }
  const units = onlyOwned(cachedUnits, ownerId);
  const users = onlyOwned(cachedUsers, ownerId);
  const assignments = onlyOwned(cachedAssignments, ownerId);
  return calculateHierarchy(units.length ? units : fallbackUnits, users.length ? users : fallbackUsers, assignments, actor);
}

async function mergePendingCareNotes(notes: CareNote[], ownerId: string): Promise<CareNote[]> {
  const pending = (await db.sync_queue.toArray()).filter((job) => job.ownerId === ownerId);
  const merged = new Map(notes.map((item) => [item.id, item]));
  for (const job of pending) {
    if (job.url === "/api/v1/care-notes" && job.method === "POST") {
      const id = typeof job.payload.id === "string" ? job.payload.id : "";
      const local = id ? await db.careNotes.get(id) : undefined;
      if (local) merged.set(local.id, local);
    } else if (job.method === "PATCH" && job.url.startsWith("/api/v1/care-notes/")) {
      const id = job.url.split("/").pop() ?? "";
      const local = await db.careNotes.get(id);
      if (local) merged.set(local.id, local);
    }
  }
  return [...merged.values()].sort((left, right) => right.created_at.localeCompare(left.created_at));
}

export async function loadCareNotes(): Promise<CareNote[]> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) return [];
  if (navigator.onLine) {
    try {
      const response = await fetch(`${API_URL}/api/v1/care-notes`, { headers: authHeaders() });
      if (!response.ok) throw new Error(`تعذر تحميل مذكرات المتابعة: ${await response.text()}`);
      const remote = await response.json() as CareNote[];
      const notes = await mergePendingCareNotes(remote, ownerId);
      const visibleIds = new Set(notes.map((item) => item.id));
      const stale = onlyOwned(await db.careNotes.toArray(), ownerId)
        .filter((item) => !visibleIds.has(item.id))
        .map((item) => item.id);
      await db.transaction("rw", db.careNotes, async () => {
        await db.careNotes.bulkDelete(stale);
        await db.careNotes.bulkPut(notes.map((item) => ({ ...item, cache_owner_id: ownerId })));
      });
      return notes;
    } catch (error) {
      if (!isNetworkError(error)) throw error;
    }
  }
  return onlyOwned(await db.careNotes.toArray(), ownerId).sort(
    (left, right) => right.created_at.localeCompare(left.created_at)
  );
}

export async function createCareNote(
  input: Omit<CareNote, "unit_name" | "youth_name" | "sender_id" | "sender_name" | "recipient_id" | "recipient_name" | "status" | "resolution_note" | "resolved_at" | "created_at" | "cache_owner_id">
    & { message: string }
): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("يلزم تسجيل الدخول قبل حفظ مذكرة المتابعة");
  const unit = await db.units.get(input.unit_id);
  const youth = input.youth_id ? await db.users.get(input.youth_id) : undefined;
  const sender = await db.users.get(ownerId);
  const note: CareNote = {
    ...input,
    unit_name: unit?.name ?? "",
    youth_name: youth?.full_name ?? null,
    sender_id: ownerId,
    sender_name: sender?.full_name ?? "",
    recipient_id: "",
    recipient_name: "يُحدّد عند المزامنة",
    status: "open",
    resolution_note: null,
    resolved_at: null,
    created_at: new Date().toISOString(),
    cache_owner_id: ownerId,
  };
  await db.careNotes.put(note);
  const { unit_id, youth_id, category, priority, title, message, id } = note;
  await enqueueMutation("POST", "/api/v1/care-notes", {
    id, unit_id, youth_id, category, priority, title, message,
  });
}

export async function updateCareNote(
  note: CareNote,
  status: CareNoteStatus,
  resolution_note: string | null
): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("يلزم تسجيل الدخول قبل تحديث مذكرة المتابعة");
  const updated = {
    ...note,
    status,
    resolution_note,
    resolved_at: status === "resolved" ? new Date().toISOString() : note.resolved_at,
  };
  await db.careNotes.put(updated);
  await enqueueMutation("PATCH", `/api/v1/care-notes/${note.id}`, { status, resolution_note });
}

export async function assignSupervisor(unitId: string, person: User): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("يلزم تسجيل الدخول قبل حفظ إسناد الإشراف");
  const assignment: HierarchyAssignment = {
    id: crypto.randomUUID(),
    unit_id: unitId,
    user_id: person.id,
    user_name: person.full_name,
    user_role: person.role,
    created_at: new Date().toISOString(),
    cache_owner_id: ownerId,
  };
  await db.hierarchyAssignments.put(assignment);
  await enqueueMutation("POST", "/api/v1/hierarchy/assignments", {
    id: assignment.id, unit_id: unitId, user_id: person.id,
  });
}

export async function removeSupervisorAssignment(assignmentId: string): Promise<void> {
  const ownerId = localStorage.getItem("ishraqa_user_id");
  if (!ownerId) throw new Error("يلزم تسجيل الدخول قبل تعديل إسناد الإشراف");
  await db.hierarchyAssignments.delete(assignmentId);
  await enqueueMutation("DELETE", `/api/v1/hierarchy/assignments/${assignmentId}`, {});
}
