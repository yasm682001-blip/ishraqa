import { useState } from "react";
import {
  approvalLabels, createResource, createZadItem, reviewItem, scheduleZadItem,
  scheduleResource, submitResource, submitZadItem, uploadResource, loadReviews
} from "../phase3Api";
import type {
  ApprovalStatus, Domain, EducationalResource, ResourceType, ReviewLog, Stage, User, ZadContentType, ZadDailyItem
} from "../types";

interface Props {
  user: User;
  domains: Domain[];
  stages: Stage[];
  items: ZadDailyItem[];
  resources: EducationalResource[];
  onRefresh: () => Promise<void>;
}

const zadTypes: Array<{ value: ZadContentType; label: string }> = [
  { value: "ayah", label: "آية اليوم" }, { value: "hadith", label: "حديث اليوم" },
  { value: "educational_benefit", label: "فائدة تربوية" }, { value: "reflection_question", label: "سؤال للتفكر" },
  { value: "daily_challenge", label: "تحدي اليوم" }, { value: "reading_treasure", label: "كنز القراءة" },
  { value: "story_stance", label: "شخصية وموقف" },
];
const resourceTypes: Array<{ value: ResourceType; label: string }> = [
  { value: "article", label: "مقال" }, { value: "pdf", label: "PDF" }, { value: "video", label: "فيديو" },
  { value: "educator_guide", label: "دليل مربي" }, { value: "activity_plan", label: "خطة نشاط" },
];

