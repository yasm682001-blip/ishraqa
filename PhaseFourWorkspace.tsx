import { useEffect, useMemo, useState } from "react";
import {
  askShariaQuestion,
  loadPhaseFourWorkspace,
  requestReward,
  resolveSupportRequest,
  reviewReward,
  reviewShariaQuestion,
  sendBrotherhoodCard,
  type PhaseFourWorkspace,
} from "../phase4WorkspaceApi";
import type {
  BrotherhoodInteraction,
  BrotherhoodInteractionType,
  ShariaQuestion,
  User,
} from "../types";

type WorkspacePage = "brotherhood" | "rewards" | "sharia-qa";

const emptyWorkspace: PhaseFourWorkspace = {
  companions: [],
  interactions: [],
  rewards: [],
  redemptions: [],
  questions: [],
  gamification: { user_id: "", total_points: 0, track_points: {}, badges: [] },
};

const interactionLabels: Record<BrotherhoodInteractionType, string> = {
  dua: "دعاء بظهر الغيب",
  check_in: "تفقد واطمئنان",
  congrats: "تهنئة بإنجاز",
  support_request: "طلب مساندة",
};

const templates: Record<BrotherhoodInteractionType, string> = {
  dua: "أسأل الله أن يشرح صدرك وييسر أمرك، وأذكرك بدعائي.",
  check_in: "أطمئن عليك، كيف حالك؟ إن احتجت شيئًا فأنا قريب.",
  congrats: "مبارك إنجازك، أسأل الله أن ينفع بك ويزيدك توفيقًا.",
  support_request: "أمر بظرف صعب وأحتاج إلى من يسمعني ويقف بجانبي، دون الحاجة إلى تفاصيل خاصة.",
};

const pointTracks = [
  ["worship_mosque", "العبادات والمسجد"],
  ["quran_sciences", "القرآن والمتون والعلوم الشرعية"],
  ["academic_admin", "التفوق الدراسي والمسؤولية"],
  ["brotherhood_compass", "الأخوة وبوصلة المصلحين"],
  ["general", "رصيد عام"],
] as const;

const statusLabels = {
  pending: "بانتظار اعتماد المربي",
  approved: "تم الاعتماد",
  rejected: "لم يُعتمد",
} as const;

interface Props {
  page: WorkspacePage;
  user: User;
  users: User[];
  domains: Array<{ id: string; name: string }>;
  stages: Array<{ id: string; name: string }>;
}

