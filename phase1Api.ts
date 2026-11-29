import { db } from "./offline/db";
import { deviceHeaders } from "./device";
import { enqueueMutation } from "./offline/syncEngine";
import type {
  DailyWorshipRecord,
  PhaseOneDashboard,
  PrayerStatus,
  ReformerCompassRecord,
  ScheduleEventRecord,
  User,
} from "./types";

const API_URL = import.meta.env.VITE_API_URL ?? "http://localhost:8000";
const PRAYERS = ["fajr", "dhuhr", "asr", "maghrib", "isha"] as const;
const DEEDS = ["duha", "rawatib", "witr_qiyam", "morning_adhkar", "evening_adhkar"] as const;

export type DailyWorshipDraft = Omit<
  DailyWorshipRecord,
  "id" | "user_id" | "sync_version" | "updated_at" | "cache_owner_id"
> & { id?: string; user_id?: string; device_id?: string | null };

function authHeaders(): HeadersInit {
  const token = localStorage.getItem("ishraqa_token");
  return { ...deviceHeaders(), ...(token ? { Authorization: `Bearer ${token}` } : {}) };
}

async function getJson<T>(path: string): Promise<T> {
  const response = await fetch(`${API_URL}${path}`, { headers: authHeaders() });
  if (!response.ok) throw new Error(`تعذر تحميل بيانات المرحلة الأولى (${response.status})`);
  return await response.json() as T;
}

function buildOfflineDashboard(
  worship: DailyWorshipRecord[],
  compass: ReformerCompassRecord[],
  events: ScheduleEventRecord[],
): PhaseOneDashboard {
  const currentDate = new Date();
  const today = `${currentDate.getFullYear()}-${String(currentDate.getMonth() + 1).padStart(2, "0")}-${String(currentDate.getDate()).padStart(2, "0")}`;
  const todayLog = worship.find((entry) => entry.log_date === today) ?? null;
  const prayers = todayLog ? PRAYERS.filter((key) => todayLog[key] !== "missed").length : 0;
  const deeds = todayLog ? DEEDS.filter((key) => todayLog[key]).length : 0;
  return {
    worship: {
      logged_users: todayLog ? 1 : 0,
      prayers_recorded: prayers,
      prayer_total: todayLog ? 5 : 0,
      deeds_done: deeds,
      deeds_total: todayLog ? 5 : 0,
      completion_rate: todayLog ? Math.round((prayers + deeds) * 10) : 0,
      today_log: todayLog,
    },
    compass: {
      self_righteousness: compass.filter((item) => item.pillar === "self_righteousness").length,
      reforming_others: compass.filter((item) => item.pillar === "reforming_others").length,
      recent: compass.slice(0, 5).map((item) => ({
        id: item.id, title: item.title, pillar: item.pillar, log_date: item.log_date,
      })),
    },
    upcoming_events: events.filter((event) => event.start_time >= new Date().toISOString()).slice(0, 5),
  };
}

export async function loadPhaseOneData(user: User): Promise<{
  dashboard: PhaseOneDashboard;
  worship: DailyWorshipRecord[];
  compass: ReformerCompassRecord[];
}> {
  const ownerId = user.id;
  try {
    const [dashboard, worship, compass] = await Promise.all([
      getJson<PhaseOneDashboard>("/api/v1/phase1/dashboard"),
      getJson<DailyWorshipRecord[]>("/api/v1/phase1/daily-worship"),
      getJson<ReformerCompassRecord[]>("/api/v1/phase1/reformer-compass"),
    ]);
    await db.transaction("rw", db.dailyWorship, db.reformerCompass, db.scheduleEvents, async () => {
      await db.dailyWorship.bulkPut(worship.map((item) => ({ ...item, cache_owner_id: ownerId })));
      await db.reformerCompass.bulkPut(compass.map((item) => ({ ...item, cache_owner_id: ownerId })));
      await db.scheduleEvents.bulkPut(dashboard.upcoming_events.map((item) => ({ ...item, cache_owner_id: ownerId })));
    });
    return { dashboard, worship, compass };
  } catch (error) {
    if (navigator.onLine && !(error instanceof TypeError)) throw error;
    const [allWorship, allCompass, allEvents] = await Promise.all([
      db.dailyWorship.toArray(), db.reformerCompass.toArray(), db.scheduleEvents.toArray(),
    ]);
    const worship = allWorship.filter((item) => item.cache_owner_id === ownerId);
    const compass = allCompass.filter((item) => item.cache_owner_id === ownerId)
      .sort((left, right) => right.log_date.localeCompare(left.log_date));
    const events = allEvents.filter((item) => item.cache_owner_id === ownerId);
    return { dashboard: buildOfflineDashboard(worship, compass, events), worship, compass };
  }
}

