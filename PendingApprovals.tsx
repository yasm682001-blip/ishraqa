import { useCallback, useEffect, useState } from "react";
import { approvePendingUser, loadPendingUsers } from "../api";
import type { PendingUser } from "../types";

export default function PendingApprovals() {
  const [users, setUsers] = useState<PendingUser[]>([]);
  const [busyId, setBusyId] = useState("");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  const refresh = useCallback(async () => {
    try {
      setUsers(await loadPendingUsers());
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحميل طلبات الانضمام");
    }
  }, []);

  useEffect(() => { void refresh(); }, [refresh]);

  async function approve(user: PendingUser) {
    setBusyId(user.id);
    setError("");
    setNotice("");
    try {
      await approvePendingUser(user.id);
      setUsers((current) => current.filter((entry) => entry.id !== user.id));
      setNotice(navigator.onLine
        ? "تم اعتماد الحساب. سيُنشأ الربط الأسري تلقائيًا عند تطابق الرقم."
        : "سُجل الاعتماد على هذا الجهاز وسيُزامن تلقائيًا عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر اعتماد الحساب");
    } finally {
      setBusyId("");
    }
  }

  return (
    <div className="page-content">
      <section className="page-intro"><div><span className="eyebrow">مراجعة آمنة قبل التفعيل</span><h2>طلبات الانضمام</h2><p>لا يمكن للحسابات الجديدة تسجيل الدخول قبل اعتمادها من الإدارة العليا.</p></div><span className="soft-pill">{users.length} طلب</span></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className="alert success-alert" role="status">{notice}</div>}
      <section className="panel recent-panel">
        {users.length ? users.map((user) => (
          <article className="link-request-row" key={user.id}>
            <div>
              <strong>{user.full_name}</strong>
              <small>{user.role === "youth" ? "شاب" : "ولي أمر"} · <span dir="ltr">{user.email}</span></small>
              {user.role === "youth" && <small>رقم ولي الأمر: <b dir="ltr">{user.guardian_phone || "لم يُسجل"}</b></small>}
              {user.role === "parent" && <small>رقم الموبايل: <b dir="ltr">{user.phone || "لم يُسجل"}</b></small>}
              {user.role === "youth" && user.matching_parent_account && (
                <span className="success-pill">حساب ولي الأمر مسجّل — سيتم الربط تلقائيًا عند القبول</span>
              )}
            </div>
            <button className="primary-button" disabled={busyId === user.id} onClick={() => void approve(user)}>
              {busyId === user.id ? "جارٍ الاعتماد..." : "اعتماد الحساب"}
            </button>
          </article>
        )) : <div className="empty-state"><span>✓</span><p>لا توجد طلبات انضمام معلقة.</p></div>}
      </section>
    </div>
  );
}
