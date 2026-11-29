import { useEffect, useState } from "react";
import { loadArchived, restoreArchived, type ArchiveEntity } from "../phase4Api";
import type { ArchiveEntry } from "../types";

const entities: Array<{ value: ArchiveEntity; label: string }> = [
  { value: "users", label: "المستخدمون" },
  { value: "units", label: "الوحدات التنظيمية" },
  { value: "stages", label: "المراحل التربوية" },
  { value: "sessions", label: "اللقاءات" },
  { value: "attendance", label: "سجلات الحضور" },
  { value: "evaluations", label: "التقييمات" },
  { value: "points", label: "حركات النقاط" },
  { value: "zad-completions", label: "إتمام زاد الطريق" },
  { value: "parent-links", label: "روابط ولي الأمر" },
  { value: "parent-messages", label: "الرسائل التربوية" },
  { value: "notifications", label: "الإشعارات" },
  { value: "certificates", label: "الشهادات" },
];

export default function Archive() {
  const [entity, setEntity] = useState<ArchiveEntity>("users");
  const [records, setRecords] = useState<ArchiveEntry[]>([]);
  const [error, setError] = useState("");

  async function refresh() {
    try {
      setRecords(await loadArchived(entity));
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحميل الأرشيف");
    }
  }

  useEffect(() => { void refresh(); }, [entity]);

  async function restore(id: string) {
    try {
      await restoreArchived(entity, id);
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذرت استعادة السجل");
    }
  }

  return (
    <div className="page-content">
      <section className="page-intro"><div><span className="eyebrow">إدارة السجلات المحفوظة</span><h2>الأرشيف</h2><p>استعراض السجلات المؤرشفة واستعادتها إلى الحالة النشطة.</p></div></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      <section className="panel archive-filter"><label>نوع السجلات<select value={entity} onChange={(event) => setEntity(event.target.value as ArchiveEntity)}>{entities.map((item) => <option value={item.value} key={item.value}>{item.label}</option>)}</select></label><span className="soft-pill">{records.length} سجل</span></section>
      <section className="panel recent-panel">
        {records.length ? <div className="table-scroll"><table><thead><tr><th>السجل</th><th>تاريخ الأرشفة/الإنشاء</th><th>الإجراء</th></tr></thead><tbody>
          {records.map((record) => <tr key={record.id}><td>{record.title}</td><td>{new Date(record.created_at).toLocaleDateString("ar")}</td><td><button className="secondary-button" onClick={() => void restore(record.id)}>استعادة</button></td></tr>)}
        </tbody></table></div> : <div className="empty-state"><span>▤</span><p>لا توجد سجلات مؤرشفة في هذا القسم.</p></div>}
      </section>
    </div>
  );
}
