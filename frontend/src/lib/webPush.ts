import { ciamApi, WebPushSubscriptionItem } from "@/lib/api";

export interface PushEnvironmentDiagnostics {
  supported: boolean;
  isIos: boolean;
  isAndroid: boolean;
  isStandalone: boolean;
  isInAppBrowser: boolean;
  isIosNonSafari: boolean;
  permission: NotificationPermission | "unsupported";
}

type NavigatorWithBadge = Navigator & {
  setAppBadge?: (contents?: number) => Promise<void>;
  clearAppBadge?: () => Promise<void>;
  standalone?: boolean;
};

let cachedVapidInfo: { enabled: boolean; public_key: string; fetchedAt: number } | null = null;
let swRegistrationPromise: Promise<ServiceWorkerRegistration> | null = null;

export function isWebPushSupported(): boolean {
  if (typeof window === "undefined") return false;
  return (
    "serviceWorker" in navigator &&
    "PushManager" in window &&
    "Notification" in window &&
    window.isSecureContext
  );
}

export function getPushEnvironmentDiagnostics(): PushEnvironmentDiagnostics {
  if (typeof window === "undefined") {
    return {
      supported: false,
      isIos: false,
      isAndroid: false,
      isStandalone: false,
      isInAppBrowser: false,
      isIosNonSafari: false,
      permission: "unsupported",
    };
  }
  const ua = window.navigator.userAgent || "";
  const nav = window.navigator as NavigatorWithBadge;
  const isIos = /iPad|iPhone|iPod/.test(ua) || (ua.includes("Mac") && "ontouchend" in document);
  const isAndroid = /Android/i.test(ua);
  const isStandalone =
    Boolean(window.matchMedia?.("(display-mode: standalone)")?.matches) ||
    Boolean(nav.standalone);
  const isInAppBrowser = /Line\/|FBAN|FBAV|Instagram|MicroMessenger|Teams\/|; wv\)/i.test(ua);
  const isIosNonSafari = isIos && /CriOS|FxiOS|EdgiOS|OPiOS/i.test(ua);
  const permission: NotificationPermission | "unsupported" =
    "Notification" in window ? Notification.permission : "unsupported";

  return {
    supported: isWebPushSupported(),
    isIos,
    isAndroid,
    isStandalone,
    isInAppBrowser,
    isIosNonSafari,
    permission,
  };
}

export function isIosSafariWithoutPwa(): boolean {
  const diag = getPushEnvironmentDiagnostics();
  return diag.isIos && !diag.isStandalone;
}

