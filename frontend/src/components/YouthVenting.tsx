import React from 'react';
import { useCallback, useEffect, useState } from "react";
import {
  Archive, LockKeyhole, MessageCircleHeart, RefreshCw, Send, ShieldCheck, WifiOff
} from "lucide-react";
import type { User, YouthVentingCategory, YouthVentingQuestion, YouthVentingStatus } from "../types";
import {
  archiveVentingQuestion, listVentingQuestions, replyToVentingQuestion,
  submitVentingQuestion
} from "../ventingApi";

interface Props {
  user: User;
}

const categories: Array<{ value: YouthVentingCategory; label: string }> = [
  { value: "feelings", label: "فضفضة ومشاعر" },
  { value: "religious", label: "سؤال شرعي أو ديني" },
  { value: "life_advice", label: "استشارة حياتية" },
  { value: "study_stress", label: "ضغوط دراسية" },
  { value: "general", label: "موضوع عام" },
];

const categoryLabels = Object.fromEntries(categories.map(({ value, label }) => [value, label])) as Record<YouthVentingCategory, string>;
const statusLabels: Record<YouthVentingStatus | "all", string> = {
  all: "كل الحالات",
  pending: "بانتظار الرد",
  answered: "تم الرد",
  archived: "مؤرشف",
};

const managerRoles: User["role"][] = [
  "super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator",
];

