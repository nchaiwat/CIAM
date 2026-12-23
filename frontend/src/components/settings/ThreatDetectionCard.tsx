"use client";

import React, { useEffect, useState } from "react";
import {
  ShieldAlert,
  Save,
  Send,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
} from "lucide-react";
import {
  ciamApi,
  ThreatDetectionConfig,
  ThreatDetectionSummary,
  ThreatTestAlertResponse,
} from "@/lib/api";

export default function ThreatDetectionCard() {
  const [config, setConfig] = useState<ThreatDetectionConfig>({
    enabled: true,
    notify_telegram: true,
    notify_web_push: true,
    include_in_daily_digest: true,
    cooldown_minutes: 15,
    brute_force_threshold: 5,
    brute_force_window_minutes: 5,
    password_spray_user_threshold: 3,
    password_spray_window_minutes: 10,
    enable_brute_force_then_success: true,
    enable_critical_event_alerts: true,
    enable_sensitive_admin_alerts: true,
    enable_resigned_probing_alert: true,
    enable_off_hours_admin_login: true,
    business_hours_start: 6,
    business_hours_end: 22,
  });
  const [summary, setSummary] = useState<ThreatDetectionSummary | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [saveMsg, setSaveMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [testResult, setTestResult] = useState<ThreatTestAlertResponse | null>(null);

  const loadAll = async () => {
    try {
      setLoading(true);
      const [cfg, sum] = await Promise.all([
        ciamApi.getThreatConfig(),
        ciamApi.getThreatSummary(24).catch(() => null),
      ]);
      setConfig(cfg);
      if (sum) setSummary(sum);
    } catch (err: any) {
      setSaveMsg({ type: "error", text: err?.message || "ไม่สามารถโหลดการตั้งค่าตรวจจับภัยคุกคามได้" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadAll();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSaving(true);
      setSaveMsg(null);
      const updated = await ciamApi.updateThreatConfig(config);
      setConfig(updated);
      setSaveMsg({ type: "success", text: "บันทึกกฎตรวจจับภัยคุกคามและการแจ้งเตือนสำเร็จ" });
      setTimeout(() => setSaveMsg(null), 5000);
    } catch (err: any) {
      setSaveMsg({ type: "error", text: err?.message || "บันทึกการตั้งค่าไม่สำเร็จ" });
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    try {
      setTesting(true);
      setTestResult(null);
      const res = await ciamApi.testThreatAlert();
      setTestResult(res);
    } catch (err: any) {
      setTestResult({
        success: false,
        partial_failed: false,
        summary: err?.message || "ทดสอบส่ง Threat Alert ไม่สำเร็จ",
        recipients_count: 0,
        success_deliveries: 0,
        deliveries: [],
        errors: [err?.message || "Error"],
      });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div id="threat-detection" className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
      {/* Header */}
      <div className="px-5 py-4 bg-gradient-to-r from-rose-950 to-slate-900 text-white flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded-lg bg-rose-500/20 border border-rose-400/30 flex items-center justify-center">
            <ShieldAlert className="w-5 h-5 text-rose-300" />
          </div>
          <div>
            <h2 className="text-sm font-black tracking-tight flex flex-wrap items-center gap-2">
              ตรวจจับ Log ต้องสงสัย &amp; แจ้งเตือนภัยคุกคามอัตโนมัติ
              <span className="px-1.5 py-0.5 text-[10px] font-mono rounded bg-white/10 text-amber-200 border border-white/20">
                Event ID 5505
              </span>
            </h2>
            <p className="text-[11px] text-slate-300">
              วิเคราะห์ Log ข้าม CIAM + ทุก Spoke แบบ Real-time ➔ แจ้ง Telegram Group + Web Push และสรุปในอีเมลรายงานเช้า 07:00 น.
            </p>
          </div>
        </div>
        <span
          className={`px-2.5 py-1 rounded-full text-[11px] font-extrabold border self-start sm:self-auto ${
            config.enabled
              ? "bg-emerald-500/20 text-emerald-200 border-emerald-400/40"
              : "bg-slate-700/60 text-slate-300 border-slate-500/40"
          }`}
        >
          {config.enabled ? "🟢 กำลังเฝ้าระวัง" : "⚪ ปิดใช้งาน"}
        </span>
      </div>

      <form onSubmit={handleSave} className="p-5 space-y-4">
        {loading ? (
          <div className="py-6 text-center text-xs text-slate-500 font-semibold">กำลังโหลดการตั้งค่า...</div>
        ) : (
          <>
            {/* Live 24h Threat Snapshot */}
            {summary && (
              <div className="space-y-2">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
                  <div className="p-2.5 rounded-lg bg-red-50 border border-red-200">
                    <div className="text-[10px] font-bold text-red-700 uppercase">CRITICAL (24 ชม.)</div>
                    <div className="font-mono font-black text-red-700 text-lg">{summary.critical_count}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-orange-50 border border-orange-200">
                    <div className="text-[10px] font-bold text-orange-800 uppercase">HIGH (24 ชม.)</div>
                    <div className="font-mono font-black text-orange-700 text-lg">{summary.high_count}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-amber-50 border border-amber-200">
                    <div className="text-[10px] font-bold text-amber-800 uppercase">Login พลาด (4625)</div>
                    <div className="font-mono font-black text-amber-700 text-lg">{summary.failed_logins_24h}</div>
                  </div>
                  <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                    <div className="text-[10px] font-bold text-slate-600 uppercase">ล็อก/บอท (4740)</div>
                    <div className="font-mono font-black text-slate-800 text-lg">{summary.lockouts_bot_24h}</div>
                  </div>
                </div>
                {summary.top_suspicious_ips.length > 0 && (
                  <div className="flex flex-wrap items-center gap-1.5 text-[11px]">
                    <span className="font-bold text-slate-600">Top Suspicious IPs (24 ชม.):</span>
                    {summary.top_suspicious_ips.map((ip) => (
                      <span
                        key={ip.ip}
                        className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 font-mono text-[10px] text-slate-800"
                      >
                        {ip.ip} <strong>({ip.failed_count}x)</strong>
                      </span>
                    ))}
                  </div>
                )}
              </div>
            )}

            {/* Master Routing Toggles */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-2.5">
              <label className="flex items-center justify-between p-3 rounded-lg border border-rose-200 bg-rose-50/40 cursor-pointer">
                <div>
                  <div className="text-xs font-extrabold text-rose-950">เปิดระบบตรวจจับภัยคุกคามอัตโนมัติ</div>
                  <div className="text-[11px] text-rose-800">บันทึกเป็น Event ID 5505 อัตโนมัติ</div>
                </div>
                <input
                  type="checkbox"
                  checked={config.enabled}
                  onChange={(e) => setConfig({ ...config, enabled: e.target.checked })}
                  className="w-4 h-4 text-rose-600 rounded border-slate-300"
                />
              </label>
              <label className="flex items-center justify-between p-3 rounded-lg border border-sky-200 bg-sky-50/40 cursor-pointer">
                <div>
                  <div className="text-xs font-extrabold text-sky-950">แจ้งเตือนเข้า Telegram Group ทันที</div>
                  <div className="text-[11px] text-sky-800">ใช้ Bot Token และ Group Chat ID ที่ตั้งไว้ด้านบน</div>
                </div>
                <input
                  type="checkbox"
                  checked={config.notify_telegram}
                  onChange={(e) => setConfig({ ...config, notify_telegram: e.target.checked })}
                  className="w-4 h-4 text-sky-600 rounded border-slate-300"
                />
              </label>
              <label className="flex items-center justify-between p-3 rounded-lg border border-indigo-200 bg-indigo-50/40 cursor-pointer">
                <div>
                  <div className="text-xs font-extrabold text-indigo-950">ส่ง Admin Web Push (PWA)</div>
                  <div className="text-[11px] text-indigo-800">เด้งแจ้งเตือนทันทีบนมือถือ/เบราว์เซอร์ Admin</div>
                </div>
                <input
                  type="checkbox"
                  checked={config.notify_web_push}
                  onChange={(e) => setConfig({ ...config, notify_web_push: e.target.checked })}
                  className="w-4 h-4 text-indigo-600 rounded border-slate-300"
                />
              </label>
              <label className="flex items-center justify-between p-3 rounded-lg border border-emerald-200 bg-emerald-50/40 cursor-pointer">
                <div>
                  <div className="text-xs font-extrabold text-emerald-950">สรุปเข้าอีเมลรายงานเช้า 07:00 น.</div>
                  <div className="text-[11px] text-emerald-800">ยกระดับ Risk Level อัตโนมัติเมื่อพบ CRITICAL/HIGH</div>
                </div>
                <input
                  type="checkbox"
                  checked={config.include_in_daily_digest}
                  onChange={(e) => setConfig({ ...config, include_in_daily_digest: e.target.checked })}
                  className="w-4 h-4 text-emerald-600 rounded border-slate-300"
                />
              </label>
            </div>

            {/* Thresholds */}
            <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-2.5 p-3.5 rounded-lg bg-slate-50 border border-slate-200 text-xs">
              <div>
                <label className="block text-[10px] font-bold text-slate-600 mb-1">Brute-Force (ครั้ง)</label>
                <input
                  type="number"
                  min={3}
                  max={50}
                  value={config.brute_force_threshold}
                  onChange={(e) => setConfig({ ...config, brute_force_threshold: Number(e.target.value) })}
                  className="w-full px-2 py-1.5 font-mono border border-slate-300 rounded bg-white"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-600 mb-1">ช่วงเวลา BF (นาที)</label>
                <input
                  type="number"
                  min={1}
                  max={60}
                  value={config.brute_force_window_minutes}
                  onChange={(e) => setConfig({ ...config, brute_force_window_minutes: Number(e.target.value) })}
                  className="w-full px-2 py-1.5 font-mono border border-slate-300 rounded bg-white"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-600 mb-1">Spray (บัญชีต่างกัน)</label>
                <input
                  type="number"
                  min={2}
                  max={30}
                  value={config.password_spray_user_threshold}
                  onChange={(e) => setConfig({ ...config, password_spray_user_threshold: Number(e.target.value) })}
                  className="w-full px-2 py-1.5 font-mono border border-slate-300 rounded bg-white"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-600 mb-1">ช่วงเวลา Spray (นาที)</label>
                <input
                  type="number"
                  min={1}
                  max={60}
                  value={config.password_spray_window_minutes}
                  onChange={(e) => setConfig({ ...config, password_spray_window_minutes: Number(e.target.value) })}
                  className="w-full px-2 py-1.5 font-mono border border-slate-300 rounded bg-white"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-600 mb-1">Cooldown (นาที)</label>
                <input
                  type="number"
                  min={1}
                  max={120}
                  value={config.cooldown_minutes}
                  onChange={(e) => setConfig({ ...config, cooldown_minutes: Number(e.target.value) })}
                  className="w-full px-2 py-1.5 font-mono border border-slate-300 rounded bg-white"
                />
              </div>
              <div>
                <label className="block text-[10px] font-bold text-slate-600 mb-1">เวลาทำการ (น.)</label>
                <div className="flex items-center gap-1">
                  <input
                    type="number"
                    min={0}
                    max={23}
                    value={config.business_hours_start}
                    onChange={(e) => setConfig({ ...config, business_hours_start: Number(e.target.value) })}
                    className="w-full px-1.5 py-1.5 font-mono border border-slate-300 rounded bg-white"
                  />
                  <span>-</span>
                  <input
                    type="number"
                    min={0}
                    max={23}
                    value={config.business_hours_end}
                    onChange={(e) => setConfig({ ...config, business_hours_end: Number(e.target.value) })}
                    className="w-full px-1.5 py-1.5 font-mono border border-slate-300 rounded bg-white"
                  />
                </div>
              </div>
            </div>

            {/* Individual Pattern Rules */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2 text-xs">
              {[
                { key: "enable_brute_force_then_success", label: "Login สำเร็จหลังเดารหัสผ่าน (CRITICAL)" },
                { key: "enable_critical_event_alerts", label: "Break-Glass / Passkey Clone / Guard / Lockout" },
                { key: "enable_resigned_probing_alert", label: "บัญชีพนักงานลาออกพยายาม Login (HIGH)" },
                { key: "enable_sensitive_admin_alerts", label: "ดู Secret / เปลี่ยน Role / แก้ SIEM (HIGH/MED)" },
                { key: "enable_off_hours_admin_login", label: "Admin Login นอกเวลาทำการ (MEDIUM)" },
              ].map((item) => (
                <label key={item.key} className="flex items-center gap-2 p-2.5 rounded-lg border border-slate-200 hover:bg-slate-50 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={Boolean((config as any)[item.key])}
                    onChange={(e) => setConfig({ ...config, [item.key]: e.target.checked })}
                    className="w-4 h-4 rounded border-slate-300 text-rose-600"
                  />
                  <span className="font-semibold text-slate-800">{item.label}</span>
                </label>
              ))}
            </div>

            {saveMsg && (
              <div
                className={`p-2.5 rounded-lg border text-xs font-bold flex items-center gap-2 ${
                  saveMsg.type === "success"
                    ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                    : "bg-rose-50 border-rose-200 text-rose-800"
                }`}
              >
                {saveMsg.type === "success" ? <CheckCircle2 className="w-4 h-4" /> : <AlertTriangle className="w-4 h-4" />}
                <span>{saveMsg.text}</span>
              </div>
            )}

            {testResult && (
              <div
                className={`p-3 rounded-lg border text-xs space-y-1 ${
                  testResult.success && !testResult.partial_failed
                    ? "bg-emerald-50 border-emerald-200 text-emerald-900"
                    : "bg-rose-50 border-rose-200 text-rose-900"
                }`}
              >
                <div className="font-extrabold">{testResult.summary}</div>
                {testResult.errors.length > 0 && (
                  <div className="font-mono text-[11px] break-words">{testResult.errors.join(" | ")}</div>
                )}
              </div>
            )}

            <div className="flex flex-col sm:flex-row items-center justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={handleTest}
                disabled={testing}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-rose-50 hover:bg-rose-100 text-rose-800 border border-rose-300 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-50"
              >
                {testing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                <span>{testing ? "กำลังส่งทดสอบ..." : "ทดสอบส่ง Threat Alert เข้า Telegram"}</span>
              </button>
              <button
                type="submit"
                disabled={saving}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
              >
                {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                <span>{saving ? "กำลังบันทึก..." : "บันทึกกฎตรวจจับภัยคุกคาม"}</span>
              </button>
            </div>
          </>
        )}
      </form>
    </div>
  );
}
