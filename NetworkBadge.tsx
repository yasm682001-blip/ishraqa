import { useEffect, useState } from "react";
import { subscribeSync } from "../offline/syncEngine";

export default function NetworkBadge() {
  const [online, setOnline] = useState(navigator.onLine);
  const [pending, setPending] = useState(0);
  const [syncing, setSyncing] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    const onlineHandler = () => setOnline(navigator.onLine);
    window.addEventListener("online", onlineHandler);
    window.addEventListener("offline", onlineHandler);
    const unsubscribe = subscribeSync((count, active, syncError) => {
      setPending(count);
      setSyncing(active);
      setError(syncError);
    });
    return () => {
      window.removeEventListener("online", onlineHandler);
      window.removeEventListener("offline", onlineHandler);
      unsubscribe();
    };
  }, []);

  const label = error
    ? `تعذرت المزامنة · ${pending} معلّق`
    : syncing ? "جارٍ المزامنة" : online ? (pending ? `متصل · ${pending} معلّق` : "متصل ومُزامَن") : `وضع بلا إنترنت · ${pending} معلّق`;
  return (
    <span className={`network-badge ${error ? "has-sync-error" : online ? "is-online" : "is-offline"}`} title={error ?? label} role="status">
      <i />{label}
    </span>
  );
}
