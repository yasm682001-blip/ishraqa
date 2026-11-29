import React from 'react';
import { useCallback, useEffect, useState } from "react";
import { useLocation, useNavigate } from "react-router-dom";
import { ApiError, loadData, login, register, tokenKey } from "./api";
import AuditLogViewer from "./components/AuditLogViewer";
import Dashboard from "./components/Dashboard";
import ContentLibrary from "./components/ContentLibrary";
import Curriculum from "./components/Curriculum";
import DailyWorship from "./components/DailyWorship";
import FieldQuickCheckin from "./components/FieldQuickCheckin";
import Archive from "./components/Archive";
import BulkImport from "./components/BulkImport";
import Certificates from "./components/Certificates";
import Evaluations from "./components/Evaluations";
import Leaderboard from "./components/Leaderboard";
import LinkRequests from "./components/LinkRequests";
import Organization from "./components/Organization";
import ParentMessages from "./components/ParentMessages";
import ParentPortal from "./components/ParentPortal";
import PendingApprovals from "./components/PendingApprovals";
import PhaseThreeWorkspace from "./components/PhaseThreeWorkspace";
import PhaseFourWorkspace from "./components/PhaseFourWorkspace";
import People from "./components/People";
import QuranMutun from "./components/QuranMutun";
import Reports from "./components/Reports";
import Schedule from "./components/Schedule";
import Sidebar, { type Page } from "./components/Sidebar";
import Sessions from "./components/Sessions";
import Topbar from "./components/Topbar";
import ZadDaily from "./components/ZadDaily";
import YouthVenting from "./components/YouthVenting";
import { loadPhaseTwoData } from "./phase2Api";
import { loadPhaseThreeData } from "./phase3Api";
import { loadPhaseOneData } from "./phase1Api";
import { getUnansweredVentingCount } from "./ventingApi";
import type {
  Attendance, DashboardStats, Domain, DropoutAlert, EducationalResource, PhaseOneDashboard,
  Evaluation as EvaluationRecord, LeaderboardEntry, Meeting, PointsEntry, Stage,
  Unit, User, ZadCompletion, ZadDailyItem, DailyWorshipRecord
} from "./types";

type AuthMode = "login" | "register";

const emptyStats: DashboardStats = { users_total: 0, youth_total: 0, educators_total: 0, units_total: 0, stages_total: 0 };
const emptyPhaseOne: PhaseOneDashboard = {
  worship: { logged_users: 0, prayers_recorded: 0, prayer_total: 0, deeds_done: 0, deeds_total: 0, completion_rate: 0, today_log: null },
  compass: { self_righteousness: 0, reforming_others: 0, recent: [] },
  upcoming_events: [],
};
const titles: Record<Page, string> = {
  dashboard: "لوحة التحكم", organization: "الهيكل التنظيمي", people: "الشباب والمربون",
  worship: "دفتر المحاسبة والأعمال اليومية",
  field: "التسجيل الميداني السريع", quran: "القرآن الكريم والمتون",
  curriculum: "العلوم الشرعية والمقررات", schedule: "التقويم الموحد",
  compass: "بوصلة المصلحين", academic: "التفوق الدراسي",
  responsibilities: "المسؤولية والتطور", "educator-followup": "متابعة المربي",
  sessions: "اللقاءات والحضور", evaluations: "التقييم الدوري", leaderboard: "النقاط ولوحة الشرف",
  zad: "يومي في إشراقة — زاد الطريق", content: "زاد الطريق والمكتبة", reports: "التقارير والتحليلات",
  brotherhood: "الأخوة والصحبة", rewards: "الأوسمة والمكافآت", "sharia-qa": "الأسئلة والمراجعة الشرعية",
  venting: "ركن الفضفضة وأسئلة الشباب",
  parent: "بوابة ولي الأمر", "family-links": "طلبات ربط الأسرة", "parent-messages": "رسائل أولياء الأمور",
  certificates: "شهادات التقدير", "bulk-import": "استيراد الشباب", archive: "الأرشيف",
  audit: "سجل التدقيق", "pending-approvals": "طلبات الانضمام"
};
const pagePaths: Record<Page, string> = {
  dashboard: "/dashboard", worship: "/worship", organization: "/organization", people: "/people",
  field: "/field", quran: "/quran", curriculum: "/curriculum", schedule: "/schedule",
  compass: "/compass", academic: "/academic", responsibilities: "/responsibilities",
  "educator-followup": "/educator-followup",
  sessions: "/sessions", evaluations: "/evaluations", leaderboard: "/leaderboard", zad: "/zad",
  content: "/content", reports: "/reports", parent: "/parent", "family-links": "/parent/link-requests",
  brotherhood: "/brotherhood", rewards: "/rewards", "sharia-qa": "/sharia-qa",
  venting: "/venting",
  "parent-messages": "/parent-messages", certificates: "/certificates", "bulk-import": "/bulk-import",
  archive: "/archive", audit: "/audit", "pending-approvals": "/pending-approvals",
};