export function updateAppBadge(unreadCount: number): void {
  if (typeof navigator === "undefined") return;
  const nav = navigator as NavigatorWithBadge;
  try {
    if (unreadCount > 0 && typeof nav.setAppBadge === "function") {
      void nav.setAppBadge(unreadCount).catch(() => {});
    } else if (unreadCount <= 0 && typeof nav.clearAppBadge === "function") {
      void nav.clearAppBadge().catch(() => {});
    }
  } catch {
    // ignore unsupported badge APIs
  }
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
  if (/EdgA|EdgiOS|Edg\//i.test(ua)) browser = "Edge";
  else if (/CriOS|Chrome\//i.test(ua)) browser = "Chrome";
  else if (/FxiOS|Firefox\//i.test(ua)) browser = "Firefox";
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

function arrayBuffersEqual(a: ArrayBuffer | null | undefined, b: Uint8Array): boolean {
  if (!a) return false;
  const viewA = new Uint8Array(a);
  if (viewA.byteLength !== b.byteLength) return false;
  for (let i = 0; i < viewA.byteLength; i++) {
    if (viewA[i] !== b[i]) return false;
  }
  return true;
}

export async function registerPushServiceWorker(): Promise<ServiceWorkerRegistration> {
  if (!isWebPushSupported()) {
    throw new Error("เบราว์เซอร์หรือบริบทนี้ยังไม่รองรับ PWA Web Push (ต้องใช้งานผ่าน HTTPS หรือ localhost)");
  }
  if (!swRegistrationPromise) {
    swRegistrationPromise = navigator.serviceWorker
      .register("/sw.js", { scope: "/" })
      .then(async (reg) => {
        await navigator.serviceWorker.ready;
        return reg;
      })
      .catch((err) => {
        swRegistrationPromise = null;
        throw err;
      });
  }
  return swRegistrationPromise;
}

async function getCachedVapidKey(): Promise<{ enabled: boolean; public_key: string }> {
  const now = Date.now();
  if (cachedVapidInfo && now - cachedVapidInfo.fetchedAt < 5 * 60 * 1000) {
    return { enabled: cachedVapidInfo.enabled, public_key: cachedVapidInfo.public_key };
  }
  const keyInfo = await ciamApi.getVapidPublicKey();
  cachedVapidInfo = {
    enabled: keyInfo.enabled,
    public_key: keyInfo.public_key,
    fetchedAt: now,
  };
  return keyInfo;
}

export async function prefetchWebPushResources(): Promise<void> {
  if (!isWebPushSupported()) return;
  try {
    void registerPushServiceWorker().catch(() => {});
    await getCachedVapidKey();
  } catch {
    // Best-effort prefetch
  }
}

export async function getExistingPushSubscription(): Promise<PushSubscription | null> {
  if (!isWebPushSupported()) return null;
  const reg = await navigator.serviceWorker.getRegistration("/");
  if (!reg) return null;
  return reg.pushManager.getSubscription();
}

export async function subscribeCurrentDevice(customLabel?: string): Promise<PushSubscription> {
  if (!isWebPushSupported()) {
    const diag = getPushEnvironmentDiagnostics();
    if (diag.isInAppBrowser) {
      throw new Error("กรุณาเปิดลิงก์ผ่าน Safari (iOS) หรือ Chrome (Android) แทนการเปิดในแอปแชท");
    }
    if (diag.isIos && !diag.isStandalone) {
      throw new Error("บน iPhone/iPad ต้องกด Share → Add to Home Screen และเปิดจากไอคอนหน้าโฮมก่อน");
    }
    throw new Error("อุปกรณ์หรือเบราว์เซอร์นี้ไม่รองรับ Web Push");
  }

  // Request permission IMMEDIATELY inside click handler before any network await (critical for iOS Safari PWA)
  let permission = Notification.permission;
  if (permission === "default") {
    permission = await Notification.requestPermission();
  }
  if (permission !== "granted") {
    throw new Error("ไม่ได้รับอนุญาตให้แสดงการแจ้งเตือน (กรุณาเปิดสิทธิ์ Notifications ในการตั้งค่าเบราว์เซอร์/มือถือ)");
  }

  const [keyInfo, reg] = await Promise.all([
    getCachedVapidKey(),
    registerPushServiceWorker(),
  ]);
  if (!keyInfo.enabled) {
    throw new Error("ระบบ PWA Web Push ถูกปิดใช้งานอยู่ในการตั้งค่าส่วนกลาง");
  }
  if (!keyInfo.public_key) {
    throw new Error("ไม่พบ VAPID Public Key จากเซิร์ฟเวอร์");
  }

  const appServerKey = urlBase64ToUint8Array(keyInfo.public_key);
  let sub = await reg.pushManager.getSubscription();
  if (sub && !arrayBuffersEqual(sub.options?.applicationServerKey, appServerKey)) {
    try {
      await sub.unsubscribe();
    } catch {
      // ignore stale unsubscribe error
    }
    sub = null;
  }

  if (!sub) {
    sub = await reg.pushManager.subscribe({
      userVisibleOnly: true,
      applicationServerKey: appServerKey,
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

export async function verifyAndSyncDeviceSubscription(
  serverSubs: WebPushSubscriptionItem[],
): Promise<{ isSubscribed: boolean; currentEndpoint: string | null }> {
  if (!isWebPushSupported() || Notification.permission !== "granted") {
    return { isSubscribed: false, currentEndpoint: null };
  }
  const localSub = await getExistingPushSubscription();
  if (!localSub) {
    return { isSubscribed: false, currentEndpoint: null };
  }
  const activeOnServer = serverSubs.some(
    (s) => s.is_active && s.endpoint === localSub.endpoint,
  );
  if (activeOnServer) {
    return { isSubscribed: true, currentEndpoint: localSub.endpoint };
  }

  // Local browser has a subscription missing/deactivated on server -> attempt silent re-registration
  try {
    const keyInfo = await getCachedVapidKey();
    const expectedKey = keyInfo.public_key ? urlBase64ToUint8Array(keyInfo.public_key) : null;
    if (expectedKey && !arrayBuffersEqual(localSub.options?.applicationServerKey, expectedKey)) {
      return { isSubscribed: false, currentEndpoint: null };
    }
    const json = localSub.toJSON();
    const p256dh = json.keys?.p256dh || "";
    const auth = json.keys?.auth || "";
    if (!p256dh || !auth) {
      return { isSubscribed: false, currentEndpoint: null };
    }
    await ciamApi.registerPushSubscription({
      endpoint: localSub.endpoint,
      keys: { p256dh, auth },
      device_label: detectDeviceLabel(),
      user_agent: navigator.userAgent,
    });
    return { isSubscribed: true, currentEndpoint: localSub.endpoint };
  } catch {
    return { isSubscribed: false, currentEndpoint: null };
  }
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
