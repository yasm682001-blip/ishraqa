import { useEffect, useMemo, useState } from "react";
import type {
  AcademicProfile,
  AdminRolesTask,
  EducatorFollowupRecord,
  MutunProgressRecord,
  QuranProgressRecord,
  ReformerCompassRecord,
  User,
  WeeklyStudyPlan,
  YouthGrowthRecord,
} from "../types";
import { db } from "../offline/db";
import { onlyOwned } from "../offline/ownership";
import {
  addCompassLog,
  addEducatorFollowup,
  addExamResult,
  addYouthGrowthRecord,
  loadPhaseThreeWorkspace,
  saveAcademicProfile,
  saveAdminTask,
  saveWeeklyStudyPlan,
  verifyCompassLog,
  type PhaseThreeWorkspace,
} from "../phaseThreeWorkspaceApi";

type WorkspacePage = "compass" | "academic" | "responsibilities" | "educator-followup";
type StudyItem = { subject: string; task: string; planned_hours: number; actual_hours: number; completed: boolean };
type ProfileForm = Pick<AcademicProfile, "school_name" | "academic_stage" | "major" | "goal_for_season" | "exam_mode_active" | "notes">;

const emptyWorkspace: PhaseThreeWorkspace = {
  compass: [],
  profiles: [],
  examResults: [],
  studyPlans: [],
  adminTasks: [],
  growthRecords: [],
  educatorFollowups: [],
};
const emptyProfile: ProfileForm = {
  school_name: "",
  academic_stage: "secondary",
  major: "",
  goal_for_season: "",
  exam_mode_active: false,
  notes: "",
};
const categories: Array<[ReformerCompassRecord["category"], string]> = [
  ["dawah", "دعوة وتأثير إيجابي"],
  ["helping_peer", "مساعدة الزملاء"],
  ["volunteering", "تطوع وخدمة المجتمع"],
  ["reconciliation", "إصلاح ذات البين"],
  ["home_harmony", "بر الوالدين وخدمة الأسرة"],
];
const growthTracks: Array<[YouthGrowthRecord["track"], string]> = [
  ["intellectual_cultural", "البناء الفكري والثقافي"],
  ["transactions_acumen", "المعاملات والفطنة"],
  ["personal_skills", "البناء التنموي والمهاري"],
];

function today(): string {
  return new Date().toISOString().slice(0, 10);
}

function mondayOfThisWeek(): string {
  const date = new Date();
  date.setDate(date.getDate() - ((date.getDay() + 6) % 7));
  return date.toISOString().slice(0, 10);
}

function parsePlan(plan?: WeeklyStudyPlan): StudyItem[] {
  if (!plan) return [{ subject: "", task: "", planned_hours: 0, actual_hours: 0, completed: false }];
  try {
    const parsed = JSON.parse(plan.plan_json) as Record<string, unknown>;
    return Object.entries(parsed).map(([subject, value]) => {
      if (typeof value === "string" || typeof value === "number") {
        return { subject, task: "", planned_hours: Number(value) || 0, actual_hours: 0, completed: false };
      }
      const item = (value ?? {}) as Partial<StudyItem>;
      return {
        subject,
        task: item.task ?? "",
        planned_hours: Number(item.planned_hours) || 0,
        actual_hours: Number(item.actual_hours) || 0,
        completed: Boolean(item.completed),
      };
    });
  } catch {
    return [{ subject: "", task: "", planned_hours: 0, actual_hours: 0, completed: false }];
  }
}

interface Props {
  page: WorkspacePage;
  user: User;
  users: User[];
  worshipRecords: Array<{ user_id: string; log_date: string; fajr: string; dhuhr: string; asr: string; maghrib: string; isha: string; duha: boolean; rawatib: boolean; witr_qiyam: boolean; morning_adhkar: boolean; evening_adhkar: boolean; quran_wird: string | null }>;
}

