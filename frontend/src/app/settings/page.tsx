"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import {
  Settings,
  Send,
  Clock,
  Shield,
  Activity,
  CheckCircle2,
  AlertTriangle,
  RefreshCw,
  Eye,
  EyeOff,
  Bell,
  Save,
  Database,
  Server,
  Layers,
  Info,
  Calendar,
  Zap,
  Radio,
  Wifi,
  WifiOff,
  Sparkles,
  Bot,
  Wrench,
  Key,
  Mail,
  FileText,
  Check,
  X,
  Plus,
  Trash2,
  ArrowUp,
  ArrowDown,
  BellRing,
  Smartphone,
} from "lucide-react";
import {
  ciamApi,
  HealthMonitorConfig,
  LiveHealthSnapshot,
  SyncSchedule,
  SyncAllResult,
  AdMonitorState,
  SapMonitorState,
  AICopilotSettings,
  DailyDigestConfig,
  DailyDigestTestResult,
  AdGatewayClusterConfig,
  AdGatewayServer,
  AdGatewayPingResult,
  WebPushConfig,
  TelegramDiscoverChatsResponse,
} from "@/lib/api";
import {
  getExistingPushSubscription,
  isIosSafariWithoutPwa,
  isWebPushSupported,
  prefetchWebPushResources,
  subscribeCurrentDevice,
  unsubscribeCurrentDevice,
  verifyAndSyncDeviceSubscription,
} from "@/lib/webPush";
import { formatDateTime } from "@/lib/date";
import SiemForwardingCard from "@/components/settings/SiemForwardingCard";
import ThreatDetectionCard from "@/components/settings/ThreatDetectionCard";
import HumanSoftSyncCard from "@/components/settings/HumanSoftSyncCard";
import DatabaseBackupCard from "@/components/settings/DatabaseBackupCard";

