import { useEffect, useMemo, useState } from "react";
import {
  loadFieldAttendance,
  saveFieldAttendance,
  type FieldAttendanceDraft
} from "../phase2LearningApi";
import type {
  FieldAttendanceRecord,
  FieldAttendanceStatus,
  Meeting,
  Unit,
  User
} from "../types";

interface Props {
  user: User;
  units: Unit[];
  users: User[];
  meetings: Meeting[];
}

const statusChoices: Array<{ value: FieldAttendanceStatus; label: string }> = [
  { value: "present_on_time", label: "حاضر في الموعد" },
  { value: "present_late", label: "متأخر" },
  { value: "excused", label: "بعذر" },
  { value: "absent", label: "غائب" }
];

const toolChoices = ["المصحف", "الدفتر", "القلم", "المقرر"];
const canManage = ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"];

function defaultRecord(
  meeting: Meeting,
  youthId: string,
  existing?: FieldAttendanceRecord
): FieldAttendanceDraft {
  return {
    id: existing?.id ?? crypto.randomUUID(),
    session_id: meeting.id,
    youth_id: youthId,
    attendance_status: existing?.attendance_status ?? "present_on_time",
    mosque_commitment: existing?.mosque_commitment ?? false,
    tools_ready: existing?.tools_ready ?? [],
    uniform_compliant: existing?.uniform_compliant ?? false,
    notes: existing?.notes ?? null
  };
}

