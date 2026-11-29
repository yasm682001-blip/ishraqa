import { useState } from "react";
import { updateAlert } from "../phase2Api";
import type { DropoutAlert, User } from "../types";

interface Props { alerts: DropoutAlert[]; users: User[]; onRefresh: () => Promise<void>; }

export default function DropoutCard({ alerts, users, onRefresh }: Props) {
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [error, setError] = useState("");

  async function setStatus(alert: DropoutAlert, status: DropoutAlert["status"]) {
    setError("");
    try {
      await updateAlert(alert.id, status, notes[alert.id] ?? alert.contact_notes ?? "");
      await onRefresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحديث متابعة التنبيه");
    }
  }

  return (
    <section className="panel dropout-panel">
      <div className="section-heading"><div><span className="eyebrow">رعايةٌ ومتابعة</span><h2>تنبيهات الكشف المبكر</h2></div><span className={`soft-pill ${alerts.length ? "alert-count" : ""}`}>{alerts.length} متابعة</span></div>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {alerts.length ? <div className="dropout-list">{alerts.map((alert) => <article className="dropout-row" key={alert.id}>
        <div className="dropout-mark">!</div>
        <div className="dropout-person"><strong>{users.find((user) => user.id === alert.user_id)?.full_name ?? "شاب"}</strong><span>{alert.reason}</span><small>{alert.alert_type === "absence_streak" ? "غياب متتالٍ" : "انخفاض في نسبة الحضور"}{alert.attendance_rate !== null ? ` · حضور ${Math.round(alert.attendance_rate)}٪` : ""}</small></div>
        <div className="dropout-actions">{alert.status === "new" && <input aria-label="ملاحظة التواصل" value={notes[alert.id] ?? ""} onChange={(event) => setNotes((current) => ({ ...current, [alert.id]: event.target.value }))} placeholder="ملاحظة متابعة (اختياري)" />}<button className="secondary-button" onClick={() => void setStatus(alert, "contacted")}>{alert.status === "contacted" ? "تحديث التواصل" : "تسجيل التواصل"}</button><button className="resolve-button" onClick={() => void setStatus(alert, "resolved")}>تمت المعالجة</button></div>
      </article>)}</div> : <div className="empty-state dropout-empty"><span>✓</span><p>لا توجد تنبيهات انقطاع مفتوحة ضمن نطاقك.</p></div>}
    </section>
  );
}