export default function SettingsPage() {
  const [loading, setLoading] = useState(true);
  const [isSystemAdmin, setIsSystemAdmin] = useState<boolean | null>(null);
  const [canViewBlueprint, setCanViewBlueprint] = useState(false);

  // Telegram Alert State
  const [telegramConfig, setTelegramConfig] = useState<HealthMonitorConfig>({
    enabled: false,
    start_time: "08:00",
    interval_hours: 4,
    bot_token: "",
    chat_id: "",
    notify_admins_enabled: true,
  });
  const [showBotToken, setShowBotToken] = useState(false);
  const [telegramSaving, setTelegramSaving] = useState(false);
  const [telegramSaveMessage, setTelegramSaveMessage] = useState<string | null>(null);
  const [telegramTestLoading, setTelegramTestLoading] = useState(false);
  const [telegramTestResult, setTelegramTestResult] = useState<{
    success: boolean;
    message: string;
  } | null>(null);
  const [discoveringChats, setDiscoveringChats] = useState(false);
  const [discoveredChatsResult, setDiscoveredChatsResult] = useState<TelegramDiscoverChatsResponse | null>(null);

  // Real-Time AD Monitor State
  const [adMonitor, setAdMonitor] = useState<AdMonitorState | null>(null);
  const [selectedInterval, setSelectedInterval] = useState<number>(60);
  const [adIntervalSaving, setAdIntervalSaving] = useState(false);
  const [adIntervalSaveMessage, setAdIntervalSaveMessage] = useState<string | null>(null);
  const [adTestLoading, setAdTestLoading] = useState(false);
  const [adTestResult, setAdTestResult] = useState<{
    success: boolean;
    message: string;
  } | null>(null);
  const [adChecking, setAdChecking] = useState(false);

  // Real-Time SAP B1 Monitor State
  const [sapMonitor, setSapMonitor] = useState<SapMonitorState | null>(null);
  const [selectedSapInterval, setSelectedSapInterval] = useState<number>(300);
  const [sapIntervalSaving, setSapIntervalSaving] = useState(false);
  const [sapIntervalSaveMessage, setSapIntervalSaveMessage] = useState<string | null>(null);
  const [sapTestLoading, setSapTestLoading] = useState(false);
  const [sapTestResult, setSapTestResult] = useState<{
    success: boolean;
    message: string;
  } | null>(null);
  const [sapChecking, setSapChecking] = useState(false);

  // Sync Schedule State
  const [syncSchedule, setSyncSchedule] = useState<SyncSchedule>({
    enabled: true,
    time: "04:00",
    timezone: "Asia/Bangkok",
    last_run_at: null,
    last_status: "IDLE",
    last_summary: null,
    next_run_at: null,
  });
  const [syncSaving, setSyncSaving] = useState(false);
  const [syncSaveMessage, setSyncSaveMessage] = useState<string | null>(null);
  const [syncAllLoading, setSyncAllLoading] = useState(false);
  const [syncAllResult, setSyncAllResult] = useState<SyncAllResult | null>(null);

  // Live System Health
  const [liveHealth, setLiveHealth] = useState<LiveHealthSnapshot | null>(null);

  // AI Copilot State
  const [aiSettings, setAiSettings] = useState<AICopilotSettings>({
    enabled: false,
    provider: "google",
    model: "gemini-1.5-flash",
    api_key_masked: null,
    has_api_key: false,
    base_url: null,
    system_prompt: "",
    allow_mcp_tools: true,
  });
  const [inputApiKey, setInputApiKey] = useState("");
  const [showApiKey, setShowApiKey] = useState(false);
  const [aiSaving, setAiSaving] = useState(false);
  const [aiSaveMessage, setAiSaveMessage] = useState<string | null>(null);
  const [aiTesting, setAiTesting] = useState(false);
  const [aiTestResult, setAiTestResult] = useState<{
    success: boolean;
    message: string;
    latency_ms?: number;
    suggested_model?: string | null;
    available_models?: string[] | null;
  } | null>(null);

  // Daily Email Digest State
  const [digestConfig, setDigestConfig] = useState<DailyDigestConfig>({
    enabled: false,
    send_time: "07:00",
    smtp_host: "smtp.office365.com",
    smtp_port: 587,
    smtp_user: "",
    smtp_password: "",
    smtp_password_masked: "",
    has_password: false,
    use_tls: true,
    from_email: "Window Asia Central IAM <ciam-alert@windowasia.com>",
    recipients: [],
    notify_admins_enabled: true,
  });
  const [inputSmtpPassword, setInputSmtpPassword] = useState("");
  const [inputRecipients, setInputRecipients] = useState("");
  const [showSmtpPassword, setShowSmtpPassword] = useState(false);
  const [digestSaving, setDigestSaving] = useState(false);
  const [digestSaveMessage, setDigestSaveMessage] = useState<string | null>(null);
  const [digestTestLoading, setDigestTestLoading] = useState(false);
  const [digestTestResult, setDigestTestResult] = useState<DailyDigestTestResult | null>(null);
  const [showPreviewModal, setShowPreviewModal] = useState(false);

  // Redundant AD Gateway Cluster State
  const [adCluster, setAdCluster] = useState<AdGatewayClusterConfig>({
    servers: [
      {
        id: "primary-tunnel",
        name: "Primary AD Gateway (SSH Tunnel)",
        url: "http://172.18.0.1:3100",
        channel_type: "SSH_TUNNEL",
        priority: 1,
        enabled: true,
        timeout_seconds: 3.5,
        notes: "Main channel via VPS Docker Bridge / plink SSH tunnel",
      },
    ],
    base_dn: "DC=wa,DC=net",
    allow_status_patch: false,
    failover_strategy: "PRIORITY_ORDERED",
  });
  const [adClusterSaving, setAdClusterSaving] = useState(false);
  const [adClusterMessage, setAdClusterMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [adClusterPinging, setAdClusterPinging] = useState(false);
  const [adClusterPingResults, setAdClusterPingResults] = useState<Record<string, AdGatewayPingResult>>({});

  // PWA Web Push State
  const [webPushConfig, setWebPushConfig] = useState<WebPushConfig>({
    enabled: true,
    vapid_public_key: "",
    vapid_subject: "mailto:it-security@windowasia.com",
    notify_on_ad_alert: true,
    notify_on_sap_alert: true,
    notify_on_health_report: false,
    notify_on_daily_digest: true,
    total_sent: 0,
    active_subscriptions_count: 0,
    subscribed_users_count: 0,
  });
  const [webPushSaving, setWebPushSaving] = useState(false);
  const [webPushMessage, setWebPushMessage] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [devicePushSubscribed, setDevicePushSubscribed] = useState(false);
  const [devicePushSupported, setDevicePushSupported] = useState(false);
  const [deviceIosHint, setDeviceIosHint] = useState(false);
  const [devicePushBusy, setDevicePushBusy] = useState(false);
  const [broadcastTitle, setBroadcastTitle] = useState("");
  const [broadcastBody, setBroadcastBody] = useState("");
  const [broadcastUrl, setBroadcastUrl] = useState("/");
  const [broadcastTarget, setBroadcastTarget] = useState<"admins" | "all">("admins");
  const [broadcastSending, setBroadcastSending] = useState(false);

  const fetchSettings = async () => {
    try {
      setLoading(true);
      const [healthData, scheduleData, aiData, digestData, adClusterData, webPushData] = await Promise.all([
        ciamApi.getHealthMonitorStatus().catch(() => null),
        ciamApi.getSyncSchedule().catch(() => null),
        ciamApi.getAICopilotSettings().catch(() => null),
        ciamApi.getDailyDigestStatus().catch(() => null),
        ciamApi.getAdClusterConfig().catch(() => null),
        ciamApi.getWebPushConfig().catch(() => null),
      ]);

      if (healthData) {
        if (healthData.config) setTelegramConfig(healthData.config);
        setLiveHealth(healthData.live_health);
        if (healthData.ad_monitor) {
          setAdMonitor(healthData.ad_monitor);
          if (healthData.ad_monitor.check_interval_seconds) {
            setSelectedInterval(healthData.ad_monitor.check_interval_seconds);
          }
        }
        if (healthData.sap_monitor) {
          setSapMonitor(healthData.sap_monitor);
          if (healthData.sap_monitor.check_interval_seconds) {
            setSelectedSapInterval(healthData.sap_monitor.check_interval_seconds);
          }
        }
      }
      if (scheduleData) {
        setSyncSchedule(scheduleData);
      }
      if (aiData) {
        setAiSettings(aiData);
      }
      if (digestData && digestData.config) {
        setDigestConfig(digestData.config);
        setInputRecipients((digestData.config.recipients || []).join(", "));
      }
      if (adClusterData) {
        setAdCluster(adClusterData);
      }
      if (webPushData) {
        setWebPushConfig(webPushData);
      }
      const wpSupported = isWebPushSupported();
      setDevicePushSupported(wpSupported);
      setDeviceIosHint(isIosSafariWithoutPwa());
      void prefetchWebPushResources();
      if (wpSupported) {
        const mySubs = await ciamApi.getMyPushSubscriptions().catch(() => []);
        if (mySubs.length > 0) {
          const synced = await verifyAndSyncDeviceSubscription(mySubs);
          setDevicePushSubscribed(synced.isSubscribed);
        } else {
          const sub = await getExistingPushSubscription().catch(() => null);
          setDevicePushSubscribed(Boolean(sub));
        }
      }
    } catch (err) {
      console.error("Error loading system settings:", err);
    } finally {
      setLoading(false);
    }
  };

  const handleAddAdServer = () => {
    setAdCluster((prev) => ({
      ...prev,
      servers: [
        ...prev.servers,
        {
          id: `ad-gw-${Date.now()}`,
          name: `Backup AD Gateway #${prev.servers.length + 1} (VPN Channel)`,
          url: "http://",
          channel_type: "VPN_CHANNEL",
          priority: prev.servers.length + 1,
          enabled: true,
          timeout_seconds: 3.5,
          notes: "On-Prem VPN Secondary Channel",
        },
      ],
    }));
  };

  const handleUpdateAdServer = (idx: number, patch: Partial<AdGatewayServer>) => {
    setAdCluster((prev) => ({
      ...prev,
      servers: prev.servers.map((srv, i) => (i === idx ? { ...srv, ...patch } : srv)),
    }));
  };

  const handleMoveAdServer = (idx: number, dir: -1 | 1) => {
    const targetIdx = idx + dir;
    if (targetIdx < 0 || targetIdx >= adCluster.servers.length) return;
    setAdCluster((prev) => {
      const next = [...prev.servers];
      const [item] = next.splice(idx, 1);
      next.splice(targetIdx, 0, item);
      return {
        ...prev,
        servers: next.map((s, i) => ({ ...s, priority: i + 1 })),
      };
    });
  };

  const handleRemoveAdServer = (idx: number) => {
    if (adCluster.servers.length <= 1) return;
    setAdCluster((prev) => ({
      ...prev,
      servers: prev.servers
        .filter((_, i) => i !== idx)
        .map((s, i) => ({ ...s, priority: i + 1 })),
    }));
  };

  const handlePingAdCluster = async () => {
    try {
      setAdClusterPinging(true);
      setAdClusterMessage(null);
      const res = await ciamApi.pingAdCluster(adCluster.servers);
      const mapped: Record<string, AdGatewayPingResult> = {};
      for (const item of res.results || []) {
        if (item.id) mapped[item.id] = item;
        if (item.url) mapped[item.url] = item;
      }
      setAdClusterPingResults(mapped);
    } catch (err: any) {
      setAdClusterMessage({ type: "error", text: `ทดสอบการเชื่อมต่อล้มเหลว: ${err.message || err}` });
    } finally {
      setAdClusterPinging(false);
    }
  };

  const handleSaveAdCluster = async () => {
    try {
      setAdClusterSaving(true);
      setAdClusterMessage(null);
      const res = await ciamApi.updateAdClusterConfig(adCluster);
      setAdCluster(res.config);
      setAdClusterMessage({ type: "success", text: res.message || "บันทึกการตั้งค่า AD Cluster สำเร็จ" });
      setTimeout(() => setAdClusterMessage(null), 5000);
    } catch (err: any) {
      setAdClusterMessage({ type: "error", text: err.message || "บันทึกการตั้งค่า AD Cluster ล้มเหลว" });
    } finally {
      setAdClusterSaving(false);
    }
  };

  const handleSaveAICopilot = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setAiSaving(true);
      setAiSaveMessage(null);
      const res = await ciamApi.updateAICopilotSettings({
        enabled: aiSettings.enabled,
        provider: aiSettings.provider,
        model: aiSettings.model,
        api_key: inputApiKey.trim() ? inputApiKey.trim() : undefined,
        base_url: aiSettings.base_url || undefined,
        system_prompt: aiSettings.system_prompt || undefined,
        allow_mcp_tools: aiSettings.allow_mcp_tools,
      });
      setAiSettings(res);
      setInputApiKey("");
      setAiSaveMessage("บันทึกการตั้งค่า AI Copilot สำเร็จเรียบร้อย");
      if (typeof window !== "undefined") {
        window.dispatchEvent(new CustomEvent("ciam-ai-settings-updated", { detail: res }));
      }
      setTimeout(() => setAiSaveMessage(null), 5000);
    } catch (err: any) {
      alert(`บันทึกการตั้งค่า AI ล้มเหลว: ${err.message || err}`);
    } finally {
      setAiSaving(false);
    }
  };

  const handleTestAICopilot = async () => {
    try {
      setAiTesting(true);
      setAiTestResult(null);
      const res = await ciamApi.testAICopilotConnection({
        provider: aiSettings.provider,
        model: aiSettings.model,
        api_key: inputApiKey.trim() || undefined,
        base_url: aiSettings.base_url || undefined,
      });
      setAiTestResult(res);
      if (res.success && res.suggested_model && res.suggested_model !== aiSettings.model) {
        setAiSettings((prev) => ({ ...prev, model: res.suggested_model! }));
      }
    } catch (err: any) {
      setAiTestResult({
        success: false,
        message: `ข้อผิดพลาด: ${err.message || err}`,
      });
    } finally {
      setAiTesting(false);
    }
  };

  const cleanRecipientInput = (raw: string): string[] => {
    return raw
      .split(",")
      .map((r) => {
        const m = r.match(/[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+/);
        return m ? m[0].replace(/\.+$/, "").toLowerCase() : "";
      })
      .filter((r) => r.length > 0 && r.includes("@"));
  };

  const handleSaveDigestConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setDigestSaving(true);
      setDigestSaveMessage(null);
      const recipientList = cleanRecipientInput(inputRecipients);

      const res = await ciamApi.updateDailyDigestConfig({
        enabled: digestConfig.enabled,
        send_time: digestConfig.send_time,
        smtp_host: digestConfig.smtp_host,
        smtp_port: Number(digestConfig.smtp_port) || 587,
        smtp_user: digestConfig.smtp_user,
        smtp_password: inputSmtpPassword.trim() ? inputSmtpPassword.trim() : undefined,
        use_tls: digestConfig.use_tls,
        from_email: digestConfig.from_email,
        recipients: recipientList,
        notify_admins_enabled: digestConfig.notify_admins_enabled,
      });

      if (res && res.config) {
        setDigestConfig(res.config);
        setInputRecipients((res.config.recipients || []).join(", "));
        setInputSmtpPassword("");
        setDigestSaveMessage("บันทึกการตั้งค่ารายงานทางอีเมลประจำวันเรียบร้อย");
        setTimeout(() => setDigestSaveMessage(null), 5000);
      }
    } catch (err: any) {
      console.error("Save daily digest failed:", err);
      setDigestSaveMessage("เกิดข้อผิดพลาดในการบันทึก: " + (err.message || String(err)));
    } finally {
      setDigestSaving(false);
    }
  };

  const handleTestSendDigest = async () => {
    try {
      setDigestTestLoading(true);
      setDigestTestResult(null);
      const recipientList = cleanRecipientInput(inputRecipients);

      const res = await ciamApi.triggerTestDailyDigest(recipientList.length > 0 ? recipientList : undefined);
      setDigestTestResult(res);
      const fresh = await ciamApi.getDailyDigestStatus().catch(() => null);
      if (fresh && fresh.config) {
        setDigestConfig(fresh.config);
      }
    } catch (err: any) {
      setDigestTestResult({
        success: false,
        message: "เกิดข้อผิดพลาดในการทดสอบส่ง: " + (err.message || String(err)),
        recipients_count: 0,
        recipients: [],
        timestamp: new Date().toISOString(),
        error: err.message || String(err),
      });
    } finally {
      setDigestTestLoading(false);
    }
  };

  useEffect(() => {
    let allowedAdmin = false;
    try {
      const rawUser = localStorage.getItem("ciam_user");
      if (rawUser) {
        const parsed = JSON.parse(rawUser);
        const role = String(parsed?.role || "").toUpperCase();
        allowedAdmin = ["SUPER_ADMIN", "ADMIN"].includes(role);
        setCanViewBlueprint(["SUPER_ADMIN", "ADMIN", "AUDITOR"].includes(role));
      }
    } catch {}
    setIsSystemAdmin(allowedAdmin);
    if (allowedAdmin) {
      fetchSettings();
    } else {
      setLoading(false);
    }
  }, []);

  const handleSaveTelegramConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setTelegramSaving(true);
      setTelegramSaveMessage(null);
      const res = await ciamApi.updateHealthMonitor({
        enabled: telegramConfig.enabled,
        start_time: telegramConfig.start_time,
        interval_hours: telegramConfig.interval_hours,
        bot_token: telegramConfig.bot_token,
        chat_id: telegramConfig.chat_id,
        notify_admins_enabled: telegramConfig.notify_admins_enabled,
      });
      setTelegramConfig(res.config);
      setTelegramSaveMessage("บันทึกการตั้งค่า Telegram สำเร็จเรียบร้อย");
      setTimeout(() => setTelegramSaveMessage(null), 5000);
    } catch (err: any) {
      alert(`บันทึกการตั้งค่าล้มเหลว: ${err.message || err}`);
    } finally {
      setTelegramSaving(false);
    }
  };

  const handleTriggerTestTelegramAlert = async () => {
    try {
      setTelegramTestLoading(true);
      setTelegramTestResult(null);
      const res = await ciamApi.triggerTestHealthAlert({
        bot_token: telegramConfig.bot_token,
        chat_id: telegramConfig.chat_id,
      });
      const hasPartialErrors = Boolean(res.errors && res.errors.length > 0);
      setTelegramTestResult({
        success: res.success && !hasPartialErrors,
        message: hasPartialErrors
          ? `${res.summary || "ส่งสำเร็จบางช่องทาง"} — ช่องทางที่มีปัญหา: ${res.errors.join(" | ")}`
          : res.success
          ? `ส่งการแจ้งเตือนสำเร็จ (${res.summary})`
          : `ไม่สามารถส่งการแจ้งเตือนได้: ${res.error || "เกิดข้อผิดพลาด"}`,
      });
      if (res.health) {
        setLiveHealth(res.health);
      }
    } catch (err: any) {
      setTelegramTestResult({
        success: false,
        message: `เกิดข้อผิดพลาดในการทดสอบส่ง Alert: ${err.message || err}`,
      });
    } finally {
      setTelegramTestLoading(false);
    }
  };

  const handleDiscoverTelegramChats = async () => {
    try {
      setDiscoveringChats(true);
      setDiscoveredChatsResult(null);
      const res = await ciamApi.discoverTelegramChats({
        bot_token: telegramConfig.bot_token || undefined,
      });
      setDiscoveredChatsResult(res);
    } catch (err: any) {
      setDiscoveredChatsResult({
        success: false,
        bot_username: null,
        bot_name: null,
        bot_id: null,
        chats: [],
        error: err?.message || "ไม่สามารถค้นหา Group Chat ID จาก Telegram ได้",
      });
    } finally {
      setDiscoveringChats(false);
    }
  };

  const handleTestAdAlert = async (type: "OFFLINE_IMMEDIATE" | "OFFLINE_REMINDER" | "ONLINE_RECOVERED") => {
    try {
      setAdTestLoading(true);
      setAdTestResult(null);
      const res = await ciamApi.triggerTestAdAlert({
        alert_type: type,
        bot_token: telegramConfig.bot_token,
        chat_id: telegramConfig.chat_id,
      });
      setAdTestResult({
        success: res.success,
        message: res.success
          ? `ส่งการแจ้งเตือนจำลอง (${type}) เข้า Telegram สำเร็จ (${res.message})`
          : `ส่งการแจ้งเตือนไม่สำเร็จ: ${res.message}`,
      });
    } catch (err: any) {
      setAdTestResult({
        success: false,
        message: `ข้อผิดพลาดในการทดสอบ AD Alert: ${err.message || err}`,
      });
    } finally {
      setAdTestLoading(false);
    }
  };

  const handleCheckAdNow = async () => {
    try {
      setAdChecking(true);
      const res = await ciamApi.checkAdNow();
      if (res.state) {
        setAdMonitor(res.state);
      }
      await fetchSettings();
      alert(`ตรวจวัดสถานะ AD Sync Agent สำเร็จ: สถานะ ${res.status} (${res.is_online ? "ONLINE ปกติ" : "OFFLINE หลุดการเชื่อมต่อ"})`);
    } catch (err: any) {
      alert(`ไม่สามารถตรวจสอบ AD ได้: ${err.message || err}`);
    } finally {
      setAdChecking(false);
    }
  };

  const handleSaveAdInterval = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    try {
      setAdIntervalSaving(true);
      setAdIntervalSaveMessage(null);
      const res = await ciamApi.updateAdInterval(selectedInterval);
      if (res.ad_monitor) {
        setAdMonitor(res.ad_monitor);
        setSelectedInterval(res.ad_monitor.check_interval_seconds);
      }
      setAdIntervalSaveMessage(res.message || "บันทึกความถี่การตรวจสอบสำเร็จ");
      setTimeout(() => setAdIntervalSaveMessage(null), 4000);
    } catch (err: any) {
      alert(`บันทึกความถี่ล้มเหลว: ${err.message || err}`);
    } finally {
      setAdIntervalSaving(false);
    }
  };

  const handleTestSapAlert = async (alertType: string = "OFFLINE_IMMEDIATE") => {
    try {
      setSapTestLoading(true);
      setSapTestResult(null);
      const res = await ciamApi.triggerTestSapAlert({
        alert_type: alertType,
        bot_token: telegramConfig.bot_token,
        chat_id: telegramConfig.chat_id,
      });
      setSapTestResult({
        success: res.success,
        message: res.message || `ส่งสัญญาณทดสอบ ${alertType} ถึง ${res.recipients_delivered} ช่องทางเรียบร้อย`,
      });
    } catch (err: any) {
      setSapTestResult({
        success: false,
        message: `ส่งสัญญาณทดสอบล้มเหลว: ${err.message || err}`,
      });
    } finally {
      setSapTestLoading(false);
    }
  };

  const handleCheckSapNow = async () => {
    try {
      setSapChecking(true);
      const res = await ciamApi.checkSapNow();
      if (res.state) {
        setSapMonitor(res.state);
      }
      await fetchSettings();
      alert(`ตรวจวัดสถานะ SAP Business One สำเร็จ: สถานะ ${res.status} (${res.is_online ? "ONLINE ปกติ" : "OFFLINE หลุดการเชื่อมต่อ"})`);
    } catch (err: any) {
      alert(`ไม่สามารถตรวจสอบ SAP B1 ได้: ${err.message || err}`);
    } finally {
      setSapChecking(false);
    }
  };

  const handleSaveSapInterval = async (e?: React.FormEvent) => {
    if (e) e.preventDefault();
    try {
      setSapIntervalSaving(true);
      setSapIntervalSaveMessage(null);
      const res = await ciamApi.updateSapInterval(selectedSapInterval, sapMonitor?.enabled ?? true);
      if (res.sap_monitor) {
        setSapMonitor(res.sap_monitor);
        setSelectedSapInterval(res.sap_monitor.check_interval_seconds);
      }
      setSapIntervalSaveMessage(res.message || "บันทึกความถี่การตรวจสอบ SAP B1 สำเร็จ");
      setTimeout(() => setSapIntervalSaveMessage(null), 4000);
    } catch (err: any) {
      alert(`บันทึกความถี่ SAP B1 ล้มเหลว: ${err.message || err}`);
    } finally {
      setSapIntervalSaving(false);
    }
  };

  const handleToggleSapMonitor = async (enabled: boolean) => {
    try {
      const res = await ciamApi.updateSapInterval(selectedSapInterval, enabled);
      if (res.sap_monitor) {
        setSapMonitor(res.sap_monitor);
      }
    } catch (err: any) {
      alert(`เปลี่ยนสถานะระบบตรวจสอบ SAP B1 ล้มเหลว: ${err.message || err}`);
    }
  };

  const handleSaveSyncSchedule = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSyncSaving(true);
      setSyncSaveMessage(null);
      const res = await ciamApi.updateSyncSchedule({
        enabled: syncSchedule.enabled,
        time: syncSchedule.time,
      });
      setSyncSchedule(res);
      setSyncSaveMessage("บันทึกเวลากำหนดการซิงก์สำเร็จเรียบร้อย");
      setTimeout(() => setSyncSaveMessage(null), 5000);
    } catch (err: any) {
      alert(`บันทึกกำหนดการซิงก์ล้มเหลว: ${err.message || err}`);
    } finally {
      setSyncSaving(false);
    }
  };

  const handleSyncAllNow = async () => {
    if (!confirm("คุณต้องการสั่งซิงก์ข้อมูลบัญชีจาก Active Directory และระบบลูกทั้งหมดทันทีใช่หรือไม่?")) {
      return;
    }
    try {
      setSyncAllLoading(true);
      setSyncAllResult(null);
      const res = await ciamApi.syncAllApplications();
      setSyncAllResult(res);
      await fetchSettings();
      alert(`ซิงก์ระบบเรียบร้อย: ${res.summary}`);
    } catch (err: any) {
      alert(`ซิงก์ระบบล้มเหลว: ${err.message || err}`);
    } finally {
      setSyncAllLoading(false);
    }
  };

  if (isSystemAdmin === false) {
    return (
      <div className="max-w-xl mx-auto my-12 p-6 bg-white rounded-xl border-2 border-rose-200 shadow-sm text-center space-y-3">
        <div className="w-12 h-12 rounded-full bg-rose-100 text-rose-700 flex items-center justify-center mx-auto">
          <Shield className="w-6 h-6" />
        </div>
        <h1 className="text-lg font-extrabold text-slate-900">สงวนสิทธิ์เฉพาะผู้ดูแลระบบ (Admin Only)</h1>
        <p className="text-xs text-slate-600">
          เมนูตั้งค่าระบบและพารามิเตอร์ความปลอดภัยเปิดให้เข้าถึงได้เฉพาะบทบาท SUPER_ADMIN และ ADMIN เท่านั้น (Security Framework v2.20.0)
        </p>
        <Link
          href="/"
          className="inline-flex items-center px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-lg text-xs font-bold transition"
        >
          กลับสู่หน้าภาพรวม
        </Link>
      </div>
    );
  }

  return (
    <div className="space-y-6 max-w-6xl mx-auto pb-16">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-4 pb-2 border-b border-slate-200">
        <div>
          <div className="flex items-center space-x-2.5">
            <div className="w-9 h-9 rounded-lg bg-blue-600 flex items-center justify-center text-white shadow-sm">
              <Settings className="w-5 h-5" />
            </div>
            <div>
              <h1 className="text-xl font-black text-slate-900 tracking-tight">
                ตั้งค่าระบบและบูรณาการ (System Settings)
              </h1>
              <p className="text-xs text-slate-500 font-medium">
                จัดการการแจ้งเตือน Telegram Bot, กำหนดเวลาซิงก์ข้อมูล และตรวจสอบความพร้อมระบบ Central-IAM
              </p>
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          {canViewBlueprint && (
            <Link
              href="/settings/blueprint"
              className="flex items-center space-x-1.5 px-3 py-2 bg-indigo-50 border border-indigo-200 hover:bg-indigo-100 text-indigo-800 rounded-lg text-xs font-bold shadow-2xs transition"
            >
              <Layers className="w-3.5 h-3.5 text-indigo-600" />
              <span>System Blueprint (Admin)</span>
            </Link>
          )}
          <button
            type="button"
            onClick={fetchSettings}
            disabled={loading}
            className="flex items-center space-x-1.5 px-3 py-2 bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 rounded-lg text-xs font-bold shadow-2xs transition"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            <span>รีเฟรชข้อมูล</span>
          </button>
          <button
            type="button"
            onClick={handleSyncAllNow}
            disabled={syncAllLoading}
            className="flex items-center space-x-1.5 px-3.5 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg text-xs font-bold shadow-xs cursor-pointer transition"
          >
            {syncAllLoading ? (
              <RefreshCw className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <Zap className="w-3.5 h-3.5" />
            )}
            <span>ซิงก์ระบบทั้งหมดทันที</span>
          </button>
        </div>
      </div>

      {/* Grid: 2 Columns */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* CARD 1: Telegram Notifications */}
        <div className="bg-white rounded-xl border border-slate-300 shadow-sm overflow-hidden flex flex-col">
          <div className="px-5 py-4 bg-slate-900 text-white flex items-center justify-between">
            <div className="flex items-center space-x-2.5">
              <div className="w-7 h-7 rounded bg-sky-500/20 text-sky-400 flex items-center justify-center border border-sky-400/30">
                <Send className="w-4 h-4" />
              </div>
              <div>
                <h2 className="font-bold text-sm tracking-tight">การแจ้งเตือน Telegram Bot</h2>
                <p className="text-[11px] text-slate-300">บอทแจ้งเตือนเหตุการณ์, สถานะระบบ และส่ง DM ผู้ใช้</p>
              </div>
            </div>
            <span
              className={`px-2 py-0.5 rounded text-[10px] font-extrabold border ${
                telegramConfig.enabled
                  ? "bg-emerald-500/20 text-emerald-300 border-emerald-400/30"
                  : "bg-slate-700 text-slate-300 border-slate-600"
              }`}
            >
              {telegramConfig.enabled ? "เปิดใช้งาน Alert" : "ปิดชั่วคราว"}
            </span>
          </div>

          <form onSubmit={handleSaveTelegramConfig} className="p-5 space-y-4 flex-1 flex flex-col">
            {/* Bot Token */}
            <div>
              <label className="block text-xs font-bold text-slate-800 mb-1">
                Telegram Bot Token <span className="text-rose-500">*</span>
              </label>
              <div className="relative">
                <input
                  type={showBotToken ? "text" : "password"}
                  value={telegramConfig.bot_token || ""}
                  onChange={(e) =>
                    setTelegramConfig((prev) => ({ ...prev, bot_token: e.target.value }))
                  }
                  placeholder="เช่น 7654321098:AAHxy..."
                  className="w-full px-3 py-2 pr-10 bg-white border border-slate-300 rounded-lg font-mono text-xs text-slate-900 focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
                />
                <button
                  type="button"
                  onClick={() => setShowBotToken(!showBotToken)}
                  className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-600"
                >
                  {showBotToken ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                </button>
              </div>
              <p className="text-[11px] text-slate-500 mt-1">
                โทเค็นที่ได้จาก @BotFather ใช้ทั้งส่งเข้า Group Alert และส่งข้อความ DM ถึงพนักงาน (อิง AD Pager)
              </p>
            </div>

            {/* Group Chat ID */}
            <div>
              <div className="flex flex-wrap items-center justify-between gap-2 mb-1">
                <label className="block text-xs font-bold text-slate-800">
                  Group Chat ID สำหรับ Alert กลาง <span className="text-rose-500">*</span>
                </label>
                <button
                  type="button"
                  onClick={handleDiscoverTelegramChats}
                  disabled={discoveringChats}
                  className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-md bg-sky-50 hover:bg-sky-100 text-sky-800 border border-sky-300 text-[11px] font-bold transition cursor-pointer disabled:opacity-50"
                >
                  <RefreshCw className={`w-3 h-3 ${discoveringChats ? "animate-spin" : ""}`} />
                  <span>{discoveringChats ? "กำลังค้นหา..." : "🔍 ค้นหา Group Chat ID จาก Bot"}</span>
                </button>
              </div>
              <input
                type="text"
                value={telegramConfig.chat_id || ""}
                onChange={(e) =>
                  setTelegramConfig((prev) => ({ ...prev, chat_id: e.target.value }))
                }
                placeholder="เช่น -1001234567890 หรือหมายเลขแชทกลุ่ม"
                className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg font-mono text-xs text-slate-900 focus:outline-none focus:border-blue-500 focus:ring-1 focus:ring-blue-500"
              />
              <p className="text-[11px] text-slate-500 mt-1 leading-relaxed">
                ห้องแชทกลุ่ม IT/Security (รองรับ Supergroup <code>-100...</code>, Forum Topic <code>-100...:topic_id</code> และคั่นหลายห้องด้วยจุลภาค <code>,</code>) — อย่าลืมเพิ่ม Bot เข้ากลุ่มและอนุญาตสิทธิ์ส่งข้อความ
              </p>

              {/* Discovered Telegram Chats Helper */}
              {discoveredChatsResult && (
                <div
                  className={`mt-2 p-3 rounded-lg border text-[11px] space-y-2 ${
                    discoveredChatsResult.success
                      ? "bg-sky-50 border-sky-200 text-slate-800"
                      : "bg-rose-50 border-rose-200 text-rose-900"
                  }`}
                >
                  {discoveredChatsResult.bot_username && (
                    <div className="font-bold text-slate-900">
                      🤖 Bot ที่ใช้งาน:{" "}
                      <code className="px-1.5 py-0.5 rounded bg-white border border-slate-200 text-blue-700">
                        @{discoveredChatsResult.bot_username}
                      </code>
                      {discoveredChatsResult.bot_name ? ` (${discoveredChatsResult.bot_name})` : ""}
                    </div>
                  )}
                  {discoveredChatsResult.error ? (
                    <div className="font-medium">{discoveredChatsResult.error}</div>
                  ) : discoveredChatsResult.chats.length === 0 ? (
                    <div className="space-y-1 text-slate-700">
                      <div className="font-bold text-amber-800">{discoveredChatsResult.message}</div>
                      <ol className="list-decimal list-inside space-y-0.5">
                        <li>เพิ่ม <strong>@{discoveredChatsResult.bot_username}</strong> เข้าไปในกลุ่ม Telegram ที่ต้องการ</li>
                        <li>พิมพ์ข้อความ 1 ครั้งในกลุ่มนั้น (เช่น <code>/start</code> หรือ <code>hello</code>)</li>
                        <li>กดปุ่ม <strong>ค้นหา Group Chat ID จาก Bot</strong> อีกครั้ง แล้วกดเลือก ID ที่ระบบแสดงให้</li>
                      </ol>
                    </div>
                  ) : (
                    <div className="space-y-1.5">
                      <div className="font-bold text-emerald-800">{discoveredChatsResult.message}:</div>
                      {discoveredChatsResult.chats.map((c) => (
                        <div
                          key={c.suggested_target}
                          className="flex flex-wrap items-center justify-between gap-2 p-2 rounded bg-white border border-slate-200"
                        >
                          <div className="min-w-0">
                            <span className="font-bold text-slate-900">{c.title}</span>{" "}
                            <span className="px-1.5 py-0.5 rounded text-[10px] font-mono bg-slate-100 text-slate-600 border border-slate-200 uppercase">
                              {c.type}
                            </span>
                            {c.thread_id && (
                              <span className="ml-1 px-1.5 py-0.5 rounded text-[10px] font-mono bg-indigo-50 text-indigo-700 border border-indigo-200">
                                Topic #{c.thread_id}
                              </span>
                            )}
                            <div className="font-mono text-[11px] text-blue-700">{c.suggested_target}</div>
                          </div>
                          <button
                            type="button"
                            onClick={() =>
                              setTelegramConfig((prev) => ({ ...prev, chat_id: c.suggested_target }))
                            }
                            className="px-2.5 py-1 rounded bg-blue-600 hover:bg-blue-700 text-white text-[11px] font-bold cursor-pointer shrink-0"
                          >
                            เลือกใช้ ID นี้
                          </button>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              )}
            </div>

            {/* Settings Row */}
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 pt-1">
              <div>
                <label className="block text-xs font-bold text-slate-800 mb-1">
                  เวลาเริ่มส่งสรุปประจำวัน
                </label>
                <input
                  type="time"
                  value={telegramConfig.start_time || "08:00"}
                  onChange={(e) =>
                    setTelegramConfig((prev) => ({ ...prev, start_time: e.target.value }))
                  }
                  className="w-full px-3 py-1.5 bg-white border border-slate-300 rounded-lg text-xs font-bold text-slate-800 focus:outline-none focus:border-blue-500"
                />
              </div>

              <div>
                <label className="block text-xs font-bold text-slate-800 mb-1">
                  ความถี่ในการตรวจเช็ค (Interval)
                </label>
                <select
                  value={telegramConfig.interval_hours ?? 4}
                  onChange={(e) =>
                    setTelegramConfig((prev) => ({
                      ...prev,
                      interval_hours: parseInt(e.target.value, 10),
                    }))
                  }
                  className="w-full px-3 py-1.5 bg-white border border-slate-300 rounded-lg text-xs font-bold text-slate-800 focus:outline-none focus:border-blue-500"
                >
                  <option value={1}>ทุกๆ 1 ชั่วโมง</option>
                  <option value={2}>ทุกๆ 2 ชั่วโมง</option>
                  <option value={4}>ทุกๆ 4 ชั่วโมง (แนะนำ)</option>
                  <option value={6}>ทุกๆ 6 ชั่วโมง</option>
                  <option value={8}>ทุกๆ 8 ชั่วโมง</option>
                  <option value={12}>ทุกๆ 12 ชั่วโมง</option>
                  <option value={24}>วันละ 1 ครั้ง</option>
                </select>
              </div>
            </div>

            {/* Toggles */}
            <div className="space-y-2.5 pt-2">
              <label className="flex items-center space-x-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={telegramConfig.enabled}
                  onChange={(e) =>
                    setTelegramConfig((prev) => ({ ...prev, enabled: e.target.checked }))
                  }
                  className="w-4 h-4 text-blue-600 rounded border-slate-300 focus:ring-blue-500 cursor-pointer"
                />
                <span className="text-xs font-bold text-slate-800">
                  เปิดระบบส่ง Health Report และ Security Alert เข้ากลุ่มอัตโนมัติ
                </span>
              </label>

              <label className="flex items-center space-x-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={telegramConfig.notify_admins_enabled}
                  onChange={(e) =>
                    setTelegramConfig((prev) => ({
                      ...prev,
                      notify_admins_enabled: e.target.checked,
                    }))
                  }
                  className="w-4 h-4 text-blue-600 rounded border-slate-300 focus:ring-blue-500 cursor-pointer"
                />
                <span className="text-xs font-bold text-slate-800">
                  ส่งข้อความ DM แจ้งเตือนผู้ดูแลระบบแต่ละคนโดยตรงเมื่อระบบขัดข้อง
                </span>
              </label>
            </div>

            {/* Feedback message */}
            {telegramSaveMessage && (
              <div className="p-2.5 bg-emerald-50 border border-emerald-300 text-emerald-800 rounded-lg text-xs font-bold flex items-center space-x-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>{telegramSaveMessage}</span>
              </div>
            )}

            {telegramTestResult && (
              <div
                className={`p-2.5 border rounded-lg text-xs font-bold flex items-start space-x-1.5 ${
                  telegramTestResult.success
                    ? "bg-emerald-50 border-emerald-300 text-emerald-800"
                    : "bg-rose-50 border-rose-300 text-rose-800"
                }`}
              >
                {telegramTestResult.success ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                )}
                <span className="leading-relaxed">{telegramTestResult.message}</span>
              </div>
            )}

            {/* Buttons */}
            <div className="pt-3 mt-auto flex flex-col sm:flex-row items-center gap-2">
              <button
                type="submit"
                disabled={telegramSaving}
                className="w-full sm:flex-1 flex items-center justify-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg text-xs font-bold shadow-xs cursor-pointer transition"
              >
                {telegramSaving ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Save className="w-3.5 h-3.5" />
                )}
                <span>บันทึกการตั้งค่า Telegram</span>
              </button>

              <button
                type="button"
                onClick={handleTriggerTestTelegramAlert}
                disabled={telegramTestLoading}
                className="w-full sm:w-auto flex items-center justify-center space-x-1.5 px-4 py-2 bg-sky-50 hover:bg-sky-100 text-sky-800 border border-sky-300 rounded-lg text-xs font-bold shadow-2xs cursor-pointer transition"
              >
                {telegramTestLoading ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Send className="w-3.5 h-3.5 text-sky-600" />
                )}
                <span>ทดสอบส่ง Alert เข้ากลุ่ม</span>
              </button>
            </div>
          </form>
        </div>

        {/* CARD 2: Automated Sync Schedule */}
        <div className="bg-white rounded-xl border border-slate-300 shadow-sm overflow-hidden flex flex-col">
          <div className="px-5 py-4 bg-slate-900 text-white flex items-center justify-between">
            <div className="flex items-center space-x-2.5">
              <div className="w-7 h-7 rounded bg-blue-500/20 text-blue-400 flex items-center justify-center border border-blue-400/30">
                <Clock className="w-4 h-4" />
              </div>
              <div>
                <h2 className="font-bold text-sm tracking-tight">กำหนดเวลาซิงก์ข้อมูลอัตโนมัติ</h2>
                <p className="text-[11px] text-slate-300">ดึงบัญชีจาก AD และ Spoke Apps ทุกวัน</p>
              </div>
            </div>
            <span
              className={`px-2 py-0.5 rounded text-[10px] font-extrabold border ${
                syncSchedule.enabled
                  ? "bg-blue-500/20 text-blue-300 border-blue-400/30"
                  : "bg-slate-700 text-slate-300 border-slate-600"
              }`}
            >
              {syncSchedule.enabled ? "เปิดระบบ Sync" : "ปิดระบบ Sync"}
            </span>
          </div>

          <form onSubmit={handleSaveSyncSchedule} className="p-5 space-y-4 flex-1 flex flex-col">
            <div>
              <label className="block text-xs font-bold text-slate-800 mb-1">
                เวลาที่ทำงานประจำวัน (Bangkok Time UTC+7) <span className="text-rose-500">*</span>
              </label>
              <div className="flex items-center space-x-3">
                <input
                  type="time"
                  value={syncSchedule.time || "04:00"}
                  onChange={(e) =>
                    setSyncSchedule((prev) => ({ ...prev, time: e.target.value }))
                  }
                  className="px-3 py-2 bg-white border border-slate-300 rounded-lg text-sm font-bold font-mono text-slate-900 focus:outline-none focus:border-blue-500"
                />
                <span className="text-xs text-slate-500 font-medium">
                  ค่าเริ่มต้น: 04:00 น. (ช่วงเช้าตรู่ก่อนเริ่มวันทำงานเพื่อลดโหลดเซิร์ฟเวอร์)
                </span>
              </div>
            </div>

            <div className="pt-1">
              <label className="flex items-center space-x-2.5 cursor-pointer">
                <input
                  type="checkbox"
                  checked={syncSchedule.enabled}
                  onChange={(e) =>
                    setSyncSchedule((prev) => ({ ...prev, enabled: e.target.checked }))
                  }
                  className="w-4 h-4 text-blue-600 rounded border-slate-300 focus:ring-blue-500 cursor-pointer"
                />
                <span className="text-xs font-bold text-slate-800">
                  เปิดการทำงานอัตโนมัติประจำวัน (Background Scheduler Daemon)
                </span>
              </label>
            </div>

            {/* Run Info Box */}
            <div className="p-4 rounded-lg bg-slate-50 border border-slate-200 text-xs space-y-2.5">
              <div className="flex justify-between items-center">
                <span className="text-slate-500 font-medium">รอบการซิงก์ถัดไป:</span>
                <span className="font-mono text-blue-800 font-bold">
                  {syncSchedule.next_run_at ? formatDateTime(syncSchedule.next_run_at) : "ยังไม่มีกำหนด"}
                </span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-slate-500 font-medium">รอบที่ทำงานล่าสุด:</span>
                <span className="font-mono text-slate-800 font-bold">
                  {syncSchedule.last_run_at ? formatDateTime(syncSchedule.last_run_at) : "ยังไม่เคยทำงาน"}
                </span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-slate-500 font-medium">สถานะรอบล่าสุด:</span>
                <span
                  className={`px-2 py-0.5 rounded text-[10px] font-black border ${
                    syncSchedule.last_status === "SUCCESS"
                      ? "bg-emerald-100 text-emerald-900 border-emerald-300"
                      : syncSchedule.last_status === "PARTIAL_SUCCESS"
                      ? "bg-amber-100 text-amber-900 border-amber-300"
                      : "bg-slate-200 text-slate-700 border-slate-300"
                  }`}
                >
                  {syncSchedule.last_status || "IDLE"}
                </span>
              </div>
              {syncSchedule.last_summary && (
                <div className="text-[11px] text-slate-600 pt-1 border-t border-slate-200 font-mono">
                  {syncSchedule.last_summary}
                </div>
              )}
            </div>

            {/* Feedback message */}
            {syncSaveMessage && (
              <div className="p-2.5 bg-emerald-50 border border-emerald-300 text-emerald-800 rounded-lg text-xs font-bold flex items-center space-x-1.5">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>{syncSaveMessage}</span>
              </div>
            )}

            {syncAllResult && (
              <div className="p-2.5 bg-blue-50 border border-blue-300 text-blue-900 rounded-lg text-xs font-bold flex items-start space-x-1.5">
                <Zap className="w-4 h-4 text-blue-600 shrink-0 mt-0.5" />
                <div className="flex-1">
                  <div>{syncAllResult.summary}</div>
                  <div className="text-[10px] font-normal text-blue-700 mt-1">
                    สำเร็จ {syncAllResult.success_count}/{syncAllResult.total_apps} ระบบ
                  </div>
                </div>
              </div>
            )}

            {/* Buttons */}
            <div className="pt-3 mt-auto flex flex-col sm:flex-row items-center gap-2">
              <button
                type="submit"
                disabled={syncSaving}
                className="w-full sm:flex-1 flex items-center justify-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg text-xs font-bold shadow-xs cursor-pointer transition"
              >
                {syncSaving ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Save className="w-3.5 h-3.5" />
                )}
                <span>บันทึกเวลากำหนดการ Sync</span>
              </button>
            </div>
          </form>
        </div>
      </div>

      {/* CARD: Real-Time AD Monitor & Hourly Telegram Alert Engine */}
      <div className="bg-white rounded-xl border border-slate-300 shadow-sm overflow-hidden flex flex-col">
        <div className="px-5 py-4 bg-slate-900 text-white flex flex-col sm:flex-row sm:items-center justify-between gap-3">
          <div className="flex items-center space-x-2.5">
            <div className="w-8 h-8 rounded-lg bg-emerald-500/20 text-emerald-400 flex items-center justify-center border border-emerald-400/30">
              <Radio className="w-4 h-4 animate-pulse" />
            </div>
            <div>
              <div className="flex items-center space-x-2">
                <h2 className="font-bold text-sm tracking-tight">
                  ระบบเฝ้าระวัง AD Sync Agent &amp; แจ้งเตือน Telegram ฉุกเฉิน
                </h2>
                <span className="px-2 py-0.5 rounded text-[10px] font-black bg-emerald-500/20 text-emerald-300 border border-emerald-400/30 uppercase">
                  ตรวจทุก {selectedInterval >= 60 ? `${selectedInterval / 60} นาที` : `${selectedInterval} วินาที`}
                </span>
              </div>
              <p className="text-[11px] text-slate-300 mt-0.5">
                ตรวจสอบ AD ทุก {selectedInterval >= 60 ? `${selectedInterval / 60} นาที` : `${selectedInterval} วินาที`} • แจ้งเตือนทันทีเมื่อ OFF • เตือนซ้ำทุก 1 ชั่วโมง จนกว่าจะกลับมาเป็น ON
              </p>
            </div>
          </div>

          <div className="flex items-center space-x-2">
            {(() => {
              const clusterStatus =
                adMonitor?.current_status ||
                liveHealth?.ad_sync_agent?.cluster_status ||
                ((adMonitor?.is_online ?? liveHealth?.ad_sync_agent.is_online) ? "ONLINE" : "OFFLINE");
              const onlineCnt = adMonitor?.online_count ?? liveHealth?.ad_sync_agent?.online_count ?? (clusterStatus === "OFFLINE" ? 0 : 1);
              const totalCnt = adMonitor?.total_count ?? liveHealth?.ad_sync_agent?.total_count ?? 1;
              const badgeCls =
                clusterStatus === "ONLINE"
                  ? "bg-emerald-500/20 text-emerald-300 border-emerald-400/40"
                  : clusterStatus === "DEGRADED"
                  ? "bg-amber-500/20 text-amber-300 border-amber-400/40"
                  : "bg-rose-500/20 text-rose-300 border-rose-400/40";
              const dotCls =
                clusterStatus === "ONLINE"
                  ? "bg-emerald-400 animate-ping"
                  : clusterStatus === "DEGRADED"
                  ? "bg-amber-400 animate-pulse"
                  : "bg-rose-400";
              const label =
                clusterStatus === "ONLINE"
                  ? `🟢 ONLINE (${onlineCnt}/${totalCnt})`
                  : clusterStatus === "DEGRADED"
                  ? `🟡 DEGRADED (${onlineCnt}/${totalCnt} • Failover)`
                  : `🔴 OFFLINE (0/${totalCnt})`;
              return (
                <span className={`px-3 py-1 rounded-full text-xs font-black border flex items-center space-x-1.5 shadow-2xs ${badgeCls}`}>
                  <span className={`w-2 h-2 rounded-full ${dotCls}`}></span>
                  <span>{label}</span>
                </span>
              );
            })()}

            <button
              type="button"
              onClick={handleCheckAdNow}
              disabled={adChecking}
              className="flex items-center space-x-1 px-3 py-1 bg-white/10 hover:bg-white/20 text-white rounded-lg text-xs font-bold transition shadow-2xs cursor-pointer"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${adChecking ? "animate-spin" : ""}`} />
              <span>ตรวจเช็คทันที</span>
            </button>
          </div>
        </div>

        <div className="p-5 space-y-4">
          {/* Rules Banner */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="p-3 bg-rose-50/80 rounded-xl border border-rose-200 text-xs">
              <div className="font-extrabold text-rose-900 flex items-center space-x-1.5 mb-1">
                <span>🚨 กฎที่ 1: แจ้งเตือนทันทีเมื่อหลุด</span>
              </div>
              <p className="text-[11px] text-slate-700 leading-relaxed">
                เมื่อสถานะของ AD เปลี่ยนเป็น <b>OFF (Offline / Unreachable)</b> ระบบจะยิง Telegram แจ้งเตือนแอดมินและกลุ่มทันที
              </p>
            </div>

            <div className="p-3 bg-amber-50/80 rounded-xl border border-amber-200 text-xs">
              <div className="font-extrabold text-amber-900 flex items-center space-x-1.5 mb-1">
                <span>⏱️ กฎที่ 2: เตือนซ้ำทุกๆ 1 ชั่วโมง</span>
              </div>
              <p className="text-[11px] text-slate-700 leading-relaxed">
                ตราบใดที่ยังไม่สามารถติดต่อ AD ได้ ระบบจะส่งแจ้งเตือนเตือนซ้ำต่อเนื่อง<b>ทุกๆ 1 ชั่วโมง (3,600 วินาที)</b>
              </p>
            </div>

            <div className="p-3 bg-emerald-50/80 rounded-xl border border-emerald-200 text-xs">
              <div className="font-extrabold text-emerald-900 flex items-center space-x-1.5 mb-1">
                <span>✅ กฎที่ 3: สรุปเมื่อกลับมาเป็น ON</span>
              </div>
              <p className="text-[11px] text-slate-700 leading-relaxed">
                เมื่อ AD กลับมาเป็น <b>ON (Online)</b> ระบบจะส่งข้อความแจ้งกู้คืนสำเร็จทันที พร้อมคำนวณเวลารวมที่ล่ม (Downtime)
              </p>
            </div>
          </div>

          {/* Configurable Probe Interval Box */}
          <form
            onSubmit={handleSaveAdInterval}
            className="p-3.5 rounded-xl border border-blue-200 bg-blue-50/60 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
          >
            <div className="space-y-0.5">
              <div className="font-extrabold text-blue-950 flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-blue-600" />
                <span>ความถี่ในการตรวจสอบสถานะ AD (Probe Interval):</span>
                <span className="px-1.5 py-0.5 rounded text-[10px] bg-blue-200 text-blue-900 font-black">
                  กำหนดค่าได้โดย Admin
                </span>
              </div>
              <p className="text-[11px] text-blue-800">
                กำหนดระยะเวลาที่ระบบจะวนรอบตรวจสอบความพร้อมของ AD Gateway อัตโนมัติ (ค่าเริ่มต้น: ทุก 1 นาที)
              </p>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <select
                value={selectedInterval}
                onChange={(e) => setSelectedInterval(parseInt(e.target.value, 10))}
                className="px-3 py-1.5 bg-white border border-blue-300 rounded-lg text-xs font-bold text-slate-800 focus:outline-none focus:border-blue-500 shadow-2xs"
              >
                <option value={30}>ทุกๆ 30 วินาที</option>
                <option value={60}>ทุกๆ 1 นาที (ค่าเริ่มต้น / แนะนำ)</option>
                <option value={120}>ทุกๆ 2 นาที</option>
                <option value={180}>ทุกๆ 3 นาที</option>
                <option value={300}>ทุกๆ 5 นาที</option>
                <option value={600}>ทุกๆ 10 นาที</option>
              </select>

              <button
                type="submit"
                disabled={adIntervalSaving}
                className="flex items-center space-x-1 px-3 py-1.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg text-xs font-bold transition shadow-xs cursor-pointer"
              >
                {adIntervalSaving ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Save className="w-3.5 h-3.5" />
                )}
                <span>บันทึกความถี่</span>
              </button>
            </div>
          </form>

          {adIntervalSaveMessage && (
            <div className="p-2.5 bg-emerald-50 border border-emerald-300 text-emerald-800 rounded-lg text-xs font-bold flex items-center space-x-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>{adIntervalSaveMessage}</span>
            </div>
          )}

          {/* Status Metrics Box */}
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <div className="text-slate-500 font-medium text-[11px]">สถานะคลัสเตอร์:</div>
              <div className="font-mono font-bold text-slate-900 mt-0.5">
                {(() => {
                  const st =
                    adMonitor?.current_status ||
                    liveHealth?.ad_sync_agent?.cluster_status ||
                    ((adMonitor?.is_online ?? liveHealth?.ad_sync_agent.is_online) ? "ONLINE" : "OFFLINE");
                  const oc = adMonitor?.online_count ?? liveHealth?.ad_sync_agent?.online_count ?? (st === "OFFLINE" ? 0 : 1);
                  const tc = adMonitor?.total_count ?? liveHealth?.ad_sync_agent?.total_count ?? 1;
                  if (st === "ONLINE") return `ONLINE (${oc}/${tc} พร้อมใช้งาน)`;
                  if (st === "DEGRADED") return `DEGRADED (${oc}/${tc} ผ่าน Failover)`;
                  return `OFFLINE (0/${tc} ตัดการเชื่อมต่อ)`;
                })()}
              </div>
            </div>

            <div>
              <div className="text-slate-500 font-medium text-[11px]">ตรวจวัดล่าสุด:</div>
              <div className="font-mono font-bold text-slate-800 mt-0.5">
                {adMonitor?.last_check_at ? formatDateTime(adMonitor.last_check_at) : (liveHealth?.timestamp_bkk || "กำลังตรวจวัด")}
              </div>
            </div>

            <div>
              <div className="text-slate-500 font-medium text-[11px]">Response Latency:</div>
              <div className="font-mono font-bold text-slate-800 mt-0.5">
                {adMonitor?.last_latency_ms ?? liveHealth?.ad_sync_agent.latency_ms ?? 0} ms
              </div>
            </div>

            <div>
              <div className="text-slate-500 font-medium text-[11px]">ความถี่ที่ตั้งไว้:</div>
              <div className="font-mono font-bold text-blue-800 mt-0.5">
                ทุก {selectedInterval >= 60 ? `${selectedInterval / 60} นาที` : `${selectedInterval} วินาที`}
              </div>
            </div>
          </div>

          {/* Per-Node AD Gateway / VPN Status Table */}
          {(() => {
            const monitorNodes =
              adMonitor?.servers_list && adMonitor.servers_list.length > 0
                ? adMonitor.servers_list
                : liveHealth?.ad_sync_agent?.servers?.map((s) => ({
                    id: s.id,
                    name: s.name,
                    short_label: s.short_label,
                    role_label: s.role_label,
                    priority: s.priority,
                    is_primary: s.is_primary,
                    url: s.url,
                    channel_type: s.channel_type,
                    current_status: (s.is_online ? "ONLINE" : "OFFLINE") as "ONLINE" | "OFFLINE",
                    is_online: s.is_online,
                    offline_since: null as string | null,
                    last_latency_ms: s.latency_ms,
                    last_message: s.message,
                  })) || [];
            if (monitorNodes.length === 0) return null;
            return (
              <div className="rounded-xl border border-slate-200 overflow-hidden bg-white">
                <div className="px-3.5 py-2 bg-slate-100 border-b border-slate-200 text-[11px] font-extrabold text-slate-700 flex items-center justify-between">
                  <span>สถานะรายช่องทาง AD Gateway / VPN Server (Monitor อิสระทุกเครื่อง)</span>
                  <span className="font-mono text-slate-500">{monitorNodes.length} ช่องทาง</span>
                </div>
                <div className="overflow-x-auto">
                  <table className="w-full text-xs text-left">
                    <thead className="bg-slate-50 text-slate-600 border-b border-slate-200 text-[11px]">
                      <tr>
                        <th className="px-3 py-2 font-bold">ป้าย / บทบาท</th>
                        <th className="px-3 py-2 font-bold">ชื่อช่องทาง &amp; Endpoint</th>
                        <th className="px-3 py-2 font-bold">สถานะ</th>
                        <th className="px-3 py-2 font-bold">Latency</th>
                        <th className="px-3 py-2 font-bold">รายละเอียด / ขัดข้องตั้งแต่</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {monitorNodes.map((n, idx) => (
                        <tr key={n.id || idx} className={n.is_online ? "" : "bg-rose-50/40"}>
                          <td className="px-3 py-2 whitespace-nowrap">
                            <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-slate-900 text-white font-mono text-[10px] font-bold">
                              {n.short_label || `AD${idx + 1}`}
                            </span>
                            <span className="ml-1.5 text-[10px] font-bold text-slate-600">
                              {n.role_label || (idx === 0 ? "PRIMARY" : `FAILOVER #${idx}`)}
                            </span>
                          </td>
                          <td className="px-3 py-2">
                            <div className="font-bold text-slate-900">{n.name}</div>
                            <div className="font-mono text-[11px] text-blue-700">{n.url}</div>
                          </td>
                          <td className="px-3 py-2 whitespace-nowrap">
                            <span
                              className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-extrabold border ${
                                n.is_online
                                  ? "bg-emerald-50 text-emerald-800 border-emerald-300"
                                  : "bg-rose-50 text-rose-800 border-rose-300"
                              }`}
                            >
                              <span className={`w-1.5 h-1.5 rounded-full ${n.is_online ? "bg-emerald-500" : "bg-rose-500"}`}></span>
                              {n.is_online ? "ONLINE" : "OFFLINE"}
                            </span>
                          </td>
                          <td className="px-3 py-2 font-mono font-bold text-slate-700 whitespace-nowrap">
                            {n.last_latency_ms ?? 0} ms
                          </td>
                          <td className="px-3 py-2 text-[11px] text-slate-600">
                            <div>{n.last_message || "-"}</div>
                            {n.offline_since && (
                              <div className="text-rose-700 font-semibold mt-0.5">
                                ขัดข้องตั้งแต่: {formatDateTime(n.offline_since)}
                              </div>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </div>
            );
          })()}

          {/* Test Alert Buttons */}
          <div className="pt-2 border-t border-slate-200">
            <div className="text-xs font-bold text-slate-800 mb-2 flex items-center justify-between">
              <span>🧪 ทดสอบการส่งข้อความแจ้งเตือน AD ไปยัง Telegram:</span>
              <span className="text-[11px] text-slate-500 font-normal">
                (ใช้ Bot Token และ Chat ID ที่กำหนดไว้ด้านบน)
              </span>
            </div>

            <div className="flex flex-wrap gap-2">
              <button
                type="button"
                onClick={() => handleTestAdAlert("OFFLINE_IMMEDIATE")}
                disabled={adTestLoading}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-300 rounded-lg text-xs font-bold transition shadow-2xs cursor-pointer"
              >
                <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                <span>🚨 ทดสอบจำลอง: AD หลุด (OFFLINE ทันที)</span>
              </button>

              <button
                type="button"
                onClick={() => handleTestAdAlert("OFFLINE_REMINDER")}
                disabled={adTestLoading}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-lg text-xs font-bold transition shadow-2xs cursor-pointer"
              >
                <Clock className="w-3.5 h-3.5 text-amber-600" />
                <span>⚠️ ทดสอบจำลอง: เตือนซ้ำทุก 1 ชม. (Hourly Reminder)</span>
              </button>

              <button
                type="button"
                onClick={() => handleTestAdAlert("ONLINE_RECOVERED")}
                disabled={adTestLoading}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-300 rounded-lg text-xs font-bold transition shadow-2xs cursor-pointer"
              >
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                <span>✅ ทดสอบจำลอง: กู้คืนสำเร็จ (ONLINE Recovery)</span>
              </button>
            </div>

            {adTestResult && (
              <div
                className={`mt-3 p-2.5 border rounded-lg text-xs font-bold flex items-start space-x-1.5 ${
                  adTestResult.success
                    ? "bg-emerald-50 border-emerald-300 text-emerald-800"
                    : "bg-rose-50 border-rose-300 text-rose-800"
                }`}
              >
                {adTestResult.success ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                )}
                <span>{adTestResult.message}</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* SAP Business One Real-Time Status Monitor & Downtime Alert Card */}
      <div className="bg-white rounded-xl border border-slate-300 shadow-sm overflow-hidden">
        <div className="p-4 bg-[#0b1329] text-white flex items-center justify-between border-b border-slate-800">
          <div className="flex items-center space-x-2.5">
            <div className="w-7 h-7 rounded bg-amber-500/20 text-amber-400 flex items-center justify-center border border-amber-400/30">
              <Database className="w-4 h-4" />
            </div>
            <div>
              <h2 className="font-bold text-sm tracking-tight flex items-center gap-2">
                <span>ระบบตรวจสอบสถานะ SAP Business One (ERP) Real-Time & แจ้งเตือน Downtime</span>
                <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-amber-500/30 text-amber-300 border border-amber-400/30">
                  SAP_B1
                </span>
              </h2>
              <p className="text-[11px] text-slate-300">
                ตรวจสอบความพร้อมของ Service Layer และแจ้งเตือนทีม IT/ERP ผ่าน Telegram ทันทีเมื่อระบบขัดข้องหรือกู้คืน
              </p>
            </div>
          </div>
          <div className="flex items-center gap-2">
            <span
              className={`px-2.5 py-1 rounded-md text-xs font-bold border flex items-center space-x-1.5 shadow-2xs ${
                (sapMonitor?.is_online ?? true)
                  ? "bg-emerald-500/20 text-emerald-300 border-emerald-400/30"
                  : "bg-rose-500/20 text-rose-300 border-rose-400/30"
              }`}
            >
              <span className={`w-2 h-2 rounded-full ${(sapMonitor?.is_online ?? true) ? "bg-emerald-400 animate-ping" : "bg-rose-400"}`}></span>
              <span>{(sapMonitor?.is_online ?? true) ? "🟢 ONLINE ปกติ" : "🔴 OFFLINE ขัดข้อง"}</span>
            </span>
          </div>
        </div>

        <div className="p-5 space-y-4">
          {/* 3-Phase Alert Rules Info */}
          <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="p-3 bg-rose-50/80 rounded-xl border border-rose-200 text-xs">
              <div className="font-extrabold text-rose-900 flex items-center space-x-1.5 mb-1">
                <span>🚨 กฎที่ 1: ตรวจพบขัดข้อง เตือนด่วนทันที</span>
              </div>
              <p className="text-[11px] text-slate-700 leading-relaxed">
                เมื่อตรวจพบ HTTP 502/Timeout ระบบจะรีไทรย์ยืนยัน (Anti-Flapping) และส่ง Telegram Alert เข้ากลุ่ม IT ทันที
              </p>
            </div>

            <div className="p-3 bg-amber-50/80 rounded-xl border border-amber-200 text-xs">
              <div className="font-extrabold text-amber-900 flex items-center space-x-1.5 mb-1">
                <span>⏱️ กฎที่ 2: เตือนซ้ำทุกๆ 1 ชั่วโมง</span>
              </div>
              <p className="text-[11px] text-slate-700 leading-relaxed">
                ตราบใดที่ยังไม่สามารถติดต่อ SAP Service Layer ได้ ระบบจะส่งแจ้งเตือนเตือนซ้ำต่อเนื่อง<b>ทุกๆ 1 ชั่วโมง</b>
              </p>
            </div>

            <div className="p-3 bg-emerald-50/80 rounded-xl border border-emerald-200 text-xs">
              <div className="font-extrabold text-emerald-900 flex items-center space-x-1.5 mb-1">
                <span>✅ กฎที่ 3: สรุปเมื่อกลับมาเป็น Online</span>
              </div>
              <p className="text-[11px] text-slate-700 leading-relaxed">
                เมื่อ SAP B1 กลับมา <b>ONLINE</b> ระบบจะส่งข้อความแจ้งกู้คืนสำเร็จทันที พร้อมคำนวณเวลารวมที่ขัดข้อง (Downtime)
              </p>
            </div>
          </div>

          {/* Configurable Probe Interval Box */}
          <form
            onSubmit={handleSaveSapInterval}
            className="p-3.5 rounded-xl border border-amber-200 bg-amber-50/60 flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs"
          >
            <div className="space-y-0.5">
              <div className="font-extrabold text-amber-950 flex items-center gap-1.5">
                <Clock className="w-4 h-4 text-amber-600" />
                <span>ความถี่ในการตรวจสอบสถานะ SAP B1 (Probe Interval):</span>
                <span className="px-1.5 py-0.5 rounded text-[10px] bg-amber-200 text-amber-900 font-black">
                  กำหนดค่าได้โดย Admin
                </span>
              </div>
              <p className="text-[11px] text-amber-800">
                กำหนดระยะเวลาที่ระบบจะวนรอบตรวจสอบความพร้อมของ SAP B1 Service Layer อัตโนมัติ (ค่าเริ่มต้น: ทุก 5 นาที)
              </p>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              <select
                value={selectedSapInterval}
                onChange={(e) => setSelectedSapInterval(parseInt(e.target.value, 10))}
                className="px-3 py-1.5 bg-white border border-amber-300 rounded-lg text-xs font-bold text-slate-800 focus:outline-none focus:border-amber-500 shadow-2xs"
              >
                <option value={60}>ทุกๆ 1 นาที (60 วินาที)</option>
                <option value={120}>ทุกๆ 2 นาที (120 วินาที)</option>
                <option value={180}>ทุกๆ 3 นาที (180 วินาที)</option>
                <option value={300}>ทุกๆ 5 นาที (300 วินาที - แนะนำ)</option>
                <option value={600}>ทุกๆ 10 นาที (600 วินาที)</option>
                <option value={900}>ทุกๆ 15 นาที (900 วินาที)</option>
                <option value={1800}>ทุกๆ 30 นาที (1800 วินาที)</option>
                <option value={3600}>ทุกๆ 1 ชั่วโมง (3600 วินาที)</option>
              </select>

              <button
                type="submit"
                disabled={sapIntervalSaving}
                className="flex items-center space-x-1 px-3 py-1.5 bg-amber-600 hover:bg-amber-700 disabled:opacity-50 text-white rounded-lg text-xs font-bold transition shadow-xs cursor-pointer"
              >
                {sapIntervalSaving ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Save className="w-3.5 h-3.5" />
                )}
                <span>บันทึกความถี่</span>
              </button>
            </div>
          </form>

          {sapIntervalSaveMessage && (
            <div className="p-2.5 bg-emerald-50 border border-emerald-300 text-emerald-800 rounded-lg text-xs font-bold flex items-center space-x-1.5">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>{sapIntervalSaveMessage}</span>
            </div>
          )}

          {/* Status Metrics Box */}
          <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
            <div>
              <div className="text-slate-500 font-medium text-[11px]">สถานะปัจจุบัน:</div>
              <div className="font-mono font-bold text-slate-900 mt-0.5">
                {(sapMonitor?.is_online ?? true) ? "ONLINE (พร้อมใช้งาน)" : "OFFLINE (ตัดการเชื่อมต่อ)"}
              </div>
            </div>

            <div>
              <div className="text-slate-500 font-medium text-[11px]">ตรวจวัดล่าสุด:</div>
              <div className="font-mono text-slate-700 mt-0.5">
                {sapMonitor?.last_check_at ? formatDateTime(sapMonitor.last_check_at) : "กำลังตรวจวัด"}
              </div>
            </div>

            <div>
              <div className="text-slate-500 font-medium text-[11px]">Response Latency:</div>
              <div className="font-mono text-slate-700 mt-0.5">
                {sapMonitor?.last_latency_ms ?? 0} ms
              </div>
            </div>

            <div>
              <div className="text-slate-500 font-medium text-[11px]">ความถี่ที่ตั้งไว้:</div>
              <div className="font-mono text-slate-700 mt-0.5 font-bold text-amber-700">
                ทุกๆ {(sapMonitor?.check_interval_seconds ?? selectedSapInterval) >= 60 ? `${(sapMonitor?.check_interval_seconds ?? selectedSapInterval) / 60} นาที` : `${sapMonitor?.check_interval_seconds ?? selectedSapInterval} วินาที`}
              </div>
            </div>
          </div>

          {/* Diagnostic & Testing Buttons */}
          <div className="p-3.5 rounded-xl border border-slate-200 bg-slate-50/70">
            <div className="text-xs font-bold text-slate-700 mb-2.5 flex items-center justify-between">
              <span className="flex items-center gap-1.5">
                <Bell className="w-3.5 h-3.5 text-slate-600" />
                <span>เครื่องมือตรวจสอบสดและทดสอบสัญญาณแจ้งเตือน SAP B1 (Admin Diagnostic):</span>
              </span>
              <button
                type="button"
                onClick={handleCheckSapNow}
                disabled={sapChecking}
                className="flex items-center space-x-1.5 px-3 py-1 bg-white hover:bg-slate-100 text-slate-800 border border-slate-300 rounded-lg text-xs font-bold transition shadow-2xs cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${sapChecking ? "animate-spin text-amber-600" : "text-slate-600"}`} />
                <span>{sapChecking ? "กำลังตรวจสอบ..." : "ตรวจสอบสถานะทันที (Force Check)"}</span>
              </button>
            </div>

            <div className="flex flex-wrap gap-2 text-xs">
              <button
                type="button"
                onClick={() => handleTestSapAlert("OFFLINE_IMMEDIATE")}
                disabled={sapTestLoading}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-300 rounded-lg text-xs font-bold transition shadow-2xs cursor-pointer"
              >
                <AlertTriangle className="w-3.5 h-3.5 text-rose-600" />
                <span>🚨 ทดสอบจำลอง: ขัดข้องทันที (OFFLINE Alert)</span>
              </button>

              <button
                type="button"
                onClick={() => handleTestSapAlert("OFFLINE_REMINDER")}
                disabled={sapTestLoading}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 rounded-lg text-xs font-bold transition shadow-2xs cursor-pointer"
              >
                <Clock className="w-3.5 h-3.5 text-amber-600" />
                <span>⚠️ ทดสอบจำลอง: เตือนซ้ำทุก 1 ชม. (Hourly Reminder)</span>
              </button>

              <button
                type="button"
                onClick={() => handleTestSapAlert("ONLINE_RECOVERED")}
                disabled={sapTestLoading}
                className="flex items-center space-x-1.5 px-3 py-1.5 bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border border-emerald-300 rounded-lg text-xs font-bold transition shadow-2xs cursor-pointer"
              >
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                <span>✅ ทดสอบจำลอง: กู้คืนสำเร็จ (ONLINE Recovery)</span>
              </button>
            </div>

            {sapTestResult && (
              <div
                className={`mt-3 p-2.5 border rounded-lg text-xs font-bold flex items-start space-x-1.5 ${
                  sapTestResult.success
                    ? "bg-emerald-50 border-emerald-300 text-emerald-800"
                    : "bg-rose-50 border-rose-300 text-rose-800"
                }`}
              >
                {sapTestResult.success ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                )}
                <span>{sapTestResult.message}</span>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* CARD 3 & 4: Active Directory Redundant Gateway Cluster & Live Health */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        {/* Active Directory Redundant Multi-VPN Cluster Configuration */}
        <div className="bg-white rounded-xl border border-slate-300 shadow-sm p-5 space-y-4">
          <div className="flex flex-wrap items-center justify-between gap-2 pb-2 border-b border-slate-200">
            <div className="flex items-center space-x-2.5">
              <Shield className="w-5 h-5 text-blue-700" />
              <div>
                <h3 className="font-bold text-sm text-slate-900">
                  Redundant AD Gateway &amp; Multi-VPN Cluster
                </h3>
                <p className="text-[11px] text-slate-500">
                  กำหนด AD Auth Server มากกว่า 1 ช่องทาง (Primary / VPN Channel สำรอง) พร้อม Smart Failover
                </p>
              </div>
            </div>
            <div className="flex items-center gap-1.5">
              <button
                type="button"
                onClick={handlePingAdCluster}
                disabled={adClusterPinging}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 text-[11px] font-bold border border-slate-300 cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3 h-3 ${adClusterPinging ? "animate-spin" : ""}`} />
                <span>ทดสอบทุกเครื่อง</span>
              </button>
              <button
                type="button"
                onClick={handleAddAdServer}
                className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg bg-blue-50 hover:bg-blue-100 text-blue-700 text-[11px] font-bold border border-blue-200 cursor-pointer"
              >
                <Plus className="w-3 h-3" />
                <span>เพิ่ม VPN Server</span>
              </button>
            </div>
          </div>

          {adClusterMessage && (
            <div
              className={`p-2.5 rounded-lg text-xs font-semibold flex items-center gap-2 border ${
                adClusterMessage.type === "success"
                  ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                  : "bg-rose-50 border-rose-200 text-rose-800"
              }`}
            >
              {adClusterMessage.type === "success" ? (
                <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
              ) : (
                <AlertTriangle className="w-4 h-4 shrink-0 text-rose-600" />
              )}
              <span>{adClusterMessage.text}</span>
            </div>
          )}

          {/* Ordered Server List */}
          <div className="space-y-2.5">
            {adCluster.servers.map((srv, idx) => {
              const pingInfo = adClusterPingResults[srv.id] || adClusterPingResults[srv.url];
              return (
                <div
                  key={srv.id || idx}
                  className={`p-3 rounded-lg border space-y-2 transition-colors ${
                    srv.enabled ? "bg-slate-50/80 border-slate-200" : "bg-slate-100/60 border-slate-200 opacity-65"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2 min-w-0">
                      <span className="inline-flex items-center justify-center px-1.5 py-0.5 rounded bg-blue-700 text-white text-[10px] font-black shrink-0">
                        #{idx + 1} {idx === 0 ? "PRIMARY" : "FAILOVER"}
                      </span>
                      <input
                        type="text"
                        value={srv.name}
                        onChange={(e) => handleUpdateAdServer(idx, { name: e.target.value })}
                        placeholder="ชื่อช่องทาง (เช่น VPN Channel 2)"
                        className="text-xs font-bold text-slate-900 bg-white border border-slate-300 rounded px-2 py-1 w-48 sm:w-56 focus:outline-none focus:border-blue-500"
                      />
                    </div>
                    <div className="flex items-center gap-1 shrink-0">
                      {pingInfo && (
                        <span
                          className={`text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                            pingInfo.is_online
                              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                              : "bg-rose-50 text-rose-700 border-rose-200"
                          }`}
                          title={pingInfo.message}
                        >
                          {pingInfo.is_online ? `ONLINE ${pingInfo.latency_ms}ms` : "OFFLINE"}
                        </span>
                      )}
                      <button
                        type="button"
                        onClick={() => handleUpdateAdServer(idx, { enabled: !srv.enabled })}
                        className={`px-2 py-0.5 rounded text-[10px] font-bold border cursor-pointer ${
                          srv.enabled
                            ? "bg-emerald-100 text-emerald-800 border-emerald-300"
                            : "bg-slate-200 text-slate-600 border-slate-300"
                        }`}
                      >
                        {srv.enabled ? "เปิด" : "ปิด"}
                      </button>
                      <button
                        type="button"
                        onClick={() => handleMoveAdServer(idx, -1)}
                        disabled={idx === 0}
                        className="p-1 rounded bg-white border border-slate-200 text-slate-500 hover:text-slate-800 disabled:opacity-30 cursor-pointer"
                        title="เลื่อนขึ้น (ความสำคัญสูงขึ้น)"
                      >
                        <ArrowUp className="w-3 h-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleMoveAdServer(idx, 1)}
                        disabled={idx === adCluster.servers.length - 1}
                        className="p-1 rounded bg-white border border-slate-200 text-slate-500 hover:text-slate-800 disabled:opacity-30 cursor-pointer"
                        title="เลื่อนลง"
                      >
                        <ArrowDown className="w-3 h-3" />
                      </button>
                      <button
                        type="button"
                        onClick={() => handleRemoveAdServer(idx)}
                        disabled={adCluster.servers.length <= 1}
                        className="p-1 rounded bg-white border border-rose-200 text-rose-500 hover:bg-rose-50 disabled:opacity-30 cursor-pointer"
                        title="ลบ Server นี้"
                      >
                        <Trash2 className="w-3 h-3" />
                      </button>
                    </div>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-12 gap-2">
                    <div className="sm:col-span-6">
                      <label className="block text-[10px] text-slate-500 font-semibold mb-0.5">Endpoint URL (HTTP/HTTPS)</label>
                      <input
                        type="text"
                        value={srv.url}
                        onChange={(e) => handleUpdateAdServer(idx, { url: e.target.value })}
                        placeholder="http://172.18.0.1:3100 หรือ http://10.8.0.5:3100"
                        className="w-full font-mono text-xs bg-white border border-slate-300 rounded px-2 py-1 text-slate-800 focus:outline-none focus:border-blue-500"
                      />
                    </div>
                    <div className="sm:col-span-4">
                      <label className="block text-[10px] text-slate-500 font-semibold mb-0.5">ประเภทช่องทาง</label>
                      <select
                        value={srv.channel_type}
                        onChange={(e) => handleUpdateAdServer(idx, { channel_type: e.target.value })}
                        className="w-full text-xs bg-white border border-slate-300 rounded px-2 py-1 text-slate-800 focus:outline-none focus:border-blue-500"
                      >
                        <option value="SSH_TUNNEL">SSH Tunnel (Docker Bridge)</option>
                        <option value="VPN_CHANNEL">VPN Channel (On-Prem Server)</option>
                        <option value="DIRECT_HTTPS">Direct HTTPS / Cloudflare</option>
                      </select>
                    </div>
                    <div className="sm:col-span-2">
                      <label className="block text-[10px] text-slate-500 font-semibold mb-0.5">Timeout (วิ)</label>
                      <input
                        type="number"
                        step="0.5"
                        min={1}
                        max={15}
                        value={srv.timeout_seconds}
                        onChange={(e) => handleUpdateAdServer(idx, { timeout_seconds: parseFloat(e.target.value) || 3.5 })}
                        className="w-full text-xs font-mono bg-white border border-slate-300 rounded px-2 py-1 text-slate-800 focus:outline-none focus:border-blue-500"
                      />
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          {/* Cluster Guardrails & Global AD Options */}
          <div className="p-3 bg-slate-50 rounded-lg border border-slate-200 grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
            <div>
              <label className="block text-[11px] font-bold text-slate-600 mb-1">Base DN Domain Controller</label>
              <input
                type="text"
                value={adCluster.base_dn}
                onChange={(e) => setAdCluster((prev) => ({ ...prev, base_dn: e.target.value }))}
                className="w-full font-mono text-xs bg-white border border-slate-300 rounded px-2.5 py-1.5 text-slate-800"
              />
            </div>
            <div>
              <label className="block text-[11px] font-bold text-slate-600 mb-1">สิทธิ์แก้ไขสถานะใน AD (PATCH)</label>
              <button
                type="button"
                onClick={() => setAdCluster((prev) => ({ ...prev, allow_status_patch: !prev.allow_status_patch }))}
                className={`w-full px-2.5 py-1.5 rounded text-xs font-bold border text-left transition-colors cursor-pointer ${
                  adCluster.allow_status_patch
                    ? "bg-amber-50 border-amber-300 text-amber-900"
                    : "bg-slate-200 border-slate-300 text-slate-700"
                }`}
              >
                {adCluster.allow_status_patch ? "Read-Write (อนุญาตส่งคำสั่ง PATCH AD)" : "Read-Only (โหมดสังเกตการณ์)"}
              </button>
            </div>
          </div>

          {/* Compact OU & Pager Spec Reminder + Save Button */}
          <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
            <div className="text-[11px] text-slate-500">
              <span>📁 แผนกอิงตาม OU • ✈️ Telegram อิงฟิลด์ Pager • 🛡️ หยุด Failover ทันทีเมื่อรหัสผิด</span>
            </div>
            <button
              type="button"
              onClick={handleSaveAdCluster}
              disabled={adClusterSaving}
              className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-xs cursor-pointer disabled:opacity-50"
            >
              <Save className="w-3.5 h-3.5" />
              <span>{adClusterSaving ? "กำลังบันทึก..." : "บันทึกการตั้งค่า AD Cluster"}</span>
            </button>
          </div>
        </div>

        {/* Live System Health Snapshot */}
        <div className="bg-white rounded-xl border border-slate-300 shadow-sm p-5 space-y-4">
          <div className="flex items-center space-x-2.5 pb-2 border-b border-slate-200">
            <Activity className="w-5 h-5 text-emerald-600" />
            <div>
              <h3 className="font-bold text-sm text-slate-900">
                ความพร้อมของระบบแบบ Real-Time (System Health)
              </h3>
              <p className="text-[11px] text-slate-500">
                สถานะการเชื่อมต่อฐานข้อมูล, AD Proxy, SAP B1 และระบบลูก
              </p>
            </div>
          </div>

          {liveHealth ? (
            <div className="space-y-3 text-xs">
              {/* Database */}
              <div className="p-3 rounded-lg border border-slate-200 flex items-center justify-between bg-slate-50">
                <div className="flex items-center space-x-2.5">
                  <Database className="w-4 h-4 text-slate-600" />
                  <div>
                    <div className="font-bold text-slate-900">ฐานข้อมูลกลาง (PostgreSQL)</div>
                    <div className="text-[10px] text-slate-500">เครื่องยนต์จัดเก็บข้อมูลตัวตนและสิทธิ์</div>
                  </div>
                </div>
                <div className="text-right">
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-black border ${
                      liveHealth.database.is_connected
                        ? "bg-emerald-100 text-emerald-900 border-emerald-300"
                        : "bg-rose-100 text-rose-900 border-rose-300"
                    }`}
                  >
                    {liveHealth.database.is_connected ? "ONLINE" : "OFFLINE"}
                  </span>
                  <div className="text-[10px] font-mono text-slate-500 mt-0.5">
                    {liveHealth.database.latency_ms} ms
                  </div>
                </div>
              </div>

              {/* AD Proxy */}
              <div className="p-3 rounded-lg border border-slate-200 flex items-center justify-between bg-slate-50">
                <div className="flex items-center space-x-2.5">
                  <Server className="w-4 h-4 text-slate-600" />
                  <div>
                    <div className="font-bold text-slate-900">AD Sync Agent (Port 3100)</div>
                    <div className="text-[10px] text-slate-500">{liveHealth.ad_sync_agent.base_url}</div>
                  </div>
                </div>
                <div className="text-right">
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-black border ${
                      liveHealth.ad_sync_agent.is_online
                        ? "bg-emerald-100 text-emerald-900 border-emerald-300"
                        : "bg-rose-100 text-rose-900 border-rose-300"
                    }`}
                  >
                    {liveHealth.ad_sync_agent.is_online ? "ONLINE" : "OFFLINE"}
                  </span>
                  <div className="text-[10px] font-mono text-slate-500 mt-0.5">
                    {liveHealth.ad_sync_agent.latency_ms} ms
                  </div>
                </div>
              </div>

              {/* SAP Business One */}
              {liveHealth.sap_b1 && (
                <div className="p-3 rounded-lg border border-slate-200 flex items-center justify-between bg-slate-50">
                  <div className="flex items-center space-x-2.5">
                    <Database className="w-4 h-4 text-amber-600" />
                    <div>
                      <div className="font-bold text-slate-900">SAP Business One (ERP Service Layer)</div>
                      <div className="text-[10px] text-slate-500">{liveHealth.sap_b1.base_url}</div>
                    </div>
                  </div>
                  <div className="text-right">
                    <span
                      className={`px-2 py-0.5 rounded text-[10px] font-black border ${
                        liveHealth.sap_b1.is_online
                          ? "bg-emerald-100 text-emerald-900 border-emerald-300"
                          : "bg-rose-100 text-rose-900 border-rose-300"
                      }`}
                    >
                      {liveHealth.sap_b1.is_online ? "ONLINE" : "OFFLINE"}
                    </span>
                    <div className="text-[10px] font-mono text-slate-500 mt-0.5">
                      {liveHealth.sap_b1.latency_ms} ms
                    </div>
                  </div>
                </div>
              )}

              {/* Connected Apps */}
              <div className="p-3 rounded-lg border border-slate-200 flex items-center justify-between bg-slate-50">
                <div className="flex items-center space-x-2.5">
                  <Layers className="w-4 h-4 text-slate-600" />
                  <div>
                    <div className="font-bold text-slate-900">ระบบที่เชื่อมต่อ (Spoke Applications)</div>
                    <div className="text-[10px] text-slate-500">ระบบลูกทั้งหมดในเครือ Window Asia</div>
                  </div>
                </div>
                <div className="text-right">
                  <span className="font-mono font-bold text-slate-800">
                    {liveHealth.connected_apps.online} / {liveHealth.connected_apps.total} ระบบออนไลน์
                  </span>
                </div>
              </div>
            </div>
          ) : (
            <div className="py-8 text-center text-slate-400 text-xs">
              กำลังโหลดสถานะความพร้อมของระบบ...
            </div>
          )}
        </div>

        {/* CARD: Daily Security & Identity Email Digest (Morning 07:00 AM) */}
        <div className="bg-white rounded-xl border border-slate-300 shadow-sm overflow-hidden flex flex-col md:col-span-2">
          <div className="px-5 py-4 bg-slate-900 text-white flex flex-col sm:flex-row sm:items-center justify-between gap-3">
            <div className="flex items-center space-x-2.5">
              <div className="w-8 h-8 rounded-lg bg-sky-500/20 text-sky-400 flex items-center justify-center border border-sky-400/30">
                <Mail className="w-4 h-4" />
              </div>
              <div>
                <div className="flex items-center space-x-2">
                  <h2 className="font-bold text-sm tracking-tight">
                    รายงานสรุปความเสี่ยงและสถานะประจำวันทางอีเมล (Daily Morning Digest 07:00 น.)
                  </h2>
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-black border ${
                      digestConfig.enabled
                        ? "bg-emerald-500/20 text-emerald-300 border-emerald-400/30"
                        : "bg-slate-700 text-slate-300 border-slate-600"
                    }`}
                  >
                    {digestConfig.enabled ? "เปิดส่งรายงานอัตโนมัติ" : "ปิดการส่งชั่วคราว"}
                  </span>
                </div>
                <p className="text-[11px] text-slate-300 mt-0.5">
                  สรุปความเสี่ยง บัญชีผีตกค้างในระบบลูก (Ghost Accounts) และสถานะความพร้อมส่งตรงเข้าอีเมลผู้ดูแลระบบทุกเช้า
                </p>
              </div>
            </div>

            <div className="flex items-center space-x-2">
              <button
                type="button"
                onClick={() => setShowPreviewModal(true)}
                className="px-3 py-1.5 bg-slate-800 hover:bg-slate-700 text-sky-300 border border-slate-700 rounded-lg text-xs font-semibold flex items-center space-x-1.5 transition cursor-pointer"
              >
                <Eye className="w-3.5 h-3.5" />
                <span>ดูตัวอย่างอีเมล (Preview)</span>
              </button>

              <button
                type="button"
                onClick={handleTestSendDigest}
                disabled={digestTestLoading}
                className="px-3 py-1.5 bg-sky-600 hover:bg-sky-500 text-white rounded-lg text-xs font-bold flex items-center space-x-1.5 shadow-xs transition cursor-pointer disabled:opacity-50"
              >
                {digestTestLoading ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Send className="w-3.5 h-3.5" />
                )}
                <span>{digestTestLoading ? "กำลังส่ง..." : "⚡ ส่งทดสอบทันที"}</span>
              </button>
            </div>
          </div>

          <form onSubmit={handleSaveDigestConfig} className="p-5 space-y-5">
            <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
              {/* Left Column: Schedule & Recipients */}
              <div className="space-y-4">
                <div className="flex items-center justify-between p-3.5 bg-slate-50 border border-slate-200 rounded-lg">
                  <div>
                    <label className="text-xs font-bold text-slate-900 block">
                      เปิดใช้งานการส่งรายงานประจำวัน (Daily Email Digest)
                    </label>
                    <span className="text-[11px] text-slate-500 block">
                      ส่งสรุปสถานะความเสี่ยงอัตโนมัติตามเวลาที่กำหนดทุกวัน
                    </span>
                  </div>
                  <label className="relative inline-flex items-center cursor-pointer">
                    <input
                      type="checkbox"
                      checked={digestConfig.enabled}
                      onChange={(e) =>
                        setDigestConfig((prev) => ({ ...prev, enabled: e.target.checked }))
                      }
                      className="sr-only peer"
                    />
                    <div className="w-9 h-5 bg-slate-300 peer-focus:outline-none rounded-full peer peer-checked:after:translate-x-full peer-checked:after:border-white after:content-[''] after:absolute after:top-[2px] after:left-[2px] after:bg-white after:border-slate-300 after:border after:rounded-full after:h-4 after:w-4 after:transition-all peer-checked:bg-emerald-600"></div>
                  </label>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-800 mb-1">
                    เวลาที่ส่งรายงานประจำวัน (Bangkok Time UTC+7) <span className="text-rose-500">*</span>
                  </label>
                  <div className="relative">
                    <input
                      type="text"
                      value={digestConfig.send_time}
                      onChange={(e) =>
                        setDigestConfig((prev) => ({ ...prev, send_time: e.target.value }))
                      }
                      placeholder="07:00"
                      pattern="^([0-1]?[0-9]|2[0-3]):[0-5][0-9]$"
                      className="w-full pl-9 pr-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-xs font-mono font-bold text-slate-800 focus:ring-2 focus:ring-sky-500 focus:bg-white transition"
                    />
                    <Clock className="w-4 h-4 text-slate-400 absolute left-3 top-2.5" />
                  </div>
                  <p className="text-[11px] text-slate-500 mt-1">
                    แนะนำเวลา <strong className="text-slate-700">07:00 น.</strong> เพื่อให้สรุปผลหลังจากการกวาดข้อมูลรอบ 04:00 น. เสร็จสิ้นเรียบร้อย
                  </p>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-800 mb-1">
                    อีเมลผู้รับรายงาน (Recipients) <span className="text-rose-500">*</span>
                  </label>
                  <textarea
                    rows={3}
                    value={inputRecipients}
                    onChange={(e) => setInputRecipients(e.target.value)}
                    placeholder="it-security@windowasia.com, chaiwat.n@windowasia.com"
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-xs font-mono text-slate-800 focus:ring-2 focus:ring-sky-500 focus:bg-white transition"
                  />
                  <p className="text-[11px] text-slate-500 mt-1">
                    คั่นแต่ละอีเมลด้วยเครื่องหมายจุลภาค (comma <code className="text-slate-700">,</code>)
                  </p>
                </div>

                <div className="flex items-center space-x-2 p-3 bg-slate-50 border border-slate-200 rounded-lg">
                  <input
                    type="checkbox"
                    id="notify_admins_enabled"
                    checked={digestConfig.notify_admins_enabled}
                    onChange={(e) =>
                      setDigestConfig((prev) => ({
                        ...prev,
                        notify_admins_enabled: e.target.checked,
                      }))
                    }
                    className="rounded border-slate-300 text-sky-600 focus:ring-sky-500 h-4 w-4"
                  />
                  <label htmlFor="notify_admins_enabled" className="text-xs font-semibold text-slate-700 cursor-pointer">
                    ส่งสำเนาให้อีเมลของ Admin ทุกคนที่มีในระบบอัตโนมัติ (Notify All Active Admins)
                  </label>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-800 mb-1">
                    ชื่อและอีเมลผู้ส่ง (From Address)
                  </label>
                  <input
                    type="text"
                    value={digestConfig.from_email}
                    onChange={(e) =>
                      setDigestConfig((prev) => ({ ...prev, from_email: e.target.value }))
                    }
                    placeholder="Window Asia Central IAM <ciam-alert@windowasia.com>"
                    className="w-full px-3 py-2 bg-slate-50 border border-slate-300 rounded-lg text-xs text-slate-800 focus:ring-2 focus:ring-sky-500 focus:bg-white transition"
                  />
                </div>
              </div>

              {/* Right Column: SMTP Server & Credentials */}
              <div className="space-y-4">
                <div className="p-4 bg-slate-50 border border-slate-200 rounded-lg space-y-3.5">
                  <div className="flex items-center space-x-2 border-b border-slate-200 pb-2">
                    <Server className="w-4 h-4 text-sky-600" />
                    <h3 className="font-bold text-xs text-slate-800">
                      การตั้งค่า SMTP Mail Server &amp; การเชื่อมต่อ
                    </h3>
                  </div>

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
                    <div className="sm:col-span-2">
                      <label className="block text-[11px] font-bold text-slate-700 mb-1">
                        SMTP Host <span className="text-rose-500">*</span>
                      </label>
                      <input
                        type="text"
                        value={digestConfig.smtp_host}
                        onChange={(e) =>
                          setDigestConfig((prev) => ({ ...prev, smtp_host: e.target.value }))
                        }
                        placeholder="smtp.office365.com"
                        className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg text-xs font-mono text-slate-800 focus:ring-2 focus:ring-sky-500 transition"
                      />
                    </div>
                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 mb-1">
                        Port <span className="text-rose-500">*</span>
                      </label>
                      <input
                        type="number"
                        value={digestConfig.smtp_port}
                        onChange={(e) =>
                          setDigestConfig((prev) => ({
                            ...prev,
                            smtp_port: parseInt(e.target.value) || 587,
                          }))
                        }
                        placeholder="587"
                        className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg text-xs font-mono text-slate-800 focus:ring-2 focus:ring-sky-500 transition"
                      />
                    </div>
                  </div>

                  <div className="flex items-center space-x-2">
                    <input
                      type="checkbox"
                      id="smtp_use_tls"
                      checked={digestConfig.use_tls}
                      onChange={(e) =>
                        setDigestConfig((prev) => ({ ...prev, use_tls: e.target.checked }))
                      }
                      className="rounded border-slate-300 text-sky-600 focus:ring-sky-500 h-4 w-4"
                    />
                    <label htmlFor="smtp_use_tls" className="text-xs font-medium text-slate-700 cursor-pointer">
                      เปิดใช้งานการเข้ารหัสความปลอดภัย TLS / STARTTLS (Port 587)
                    </label>
                  </div>

                  <div>
                    <label className="block text-[11px] font-bold text-slate-700 mb-1">
                      SMTP Username / บัญชีส่งเมล
                    </label>
                    <input
                      type="text"
                      value={digestConfig.smtp_user}
                      onChange={(e) =>
                        setDigestConfig((prev) => ({ ...prev, smtp_user: e.target.value }))
                      }
                      placeholder="ciam-alert@windowasia.com"
                      className="w-full px-3 py-2 bg-white border border-slate-300 rounded-lg text-xs font-mono text-slate-800 focus:ring-2 focus:ring-sky-500 transition"
                    />
                  </div>

                  <div>
                    <div className="flex items-center justify-between mb-1">
                      <label className="block text-[11px] font-bold text-slate-700">
                        SMTP Password / App Password
                      </label>
                      {digestConfig.has_password && (
                        <span className="text-[10px] text-emerald-600 font-semibold flex items-center space-x-1">
                          <Check className="w-3 h-3" />
                          <span>บันทึกรหัสผ่านไว้แล้ว</span>
                        </span>
                      )}
                    </div>
                    <div className="relative">
                      <input
                        type={showSmtpPassword ? "text" : "password"}
                        value={inputSmtpPassword}
                        onChange={(e) => setInputSmtpPassword(e.target.value)}
                        placeholder={digestConfig.has_password ? "•••••••• (เว้นว่างหากไม่เปลี่ยน)" : "ใส่รหัสผ่าน SMTP หรือ App Password"}
                        className="w-full pl-3 pr-10 py-2 bg-white border border-slate-300 rounded-lg text-xs font-mono text-slate-800 focus:ring-2 focus:ring-sky-500 transition"
                      />
                      <button
                        type="button"
                        onClick={() => setShowSmtpPassword(!showSmtpPassword)}
                        className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-600 cursor-pointer"
                      >
                        {showSmtpPassword ? (
                          <EyeOff className="w-4 h-4" />
                        ) : (
                          <Eye className="w-4 h-4" />
                        )}
                      </button>
                    </div>
                    <p className="text-[10px] text-slate-500 mt-1">
                      สำหรับ Microsoft 365 หรือ Google Workspace แนะนำให้ใช้ App Password เพื่อความปลอดภัย
                    </p>
                  </div>
                </div>

                {/* Status Box */}
                <div className="p-3.5 bg-slate-50 border border-slate-200 rounded-lg space-y-2 text-xs">
                  <div className="flex items-center justify-between">
                    <span className="text-slate-500">สถานะการส่งรอบล่าสุด:</span>
                    <span
                      className={`font-bold px-2 py-0.5 rounded text-[10px] ${
                        digestConfig.last_status === "SUCCESS"
                          ? "bg-emerald-100 text-emerald-800"
                          : digestConfig.last_status === "FAILED"
                          ? "bg-rose-100 text-rose-800"
                          : "bg-slate-200 text-slate-700"
                      }`}
                    >
                      {digestConfig.last_status || "ยังไม่มีข้อมูล"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-500">ความถี่ในการส่ง:</span>
                    <span className="font-mono text-slate-800 font-bold">
                      ทุกวัน (Daily) เวลา {digestConfig.send_time} น.
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-500">เวลาที่ส่งรอบล่าสุด:</span>
                    <span className="font-mono text-slate-700">
                      {digestConfig.last_run_at
                        ? formatDateTime(digestConfig.last_run_at)
                        : "-"}
                    </span>
                  </div>
                  <div className="flex items-center justify-between text-[11px]">
                    <span className="text-slate-500">กำหนดการส่งรอบถัดไป (Next Run):</span>
                    <span className="font-mono text-blue-700 font-bold">
                      {digestConfig.next_run_at
                        ? formatDateTime(digestConfig.next_run_at)
                        : "-"}
                    </span>
                  </div>
                  {digestConfig.last_summary && (
                    <div className="text-[11px] text-slate-600 pt-1 border-t border-slate-200 font-mono">
                      {digestConfig.last_summary}
                    </div>
                  )}
                  <p className="text-[10.5px] text-slate-500 italic pt-1 border-t border-slate-200 leading-relaxed">
                    💡 ระบบทำงานเป็นรอบประจำวัน (Daily) ทุกวัน — หากรอบเวลาของวันนี้ได้ส่งเสร็จสิ้นหรือผ่านไปแล้ว ระบบจะแสดงกำหนดเวลาของรอบถัดไปในวันพรุ่งนี้โดยอัตโนมัติ
                  </p>
                </div>
              </div>
            </div>

            {/* Save Feedback */}
            {digestSaveMessage && (
              <div className="p-3 bg-emerald-50 border border-emerald-300 text-emerald-800 rounded-lg text-xs font-bold flex items-center space-x-2">
                <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                <span>{digestSaveMessage}</span>
              </div>
            )}

            {/* Test Send Result */}
            {digestTestResult && (
              <div
                className={`p-3.5 rounded-lg border text-xs flex items-start space-x-2.5 ${
                  digestTestResult.success
                    ? "bg-emerald-50 border-emerald-300 text-emerald-900"
                    : "bg-rose-50 border-rose-300 text-rose-900"
                }`}
              >
                {digestTestResult.success ? (
                  <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
                ) : (
                  <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0 mt-0.5" />
                )}
                <div className="flex-1 space-y-1">
                  <div className="font-bold">{digestTestResult.message}</div>
                  {digestTestResult.recipients && digestTestResult.recipients.length > 0 && (
                    <div className="text-[11px] opacity-85">
                      ผู้รับ: {digestTestResult.recipients.join(", ")}
                    </div>
                  )}
                  {digestTestResult.risk_level && (
                    <div className="text-[11px] font-mono">
                      ประเมินความเสี่ยง: <strong className="uppercase">{digestTestResult.risk_level}</strong> (พบบัญชีผี {digestTestResult.ghost_accounts_count || 0} บัญชี)
                    </div>
                  )}
                </div>
              </div>
            )}

            <div className="pt-2 flex flex-col sm:flex-row items-center justify-end gap-3 border-t border-slate-200">
              <button
                type="submit"
                disabled={digestSaving}
                className="w-full sm:w-auto px-5 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded-lg text-xs font-bold shadow-xs cursor-pointer transition flex items-center justify-center space-x-1.5"
              >
                {digestSaving ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Save className="w-3.5 h-3.5" />
                )}
                <span>{digestSaving ? "กำลังบันทึก..." : "💾 บันทึกการตั้งค่ารายงานทางอีเมล"}</span>
              </button>
            </div>
          </form>
        </div>

        {/* Modal: Preview Daily Digest HTML */}
        {showPreviewModal && (
          <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-4 backdrop-blur-xs">
            <div className="bg-white rounded-2xl shadow-2xl max-w-4xl w-full max-h-[90vh] flex flex-col overflow-hidden border border-slate-200 animate-in fade-in zoom-in-95 duration-150">
              <div className="px-5 py-3.5 bg-slate-900 text-white flex items-center justify-between">
                <div className="flex items-center space-x-2">
                  <Mail className="w-4 h-4 text-sky-400" />
                  <h3 className="font-bold text-sm">
                    ตัวอย่างรายงาน Daily Security &amp; Identity Digest (HTML Email Preview)
                  </h3>
                </div>
                <button
                  type="button"
                  onClick={() => setShowPreviewModal(false)}
                  className="p-1 text-slate-400 hover:text-white rounded-lg hover:bg-slate-800 transition cursor-pointer"
                >
                  <X className="w-5 h-5" />
                </button>
              </div>

              <div className="flex-1 bg-slate-100 p-2 overflow-hidden">
                <iframe
                  src={ciamApi.getDailyDigestPreviewHtmlUrl()}
                  title="Daily Digest Email Preview"
                  className="w-full h-[70vh] rounded-lg border border-slate-200 bg-white"
                />
              </div>

              <div className="px-5 py-3 bg-white border-t border-slate-200 flex items-center justify-between text-xs">
                <span className="text-slate-500">
                  เทมเพลตนี้ถูกสร้างขึ้นแบบไดนามิกตามข้อมูลความปลอดภัยและบัญชีผีจริงในฐานข้อมูลขณะนี้
                </span>
                <button
                  type="button"
                  onClick={() => setShowPreviewModal(false)}
                  className="px-4 py-1.5 bg-slate-800 hover:bg-slate-900 text-white rounded-lg font-bold transition cursor-pointer"
                >
                  ปิดหน้าต่าง
                </button>
              </div>
            </div>
          </div>
        )}

        {/* PWA Web Push Notification Prototype Card */}
        <div className="bg-white rounded-xl border border-slate-300 shadow-sm p-5 space-y-4 md:col-span-2">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-slate-200 gap-2">
            <div className="flex items-center space-x-2.5">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-sky-600 to-blue-700 flex items-center justify-center text-white shadow-sm">
                <BellRing className="w-4 h-4" />
              </div>
              <div>
                <h3 className="font-bold text-sm text-slate-900 flex items-center space-x-2">
                  <span>PWA Web Push Notification (VAPID Prototype)</span>
                  <span className="px-2 py-0.5 text-[10px] font-bold bg-sky-100 text-sky-800 border border-sky-200 rounded-full">
                    Hybrid Alert + Deep-Link
                  </span>
                </h3>
                <p className="text-[11px] text-slate-500">
                  ส่งการแจ้งเตือนแบบ Native Push ไปยังมือถือ (Android / iOS Home Screen) และ Desktop Browser ควบคู่กับ Telegram &amp; Email
                </p>
              </div>
            </div>

            <div className="flex items-center space-x-3 flex-wrap gap-y-2">
              <span className="text-[11px] font-bold px-2.5 py-1 rounded-md bg-slate-100 text-slate-700 border border-slate-200">
                อุปกรณ์ที่ผูกอยู่: <strong className="text-blue-700">{webPushConfig.active_subscriptions_count}</strong> ({webPushConfig.subscribed_users_count} ผู้ใช้)
              </span>
              <button
                type="button"
                onClick={async () => {
                  try {
                    setDevicePushBusy(true);
                    setWebPushMessage(null);
                    if (devicePushSubscribed) {
                      await unsubscribeCurrentDevice();
                      setDevicePushSubscribed(false);
                      setWebPushMessage({ type: "success", text: "ปิดรับ Web Push บนอุปกรณ์นี้เรียบร้อย" });
                    } else {
                      await subscribeCurrentDevice();
                      setDevicePushSubscribed(true);
                      setWebPushMessage({ type: "success", text: "เปิดรับ Web Push บนอุปกรณ์นี้เรียบร้อยแล้ว!" });
                    }
                    const refreshed = await ciamApi.getWebPushConfig().catch(() => null);
                    if (refreshed) setWebPushConfig(refreshed);
                  } catch (err: any) {
                    setWebPushMessage({ type: "error", text: err?.message || "ไม่สามารถตั้งค่า Web Push บนเครื่องนี้ได้" });
                  } finally {
                    setDevicePushBusy(false);
                  }
                }}
                disabled={!devicePushSupported || devicePushBusy}
                className={`px-3 py-1.5 rounded-lg text-xs font-bold flex items-center gap-1.5 transition cursor-pointer disabled:opacity-50 ${
                  devicePushSubscribed
                    ? "bg-emerald-100 text-emerald-900 border border-emerald-300 hover:bg-rose-50 hover:text-rose-800 hover:border-rose-300"
                    : "bg-blue-600 text-white hover:bg-blue-700"
                }`}
              >
                <Smartphone className="w-3.5 h-3.5" />
                <span>{devicePushSubscribed ? "✓ อุปกรณ์นี้เปิดรับอยู่ (คลิกเพื่อปิด)" : "เปิดรับ Push บนอุปกรณ์นี้"}</span>
              </button>
            </div>
          </div>

          {deviceIosHint && (
            <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200 text-xs text-amber-900">
              📱 <strong>คำแนะนำสำหรับ iPhone / iPad:</strong> Safari บน iOS รองรับ Web Push เฉพาะเมื่อกดปุ่ม Share ➔ <strong>Add to Home Screen</strong> แล้วเปิดผ่านไอคอนแอปบนหน้าจอโฮม
            </div>
          )}

          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Left: Event Routing & Master Switch */}
            <div className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <div className="flex items-center justify-between">
                <span className="text-xs font-extrabold text-slate-800">ตั้งค่าเหตุการณ์ที่ส่ง Web Push อัตโนมัติ</span>
                <label className="flex items-center gap-2 text-xs font-bold text-slate-800 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={webPushConfig.enabled}
                    onChange={(e) => setWebPushConfig((prev) => ({ ...prev, enabled: e.target.checked }))}
                    className="w-4 h-4 text-blue-600 rounded border-slate-300 cursor-pointer"
                  />
                  <span>เปิดใช้งานระบบ Web Push</span>
                </label>
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                <label className="flex items-center gap-2 p-2 bg-white rounded-lg border border-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={webPushConfig.notify_on_ad_alert}
                    onChange={(e) => setWebPushConfig((prev) => ({ ...prev, notify_on_ad_alert: e.target.checked }))}
                    className="w-4 h-4 text-blue-600 rounded border-slate-300"
                  />
                  <span className="font-semibold text-slate-700">🚨 AD Gateway ล่ม / กู้คืน</span>
                </label>
                <label className="flex items-center gap-2 p-2 bg-white rounded-lg border border-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={webPushConfig.notify_on_sap_alert}
                    onChange={(e) => setWebPushConfig((prev) => ({ ...prev, notify_on_sap_alert: e.target.checked }))}
                    className="w-4 h-4 text-blue-600 rounded border-slate-300"
                  />
                  <span className="font-semibold text-slate-700">🚨 SAP B1 (ERP) ล่ม / กู้คืน</span>
                </label>
                <label className="flex items-center gap-2 p-2 bg-white rounded-lg border border-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={webPushConfig.notify_on_daily_digest}
                    onChange={(e) => setWebPushConfig((prev) => ({ ...prev, notify_on_daily_digest: e.target.checked }))}
                    className="w-4 h-4 text-blue-600 rounded border-slate-300"
                  />
                  <span className="font-semibold text-slate-700">👻 สรุปบัญชีผี Daily Digest</span>
                </label>
                <label className="flex items-center gap-2 p-2 bg-white rounded-lg border border-slate-200 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={webPushConfig.notify_on_health_report}
                    onChange={(e) => setWebPushConfig((prev) => ({ ...prev, notify_on_health_report: e.target.checked }))}
                    className="w-4 h-4 text-blue-600 rounded border-slate-300"
                  />
                  <span className="font-semibold text-slate-700">🩺 รายงาน Health ทุก 4 ชม.</span>
                </label>
              </div>

              <div className="text-[11px] font-mono bg-white p-2 rounded border border-slate-200 text-slate-600 truncate" title={webPushConfig.vapid_public_key}>
                VAPID Public Key (P-256): {webPushConfig.vapid_public_key ? `${webPushConfig.vapid_public_key.slice(0, 36)}...` : "กำลังสร้าง..."}
              </div>

              <div className="flex items-center justify-between pt-1">
                <span className="text-[11px] text-slate-500">
                  ส่งสะสมแล้ว {webPushConfig.total_sent} ครั้ง
                </span>
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      setWebPushSaving(true);
                      setWebPushMessage(null);
                      const res = await ciamApi.updateWebPushConfig({
                        enabled: webPushConfig.enabled,
                        notify_on_ad_alert: webPushConfig.notify_on_ad_alert,
                        notify_on_sap_alert: webPushConfig.notify_on_sap_alert,
                        notify_on_daily_digest: webPushConfig.notify_on_daily_digest,
                        notify_on_health_report: webPushConfig.notify_on_health_report,
                      });
                      setWebPushConfig(res.config);
                      setWebPushMessage({ type: "success", text: res.message || "บันทึกการตั้งค่า Web Push สำเร็จ" });
                    } catch (err: any) {
                      setWebPushMessage({ type: "error", text: err?.message || "บันทึกไม่สำเร็จ" });
                    } finally {
                      setWebPushSaving(false);
                    }
                  }}
                  disabled={webPushSaving}
                  className="px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold rounded-lg transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  <Save className="w-3.5 h-3.5" />
                  <span>{webPushSaving ? "กำลังบันทึก..." : "บันทึกการตั้งค่า Web Push"}</span>
                </button>
              </div>
            </div>

            {/* Right: Broadcast / Test Push Console */}
            <div className="p-4 rounded-xl bg-sky-50/60 border border-sky-200 space-y-2.5">
              <div className="text-xs font-extrabold text-sky-950">ส่งประกาศ / ทดสอบ Push ไปยังอุปกรณ์ที่ลงทะเบียน</div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 text-xs">
                <input
                  type="text"
                  value={broadcastTitle}
                  onChange={(e) => setBroadcastTitle(e.target.value)}
                  placeholder="หัวข้อ เช่น แจ้งปิดปรับปรุงระบบ"
                  className="px-2.5 py-1.5 bg-white border border-slate-300 rounded-md text-slate-900 focus:outline-none focus:border-blue-600"
                />
                <div className="flex gap-2">
                  <select
                    value={broadcastTarget}
                    onChange={(e) => setBroadcastTarget(e.target.value as "admins" | "all")}
                    className="px-2 py-1.5 bg-white border border-slate-300 rounded-md text-slate-900 font-semibold flex-1"
                  >
                    <option value="admins">เฉพาะ Admin IT</option>
                    <option value="all">ผู้ใช้งานทุกคน (รวม Portal)</option>
                  </select>
                  <input
                    type="text"
                    value={broadcastUrl}
                    onChange={(e) => setBroadcastUrl(e.target.value)}
                    placeholder="/portal"
                    className="w-24 px-2 py-1.5 bg-white border border-slate-300 rounded-md font-mono text-slate-900"
                    title="Deep-link ปลายทางเมื่อผู้ใช้กดแจ้งเตือน"
                  />
                </div>
              </div>
              <textarea
                rows={2}
                value={broadcastBody}
                onChange={(e) => setBroadcastBody(e.target.value)}
                placeholder="รายละเอียดข้อความแจ้งเตือน..."
                className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded-md text-xs text-slate-900 focus:outline-none focus:border-blue-600"
              />
              <div className="flex items-center justify-end gap-2">
                <button
                  type="button"
                  onClick={async () => {
                    try {
                      setBroadcastSending(true);
                      setWebPushMessage(null);
                      const res = await ciamApi.sendTestSelfPush();
                      const firstErr = res.errors && res.errors.length > 0 ? ` (${res.errors[0]})` : "";
                      setWebPushMessage({ type: res.success ? "success" : "error", text: `${res.message}${firstErr}` });
                    } catch (err: any) {
                      setWebPushMessage({ type: "error", text: err?.message || "ทดสอบส่งไม่สำเร็จ" });
                    } finally {
                      setBroadcastSending(false);
                    }
                  }}
                  disabled={broadcastSending}
                  className="px-3 py-1.5 bg-white hover:bg-slate-100 text-slate-800 border border-slate-300 text-xs font-bold rounded-lg transition cursor-pointer"
                >
                  ทดสอบส่งเข้าเครื่องตัวเอง
                </button>
                <button
                  type="button"
                  onClick={async () => {
                    if (!broadcastTitle.trim() || !broadcastBody.trim()) {
                      setWebPushMessage({ type: "error", text: "กรุณากรอกหัวข้อและข้อความประกาศก่อนส่ง" });
                      return;
                    }
                    try {
                      setBroadcastSending(true);
                      setWebPushMessage(null);
                      const res = await ciamApi.broadcastWebPush({
                        title: broadcastTitle.trim(),
                        body: broadcastBody.trim(),
                        url: broadcastUrl.trim() || "/",
                        target: broadcastTarget,
                        severity: "info",
                      });
                      setWebPushMessage({ type: "success", text: res.message });
                      setBroadcastTitle("");
                      setBroadcastBody("");
                      const refreshed = await ciamApi.getWebPushConfig().catch(() => null);
                      if (refreshed) setWebPushConfig(refreshed);
                    } catch (err: any) {
                      setWebPushMessage({ type: "error", text: err?.message || "ส่งประกาศไม่สำเร็จ" });
                    } finally {
                      setBroadcastSending(false);
                    }
                  }}
                  disabled={broadcastSending}
                  className="px-3.5 py-1.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-lg transition flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  <Send className="w-3.5 h-3.5" />
                  <span>{broadcastSending ? "กำลังส่ง..." : "ส่ง Broadcast Push"}</span>
                </button>
              </div>
            </div>
          </div>

          {webPushMessage && (
            <div
              className={`p-2.5 rounded-lg text-xs font-bold flex items-center gap-2 ${
                webPushMessage.type === "success"
                  ? "bg-emerald-50 text-emerald-800 border border-emerald-200"
                  : "bg-rose-50 text-rose-800 border border-rose-200"
              }`}
            >
              {webPushMessage.type === "success" ? <CheckCircle2 className="w-4 h-4 shrink-0" /> : <AlertTriangle className="w-4 h-4 shrink-0" />}
              <span>{webPushMessage.text}</span>
            </div>
          )}
        </div>

        {/* AI Copilot & Intelligence Engine Card */}
        <div className="bg-white rounded-xl border border-slate-300 shadow-sm p-5 space-y-4 md:col-span-2">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between pb-3 border-b border-slate-200 gap-2">
            <div className="flex items-center space-x-2.5">
              <div className="w-8 h-8 rounded-lg bg-gradient-to-tr from-blue-600 via-indigo-600 to-purple-600 flex items-center justify-center text-white shadow-sm">
                <Sparkles className="w-4 h-4 text-amber-300" />
              </div>
              <div>
                <h3 className="font-bold text-sm text-slate-900 flex items-center space-x-2">
                  <span>AI Copilot & Intelligence Engine</span>
                  <span
                    className={`text-[10px] px-2 py-0.5 rounded font-mono font-bold border ${
                      aiSettings.enabled
                        ? "bg-emerald-50 text-emerald-700 border-emerald-300"
                        : "bg-slate-100 text-slate-600 border-slate-300"
                    }`}
                  >
                    {aiSettings.enabled ? "ACTIVE / ONLINE" : "DISABLED"}
                  </span>
                </h3>
                <p className="text-[11px] text-slate-500">
                  ตั้งค่าผู้ช่วย AI ประจำองค์กร, ใส่ API Key และเปิด/ปิดหน้าต่างแชทอัจฉริยะร่วมกับ MCP Tools
                </p>
              </div>
            </div>

            <label className="flex items-center space-x-2 cursor-pointer self-start sm:self-auto">
              <span className="text-xs font-semibold text-slate-700">เปิดใช้งาน AI Copilot:</span>
              <input
                type="checkbox"
                checked={aiSettings.enabled}
                onChange={(e) =>
                  setAiSettings({ ...aiSettings, enabled: e.target.checked })
                }
                className="w-4 h-4 text-blue-600 rounded border-slate-300 focus:ring-blue-500 cursor-pointer"
              />
            </label>
          </div>

          <form onSubmit={handleSaveAICopilot} className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              {/* Provider Selection */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  AI Provider (ผู้ให้บริการ)
                </label>
                <select
                  value={aiSettings.provider}
                  onChange={(e) => {
                    const prov = e.target.value;
                    let defaultModel = "gemini-2.5-flash";
                    if (prov === "openai") defaultModel = "gpt-4o-mini";
                    else if (prov === "anthropic") defaultModel = "claude-3-5-sonnet";
                    else if (prov === "ollama") defaultModel = "deepseek-r1";
                    setAiSettings({ ...aiSettings, provider: prov, model: defaultModel });
                  }}
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:border-blue-500 bg-white"
                >
                  <option value="google">Google Gemini (แนะนำสำหรับองค์กร)</option>
                  <option value="openai">OpenAI (GPT-4o / GPT-4o-mini)</option>
                  <option value="anthropic">Anthropic (Claude 3.5 Sonnet)</option>
                  <option value="ollama">Local Ollama (Self-Hosted LLM)</option>
                  <option value="custom">Custom OpenAI-Compatible API</option>
                </select>
              </div>

              {/* Model ID */}
              <div>
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  Model Identifier (รหัสโมเดล)
                </label>
                <input
                  type="text"
                  value={aiSettings.model}
                  onChange={(e) =>
                    setAiSettings({ ...aiSettings, model: e.target.value })
                  }
                  placeholder="e.g. gemini-2.0-flash, gpt-4o-mini"
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:border-blue-500 font-mono"
                />
                <div className="flex flex-wrap items-center gap-1.5 mt-1.5">
                  <span className="text-[10px] text-slate-500 font-medium">โมเดลแนะนำ (เรียงตามความเร็ว):</span>
                  {aiSettings.provider === "google" && (
                    <>
                      <button
                        type="button"
                        onClick={() => setAiSettings({ ...aiSettings, model: "gemini-2.5-flash" })}
                        className="px-2 py-0.5 rounded text-[10px] font-mono bg-blue-50 text-blue-700 hover:bg-blue-100 border border-blue-200 cursor-pointer font-bold"
                      >
                        gemini-2.5-flash (แนะนำ / เร็วสูง)
                      </button>
                      <button
                        type="button"
                        onClick={() => setAiSettings({ ...aiSettings, model: "gemini-flash-lite-latest" })}
                        className="px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-50 text-emerald-700 hover:bg-emerald-100 border border-emerald-300 cursor-pointer font-bold"
                      >
                        gemini-flash-lite-latest (เร็วที่สุด ⚡)
                      </button>
                      <button
                        type="button"
                        onClick={() => setAiSettings({ ...aiSettings, model: "gemini-flash-latest" })}
                        className="px-2 py-0.5 rounded text-[10px] font-mono bg-slate-100 text-slate-700 hover:bg-slate-200 border border-slate-300 cursor-pointer"
                      >
                        gemini-flash-latest
                      </button>
                      <button
                        type="button"
                        onClick={() => setAiSettings({ ...aiSettings, model: "gemini-2.0-flash" })}
                        className="px-2 py-0.5 rounded text-[10px] font-mono bg-slate-100 text-slate-700 hover:bg-slate-200 border border-slate-300 cursor-pointer"
                      >
                        gemini-2.0-flash
                      </button>
                    </>
                  )}
                  {aiSettings.provider === "openai" && (
                    <>
                      <button
                        type="button"
                        onClick={() => setAiSettings({ ...aiSettings, model: "gpt-4o-mini" })}
                        className="px-2 py-0.5 rounded text-[10px] font-mono bg-emerald-50 text-emerald-700 hover:bg-emerald-100 border border-emerald-200 cursor-pointer"
                      >
                        gpt-4o-mini (แนะนำ)
                      </button>
                      <button
                        type="button"
                        onClick={() => setAiSettings({ ...aiSettings, model: "gpt-4o" })}
                        className="px-2 py-0.5 rounded text-[10px] font-mono bg-slate-100 text-slate-700 hover:bg-slate-200 border border-slate-300 cursor-pointer"
                      >
                        gpt-4o
                      </button>
                    </>
                  )}
                </div>
              </div>

              {/* API Key Input */}
              <div className="md:col-span-2">
                <div className="flex items-center justify-between mb-1">
                  <div>
                    <label className="text-xs font-semibold text-slate-700 flex items-center space-x-1.5">
                      <Key className="w-3.5 h-3.5 text-slate-500" />
                      <span>API Key ({aiSettings.provider.toUpperCase()})</span>
                    </label>
                    <p className="text-[10px] text-slate-400 mt-0.5">
                      💡 คัดลอกเฉพาะค่าจากช่อง &quot;API Key&quot; (เช่น AQ.Ab8RN... หรือ AIzaSy...) มาวางที่นี่ โดยไม่ต้องใส่ Name หรือ Project Name
                    </p>
                  </div>
                  {aiSettings.has_api_key && (
                    <span className="text-[10px] text-emerald-600 font-mono font-medium">
                      ✓ มีคีย์ในระบบแล้ว: {aiSettings.api_key_masked}
                    </span>
                  )}
                </div>
                <div className="flex items-center space-x-2">
                  <div className="relative flex-1">
                    <input
                      type={showApiKey ? "text" : "password"}
                      value={inputApiKey}
                      onChange={(e) => setInputApiKey(e.target.value)}
                      placeholder={
                        aiSettings.has_api_key
                          ? "ปล่อยว่างไว้เพื่อใช้คีย์เดิม หรือกรอกใหม่เพื่อแทนที่..."
                          : "กรอก API Key เช่น AIzaSy... หรือ sk-..."
                      }
                      className="w-full pl-3 pr-9 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:border-blue-500 font-mono"
                    />
                    <button
                      type="button"
                      onClick={() => setShowApiKey(!showApiKey)}
                      className="absolute right-2.5 top-2.5 text-slate-400 hover:text-slate-600"
                    >
                      {showApiKey ? (
                        <EyeOff className="w-3.5 h-3.5" />
                      ) : (
                        <Eye className="w-3.5 h-3.5" />
                      )}
                    </button>
                  </div>
                  <button
                    type="button"
                    onClick={handleTestAICopilot}
                    disabled={aiTesting}
                    className="px-3 py-2 bg-slate-100 hover:bg-slate-200 border border-slate-300 text-slate-700 text-xs font-semibold rounded-lg transition flex items-center space-x-1 cursor-pointer disabled:opacity-50"
                  >
                    {aiTesting ? (
                      <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <Zap className="w-3.5 h-3.5 text-amber-500" />
                    )}
                    <span>{aiTesting ? "กำลังทดสอบ..." : "ทดสอบเชื่อมต่อ"}</span>
                  </button>
                </div>

                {/* Test Result Alert */}
                {aiTestResult && (
                  <div
                    className={`mt-2 p-3 rounded-lg text-xs space-y-2 ${
                      aiTestResult.success
                        ? "bg-emerald-50 text-emerald-800 border border-emerald-300"
                        : "bg-rose-50 text-rose-800 border border-rose-300"
                    }`}
                  >
                    <div className="flex items-center space-x-2">
                      {aiTestResult.success ? (
                        <CheckCircle2 className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                      ) : (
                        <AlertTriangle className="w-4 h-4 text-rose-600 flex-shrink-0" />
                      )}
                      <span className="flex-1 font-medium">{aiTestResult.message}</span>
                      {aiTestResult.latency_ms !== undefined && (
                        <span className="text-[10px] font-mono font-bold">
                          {aiTestResult.latency_ms} ms
                        </span>
                      )}
                    </div>

                    {/* Dynamic Available Models from Google */}
                    {aiTestResult.available_models && aiTestResult.available_models.length > 0 && (
                      <div className="pt-2 border-t border-slate-200/60 flex flex-wrap items-center gap-1.5">
                        <span className="text-[10px] font-semibold text-slate-600">
                          โมเดลที่พบบน API Key นี้ (คลิกเพื่อเลือก):
                        </span>
                        {aiTestResult.available_models.map((m) => (
                          <button
                            key={m}
                            type="button"
                            onClick={() => setAiSettings((prev) => ({ ...prev, model: m }))}
                            className={`px-2 py-0.5 rounded text-[10px] font-mono cursor-pointer transition ${
                              aiSettings.model === m
                                ? "bg-blue-600 text-white font-bold shadow-xs"
                                : "bg-white hover:bg-slate-100 text-slate-700 border border-slate-300"
                            }`}
                          >
                            {m}
                          </button>
                        ))}
                      </div>
                    )}
                  </div>
                )}
              </div>

              {/* Base URL (Optional for Ollama/Custom) */}
              {(aiSettings.provider === "ollama" || aiSettings.provider === "custom") && (
                <div className="md:col-span-2">
                  <label className="block text-xs font-semibold text-slate-700 mb-1">
                    Custom Base URL (Endpoint)
                  </label>
                  <input
                    type="text"
                    value={aiSettings.base_url || ""}
                    onChange={(e) =>
                      setAiSettings({ ...aiSettings, base_url: e.target.value })
                    }
                    placeholder="http://localhost:11434 หรือ https://api.custom-llm.com/v1"
                    className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:border-blue-500 font-mono"
                  />
                </div>
              )}

              {/* MCP Tool Execution Toggle */}
              <div className="md:col-span-2 p-3 rounded-lg bg-blue-50/60 border border-blue-200 flex items-center justify-between">
                <div className="flex items-center space-x-2">
                  <Wrench className="w-4 h-4 text-blue-600" />
                  <div>
                    <div className="text-xs font-bold text-blue-950">
                      อนุญาตให้ AI เรียกใช้งาน Central IAM & Spoke MCP Tools (โหมด Read-Only 100%)
                    </div>
                    <div className="text-[10px] text-blue-700">
                      เปิดให้ AI ดึงและคำนวณข้อมูล Dashboard KPI, แยกตามแผนก, ทะเบียนผู้ใช้, Ghost Accounts, ระบบลูก และ Audit Logs ตามสิทธิ์ RBAC (ไม่อนุญาตให้แก้ไขหรือลบข้อมูล)
                    </div>
                  </div>
                </div>
                <input
                  type="checkbox"
                  checked={aiSettings.allow_mcp_tools}
                  onChange={(e) =>
                    setAiSettings({ ...aiSettings, allow_mcp_tools: e.target.checked })
                  }
                  className="w-4 h-4 text-blue-600 rounded border-slate-300 focus:ring-blue-500 cursor-pointer"
                />
              </div>

              {/* Zero-Training & Enterprise Data Sovereignty Guarantee Banner */}
              <div className="md:col-span-2 p-3 rounded-lg bg-emerald-50/80 border border-emerald-200 text-xs text-emerald-950 space-y-1">
                <div className="font-bold flex items-center space-x-1.5 text-emerald-900">
                  <Shield className="w-4 h-4 text-emerald-600 flex-shrink-0" />
                  <span>
                    มาตรฐานธรรมาภิบาล AI องค์กร (Strict Read-Only &amp; Zero-Training Data Sovereignty)
                  </span>
                </div>
                <p className="text-[11px] text-emerald-800 leading-relaxed pl-5">
                  • <strong>Zero Model Training &amp; No External Use:</strong> ข้อมูลทั้งหมดบนแอปและระบบที่ AI เข้าถึงได้ ถูกคัดกรองความลับด้วย DLP Scrubber และส่งพร้อม Header บังคับ{" "}
                  <code className="bg-emerald-100 px-1 py-0.5 rounded font-mono text-[10px]">X-No-Model-Training: true</code>,{" "}
                  <code className="bg-emerald-100 px-1 py-0.5 rounded font-mono text-[10px]">X-Data-Retention: none</code>,{" "}
                  <code className="bg-emerald-100 px-1 py-0.5 rounded font-mono text-[10px]">store: false</code>{" "}
                  <strong>ห้ามนำไป Train โมเดลหรือนำไปใช้นอกองค์กรโดยเด็ดขาด</strong>
                  <br />• <strong>Strict Read-Only &amp; RBAC:</strong> แสดงผลและคำนวณได้ครบทุกฟังก์ชันตามสิทธิ์ผู้ใช้งานที่ล็อกอินจริง แต่บล็อกคำสั่งแก้ไข/อัปเดต/ลบข้อมูลในระบบ 100%
                </p>
              </div>

              {/* System Prompt Persona */}
              <div className="md:col-span-2">
                <label className="block text-xs font-semibold text-slate-700 mb-1">
                  System Prompt & Agent Constraints (คำสั่งกำกับพฤติกรรม AI)
                </label>
                <textarea
                  rows={2}
                  value={aiSettings.system_prompt || ""}
                  onChange={(e) =>
                    setAiSettings({ ...aiSettings, system_prompt: e.target.value })
                  }
                  placeholder="กำหนดกรอบการตอบ เช่น You are Central IAM Enterprise Copilot for Window Asia..."
                  className="w-full px-3 py-2 text-xs border border-slate-300 rounded-lg focus:outline-none focus:border-blue-500 font-sans"
                />
              </div>
            </div>

            {/* Save Button & Feedback Message */}
            <div className="flex items-center justify-between pt-2 border-t border-slate-200">
              {aiSaveMessage ? (
                <div className="text-xs text-emerald-600 font-bold flex items-center space-x-1">
                  <CheckCircle2 className="w-4 h-4" />
                  <span>{aiSaveMessage}</span>
                </div>
              ) : (
                <div className="text-[11px] text-slate-500">
                  ระบบรองรับ Fallback ดึงข้อมูลผ่าน MCP Tools อัตโนมัติแม้ยังไม่มี API Key ภายนอก
                </div>
              )}

              <button
                type="submit"
                disabled={aiSaving}
                className="px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-lg transition flex items-center space-x-1.5 cursor-pointer shadow-sm disabled:opacity-50"
              >
                {aiSaving ? (
                  <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                ) : (
                  <Save className="w-3.5 h-3.5" />
                )}
                <span>{aiSaving ? "กำลังบันทึก..." : "บันทึกการตั้งค่า AI Copilot"}</span>
              </button>
            </div>
          </form>
        </div>

        {/* External SIEM / Syslog Standard Forwarding (v2.20.0) */}
        <SiemForwardingCard />

        {/* Suspicious Log / Threat Pattern Detection (Event ID 5505) */}
        <ThreatDetectionCard />

        {/* HumanSoft Open API Shadow Read-Only HR Sync */}
        <HumanSoftSyncCard />

        {/* Automated Encrypted Database Backup & On-Premise Off-Site Pull */}
        <DatabaseBackupCard />
      </div>
    </div>
  );
}