export default function PhaseFourWorkspace({ page, user, users, domains, stages }: Props) {
  const firstYouth = users.find((person) => person.role === "youth")?.id ?? "";
  const [targetId, setTargetId] = useState(user.role === "youth" ? user.id : firstYouth);
  const [workspace, setWorkspace] = useState<PhaseFourWorkspace>(emptyWorkspace);
  const [interactionType, setInteractionType] = useState<BrotherhoodInteractionType>("dua");
  const [receiverId, setReceiverId] = useState("");
  const [message, setMessage] = useState(templates.dua);
  const [questionText, setQuestionText] = useState("");
  const [questionDomain, setQuestionDomain] = useState("");
  const [questionStage, setQuestionStage] = useState("");
  const [requestNotes, setRequestNotes] = useState<Record<string, string>>({});
  const [answerDrafts, setAnswerDrafts] = useState<Record<string, string>>({});
  const [reviewNotes, setReviewNotes] = useState<Record<string, string>>({});
  const [busy, setBusy] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reloadKey, setReloadKey] = useState(0);

  const canModerate = [
    "super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator",
  ].includes(user.role);
  const canReviewQuestions = user.role === "sharia_reviewer" || user.role === "super_admin";
  const myRedemptions = workspace.redemptions.filter((item) => item.user_id === user.id);
  const pendingQuestions = workspace.questions.filter((item) => item.review_status === "pending_review");
  const ownedQuestions = workspace.questions.filter((item) => item.submitted_by === user.id);
  const sortedInteractions = useMemo(
    () => [...workspace.interactions].sort((a, b) => b.created_at.localeCompare(a.created_at)),
    [workspace.interactions],
  );

  useEffect(() => {
    if (user.role === "youth") setTargetId(user.id);
    else if (!targetId && firstYouth) setTargetId(firstYouth);
  }, [firstYouth, targetId, user.id, user.role]);

  useEffect(() => {
    let active = true;
    setError("");
    void loadPhaseFourWorkspace(user, targetId || undefined)
      .then((data) => { if (active) setWorkspace(data); })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل بيانات المرحلة الرابعة");
      });
    return () => { active = false; };
  }, [reloadKey, targetId, user]);

  async function perform(key: string, action: () => Promise<unknown>, success: string) {
    setBusy(key);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(navigator.onLine ? success : `${success} — حُفظ على الجهاز وسيُزامَن عند عودة الاتصال`);
      setReloadKey((value) => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ التغيير");
    } finally {
      setBusy("");
    }
  }

  function submitBrotherhood(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void perform("brotherhood", () => sendBrotherhoodCard(receiverId, interactionType, message.trim()), "تم إرسال بطاقة الود");
  }

  function submitQuestion(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    void perform("question", () => askShariaQuestion(
      questionText.trim(),
      questionDomain || null,
      questionStage || null,
    ), "تم حفظ السؤال لإحالته إلى المراجع الشرعي");
    setQuestionText("");
  }

  function brotherhoodPage() {
    const companions = workspace.companions;
    return (
      <>
        <section className="panel phase4-panel">
          <div className="section-heading"><div><span className="eyebrow">رفقاء المجموعة</span><h2>صحبة تشجع على الخير</h2></div><span className="soft-pill">{companions.length} رفيقًا</span></div>
          {companions.length ? <div className="phase4-companion-grid">{companions.map((companion) => (
            <article key={companion.id}><span className="mini-avatar">{companion.full_name.slice(0, 1)}</span><div><strong>{companion.full_name}</strong><small>{companion.role === "educator" ? "مربي المجموعة" : "رفيق في المجموعة"}</small></div></article>
          ))}</div> : <p className="phase3-empty">لا يوجد رفقاء متاحون في مجموعتك.</p>}
        </section>
        <section className="panel phase4-panel">
          <div className="section-heading"><div><span className="eyebrow">رسائل قصيرة بضوابط هادئة</span><h2>بطاقة ود أو طلب مساندة</h2></div></div>
          <form className="phase3-form" onSubmit={submitBrotherhood}>
            <label>نوع البطاقة<select value={interactionType} onChange={(event) => {
              const next = event.target.value as BrotherhoodInteractionType;
              setInteractionType(next);
              setMessage(templates[next]);
            }}>{Object.entries(interactionLabels).map(([key, label]) => <option value={key} key={key}>{label}</option>)}</select></label>
            <label>إلى الرفيق أو المربي<select value={receiverId} onChange={(event) => setReceiverId(event.target.value)} required>
              <option value="">اختر مستلمًا</option>{companions.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}
            </select></label>
            <label className="phase3-wide">{interactionType === "support_request" ? "رسالة مساندة مختصرة" : "نص البطاقة"}
              <textarea value={message} onChange={(event) => setMessage(event.target.value)} maxLength={1000} rows={3} required />
            </label>
            {interactionType === "support_request" && <small className="phase3-hint phase3-wide">لا تشارك تفاصيل حساسة؛ يكفي طلب الاستماع أو المساندة، وسيصل تنبيه لطيف للمربي أو الرفيق.</small>}
            <button className="primary-button" disabled={busy !== "" || !receiverId}>إرسال البطاقة</button>
          </form>
        </section>
        <section className="panel phase4-panel">
          <div className="section-heading"><div><span className="eyebrow">الود المتبادل</span><h2>سجل الأخوة والتفقد</h2></div><span className="soft-pill">{sortedInteractions.length} بطاقة</span></div>
          {sortedInteractions.length ? <div className="phase3-record-list">{sortedInteractions.map((item) => interactionCard(item, user, companions, busy, perform))}</div>
            : <p className="phase3-empty">ابدأ بدعوة أو تفقد أخوي؛ سيظهر السجل هنا.</p>}
        </section>
      </>
    );
  }

  function interactionCard(
    item: BrotherhoodInteraction,
    currentUser: User,
    companions: PhaseFourWorkspace["companions"],
    currentBusy: string,
    run: typeof perform,
  ) {
    const counterpartId = item.sender_id === currentUser.id ? item.receiver_id : item.sender_id;
    const counterpart = companions.find((entry) => entry.id === counterpartId)?.full_name ?? "عضو المجموعة";
    const canResolve = item.interaction_type === "support_request"
      && !item.is_resolved
      && (item.receiver_id === currentUser.id || canModerate);
    return (
      <article className="phase3-record" key={item.id}>
        <div><strong>{interactionLabels[item.interaction_type]} · {counterpart}</strong><p>{item.message}</p><small>{new Date(item.created_at).toLocaleString("ar")}</small></div>
        {item.interaction_type === "support_request" && <span className={`soft-pill ${item.is_resolved ? "phase4-resolved" : ""}`}>{item.is_resolved ? "تمت المساندة" : "بانتظار المساندة"}</span>}
        {canResolve && <button className="secondary-button" disabled={currentBusy !== ""} onClick={() => void run(
          `support-${item.id}`,
          () => resolveSupportRequest(item),
          "تم توثيق أثر المساندة في بوصلة المصلحين",
        )}>تمت المساندة</button>}
      </article>
    );
  }

  function rewardsPage() {
    const total = workspace.gamification.total_points;
    const reserved = myRedemptions.filter((item) => item.status === "pending").reduce((sum, item) => sum + item.point_cost, 0);
    const availablePoints = total - reserved;
    return (
      <>
        <section className="phase4-reward-summary">
          <div className="phase4-total-points"><span className="eyebrow">رصيدك المتاح</span><strong>{availablePoints.toLocaleString("ar")}</strong><small>نقطة بعد احتساب الطلبات المعلقة</small></div>
          <div className="phase4-track-grid">{pointTracks.map(([track, label]) => <article key={track}><strong>{workspace.gamification.track_points[track] ?? 0}</strong><span>{label}</span></article>)}</div>
        </section>
        <section className="panel phase4-panel">
          <div className="section-heading"><div><span className="eyebrow">تحفيز متوازن</span><h2>الأوسمة ومساراتها</h2></div></div>
          {workspace.gamification.badges.length ? <div className="phase4-badge-grid">{workspace.gamification.badges.map((badge) => (
            <article className={badge.earned ? "phase4-badge earned" : "phase4-badge"} key={badge.id}>
              <span>{badge.icon ?? "✦"}</span><div><strong>{badge.name}</strong><p>{badge.description}</p><small>{badge.track_points} / {badge.threshold_points} نقطة · {badge.earned ? "مكتسب" : "متاح عند استكمال الشرط"}</small></div>
            </article>
          ))}</div> : <p className="phase3-empty">ستظهر الأوسمة عند توفر رصيد نقاطك.</p>}
        </section>
        <section className="panel phase4-panel">
          <div className="section-heading"><div><span className="eyebrow">متجر إشراقة</span><h2>مكافآت تربوية ومعنوية</h2></div></div>
          {workspace.rewards.length ? <div className="phase4-reward-grid">{workspace.rewards.map((reward) => {
            const existing = myRedemptions.find((entry) => entry.reward_id === reward.id && entry.status === "pending");
            const unavailable = reward.stock_remaining === 0;
            return <article key={reward.id}>
              <span className="soft-pill">{reward.category}</span><h3>{reward.title}</h3><p>{reward.description}</p>
              <div><strong>{reward.point_cost.toLocaleString("ar")} نقطة</strong><small>{reward.stock_remaining === null ? "متاح" : `المتاح ${reward.stock_remaining}`}</small></div>
              {user.role === "youth" && <button className="primary-button" disabled={busy !== "" || unavailable || availablePoints < reward.point_cost || !!existing}
                onClick={() => void perform(`reward-${reward.id}`, () => requestReward(reward, requestNotes[reward.id] ?? ""), "أُرسل طلب الاستبدال للمربي")}>
                {existing ? "طلبك قيد المراجعة" : unavailable ? "نفدت المكافأة" : availablePoints < reward.point_cost ? "النقاط غير كافية" : "طلب الاستبدال"}
              </button>}
              {user.role === "youth" && <input aria-label={`ملاحظة طلب ${reward.title}`} placeholder="ملاحظة اختيارية" value={requestNotes[reward.id] ?? ""} onChange={(event) => setRequestNotes({ ...requestNotes, [reward.id]: event.target.value })} />}
            </article>;
          })}</div> : <p className="phase3-empty">لا توجد مكافآت متاحة حاليًا.</p>}
        </section>
        <section className="panel phase4-panel">
          <div className="section-heading"><div><span className="eyebrow">طلبات الاستبدال</span><h2>{canModerate ? "طلبات المجموعة" : "طلباتي"}</h2></div></div>
          {workspace.redemptions.length ? <div className="phase3-record-list">{workspace.redemptions.map((redemption) => (
            <article className="phase3-record" key={redemption.id}>
              <div><strong>{redemption.reward_title} · {redemption.point_cost} نقطة</strong><p>{users.find((person) => person.id === redemption.user_id)?.full_name ?? "شاب"}{redemption.request_note ? ` — ${redemption.request_note}` : ""}</p><small>{statusLabels[redemption.status]}</small></div>
              {canModerate && redemption.status === "pending" && <div className="phase4-review-actions">
                <button className="secondary-button" disabled={busy !== ""} onClick={() => void perform(`redemption-${redemption.id}`, () => reviewReward(redemption, "approved", ""), "تم اعتماد المكافأة")}>اعتماد</button>
                <button className="phase4-reject-button" disabled={busy !== ""} onClick={() => void perform(`redemption-${redemption.id}`, () => reviewReward(redemption, "rejected", "لم تتم الموافقة على هذا الطلب."), "تم تحديث الطلب")}>رفض</button>
              </div>}
            </article>
          ))}</div> : <p className="phase3-empty">لا توجد طلبات استبدال.</p>}
        </section>
      </>
    );
  }

  function shariaPage() {
    const visibleQuestions = canReviewQuestions ? workspace.questions : ownedQuestions.concat(
      workspace.questions.filter((item) => item.review_status === "approved" && !ownedQuestions.some((own) => own.id === item.id)),
    );
    return (
      <>
        {!canReviewQuestions && <section className="panel phase4-panel">
          <div className="section-heading"><div><span className="eyebrow">اسأل بأمان</span><h2>طرح سؤال أو إشكال</h2></div></div>
          <form className="phase3-form" onSubmit={submitQuestion}>
            <label className="phase3-wide">السؤال أو الإشكال<textarea value={questionText} onChange={(event) => setQuestionText(event.target.value)} minLength={5} maxLength={4000} rows={4} required /></label>
            <label>المجال<select value={questionDomain} onChange={(event) => setQuestionDomain(event.target.value)}><option value="">غير محدد</option>{domains.map((domain) => <option value={domain.id} key={domain.id}>{domain.name}</option>)}</select></label>
            <label>المرحلة<select value={questionStage} onChange={(event) => setQuestionStage(event.target.value)}><option value="">كل المراحل</option>{stages.map((stage) => <option value={stage.id} key={stage.id}>{stage.name}</option>)}</select></label>
            <button className="primary-button" disabled={busy !== ""}>إرسال للمراجعة</button>
          </form>
        </section>}
        <section className="panel phase4-panel">
          <div className="section-heading"><div><span className="eyebrow">{canReviewQuestions ? "مراجعة علمية" : "إجابات موثوقة وأسئلتك"}</span><h2>{canReviewQuestions ? `قائمة المراجعة (${pendingQuestions.length} معلقة)` : "بنك الأسئلة والأجوبة"}</h2></div></div>
          {visibleQuestions.length ? <div className="phase4-question-list">{visibleQuestions.map((item: ShariaQuestion) => (
            <article key={item.id}>
              <span className="soft-pill">{item.review_status === "approved" ? "إجابة معتمدة" : item.review_status === "pending_review" ? "قيد المراجعة" : "تحتاج متابعة"}</span>
              <h3>{item.question}</h3>
              {item.answer && <div className="phase4-answer"><strong>الإجابة المعتمدة</strong><p>{item.answer}</p></div>}
              {item.review_notes && <small>ملاحظة المراجعة: {item.review_notes}</small>}
              {canReviewQuestions && item.review_status === "pending_review" && <div className="phase4-review-form">
                <textarea aria-label="الإجابة المعتمدة" placeholder="اكتب إجابة موثقة ومختصرة" value={answerDrafts[item.id] ?? ""} onChange={(event) => setAnswerDrafts({ ...answerDrafts, [item.id]: event.target.value })} rows={3} />
                <input aria-label="ملاحظات المراجع" placeholder="ملاحظات للمراجع أو صاحب السؤال" value={reviewNotes[item.id] ?? ""} onChange={(event) => setReviewNotes({ ...reviewNotes, [item.id]: event.target.value })} />
                <button className="primary-button" disabled={busy !== "" || (answerDrafts[item.id] ?? "").trim().length < 5}
                  onClick={() => void perform(`qa-${item.id}`, () => reviewShariaQuestion(item, answerDrafts[item.id].trim(), "approved", reviewNotes[item.id] ?? ""), "تم اعتماد الإجابة")}>اعتماد الإجابة</button>
              </div>}
            </article>
          ))}</div> : <p className="phase3-empty">لا توجد أسئلة بعد.</p>}
        </section>
      </>
    );
  }

  const pageHeading: Record<WorkspacePage, [string, string]> = {
    brotherhood: ["الأخوة والصحبة", "كلمة طيبة وتفقد رفيق ومساندة تحفظ الكرامة والخصوصية."],
    rewards: ["التحفيز المتوازن", "نقاط شفافة وأوسمة ومكافآت تربوية تعتمد على التوازن والأثر."],
    "sharia-qa": ["زاد الطريق والمراجعة الشرعية", "مادة يومية ومكتبة وأسئلة يجيب عنها المراجعون المعتمدون."],
  };
  const [title, description] = pageHeading[page];

  return (
    <div className="page-content phase4-page">
      <header className="page-intro"><div><span className="eyebrow">المرحلة الرابعة</span><h2>{title}</h2><p>{description}</p></div></header>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className="alert success-alert" role="status">{notice}</div>}
      {page === "brotherhood" && brotherhoodPage()}
      {page === "rewards" && rewardsPage()}
      {page === "sharia-qa" && shariaPage()}
    </div>
  );
}
