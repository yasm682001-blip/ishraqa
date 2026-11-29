import { useEffect, useMemo, useState } from "react";
import {
  checkScheduleConflicts,
  loadSchedule,
  saveScheduleEvent,
  type ScheduleConflictResult,
  type ScheduleDraft
} from "../phase2LearningApi";
import type { ScheduleEventRecord, Unit, User } from "../types";

interface Props {
  user: User;
  units: Unit[];
}

const managers = ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"];

function localDateTime(hoursFromNow: number): string {
  const date = new Date(Date.now() + hoursFromNow * 60 * 60 * 1000);
  date.setMinutes(0, 0, 0);
  const pad = (value: number) => String(value).padStart(2, "0");
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

function formatTools(raw: string): string[] {
  const parsed: unknown = JSON.parse(raw || "[]");
  return Array.isArray(parsed) ? parsed.filter((item): item is string => typeof item === "string") : [];
}

export default function Schedule({ user, units }: Props) {
  const groups = useMemo(() => units.filter((unit) => unit.unit_type === "group" && unit.status === "active"), [units]);
  const [unitId, setUnitId] = useState(
    user.role === "youth" || user.role === "educator" ? user.unit_id ?? "" : groups[0]?.id ?? ""
  );
  const [events, setEvents] = useState<ScheduleEventRecord[]>([]);
  const [conflicts, setConflicts] = useState<ScheduleConflictResult | null>(null);
  const [pendingDraft, setPendingDraft] = useState<ScheduleDraft | null>(null);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    if (!unitId && groups[0]) setUnitId(groups[0].id);
  }, [groups, unitId]);

  useEffect(() => {
    let active = true;
    void loadSchedule().then((items) => {
      if (active) {
        setEvents(items);
        setError("");
      }
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل التقويم");
    });
    return () => { active = false; };
  }, []);

  const displayedEvents = events.filter((event) => !unitId || event.org_unit_id === unitId)
    .sort((left, right) => left.start_time.localeCompare(right.start_time));

  async function saveDraft(draft: ScheduleDraft, allowConflicts: boolean) {
    setBusy(true);
    setError("");
    try {
      const saved = await saveScheduleEvent({ ...draft, allow_conflicts: allowConflicts });
      setEvents((current) => [...current.filter((event) => event.id !== saved.id), saved]
        .sort((left, right) => left.start_time.localeCompare(right.start_time)));
      setNotice(navigator.onLine ? "تم حفظ الموعد." : "حُفظ الموعد محليًا وسيُزامن عند عودة الاتصال.");
      setConflicts(null);
      setPendingDraft(null);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ الموعد");
    } finally {
      setBusy(false);
    }
  }

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const start = new Date(String(form.get("start_time")));
    const end = new Date(String(form.get("end_time")));
    if (Number.isNaN(start.getTime()) || Number.isNaN(end.getTime()) || end <= start) {
      setError("تحقق من وقت البداية والنهاية.");
      return;
    }
    const draft: ScheduleDraft = {
      id: crypto.randomUUID(),
      org_unit_id: unitId,
      title: String(form.get("title")).trim(),
      event_type: String(form.get("event_type")),
      start_time: start.toISOString(),
      end_time: end.toISOString(),
      required_tools: String(form.get("required_tools") || "").split(",").map((tool) => tool.trim()).filter(Boolean),
      is_exam_period: form.get("is_exam_period") === "on",
      allow_conflicts: false
    };
    setBusy(true);
    setError("");
    setNotice("");
    try {
      const result = await checkScheduleConflicts(draft);
      if (result.has_conflict) {
        setConflicts(result);
        setPendingDraft(draft);
      } else {
        await saveDraft(draft, false);
        formElement.reset();
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر فحص تعارض الموعد");
    } finally {
      setBusy(false);
    }
  }

  async function confirmOverride() {
    if (!pendingDraft) return;
    await saveDraft(pendingDraft, true);
  }

  return (
    <div className="page-content schedule-page">
      <section className="page-intro"><div><span className="eyebrow">موعدٌ منظم واستعدادٌ أفضل</span><h2>التقويم الموحد</h2><p>تابع اللقاءات والدروس والأنشطة وفترات الامتحانات، مع تنبيه قبل حفظ الموعد المتعارض.</p></div>
        <span className="soft-pill">{displayedEvents.length} موعد</span>
      </section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className={`alert ${navigator.onLine ? "success-alert" : "offline-alert"}`} role="status">{notice}</div>}
      {conflicts && <section className="alert schedule-conflict" role="alert">
        <strong>{conflicts.message}</strong>
        <ul>{conflicts.conflicting_events.map((event) => <li key={event.id}>{event.title} · {new Date(event.start_time).toLocaleString("ar")}</li>)}</ul>
        <div className="schedule-conflict-actions"><button type="button" className="secondary-button" onClick={() => { setConflicts(null); setPendingDraft(null); }}>تعديل الموعد</button><button type="button" className="primary-button" disabled={busy} onClick={() => void confirmOverride()}>متابعة رغم التعارض</button></div>
      </section>}
      {managers.includes(user.role) && <section className="panel schedule-form-panel">
        <div className="section-heading"><div><span className="eyebrow">إضافة إلى التقويم</span><h2>موعد جديد</h2></div></div>
        <form className="schedule-form" onSubmit={(event) => void submit(event)}>
          <label>المجموعة<select value={unitId} onChange={(event) => setUnitId(event.target.value)} required><option value="">اختر مجموعة</option>{groups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}</select></label>
          <label>عنوان الموعد<input name="title" minLength={2} maxLength={180} placeholder="لقاء تربوي أو درس أو نشاط" required /></label>
          <label>النوع<select name="event_type"><option value="weekly_meeting">لقاء تربوي</option><option value="quran">قرآن كريم</option><option value="mutun">متون علمية</option><option value="curriculum">علوم شرعية</option><option value="activity">نشاط</option><option value="exam">امتحان</option></select></label>
          <label>البداية<input name="start_time" type="datetime-local" defaultValue={localDateTime(24)} required /></label>
          <label>النهاية<input name="end_time" type="datetime-local" defaultValue={localDateTime(25.5)} required /></label>
          <label>الأدوات المطلوبة<input name="required_tools" placeholder="المصحف، الدفتر، القلم" /></label>
          <label className="schedule-exam-toggle"><input name="is_exam_period" type="checkbox" />فترة امتحانات</label>
          <button className="primary-button" disabled={busy || !unitId}>{busy ? "جارٍ الحفظ..." : "فحص التعارض وحفظ الموعد"}</button>
        </form>
      </section>}
      <section className="panel schedule-list-panel">
        <div className="section-heading"><div><span className="eyebrow">المواعيد المسجلة</span><h2>الجدول القادم</h2></div>
          <label className="schedule-unit-filter">الوحدة<select value={unitId} onChange={(event) => setUnitId(event.target.value)}><option value="">كل الوحدات</option>{groups.map((group) => <option key={group.id} value={group.id}>{group.name}</option>)}</select></label>
        </div>
        {displayedEvents.length ? <div className="schedule-event-list">{displayedEvents.map((event) => <article className="schedule-event" key={event.id}>
          <div className="schedule-event-date"><strong>{new Date(event.start_time).toLocaleDateString("ar", { day: "numeric" })}</strong><span>{new Date(event.start_time).toLocaleDateString("ar", { month: "short", weekday: "short" })}</span></div>
          <div className="schedule-event-body"><div className="schedule-event-title"><h3>{event.title}</h3>{event.is_exam_period && <span className="exam-pill">فترة امتحانات</span>}</div><p>{new Date(event.start_time).toLocaleTimeString("ar", { hour: "2-digit", minute: "2-digit" })} – {new Date(event.end_time).toLocaleTimeString("ar", { hour: "2-digit", minute: "2-digit" })} · {event.event_type}</p>
            <div className="schedule-tools">{formatTools(event.required_tools_json).map((tool) => <span key={tool}>{tool}</span>)}</div>
          </div>
        </article>)}</div> : <div className="empty-state"><span>◷</span><p>لا توجد مواعيد مسجلة لهذه الوحدة بعد.</p></div>}
      </section>
    </div>
  );
}
