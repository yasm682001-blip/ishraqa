import { useEffect, useMemo, useState } from "react";
import { BookOpen, Check, Circle, Moon, Sun } from "lucide-react";
import { newDailyWorshipDraft, prayerStatusLabel, saveDailyWorship } from "../phase1Api";
import type { DailyWorshipRecord, PrayerStatus, User } from "../types";

interface Props {
  user: User;
  records: DailyWorshipRecord[];
  onSaved: () => Promise<void>;
}

const prayers: Array<{ key: "fajr" | "dhuhr" | "asr" | "maghrib" | "isha"; label: string }> = [
  { key: "fajr", label: "الفجر" },
  { key: "dhuhr", label: "الظهر" },
  { key: "asr", label: "العصر" },
  { key: "maghrib", label: "المغرب" },
  { key: "isha", label: "العشاء" },
];

const prayerOptions: PrayerStatus[] = ["mosque", "on_time", "late", "missed"];
const prayerLabels: Record<PrayerStatus, string> = {
  mosque: "في المسجد",
  on_time: "في الوقت",
  late: "متأخر",
  missed: "قضاء",
};

const deeds = [
  { key: "duha", label: "صلاة الضحى", icon: Sun },
  { key: "rawatib", label: "السنن الرواتب", icon: Check },
  { key: "witr_qiyam", label: "الوتر وقيام الليل", icon: Moon },
  { key: "morning_adhkar", label: "أذكار الصباح", icon: Sun },
  { key: "evening_adhkar", label: "أذكار المساء", icon: Moon },
] as const;

function localDate(value: Date): string {
  const month = String(value.getMonth() + 1).padStart(2, "0");
  const day = String(value.getDate()).padStart(2, "0");
  return `${value.getFullYear()}-${month}-${day}`;
}

