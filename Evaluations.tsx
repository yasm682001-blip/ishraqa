import { useMemo, useState } from "react";
import { createEvaluation } from "../phase2Api";
import type { Domain, Evaluation, User } from "../types";

interface Props { users: User[]; domains: Domain[]; evaluations: Evaluation[]; onRefresh: () => Promise<void>; }

export default function Evaluations({ users, domains, evaluations, onRefresh }: Props) {
  const youth = users.filter((person) => person.role === "youth");
  const [userId, setUserId] = useState(youth[0]?.id ?? "");
  const [domainId, setDomainId] = useState(domains[0]?.id ?? "");
  const [period, setPeriod] = useState<"weekly" | "monthly">("weekly");
  const [score, setScore] = useState(7);
  const [notes, setNotes] = useState("");
  const [strengths, setStrengths] = useState("");
  const [improvements, setImprovements] = useState("");
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");

  const history = useMemo(() => evaluations.filter((item) => item.user_id === userId && item.domain_id === domainId)
    .sort((left, right) => left.evaluated_at.localeCompare(right.evaluated_at)), [evaluations, userId, domainId]);
  const chartPoints = history.map((item, index) => {
    const x = history.length === 1 ? 50 : 8 + (index / (history.length - 1)) * 84;
    return `${x},${90 - item.score * 8}`;
  }).join(" ");

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setNotice("");
    setError("");
    try {
      await createEvaluation({
        id: crypto.randomUUID(), user_id: userId, domain_id: domainId, period, score,
        notes: notes.trim() || null, strengths: strengths.trim() || null,
        improvements: improvements.trim() || null, evaluated_at: new Date().toISOString()
      });
      setNotes(""); setStrengths(""); setImprovements("");
      setNotice(navigator.onLine ? "تم حفظ التقييم." : "حُفظ التقييم محليًا وسيُزامن عند عودة الاتصال.");
      await onRefresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ التقييم");
    }
  }

  return (
    <div className="page-content activity-page">
      <section className="page-intro"><div><span className="eyebrow">نموٌ متوازن</span><h2>التقييم الدوري</h2><p>سجّل ملاحظاتك التربوية، وتابع مسار النمو في المجالات السبعة.</p></div><span className="soft-pill">{evaluations.length} تقييم</span></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className={`alert ${navigator.onLine ? "success-alert" : "offline-alert"}`} role="status">{notice}</div>}
      <section className="evaluation-layout">
        <div className="panel activity-panel">
          <div className="section-heading"><div><span className="eyebrow">نموذج المربي</span><h2>تقييم شاب</h2></div><span className="activity-icon">✧</span></div>
          <form className="activity-form evaluation-form" onSubmit={(event) => void submit(event)}>
            <label>الشاب<select value={userId} onChange={(event) => setUserId(event.target.value)} required><option value="">اختر شابًا</option>{youth.map((person) => <option key={person.id} value={person.id}>{person.full_name}</option>)}</select></label>
            <label>المجال التربوي<select value={domainId} onChange={(event) => setDomainId(event.target.value)} required><option value="">اختر المجال</option>{domains.map((domain) => <option key={domain.id} value={domain.id}>{domain.name}</option>)}</select></label>
            <label>الفترة<select value={period} onChange={(event) => setPeriod(event.target.value as "weekly" | "monthly")}><option value="weekly">أسبوعي</option><option value="monthly">شهري</option></select></label>
            <label className="score-control">الدرجة: <b>{score} / 10</b><input type="range" min="1" max="10" value={score} onChange={(event) => setScore(Number(event.target.value))} /></label>
            <label>نقاط القوة<textarea value={strengths} onChange={(event) => setStrengths(event.target.value)} rows={2} placeholder="ما الذي برع فيه الشاب؟" /></label>
            <label>مجالات التحسين<textarea value={improvements} onChange={(event) => setImprovements(event.target.value)} rows={2} placeholder="ما الذي يحتاج إلى دعم؟" /></label>
            <label className="full-span">ملاحظات تربوية<textarea value={notes} onChange={(event) => setNotes(event.target.value)} rows={3} placeholder="ملاحظات تساعد في متابعة النمو" /></label>
            <div className="activity-submit full-span"><button className="primary-button" disabled={!userId || !domainId}>حفظ التقييم</button></div>
          </form>
        </div>
        <section className="panel activity-panel growth-panel">
          <div className="section-heading"><div><span className="eyebrow">سجل التطور</span><h2>مسار الأداء</h2></div><span className="soft-pill">{history.length} قراءة</span></div>
          <div className="chart-caption"><span>{youth.find((person) => person.id === userId)?.full_name ?? "اختر شابًا"}</span><span>{domains.find((domain) => domain.id === domainId)?.name ?? "المجال"}</span></div>
          {history.length ? <div className="growth-chart"><div className="chart-grid"><span>١٠</span><span>٥</span><span>١</span></div><svg viewBox="0 0 100 100" preserveAspectRatio="none" role="img" aria-label="رسم تطور التقييم"><polyline points={chartPoints} fill="none" stroke="#059669" strokeWidth="2" vectorEffect="non-scaling-stroke" />{history.map((item, index) => { const x = history.length === 1 ? 50 : 8 + (index / (history.length - 1)) * 84; return <circle key={item.id} cx={x} cy={90 - item.score * 8} r="2.2" fill="#fff" stroke="#059669" strokeWidth="1.5" vectorEffect="non-scaling-stroke" />; })}</svg></div> : <div className="empty-state chart-empty"><span>↗</span><p>ستظهر هنا درجات التقييم مع تقدم رحلة الشاب.</p></div>}
          <div className="evaluation-history">{[...history].reverse().map((item) => <article key={item.id} className="evaluation-history-row"><div className="score-bubble">{item.score}</div><div><strong>{item.period === "weekly" ? "تقييم أسبوعي" : "تقييم شهري"}</strong><small>{new Date(item.evaluated_at).toLocaleDateString("ar")}</small></div><span>{item.notes || item.strengths || "متابعة تربوية"}</span></article>)}</div>
        </section>
      </section>
    </div>
  );
}
