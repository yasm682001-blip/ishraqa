import { useEffect, useMemo, useState } from "react";
import { createUnit, updateUnit } from "../api";
import {
  assignSupervisor, createCareNote, loadCareNotes, loadHierarchy, removeSupervisorAssignment, updateCareNote
} from "../hierarchyApi";
import type { CareNote, CareNoteCategory, CareNotePriority, CareNoteStatus, HierarchySummary, HierarchyUnit, Unit, User } from "../types";

interface Props { units: Unit[]; users: User[]; actor: User; onRefresh: () => Promise<void>; }
const titles: Record<Unit["unit_type"], string> = { sector: "قطاع", branch: "شعبة", group: "مجموعة" };
const roleTitles: Partial<Record<User["role"], string>> = {
  super_admin: "مشرف المنظومة",
  general_supervisor: "مشرف عام",
  sector_supervisor: "مشرف قطاع",
  branch_supervisor: "مسؤول شعبة",
  educator: "مربي",
};
const categoryTitles: Record<CareNoteCategory, string> = {
  repeated_absence: "غياب متكرر",
  academic_decline: "تراجع دراسي",
  educational_support: "مساندة تربوية",
  other: "أمر آخر",
};
const priorityTitles: Record<CareNotePriority, string> = { low: "هادئة", normal: "عادية", high: "عاجلة" };
const statusTitles: Record<CareNoteStatus, string> = { open: "مفتوحة", in_progress: "قيد المتابعة", resolved: "تمت المعالجة" };

function exportCsv(units: HierarchyUnit[]): void {
  const rows = [
    ["الوحدة", "المستوى", "المسؤول", "المربي", "المجموعات", "المربون", "الشباب"],
    ...units.map((unit) => [
      unit.name,
      titles[unit.unit_type],
      unit.supervisor_name ?? "",
      unit.educator_name ?? "",
      String(unit.group_count),
      String(unit.educator_count),
      String(unit.youth_count),
    ]),
  ];
  const csv = `\uFEFF${rows.map((row) => row.map((cell) => `"${cell.replaceAll('"', '""')}"`).join(",")).join("\r\n")}`;
  const link = document.createElement("a");
  link.href = URL.createObjectURL(new Blob([csv], { type: "text/csv;charset=utf-8" }));
  link.download = `ishraqa-hierarchy-${new Date().toISOString().slice(0, 10)}.csv`;
  link.click();
  URL.revokeObjectURL(link.href);
}