export default function DailyWorship({ user, records, onSaved }: Props) {
  const today = localDate(new Date());
  const initialRecord = useMemo(
    () => records.find((item) => item.user_id === user.id && item.log_date === today),
    [records, today, user.id],
  );
  const [record, setRecord] = useState<DailyWorshipRecord | undefined>(initialRecord);
  const [quranWird, setQuranWird] = useState(initialRecord?.quran_wird ?? "");
  const [reflection, setReflection] = useState(initialRecord?.private_reflection ?? "");
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState("");
  const [savedLabel, setSavedLabel] = useState("تُحفظ كل خطوة تلقائيًا");

  useEffect(() => {
    setRecord(initialRecord);
    setQuranWird(initialRecord?.quran_wird ?? "");
    setReflection(initialRecord?.private_reflection ?? "");
  }, [initialRecord]);

  async function savePatch(patch: Partial<DailyWorshipRecord>, key: string) {
    const draft = { ...newDailyWorshipDraft(today, record), ...patch, log_date: today };
    const optimistic: DailyWorshipRecord = {
      ...record,
      ...draft,
      id: draft.id ?? crypto.randomUUID(),
      user_id: user.id,
      custom_deeds: draft.custom_deeds ?? [],
      private_reflection: draft.private_reflection ?? null,
      share_with_mentor: draft.share_with_mentor ?? false,
      sync_version: record?.sync_version ?? 1,
      updated_at: new Date().toISOString(),
      status: "active",
      cache_owner_id: user.id,
    };
    setRecord(optimistic);
    setBusy(key);
    setError("");
    try {
      const saved = await saveDailyWorship(user, { ...draft, id: optimistic.id }, record);
      setRecord(saved);
      setSavedLabel(navigator.onLine ? "حُفظت التغييرات" : "حُفظت على الجهاز، وستُزامَن عند الاتصال");
      await onSaved();
    } catch (cause) {
      setError(cause instanceof Error ? cause.message : "تعذر حفظ العمل اليومي");
    } finally {
      setBusy(null);
    }
  }

  const prayersDone = record ? prayers.filter(({ key }) => record[key] !== "missed").length : 0;
  const deedsDone = record ? deeds.filter(({ key }) => record[key]).length : 0;
  const progress = Math.round(((prayersDone + deedsDone) / 10) * 100);

  return (
    <div className="page-content worship-page">
      <section className="worship-hero">
        <div>
          <span className="eyebrow">صالحٌ في نفسه، مُصلِحٌ لغيره</span>
          <h2>دفتر المحاسبة والأعمال اليومية</h2>
          <p>خطوات صادقة، تحفظها إشراقة على جهازك وتزامنها عند عودة الاتصال.</p>
        </div>
        <div className="worship-progress" aria-label={`إنجاز اليوم ${progress}%`}>
          <strong>{progress}٪</strong><span>إنجاز اليوم</span>
        </div>
      </section>

      {error && <div className="alert error-alert" role="alert">{error}</div>}
      <div className="worship-save-state" role="status">
        <span className={busy ? "saving-dot" : "saved-dot"} />
        {busy ? "جارٍ حفظ التغيير..." : savedLabel}
        <time>{new Date(`${today}T12:00:00`).toLocaleDateString("ar", { weekday: "long", day: "numeric", month: "long" })}</time>
      </div>

      <section className="panel worship-panel">
        <div className="section-heading">
          <div><span className="eyebrow">الصلوات الخمس</span><h2>صلاتي صلةٌ وطمأنينة</h2></div>
          <span className="soft-pill">{prayersDone} من 5</span>
        </div>
        <div className="prayer-list">
          {prayers.map(({ key, label }) => (
            <article className="prayer-row" key={key}>
              <strong>{label}</strong>
              <div className="prayer-options" role="group" aria-label={`حالة صلاة ${label}`}>
                {prayerOptions.map((option) => (
                  <button
                    key={option}
                    className={`prayer-choice ${record?.[key] === option ? `prayer-selected prayer-${option}` : ""}`}
                    aria-pressed={record?.[key] === option}
                    disabled={busy !== null}
                    onClick={() => void savePatch({ [key]: option }, key)}
                  >{prayerLabels[option]}</button>
                ))}
              </div>
              <span className="prayer-current">{record ? prayerStatusLabel(record[key]) : "لم تُسجل"}</span>
            </article>
          ))}
        </div>
      </section>

      <section className="panel worship-panel">
        <div className="section-heading">
          <div><span className="eyebrow">نوافل وأذكار</span><h2>زادٌ يثبت القلب</h2></div>
          <span className="soft-pill">{deedsDone} من 5</span>
        </div>
        <div className="deed-grid">
          {deeds.map(({ key, label, icon: Icon }) => {
            const checked = Boolean(record?.[key]);
            return (
              <button
                key={key}
                className={`deed-toggle ${checked ? "deed-complete" : ""}`}
                aria-pressed={checked}
                disabled={busy !== null}
                onClick={() => void savePatch({ [key]: !checked }, key)}
              >
                <span className="deed-icon"><Icon size={20} /></span>
                <span>{label}</span>
                {checked ? <Check size={18} /> : <Circle size={18} />}
              </button>
            );
          })}
        </div>
      </section>

      <section className="panel worship-panel">
        <div className="section-heading">
          <div><span className="eyebrow">وردٌ وعهد</span><h2>مساحة خاصة للمراجعة</h2></div>
          <BookOpen size={22} />
        </div>
        <div className="worship-notes">
          <label>ورد القرآن<textarea value={quranWird} onChange={(event) => setQuranWird(event.target.value)} placeholder="مثال: قراءة صفحتين بتدبر" rows={2} /></label>
          <label>تأمل خاص<input value={reflection} onChange={(event) => setReflection(event.target.value)} placeholder="ما العمل الذي تحب أن تحافظ عليه؟" /></label>
          <label className="share-checkbox"><input type="checkbox" checked={record?.share_with_mentor ?? false} onChange={(event) => void savePatch({ share_with_mentor: event.target.checked }, "share")} /> أسمح للمربي بالاطلاع على هذا التأمل</label>
          <button className="primary-button" disabled={busy !== null} onClick={() => void savePatch({
            quran_wird: quranWird.trim() || null,
            private_reflection: reflection.trim() || null,
          }, "notes")}>حفظ الورد والتأمل</button>
        </div>
      </section>
      <p className="worship-privacy">تأملك خاص ولا يراه المربي إلا إذا اخترت مشاركته.</p>
    </div>
  );
}
