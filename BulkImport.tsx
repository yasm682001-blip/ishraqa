import { useState } from "react";
import { downloadImportTemplate, importYouth } from "../phase4Api";

export default function BulkImport() {
  const [file, setFile] = useState<File | null>(null);
  const [imported, setImported] = useState<Array<{ id: string; full_name: string; email: string; link_code: string | null }>>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!file) return;
    setBusy(true);
    setError("");
    setImported([]);
    try {
      const result = await importYouth(file);
      setImported(result.users);
      setFile(null);
      event.currentTarget.reset();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر استيراد الملف");
    } finally {
      setBusy(false);
    }
  }

  async function template() {
    try {
      await downloadImportTemplate();
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تنزيل النموذج");
    }
  }

  return (
    <div className="page-content">
      <section className="page-intro"><div><span className="eyebrow">استيراد منظم وآمن</span><h2>استيراد الشباب</h2><p>استورد ملف CSV بترميز UTF-8 أو ملف Excel بصيغة XLSX؛ لن تُضاف أي صفوف عند وجود أخطاء.</p></div><button className="secondary-button" onClick={() => void template()}>تحميل نموذج CSV</button></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      <section className="panel form-panel">
        <form className="import-form" onSubmit={(event) => void submit(event)}>
          <label>ملف الشباب<input type="file" accept=".csv,.xlsx,text/csv,application/vnd.openxmlformats-officedocument.spreadsheetml.sheet" onChange={(event) => setFile(event.target.files?.[0] ?? null)} required /></label>
          <p>الأعمدة المطلوبة: الاسم الكامل، البريد الإلكتروني، كلمة المرور، ومعرّف المجموعة. يمكن إضافة الهاتف وتاريخ الميلاد والمرحلة.</p>
          <button className="primary-button" disabled={!file || busy}>{busy ? "جارٍ التحقق والاستيراد…" : "تحقق واستيراد"}</button>
        </form>
      </section>
      {imported.length > 0 && <section className="panel recent-panel">
        <div className="alert success-alert" role="status">تم استيراد {imported.length} شاب بنجاح. شارك رمز الربط مع ولي الأمر المعني فقط.</div>
        <div className="table-scroll"><table><thead><tr><th>الاسم</th><th>البريد</th><th>رمز ربط ولي الأمر</th></tr></thead><tbody>
          {imported.map((person) => <tr key={person.id}><td>{person.full_name}</td><td dir="ltr">{person.email}</td><td><code className="link-code" dir="ltr">{person.link_code}</code></td></tr>)}
        </tbody></table></div>
      </section>}
    </div>
  );
}
