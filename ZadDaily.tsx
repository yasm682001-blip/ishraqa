import { useMemo, useState } from "react";
import { openResourceFile, saveZadCompletion } from "../phase3Api";
import type { EducationalResource, ZadCompletion, ZadDailyItem } from "../types";

interface Props {
  items: ZadDailyItem[];
  completions: ZadCompletion[];
  resources: EducationalResource[];
  onRefresh: () => Promise<void>;
}

const labels: Record<ZadDailyItem["content_type"], string> = {
  ayah: "آية اليوم",
  hadith: "حديث اليوم",
  educational_benefit: "فائدة تربوية",
  reflection_question: "سؤال للتفكر",
  daily_challenge: "تحدي اليوم",
  reading_treasure: "من كنوز القراءة",
  story_stance: "شخصية وموقف",
};

function localDate(value: Date): string {
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${value.getFullYear()}-${month}-${day}`;
}

export default function ZadDaily({ items, completions, resources, onRefresh }: Props) {
  const [answers, setAnswers] = useState<Record<string, string>>({});
  const [sharing, setSharing] = useState<Record<string, boolean>>({});
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const today = localDate(new Date());
  const todayItems = useMemo(
    () => items.filter((item) => item.target_date === today && item.status !== "archived"),
    [items, today]
  );
  const previousItems = useMemo(
    () => items.filter((item) => item.target_date < today && item.status !== "archived")
      .sort((left, right) => right.target_date.localeCompare(left.target_date)),
    [items, today]
  );
  const completedToday = todayItems.filter((item) =>
    completions.some((completion) => completion.zad_item_id === item.id && completion.is_completed)
  ).length;
  const progress = todayItems.length ? Math.round(completedToday * 100 / todayItems.length) : 0;
  const completionFor = (itemId: string) => completions.find((entry) => entry.zad_item_id === itemId);

  async function save(item: ZadDailyItem, updates: Partial<ZadCompletion>) {
    const previous = completionFor(item.id);
    setBusy(item.id);
    setError("");
    try {
      await saveZadCompletion(item, {
        reflection_answer: updates.reflection_answer ?? previous?.reflection_answer ?? null,
        share_with_educator: updates.share_with_educator ?? previous?.share_with_educator ?? false,
        challenge_note: updates.challenge_note ?? previous?.challenge_note ?? null,
        is_favorite: updates.is_favorite ?? previous?.is_favorite ?? false,
        is_completed: updates.is_completed ?? previous?.is_completed ?? false,
      });
      await onRefresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ تقدمك");
    } finally {
      setBusy(null);
    }
  }

  function card(item: ZadDailyItem, history = false) {
    const completion = completionFor(item.id);
    return (
      <article className={`panel zad-card ${history ? "zad-history-card" : ""}`} key={item.id}>
        <div className="zad-card-heading">
          <div><span className="eyebrow">{labels[item.content_type]}</span><h3>{item.title}</h3></div>
          <button
            className={`favorite-button ${completion?.is_favorite ? "is-favorite" : ""}`}
            aria-label={completion?.is_favorite ? "إزالة من المفضلة" : "إضافة إلى المفضلة"}
            title={completion?.is_favorite ? "إزالة من المفضلة" : "إضافة إلى المفضلة"}
            disabled={busy === item.id}
            onClick={() => void save(item, { is_favorite: !completion?.is_favorite })}
          >{completion?.is_favorite ? "★" : "☆"}</button>
        </div>
        <p className="zad-main-text">{item.main_text}</p>
        {item.explanation && <div className="zad-detail"><strong>إضاءة</strong><p>{item.explanation}</p></div>}
        {item.practical_application && <div className="zad-detail practical-detail"><strong>تطبيق عملي</strong><p>{item.practical_application}</p></div>}
        {item.verified_source && <small className="zad-source">المصدر: {item.verified_source}{item.hadith_grade ? ` · ${item.hadith_grade}` : ""}</small>}
        {item.content_type === "reflection_question" && (
          <div className="zad-answer">
            <label>تأملك في السؤال<textarea value={answers[item.id] ?? completion?.reflection_answer ?? ""} onChange={(event) => setAnswers((current) => ({ ...current, [item.id]: event.target.value }))} rows={3} /></label>
            <label className="share-checkbox"><input type="checkbox" checked={sharing[item.id] ?? completion?.share_with_educator ?? false} onChange={(event) => setSharing((current) => ({ ...current, [item.id]: event.target.checked }))} /> أشارك إجابتي مع المربي</label>
          </div>
        )}
        {item.content_type === "daily_challenge" && (
          <label className="zad-answer">ملاحظتك عن التحدي<textarea value={answers[item.id] ?? completion?.challenge_note ?? ""} onChange={(event) => setAnswers((current) => ({ ...current, [item.id]: event.target.value }))} rows={2} /></label>
        )}
        <div className="zad-card-footer">
          <span>{item.points_reward > 0 ? `+${item.points_reward} نقطة عند الإتمام` : history ? new Date(item.target_date).toLocaleDateString("ar") : "خطوة صغيرة تصنع أثرًا"}</span>
          {completion?.is_completed
            ? <span className="completed-pill">✓ أُنجزت</span>
            : <button className="primary-button" disabled={busy === item.id} onClick={() => void save(item, {
              is_completed: true,
              ...(item.content_type === "reflection_question" ? {
                reflection_answer: answers[item.id] ?? "",
                share_with_educator: sharing[item.id] ?? false,
              } : {}),
              ...(item.content_type === "daily_challenge" ? { challenge_note: answers[item.id] ?? "" } : {}),
            })}>{busy === item.id ? "جارٍ الحفظ..." : "أنجزت هذه الخطوة"}</button>}
        </div>
      </article>
    );
  }

  return (
    <div className="page-content zad-page">
      <section className="zad-hero">
        <span className="eyebrow">نموٌّ متدرج، وأثرٌ يبقى</span>
        <h2>يومي في إشراقة — زاد الطريق</h2>
        <p>وقفة يومية قصيرة تغذي الإيمان، وتوقظ الفكر، وتقربك من هدفك.</p>
        <div className="zad-progress"><div><strong>إنجاز اليوم</strong><span>{completedToday} من {todayItems.length} مواد</span></div><div className="progress-track"><i style={{ width: `${progress}%` }} /></div><b>{progress}٪</b></div>
      </section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      <div className="section-heading zad-section-heading"><div><span className="eyebrow">رسائل اليوم</span><h2>زادك لهذا اليوم</h2></div><span className="soft-pill">{today}</span></div>
      {todayItems.length
        ? <section className="zad-grid">{todayItems.map((item) => card(item))}</section>
        : <div className="panel empty-state"><span>✦</span><p>لم تُنشر مواد لهذا اليوم بعد. عد إلينا قريبًا.</p></div>}
      <section className="panel zad-library-panel">
        <div className="section-heading"><div><span className="eyebrow">مكتبة إشراقة</span><h2>المكتبة التربوية</h2></div><span className="soft-pill">{resources.length} مورد</span></div>
        {resources.length ? <div className="resource-grid">{resources.map((resource) => (
          <article className="resource-card" key={resource.id}>
            <span className="activity-icon">{resource.resource_type === "pdf" ? "▤" : resource.resource_type === "video" ? "▶" : "✧"}</span>
            <div><strong>{resource.title}</strong><p>{resource.description}</p><small>{resource.author ?? "مكتبة إشراقة"}</small></div>
            {resource.file_url && <button className="secondary-button" onClick={() => void openResourceFile(resource.file_url!).catch((cause: unknown) => setError(cause instanceof Error ? cause.message : "تعذر فتح الملف"))}>فتح PDF</button>}
            {resource.external_url && <a className="secondary-button" href={resource.external_url} target="_blank" rel="noreferrer">فتح المورد</a>}
          </article>
        ))}</div> : <div className="empty-state"><p>ستظهر هنا المواد المعتمدة للمكتبة.</p></div>}
      </section>
      <section className="zad-history">
        <div className="section-heading"><div><span className="eyebrow">مسيرتك اليومية</span><h2>الأيام السابقة</h2></div></div>
        {previousItems.length ? <div className="zad-grid">{previousItems.map((item) => card(item, true))}</div> : <div className="panel empty-state"><span>◷</span><p>ستجد سجل زادك هنا بعد إنجاز أول مادة.</p></div>}
      </section>
    </div>
  );
}
