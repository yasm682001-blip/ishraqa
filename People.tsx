import { useMemo, useState } from "react";
import { createUser } from "../api";
import type { Role, Stage, Unit, User } from "../types";

interface Props { users: User[]; units: Unit[]; stages: Stage[]; role: Role; onRefresh: () => Promise<void>; }

export default function People({ users, units, stages, role: actorRole, onRefresh }: Props) {
  const [role, setRole] = useState<"youth" | "educator" | "parent">("youth");
  const [name, setName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [phone, setPhone] = useState("");
  const [guardianPhone, setGuardianPhone] = useState("");
  const [unitId, setUnitId] = useState("");
  const [stageId, setStageId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const scopedUnits = useMemo(() => units.filter((unit) => role === "youth" ? unit.unit_type === "group" : unit.unit_type === "group"), [units, role]);
  const isGeneralSupervisor = actorRole === "super_admin" || actorRole === "general_supervisor";
  const people = users.filter((person) => person.role === "youth" || person.role === "educator" || (isGeneralSupervisor && person.role === "parent"));

  async function submit(event: React.FormEvent) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      await createUser({
        id: crypto.randomUUID(), full_name: name.trim(), email: email.trim(), password,
        role, unit_id: unitId || null, stage_id: stageId || null,
        phone: phone.trim() || null, guardian_phone: guardianPhone.trim() || null
      });
      setName(""); setEmail(""); setPassword(""); setPhone(""); setGuardianPhone("");
      await onRefresh();
      if (!navigator.onLine) setNotice("تم حفظ العضو على هذا الجهاز وسيُزامن تلقائيًا عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذرت إضافة العضو");
    }
  }

  return (
    <div className="page-content">
      <section className="page-intro"><div><span className="eyebrow">مجتمع إشراقة</span><h2>الشباب والمربون</h2><p>إدارة العضوية والتسكين التربوي، مع رمز ربط خاص بكل شاب.</p></div><span className="soft-pill">{people.length} عضو</span></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className="alert success-alert" role="status">{notice}</div>}
      <section className="panel form-panel">
        <div className="section-heading"><div><span className="eyebrow">إضافة عضو جديد</span><h2>بيانات العضوية والتسكين</h2></div><span className="form-decoration">✦</span></div>
        <form className="member-form" onSubmit={(event) => void submit(event)}>
          <label>الاسم الكامل<input value={name} onChange={(event) => setName(event.target.value)} placeholder="مثال: أحمد محمد" minLength={2} required /></label>
          <label>البريد الإلكتروني<input type="email" dir="ltr" value={email} onChange={(event) => setEmail(event.target.value)} placeholder="name@example.com" required /></label>
          <label>كلمة المرور<input type="password" dir="ltr" value={password} onChange={(event) => setPassword(event.target.value)} minLength={8} placeholder="8 أحرف على الأقل" required /></label>
          <label>الدور<select value={role} onChange={(event) => setRole(event.target.value as "youth" | "educator" | "parent")}><option value="youth">شاب</option><option value="educator">مربي مجموعة</option>{isGeneralSupervisor && <option value="parent">ولي أمر</option>}</select></label>
          <label>رقم الموبايل<input type="tel" inputMode="tel" dir="ltr" value={phone} onChange={(event) => setPhone(event.target.value)} placeholder="اختياري" /></label>
          {role === "youth" && <label>رقم موبايل ولي الأمر<input type="tel" inputMode="tel" dir="ltr" value={guardianPhone} onChange={(event) => setGuardianPhone(event.target.value)} placeholder="يساعد على الربط التلقائي بعد الاعتماد" /></label>}
          {role !== "parent" && <label>المجموعة<select value={unitId} onChange={(event) => setUnitId(event.target.value)}><option value="">اختر المجموعة</option>{scopedUnits.map((unit) => <option value={unit.id} key={unit.id}>{unit.name}</option>)}</select></label>}
          {role !== "parent" && <label>المرحلة التربوية<select value={stageId} onChange={(event) => setStageId(event.target.value)}><option value="">اختر المرحلة</option>{stages.map((stage) => <option value={stage.id} key={stage.id}>{stage.name}</option>)}</select></label>}
          <div className="form-submit"><button className="primary-button" type="submit">إضافة إلى المجتمع <span>←</span></button></div>
        </form>
      </section>
      <section className="panel recent-panel">
        <div className="section-heading"><div><span className="eyebrow">قائمة الأعضاء</span><h2>الشباب والمربون المسجلون</h2></div></div>
        {people.length ? <div className="table-scroll"><table><thead><tr><th>الاسم</th><th>الدور</th><th>المجموعة</th><th>المرحلة</th><th>رقم ولي الأمر</th><th>رمز الربط</th></tr></thead><tbody>
          {people.map((person) => <tr key={person.id}><td><div className="table-person"><span className="mini-avatar">{person.full_name.slice(0, 1)}</span><div>{person.full_name}<small className="sub-cell" dir="ltr">{person.email}</small></div></div></td><td><span className="role-pill">{person.role === "youth" ? "شاب" : person.role === "educator" ? "مربي" : "ولي أمر"}</span></td><td>{units.find((unit) => unit.id === person.unit_id)?.name ?? "—"}</td><td>{stages.find((stage) => stage.id === person.stage_id)?.name ?? "—"}</td><td dir="ltr">{person.guardian_phone ?? "—"}</td><td>{person.link_code ? <code className="link-code" dir="ltr">{person.link_code}</code> : "—"}</td></tr>)}
        </tbody></table></div> : <div className="empty-state"><span>♧</span><p>ستظهر هنا قائمة الشباب والمربين بعد إضافتهم.</p></div>}
      </section>
    </div>
  );
}
