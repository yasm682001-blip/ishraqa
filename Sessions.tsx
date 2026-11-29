import { useMemo, useState } from "react";
import { createMeeting, meetingTypes, saveAttendance } from "../phase2Api";
import { pointsForAttendance } from "../offline/operations";
import type { AttendanceStatus, Domain, Meeting, Unit, User } from "../types";

interface Props {
  user: User;
  units: Unit[];
  users: User[];
  domains: Domain[];
  meetings: Meeting[];
  attendance: import("../types").Attendance[];
  onRefresh: () => Promise<void>;
}

const statusLabels: Record<AttendanceStatus, string> = {
  present: "حاضر",
  late: "متأخر",
  excused: "بعذر",
  absent: "بدون عذر"
};
const statusOrder: AttendanceStatus[] = ["present", "late", "excused", "absent"];

export default function Sessions({ user, units, users, domains, meetings, attendance, onRefresh }: Props) {
  const myGroups = useMemo(() => units.filter((unit) => unit.unit_type === "group"), [units]);
  const [unitId, setUnitId] = useState(user.role === "educator" ? user.unit_id ?? "" : myGroups[0]?.id ?? "");
  const [selectedMeeting, setSelectedMeeting] = useState("");
  const [title, setTitle] = useState("");
  const [meetingType, setMeetingType] = useState<Meeting["meeting_type"]>("weekly");
  const [domainId, setDomainId] = useState(domains[0]?.id ?? "");
  const [meetingDate, setMeetingDate] = useState(new Date().toISOString().slice(0, 10));
  const [startTime, setStartTime] = useState("17:00");
  const [endTime, setEndTime] = useState("18:30");
  const [attendanceStatuses, setAttendanceStatuses] = useState<Record<string, AttendanceStatus>>({});
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);

  const groupMeetings = meetings.filter((meeting) => meeting.unit_id === unitId);
  const activeMeeting = groupMeetings.find((meeting) => meeting.id === selectedMeeting) ?? groupMeetings[0];
  const youth = users.filter((person) => person.role === "youth" && person.unit_id === (activeMeeting?.unit_id ?? unitId));

  async function submitMeeting(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const meeting = await createMeeting({
        id: crypto.randomUUID(), unit_id: unitId, domain_id: domainId, title: title.trim(),
        meeting_type: meetingType, meeting_date: meetingDate, start_time: startTime,
        end_time: endTime, supervisor_id: user.id
      });
      setTitle("");
      setSelectedMeeting(meeting.id);
      setNotice(navigator.onLine ? "تم إنشاء اللقاء." : "حُفظ اللقاء محليًا وسيُزامن عند عودة الاتصال.");
      await onRefresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر إنشاء اللقاء");
    }
  }

  async function submitAttendance(event: React.FormEvent) {
    event.preventDefault();
    if (!activeMeeting || youth.length === 0) return;
    setSaving(true);
    setError("");
    setNotice("");
    try {
      const saved = await saveAttendance(activeMeeting.id, youth.map((person) => ({
        id: attendance.find((entry) => entry.session_id === activeMeeting.id && entry.user_id === person.id)?.id ?? crypto.randomUUID(),
        user_id: person.id,
        attendance_status: attendanceStatuses[person.id] ?? "present",
        educator_notes: null
      })));
      const points = saved.reduce((sum, record) => sum + pointsForAttendance(record.attendance_status), 0);
      setNotice(navigator.onLine
        ? `تم تسجيل حضور ${saved.length} شابًا وإضافة ${points} نقطة تلقائية.`
        : "حُفظ الحضور محليًا، وتُزامن سجلات الحضور ونقاطها تلقائيًا عند عودة الاتصال.");
      setAttendanceStatuses({});
      await onRefresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تسجيل الحضور");
    } finally {
      setSaving(false);
    }
  }

  return (
    <div className="page-content activity-page">
      <section className="page-intro"><div><span className="eyebrow">لقاءٌ يجمعنا</span><h2>اللقاءات والحضور</h2><p>أنشئ لقاء المجموعة وسجّل حضور جميع الشباب بسرعة، حتى دون اتصال.</p></div><span className="soft-pill">{groupMeetings.length} لقاء</span></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className={`alert ${navigator.onLine ? "success-alert" : "offline-alert"}`} role="status">{notice}</div>}
      <section className="panel activity-panel">
        <div className="section-heading"><div><span className="eyebrow">تخطيط اللقاء</span><h2>إنشاء لقاء جديد</h2></div><span className="activity-icon">✦</span></div>
        <form className="activity-form" onSubmit={(event) => void submitMeeting(event)}>
          <label>المجموعة<select value={unitId} onChange={(event) => { setUnitId(event.target.value); setSelectedMeeting(""); }} required><option value="">اختر مجموعة</option>{myGroups.map((unit) => <option key={unit.id} value={unit.id}>{unit.name}</option>)}</select></label>
          <label>عنوان اللقاء<input value={title} onChange={(event) => setTitle(event.target.value)} placeholder="مثال: لقاء الصحبة الأسبوعي" minLength={2} required /></label>
          <label>نوع اللقاء<select value={meetingType} onChange={(event) => setMeetingType(event.target.value as Meeting["meeting_type"])}>{meetingTypes.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
          <label>المجال التربوي<select value={domainId} onChange={(event) => setDomainId(event.target.value)} required><option value="">اختر المجال</option>{domains.map((domain) => <option key={domain.id} value={domain.id}>{domain.name}</option>)}</select></label>
          <label>التاريخ<input type="date" value={meetingDate} onChange={(event) => setMeetingDate(event.target.value)} required /></label>
          <label>وقت البداية<input type="time" value={startTime} onChange={(event) => setStartTime(event.target.value)} required /></label>
          <label>وقت النهاية<input type="time" value={endTime} onChange={(event) => setEndTime(event.target.value)} required /></label>
          <div className="activity-submit"><button className="primary-button" disabled={!unitId || !domainId}>حفظ اللقاء</button></div>
        </form>
      </section>
      <section className="panel activity-panel attendance-panel">
        <div className="section-heading attendance-heading"><div><span className="eyebrow">تسجيل سريع</span><h2>حضور المجموعة</h2></div><button className="secondary-button" disabled={!youth.length} onClick={() => setAttendanceStatuses(Object.fromEntries(youth.map((person) => [person.id, "present"])))}>الكل حاضر</button></div>
        <div className="attendance-controls">
          <label>اللقاء<select value={activeMeeting?.id ?? ""} onChange={(event) => setSelectedMeeting(event.target.value)}><option value="">اختر لقاءً للمجموعة</option>{groupMeetings.map((meeting) => <option key={meeting.id} value={meeting.id}>{meeting.meeting_date} · {meeting.title}</option>)}</select></label>
          <span className="soft-pill">{youth.length} شاب في المجموعة</span>
        </div>
        {activeMeeting && youth.length ? <form onSubmit={(event) => void submitAttendance(event)}>
          <div className="quick-attendance-list">{youth.map((person) => {
            const existing = attendance.find((entry) => entry.session_id === activeMeeting.id && entry.user_id === person.id)?.attendance_status;
            const selectedStatus = attendanceStatuses[person.id] ?? existing ?? "present";
            return <article className="attendance-row" key={person.id}>
              <div className="table-person"><span className="mini-avatar">{person.full_name.slice(0, 1)}</span><strong>{person.full_name}</strong></div>
              <div className="attendance-options">{statusOrder.map((status) => <button type="button" key={status} aria-pressed={selectedStatus === status} className={`attendance-option ${status} ${selectedStatus === status ? "selected" : ""}`} onClick={() => setAttendanceStatuses((current) => ({ ...current, [person.id]: status }))}>{statusLabels[status]}</button>)}</div>
            </article>;
          })}</div>
          <div className="attendance-footer"><span>نقاط تلقائية: حاضر +٢ · متأخر +١</span><button className="primary-button attendance-save" disabled={saving}>{saving ? "جارٍ الحفظ..." : "حفظ سجل الحضور"}</button></div>
        </form> : <div className="empty-state"><span>✓</span><p>{!unitId ? "لا توجد مجموعة متاحة ضمن صلاحيتك." : !groupMeetings.length ? "أنشئ لقاءً أولًا لتبدأ تسجيل الحضور." : "لا يوجد شباب مسكنون في المجموعة المختارة."}</p></div>}
      </section>
    </div>
  );
}
