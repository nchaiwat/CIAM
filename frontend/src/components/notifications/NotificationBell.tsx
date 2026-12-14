"use client";

import React, { useEffect, useRef, useState } from "react";
import { useRouter } from "next/navigation";
import {
  Bell,
  BellOff,
  BellRing,
  CheckCheck,
  ExternalLink,
  Info,
  Loader2,
  Send,
  Smartphone,
  AlertTriangle,
  CheckCircle2,
  Trash2,
  XCircle,
} from "lucide-react";
import { ciamApi, InAppNotificationItem, WebPushSubscriptionItem } from "@/lib/api";
import {
  getPushEnvironmentDiagnostics,
  isIosSafariWithoutPwa,
  isWebPushSupported,
  prefetchWebPushResources,
  PushEnvironmentDiagnostics,
  subscribeCurrentDevice,
  unsubscribeCurrentDevice,
  updateAppBadge,
  verifyAndSyncDeviceSubscription,
} from "@/lib/webPush";
import { formatDateTime } from "@/lib/date";

interface NotificationBellProps {
  variant?: "light" | "dark";
}

export default function NotificationBell({ variant = "light" }: NotificationBellProps) {
  const router = useRouter();
  const containerRef = useRef<HTMLDivElement | null>(null);

  const [open, setOpen] = useState(false);
  const [items, setItems] = useState<InAppNotificationItem[]>([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [loadingInbox, setLoadingInbox] = useState(false);

  const [pushSupported, setPushSupported] = useState(false);
  const [iosHint, setIosHint] = useState(false);
  const [diagnostics, setDiagnostics] = useState<PushEnvironmentDiagnostics | null>(null);
  const [devices, setDevices] = useState<WebPushSubscriptionItem[]>([]);
  const [currentEndpoint, setCurrentEndpoint] = useState<string | null>(null);
  const [isSubscribed, setIsSubscribed] = useState(false);
  const [subscribing, setSubscribing] = useState(false);
  const [testingPush, setTestingPush] = useState(false);
  const [statusMessage, setStatusMessage] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const loadInbox = async () => {
    try {
      setLoadingInbox(true);
      const res = await ciamApi.getNotificationInbox(25);
      setItems(res.items || []);
      const count = res.unread_count || 0;
      setUnreadCount(count);
      updateAppBadge(count);
    } catch {
      // ignore polling errors when unauthenticated
    } finally {
      setLoadingInbox(false);
    }
  };

  const syncPushState = async () => {
    const diag = getPushEnvironmentDiagnostics();
    setDiagnostics(diag);
    setPushSupported(diag.supported || isWebPushSupported());
    setIosHint(isIosSafariWithoutPwa());

    let serverSubs: WebPushSubscriptionItem[] = [];
    try {
      serverSubs = await ciamApi.getMyPushSubscriptions();
      setDevices(serverSubs || []);
    } catch {
      serverSubs = [];
    }

    if (!diag.supported) {
      setIsSubscribed(false);
      setCurrentEndpoint(null);
      return;
    }

    try {
      const synced = await verifyAndSyncDeviceSubscription(serverSubs);
      setIsSubscribed(synced.isSubscribed);
      setCurrentEndpoint(synced.currentEndpoint);
      if (synced.isSubscribed && synced.currentEndpoint && !serverSubs.some((s) => s.endpoint === synced.currentEndpoint)) {
        const refreshed = await ciamApi.getMyPushSubscriptions().catch(() => serverSubs);
        setDevices(refreshed);
      }
    } catch {
      setIsSubscribed(false);
      setCurrentEndpoint(null);
    }
  };

  useEffect(() => {
    void prefetchWebPushResources();
    loadInbox();
    syncPushState();
    const timer = setInterval(loadInbox, 30000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const handleClickOutside = (e: MouseEvent) => {
      if (containerRef.current && !containerRef.current.contains(e.target as Node)) {
        setOpen(false);
      }
    };
    if (open) {
      document.addEventListener("mousedown", handleClickOutside);
    }
    return () => document.removeEventListener("mousedown", handleClickOutside);
  }, [open]);

  const handleToggleSubscription = async () => {
    setStatusMessage(null);
    setSubscribing(true);
    try {
      if (isSubscribed) {
        await unsubscribeCurrentDevice();
        setIsSubscribed(false);
        setCurrentEndpoint(null);
        setStatusMessage({ type: "ok", text: "ปิดรับ Web Push บนอุปกรณ์นี้แล้ว" });
      } else {
        const sub = await subscribeCurrentDevice();
        setIsSubscribed(true);
        setCurrentEndpoint(sub.endpoint);
        setStatusMessage({ type: "ok", text: "เปิดรับ Web Push บนอุปกรณ์นี้สำเร็จ!" });
      }
      const refreshed = await ciamApi.getMyPushSubscriptions().catch(() => null);
      if (refreshed) setDevices(refreshed);
    } catch (err: any) {
      setStatusMessage({ type: "err", text: err?.message || "ไม่สามารถเปลี่ยนสถานะ Web Push ได้" });
    } finally {
      setSubscribing(false);
    }
  };

  const handleRemoveDevice = async (endpoint: string) => {
    setStatusMessage(null);
    try {
      await ciamApi.deletePushSubscription(endpoint);
      if (endpoint === currentEndpoint) {
        await unsubscribeCurrentDevice().catch(() => false);
        setIsSubscribed(false);
        setCurrentEndpoint(null);
      }
      setDevices((prev) => prev.filter((d) => d.endpoint !== endpoint));
      setStatusMessage({ type: "ok", text: "ลบอุปกรณ์ออกจากการรับแจ้งเตือนแล้ว" });
    } catch (err: any) {
      setStatusMessage({ type: "err", text: err?.message || "ไม่สามารถลบอุปกรณ์ได้" });
    }
  };

  const handleTestPush = async () => {
    setStatusMessage(null);
    setTestingPush(true);
    try {
      const res = await ciamApi.sendTestSelfPush();
      const firstErr = res.errors && res.errors.length > 0 ? ` (${res.errors[0]})` : "";
      setStatusMessage({
        type: res.success ? "ok" : "err",
        text: `${res.message}${firstErr}`,
      });
      await loadInbox();
      await syncPushState();
    } catch (err: any) {
      setStatusMessage({ type: "err", text: err?.message || "ส่งทดสอบ Push ไม่สำเร็จ" });
    } finally {
      setTestingPush(false);
    }
  };

  const handleMarkAllRead = async () => {
    try {
      await ciamApi.markAllNotificationsRead();
      setItems((prev) => prev.map((it) => ({ ...it, is_read: true })));
      setUnreadCount(0);
      updateAppBadge(0);
    } catch {}
  };

  const handleItemClick = async (item: InAppNotificationItem) => {
    if (!item.is_read) {
      try {
        await ciamApi.markNotificationRead(item.id);
        setItems((prev) => prev.map((it) => (it.id === item.id ? { ...it, is_read: true } : it)));
        const nextUnread = Math.max(0, unreadCount - 1);
        setUnreadCount(nextUnread);
        updateAppBadge(nextUnread);
      } catch {}
    }
    setOpen(false);
    if (item.url && item.url.startsWith("/")) {
      router.push(item.url);
    }
  };

  const formatProviderBadge = (host?: string | null) => {
    const h = (host || "").toLowerCase();
    if (h.includes("apple")) return "Apple";
    if (h.includes("fcm") || h.includes("google")) return "FCM";
    if (h.includes("mozilla")) return "Mozilla";
    if (h.includes("windows")) return "WNS";
    return "Push";
  };

  const renderSeverityIcon = (severity: string) => {
    if (severity === "critical") return <XCircle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />;
    if (severity === "warning") return <AlertTriangle className="w-4 h-4 text-amber-600 shrink-0 mt-0.5" />;
    if (severity === "success") return <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />;
    return <Info className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />;
  };

  const isDark = variant === "dark";

  return (
    <div ref={containerRef} className="relative">
      <button
        type="button"
        onClick={() => {
          const next = !open;
          setOpen(next);
          if (next) {
            loadInbox();
            syncPushState();
          }
        }}
        className={`relative w-9 h-9 sm:w-auto sm:h-auto sm:p-1.5 rounded-lg border transition-all cursor-pointer shadow-2xs flex items-center justify-center ${
          isDark
            ? "bg-slate-800 hover:bg-slate-700 border-slate-700 text-slate-200"
            : isSubscribed
            ? "bg-blue-50 hover:bg-blue-100 border-blue-200 text-blue-700"
            : "bg-slate-50 hover:bg-slate-100 border-slate-200 text-slate-700"
        }`}
        title={isSubscribed ? "ศูนย์แจ้งเตือน (Web Push เปิดอยู่บนเครื่องนี้)" : "ศูนย์แจ้งเตือน & ตั้งค่า Web Push"}
      >
        {isSubscribed ? <BellRing className="w-4 h-4" /> : <Bell className="w-4 h-4" />}
        {unreadCount > 0 && (
          <span className="absolute -top-1.5 -right-1.5 min-w-[17px] h-[17px] px-1 rounded-full bg-rose-600 text-white text-[9px] font-black flex items-center justify-center border border-white shadow-xs">
            {unreadCount > 99 ? "99+" : unreadCount}
          </span>
        )}
      </button>

      {open && (
        <div className="fixed sm:absolute right-2 sm:right-0 left-2 sm:left-auto top-[4rem] sm:top-10 w-auto sm:w-96 max-h-[calc(100dvh-5rem)] flex flex-col bg-white rounded-xl border border-slate-300 shadow-2xl z-50 overflow-hidden text-slate-900">
          {/* Header & Device Web Push Controls */}
          <div className="p-3 bg-slate-900 text-white space-y-2.5">
            <div className="flex items-center justify-between">
              <div className="flex items-center gap-2">
                <BellRing className="w-4 h-4 text-sky-400" />
                <span className="text-xs font-extrabold">ศูนย์แจ้งเตือน &amp; PWA Web Push</span>
              </div>
              {unreadCount > 0 && (
                <button
                  type="button"
                  onClick={handleMarkAllRead}
                  className="text-[10px] font-bold text-sky-300 hover:text-white flex items-center gap-1 cursor-pointer"
                >
                  <CheckCheck className="w-3.5 h-3.5" />
                  <span>อ่านทั้งหมด</span>
                </button>
              )}
            </div>

            {/* Device Subscription Toggle */}
            <div className="flex items-center justify-between gap-2 bg-slate-800/90 p-2 rounded-lg border border-slate-700">
              <div className="flex items-center gap-2 min-w-0">
                <Smartphone className={`w-4 h-4 shrink-0 ${isSubscribed ? "text-emerald-400" : "text-slate-400"}`} />
                <div className="min-w-0">
                  <div className="text-[11px] font-bold text-white truncate">
                    {isSubscribed ? "รับแจ้งเตือนบนอุปกรณ์นี้แล้ว" : "ยังไม่เปิด Web Push บนเครื่องนี้"}
                  </div>
                  <div className="text-[10px] text-slate-400">
                    {pushSupported ? "แจ้งเตือนแม้ปิดแท็บเบราว์เซอร์" : "ต้องเปิดผ่าน HTTPS / PWA"}
                  </div>
                </div>
              </div>

              <div className="flex items-center gap-1.5 shrink-0">
                {pushSupported && (
                  <button
                    type="button"
                    onClick={handleToggleSubscription}
                    disabled={subscribing}
                    className={`px-2.5 py-1 rounded text-[10px] font-bold transition cursor-pointer flex items-center gap-1 ${
                      isSubscribed
                        ? "bg-slate-700 hover:bg-rose-600 text-slate-200"
                        : "bg-sky-500 hover:bg-sky-400 text-slate-950"
                    }`}
                  >
                    {subscribing ? (
                      <Loader2 className="w-3 h-3 animate-spin" />
                    ) : isSubscribed ? (
                      <BellOff className="w-3 h-3" />
                    ) : (
                      <Bell className="w-3 h-3" />
                    )}
                    <span>{isSubscribed ? "ปิด" : "เปิดรับ"}</span>
                  </button>
                )}
                <button
                  type="button"
                  onClick={handleTestPush}
                  disabled={testingPush}
                  className="px-2 py-1 rounded text-[10px] font-bold bg-emerald-600 hover:bg-emerald-500 text-white transition cursor-pointer flex items-center gap-1"
                  title="ส่งแจ้งเตือนทดสอบมาที่อุปกรณ์นี้"
                >
                  {testingPush ? <Loader2 className="w-3 h-3 animate-spin" /> : <Send className="w-3 h-3" />}
                  <span>ทดสอบ</span>
                </button>
              </div>
            </div>

            {diagnostics?.isInAppBrowser && (
              <div className="text-[10px] bg-amber-500/20 border border-amber-400/40 text-amber-200 px-2.5 py-1.5 rounded leading-relaxed">
                ⚠️ เปิดผ่านเบราว์เซอร์ในแอปแชท (เช่น LINE/Facebook) ไม่รองรับ Push — กรุณาเปิด{" "}
                <strong>ciam.windowasia.com</strong> ใน {diagnostics.isIos ? "Safari" : "Chrome"} โดยตรง
              </div>
            )}

            {diagnostics?.isIosNonSafari && !diagnostics.isInAppBrowser && (
              <div className="text-[10px] bg-amber-500/20 border border-amber-400/40 text-amber-200 px-2.5 py-1.5 rounded leading-relaxed">
                📱 บน iPhone/iPad ต้องเปิดด้วย <strong>Safari</strong> แล้วกด{" "}
                <strong>Share → Add to Home Screen</strong> จึงจะรับแจ้งเตือนแบบแอปได้
              </div>
            )}

            {iosHint && !diagnostics?.isIosNonSafari && !diagnostics?.isInAppBrowser && (
              <div className="text-[10px] bg-amber-500/20 border border-amber-400/40 text-amber-200 px-2.5 py-1.5 rounded leading-relaxed">
                📱 สำหรับ iPhone/iPad: กดปุ่ม <strong>Share</strong> ใน Safari แล้วเลือก{" "}
                <strong>Add to Home Screen</strong> จากนั้นเปิดเข้าจากไอคอนหน้าโฮมแล้วกด <strong>เปิดรับ</strong>
              </div>
            )}

            {diagnostics?.permission === "denied" && (
              <div className="text-[10px] bg-rose-500/20 border border-rose-400/40 text-rose-200 px-2.5 py-1.5 rounded leading-relaxed">
                🔕 สิทธิ์ Notifications ถูกบล็อกบนเครื่องนี้ — กรุณาเปิดอนุญาตการแจ้งเตือนในการตั้งค่าเบราว์เซอร์/มือถือ
              </div>
            )}

            {devices.length > 0 && (
              <div className="bg-slate-800/70 rounded-lg border border-slate-700/80 px-2.5 py-1.5 space-y-1">
                <div className="text-[10px] font-bold text-slate-300 flex items-center justify-between">
                  <span>อุปกรณ์ที่ผูกแจ้งเตือน ({devices.length})</span>
                  <span className="text-[9px] text-slate-400">แต่ละเครื่องต้องกดเปิดรับแยกกัน</span>
                </div>
                <div className="max-h-20 overflow-y-auto space-y-1">
                  {devices.map((d) => {
                    const isThisDevice = Boolean(currentEndpoint && d.endpoint === currentEndpoint);
                    return (
                      <div
                        key={d.id}
                        className="flex items-center justify-between gap-1.5 text-[10px] text-slate-200"
                      >
                        <div className="flex items-center gap-1.5 min-w-0">
                          <span className="px-1 py-0.2 rounded bg-slate-700 text-sky-300 font-mono text-[9px] shrink-0">
                            {formatProviderBadge(d.provider_host)}
                          </span>
                          <span className="truncate font-medium">
                            {d.device_label || `Device #${d.id}`}
                          </span>
                          {isThisDevice && (
                            <span className="px-1 rounded bg-emerald-500/20 text-emerald-300 border border-emerald-500/30 text-[9px] shrink-0">
                              เครื่องนี้
                            </span>
                          )}
                        </div>
                        <button
                          type="button"
                          onClick={() => handleRemoveDevice(d.endpoint)}
                          className="text-slate-400 hover:text-rose-400 p-0.5 cursor-pointer shrink-0"
                          title="ลบอุปกรณ์นี้ออกจากการแจ้งเตือน"
                        >
                          <Trash2 className="w-3 h-3" />
                        </button>
                      </div>
                    );
                  })}
                </div>
              </div>
            )}

            {statusMessage && (
              <div
                className={`text-[10px] font-semibold px-2.5 py-1.5 rounded ${
                  statusMessage.type === "ok"
                    ? "bg-emerald-500/20 text-emerald-200 border border-emerald-400/40"
                    : "bg-rose-500/20 text-rose-200 border border-rose-400/40"
                }`}
              >
                {statusMessage.text}
              </div>
            )}
          </div>

          {/* Notification Inbox List */}
          <div className="flex-1 max-h-80 overflow-y-auto divide-y divide-slate-100">
            {loadingInbox && items.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-500 font-medium">
                กำลังโหลดรายการแจ้งเตือน...
              </div>
            ) : items.length === 0 ? (
              <div className="py-10 text-center text-xs text-slate-400 font-medium">
                ยังไม่มีประวัติการแจ้งเตือน
              </div>
            ) : (
              items.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => handleItemClick(item)}
                  className={`w-full text-left p-3 hover:bg-slate-50 transition-colors flex items-start gap-2.5 cursor-pointer ${
                    item.is_read ? "bg-white" : "bg-blue-50/50"
                  }`}
                >
                  {renderSeverityIcon(item.severity)}
                  <div className="flex-1 min-w-0">
                    <div className="flex items-center justify-between gap-2">
                      <span
                        className={`text-xs truncate ${
                          item.is_read ? "font-semibold text-slate-700" : "font-extrabold text-slate-900"
                        }`}
                      >
                        {item.title}
                      </span>
                      {!item.is_read && (
                        <span className="w-2 h-2 rounded-full bg-blue-600 shrink-0" title="ยังไม่อ่าน" />
                      )}
                    </div>
                    <p className="text-[11px] text-slate-600 line-clamp-2 mt-0.5 leading-snug">
                      {item.body}
                    </p>
                    <div className="flex items-center justify-between mt-1 text-[10px] text-slate-400">
                      <span>{item.created_at ? formatDateTime(item.created_at, false) : ""}</span>
                      <span className="text-blue-600 font-semibold flex items-center gap-0.5">
                        <span>เปิดดู</span>
                        <ExternalLink className="w-2.5 h-2.5" />
                      </span>
                    </div>
                  </div>
                </button>
              ))
            )}
          </div>
        </div>
      )}
    </div>
  );
}
