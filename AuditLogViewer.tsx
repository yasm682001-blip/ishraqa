import { useEffect, useState } from "react";
import { loadAuditLogs, type AuditLogRecord } from "../api";

export default function AuditLogViewer() {
  const [records, setRecords] = useState<AuditLogRecord[]>([]);
  const [error, setError] = useState("");
  const [loading, setLoading] = useState(true);

  async function refresh() {
    setLoading(true);
    setError("");
    try {
      setRecords(await loadAuditLogs());
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحميل سجل التدقيق");
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => {
    void refresh();
  }, []);

  return (
    <section className="page-content">
      <header className="page-intro">
        <div>
          <span className="eyebrow">حوكمة وشفافية</span>
          <h2>سجل العمليات الإدارية</h2>
          <p>يعرض سجلًا مختصرًا للعمليات الناجحة دون تفاصيل أو ملاحظات سرية.</p>
        </div>
        <button className="secondary-button" onClick={() => void refresh()} disabled={loading}>
          {loading ? "جارٍ التحديث..." : "تحديث السجل"}
        </button>
      </header>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      <div className="panel recent-panel">
        {loading && records.length === 0 ? (
          <div className="empty-state"><p>جارٍ تحميل السجل...</p></div>
        ) : records.length === 0 ? (
          <div className="empty-state"><span>◎</span><p>لا توجد عمليات مسجلة حتى الآن.</p></div>
        ) : (
          <div className="table-scroll">
            <table>
              <thead>
                <tr>
                  <th>المنفذ</th>
                  <th>العملية</th>
                  <th>الكيان</th>
                  <th>معرّف السجل</th>
                  <th>الجهاز</th>
                  <th>التاريخ</th>
                </tr>
              </thead>
              <tbody>
                {records.map((record) => (
                  <tr key={record.id}>
                    <td>{record.actor_name ?? "حساب غير متاح"}</td>
                    <td dir="ltr">{record.action}</td>
                    <td dir="ltr">{record.entity_type}</td>
                    <td dir="ltr">{record.entity_id ?? "—"}</td>
                    <td dir="ltr">{record.device_id ?? "—"}</td>
                    <td>{new Intl.DateTimeFormat("ar", {
                      dateStyle: "medium",
                      timeStyle: "short",
                    }).format(new Date(record.created_at))}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </section>
  );
}