function pageForPath(path: string): Page | undefined {
  return (Object.entries(pagePaths) as Array<[Page, string]>).find(([, route]) => route === path)?.[0];
}

function homePage(role: User["role"]): Page {
  if (role === "youth") return "zad";
  if (role === "parent") return "parent";
  if (role === "content_editor" || role === "sharia_reviewer") return "content";
  return "dashboard";
}

export default function App() {
  const location = useLocation();
  const navigate = useNavigate();
  const [user, setUser] = useState<User | null>(null);
  const [authMode, setAuthMode] = useState<AuthMode>("login");
  const [registerRole, setRegisterRole] = useState<"youth" | "parent">("youth");
  const page = pageForPath(location.pathname) ?? "dashboard";
  const [units, setUnits] = useState<Unit[]>([]);
  const [stages, setStages] = useState<Stage[]>([]);
  const [users, setUsers] = useState<User[]>([]);
  const [stats, setStats] = useState<DashboardStats>(emptyStats);
  const [phaseOne, setPhaseOne] = useState<PhaseOneDashboard>(emptyPhaseOne);
  const [worshipRecords, setWorshipRecords] = useState<DailyWorshipRecord[]>([]);
  const [domains, setDomains] = useState<Domain[]>([]);
  const [meetings, setMeetings] = useState<Meeting[]>([]);
  const [attendance, setAttendance] = useState<Attendance[]>([]);
  const [evaluations, setEvaluations] = useState<EvaluationRecord[]>([]);
  const [points, setPoints] = useState<PointsEntry[]>([]);
  const [dropoutAlerts, setDropoutAlerts] = useState<DropoutAlert[]>([]);
  const [leaderboard, setLeaderboard] = useState<LeaderboardEntry[]>([]);
  const [zadItems, setZadItems] = useState<ZadDailyItem[]>([]);
  const [zadCompletions, setZadCompletions] = useState<ZadCompletion[]>([]);
  const [resources, setResources] = useState<EducationalResource[]>([]);
  const [ventingCount, setVentingCount] = useState(0);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const [mobileOpen, setMobileOpen] = useState(false);

  const setPage = useCallback((nextPage: Page) => {
    navigate(pagePaths[nextPage]);
  }, [navigate]);

  function navigateToAction(actionUrl: string | null) {
    const path = actionUrl?.split("?")[0];
    const target = path ? pageForPath(path) : undefined;
    if (target) setPage(target);
  }

  const refresh = useCallback(async () => {
    const data = await loadData();
    const activities = await loadPhaseTwoData();
    const phaseThree = await loadPhaseThreeData(data.user);
    const phaseOneData = await loadPhaseOneData(data.user);
    const pendingVentingCount = await getUnansweredVentingCount(data.user);
    setUser(data.user);
    setUnits(data.units);
    setStages(data.stages);
    setUsers(data.users);
    setStats(data.stats);
    setPhaseOne(phaseOneData.dashboard);
    setWorshipRecords(phaseOneData.worship);
    setDomains(activities.domains);
    setMeetings(activities.meetings);
    setAttendance(activities.attendance);
    setEvaluations(activities.evaluations);
    setPoints(activities.points);
    setDropoutAlerts(activities.dropoutAlerts);
    setLeaderboard(activities.leaderboard);
    setZadItems(phaseThree.items);
    setZadCompletions(phaseThree.completions);
    setResources(phaseThree.resources);
    setVentingCount(pendingVentingCount);
  }, []);

  useEffect(() => {
    if (!localStorage.getItem(tokenKey)) return;
    void (async () => {
      try {
        await refresh();
      } catch (cause) {
      if (cause instanceof ApiError && cause.status === 401) localStorage.removeItem(tokenKey);
      setError(cause instanceof Error ? cause.message : "تعذر تحميل بيانات الحساب");
      }
    })();
  }, [refresh]);

  function loginAsUser(username: string) {
    login(username, "IshraqaDemo!2026").then((authenticated) => {
      setUser(authenticated.user);
      setPage(homePage(authenticated.user.role));
      if (navigator.onLine) void refresh();
    }).catch((cause) => {
      setError(cause instanceof Error ? cause.message : "تعذر إتمام تسجيل الدخول");
    });
  }

  async function submitAuth(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setBusy(true);
    setError("");
    const form = new FormData(event.currentTarget);
    try {
      const authenticated = authMode === "login"
        ? (await login(String(form.get("identifier")), String(form.get("password")))).user
        : await register(
          String(form.get("full_name")),
          String(form.get("email")),
          String(form.get("password")),
          registerRole,
          String(form.get("phone") || ""),
          String(form.get("guardian_phone") || ""),
        );
      setUser(authenticated);
      if (authenticated.status === "active") {
        setPage(homePage(authenticated.role));
        if (navigator.onLine) await refresh();
      }
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر إتمام تسجيل الدخول");
    } finally {
      setBusy(false);
    }
  }

  function logout() {
    localStorage.removeItem(tokenKey);
    localStorage.removeItem("ishraqa_user_id");
    setUser(null);
    setUnits([]);
    setStages([]);
    setUsers([]);
    setStats(emptyStats);
    setPhaseOne(emptyPhaseOne);
    setWorshipRecords([]);
    setDomains([]);
    setMeetings([]);
    setAttendance([]);
    setEvaluations([]);
    setPoints([]);
    setDropoutAlerts([]);
    setLeaderboard([]);
    setZadItems([]);
    setZadCompletions([]);
    setResources([]);
    setVentingCount(0);
  }

  if (user?.status === "pending") {
    return (
      <main className="auth-page">
        <section className="auth-card">
          <div className="auth-brand"><div className="brand-mark">إ</div><div><strong>إشراقة</strong><small>بناءٌ.. وتمكين</small></div></div>
          <span className="eyebrow">تم استلام طلبك</span>
          <h1>حسابك قيد المراجعة</h1>
          <p className="auth-description">سيتم تفعيل الحساب بعد اعتماد المشرف. عند اعتماد حساب ولي الأمر المرتبط برقمك، سيُنشأ الربط تلقائيًا.</p>
          {user.guardian_phone && <p className="soft-pill">رقم ولي الأمر: <b dir="ltr">{user.guardian_phone}</b></p>}
          <button className="secondary-button" onClick={() => {
            localStorage.removeItem(tokenKey);
            localStorage.removeItem("ishraqa_user_id");
            setUser(null);
            setAuthMode("login");
          }}>العودة لتسجيل الدخول</button>
        </section>
      </main>
    );
  }

  if (!user) {
    return (
      <main className="auth-page">
        <section className="auth-card">
          <div className="auth-brand"><div className="brand-mark">إ</div><div><strong>إشراقة</strong><small>بناءٌ.. وتمكين</small></div></div>
          <span className="eyebrow">أهلًا بك في رحلتنا</span>
          <h1>{authMode === "login" ? "نُشرق معًا" : "ابدأ رحلتك معنا"}</h1>
          <p className="auth-description">{authMode === "login" ? "سجّل الدخول لمتابعة أثر مجتمعك التربوي." : "أنشئ حسابك وابدأ بناء مجتمعٍ يُلهم الشباب."}</p>
          {error && <div className="alert error-alert" role="alert">{error}</div>}
          <form className="auth-form" onSubmit={(event) => void submitAuth(event)}>
            {authMode === "register" && <label>الاسم الكامل<input name="full_name" autoComplete="name" minLength={2} placeholder="اكتب اسمك الكامل" required /></label>}
            <label>{authMode === "login" ? "اسم المستخدم أو البريد الإلكتروني" : "البريد الإلكتروني"}<input name={authMode === "login" ? "identifier" : "email"} type={authMode === "login" ? "text" : "email"} dir="ltr" autoComplete={authMode === "login" ? "username" : "email"} placeholder={authMode === "login" ? "username أو name@example.com" : "name@example.com"} required /></label>
            {authMode === "register" && <>
              <label>صفة الحساب<select name="role" value={registerRole} onChange={(event) => setRegisterRole(event.target.value as "youth" | "parent")}><option value="youth">شاب</option><option value="parent">ولي أمر</option></select></label>
              {registerRole === "youth"
                ? <label>رقم موبايل ولي الأمر (موصى به)<input name="guardian_phone" type="tel" inputMode="tel" autoComplete="tel" dir="ltr" placeholder="مثال: 01012345678" /><small>سيُستخدم لربط حساب ولي الأمر تلقائيًا بعد اعتماد الحسابين.</small></label>
                : <label>رقم موبايل ولي الأمر (مطلوب للربط التلقائي)<input name="phone" type="tel" inputMode="tel" autoComplete="tel" dir="ltr" placeholder="مثال: 01012345678" /></label>}
            </>}
            <label>كلمة المرور<input name="password" type="password" dir="ltr" autoComplete={authMode === "login" ? "current-password" : "new-password"} minLength={8} placeholder="8 أحرف على الأقل" required /></label>
            <button className="primary-button auth-submit" disabled={busy}>{busy ? "لحظات من فضلك..." : authMode === "login" ? "تسجيل الدخول" : "إنشاء الحساب"}<span>←</span></button>
          </form>
          {import.meta.env.DEV && authMode === "login" && <div className="demo-login">
            <span>دخول تجريبي للأدوار</span>
            <div className="demo-login-buttons">
              {[["admin", "مشرف المنظومة"], ["general", "مشرف عام"], ["sector", "مشرف قطاع"], ["branch", "مسؤول 5 مجموعات"], ["branch2", "مسؤول 3 مجموعات"], ["educator", "مربي"], ["youth1", "شاب"], ["parent", "ولي أمر"], ["reviewer", "مراجع شرعي"]].map(([username, label]) => (
                <button key={username} type="button" onClick={() => loginAsUser(username)}>{label}</button>
              ))}
            </div>
            <small>يلزم تشغيل `python -m app.seed` في backend أولًا.</small>
          </div>}
          <div className="auth-switch">{authMode === "login" ? "ليس لديك حساب؟" : "لديك حساب بالفعل؟"} <button onClick={() => { setAuthMode(authMode === "login" ? "register" : "login"); setRegisterRole("youth"); setError(""); }}>{authMode === "login" ? "أنشئ حسابًا" : "سجّل الدخول"}</button></div>
          <div className="auth-footer"><span>✦</span>خطوة صغيرة اليوم، قائدٌ ملهم غدًا.</div>
        </section>
        <aside className="auth-visual"><div className="visual-orbit orbit-one" /><div className="visual-orbit orbit-two" /><div className="visual-content"><span className="visual-star">✦</span><span className="eyebrow">رؤيةٌ تُثمر قادة</span><h2>نزرع الإيمان،<br />وننمي الإنسان.</h2><p>مساحة تربوية تجمعنا لنصنع أثرًا يبقى، ونضيء دروب الشباب نحو قيادةٍ واعية.</p><div className="visual-signature">ISHRAQA <span>·</span> إشراقة</div></div><div className="visual-sparkle sparkle-one">✧</div><div className="visual-sparkle sparkle-two">✦</div></aside>
      </main>
    );
  }

  return (
    <div className="app-shell">
      <Sidebar page={page} setPage={setPage} onLogout={logout} mobileOpen={mobileOpen} closeMobile={() => setMobileOpen(false)} role={user.role} ventingCount={ventingCount} />
      <main className="main-area">
        <Topbar user={user} title={titles[page]} onMenu={() => setMobileOpen(true)} onNavigate={navigateToAction} />
        {error && <div className="alert error-alert global-alert" role="alert">{error}<button onClick={() => setError("")}>إغلاق</button></div>}
        {page === "dashboard" && <Dashboard stats={stats} users={users} units={units} user={user} alerts={dropoutAlerts} phaseOne={phaseOne} onRefresh={refresh} onOpenHierarchy={() => setPage("organization")} ventingCount={ventingCount} onOpenVenting={() => setPage("venting")} />}
        {page === "venting" && <YouthVenting user={user} />}
        {page === "worship" && <DailyWorship user={user} records={worshipRecords} onSaved={refresh} />}
        {page === "field" && <FieldQuickCheckin user={user} units={units} users={users} meetings={meetings} />}
        {["compass", "academic", "responsibilities", "educator-followup"].includes(page) && (
          <PhaseThreeWorkspace
            page={page as "compass" | "academic" | "responsibilities" | "educator-followup"}
            user={user}
            users={users}
            worshipRecords={worshipRecords}
          />
        )}
        {page === "quran" && <QuranMutun user={user} users={users} />}
        {page === "curriculum" && <Curriculum user={user} users={users} />}
        {page === "schedule" && <Schedule user={user} units={units} />}
        {page === "organization" && <Organization units={units} users={users} actor={user} onRefresh={refresh} />}
        {page === "people" && <People users={users} units={units} stages={stages} role={user.role} onRefresh={refresh} />}
        {page === "pending-approvals" && <PendingApprovals />}
        {page === "sessions" && <Sessions user={user} units={units} users={users} domains={domains} meetings={meetings} attendance={attendance} onRefresh={refresh} />}
        {page === "evaluations" && <Evaluations users={users} domains={domains} evaluations={evaluations} onRefresh={refresh} />}
        {page === "leaderboard" && <Leaderboard leaderboard={leaderboard} points={points} users={users} units={units} onRefresh={refresh} />}
        {page === "zad" && <ZadDaily items={zadItems} completions={zadCompletions} resources={resources} onRefresh={refresh} />}
        {page === "content" && <ContentLibrary user={user} domains={domains} stages={stages} items={zadItems} resources={resources} onRefresh={refresh} />}
        {page === "reports" && <Reports units={units} />}
        {page === "parent" && <ParentPortal user={user} onUserUpdated={setUser} stages={stages} domains={domains} />}
        {["brotherhood", "rewards", "sharia-qa"].includes(page) && (
          <PhaseFourWorkspace
            page={page as "brotherhood" | "rewards" | "sharia-qa"}
            user={user}
            users={users}
            domains={domains}
            stages={stages}
          />
        )}
        {page === "family-links" && <LinkRequests user={user} onUserUpdated={setUser} />}
        {page === "parent-messages" && <ParentMessages users={users} />}
        {page === "certificates" && <Certificates role={user.role} users={users} />}
        {page === "bulk-import" && <BulkImport />}
        {page === "archive" && <Archive />}
        {page === "audit" && <AuditLogViewer />}
        <footer className="app-footer"><span>© إشراقة 2026</span><span>نُربي اليوم.. لنقود الغد <b>✦</b></span></footer>
      </main>
    </div>
  );
}