export default function YouthVenting({ user }: Props) {
  const isManager = managerRoles.includes(user.role);
  const [questions, setQuestions] = useState<YouthVentingQuestion[]>([]);
  const [category, setCategory] = useState<YouthVentingCategory>("feelings");
  const [filterCategory, setFilterCategory] = useState<YouthVentingCategory | "all">("all");
  const [filterStatus, setFilterStatus] = useState<YouthVentingStatus | "all">(isManager ? "pending" : "all");
  const [message, setMessage] = useState("");
  const [anonymous, setAnonymous] = useState(false);
  const [replyDrafts, setReplyDrafts] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(false);
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    setLoading(true);
    setError("");
    try {
      const records = await listVentingQuestions(user, { status: filterStatus, category: filterCategory });
      setQuestions(records);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحميل الرسائل");
    } finally {
      setLoading(false);
    }
  }, [filterCategory, filterStatus, user]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    setBusyId("submit");
    try {
      const saved = await submitVentingQuestion(user, { category, message, is_anonymous: anonymous });
      setQuestions((current) => [saved, ...current.filter((item) => item.id !== saved.id)]);
      setMessage("");
      setNotice(saved.id === saved.client_sync_id
        ? "حُفظت رسالتك على هذا الجهاز، وستُرسل تلقائيًا عند عودة الاتصال."
        : "وصلت رسالتك للمربي، وستبقى خاصة بينكما.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر إرسال الرسالة");
    } finally {
      setBusyId("");
    }
  }

  async function sendReply(event: React.FormEvent<HTMLFormElement>, question: YouthVentingQuestion) {
    event.preventDefault();
    setBusyId(question.id);
    setError("");
    setNotice("");
    try {
      const updated = await replyToVentingQuestion(user, question, replyDrafts[question.id] ?? "");
      setQuestions((current) => current.map((item) => item.id === updated.id ? updated : item));
      setReplyDrafts((current) => ({ ...current, [question.id]: "" }));
      setNotice(navigator.onLine ? "تم حفظ الرد." : "حُفظ الرد على هذا الجهاز وسيُزامن عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ الرد");
    } finally {
      setBusyId("");
    }
  }

  async function archive(question: YouthVentingQuestion) {
    setBusyId(question.id);
    setError("");
    try {
      const updated = await archiveVentingQuestion(user, question);
      setQuestions((current) => current.map((item) => item.id === updated.id ? updated : item));
      setNotice(navigator.onLine ? "تمت أرشفة الرسالة." : "حُفظت الأرشفة محليًا وستُزامن عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذرت أرشفة الرسالة");
    } finally {
      setBusyId("");
    }
  }

  return (
    <div className="page-content venting-page" dir="rtl">
      <header className="page-intro">
        <div>
          <span className="eyebrow">مساحة آمنة وخاصة</span>
          <h2>ركن الفضفضة وأسئلة الشباب</h2>
          <p>{isManager ? "صندوق وارد خاص برسائل الشباب ضمن نطاق مجموعاتك." : "اكتب ما يشغلك براحة؛ رسالتك لا تظهر لبقية الشباب أو أولياء الأمور."}</p>
        </div>
        <button className="secondary-button venting-refresh" type="button" onClick={() => void refresh()} disabled={loading}>
          <RefreshCw size={15} /> تحديث
        </button>
      </header>

      <div className="venting-privacy-note">
        {navigator.onLine ? <ShieldCheck size={18} /> : <WifiOff size={18} />}
        <span>{navigator.onLine
          ? "تُحفظ الرسائل بسرية، وتُزامن تلقائيًا عند توفر الاتصال."
          : "أنت غير متصل الآن؛ يمكن استخدام الركن، وستُزامن التغييرات لاحقًا."}</span>
      </div>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className="alert venting-success" role="status">{notice}</div>}

      {!isManager && (
        <section className="panel venting-compose">
          <div className="venting-section-title">
            <span className="venting-title-icon"><MessageCircleHeart size={19} /></span>
            <div><h3>مساحتك للحديث</h3><p>اختر التصنيف واكتب رسالتك كما تحب.</p></div>
          </div>
          <form onSubmit={(event) => void submit(event)}>
            <label className="venting-field">تصنيف الرسالة
              <select value={category} onChange={(event) => setCategory(event.target.value as YouthVentingCategory)}>
                {categories.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
              </select>
            </label>
            <label className="venting-field">رسالتك
              <textarea value={message} onChange={(event) => setMessage(event.target.value)} minLength={3} maxLength={4000} rows={5} placeholder="اكتب ما تريد مشاركته أو السؤال عنه..." required />
              <small>{message.length.toLocaleString("ar")} / ٤٠٠٠</small>
            </label>
            <label className="venting-anonymous">
              <input type="checkbox" checked={anonymous} onChange={(event) => setAnonymous(event.target.checked)} />
              <span className="venting-toggle" aria-hidden="true" />
              <span><strong>إرسال بهوية مجهولة للمربي</strong><small>لن يظهر اسمك للمربي، وسيظل الرد محفوظًا في سجلك الخاص.</small></span>
              <LockKeyhole size={17} />
            </label>
            <button className="primary-button venting-submit" type="submit" disabled={busyId === "submit" || message.trim().length < 3 || !user.unit_id}>
              <Send size={15} />{busyId === "submit" ? "جارٍ الإرسال..." : "إرسال للمربي"}
            </button>
            {!user.unit_id && <p className="venting-helper">يلزم إسناد حسابك إلى مجموعة من المربي قبل إرسال رسالة.</p>}
          </form>
        </section>
      )}

      <section className="panel venting-inbox">
        <div className="venting-inbox-heading">
          <div className="venting-section-title">
            <span className="venting-title-icon"><MessageCircleHeart size={19} /></span>
            <div><h3>{isManager ? "رسائل الشباب" : "سجل رسائلي"}</h3><p>{isManager ? "لا يطّلع على هذه الرسائل إلا المربون والمشرفون المخولون." : "سجل خاص بك للرسائل والردود."}</p></div>
          </div>
          <div className="venting-filters">
            <label><span>الحالة</span><select value={filterStatus} onChange={(event) => setFilterStatus(event.target.value as YouthVentingStatus | "all")}>
              {(isManager ? ["pending", "answered", "archived", "all"] : ["all", "pending", "answered", "archived"] as Array<YouthVentingStatus | "all">).map((value) => <option key={value} value={value}>{statusLabels[value as YouthVentingStatus | "all"]}</option>)}
            </select></label>
            <label><span>التصنيف</span><select value={filterCategory} onChange={(event) => setFilterCategory(event.target.value as YouthVentingCategory | "all")}>
              <option value="all">كل التصنيفات</option>{categories.map((item) => <option key={item.value} value={item.value}>{item.label}</option>)}
            </select></label>
          </div>
        </div>

        {loading && !questions.length ? <div className="empty-state"><p>جارٍ تحميل الرسائل...</p></div> : null}
        {!loading && !questions.length ? (
          <div className="empty-state"><span><MessageCircleHeart size={21} /></span><p>{isManager ? "لا توجد رسائل في هذا التصنيف أو الحالة." : "لا توجد رسائل بعد. نحن هنا لنستمع إليك."}</p></div>
        ) : (
          <div className="venting-list">
            {questions.map((question) => (
              <article className={`venting-question venting-status-${question.status}`} key={question.id}>
                <div className="venting-question-top">
                  <div className="venting-question-meta">
                    <span className="venting-category">{categoryLabels[question.category]}</span>
                    <span className={`venting-status-badge venting-badge-${question.status}`}>{statusLabels[question.status]}</span>
                    {isManager && <span className="venting-unit">{question.unit_name}</span>}
                  </div>
                  <time>{new Date(question.created_at).toLocaleDateString("ar", { day: "numeric", month: "long", year: "numeric" })}</time>
                </div>
                {isManager && <strong className="venting-sender">{question.sender_display_name}</strong>}
                <p className="venting-message">{question.message}</p>
                {question.reply && (
                  <div className="venting-reply">
                    <strong>رد المربي{question.replied_by_name ? ` · ${question.replied_by_name}` : ""}</strong>
                    <p>{question.reply}</p>
                    {question.replied_at && <time>{new Date(question.replied_at).toLocaleDateString("ar")}</time>}
                  </div>
                )}
                {isManager && question.status === "pending" && (
                  <form className="venting-reply-form" onSubmit={(event) => void sendReply(event, question)}>
                    <label htmlFor={`reply-${question.id}`}>رد تربوي دافئ</label>
                    <textarea id={`reply-${question.id}`} value={replyDrafts[question.id] ?? ""} onChange={(event) => setReplyDrafts((current) => ({ ...current, [question.id]: event.target.value }))} rows={3} minLength={2} maxLength={4000} placeholder="اكتب ردًا مباشرًا ومطمئنًا..." required />
                    <div className="venting-actions">
                      <button className="primary-button" type="submit" disabled={busyId === question.id || (replyDrafts[question.id] ?? "").trim().length < 2}><Send size={14} /> إرسال الرد</button>
                      <button className="secondary-button" type="button" onClick={() => void archive(question)} disabled={busyId === question.id}><Archive size={14} /> أرشفة</button>
                    </div>
                  </form>
                )}
                {isManager && question.status === "answered" && <button className="secondary-button venting-archive-button" type="button" onClick={() => void archive(question)} disabled={busyId === question.id}><Archive size={14} /> أرشفة</button>}
              </article>
            ))}
          </div>
        )}
      </section>
      <p className="venting-footnote"><ShieldCheck size={14} /> رسائلك خاصة؛ لا تُعرض على الشباب الآخرين أو حسابات أولياء الأمور.</p>
    </div>
  );
}
