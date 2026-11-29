import { useEffect, useMemo, useState } from "react";
import { downloadReport, loadReport } from "../phase3Api";
import type { ReportRow, Unit } from "../types";

interface Props { units: Unit[]; }

function localDate(value: Date): string {
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${value.getFullYear()}-${month}-${day}`;
}

const today = localDate(new Date());
const monthAgoDate = new Date();
monthAgoDate.setDate(monthAgoDate.getDate() - 30);
const monthAgo = localDate(monthAgoDate);

export default function Reports({ units }: Props) {
  const [sectorId, setSectorId] = useState("");
  const [branchId, setBranchId] = useState("");
  const [groupId, setGroupId] = useState("");
  const [fromDate, setFromDate] = useState(monthAgo);
  const [toDate, setToDate] = useState(today);
  const [rows, setRows] = useState<ReportRow[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");

  const sectors = useMemo(() => units.filter((unit) => unit.unit_type === "sector"), [units]);
  const branches = useMemo(() => units.filter((unit) => unit.unit_type === "branch" && unit.parent_id === sectorId), [units, sectorId]);
  const groups = useMemo(() => units.filter((unit) => unit.unit_type === "group" && unit.parent_id === branchId), [units, branchId]);
  const selectedUnit = groupId || branchId || sectorId;

  useEffect(() => {
    let active = true;
    setBusy(true);
    setError("");
    loadReport(fromDate, toDate, selectedUnit).then((result) => {
      if (active) setRows(result);
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل التقارير");
    }).finally(() => {
      if (active) setBusy(false);
    });
    return () => { active = false; };
  }, [fromDate, toDate, selectedUnit]);

  async function exportFile(format: "xlsx" | "pdf") {
    setBusy(true);
    setError("");
    try {
      await downloadReport(format, fromDate, toDate, selectedUnit);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تصدير التقرير");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page-content reports-page">
      <div className="page-intro"><div><span className="eyebrow">قراءة الأثر بالأرقام</span><h2>التقارير والتحليلات</h2><p>تابع الحضور، زاد الطريق، التقييمات، وحالات الانقطاع ضمن نطاقك.</p></div></div>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      <section className="panel report-filters">
        <label>القطاع<select value={sectorId} onChange={(event) => { setSectorId(event.target.value); setBranchId(""); setGroupId(""); }}><option value="">كل النطاق</option>{sectors.map((unit) => <option key={unit.id} value={unit.id}>{unit.name}</option>)}</select></label>
        <label>الشعبة<select value={branchId} disabled={!sectorId} onChange={(event) => { setBranchId(event.target.value); setGroupId(""); }}><option value="">كل الشعب</option>{branches.map((unit) => <option key={unit.id} value={unit.id}>{unit.name}</option>)}</select></label>
        <label>المجموعة<select value={groupId} disabled={!branchId} onChange={(event) => setGroupId(event.target.value)}><option value="">كل المجموعات</option>{groups.map((unit) => <option key={unit.id} value={unit.id}>{unit.name}</option>)}</select></label>
        <label>من تاريخ<input type="date" value={fromDate} onChange={(event) => setFromDate(event.target.value)} /></label>
        <label>إلى تاريخ<input type="date" value={toDate} onChange={(event) => setToDate(event.target.value)} /></label>
        <div className="report-export"><button className="secondary-button" disabled={busy} onClick={() => void exportFile("xlsx")}>تصدير Excel</button><button className="primary-button" disabled={busy} onClick={() => void exportFile("pdf")}>تصدير PDF</button><button className="secondary-button print-button" onClick={() => window.print()}>طباعة</button></div>
      </section>
      <section className="panel report-table-panel">
        <div className="section-heading"><div><span className="eyebrow">مؤشرات الفترة</span><h2>ملخص أداء المجموعات</h2></div><span className="soft-pill">{busy ? "جارٍ التحديث..." : `${rows.length} مجموعة`}</span></div>
        <div className="table-scroll"><table className="report-table">
          <thead><tr><th>المجموعة</th><th>الشباب</th><th>سجلات الحضور</th><th>الحضور</th><th>إتمام زاد</th><th>نسبة الإتمام</th><th>متوسط التقييم</th><th>تنبيهات الانقطاع</th></tr></thead>
          <tbody>{rows.map((row) => <tr key={row.unit_id}><td><strong>{row.unit_name}</strong></td><td>{row.youth_count}</td><td>{row.attendance_records}</td><td>{row.attendance_rate.toLocaleString("ar")}٪</td><td>{row.zad_completions}</td><td>{row.zad_completion_rate.toLocaleString("ar")}٪</td><td>{row.average_evaluation?.toLocaleString("ar") ?? "—"}</td><td>{row.dropout_alerts}</td></tr>)}</tbody>
        </table></div>
        {!rows.length && !busy && <div className="empty-state"><span>▤</span><p>لا توجد بيانات لهذه الفترة أو النطاق المحدد.</p></div>}
      </section>
    </div>
  );
}