export default function PhaseThreeWorkspace({ page, user, users, worshipRecords }: Props) {
  const youth = useMemo(() => users.filter((item) => item.role === "youth"), [users]);
  const educators = useMemo(() => users.filter((item) => item.role === "educator"), [users]);
  const canManage = ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"].includes(user.role);
  const [targetId, setTargetId] = useState(user.role === "youth" ? user.id : "");
  const [educatorId, setEducatorId] = useState(user.role === "educator" ? user.id : "");
  const [workspace, setWorkspace] = useState<PhaseThreeWorkspace>(emptyWorkspace);
  const [quranRecords, setQuranRecords] = useState<QuranProgressRecord[]>([]);
  const [mutunRecords, setMutunRecords] = useState<MutunProgressRecord[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [reloadKey, setReloadKey] = useState(0);
  const [profileForm, setProfileForm] = useState<ProfileForm>(emptyProfile);
  const [examForm, setExamForm] = useState({ subject: "", exam_name: "", score: "", max_score: "100", exam_date: today(), notes: "" });
  const [weekStart, setWeekStart] = useState(mondayOfThisWeek());
  const [studyItems, setStudyItems] = useState<StudyItem[]>(parsePlan());
  const [compassForm, setCompassForm] = useState({
    pillar: "reforming_others" as ReformerCompassRecord["pillar"],
    category: "helping_peer" as ReformerCompassRecord["category"],
    title: "",
    impact_details: "",
    log_date: today(),
  });
  const [taskForm, setTaskForm] = useState({ role_title: "", task_description: "", due_date: "" });
  const [growthForm, setGrowthForm] = useState({
    track: "intellectual_cultural" as YouthGrowthRecord["track"],
    title: "",
    details: "",
    achieved_on: today(),
  });
  const [followupForm, setFollowupForm] = useState({
    session_date: today(),
    self_balance_notes: "",
    training_needs: "",
    group_challenges: "",
    action_plan: "",
    confidentiality_level: "supervisor" as EducatorFollowupRecord["confidentiality_level"],
  });

  useEffect(() => {
    if (user.role === "youth") {
      setTargetId(user.id);
    } else if (!targetId && youth.length) {
      setTargetId(youth[0].id);
    }
    if (user.role === "educator") {
      setEducatorId(user.id);
    } else if (!educatorId && educators.length) {
      setEducatorId(educators[0].id);
    }
  }, [educatorId, educators, targetId, user.id, user.role, youth]);

  useEffect(() => {
    let active = true;
    setError("");
    const target = page === "educator-followup" ? undefined : (targetId || undefined);
    void loadPhaseThreeWorkspace(user, target).then((data) => {
      if (active) setWorkspace(data);
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل بيانات المرحلة الثالثة");
    });
    return () => { active = false; };
  }, [page, reloadKey, targetId, user]);

  useEffect(() => {
    let active = true;
    const ownerId = localStorage.getItem("ishraqa_user_id");
    if (!ownerId) return;
    void Promise.all([db.quranProgress.toArray(), db.mutunProgress.toArray()])
      .then(([quran, mutun]) => {
        if (!active) return;
        setQuranRecords(onlyOwned(quran, ownerId));
        setMutunRecords(onlyOwned(mutun, ownerId));
      })
      .catch((cause: unknown) => {
        if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل سجل القرآن والمتون");
      });
    return () => { active = false; };
  }, [page, reloadKey, user.id]);

  const selectedYouthId = user.role === "youth" ? user.id : targetId;
  const targetProfile = workspace.profiles.find((item) => item.user_id === selectedYouthId);
  const activePlan = workspace.studyPlans.find((item) => item.user_id === selectedYouthId && item.week_start === weekStart)
    ?? workspace.studyPlans.find((item) => item.user_id === selectedYouthId);

  useEffect(() => {
    if (targetProfile) {
      setProfileForm({
        school_name: targetProfile.school_name ?? "",
        academic_stage: targetProfile.academic_stage,
        major: targetProfile.major ?? "",
        goal_for_season: targetProfile.goal_for_season ?? "",
        exam_mode_active: targetProfile.exam_mode_active,
        notes: targetProfile.notes ?? "",
      });
    } else {
      setProfileForm(emptyProfile);
    }
  }, [targetProfile]);

  useEffect(() => {
    if (activePlan) {
      setWeekStart(activePlan.week_start);
      setStudyItems(parsePlan(activePlan));
    } else {
      setStudyItems(parsePlan());
    }
  }, [activePlan]);

  const selectedResults = workspace.examResults
    .filter((record) => record.user_id === selectedYouthId)
    .sort((left, right) => left.exam_date.localeCompare(right.exam_date));
  const average = selectedResults.length
    ? Math.round(selectedResults.reduce((sum, item) => sum + (item.score / item.max_score) * 100, 0) / selectedResults.length)
    : null;
  const latestWorship = worshipRecords
    .filter((item) => item.user_id === selectedYouthId)
    .sort((left, right) => right.log_date.localeCompare(left.log_date))
    .slice(0, 7);
  const worshipScore = latestWorship.length
    ? Math.round(latestWorship.reduce((sum, record) => {
      const prayers = [record.fajr, record.dhuhr, record.asr, record.maghrib, record.isha]
        .filter((status) => status !== "missed").length / 5;
      const deeds = [record.duha, record.rawatib, record.witr_qiyam, record.morning_adhkar, record.evening_adhkar]
        .filter(Boolean).length / 5;
      return sum + (prayers * 0.7 + deeds * 0.2 + (record.quran_wird ? 0.1 : 0));
    }, 0) / latestWorship.length * 100)
    : null;
  const youthQuran = quranRecords.filter((record) => record.youth_id === selectedYouthId);
  const quranScore = youthQuran.length
    ? Math.round(youthQuran.reduce((sum, record) => sum + ({
      mastered: 100,
      in_progress: 65,
      needs_review: 30,
    }[record.mastery_status] + (record.tajweed_score ?? 0)) / (record.tajweed_score === null ? 1 : 2), 0) / youthQuran.length)
    : null;
  const youthMutun = mutunRecords.filter((record) => record.youth_id === selectedYouthId);
  const mutunScore = youthMutun.length
    ? Math.round(youthMutun.reduce((sum, record) =>
      sum + [record.memorized, record.understood, record.recitation_passed].filter(Boolean).length / 3 * 100, 0) / youthMutun.length)
    : null;
  const academicScore = average;
  const youthTasks = workspace.adminTasks.filter((task) => task.youth_id === selectedYouthId);
  const disciplineScore = youthTasks.length
    ? Math.round(youthTasks.reduce((sum, task) => sum + (task.discipline_score
      ?? (task.completion_status === "completed" ? 100 : task.completion_status === "in_progress" ? 60 : 0)), 0) / youthTasks.length)
    : null;
  const selfIndicators = [worshipScore, quranScore, mutunScore, academicScore, disciplineScore]
    .filter((score): score is number => score !== null);
  const selfScore = selfIndicators.length
    ? Math.round(selfIndicators.reduce((sum, score) => sum + score, 0) / selfIndicators.length)
    : null;
  const effectLogs = workspace.compass.filter((item) => item.user_id === selectedYouthId);
  const reformingLogs = effectLogs.filter((item) => item.pillar === "reforming_others");
  const effectScore = Math.min(100, reformingLogs.length * 15);
  const resultForUser = (id: string) => workspace.examResults.filter((item) => item.user_id === id);

  async function perform(action: () => Promise<unknown>, success: string) {
    setBusy(true);
    setError("");
    setNotice("");
    try {
      await action();
      setNotice(navigator.onLine ? success : `${success} — حُفظ على الجهاز وسيُزامَن عند عودة الاتصال`);
      setReloadKey((value) => value + 1);
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ التغيير");
    } finally {
      setBusy(false);
    }
  }

  function userPicker() {
    if (!canManage) return null;
    return (
      <label className="phase3-picker">الشاب
        <select value={selectedYouthId} onChange={(event) => setTargetId(event.target.value)}>
          {youth.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}
        </select>
      </label>
    );
  }

  function compassPage() {
    const needsBalance = (selfScore !== null && selfScore >= 50 && effectScore < 15)
      || (effectScore >= 15 && (selfScore === null || selfScore < 50));
    return (
      <>
        <section className="phase3-meters">
          <article className="panel phase3-meter-card">
            <span className="eyebrow">عبادة وتعلم وانضباط</span><h2>صالحٌ في نفسه</h2>
            <strong>{selfScore === null ? "—" : `${selfScore}٪`}</strong><div className="phase3-meter"><i style={{ width: `${selfScore ?? 0}%` }} /></div>
            <small>{selfIndicators.length ? "مؤشر تقريبي من العبادات والقرآن والمتون والنتائج الدراسية والانضباط، بحسب السجلات المتاحة." : "أضف سجلات العبادة والقرآن والدراسة ليظهر المؤشر تلقائيًا."}</small>
          </article>
          <article className="panel phase3-meter-card">
            <span className="eyebrow">مبادرات وأثر إيجابي</span><h2>مُصلِحٌ لغيره</h2>
            <strong>{effectScore}٪</strong><div className="phase3-meter"><i style={{ width: `${effectScore}%` }} /></div>
            <small>{reformingLogs.length} مبادرة إصلاح مسجلة · {reformingLogs.filter((item) => item.verified_by).length} معتمدة من المربي</small>
          </article>
        </section>
        {needsBalance && <div className="alert phase3-balance-alert" role="status">تنبيه توازن: راجع القطب الأقل في المؤشر، واجعل بناء الذات والأثر للآخرين يسيران معًا.</div>}
        {selfScore === null && !reformingLogs.length && <div className="alert phase3-info-alert" role="status">ابدأ بتسجيل عباداتك اليومية ومبادراتك؛ ستظهر هنا إشارة التوازن عند توفر البيانات.</div>}
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">أثرٌ يُرى ويُوثق</span><h2>تسجيل مبادرة أو موقف</h2></div>{userPicker()}</div>
          <form className="phase3-form" onSubmit={(event) => {
            event.preventDefault();
            void perform(() => addCompassLog(selectedYouthId, { ...compassForm, impact_details: compassForm.impact_details || null }), "تم حفظ المبادرة");
            setCompassForm((current) => ({ ...current, title: "", impact_details: "" }));
          }}>
            <label>القطب<select value={compassForm.pillar} onChange={(event) => setCompassForm({ ...compassForm, pillar: event.target.value as ReformerCompassRecord["pillar"] })}>
              <option value="self_righteousness">صالحٌ في نفسه</option><option value="reforming_others">مُصلِحٌ لغيره</option>
            </select></label>
            <label>نوع المبادرة<select value={compassForm.category} onChange={(event) => setCompassForm({ ...compassForm, category: event.target.value as ReformerCompassRecord["category"] })}>
              {categories.map(([id, label]) => <option key={id} value={id}>{label}</option>)}
            </select></label>
            <label>التاريخ<input type="date" value={compassForm.log_date} onChange={(event) => setCompassForm({ ...compassForm, log_date: event.target.value })} required /></label>
            <label>عنوان الموقف<input value={compassForm.title} onChange={(event) => setCompassForm({ ...compassForm, title: event.target.value })} minLength={2} maxLength={180} required /></label>
            <label className="phase3-wide">الأثر والتفاصيل<textarea value={compassForm.impact_details} onChange={(event) => setCompassForm({ ...compassForm, impact_details: event.target.value })} rows={2} /></label>
            <button className="primary-button" disabled={busy || !selectedYouthId}>حفظ المبادرة</button>
          </form>
        </section>
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">السجل</span><h2>خطوات الإصلاح والأثر</h2></div></div>
          {effectLogs.length ? <div className="phase3-record-list">{effectLogs.map((record) => (
            <article className="phase3-record" key={record.id}>
              <div><strong>{record.title}</strong><p>{record.impact_details || "لا توجد تفاصيل إضافية."}</p><small>{categories.find(([key]) => key === record.category)?.[1]} · {record.log_date}</small></div>
              {record.verified_by ? <span className="soft-pill">معتمدة</span> : canManage && <button className="secondary-button" disabled={busy} onClick={() => void perform(() => verifyCompassLog(record, user.id), "تم اعتماد المبادرة وإضافة نقاط الأثر")}>اعتماد المربي</button>}
            </article>
          ))}</div> : <p className="phase3-empty">لا توجد مبادرات بعد.</p>}
        </section>
      </>
    );
  }

  function academicPage() {
    const saveProfile = () => perform(() => saveAcademicProfile(selectedYouthId, {
      school_name: profileForm.school_name || null,
      academic_stage: profileForm.academic_stage,
      major: profileForm.major || null,
      goal_for_season: profileForm.goal_for_season || null,
      exam_mode_active: profileForm.exam_mode_active,
      notes: profileForm.notes || null,
    }, targetProfile), "تم حفظ الملف الدراسي");
    return (
      <>
        {profileForm.exam_mode_active && <div className="phase3-exam-banner" role="status">وضع الامتحانات مفعّل — خفّف التكليفات الإضافية ووجّه الدعم الدراسي والنفسي.</div>}
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">بيانات الموسم الدراسي</span><h2>الملف الأكاديمي</h2></div>{userPicker()}</div>
          <div className="phase3-form">
            <label>المرحلة التعليمية<input value={profileForm.academic_stage} onChange={(event) => setProfileForm({ ...profileForm, academic_stage: event.target.value })} required /></label>
            <label>المدرسة أو الجامعة<input value={profileForm.school_name ?? ""} onChange={(event) => setProfileForm({ ...profileForm, school_name: event.target.value })} /></label>
            <label>التخصص المستهدف أو الحالي<input value={profileForm.major ?? ""} onChange={(event) => setProfileForm({ ...profileForm, major: event.target.value })} placeholder="علمي علوم / طب، هندسة، حاسبات..." /></label>
            <label className="phase3-wide">هدف الموسم<textarea value={profileForm.goal_for_season ?? ""} onChange={(event) => setProfileForm({ ...profileForm, goal_for_season: event.target.value })} rows={2} /></label>
            <label className="phase3-wide">ملاحظات<textarea value={profileForm.notes ?? ""} onChange={(event) => setProfileForm({ ...profileForm, notes: event.target.value })} rows={2} /></label>
            <label className="phase3-toggle"><input type="checkbox" checked={profileForm.exam_mode_active} onChange={(event) => setProfileForm({ ...profileForm, exam_mode_active: event.target.checked })} /> تفعيل وضع الامتحانات</label>
            <button className="primary-button" disabled={busy || !selectedYouthId} onClick={() => void saveProfile()}>حفظ الملف</button>
          </div>
        </section>
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">خطة ومتابعة</span><h2>خطة المذاكرة الأسبوعية</h2></div>
            <label className="phase3-picker">بداية الأسبوع<input type="date" value={weekStart} onChange={(event) => setWeekStart(event.target.value)} /></label>
          </div>
          <div className="phase3-study-items">
            {studyItems.map((item, index) => <div className="phase3-study-row" key={`${index}-${item.subject}`}>
              <input aria-label="المادة" placeholder="المادة" value={item.subject} onChange={(event) => setStudyItems(studyItems.map((row, i) => i === index ? { ...row, subject: event.target.value } : row))} />
              <input aria-label="المهمة" placeholder="المهمة أو الدرس" value={item.task} onChange={(event) => setStudyItems(studyItems.map((row, i) => i === index ? { ...row, task: event.target.value } : row))} />
              <label>مخطط<input type="number" min="0" step="0.5" value={item.planned_hours} onChange={(event) => setStudyItems(studyItems.map((row, i) => i === index ? { ...row, planned_hours: Number(event.target.value) } : row))} /></label>
              <label>فعلي<input type="number" min="0" step="0.5" value={item.actual_hours} onChange={(event) => setStudyItems(studyItems.map((row, i) => i === index ? { ...row, actual_hours: Number(event.target.value) } : row))} /></label>
              <label className="phase3-toggle"><input type="checkbox" checked={item.completed} onChange={(event) => setStudyItems(studyItems.map((row, i) => i === index ? { ...row, completed: event.target.checked } : row))} /> أُنجزت</label>
              <button type="button" className="phase3-remove" aria-label="حذف المهمة" onClick={() => setStudyItems(studyItems.filter((_, i) => i !== index))}>×</button>
            </div>)}
          </div>
          <div className="phase3-actions"><button className="secondary-button" onClick={() => setStudyItems([...studyItems, { subject: "", task: "", planned_hours: 0, actual_hours: 0, completed: false }])}>إضافة مادة أو مهمة</button>
            <button className="primary-button" disabled={busy || user.role !== "youth"} onClick={() => {
              const normalized = Object.fromEntries(studyItems.filter((item) => item.subject.trim()).map((item) => [item.subject.trim(), { ...item }]));
              void perform(() => saveWeeklyStudyPlan(selectedYouthId, weekStart, JSON.stringify(normalized), activePlan, profileForm.exam_mode_active), "تم حفظ خطة المذاكرة");
            }}>حفظ الخطة</button></div>
          {user.role !== "youth" && <small className="phase3-hint">تسجيل ساعات المذاكرة متاح للشاب، ويمكن للمربي الاطلاع على الخطة.</small>}
        </section>
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">قياس التحسن</span><h2>سجل نتائج الاختبارات</h2></div>{average !== null && <span className="soft-pill">المتوسط {average}٪</span>}</div>
          {user.role === "youth" && <form className="phase3-form" onSubmit={(event) => {
            event.preventDefault();
            void perform(() => addExamResult(user.id, {
              subject: examForm.subject,
              exam_name: examForm.exam_name || null,
              score: Number(examForm.score),
              max_score: Number(examForm.max_score),
              exam_date: examForm.exam_date,
              notes: examForm.notes || null,
            }), "تم تسجيل نتيجة الاختبار");
            setExamForm((current) => ({ ...current, subject: "", exam_name: "", score: "", notes: "" }));
          }}>
            <label>المادة<input value={examForm.subject} onChange={(event) => setExamForm({ ...examForm, subject: event.target.value })} required /></label>
            <label>اسم الاختبار<input value={examForm.exam_name} onChange={(event) => setExamForm({ ...examForm, exam_name: event.target.value })} /></label>
            <label>الدرجة<input type="number" min="0" step="0.25" value={examForm.score} onChange={(event) => setExamForm({ ...examForm, score: event.target.value })} required /></label>
            <label>من<input type="number" min="1" step="0.25" value={examForm.max_score} onChange={(event) => setExamForm({ ...examForm, max_score: event.target.value })} required /></label>
            <label>التاريخ<input type="date" value={examForm.exam_date} onChange={(event) => setExamForm({ ...examForm, exam_date: event.target.value })} required /></label>
            <button className="primary-button" disabled={busy}>إضافة النتيجة</button>
          </form>}
          {selectedResults.length ? <div className="phase3-chart" role="img" aria-label="مخطط درجات الاختبارات">
            {selectedResults.map((item) => <div className="phase3-chart-column" key={item.id}><strong>{Math.round(item.score / item.max_score * 100)}٪</strong><i style={{ height: `${Math.min(100, item.score / item.max_score * 100)}%` }} /><small>{item.subject}<br />{item.exam_date}</small></div>)}
          </div> : <p className="phase3-empty">لم تُسجل نتائج بعد.</p>}
        </section>
      </>
    );
  }

  function responsibilitiesPage() {
    const targetTasks = workspace.adminTasks.filter((task) => task.youth_id === selectedYouthId);
    const targetGrowth = workspace.growthRecords.filter((record) => record.youth_id === selectedYouthId);
    return (
      <>
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">مسؤولية تُنمّي القيادة</span><h2>الأدوار والمهام الإدارية</h2></div>{userPicker()}</div>
          {canManage && <form className="phase3-form" onSubmit={(event) => {
            event.preventDefault();
            void perform(() => saveAdminTask(selectedYouthId, user.id, {
              role_title: taskForm.role_title,
              task_description: taskForm.task_description,
              due_date: taskForm.due_date || null,
              completion_status: "pending",
              discipline_score: null,
            }), "تم إسناد المهمة");
            setTaskForm({ role_title: "", task_description: "", due_date: "" });
          }}>
            <label>الدور<input value={taskForm.role_title} onChange={(event) => setTaskForm({ ...taskForm, role_title: event.target.value })} placeholder="مسؤول متابعة، منسق مبادرة..." required /></label>
            <label className="phase3-wide">وصف المهمة<input value={taskForm.task_description} onChange={(event) => setTaskForm({ ...taskForm, task_description: event.target.value })} required /></label>
            <label>الموعد النهائي<input type="date" value={taskForm.due_date} onChange={(event) => setTaskForm({ ...taskForm, due_date: event.target.value })} /></label>
            <button className="primary-button" disabled={busy || !selectedYouthId}>إسناد الدور</button>
          </form>}
          <div className="phase3-record-list">{targetTasks.length ? targetTasks.map((task) => (
            <TaskRow key={task.id} task={task} canManage={canManage} busy={busy} onSave={(changes) => void perform(() => saveAdminTask(task.youth_id, user.id, {
              role_title: changes.role_title ?? task.role_title,
              task_description: changes.task_description ?? task.task_description,
              due_date: changes.due_date === undefined ? task.due_date : changes.due_date,
              completion_status: changes.completion_status ?? task.completion_status,
              discipline_score: changes.discipline_score === undefined ? task.discipline_score : changes.discipline_score,
            }, task), "تم تحديث المهمة")} />
          )) : <p className="phase3-empty">لا توجد مهام إدارية لهذا الشاب.</p>}</div>
        </section>
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">مسارات نوعية</span><h2>بطاقة التطور المتكامل</h2></div></div>
          <form className="phase3-form" onSubmit={(event) => {
            event.preventDefault();
            void perform(() => addYouthGrowthRecord(selectedYouthId, {
              ...growthForm,
              details: growthForm.details || null,
            }), "تم تسجيل خطوة التطور");
            setGrowthForm((current) => ({ ...current, title: "", details: "" }));
          }}>
            <label>المسار<select value={growthForm.track} onChange={(event) => setGrowthForm({ ...growthForm, track: event.target.value as YouthGrowthRecord["track"] })}>
              {growthTracks.map(([key, title]) => <option value={key} key={key}>{title}</option>)}
            </select></label>
            <label>الإنجاز أو المهارة<input value={growthForm.title} onChange={(event) => setGrowthForm({ ...growthForm, title: event.target.value })} placeholder="كتاب، موقف أمانة، خطاب..." required /></label>
            <label>التاريخ<input type="date" value={growthForm.achieved_on} onChange={(event) => setGrowthForm({ ...growthForm, achieved_on: event.target.value })} /></label>
            <label className="phase3-wide">ملخص أو تفاصيل<textarea value={growthForm.details} onChange={(event) => setGrowthForm({ ...growthForm, details: event.target.value })} rows={2} /></label>
            <button className="primary-button" disabled={busy || !selectedYouthId}>إضافة إلى بطاقة التطور</button>
          </form>
          <div className="phase3-growth-grid">{growthTracks.map(([track, title]) => {
            const records = targetGrowth.filter((record) => record.track === track);
            return <article key={track}><strong>{title}</strong><span>{records.length} إنجاز</span>
              {records.map((record) => <p key={record.id}>{record.title}<small>{record.details ? ` — ${record.details}` : ""}</small></p>)}
              {!records.length && <small>لم تُسجل خطوات بعد.</small>}
            </article>;
          })}</div>
        </section>
      </>
    );
  }

  function educatorPage() {
    const profileMap = new Map(workspace.profiles.map((profile) => [profile.user_id, profile]));
    const students = youth.map((student) => {
      const results = resultForUser(student.id);
      const studentAverage = results.length
        ? Math.round(results.reduce((sum, result) => sum + result.score / result.max_score * 100, 0) / results.length)
        : null;
      const latestWorshipDate = worshipRecords.filter((record) => record.user_id === student.id)
        .map((record) => record.log_date).sort().at(-1);
      const needsCheckin = !latestWorshipDate || (Date.now() - new Date(`${latestWorshipDate}T23:59:59`).getTime()) > 3 * 86400000;
      return { student, profile: profileMap.get(student.id), studentAverage, needsCheckin };
    });
    const needsFollowup = students.filter((entry) => entry.needsCheckin);
    const academicallyAtRisk = students.filter((entry) => entry.studentAverage !== null && entry.studentAverage < 60);
    const examModeStudents = students.filter((entry) => entry.profile?.exam_mode_active);
    const recognition = students.filter((entry) => entry.studentAverage !== null && entry.studentAverage >= 90);
    const canRecordFollowup = canManage && user.role !== "educator";
    return (
      <>
        <section className="phase3-cockpit">
          <div><strong>{needsFollowup.length}</strong><span>شباب يحتاجون تفقدًا</span></div>
          <div><strong>{academicallyAtRisk.length}</strong><span>متأخرون دراسيًا</span></div>
          <div><strong>{recognition.length}</strong><span>إنجازات تستحق التكريم</span></div>
          <div><strong>{examModeStudents.length}</strong><span>وضع الامتحانات</span></div>
        </section>
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">قراءة سريعة للمجموعة</span><h2>لوحة قيادة المربي</h2></div></div>
          <div className="phase3-student-grid">{students.map(({ student, profile, studentAverage, needsCheckin }) => (
            <article key={student.id} className="phase3-student-card"><strong>{student.full_name}</strong>
              <span>{studentAverage === null ? "لا توجد نتائج" : `متوسط التحصيل ${studentAverage}٪`}</span>
              <div>{profile?.exam_mode_active && <span className="soft-pill">وضع الامتحانات</span>}
                {needsCheckin && <span className="phase3-risk-pill">يحتاج تفقدًا</span>}
                {studentAverage !== null && studentAverage >= 90 && <span className="phase3-award-pill">مستحق للتكريم</span>}
                {studentAverage !== null && studentAverage < 60 && <span className="phase3-risk-pill">دعم دراسي</span>}</div>
            </article>
          ))}</div>
        </section>
        {canRecordFollowup && <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">رعاية المربي</span><h2>تسجيل جلسة متابعة</h2></div></div>
          <form className="phase3-form" onSubmit={(event) => {
            event.preventDefault();
            void perform(() => addEducatorFollowup(educatorId, user.id, {
              ...followupForm,
              self_balance_notes: followupForm.self_balance_notes || null,
              training_needs: followupForm.training_needs || null,
              group_challenges: followupForm.group_challenges || null,
              action_plan: followupForm.action_plan || null,
            }), "تم حفظ متابعة المربي");
          }}>
            <label>المربي<select value={educatorId} onChange={(event) => setEducatorId(event.target.value)}>{educators.map((item) => <option value={item.id} key={item.id}>{item.full_name}</option>)}</select></label>
            <label>تاريخ الجلسة<input type="date" value={followupForm.session_date} onChange={(event) => setFollowupForm({ ...followupForm, session_date: event.target.value })} /></label>
            <label>السرية<select value={followupForm.confidentiality_level} onChange={(event) => setFollowupForm({ ...followupForm, confidentiality_level: event.target.value as EducatorFollowupRecord["confidentiality_level"] })}><option value="supervisor">للمشرف فقط</option><option value="shared">مشاركة مع المربي</option></select></label>
            <label>التوازن الشخصي والعبادي<textarea value={followupForm.self_balance_notes ?? ""} onChange={(event) => setFollowupForm({ ...followupForm, self_balance_notes: event.target.value })} rows={2} /></label>
            <label>تحديات المجموعة<textarea value={followupForm.group_challenges ?? ""} onChange={(event) => setFollowupForm({ ...followupForm, group_challenges: event.target.value })} rows={2} /></label>
            <label>الاحتياجات التدريبية<textarea value={followupForm.training_needs ?? ""} onChange={(event) => setFollowupForm({ ...followupForm, training_needs: event.target.value })} rows={2} /></label>
            <label className="phase3-wide">خطة العمل القادمة<textarea value={followupForm.action_plan ?? ""} onChange={(event) => setFollowupForm({ ...followupForm, action_plan: event.target.value })} rows={2} /></label>
            <button className="primary-button" disabled={busy || !educatorId}>حفظ المتابعة</button>
          </form>
        </section>}
        <section className="panel phase3-panel">
          <div className="section-heading"><div><span className="eyebrow">سجل المتابعة</span><h2>متابعة المربين</h2></div></div>
          {workspace.educatorFollowups.length ? <div className="phase3-record-list">{workspace.educatorFollowups.map((record) => (
            <article className="phase3-record" key={record.id}>
              <div><strong>{educators.find((item) => item.id === record.educator_id)?.full_name ?? "مربي"}</strong>
                <p>{record.action_plan || record.group_challenges || "لا توجد تفاصيل إضافية."}</p>
                <small>{record.session_date} · {record.confidentiality_level === "shared" ? "مشاركة" : "للمشرف"}</small></div>
            </article>
          ))}</div> : <p className="phase3-empty">لا توجد سجلات متابعة متاحة.</p>}
        </section>
      </>
    );
  }

  const heading: Record<WorkspacePage, [string, string]> = {
    compass: ["بوصلة المصلحين", "نوازن بين صلاح النفس ونفع الآخرين، ونوثق المبادرات ذات الأثر."],
    academic: ["التفوق الدراسي", "خطة أسبوعية ونتائج واضحة ودعم وقت الامتحانات."],
    responsibilities: ["المسؤولية والتطور", "مسؤوليات عملية ومسارات تبني الفكر والفطنة والمهارة."],
    "educator-followup": ["متابعة المربي", "رعاية المربي ومؤشرات مباشرة لدعم أفراد المجموعة."],
  };
  const [title, description] = heading[page];

  return (
    <div className="page-content phase3-page">
      <header className="page-intro"><div><span className="eyebrow">المرحلة الثالثة</span><h2>{title}</h2><p>{description}</p></div></header>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className="alert success-alert" role="status">{notice}</div>}
      {page === "compass" && compassPage()}
      {page === "academic" && academicPage()}
      {page === "responsibilities" && responsibilitiesPage()}
      {page === "educator-followup" && educatorPage()}
    </div>
  );
}

function TaskRow({
  task,
  canManage,
  busy,
  onSave,
}: {
  task: AdminRolesTask;
  canManage: boolean;
  busy: boolean;
  onSave: (changes: Partial<AdminRolesTask>) => void;
}) {
  return (
    <article className="phase3-record">
      <div><strong>{task.role_title}</strong><p>{task.task_description}</p><small>الموعد: {task.due_date ?? "غير محدد"} · الانضباط: {task.discipline_score ?? "—"}</small></div>
      <select aria-label={`حالة ${task.role_title}`} value={task.completion_status} disabled={busy || (!canManage && task.youth_id !== localStorage.getItem("ishraqa_user_id"))}
        onChange={(event) => onSave({ completion_status: event.target.value as AdminRolesTask["completion_status"] })}>
        <option value="pending">بانتظار البدء</option><option value="in_progress">قيد التنفيذ</option><option value="completed">مكتملة</option>
      </select>
      {canManage && <input aria-label={`تقييم الانضباط ${task.role_title}`} type="number" min="0" max="100" placeholder="الانضباط %" value={task.discipline_score ?? ""} onChange={(event) => onSave({ discipline_score: event.target.value ? Number(event.target.value) : null })} />}
    </article>
  );
}