export async function saveDailyWorship(
  user: User,
  draft: DailyWorshipDraft,
  existing?: DailyWorshipRecord,
): Promise<DailyWorshipRecord> {
  const ownerId = user.id;
  const now = new Date().toISOString();
  const id = draft.id ?? existing?.id ?? crypto.randomUUID();
  const record: DailyWorshipRecord = {
    ...existing,
    ...draft,
    id,
    user_id: draft.user_id ?? user.id,
    custom_deeds: draft.custom_deeds ?? existing?.custom_deeds ?? [],
    private_reflection: draft.private_reflection ?? existing?.private_reflection ?? null,
    share_with_mentor: draft.share_with_mentor ?? existing?.share_with_mentor ?? false,
    sync_version: existing?.sync_version ?? 1,
    updated_at: now,
    status: "active",
    cache_owner_id: ownerId,
  };
  await db.dailyWorship.put(record);
  const syncOperation = {
    entity: "daily_worship_logs",
    operation_id: id,
    occurred_at: now,
    payload: { ...record, cache_owner_id: undefined },
    action: "upsert",
  };
  try {
    if (!navigator.onLine) throw new TypeError("offline");
    const response = await fetch(`${API_URL}/api/v1/phase1/daily-worship`, {
      method: "POST",
      headers: { "Content-Type": "application/json", ...authHeaders() },
      body: JSON.stringify({ ...record, custom_deeds: record.custom_deeds }),
    });
    if (!response.ok) {
      const body = await response.json().catch(() => null) as { detail?: string } | null;
      throw new Error(body?.detail ?? "تعذر حفظ سجل المحاسبة");
    }
    const saved = await response.json() as DailyWorshipRecord;
    const owned = { ...saved, cache_owner_id: ownerId };
    await db.dailyWorship.put(owned);
    return owned;
  } catch (error) {
    if (navigator.onLine && !(error instanceof TypeError)) throw error;
    await enqueueMutation("POST", "/api/v1/sync/push", { operations: [syncOperation] });
    return record;
  }
}

export function newDailyWorshipDraft(
  date: string,
  existing?: DailyWorshipRecord,
): DailyWorshipDraft {
  return {
    id: existing?.id,
    log_date: date,
    fajr: existing?.fajr ?? "missed",
    dhuhr: existing?.dhuhr ?? "missed",
    asr: existing?.asr ?? "missed",
    maghrib: existing?.maghrib ?? "missed",
    isha: existing?.isha ?? "missed",
    duha: existing?.duha ?? false,
    rawatib: existing?.rawatib ?? false,
    witr_qiyam: existing?.witr_qiyam ?? false,
    morning_adhkar: existing?.morning_adhkar ?? false,
    evening_adhkar: existing?.evening_adhkar ?? false,
    quran_wird: existing?.quran_wird ?? "",
    custom_deeds: existing?.custom_deeds ?? [],
    private_reflection: existing?.private_reflection ?? "",
    share_with_mentor: existing?.share_with_mentor ?? false,
    device_id: existing?.device_id ?? null,
  };
}

export function prayerStatusLabel(status: PrayerStatus): string {
  return {
    mosque: "في المسجد",
    on_time: "في الوقت",
    late: "متأخر",
    missed: "فاتتني",
  }[status];
}
