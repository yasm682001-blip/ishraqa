import { useEffect, useRef, useState } from "react";
import { loadNotifications, markAllNotificationsRead, markNotificationRead } from "../phase4Api";
import type { AppNotification } from "../types";
import type { User } from "../types";
import NetworkBadge from "./NetworkBadge";

interface Props {
  user: User;
  title: string;
  onMenu: () => void;
  onNavigate: (actionUrl: string | null) => void;
}

const roleLabels: Record<string, string> = {
  super_admin: "مشرف عام",
  general_supervisor: "مشرف عام",
  sector_supervisor: "مشرف قطاع",
  branch_supervisor: "مشرف شعبة",
  educator: "مربي مجموعة",
  content_editor: "محرر محتوى",
  sharia_reviewer: "مراجع تربوي",
  youth: "شاب",
  parent: "ولي أمر"
};

export default function Topbar({ user, title, onMenu, onNavigate }: Props) {
  const [notifications, setNotifications] = useState<AppNotification[]>([]);
  const [open, setOpen] = useState(false);
  const [error, setError] = useState("");
  const notificationRef = useRef<HTMLDivElement>(null);
  const unread = notifications.filter((notification) => !notification.is_read).length;

  useEffect(() => {
    let active = true;
    const refresh = async () => {
      try {
        const items = await loadNotifications();
        if (active) {
          setNotifications(items);
          setError("");
        }
      } catch (cause) {
        if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل الإشعارات");
      }
    };
    void refresh();
    const timer = window.setInterval(() => void refresh(), 60_000);
    return () => {
      active = false;
      window.clearInterval(timer);
    };
  }, [user.id]);

  useEffect(() => {
    function closeOutside(event: MouseEvent) {
      if (notificationRef.current && !notificationRef.current.contains(event.target as Node)) setOpen(false);
    }
    document.addEventListener("mousedown", closeOutside);
    return () => document.removeEventListener("mousedown", closeOutside);
  }, []);

  async function markAllRead() {
    try {
      await markAllNotificationsRead();
      setNotifications((items) => items.map((item) => ({ ...item, is_read: true })));
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحديث الإشعارات");
    }
  }

  async function openNotification(notification: AppNotification) {
    if (!notification.is_read) {
      try {
        const updated = await markNotificationRead(notification.id);
        setNotifications((items) => items.map((item) => item.id === updated.id ? updated : item));
      } catch (cause) {
        setError(cause instanceof Error ? cause.message : "تعذر تحديث الإشعار");
      }
    }
    setOpen(false);
    onNavigate(notification.action_url);
  }

  return (
    <header className="topbar">
      <div className="topbar-heading">
        <button className="menu-button" onClick={onMenu} aria-label="فتح القائمة">☰</button>
        <div><small>مرحبًا بك في إشراقة</small><h1>{title}</h1></div>
      </div>
      <div className="topbar-actions">
        <NetworkBadge />
        <div className="notification-wrap" ref={notificationRef}>
          <button className={`notification-bell ${open ? "notification-active" : ""}`} aria-label={`الإشعارات، غير المقروء ${unread}`} aria-expanded={open} onClick={() => setOpen((value) => !value)}>
            <span aria-hidden="true">🔔</span>{unread > 0 && <b>{unread > 99 ? "99+" : unread}</b>}
          </button>
          {open && <section className="notification-menu" aria-label="مركز الإشعارات">
            <div className="notification-menu-heading"><div><strong>الإشعارات</strong><small>{unread} غير مقروء</small></div><button className="text-button" disabled={!unread} onClick={() => void markAllRead()}>تحديد الكل كمقروء</button></div>
            {error && <p className="notification-error" role="alert">{error}</p>}
            <div className="notification-list">{notifications.length ? notifications.map((item) => (
              <button key={item.id} className={`notification-item ${item.is_read ? "" : "notification-unread"}`} onClick={() => void openNotification(item)}>
                <span className="notification-dot" /><span className="notification-copy"><strong>{item.title}</strong><small>{item.message}</small><time>{new Date(item.created_at).toLocaleString("ar")}</time></span>
              </button>
            )) : <p className="notification-empty">لا توجد إشعارات جديدة.</p>}</div>
          </section>}
        </div>
        <div className="profile-chip">
          <div className="avatar">{user.full_name.slice(0, 1)}</div>
          <div className="profile-info"><strong>{user.full_name}</strong><small>{roleLabels[user.role] ?? user.role}</small></div>
        </div>
      </div>
    </header>
  );
}