export default function Organization({ units, users, actor, onRefresh }: Props) {
  const [hierarchy, setHierarchy] = useState<HierarchySummary | null>(null);
  const [careNotes, setCareNotes] = useState<CareNote[]>([]);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState("");
  const [adding, setAdding] = useState<{ type: Unit["unit_type"]; parentId: string | null } | null>(null);
  const [name, setName] = useState("");
  const [selectedUnitId, setSelectedUnitId] = useState("");
  const [assignmentUnitId, setAssignmentUnitId] = useState("");
  const [assignmentUserId, setAssignmentUserId] = useState("");
  const [noteUnitId, setNoteUnitId] = useState("");
  const [noteYouthId, setNoteYouthId] = useState("");
  const [noteCategory, setNoteCategory] = useState<CareNoteCategory>("educational_support");
  const [notePriority, setNotePriority] = useState<CareNotePriority>("normal");
  const [noteTitle, setNoteTitle] = useState("");
  const [noteMessage, setNoteMessage] = useState("");
  const [resolutionNotes, setResolutionNotes] = useState<Record<string, string>>({});

  async function refreshWorkspace() {
    const [summary, notes] = await Promise.all([
      loadHierarchy(actor, units, users),
      loadCareNotes(),
    ]);
    setHierarchy(summary);
    setCareNotes(notes);
  }

  useEffect(() => {
    let active = true;
    refreshWorkspace().catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل بيانات الإشراف");
    });
    return () => { active = false; };
  }, [actor.id, units, users]);

  const visibleUnits = hierarchy?.units ?? [];
  const visibleAssignments = hierarchy?.assignments ?? [];
  const children = useMemo(() => {
    const index = new Map<string, HierarchyUnit[]>();
    for (const unit of visibleUnits) {
      if (unit.parent_id) index.set(unit.parent_id, [...(index.get(unit.parent_id) ?? []), unit]);
    }
    return index;
  }, [visibleUnits]);
  const unitById = useMemo(() => new Map(visibleUnits.map((unit) => [unit.id, unit])), [visibleUnits]);
  const groups = visibleUnits.filter((unit) => unit.unit_type === "group");
  const supervisors = users.filter((person) => ["sector_supervisor", "branch_supervisor", "educator"].includes(person.role));
  const canAssign = ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor"].includes(actor.role);
  const canCreateTopLevel = ["super_admin", "general_supervisor"].includes(actor.role);
  const canManageNotes = ["super_admin", "general_supervisor"].includes(actor.role);
  const youthForNote = users.filter((person) => person.role === "youth" && person.unit_id === noteUnitId);

  async function run(key: string, action: () => Promise<void>, success?: string) {
    setBusy(key);
    setError("");
    try {
      await action();
      await refreshWorkspace();
      if (success) setError(success);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر إتمام العملية");
    } finally {
      setBusy("");
    }
  }

  async function addUnit(event: React.FormEvent) {
    event.preventDefault();
    if (!adding || !name.trim()) return;
    await run("unit-create", async () => {
      await createUnit({
        id: crypto.randomUUID(), name: name.trim(), unit_type: adding.type,
        parent_id: adding.parentId, supervisor_id: null
      });
      setName("");
      setAdding(null);
      await onRefresh();
    });
  }

  async function assignDirectSupervisor(unit: Unit, supervisorId: string) {
    await run(`direct-${unit.id}`, async () => {
      await updateUnit(unit.id, { supervisor_id: supervisorId || null });
      await onRefresh();
    });
  }

  async function createAssignment(event: React.FormEvent) {
    event.preventDefault();
    const person = supervisors.find((candidate) => candidate.id === assignmentUserId);
    if (!assignmentUnitId || !person) return;
    await run("assignment", async () => {
      await assignSupervisor(assignmentUnitId, person);
      setAssignmentUserId("");
    });
  }

  async function submitCareNote(event: React.FormEvent) {
    event.preventDefault();
    if (!noteUnitId || !noteTitle.trim() || !noteMessage.trim()) return;
    await run("care-note", async () => {
      await createCareNote({
        id: crypto.randomUUID(),
        unit_id: noteUnitId,
        youth_id: noteYouthId || null,
        category: noteCategory,
        priority: notePriority,
        title: noteTitle.trim(),
        message: noteMessage.trim(),
      });
      setNoteTitle("");
      setNoteMessage("");
      setNoteYouthId("");
    });
  }

  function renderUnit(unit: HierarchyUnit, depth: number): React.ReactNode {
    const supervisorRole = unit.unit_type === "sector" ? "sector_supervisor" : unit.unit_type === "branch" ? "branch_supervisor" : "educator";
    const childType = unit.unit_type === "sector" ? "branch" : unit.unit_type === "branch" ? "group" : null;
    const directAssignments = visibleAssignments.filter((assignment) => assignment.unit_id === unit.id);
    return (
      <div className="tree-node" key={unit.id}>
        <div className="tree-card" style={{ "--depth": depth } as React.CSSProperties}>
          <div className={`tree-symbol ${unit.unit_type}`}>{unit.unit_type === "sector" ? "◈" : unit.unit_type === "branch" ? "⌘" : "♧"}</div>
          <button className="tree-name tree-name-button" onClick={() => setSelectedUnitId(unit.id)} aria-label={`تفاصيل ${unit.name}`}>
            <strong>{unit.name}</strong>
            <small>{titles[unit.unit_type]} · {unit.group_count} مجموعات · {unit.educator_count} مربين · {unit.youth_count} شباب</small>
          </button>
          {canAssign ? <label className="supervisor-select" title={unit.supervisor_name ? `المسؤول الحالي: ${unit.supervisor_name}` : "تعيين مسؤول الوحدة"}>
            <span>المسؤول المباشر</span>
            <select aria-label={`مشرف ${unit.name}`} value={unit.supervisor_id ?? ""} onChange={(event) => void assignDirectSupervisor(unit, event.target.value)}>
              <option value="">غير معيّن</option>
              {users.filter((person) => person.role === supervisorRole).map((person) => <option value={person.id} key={person.id}>{person.full_name}</option>)}
            </select>
          </label> : <span className="tree-supervisor">{unit.supervisor_name ?? "لا يوجد مسؤول مباشر"}</span>}
          {canAssign && childType && <button className="icon-button" title={`إضافة ${titles[childType]}`} onClick={() => setAdding({ type: childType, parentId: unit.id })}>＋</button>}
        </div>
        {directAssignments.length > 0 && (
          <div className="hierarchy-assignment-chips">
            {directAssignments.map((assignment) => <span className="soft-pill" key={assignment.id}>{assignment.user_name} · {roleTitles[assignment.user_role] ?? assignment.user_role}
              {canAssign && <button aria-label={`إزالة إسناد ${assignment.user_name}`} onClick={() => void run(`remove-${assignment.id}`, () => removeSupervisorAssignment(assignment.id))}>×</button>}
            </span>)}
          </div>
        )}
        {children.get(unit.id)?.map((child) => renderUnit(child, depth + 1))}
      </div>
    );
  }

  return (
    <div className="page-content hierarchy-page">
      <section className="page-intro">
        <div><span className="eyebrow">نطاق الإشراف والتكامل</span><h2>الهيكل الإشرافي والمجموعات</h2><p>{hierarchy?.scope_label ?? "تدرّج واضح من الإشراف العام إلى المربي والمجموعة."}</p></div>
        <div className="hierarchy-actions"><button className="secondary-button" onClick={() => exportCsv(visibleUnits)}>تصدير CSV</button><button className="secondary-button print-button" onClick={() => window.print()}>طباعة الملخص</button></div>
      </section>
      {canCreateTopLevel && <div className="hierarchy-create-top"><button className="primary-button" onClick={() => setAdding({ type: "sector", parentId: null })}>＋ إضافة قطاع</button></div>}
      {error && <div className={`alert ${error.startsWith("تم") ? "success-alert" : "error-alert"}`} role="status">{error}</div>}
      <section className="hierarchy-summary-grid" aria-label="ملخص نطاق الإشراف">
        <article><span>المجموعات</span><strong>{hierarchy?.groups_total ?? groups.length}</strong></article>
        <article><span>المربون</span><strong>{hierarchy?.educators_total ?? 0}</strong></article>
        <article><span>الشباب</span><strong>{hierarchy?.youth_total ?? 0}</strong></article>
        <article><span>الوحدات الظاهرة</span><strong>{visibleUnits.length}</strong></article>
      </section>
      {adding && <form className="inline-form" onSubmit={(event) => void addUnit(event)}><div><strong>إضافة {titles[adding.type]}</strong><small>{adding.parentId ? `ضمن ${unitById.get(adding.parentId)?.name ?? ""}` : "في المستوى الأعلى"}</small></div><input autoFocus value={name} onChange={(event) => setName(event.target.value)} placeholder={`اسم ${titles[adding.type]}`} required /><button className="primary-button">حفظ</button><button type="button" className="secondary-button" onClick={() => setAdding(null)}>إلغاء</button></form>}
      {selectedUnitId && unitById.has(selectedUnitId) && <div className="hierarchy-drilldown"><span>التصفية الحالية: <strong>{unitById.get(selectedUnitId)?.name}</strong></span><button className="text-button" onClick={() => setSelectedUnitId("")}>عرض النطاق كاملًا</button></div>}
      <section className="panel tree-panel">
        <div className="section-heading"><div><span className="eyebrow">خريطة الوحدات</span><h2>المستويات والتجميع التلقائي</h2></div><span className="soft-pill">{visibleUnits.length} وحدة</span></div>
        {visibleUnits.length ? <div className="organization-tree">
          {selectedUnitId && unitById.has(selectedUnitId)
            ? renderUnit(unitById.get(selectedUnitId)!, 0)
            : visibleUnits.filter((unit) => !unit.parent_id || !unitById.has(unit.parent_id)).map((unit) => renderUnit(unit, 0))}
        </div> : <div className="empty-state"><span>⌘</span><p>لا توجد وحدات ضمن نطاق العرض المحفوظ حاليًا.</p></div>}
      </section>
      {canAssign && <section className="panel hierarchy-assignment-panel">
        <div className="section-heading"><div><span className="eyebrow">تعدد الإشراف</span><h2>إسناد مسؤول إلى مجموعات أو وحدات إضافية</h2></div></div>
        <p>يسمح هذا الإسناد بتوسيع نطاق المسؤول بجانب موقعه في الشجرة، وتُجمع أعداد الوحدات التابعة تلقائيًا.</p>
        <form className="hierarchy-assignment-form" onSubmit={(event) => void createAssignment(event)}>
          <label>الوحدة<select value={assignmentUnitId} onChange={(event) => setAssignmentUnitId(event.target.value)} required><option value="">اختر وحدة ضمن نطاقك</option>{visibleUnits.map((unit) => <option key={unit.id} value={unit.id}>{titles[unit.unit_type]} · {unit.name}</option>)}</select></label>
          <label>المسؤول الإضافي<select value={assignmentUserId} onChange={(event) => setAssignmentUserId(event.target.value)} required><option value="">اختر مربيًا أو مشرفًا</option>{supervisors.map((person) => <option key={person.id} value={person.id}>{person.full_name} · {roleTitles[person.role]}</option>)}</select></label>
          <button className="primary-button" disabled={busy === "assignment"}>إسناد النطاق</button>
        </form>
      </section>}
      <section className="panel care-note-panel">
        <div className="section-heading"><div><span className="eyebrow">متابعة هادئة وتصعيد مسؤول</span><h2>مذكرات المتابعة والمساندة</h2></div><span className="soft-pill">{careNotes.filter((note) => note.status !== "resolved").length} تحتاج متابعة</span></div>
        <form className="care-note-form" onSubmit={(event) => void submitCareNote(event)}>
          <label>المجموعة<select value={noteUnitId} onChange={(event) => { setNoteUnitId(event.target.value); setNoteYouthId(""); }} required><option value="">اختر المجموعة</option>{groups.map((unit) => <option key={unit.id} value={unit.id}>{unit.name}</option>)}</select></label>
          <label>الشاب (اختياري)<select value={noteYouthId} onChange={(event) => setNoteYouthId(event.target.value)} disabled={!noteUnitId}><option value="">ملاحظة على المجموعة</option>{youthForNote.map((youth) => <option key={youth.id} value={youth.id}>{youth.full_name}</option>)}</select></label>
          <label>نوع المتابعة<select value={noteCategory} onChange={(event) => setNoteCategory(event.target.value as CareNoteCategory)}>{Object.entries(categoryTitles).map(([key, title]) => <option key={key} value={key}>{title}</option>)}</select></label>
          <label>الأولوية<select value={notePriority} onChange={(event) => setNotePriority(event.target.value as CareNotePriority)}>{Object.entries(priorityTitles).map(([key, title]) => <option key={key} value={key}>{title}</option>)}</select></label>
          <label className="care-note-wide">عنوان المذكرة<input value={noteTitle} onChange={(event) => setNoteTitle(event.target.value)} minLength={2} maxLength={160} required /></label>
          <label className="care-note-wide">ملخص الحالة وخطوة المساندة<textarea value={noteMessage} onChange={(event) => setNoteMessage(event.target.value)} minLength={2} maxLength={3000} rows={3} required /></label>
          <button className="primary-button" disabled={busy === "care-note"}>حفظ وإرسال للمسؤول المباشر</button>
        </form>
        {!careNotes.length && <div className="empty-state"><p>لا توجد مذكرات متابعة في هذا النطاق.</p></div>}
        <div className="care-note-list">
          {careNotes.map((note) => {
            const canResolve = note.recipient_id === actor.id || canManageNotes;
            return <article className="care-note-card" key={note.id}>
              <div className="care-note-heading"><div><span className={`care-priority ${note.priority}`}>{priorityTitles[note.priority]}</span><span className="soft-pill">{statusTitles[note.status]}</span><h3>{note.title}</h3></div><time>{new Date(note.created_at).toLocaleDateString("ar")}</time></div>
              <p>{note.message}</p>
              <div className="care-note-meta"><span>{note.unit_name}{note.youth_name ? ` · ${note.youth_name}` : ""}</span><span>من {note.sender_name} إلى {note.recipient_name || "المسؤول المباشر"}</span><span>{categoryTitles[note.category]}</span></div>
              {note.resolution_note && <div className="care-resolution"><strong>خطوة المتابعة:</strong> {note.resolution_note}</div>}
              {canResolve && note.status !== "resolved" && <div className="care-note-actions">
                <input aria-label="ملحوظة المتابعة" placeholder="خطوة المتابعة أو المساندة" value={resolutionNotes[note.id] ?? ""} onChange={(event) => setResolutionNotes((current) => ({ ...current, [note.id]: event.target.value }))} />
                {note.status === "open" && <button className="secondary-button" disabled={busy === note.id} onClick={() => void run(note.id, () => updateCareNote(note, "in_progress", resolutionNotes[note.id] || null))}>بدء المتابعة</button>}
                <button className="primary-button" disabled={busy === note.id} onClick={() => void run(note.id, () => updateCareNote(note, "resolved", resolutionNotes[note.id] || "تمت المتابعة وإغلاق المذكرة."))}>تمت المعالجة</button>
              </div>}
            </article>;
          })}
        </div>
      </section>
    </div>
  );
}
