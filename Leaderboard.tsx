import { useState } from "react";
import { createPoints } from "../phase2Api";
import type { LeaderboardEntry, PointsEntry, Unit, User } from "../types";

interface Props { leaderboard: LeaderboardEntry[]; points: PointsEntry[]; users: User[]; units: Unit[]; onRefresh: () => Promise<void>; }

export default function Leaderboard({ leaderboard, points, users, units, onRefresh }: Props) {
  const [userId, setUserId] = useState("");
  const [value, setValue] = useState(5);
  const [reason, setReason] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const sorted = [...leaderboard].sort((a, b) => b.points - a.points || a.full_name.localeCompare(b.full_name));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError(""); setNotice("");
    try {
      await createPoints({ id: crypto.randomUUID(), user_id: userId, points: value, reason: reason.trim() });
      setReason("");
      setNotice(navigator.onLine ? "تمت إضافة حركة النقاط." : "حُفظت الحركة محليًا وستُزامن عند عودة الاتصال.");
      await onRefresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذرت إضافة النقاط");
    }
  }

  return (
    <div className="page-content activity-page">
      <section className="page-intro"><div><span className="eyebrow">تقديرٌ يحفّز العطاء</span><h2>لوحة الشرف والنقاط</h2><p>رصيد تراكمي شفاف وسجل لحركات التحفيز والمشاركة.</p></div><span className="soft-pill">{sorted.length} شاب</span></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className={`alert ${navigator.onLine ? "success-alert" : "offline-alert"}`} role="status">{notice}</div>}
      <section className="leaderboard-layout">
        <div className="panel activity-panel leaderboard-panel">
          <div className="section-heading"><div><span className="eyebrow">الترتيب الحالي</span><h2>نجوم إشراقة</h2></div><span className="activity-icon">★</span></div>
          {sorted.length ? <div className="leaderboard-list">{sorted.map((entry, index) => <article className={`leaderboard-row ${index < 3 ? `rank-${index + 1}` : ""}`} key={entry.user_id}>
            <span className="rank-number">{index === 0 ? "١" : index === 1 ? "٢" : index === 2 ? "٣" : (index + 1).toLocaleString("ar")}</span>
            <span className="mini-avatar">{entry.full_name.slice(0, 1)}</span>
            <div className="leader-name"><strong>{entry.full_name}</strong><small>{units.find((unit) => unit.id === entry.unit_id)?.name ?? "المجتمع"}</small></div>
            <strong className="leader-points">{entry.points.toLocaleString("ar")} <small>نقطة</small></strong>
          </article>)}</div> : <div className="empty-state"><span>★</span><p>لا توجد أرصدة نقاط مسجلة بعد.</p></div>}
        </div>
        <div className="panel activity-panel reward-panel">
          <div className="section-heading"><div><span className="eyebrow">لفتة تقدير</span><h2>منح نقاط إضافية</h2></div><span className="activity-icon">＋</span></div>
          <form className="activity-form" onSubmit={(event) => void submit(event)}>
            <label className="full-span">الشاب<select value={userId} onChange={(event) => setUserId(event.target.value)} required><option value="">اختر شابًا</option>{users.filter((person) => person.role === "youth").map((person) => <option key={person.id} value={person.id}>{person.full_name}</option>)}</select></label>
            <label>النقاط<input type="number" min="-10000" max="10000" value={value} onChange={(event) => setValue(Number(event.target.value))} required /></label>
            <label className="full-span">السبب<input value={reason} onChange={(event) => setReason(event.target.value)} placeholder="مثال: مبادرة تطوعية مميزة" minLength={2} required /></label>
            <div className="activity-submit full-span"><button className="primary-button" disabled={!userId}>تسجيل حركة النقاط</button></div>
          </form>
        </div>
      </section>
      <section className="panel activity-panel ledger-panel">
        <div className="section-heading"><div><span className="eyebrow">حركات الرصيد</span><h2>سجل النقاط</h2></div><span className="soft-pill">{points.filter((item) => item.status === "active").length} حركة</span></div>
        {points.length ? <div className="table-scroll"><table><thead><tr><th>الشاب</th><th>السبب</th><th>التاريخ</th><th>النقاط</th></tr></thead><tbody>{[...points].sort((a, b) => b.created_at.localeCompare(a.created_at)).map((item) => <tr key={item.id}><td>{users.find((person) => person.id === item.user_id)?.full_name ?? "عضو"}</td><td>{item.reason}</td><td>{new Date(item.created_at).toLocaleDateString("ar")}</td><td><strong className={item.points > 0 ? "positive-points" : "negative-points"}>{item.points > 0 ? "+" : ""}{item.points.toLocaleString("ar")}</strong></td></tr>)}</tbody></table></div> : <div className="empty-state"><span>✦</span><p>سيظهر سجل النقاط عند تسجيل الحضور أو منح نقاط إضافية.</p></div>}
      </section>
    </div>
  );
}
