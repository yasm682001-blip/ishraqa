import { useEffect, useMemo, useState } from "react";
import {
  approveLessonMastery,
  loadCurriculumData,
  loadLessonMastery,
  saveLessonMastery
} from "../phase2LearningApi";
import type { CurriculumCourse, CurriculumLesson, CurriculumTrack, User, YouthLessonMastery } from "../types";

interface Props {
  user: User;
  users: User[];
}

const trackLabels: Record<CurriculumTrack, string> = {
  aqeedah: "العقيدة",
  seerah: "السيرة النبوية",
  fiqh: "الفقه",
  tafseer: "التفسير",
  hadith: "الحديث",
  intellectual_cultural: "البناء الفكري والثقافي",
  transactions_acumen: "المعاملات والفطنة",
  personal_skills: "البناء التنموي والمهاري"
};
const managerRoles = ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"];

function guideText(value: unknown): string {
  return typeof value === "string" ? value : JSON.stringify(value);
}

export default function Curriculum({ user, users }: Props) {
  const [courses, setCourses] = useState<CurriculumCourse[]>([]);
  const [lessons, setLessons] = useState<CurriculumLesson[]>([]);
  const [selectedTrack, setSelectedTrack] = useState<CurriculumTrack>("aqeedah");
  const [selectedCourseId, setSelectedCourseId] = useState("");
  const [selectedLessonId, setSelectedLessonId] = useState("");
  const [selectedYouthId, setSelectedYouthId] = useState(user.role === "youth" ? user.id : "");
  const [mastery, setMastery] = useState<YouthLessonMastery | null>(null);
  const [summary, setSummary] = useState("");
  const [application, setApplication] = useState("");
  const [attended, setAttended] = useState(true);
  const [notice, setNotice] = useState("");
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);

  const youths = useMemo(() => users.filter((item) => item.role === "youth" && item.status === "active"), [users]);
  const filteredCourses = useMemo(() => courses.filter((course) => course.track === selectedTrack), [courses, selectedTrack]);
  const courseLessons = useMemo(() => lessons.filter((lesson) => lesson.course_id === selectedCourseId), [lessons, selectedCourseId]);
  const selectedCourse = courses.find((course) => course.id === selectedCourseId);
  const selectedLesson = lessons.find((lesson) => lesson.id === selectedLessonId);
  const canApprove = managerRoles.includes(user.role);

  useEffect(() => {
    let active = true;
    void loadCurriculumData().then((data) => {
      if (!active) return;
      setCourses(data.courses);
      setLessons(data.lessons);
      setError("");
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل المقررات");
    });
    return () => { active = false; };
  }, []);

  useEffect(() => {
    if (user.role === "youth") setSelectedYouthId(user.id);
    else if (!selectedYouthId && youths[0]) setSelectedYouthId(youths[0].id);
  }, [selectedYouthId, user.id, user.role, youths]);

  useEffect(() => {
    if (!selectedCourseId || !filteredCourses.some((course) => course.id === selectedCourseId)) {
      setSelectedCourseId(filteredCourses[0]?.id ?? "");
    }
  }, [filteredCourses, selectedCourseId]);

  useEffect(() => {
    if (!selectedLessonId || !courseLessons.some((lesson) => lesson.id === selectedLessonId)) {
      setSelectedLessonId(courseLessons[0]?.id ?? "");
    }
  }, [courseLessons, selectedLessonId]);

  useEffect(() => {
    if (!selectedLesson || !selectedYouthId) return;
    let active = true;
    void loadLessonMastery(selectedLesson.id, selectedYouthId).then((record) => {
      if (!active) return;
      setMastery(record);
      setSummary(record?.summary_text ?? "");
      setApplication(record?.practical_application ?? "");
      setAttended(record?.attended ?? true);
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل متابعة الدرس");
    });
    return () => { active = false; };
  }, [selectedLesson?.id, selectedYouthId]);

  async function saveProgress() {
    if (!selectedLesson || !selectedYouthId) return;
    setBusy(true);
    setError("");
    try {
      const saved = await saveLessonMastery({
        id: mastery?.id ?? crypto.randomUUID(),
        youth_id: selectedYouthId,
        lesson_id: selectedLesson.id,
        attended,
        summary_text: summary.trim() || null,
        practical_application: application.trim() || null
      });
      setMastery(saved);
      setNotice(navigator.onLine ? "حُفظت متابعة الدرس." : "حُفظت المتابعة محليًا وستُزامن عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ متابعة الدرس");
    } finally {
      setBusy(false);
    }
  }

  async function approveProgress() {
    if (!mastery) return;
    setBusy(true);
    setError("");
    try {
      setMastery(await approveLessonMastery(mastery.id));
      setNotice(navigator.onLine ? "اعتمد المربي متابعة الدرس." : "حُفظ الاعتماد محليًا وسيُزامن عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر اعتماد متابعة الدرس");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="page-content curriculum-page">
      <section className="page-intro"><div><span className="eyebrow">تعلمٌ منهجيّ وأثرٌ عملي</span><h2>العلوم الشرعية والبناء المنهجي</h2><p>مقررات مصنفة حسب المسار، مع دليل للمربي ومتابعة تطبيق الشاب.</p></div>
        {user.role !== "youth" && <label className="learning-youth-select">الشاب<select value={selectedYouthId} onChange={(event) => setSelectedYouthId(event.target.value)}>{youths.map((item) => <option key={item.id} value={item.id}>{item.full_name}</option>)}</select></label>}
      </section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className={`alert ${navigator.onLine ? "success-alert" : "offline-alert"}`} role="status">{notice}</div>}
      <nav className="curriculum-track-tabs" aria-label="المسارات">
        {(Object.keys(trackLabels) as CurriculumTrack[]).map((track) => <button type="button" key={track} className={selectedTrack === track ? "selected" : ""} onClick={() => setSelectedTrack(track)}>{trackLabels[track]}</button>)}
      </nav>
      <div className="curriculum-layout">
        <aside className="panel curriculum-course-list">
          <div className="section-heading"><div><span className="eyebrow">المسار الحالي</span><h2>{trackLabels[selectedTrack]}</h2></div></div>
          {filteredCourses.map((course) => <button type="button" key={course.id} className={`curriculum-course-button ${selectedCourseId === course.id ? "selected" : ""}`} onClick={() => setSelectedCourseId(course.id)}>
            <strong>{course.title}</strong><small>{course.description}</small>
          </button>)}
          {!filteredCourses.length && <div className="empty-state"><p>لا توجد مقررات في هذا المسار بعد.</p></div>}
        </aside>
        <section className="panel curriculum-detail">
          {selectedCourse && <div className="curriculum-detail-heading"><span className="eyebrow">{trackLabels[selectedCourse.track]}</span><h2>{selectedCourse.title}</h2><p>{selectedCourse.description}</p></div>}
          <div className="curriculum-lesson-list">
            {courseLessons.map((lesson) => <button type="button" className={`curriculum-lesson-button ${selectedLessonId === lesson.id ? "selected" : ""}`} key={lesson.id} onClick={() => setSelectedLessonId(lesson.id)}>
              <span>{lesson.title}</span><small>{lesson.daily_benefit || lesson.description}</small>
            </button>)}
          </div>
          {selectedLesson ? <>
            <article className="lesson-content">
              <h3>{selectedLesson.title}</h3>
              {selectedLesson.content && <p>{selectedLesson.content}</p>}
              <div className="lesson-benefit"><strong>فائدة للعمل اليومي</strong><p>{selectedLesson.daily_benefit || "تأمل في معنى الدرس واختر عملًا تطبيقيًا مناسبًا."}</p></div>
            </article>
            {canApprove && Object.keys(selectedLesson.educator_guide).length > 0 && <section className="educator-guide">
              <h3>دليل المربي</h3>
              {Object.entries(selectedLesson.educator_guide).map(([key, value]) => <p key={key}><strong>{key.replaceAll("_", " ")}:</strong> {guideText(value)}</p>)}
              {selectedCourse && Object.keys(selectedCourse.educator_guide).length > 0 && <div className="course-guide">{Object.entries(selectedCourse.educator_guide).map(([key, value]) => <span key={key}>{key}: {guideText(value)}</span>)}</div>}
            </section>}
            <section className="lesson-progress">
              <div className="section-heading"><div><span className="eyebrow">تطبيق ومتابعة</span><h2>سجل إنجاز الدرس</h2></div><span className="soft-pill">{mastery?.educator_approved ? "معتمد" : "غير معتمد"}</span></div>
              <label className="lesson-attendance"><input type="checkbox" checked={attended} onChange={(event) => setAttended(event.target.checked)} />حضرت الدرس</label>
              <label>ملخص الشاب<textarea value={summary} onChange={(event) => setSummary(event.target.value)} maxLength={4000} rows={3} placeholder="اكتب أهم ما خرجت به من الدرس..." /></label>
              <label>التطبيق العملي<textarea value={application} onChange={(event) => setApplication(event.target.value)} maxLength={4000} rows={3} placeholder="كيف ستطبق الفائدة في حياتك؟" /></label>
              <div className="lesson-actions"><button type="button" className="primary-button" disabled={busy || !selectedYouthId} onClick={() => void saveProgress()}>{busy ? "جارٍ الحفظ..." : "حفظ المتابعة"}</button>
                {canApprove && mastery && !mastery.educator_approved && <button type="button" className="secondary-button" disabled={busy} onClick={() => void approveProgress()}>اعتماد المربي</button>}
              </div>
            </section>
          </> : <div className="empty-state"><p>اختر درسًا لعرض تفاصيله ومتابعته.</p></div>}
        </section>
      </div>
    </div>
  );
}
