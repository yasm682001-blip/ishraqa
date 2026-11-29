import { useEffect, useState } from "react";
import { loadParentMessages, loadStudentParents, sendParentMessage } from "../phase4Api";
import type { ParentMessage, ParentStudentLink, User } from "../types";

interface Props { users: User[]; }

export default function ParentMessages({ users }: Props) {
  const youth = users.filter((user) => user.role === "youth" && user.status === "active");
  const [studentId, setStudentId] = useState(youth[0]?.id ?? "");
  const [parents, setParents] = useState<ParentStudentLink[]>([]);
  const [parentId, setParentId] = useState("");
  const [messages, setMessages] = useState<ParentMessage[]>([]);
  const [draft, setDraft] = useState("");
  const [error, setError] = useState("");

  useEffect(() => {
    if (!studentId) {
      setParents([]);
      setParentId("");
      setMessages([]);
      return;
    }
    let active = true;
    void loadStudentParents(studentId).then((links) => {
      if (!active) return;
      setParents(links);
      setParentId((current) => links.some((item) => item.parent_id === current) ? current : links[0]?.parent_id ?? "");
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل أولياء الأمر");
    });
    return () => { active = false; };
  }, [studentId]);

  useEffect(() => {
    if (!studentId || !parentId) {
      setMessages([]);
      return;
    }
    let active = true;
    void loadParentMessages(studentId, parentId).then((items) => {
      if (active) {
        setMessages(items);
        setError("");
      }
    }).catch((cause: unknown) => {
      if (active) setError(cause instanceof Error ? cause.message : "تعذر تحميل المحادثة");
    });
    return () => { active = false; };
  }, [studentId, parentId]);

  async function submit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    if (!studentId || !parentId) return;
    try {
      const sent = await sendParentMessage({
        student_id: studentId,
        parent_id: parentId,
        message: draft.trim(),
        is_absence_request: false,
        absence_date: null,
      });
      setMessages((items) => [...items, sent]);
      setDraft("");
      setError("");
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر إرسال الرسالة");
    }
  }

  return (
    <div className="page-content">
      <section className="page-intro"><div><span className="eyebrow">تواصل تربوي مباشر</span><h2>رسائل أولياء الأمور</h2><p>تابع الاستئذانات والرسائل الواردة من أولياء الأمور ضمن مجموعتك.</p></div></section>
      {error && <div className="alert error-alert" role="alert">{error}</div>}
      {!youth.length ? <section className="panel empty-state"><span>✉</span><p>لا يوجد شباب ضمن نطاقك.</p></section> : (
        <section className="panel recent-panel educator-messages">
          <div className="message-filters">
            <label>الشاب<select value={studentId} onChange={(event) => setStudentId(event.target.value)}>{youth.map((student) => <option value={student.id} key={student.id}>{student.full_name}</option>)}</select></label>
            <label>ولي الأمر<select value={parentId} onChange={(event) => setParentId(event.target.value)}>{parents.map((parent) => <option key={parent.id} value={parent.parent_id}>{parent.relationship} · {parent.parent_id.slice(0, 8)}</option>)}</select></label>
          </div>
          <div className="message-thread">{messages.map((message) => (
            <article className={`message-bubble ${message.sender_id === localStorage.getItem("ishraqa_user_id") ? "message-outgoing" : ""}`} key={message.id}>
              {message.is_absence_request && <strong>استئذان مسبق · {message.absence_date ? new Date(message.absence_date).toLocaleDateString("ar") : ""}</strong>}
              <p>{message.message}</p><small>{new Date(message.created_at).toLocaleString("ar")}{message.sender_id === localStorage.getItem("ishraqa_user_id") && message.is_read ? " · تمت القراءة" : ""}</small>
            </article>
          ))}</div>
          {parents.length ? <form className="parent-message-form" onSubmit={(event) => void submit(event)}>
            <label>الرد<textarea value={draft} onChange={(event) => setDraft(event.target.value)} rows={3} maxLength={4000} required /></label>
            <button className="primary-button">إرسال الرد</button>
          </form> : <div className="empty-state"><p>لا يوجد ولي أمر مرتبط بهذا الشاب حتى الآن.</p></div>}
        </section>
      )}
    </div>
  );
}