export default function FieldQuickCheckin({ user, units, users, meetings }: Props) {
  const [sessionId, setSessionId] = useState("");
  const [records, setRecords] = useState<FieldAttendanceRecord[]>([]);
  const [drafts, setDrafts] = useState<Record<string, FieldAttendanceDraft>>({});
  const [campMode, setCampMode] = useState(() => localStorage.getItem("ishraqa_camp_mode") === "true");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busyYouth, setBusyYouth] = useState<string | null>(null);

  const myGroups = useMemo(() => units.filter((unit) => unit.unit_type === "group"), [units]);
  const scopedMeetings = useMemo(() => meetings.filter((meeting) =>
    myGroups.some((unit) => unit.id === meeting.unit_id)
  ), [meetings, myGroups]);
  const selectedMeeting = scopedMeetings.find((meeting) => meeting.id === sessionId) ?? scopedMeetings[0];
  const youth = users.filter((person) =>
    person.role === "youth" && person.unit_id === selectedMeeting?.unit_id && person.status === "active"
  );
  const recordByYouth = new Map(records.map((record) => [record.youth_id, record]));

  useEffect(() => {
    if (!sessionId && scopedMeetings[0]) setSessionId(scopedMeetings[0].id);
  }, [scopedMeetings, sessionId]);

  useEffect(() => {
    if (!selectedMeeting) return;
    let active = true;
    void loadFieldAttendance({ session_id: selectedMeeting.id }).then((loaded) => {
      if (active) {
        setRecords(loaded);
        setDrafts({});
        setError("");
      }
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل سجل اللقاء");
    });
    return () => { active = false; };
  }, [selectedMeeting?.id]);

  function setCampModeEnabled(enabled: boolean) {
    setCampMode(enabled);
    localStorage.setItem("ishraqa_camp_mode", String(enabled));
  }

  async function saveYouth(youthId: string, patch: Partial<FieldAttendanceDraft>) {
    if (!selectedMeeting) return;
    const previous = drafts[youthId] ?? defaultRecord(selectedMeeting, youthId, recordByYouth.get(youthId));
    const next = { ...previous, ...patch };
    setDrafts((current) => ({ ...current, [youthId]: next }));
    setBusyYouth(youthId);
    setError("");
    try {
      const saved = await saveFieldAttendance(next);
      setRecords((current) => [
        ...current.filter((record) => record.youth_id !== youthId),
        saved
      ]);
      setNotice(navigator.onLine ? "حُفظ سجل الشاب وأُضيفت نقاط الحضور تلقائيًا." : "حُفظ محليًا وسيُزامن عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ سجل الشاب");
    } finally {
      setBusyYouth(null);
    }
  }

  function draftFor(youthId: string): FieldAttendanceDraft | null {
    if (!selectedMeeting) return null;
    return drafts[youthId] ?? defaultRecord(selectedMeeting, youthId, recordByYouth.get(youthId));
  }

  return (
    <div className={`page-content field-page ${campMode ? "camp-mode" : ""}`}>
      <section className="page-intro">
        <div><span className="eyebrow">حضورٌ وانضباط</span><h2>التسجيل الميداني السريع</h2><p>سجّل تفاصيل اللقاء لكل شاب، وتُحفظ التعديلات محليًا عند انقطاع الشبكة.</p></div>
        <button
          type="button"
          className={`camp-toggle ${campMode ? "camp-enabled" : ""}`}
          aria-pressed={campMode}
          onClick={() => setCampModeEnabled(!campMode)}
        >{campMode ? "وضع المعسكر مفعّل" : "تفعيل وضع الميدان / المعسكر"}</button>
      </section>
      {!canManage.includes(user.role) && <div className="alert error-alert" role="alert">هذه الشاشة مخصصة للمربي والمشرفين.</div>}
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className={`alert ${navigator.onLine ? "success-alert" : "offline-alert"}`} role="status">{notice}</div>}
      <section className="panel field-toolbar">
        <label>اللقاء أو المعسكر
          <select value={selectedMeeting?.id ?? ""} onChange={(event) => setSessionId(event.target.value)}>
            {scopedMeetings.map((meeting) => <option key={meeting.id} value={meeting.id}>{meeting.meeting_date} · {meeting.title}</option>)}
          </select>
        </label>
        <span className="soft-pill">{youth.length} شابًا في المجموعة</span>
        <span className="field-note">نقاط الحضور: في الموعد +٢ · متأخر +١</span>
      </section>
      {youth.length ? <section className="field-youth-list">
        {youth.map((person) => {
          const draft = draftFor(person.id);
          if (!draft) return null;
          return <article className="panel field-youth-card" key={person.id}>
            <header className="field-youth-header">
              <div className="table-person"><span className="mini-avatar">{person.full_name.slice(0, 1)}</span><strong>{person.full_name}</strong></div>
              <span className="field-save-state">{busyYouth === person.id ? "جارٍ الحفظ..." : recordByYouth.has(person.id) ? "مسجل" : "لم يسجل بعد"}</span>
            </header>
            <div className="field-status-grid" role="group" aria-label={`حالة حضور ${person.full_name}`}>
              {statusChoices.map((choice) => <button
                type="button"
                key={choice.value}
                aria-pressed={draft.attendance_status === choice.value}
                className={`field-status-option ${draft.attendance_status === choice.value ? "selected" : ""}`}
                onClick={() => void saveYouth(person.id, { attendance_status: choice.value })}
              >{choice.label}</button>)}
            </div>
            <div className="field-check-grid">
              <label className="field-check"><input type="checkbox" checked={draft.mosque_commitment} onChange={(event) => void saveYouth(person.id, { mosque_commitment: event.target.checked })} /><span>ملتزم بالمسجد</span></label>
              <label className="field-check"><input type="checkbox" checked={draft.uniform_compliant} onChange={(event) => void saveYouth(person.id, { uniform_compliant: event.target.checked })} /><span>الزي والسمت</span></label>
            </div>
            <div className="field-tools" aria-label="الأدوات">
              {toolChoices.map((tool) => <label className="field-check" key={tool}>
                <input type="checkbox" checked={draft.tools_ready.includes(tool)} onChange={(event) => {
                  const tools = event.target.checked
                    ? [...draft.tools_ready, tool]
                    : draft.tools_ready.filter((item) => item !== tool);
                  void saveYouth(person.id, { tools_ready: tools });
                }} />
                <span>{tool}</span>
              </label>)}
            </div>
            <label className="field-notes">ملاحظة سريعة
              <input value={draft.notes ?? ""} maxLength={1000} placeholder="اكتب ملاحظة للمربي..." onChange={(event) => {
                setDrafts((current) => ({ ...current, [person.id]: { ...draft, notes: event.target.value } }));
              }} onBlur={() => void saveYouth(person.id, { notes: drafts[person.id]?.notes ?? null })} />
            </label>
          </article>;
        })}
      </section> : <section className="panel empty-state"><span>✓</span><p>{selectedMeeting ? "لا يوجد شباب نشطون في مجموعة هذا اللقاء." : "أنشئ لقاءً من صفحة اللقاءات أولًا."}</p></section>}
    </div>
  );
}
