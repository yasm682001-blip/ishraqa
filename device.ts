const deviceIdKey = "ishraqa_device_id";

export function deviceHeaders(): Record<string, string> {
  let deviceId = localStorage.getItem(deviceIdKey);
  if (!deviceId) {
    deviceId = globalThis.crypto?.randomUUID?.()
      ?? `device-${Date.now()}-${Math.random().toString(36).slice(2)}`;
    localStorage.setItem(deviceIdKey, deviceId);
  }
  return { "X-Device-Id": deviceId };
}
