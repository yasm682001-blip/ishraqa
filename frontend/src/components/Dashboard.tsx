import React from 'react';
import { MessageCircleHeart } from "lucide-react";
import type { DashboardStats, PhaseOneDashboard, Unit, User } from "../types";
import DropoutCard from "./DropoutCard";
import type { DropoutAlert } from "../types";

interface Props {
  stats: DashboardStats;
  users: User[];
  alerts: DropoutAlert[];
  phaseOne: PhaseOneDashboard;
  user: User;
  units: Unit[];
  onRefresh: () => Promise<void>;
  onOpenHierarchy: () => void;
  ventingCount: number;
  onOpenVenting: () => void;
}

const scopeTitles: Partial<Record<User["role"], string>> = {
  super_admin: "إشراف المنظومة",
  general_supervisor: "الإشراف العام",
  sector_supervisor: "إشراف القطاع",
  branch_supervisor: "إشراف الشعبة",
  educator: "إشراف المجموعة",
};

export default function Dashboard({ stats, users, alerts, phaseOne, user, units, onRefresh, onOpenHierarchy, ventingCount, onOpenVenting }: Props) {
  const cards = [
    { title: "إجمالي الشباب", value: stats.youth_total, icon: "♧", tint: "mint", note: "ضمن نطاق صلاحيتك" },
    { title: "المربون", value: stats.educators_total, icon: "✧", tint: "blue", note: "يعملون على بناء القادة" },
    { title: "المجموعات", value: units.filter((unit) => unit.unit_type === "group").length, icon: "♧", tint: "mint", note: "ضمن نطاق إشرافك" },
    { title: "الوحدات التنظيمية", value: stats.units_total, icon: "⌘", tint: "amber", note: "قطاع وشعبة ومجموعة" },
    { title: "المراحل التربوية", value: stats.stages_total, icon: "◷", tint: "violet", note: "مسارات النمو والتعلم" }
  ];
  const recent = [...users].sort((a, b) => b.created_at.localeCompare(a.created_at)).slice(0, 5);
  const scopeUnit = units.find((unit) => unit.id === user.unit_id);

  return (
    <div className="page-content">
      <section className="welcome-panel">
        <div>
          <span className="eyebrow">رحلة صناعة الأثر</span>
          <h2>كل شاب.. بذرةُ إشراقة</h2>
          <p>تابع نمو مجتمعك التربوي، واصنع مساحةً أوسع للإلهام والإنجاز.</p>
          <div className="dashboard-scope"><span>{scopeTitles[user.role] ?? "نطاقك الحالي"}{scopeUnit ? ` · ${scopeUnit.name}` : ""}</span><button onClick={onOpenHierarchy}>عرض الهيكل الإشرافي ←</button></div>
        </div>
        <div className="welcome-sun" aria-hidden="true">✦</div>
      </section>
      <section className="stats-grid">
        {cards.map((card) => (
          <article className="stat-card" key={card.title}>
            <div className={`stat-icon ${card.tint}`}>{card.icon}</div>
            <span className="stat-title">{card.title}</span>
            <strong className="stat-value">{card.value.toLocaleString("ar")}</strong>
            <span className="stat-note">{card.note}</span>
          </article>
        ))}
      </section>
      <section className="phase-one-highlights">
        <article className="panel worship-summary-card">
          <div className="section-heading">
            <div><span className="eyebrow">عبادات اليوم</span><h2>مؤشر الثبات</h2></div>
            <span className="summary-percent">{phaseOne.worship.completion_rate}٪</span>
          </div>
          <div className="summary-meter"><i style={{ width: `${phaseOne.worship.completion_rate}%` }} /></div>
          <p>سُجلت {phaseOne.worship.prayers_recorded} من {phaseOne.worship.prayer_total} صلوات، و{phaseOne.worship.deeds_done} من {phaseOne.worship.deeds_total} أعمال يومية ضمن نطاق العرض.</p>
        </article>
        <article className="panel compass-summary-card">
          <div className="section-heading"><div><span className="eyebrow">صالحٌ في نفسه، مُصلِحٌ لغيره</span><h2>بوصلة المصلحين</h2></div><span className="compass-mark">✦</span></div>
          <div className="compass-counts">
            <div><strong>{phaseOne.compass.self_righteousness.toLocaleString("ar")}</strong><span>خطوات بناء الذات</span></div>
            <div><strong>{phaseOne.compass.reforming_others.toLocaleString("ar")}</strong><span>مبادرات الإصلاح</span></div>
          </div>
          {phaseOne.compass.recent.length > 0 && <ul className="compass-recent">{phaseOne.compass.recent.slice(0, 3).map((item) => <li key={item.id}><span>{item.title}</span><time>{new Date(`${item.log_date}T12:00:00`).toLocaleDateString("ar")}</time></li>)}</ul>}
        </article>
      </section>
      {["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"].includes(user.role) && (
        <button className="panel venting-dashboard-link" type="button" onClick={onOpenVenting}>
          <span className="venting-dashboard-icon"><MessageCircleHeart size={20} /></span>
          <span className="venting-dashboard-copy"><strong>صندوق فضفضة الشباب</strong><small>رسائل خاصة تحتاج إلى استماع ومتابعة هادئة</small></span>
          <span className="venting-dashboard-count">{ventingCount.toLocaleString("ar")} بانتظار الرد</span>
          <span className="venting-dashboard-arrow">←</span>
        </button>
      )}
      <section className="panel upcoming-events">
        <div className="section-heading"><div><span className="eyebrow">التقويم الموحد</span><h2>المواعيد القادمة</h2></div><span className="soft-pill">{phaseOne.upcoming_events.length} مواعيد</span></div>
        {phaseOne.upcoming_events.length ? <div className="event-list">{phaseOne.upcoming_events.map((event) => (
          <article className="event-row" key={event.id}>
            <span className="event-date">{new Date(event.start_time).toLocaleDateString("ar", { day: "numeric", month: "short" })}</span>
            <div><strong>{event.title}</strong><small>{new Date(event.start_time).toLocaleTimeString("ar", { hour: "2-digit", minute: "2-digit" })} · {event.event_type}</small></div>
            {event.is_exam_period && <span className="soft-pill">فترة اختبارات</span>}
          </article>
        ))}</div> : <div className="empty-state"><p>لا توجد مواعيد قادمة ضمن نطاقك حاليًا.</p></div>}
      </section>
      <section className="panel recent-panel">
        <div className="section-heading"><div><span className="eyebrow">آخر المنضمين</span><h2>أعضاء مجتمع إشراقة</h2></div><span className="soft-pill">{users.length} عضو</span></div>
        {recent.length ? (
          <div className="table-scroll">
            <table><thead><tr><th>الاسم</th><th>البريد الإلكتروني</th><th>الدور</th><th>تاريخ الانضمام</th></tr></thead>
              <tbody>{recent.map((user) => <tr key={user.id}><td><div className="table-person"><span className="mini-avatar">{user.full_name.slice(0, 1)}</span>{user.full_name}</div></td><td dir="ltr">{user.email}</td><td><span className="role-pill">{user.role === "youth" ? "شاب" : "مربي"}</span></td><td>{new Date(user.created_at).toLocaleDateString("ar")}</td></tr>)}</tbody>
            </table>
          </div>
        ) : <div className="empty-state"><span>♧</span><p>لا يوجد أعضاء بعد. ابدأ بإضافة أول عضو إلى مجتمعك.</p></div>}
      </section>
      <DropoutCard alerts={alerts} users={users} onRefresh={onRefresh} />
    </div>
  );
}
