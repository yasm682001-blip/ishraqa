import { useEffect, useState } from "react";
import { updateMyContacts } from "../api";
import { decideParentLink, loadLinkRequests } from "../phase4Api";
import type { ParentStudentLink, User } from "../types";

interface Props { user: User; onUserUpdated: (user: User) => void; }

export default function LinkRequests({ user, onUserUpdated }: Props) {
  const [requests, setRequests] = useState<ParentStudentLink[]>([]);
  const [guardianPhone, setGuardianPhone] = useState(user.guardian_phone ?? "");
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");

  async function refresh() {
    try {
      setRequests(await loadLinkRequests());
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحميل طلبات الربط");
    }
  }

  useEffect(() => { void refresh(); }, []);

  async function decide(id: string, status: "active" | "archived") {
    try {
      await decideParentLink(id, status);
      await refresh();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحديث طلب الربط");
    }
  }

  async function saveGuardianPhone(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setError("");
    setNotice("");
    try {
      const updated = await updateMyContacts({ guardian_phone: guardianPhone });
      onUserUpdated(updated);
      setGuardianPhone(updated.guardian_phone ?? "");
      setNotice(navigator.onLine ? "تم تحديث رقم ولي الأمر." : "حُفظ الرقم على الجهاز وسيُزامن عند عودة الاتصال.");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر تحديث رقم ولي الأمر");
    }
  }

  return (
    <div className="page-content">
      <section className="page-intro"><div><span className="eyebrow">موافقتك أساس المتابعة</span><h2>طلبات ربط ولي الأمر</h2><p>راجع طلبات الربط برمزك ووافق على متابعة ولي أمرك لبياناتك.</p></div></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {notice && <div className="alert success-alert" role="status">{notice}</div>}
      <section className="panel form-panel">
        <form className="parent-link-form" onSubmit={(event) => void saveGuardianPhone(event)}>
          <label>رقم موبايل ولي الأمر<input type="tel" inputMode="tel" dir="ltr" value={guardianPhone} onChange={(event) => setGuardianPhone(event.target.value)} placeholder="مثال: 01012345678" /></label>
          <button className="primary-button">حفظ رقم ولي الأمر</button>
          <span className={requests.some((request) => request.status === "active") ? "success-pill" : "soft-pill"}>
            {requests.some((request) => request.status === "active") ? "الحسابان مربوطان" : "لم يتم الربط بعد"}
          </span>
        </form>
      </section>
      <section className="panel recent-panel">
        {requests.length ? requests.map((request) => (
          <article className="link-request-row" key={request.id}>
            <div><strong>{request.status === "active" ? "ربط معتمد مع " : "طلب من "}{request.parent_name ?? "ولي أمر"}</strong><small>صلة القرابة: {request.relationship} · {new Date(request.created_at).toLocaleDateString("ar")}</small></div>
            {request.status === "pending"
              ? <div className="content-row-actions">
                <button className="primary-button" onClick={() => void decide(request.id, "active")}>موافقة</button>
                <button className="reject-button" onClick={() => void decide(request.id, "archived")}>رفض</button>
              </div>
              : <span className="success-pill">متابعة معتمدة</span>}
          </article>
        )) : <div className="empty-state"><span>⌁</span><p>لا توجد طلبات ربط معلقة.</p></div>}
      </section>
    </div>
  );
}
