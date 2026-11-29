import { useEffect, useMemo, useState } from "react";
import {
  loadMutunProgress,
  loadQuranProgress,
  saveMutunProgress,
  saveQuranProgress
} from "../phase2LearningApi";
import type {
  MasteryStatus,
  MutunProgressRecord,
  QuranProgressRecord,
  QuranTrackType,
  User
} from "../types";

interface Props {
  user: User;
  users: User[];
}

const tracks: Array<{ value: QuranTrackType; label: string }> = [
  { value: "new_hifz", label: "حفظ جديد" },
  { value: "near_revision", label: "مراجعة قريبة" },
  { value: "far_revision", label: "مراجعة بعيدة" }
];
const masteryOptions: Array<{ value: MasteryStatus; label: string }> = [
  { value: "in_progress", label: "قيد الإتقان" },
  { value: "needs_review", label: "يحتاج مراجعة" },
  { value: "mastered", label: "متقن" }
];
const managers = ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"];

function dateToday(): string {
  const now = new Date();
  return `${now.getFullYear()}-${String(now.getMonth() + 1).padStart(2, "0")}-${String(now.getDate()).padStart(2, "0")}`;
}

export default function QuranMutun({ user, users }: Props) {
  const [tab, setTab] = useState<"quran" | "mutun">("quran");
  const [selectedYouth, setSelectedYouth] = useState(user.role === "youth" ? user.id : "");
  const [quran, setQuran] = useState<QuranProgressRecord[]>([]);
  const [mutun, setMutun] = useState<MutunProgressRecord[]>([]);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const youth = useMemo(() => users.filter((item) => item.role === "youth" && item.status === "active"), [users]);
  const canEdit = managers.includes(user.role);

  useEffect(() => {
    if (user.role === "youth") setSelectedYouth(user.id);
    else if (!selectedYouth && youth[0]) setSelectedYouth(youth[0].id);
  }, [selectedYouth, user.id, user.role, youth]);

  useEffect(() => {
    if (!selectedYouth) return;
    let active = true;
    void Promise.all([loadQuranProgress(selectedYouth), loadMutunProgress(selectedYouth)]).then(([quranRows, mutunRows]) => {
      if (!active) return;
      setQuran(quranRows);
      setMutun(mutunRows);
      setError("");
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل سجل التقدم");
    });
    return () => { active = false; };
  }, [selectedYouth]);

  async function submitQuran(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedYouth) return;
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const draft: Omit<QuranProgressRecord, "educator_id" | "status" | "sync_version" | "cache_owner_id"> = {
      id: crypto.randomUUID(),
      youth_id: selectedYouth,
      record_date: String(form.get("record_date")),
      surah_name: String(form.get("surah_name")).trim(),
      from_ayah: Number(form.get("from_ayah")),
      to_ayah: Number(form.get("to_ayah")),
      juz_number: form.get("juz_number") ? Number(form.get("juz_number")) : null,
      track_type: String(form.get("track_type")) as QuranTrackType,
      tajweed_score: form.get("tajweed_score") ? Number(form.get("tajweed_score")) : null,
      mastery_status: String(form.get("mastery_status")) as MasteryStatus,
      notes: String(form.get("notes") || "").trim() || null
    };
    try {
      const saved = await saveQuranProgress(draft);
      setQuran((current) => [saved, ...current.filter((record) => record.id !== saved.id)]);
      setNotice(navigator.onLine ? "تم حفظ تقدم القرآن." : "حُفظ محليًا وسيُزامن عند عودة الاتصال.");
      formElement.reset();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ تقدم القرآن");
    }
  }

  async function submitMutun(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!selectedYouth) return;
    const formElement = event.currentTarget;
    const form = new FormData(formElement);
    const draft: Omit<MutunProgressRecord, "educator_id" | "status" | "sync_version" | "cache_owner_id"> = {
      id: crypto.randomUUID(),
      youth_id: selectedYouth,
      record_date: String(form.get("record_date")),
      matn_name: String(form.get("matn_name")).trim(),
      chapter_title: String(form.get("chapter_title") || "").trim() || null,
      from_line: form.get("from_line") ? Number(form.get("from_line")) : null,
      to_line: form.get("to_line") ? Number(form.get("to_line")) : null,
      memorized: form.get("memorized") === "on",
      understood: form.get("understood") === "on",
      recitation_passed: form.get("recitation_passed") === "on",
      notes: String(form.get("notes") || "").trim() || null
    };
    try {
      const saved = await saveMutunProgress(draft);
      setMutun((current) => [saved, ...current.filter((record) => record.id !== saved.id)]);
      setNotice(navigator.onLine ? "تم حفظ تقدم المتن." : "حُفظ محليًا وسيُزامن عند عودة الاتصال.");
      formElement.reset();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ تقدم المتن");
    }
  }

  const selectedYouthName = youth.find((item) => item.id === selectedYouth)?.full_name ?? user.full_name;
  return (
    <div className="page-content learning-page">
      <section className="page-intro"><div><span className="eyebrow">حفظٌ وفهمٌ ومراجعة</span><h2>القرآن الكريم والمتون</h2><p>سجل التقدم ومواطن المراجعة للشاب والمربي.</p></div>
        {user.role !== "youth" && <label className="learning-youth-select">الشاب<select value={selectedYouth} onChange={(event) => setSelectedYouth(event.target.value)}>{youth.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}</select></label>}
      </section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className={`alert ${navigator.onLine ? "success-alert" : "offline-alert"}`} role="status">{notice}</div>}
      <div className="learning-tabs" role="tablist">
        <button type="button" className={tab === "quran" ? "selected" : ""} onClick={() => setTab("quran")}>القرآن الكريم</button>
        <button type="button" className={tab === "mutun" ? "selected" : ""} onClick={() => setTab("mutun")}>المتون العلمية</button>
      </div>
      {tab === "quran" ? <>
        <section className="learning-summary-grid">
          <article className="panel learning-summary"><span>سجلات القرآن</span><strong>{quran.length}</strong><small>{selectedYouthName}</small></article>
          <article className="panel learning-summary"><span>حفظ جديد</span><strong>{quran.filter((record) => record.track_type === "new_hifz").length}</strong><small>مقاطع جديدة مسجلة</small></article>
          <article className="panel learning-summary"><span>مواطن للمراجعة</span><strong>{quran.filter((record) => record.track_type !== "new_hifz" || record.mastery_status === "needs_review").length}</strong><small>مراجعة قريبة أو بعيدة</small></article>
        </section>
        {canEdit && <section className="panel learning-panel">
          <div className="section-heading"><div><span className="eyebrow">إضافة متابعة</span><h2>تسجيل الحفظ والمراجعة</h2></div></div>
          <form className="learning-form" onSubmit={(event) => void submitQuran(event)}>
            <label>التاريخ<input name="record_date" type="date" defaultValue={dateToday()} required /></label>
            <label>السورة<input name="surah_name" placeholder="مثال: سورة البقرة" required /></label>
            <label>من آية<input name="from_ayah" type="number" min="1" required /></label>
            <label>إلى آية<input name="to_ayah" type="number" min="1" required /></label>
            <label>الجزء<input name="juz_number" type="number" min="1" max="30" /></label>
            <label>المسار<select name="track_type">{tracks.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
            <label>التجويد (من ١٠)<input name="tajweed_score" type="number" min="0" max="10" step="0.5" /></label>
            <label>الإتقان<select name="mastery_status">{masteryOptions.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}</select></label>
            <label className="learning-wide">ملاحظة المحفّظ<input name="notes" maxLength={2000} placeholder="موضع يحتاج إلى تثبيت..." /></label>
            <button className="primary-button">حفظ التقدم</button>
          </form>
        </section>}
        <section className="learning-history">
          {quran.map((record) => <article className="panel learning-record" key={record.id}>
            <div className="learning-record-head"><strong>{record.surah_name} · الآيات {record.from_ayah}–{record.to_ayah}</strong><span>{record.record_date}</span></div>
            <div className="learning-record-tags"><span>{tracks.find((item) => item.value === record.track_type)?.label}</span><span>{masteryOptions.find((item) => item.value === record.mastery_status)?.label}</span>{record.tajweed_score !== null && <span>التجويد {record.tajweed_score}/١٠</span>}</div>
            {record.notes && <p>{record.notes}</p>}
          </article>)}
          {!quran.length && <div className="panel empty-state"><span>۞</span><p>لم تسجل متابعة قرآنية لهذا الشاب بعد.</p></div>}
        </section>
      </> : <>
        <section className="learning-summary-grid">
          <article className="panel learning-summary"><span>المتون المتابعة</span><strong>{new Set(mutun.map((record) => record.matn_name)).size}</strong><small>{selectedYouthName}</small></article>
          <article className="panel learning-summary"><span>تم الحفظ</span><strong>{mutun.filter((record) => record.memorized).length}</strong><small>مقاطع وأبيات محفوظة</small></article>
          <article className="panel learning-summary"><span>اجتاز التسميع</span><strong>{mutun.filter((record) => record.recitation_passed).length}</strong><small>مقاطع مجازة في التسميع</small></article>
        </section>
        {canEdit && <section className="panel learning-panel">
          <div className="section-heading"><div><span className="eyebrow">متابعة المتون</span><h2>تسجيل باب أو مقطع</h2></div></div>
          <form className="learning-form" onSubmit={(event) => void submitMutun(event)}>
            <label>التاريخ<input name="record_date" type="date" defaultValue={dateToday()} required /></label>
            <label>اسم المتن<input name="matn_name" placeholder="تحفة الأطفال، الأربعون النووية..." required /></label>
            <label>الباب<input name="chapter_title" placeholder="عنوان الباب" /></label>
            <label>من بيت<input name="from_line" type="number" min="1" /></label>
            <label>إلى بيت<input name="to_line" type="number" min="1" /></label>
            <label className="learning-check"><input name="memorized" type="checkbox" />تم الحفظ</label>
            <label className="learning-check"><input name="understood" type="checkbox" />تم الفهم</label>
            <label className="learning-check"><input name="recitation_passed" type="checkbox" />اجتاز التسميع</label>
            <label className="learning-wide">ملاحظات<input name="notes" maxLength={2000} /></label>
            <button className="primary-button">حفظ متابعة المتن</button>
          </form>
        </section>}
        <section className="learning-history">
          {mutun.map((record) => <article className="panel learning-record" key={record.id}>
            <div className="learning-record-head"><strong>{record.matn_name}{record.chapter_title ? ` · ${record.chapter_title}` : ""}</strong><span>{record.record_date}</span></div>
            <div className="learning-record-tags">{record.from_line && <span>الأبيات {record.from_line}–{record.to_line}</span>}<span>{record.memorized ? "✓ محفوظ" : "لم يحفظ بعد"}</span><span>{record.understood ? "✓ مفهوم" : "يحتاج شرحًا"}</span><span>{record.recitation_passed ? "✓ اجتاز التسميع" : "لم يجتز التسميع"}</span></div>
            {record.notes && <p>{record.notes}</p>}
          </article>)}
          {!mutun.length && <div className="panel empty-state"><span>✦</span><p>لا توجد متابعة للمتون بعد.</p></div>}
        </section>
      </>}
    </div>
  );
}
