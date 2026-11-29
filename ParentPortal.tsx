import { useCallback, useEffect, useState } from "react";
import {
  loadLinkedStudents,
  loadParentLinks,
  loadParentMessages,
  loadStudentSummary,
  requestParentLink,
  sendParentMessage,
} from "../phase4Api";
import { updateMyContacts } from "../api";
import type {
  LinkedStudent,
  ParentMessage,
  ParentRelationship,
  ParentStudentLink,
  StudentSummary,
  User,
} from "../types";

const relationshipOptions: ParentRelationship[] = ["أب", "أم", "ولي أمر"];

const attendanceLabels: Record<string, string> = {
  present: "حاضر",
  late: "متأخر",
  excused: "غائب بعذر",
  absent: "غائب بدون عذر",
};

interface Props {
  user: User;
  onUserUpdated: (user: User) => void;
  stages: Array<{ id: string; name: string }>;
  domains: Array<{ id: string; name: string }>;
}

export default function ParentPortal({ user, onUserUpdated, stages, domains }: Props) {
  const [students, setStudents] = useState<LinkedStudent[]>([]);
  const [links, setLinks] = useState<ParentStudentLink[]>([]);
  const [selectedId, setSelectedId] = useState("");
  const [summary, setSummary] = useState<StudentSummary | null>(null);
  const [messages, setMessages] = useState<ParentMessage[]>([]);
  const [linkCode, setLinkCode] = useState("");
  const [relationship, setRelationship] = useState<ParentRelationship>("ولي أمر");
  const [messageText, setMessageText] = useState("");
  const [absenceDate, setAbsenceDate] = useState("");
  const [isAbsenceRequest, setIsAbsenceRequest] = useState(false);
  const [printingId, setPrintingId] = useState("");
  const [printingAchievement, setPrintingAchievement] = useState(false);
  const [reportPeriod, setReportPeriod] = useState<"month" | "term">("month");
  const [phone, setPhone] = useState(user.phone ?? "");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  useEffect(() => { setPhone(user.phone ?? ""); }, [user.id, user.phone]);

  const refresh = useCallback(async () => {
    try {
      const [linked, requests] = await Promise.all([loadLinkedStudents(), loadParentLinks()]);
      setStudents(linked);
      setLinks(requests);
      setSelectedId((current) => linked.some((student) => student.id === current) ? current : linked[0]?.id ?? "");
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحميل بيانات الأبناء");
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  useEffect(() => {
    if (!selectedId) {
      setSummary(null);
      setMessages([]);
      return;
    }
    let active = true;
    void Promise.all([loadStudentSummary(selectedId), loadParentMessages(selectedId)])
      .then(([studentSummary, thread]) => {
        if (!active) return;
        setSummary(studentSummary);
        setMessages(thread);
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل سجل الابن");
      });
    return () => { active = false; };
  }, [selectedId]);

  async function submitLink(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      await requestParentLink(linkCode.trim().toUpperCase(), relationship);
      setLinkCode("");
      setNotice("تم إرسال طلب الربط، وسيظهر الابن بعد اعتماده.");
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر إرسال طلب الربط");
    }
  }

  async function submitMessage(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!summary) return;
    setError("");
    try {
      const sent = await sendParentMessage({
        student_id: summary.id,
        message: messageText.trim(),
        is_absence_request: isAbsenceRequest,
        absence_date: isAbsenceRequest ? absenceDate || null : null,
      });
      setMessages((current) => [...current, sent]);
      setMessageText("");
      setAbsenceDate("");
      setIsAbsenceRequest(false);
      setNotice(navigator.onLine ? "أُرسلت الرسالة إلى المربي." : "حُفظت الرسالة على الجهاز وستُرسل عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر إرسال الرسالة");
    }
  }

  async function savePhone(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const updated = await updateMyContacts({ phone });
      onUserUpdated(updated);
      setPhone(updated.phone ?? "");
      setNotice(navigator.onLine ? "تم تحديث رقم الموبايل؛ وسيُستخدم للربط التلقائي." : "حُفظ الرقم على الجهاز وسيُزامن عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحديث رقم الموبايل");
    }
  }

  const current = students.find((student) => student.id === selectedId);
  const reportStart = new Date();
  reportStart.setMonth(reportStart.getMonth() - (reportPeriod === "month" ? 1 : 4));
  const reportAttendance = summary?.attendance.filter((row) =>
    new Date(row.meeting_date) >= reportStart
  ) ?? [];
  const reportAttendanceRate = reportAttendance.length
    ? Math.round(100 * reportAttendance.filter((row) =>
      row.attendance_status === "present" || row.attendance_status === "late"
    ).length / reportAttendance.length)
    : null;

  return (
    <div className={`page-content parent-page ${printingId ? "printing-certificate" : ""} ${printingAchievement ? "printing-achievement" : ""}`}>
      <section className="page-intro">
        <div><span className="eyebrow">شريك في رحلة النمو</span><h2>بوابة ولي الأمر</h2><p>تابع تقدم أبنائك وتواصل مباشرة مع مربي المجموعة.</p>{user.phone && <small>رقم الموبايل المرتبط بالحساب: <b dir="ltr">{user.phone}</b></small>}</div>
      </section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className="alert success-alert" role="status">{notice}</div>}

      <section className="panel form-panel">
        <form className="parent-link-form" onSubmit={(event) => void savePhone(event)}>
          <label>رقم موبايل ولي الأمر<input type="tel" inputMode="tel" dir="ltr" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="مثال: 01012345678" /></label>
          <button className="secondary-button">حفظ رقم الموبايل</button>
          <small>يلزم تطابقه مع الرقم الذي سجله الابن لإتمام الربط التلقائي بعد اعتماد الحسابين.</small>
        </form>
      </section>
      <section className="panel form-panel">
        <div className="section-heading"><div><span className="eyebrow">ربط حساب الابن</span><h2>أضف ابنًا إلى بوابتك</h2></div><span className="form-decoration">⌁</span></div>
        <form className="parent-link-form" onSubmit={(event) => void submitLink(event)}>
          <label>رمز الربط<input value={linkCode} onChange={(event) => setLinkCode(event.target.value)} dir="ltr" minLength={8} maxLength={12} placeholder="مثال: A1B2C3D4" required /></label>
          <label>صلة القرابة<select value={relationship} onChange={(event) => setRelationship(event.target.value as ParentRelationship)}>{relationshipOptions.map((option) => <option key={option}>{option}</option>)}</select></label>
          <button className="primary-button">إرسال طلب الربط</button>
        </form>
        {links.filter((link) => link.status === "pending").map((link) => (
          <p className="pending-link" key={link.id}>طلب الربط قيد موافقة الشاب · {link.relationship}</p>
        ))}
      </section>

      {students.length > 0 && (
        <section className="panel parent-child-picker">
          <label>الابن المحدد<select value={selectedId} onChange={(event) => setSelectedId(event.target.value)}>{students.map((student) => <option key={student.id} value={student.id}>{student.full_name} — {student.relationship}</option>)}</select></label>
          <span className="soft-pill">{students.length} أبناء مرتبطون</span>
        </section>
      )}

      {!students.length ? (
        <section className="panel empty-state"><span>♧</span><p>إذا سجّل ابنك رقمك كرقم ولي الأمر واعتمد المشرف الحسابين فسيظهر هنا تلقائيًا. ويمكنك أيضًا استخدام رمز الربط الذي يقدمه لك ابنك.</p></section>
      ) : summary && current && (
        <>
          <section className="parent-summary-hero">
            <div><span className="eyebrow">ملخص رحلة {summary.full_name}</span><h2>خطوات صغيرة تصنع أثرًا كبيرًا</h2><p>تابع الحضور والنمو والتحفيز في مكان واحد.</p></div>
            <div className="parent-report-actions no-print">
              <label>فترة بطاقة الإنجاز
                <select value={reportPeriod} onChange={(event) => setReportPeriod(event.target.value as "month" | "term")}>
                  <option value="month">الشهر الأخير</option>
                  <option value="term">الفصل الدراسي · آخر 4 أشهر</option>
                </select>
              </label>
              <button className="secondary-button" onClick={() => { setPrintingAchievement(true); window.setTimeout(() => window.print(), 50); window.setTimeout(() => setPrintingAchievement(false), 1200); }}>طباعة بطاقة الإنجاز</button>
              <button className="secondary-button" onClick={() => window.print()}>طباعة سجل الابن</button>
            </div>
          </section>
          <section className="panel parent-record achievement-card">
            <div className="achievement-card-heading">
              <div><span className="eyebrow">إشراقة · بطاقة إنجاز</span><h2>{summary.full_name}</h2></div>
              <span>{reportPeriod === "month" ? "ملخص الشهر الأخير" : "ملخص الفصل الدراسي · آخر 4 أشهر"}</span>
            </div>
            <div className="achievement-metrics">
              <div><span>الحضور خلال الفترة</span><strong>{reportAttendanceRate === null ? "لا توجد بيانات" : `${reportAttendanceRate.toLocaleString("ar")}٪`}</strong></div>
              <div><span>متوسط التقييم التربوي</span><strong>{summary.average_evaluation?.toLocaleString("ar") ?? "—"}</strong></div>
              <div><span>رصيد التحفيز</span><strong>{summary.points_total.toLocaleString("ar")} نقطة</strong></div>
              <div><span>التقدم الدراسي</span><strong>{summary.academic_profile?.average_exam_score == null ? "قيد المتابعة" : `${summary.academic_profile.average_exam_score.toLocaleString("ar")}٪`}</strong></div>
            </div>
            <div className="achievement-highlights">
              <div><strong>الدراسة</strong><span>{summary.academic_profile?.academic_stage ?? "لم تسجل بيانات دراسية"}{summary.academic_profile?.major ? ` · ${summary.academic_profile.major}` : ""}</span>{summary.academic_profile?.exam_mode_active && <b className="exam-mode-badge">وضع الامتحانات</b>}</div>
              <div><strong>القرآن والمتون</strong><span>{summary.quran_progress?.length ?? 0} تحديثات للقرآن · {summary.mutun_progress?.length ?? 0} تحديثات للمتون</span></div>
              <div><strong>الأثر والأخوة</strong><span>{summary.reformer_compass?.length ?? 0} مبادرات مسجلة · {summary.brotherhood_count ?? 0} مواقف أخوية</span></div>
              <div><strong>زاد الطريق</strong><span>{summary.zad_completed} من {summary.zad_total} جرعات مكتملة</span></div>
            </div>
            <p className="achievement-footer">نسأل الله له الثبات والنفع، ونشكر الأسرة على شراكتها في رحلة البناء.</p>
          </section>
          <section className="stats-grid parent-stats">
            <article className="stat-card"><div className="stat-icon mint">✓</div><span className="stat-title">نسبة الحضور</span><strong className="stat-value">{summary.attendance_rate.toLocaleString("ar")}٪</strong></article>
            <article className="stat-card"><div className="stat-icon amber">★</div><span className="stat-title">رصيد النقاط</span><strong className="stat-value">{summary.points_total.toLocaleString("ar")}</strong></article>
            <article className="stat-card"><div className="stat-icon blue">↗</div><span className="stat-title">متوسط التقييم</span><strong className="stat-value">{summary.average_evaluation?.toLocaleString("ar") ?? "—"}</strong></article>
            <article className="stat-card"><div className="stat-icon violet">✦</div><span className="stat-title">إنجاز زاد الطريق</span><strong className="stat-value">{summary.zad_completed.toLocaleString("ar")}<small> / {summary.zad_total.toLocaleString("ar")}</small></strong></article>
          </section>

          <section className="panel recent-panel parent-record">
            <div className="section-heading"><div><span className="eyebrow">اللقاءات</span><h2>سجل الحضور</h2></div></div>
            {summary.attendance.length ? <div className="table-scroll"><table><thead><tr><th>اللقاء</th><th>التاريخ</th><th>الحالة</th></tr></thead><tbody>
              {summary.attendance.map((row) => <tr key={row.id}><td>{row.title}</td><td>{new Date(row.meeting_date).toLocaleDateString("ar")}</td><td>{attendanceLabels[row.attendance_status]}</td></tr>)}
            </tbody></table></div> : <div className="empty-state"><p>لا توجد سجلات حضور بعد.</p></div>}
          </section>

          <section className="panel recent-panel parent-record">
            <div className="section-heading"><div><span className="eyebrow">مسار النمو</span><h2>التقييمات التربوية</h2></div></div>
            {summary.evaluations.length ? <div className="table-scroll"><table><thead><tr><th>المجال</th><th>الفترة</th><th>الدرجة</th><th>نقاط القوة والتحسين</th><th>التاريخ</th></tr></thead><tbody>
              {summary.evaluations.map((evaluation) => <tr key={evaluation.id}><td>{domains.find((domain) => domain.id === evaluation.domain_id)?.name ?? "—"}</td><td>{evaluation.period === "weekly" ? "أسبوعي" : "شهري"}</td><td>{evaluation.score} / 10</td><td>{[evaluation.strengths, evaluation.improvements].filter(Boolean).join(" · ") || evaluation.notes || "—"}</td><td>{new Date(evaluation.evaluated_at).toLocaleDateString("ar")}</td></tr>)}
            </tbody></table></div> : <div className="empty-state"><p>لا توجد تقييمات مسجلة.</p></div>}
          </section>

          <section className="panel recent-panel parent-record certificate-record">
            <div className="section-heading"><div><span className="eyebrow">تقدير الإنجاز</span><h2>الشهادات القابلة للطباعة</h2></div></div>
            {summary.certificates.length ? <div className="certificate-grid">{summary.certificates.map((certificate) => (
              <article className={`certificate-card ${printingId === certificate.id ? "is-print-target" : ""}`} key={certificate.id}>
                <div className="certificate-ornament">✦ إشراقة ✦</div><span>شهادة تقدير</span><h3>{certificate.title}</h3>
                <strong>{summary.full_name}</strong><p>{certificate.reason}</p>
                <small>رمز التحقق: <b dir="ltr">{certificate.verification_code}</b></small>
                <button className="secondary-button no-print" onClick={() => { setPrintingId(certificate.id); window.setTimeout(() => window.print(), 50); }}>طباعة الشهادة</button>
              </article>
            ))}</div> : <div className="empty-state"><p>لا توجد شهادات بعد.</p></div>}
          </section>

          <section className="panel recent-panel parent-messages">
            <div className="section-heading"><div><span className="eyebrow">قناة تواصل آمنة</span><h2>رسائل المربي والاستئذان</h2></div><span className="soft-pill">{messages.length} رسالة</span></div>
            <div className="message-thread">{messages.map((message) => (
              <article className={`message-bubble ${message.sender_id === localStorage.getItem("ishraqa_user_id") ? "message-outgoing" : ""}`} key={message.id}>
                {message.is_absence_request && <strong>استئذان مسبق · {message.absence_date ? new Date(message.absence_date).toLocaleDateString("ar") : ""}</strong>}
                <p>{message.message}</p><small>{new Date(message.created_at).toLocaleString("ar")}{message.sender_id === localStorage.getItem("ishraqa_user_id") && message.is_read ? " · تمت القراءة" : ""}</small>
              </article>
            ))}</div>
            <form className="parent-message-form" onSubmit={(event) => void submitMessage(event)}>
              <label>رسالتك للمربي<textarea value={messageText} onChange={(event) => setMessageText(event.target.value)} rows={3} maxLength={4000} required /></label>
              <label className="share-checkbox"><input type="checkbox" checked={isAbsenceRequest} onChange={(event) => setIsAbsenceRequest(event.target.checked)} />طلب استئذان مسبق</label>
              {isAbsenceRequest && <label>تاريخ الغياب<input type="date" value={absenceDate} onChange={(event) => setAbsenceDate(event.target.value)} required /></label>}
              <button className="primary-button">إرسال إلى المربي</button>
            </form>
          </section>
          <span className="sr-only">المرحلة التربوية: {stages.find((stage) => stage.id === current.stage_id)?.name ?? "غير محددة"}</span>
        </>
      )}
    </div>
  );
}