export default function ContentLibrary({ user, domains, stages, items, resources, onRefresh }: Props) {
  const isReviewer = user.role === "sharia_reviewer";
  const canReview = isReviewer || user.role === "super_admin" || user.role === "general_supervisor";
  const [tab, setTab] = useState<"zad" | "resources">("zad");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [busy, setBusy] = useState(false);
  const [reviews, setReviews] = useState<Record<string, ReviewLog[]>>({});
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});

  async function act(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      await onRefresh();
      setNotice(success);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تنفيذ العملية");
    } finally {
      setBusy(false);
    }
  }

  async function createZad(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    await act(async () => {
      const item = await createZadItem({
        target_date: String(form.get("target_date")), domain_id: String(form.get("domain_id")),
        stage_id: String(form.get("stage_id")) || null, content_type: String(form.get("content_type")) as ZadContentType,
        title: String(form.get("title")), main_text: String(form.get("main_text")),
        explanation: String(form.get("explanation")) || null,
        practical_application: String(form.get("practical_application")) || null,
        verified_source: String(form.get("verified_source")) || null,
        hadith_grade: String(form.get("hadith_grade")) || null,
        points_reward: Number(form.get("points_reward") || 0),
      });
      await submitZadItem(item.id);
    }, "أُرسلت المادة للمراجعة الشرعية والتربوية");
    formElement.reset();
  }

  async function createLibraryResource(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    await act(async () => {
      const file = form.get("file");
      const type = String(form.get("resource_type")) as ResourceType;
      const uploaded = file instanceof File && file.size ? await uploadResource(file) : null;
      const resource = await createResource({
        title: String(form.get("title")), description: String(form.get("description")) || null,
        domain_id: String(form.get("domain_id")), stage_id: String(form.get("stage_id")) || null,
        resource_type: type,
        external_url: String(form.get("external_url")) || null,
        storage_key: uploaded?.storage_key ?? null,
        author: String(form.get("author")) || null,
      });
      await submitResource(resource.id);
    }, "أُرسل المورد للمراجعة");
    formElement.reset();
  }

  async function review(targetType: "zad_item" | "resource", id: string, decision: ReviewLog["decision"]) {
    await act(
      () => reviewItem(targetType, id, decision, reviewNotes[id] ?? ""),
      decision === "approved" ? "تم اعتماد المادة" : decision === "needs_revision" ? "أُعيدت المادة للتعديل" : "تم رفض المادة وأرشفتها"
    );
  }

  async function showReviews(targetType: "zad_item" | "resource", id: string) {
    try {
      const history = await loadReviews(targetType, id);
      setReviews((current) => ({ ...current, [id]: history }));
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحميل سجل المراجعة");
    }
  }

  function status(statusValue: ApprovalStatus) {
    return <span className={`approval-pill approval-${statusValue}`}>{approvalLabels[statusValue]}</span>;
  }

  const itemView = (item: ZadDailyItem) => (
    <article className="content-row" key={item.id}>
      <div className="content-row-main"><div><strong>{item.title}</strong><small>{zadTypes.find((type) => type.value === item.content_type)?.label} · {item.target_date}</small></div>{status(item.status)}</div>
      <p>{item.main_text}</p>
      {canReview && item.status === "pending_review" ? <div className="review-actions">
        <input aria-label="ملاحظات المراجعة" placeholder="ملاحظات أو سبب القرار" value={reviewNotes[item.id] ?? ""} onChange={(event) => setReviewNotes((current) => ({ ...current, [item.id]: event.target.value }))} />
        <button className="primary-button" disabled={busy} onClick={() => void review("zad_item", item.id, "approved")}>اعتماد</button>
        <button className="secondary-button" disabled={busy} onClick={() => void review("zad_item", item.id, "needs_revision")}>إعادة للتعديل</button>
        <button className="reject-button" disabled={busy} onClick={() => void review("zad_item", item.id, "rejected")}>رفض</button>
      </div> : <div className="content-row-actions">
        {item.status === "draft" && <button className="secondary-button" disabled={busy} onClick={() => void act(() => submitZadItem(item.id), "أُرسلت المادة للمراجعة")}>إرسال للمراجعة</button>}
        {item.status === "approved" && <button className="secondary-button" disabled={busy} onClick={() => void act(() => scheduleZadItem(item.id), "تمت جدولة المادة")}>جدولة</button>}
      </div>}
      <button className="text-button review-history-button" onClick={() => void showReviews("zad_item", item.id)}>سجل المراجعة</button>
      {reviews[item.id]?.map((entry) => <p className="review-history" key={entry.id}>{entry.decision} · {entry.notes || "دون ملاحظات"}</p>)}
    </article>
  );

  const resourceView = (resource: EducationalResource) => (
    <article className="content-row" key={resource.id}>
      <div className="content-row-main"><div><strong>{resource.title}</strong><small>{resourceTypes.find((type) => type.value === resource.resource_type)?.label} · {resource.author ?? "دون مؤلف"}</small></div>{status(resource.status)}</div>
      <p>{resource.description}</p>
      {canReview && resource.status === "pending_review" ? <div className="review-actions">
        <input aria-label="ملاحظات المراجعة" placeholder="ملاحظات أو سبب القرار" value={reviewNotes[resource.id] ?? ""} onChange={(event) => setReviewNotes((current) => ({ ...current, [resource.id]: event.target.value }))} />
        <button className="primary-button" disabled={busy} onClick={() => void review("resource", resource.id, "approved")}>اعتماد</button>
        <button className="secondary-button" disabled={busy} onClick={() => void review("resource", resource.id, "needs_revision")}>إعادة للتعديل</button>
        <button className="reject-button" disabled={busy} onClick={() => void review("resource", resource.id, "rejected")}>رفض</button>
      </div> : <div className="content-row-actions">      {resource.status === "approved" && <button className="secondary-button" disabled={busy} onClick={() => void act(() => scheduleResource(resource.id), "تمت جدولة المورد")}>جدولة</button>}</div>}
      <button className="text-button review-history-button" onClick={() => void showReviews("resource", resource.id)}>سجل المراجعة</button>
      {reviews[resource.id]?.map((entry) => <p className="review-history" key={entry.id}>{entry.decision} · {entry.notes || "دون ملاحظات"}</p>)}
    </article>
  );

  return (
    <div className="page-content">
      <div className="page-intro"><div><span className="eyebrow">إثراء المحتوى الموثوق</span><h2>زاد الطريق والمكتبة</h2><p>إنشاء المحتوى وإرساله للمراجعة الشرعية والتربوية قبل النشر.</p></div></div>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className="alert success-alert" role="status">{notice}</div>}
      <div className="content-tabs"><button className={tab === "zad" ? "tab-active" : ""} onClick={() => setTab("zad")}>زاد الطريق</button><button className={tab === "resources" ? "tab-active" : ""} onClick={() => setTab("resources")}>المكتبة التربوية</button></div>
      {!isReviewer && tab === "zad" && <section className="panel activity-panel">
        <div className="section-heading"><div><span className="eyebrow">مادة جديدة</span><h2>إنشاء مادة زاد وإرسالها للمراجعة</h2></div></div>
        <form className="activity-form content-form" onSubmit={(event) => void createZad(event)}>
          <label>التاريخ المستهدف<input type="date" name="target_date" required /></label>
          <label>نوع المادة<select name="content_type">{zadTypes.map((type) => <option value={type.value} key={type.value}>{type.label}</option>)}</select></label>
          <label>المجال<select name="domain_id" required>{domains.map((domain) => <option value={domain.id} key={domain.id}>{domain.name}</option>)}</select></label>
          <label>المرحلة<select name="stage_id"><option value="">عام لكل المراحل</option>{stages.map((stage) => <option value={stage.id} key={stage.id}>{stage.name}</option>)}</select></label>
          <label className="full-span">العنوان<input name="title" minLength={2} maxLength={200} required /></label>
          <label className="full-span">النص الأساسي<textarea name="main_text" rows={4} maxLength={30000} required /></label>
          <label>الشرح / التفسير<textarea name="explanation" rows={3} /></label>
          <label>التطبيق العملي<textarea name="practical_application" rows={3} /></label>
          <label>المصدر الموثق<input name="verified_source" maxLength={500} /></label>
          <label>درجة الحديث<input name="hadith_grade" maxLength={120} /></label>
          <label>نقاط الإتمام<input name="points_reward" type="number" min={0} max={1000} defaultValue={2} /></label>
          <div className="activity-submit"><button className="primary-button" disabled={busy}>حفظ وإرسال للمراجعة</button></div>
        </form>
      </section>}
      {!isReviewer && tab === "resources" && <section className="panel activity-panel">
        <div className="section-heading"><div><span className="eyebrow">مورد جديد</span><h2>إضافة مادة للمكتبة</h2></div></div>
        <form className="activity-form content-form" onSubmit={(event) => void createLibraryResource(event)}>
          <label>العنوان<input name="title" minLength={2} required /></label>
          <label>النوع<select name="resource_type">{resourceTypes.map((type) => <option value={type.value} key={type.value}>{type.label}</option>)}</select></label>
          <label>المجال<select name="domain_id" required>{domains.map((domain) => <option value={domain.id} key={domain.id}>{domain.name}</option>)}</select></label>
          <label>المرحلة<select name="stage_id"><option value="">عام لكل المراحل</option>{stages.map((stage) => <option value={stage.id} key={stage.id}>{stage.name}</option>)}</select></label>
          <label className="full-span">الوصف<textarea name="description" rows={3} /></label>
          <label>المؤلف<input name="author" maxLength={160} /></label>
          <label>رابط خارجي<input name="external_url" type="url" dir="ltr" placeholder="https://..." /></label>
          <label className="full-span">ملف PDF (اختياري، حتى 20 MB)<input name="file" type="file" accept="application/pdf,.pdf" /></label>
          <div className="activity-submit"><button className="primary-button" disabled={busy}>حفظ وإرسال للمراجعة</button></div>
        </form>
      </section>}
      <section className="panel content-list-panel">
        <div className="section-heading"><div><span className="eyebrow">{isReviewer ? "قائمة الانتظار" : "إدارة المحتوى"}</span><h2>{tab === "zad" ? "مواد زاد الطريق" : "موارد المكتبة"}</h2></div><span className="soft-pill">{tab === "zad" ? items.length : resources.length} مادة</span></div>
        <div className="content-list">
          {tab === "zad" ? items.map(itemView) : resources.map(resourceView)}
          {((tab === "zad" && !items.length) || (tab === "resources" && !resources.length)) && <div className="empty-state"><span>✧</span><p>{isReviewer ? "لا توجد مواد بانتظار المراجعة." : "لم تتم إضافة محتوى بعد."}</p></div>}
        </div>
      </section>
    </div>
  );
}
