import { useEffect, useState } from "react";
import { issueCertificate, loadCertificates } from "../phase4Api";
import type { Certificate, Role, User } from "../types";

interface Props { role: Role; users: User[]; }

const issuerRoles: Role[] = ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"];

export default function Certificates({ role, users }: Props) {
  const canIssue = issuerRoles.includes(role);
  const youth = users.filter((user) => user.role === "youth" && user.status === "active");
  const [certificates, setCertificates] = useState<Certificate[]>([]);
  const [userId, setUserId] = useState(youth[0]?.id ?? "");
  const [title, setTitle] = useState("");
  const [reason, setReason] = useState("");
  const [printingId, setPrintingId] = useState("");
  const [error, setError] = useState("");

  async function refresh() {
    try {
      setCertificates(await loadCertificates());
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحميل الشهادات");
    }
  }

  useEffect(() => { void refresh(); }, []);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    try {
      await issueCertificate({ user_id: userId, title: title.trim(), reason: reason.trim() });
      setTitle("");
      setReason("");
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر إصدار الشهادة");
    }
  }

  const studentName = (id: string) => users.find((user) => user.id === id)?.full_name ?? "الشاب";
  return (
    <div className="page-content certificate-page">
      <section className="page-intro"><div><span className="eyebrow">تقديرٌ يستحق أن يُروى</span><h2>شهادات التقدير</h2><p>إصدار الشهادات ومراجعة رمز التحقق وطباعتها بتصميم إشراقة.</p></div></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {canIssue && <section className="panel form-panel no-print">
        <div className="section-heading"><div><span className="eyebrow">تقدير الإنجاز</span><h2>إصدار شهادة جديدة</h2></div></div>
        <form className="member-form" onSubmit={(event) => void submit(event)}>
          <label>الشاب<select value={userId} onChange={(event) => setUserId(event.target.value)} required><option value="">اختر الشاب</option>{youth.map((person) => <option value={person.id} key={person.id}>{person.full_name}</option>)}</select></label>
          <label>عنوان الشهادة<input value={title} onChange={(event) => setTitle(event.target.value)} minLength={2} maxLength={180} required /></label>
          <label>سبب التقدير<input value={reason} onChange={(event) => setReason(event.target.value)} minLength={2} maxLength={500} required /></label>
          <div className="form-submit"><button className="primary-button" disabled={!userId}>إصدار الشهادة</button></div>
        </form>
      </section>}
      <section className="certificate-grid certificate-list">
        {certificates.map((certificate) => (
          <article className={`certificate-card ${printingId === certificate.id ? "is-print-target" : ""}`} key={certificate.id}>
            <div className="certificate-ornament">✦ إشراقة ✦</div><span>شهادة تقدير</span><h3>{certificate.title}</h3>
            <strong>{studentName(certificate.user_id)}</strong><p>{certificate.reason}</p>
            <small>التاريخ: {new Date(certificate.created_at).toLocaleDateString("ar")}</small>
            <small>رمز التحقق: <b dir="ltr">{certificate.verification_code}</b></small>
            <button className="secondary-button no-print" onClick={() => { setPrintingId(certificate.id); window.setTimeout(() => window.print(), 50); }}>طباعة الشهادة</button>
          </article>
        ))}
        {!certificates.length && <section className="panel empty-state"><span>✦</span><p>لا توجد شهادات صادرة حتى الآن.</p></section>}
      </section>
    </div>
  );
}
