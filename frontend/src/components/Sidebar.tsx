import React from 'react';
import { MessageCircleHeart } from "lucide-react";
import type { Role } from "../types";

export type Page =
  | "dashboard" | "worship" | "organization" | "people" | "sessions" | "evaluations" | "leaderboard"
  | "field" | "quran" | "curriculum" | "schedule"
  | "compass" | "academic" | "responsibilities" | "educator-followup"
  | "zad" | "content" | "reports" | "parent" | "family-links" | "parent-messages"
  | "brotherhood" | "rewards" | "sharia-qa" | "venting"
  | "certificates" | "bulk-import" | "archive" | "audit" | "pending-approvals";

interface Props {
  page: Page;
  setPage: (page: Page) => void;
  onLogout: () => void;
  mobileOpen: boolean;
  closeMobile: () => void;
  role: Role;
  ventingCount: number;
}

const items: { id: Page; label: string; icon: string }[] = [
  { id: "dashboard", label: "لوحة التحكم", icon: "▦" },
  { id: "worship", label: "دفتر الأعمال اليومية", icon: "☼" },
  { id: "sessions", label: "اللقاءات والحضور", icon: "✓" },
  { id: "field", label: "التسجيل الميداني", icon: "◉" },
  { id: "quran", label: "القرآن والمتون", icon: "۞" },
  { id: "curriculum", label: "المقررات والدروس", icon: "▤" },
  { id: "schedule", label: "التقويم الموحد", icon: "◷" },
  { id: "compass", label: "بوصلة المصلحين", icon: "✦" },
  { id: "academic", label: "التفوق الدراسي", icon: "▥" },
  { id: "responsibilities", label: "المسؤولية والتطور", icon: "⚑" },
  { id: "educator-followup", label: "متابعة المربي", icon: "◎" },
  { id: "evaluations", label: "التقييم الدوري", icon: "↗" },
  { id: "leaderboard", label: "النقاط ولوحة الشرف", icon: "★" },
  { id: "brotherhood", label: "الأخوة والصحبة", icon: "♡" },
  { id: "rewards", label: "الأوسمة والمكافآت", icon: "✧" },
  { id: "sharia-qa", label: "الأسئلة والمراجعة الشرعية", icon: "؟" },
  { id: "venting", label: "الفضفضة وأسئلة الشباب", icon: "♡" },
  { id: "organization", label: "الهيكل الإشرافي والمجموعات", icon: "⌘" },
  { id: "people", label: "الشباب والمربون", icon: "♧" },
  { id: "pending-approvals", label: "طلبات الانضمام", icon: "◷" },
  { id: "zad", label: "يومي في إشراقة", icon: "✦" },
  { id: "content", label: "زاد والمكتبة", icon: "▤" },
  { id: "reports", label: "التقارير والتحليلات", icon: "▥" },
  { id: "audit", label: "سجل التدقيق", icon: "◎" },
  { id: "parent", label: "بوابة ولي الأمر", icon: "⌂" },
  { id: "family-links", label: "طلبات ربط الأسرة", icon: "⌁" },
  { id: "parent-messages", label: "رسائل أولياء الأمور", icon: "✉" },
  { id: "certificates", label: "شهادات التقدير", icon: "❖" },
  { id: "bulk-import", label: "استيراد الشباب", icon: "⇧" },
  { id: "archive", label: "الأرشيف", icon: "▤" }
];

const MANAGERS: Role[] = ["super_admin", "general_supervisor", "sector_supervisor", "branch_supervisor", "educator"];

function visiblePages(role: Role): Page[] {
  if (role === "parent") return ["parent", "certificates"];
  if (role === "youth") return ["worship", "quran", "curriculum", "schedule", "compass", "academic", "responsibilities", "zad", "leaderboard", "brotherhood", "rewards", "sharia-qa", "venting", "family-links", "certificates"];
  if (role === "content_editor") return ["content"];
  if (role === "sharia_reviewer") return ["content", "sharia-qa"];
  if (role === "super_admin" || role === "general_supervisor") return items.map((item) => item.id);
  if (MANAGERS.includes(role)) return items.map((item) => item.id)
    .filter((page) => page !== "content" && page !== "zad" && page !== "parent" && page !== "family-links" && page !== "archive" && page !== "audit" && page !== "pending-approvals");
  return ["dashboard"];
}

export default function Sidebar({ page, setPage, onLogout, mobileOpen, closeMobile, role, ventingCount }: Props) {
  const pages = visiblePages(role);
  return (
    <>
      {mobileOpen && <button className="sidebar-backdrop" aria-label="إغلاق القائمة" onClick={closeMobile} />}
      <aside className={`sidebar ${mobileOpen ? "sidebar-open" : ""}`}>
        <div className="brand">
          <div className="brand-mark">إ</div>
          <div><strong>إشراقة</strong><small>بناءٌ.. وتمكين</small></div>
        </div>
        <div className="nav-caption">القائمة الرئيسية</div>
        <nav>
          {items.filter((item) => pages.includes(item.id)).map((item) => (
            <button key={item.id} className={`nav-item ${page === item.id ? "nav-active" : ""}`} onClick={() => { setPage(item.id); closeMobile(); }}>
              <span className="nav-icon">{item.id === "venting" ? <MessageCircleHeart size={16} /> : item.icon}</span>{item.label}
              {item.id === "venting" && ventingCount > 0 && <span className="nav-count">{ventingCount.toLocaleString("ar")}</span>}
              {page === item.id && <span className="nav-marker" />}
            </button>
          ))}
        </nav>
        <div className="sidebar-bottom">
          <div className="sidebar-note"><span>✦</span><p>خطوة صغيرة اليوم،<br />قائدٌ ملهم غدًا.</p></div>
          <button className="nav-item logout-button" onClick={onLogout}><span className="nav-icon">↪</span>تسجيل الخروج</button>
        </div>
      </aside>
    </>
  );
}
