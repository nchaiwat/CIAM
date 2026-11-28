import { ciamApi } from "@/lib/api";

export function isWebPushSupported(): boolean {
  if (typeof window === "undefined") return false;
  return (
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window &&
    window.isSecureContext
  );
}

export function isIosSafariWithoutPwa(): boolean {
  if (typeof window === "undefined") return false;
  const ua = window.navigator.userAgent || "";
  const isIos = /iPad|iPhone|iPod/.test(ua) || (ua.includes("Mac") && "ontouchend" in document);
  const isStandalone =
    window.matchMedia?.("(display-mode: standalone)")?.matches ||
    Boolean((window.navigator as any).standalone);
  return isIos && !isStandalone;
}

export function detectDeviceLabel(): string {
  if (typeof window === "undefined") return "Browser Device";
  const ua = window.navigator.userAgent || "";
  let os = "Desktop";
  if (/iPhone|iPad|iPod/i.test(ua)) os = "iOS";
  else if (/Android/i.test(ua)) os = "Android";
  else if (/Windows/i.test(ua)) os = "Windows";
  else if (/Macintosh|Mac OS/i.test(ua)) os = "macOS";
  else if (/Linux/i.test(ua)) os = "Linux";

  let browser = "Browser";
  if (/Edg\//i.test(ua)) browser = "Edge";
  else if (/Chrome\//i.test(ua)) browser = "Chrome";
  else if (/Firefox\//i.test(ua)) browser = "Firefox";
  else if (/Safari\//i.test(ua)) browser = "Safari";

  return `${browser} on ${os}`;
}

export function urlBase64ToUint8Array(base64String: string): Uint8Array<ArrayBuffer> {
  const padding = "=".repeat((4 - (base64String.length % 4)) % 4);
  const base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
  const rawData = window.atob(base64);
  const buffer = new ArrayBuffer(rawData.length);
  const outputArray = new Uint8Array(buffer);
  for (let i = 0; i < rawData.length; ++i) {
    outputArray[i] = rawData.charCodeAt(i);
  }
  return outputArray;
}

export async function registerPushServiceWorker(): Promise<ServiceWorkerRegistration> {
  if (!isWebPushSupported()) {
    throw new Error("เบราว์เซอร์หรือบริบทนี้ยังไม่รองรับ PWA Web Push (ต้องใช้งานผ่าน HTTPS หรือ localhost)");
  }
  const reg = await navigator.serviceWorker.register("/sw.js", { scope: "/" });
  await navigator.serviceWorker.ready;
  return reg;
}

export async function getExistingPushSubscription(): Promise<PushSubscription | null> {
  if (!isWebPushSupported()) return null;
  const reg = await navigator.serviceWorker.getRegistration("/");
  if (!reg) return null;
  return reg.pushManager.getSubscription();
}

export async function subscribeCurrentDevice(customLabel?: string): Promise<PushSubscription> {
  if (!isWebPushSupported()) {
    throw new Error("อุปกรณ์หรือเบราว์เซอร์นี้ไม่รองรับ Web Push");
  }

  let permission = Notification.permission;
  if (permission === "default") {
    permission = await Notification.requestPermission();
  }
  if (permission !== "granted") {
    throw new Error("ไม่ได้รับอนุญาตให้แสดงการแจ้งเตือน (กรุณาเปิดสิทธิ์ Notifications ในเบราว์เซอร์)");
  }

  const keyInfo = await ciamApi.getVapidPublicKey();
  if (!keyInfo.enabled) {
    throw new Error("ระบบ PWA Web Push ถูกปิดใช้งานอยู่ในการตั้งค่าส่วนกลาง");
  }
  if (!keyInfo.public_key) {
    throw new Error("ไม่พบ VAPID Public Key จากเซิร์ฟเวอร์");
  }

  const reg = await registerPushServiceWorker();
  let sub = await reg.pushManager.getSubscription();
  if (!sub) {
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: urlBase64ToUint8Array(keyInfo.public_key),
    });
  }

  const json = sub.toJSON();
  const p256dh = json.keys?.p256dh || "";
  const auth = json.keys?.auth || "";
  if (!p256dh || !auth) {
    throw new Error("ไม่สามารถอ่านกุญแจเข้ารหัสจากเบราว์เซอร์ได้");
  }

  await ciamApi.registerPushSubscription({
    endpoint: sub.endpoint,
    keys: { p256dh, auth },
    device_label: customLabel || detectDeviceLabel(),
    user_agent: navigator.userAgent,
  });

  return sub;
}

export async function unsubscribeCurrentDevice(): Promise<boolean> {
  const sub = await getExistingPushSubscription();
  if (!sub) return false;
  const endpoint = sub.endpoint;
  try {
    await ciamApi.deletePushSubscription(endpoint);
  } catch (err) {
    console.warn("Backend push unsubscribe warning:", err);
  }
  return sub.unsubscribe();
}
