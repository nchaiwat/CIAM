"use client";

import React, { useEffect, useState } from "react";
import Link from "next/link";
import {
  Users,
  Save,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Shield,
  Search,
  Key,
  Clock,
  ExternalLink,
} from "lucide-react";
import {
  ciamApi,
  HumanSoftConfig,
  HumanSoftTestResult,
  HumanSoftSyncRun,
} from "@/lib/api";
import { formatDateTime } from "@/lib/date";

export default function HumanSoftSyncCard() {
  const [config, setConfig] = useState<HumanSoftConfig | null>(null);
  const [apiKeyInput, setApiKeyInput] = useState("");
  const [clearKey, setClearKey] = useState(false);
  const [scheduleInput, setScheduleInput] = useState("08:00, 16:00");
  const [keyword, setKeyword] = useState("");

  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [syncing, setSyncing] = useState(false);

  const [saveMsg, setSaveMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [testResult, setTestResult] = useState<HumanSoftTestResult | null>(null);
  const [syncResult, setSyncResult] = useState<HumanSoftSyncRun | null>(null);

  const loadConfig = async () => {
    try {
      setLoading(true);
      const cfg = await ciamApi.getHumanSoftConfig();
      setConfig(cfg);
      setScheduleInput((cfg.schedule_times || ["08:00", "16:00"]).join(", "));
    } catch (err: any) {
      setSaveMsg({ type: "error", text: err?.message || "ไม่สามารถโหลดการตั้งค่า HumanSoft Open API ได้" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadConfig();
  }, []);

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!config) return;
    try {
      setSaving(true);
      setSaveMsg(null);
      const times = scheduleInput
        .split(",")
        .map((t) => t.trim())
        .filter(Boolean);
      const updated = await ciamApi.updateHumanSoftConfig({
        enabled: config.enabled,
        schedule_enabled: config.schedule_enabled,
        schedule_times: times.length ? times : ["08:00", "16:00"],
        environment: config.environment,
        api_key: apiKeyInput.trim() || undefined,
        clear_api_key: clearKey,
        company_id: config.company_id,
        identify_user_id: config.identify_user_id,
        language_code: config.language_code,
        page_size: config.page_size,
        notify_telegram: config.notify_telegram,
        notify_web_push: config.notify_web_push,
        include_in_daily_digest: config.include_in_daily_digest,
        alert_cooldown_hours: config.alert_cooldown_hours,
        new_hire_lookback_days: config.new_hire_lookback_days,
      });
      setConfig(updated);
      setApiKeyInput("");
      setClearKey(false);
      setScheduleInput((updated.schedule_times || ["08:00", "16:00"]).join(", "));
      setSaveMsg({ type: "success", text: "บันทึกการตั้งค่า HumanSoft Open API (Shadow Read-Only) สำเร็จ" });
      setTimeout(() => setSaveMsg(null), 5000);
    } catch (err: any) {
      setSaveMsg({ type: "error", text: err?.message || "บันทึกการตั้งค่าไม่สำเร็จ" });
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    if (!config) return;
    try {
      setTesting(true);
      setTestResult(null);
      const res = await ciamApi.testHumanSoftConnection({
        environment: config.environment,
        api_key: apiKeyInput.trim() || undefined,
        company_id: config.company_id || undefined,
        identify_user_id: config.identify_user_id || undefined,
        keyword: keyword.trim() || undefined,
      });
      setTestResult(res);
    } catch (err: any) {
      setTestResult({
        success: false,
        environment: config.environment,
        base_url: config.base_url,
        latency_ms: 0,
        total_records: 0,
        sample_count: 0,
        discovered_companies: [],
        samples: [],
        rate_limits: {},
        message: err?.message || "ทดสอบเชื่อมต่อไม่สำเร็จ",
      });
    } finally {
      setTesting(false);
    }
  };

  const handleSyncNow = async () => {
    try {
      setSyncing(true);
      setSyncResult(null);
      const res = await ciamApi.triggerHumanSoftSyncNow();
      setSyncResult(res);
      await loadConfig();
    } catch (err: any) {
      setSaveMsg({ type: "error", text: err?.message || "ซิงก์ HumanSoft ไม่สำเร็จ" });
    } finally {
      setSyncing(false);
    }
  };

  return (
    <div id="humansoft-sync" className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
      {/* Header */}
      <div className="px-5 py-4 bg-gradient-to-r from-sky-950 to-slate-900 text-white flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded-lg bg-sky-500/20 border border-sky-400/30 flex items-center justify-center">
            <Users className="w-5 h-5 text-sky-300" />
          </div>
          <div>
            <h2 className="text-sm font-black tracking-tight flex flex-wrap items-center gap-2">
              HumanSoft Open API (HR Shadow Sync)
              <span className="px-1.5 py-0.5 text-[10px] font-mono rounded bg-emerald-500/20 text-emerald-200 border border-emerald-400/40">
                READ-ONLY
              </span>
            </h2>
            <p className="text-[11px] text-slate-300">
              เชื่อมต่อสิทธิ์ <code>employee:read:basic</code> แบบ Shadow เทียบข้อมูลอย่างเดียว — ไม่ปิดบัญชี AD/Spoke อัตโนมัติ
            </p>
          </div>
        </div>
        <span
          className={`px-2.5 py-1 rounded-full text-[11px] font-extrabold border self-start sm:self-auto ${
            config?.enabled
              ? "bg-emerald-500/20 text-emerald-200 border-emerald-400/40"
              : "bg-slate-700/60 text-slate-300 border-slate-500/40"
          }`}
        >
          {config?.enabled ? "🟢 เปิดใช้งาน (Kill Switch: ON)" : "⚪ ปิดใช้งาน (Kill Switch: OFF)"}
        </span>
      </div>

      <form onSubmit={handleSave} className="p-5 space-y-4">
        {loading || !config ? (
          <div className="py-6 text-center text-xs text-slate-500 font-semibold">กำลังโหลดการตั้งค่า HumanSoft...</div>
        ) : (
          <>
            {/* Zero-Risk Guarantee Banner */}
            <div className="p-3 rounded-lg bg-emerald-50/80 border border-emerald-200 text-[11px] text-emerald-950 flex items-start gap-2">
              <Shield className="w-4 h-4 text-emerald-600 shrink-0 mt-0.5" />
              <div className="leading-relaxed">
                <strong>โหมดความปลอดภัย Phase 1 (SHADOW_NOTIFY_ONLY):</strong>{" "}
                ใช้เพียง 2 GET APIs (<code>get-employee-list</code> &amp; <code>get-employee-info</code>) แยกเก็บในตาราง Snapshot{" "}
                ไม่เขียนทับข้อมูล AD, ไม่สร้างบัญชีพนักงานใหม่อัตโนมัติ, และ<strong>ไม่สั่ง Disable บัญชีใดๆ โดยไม่มี IT กดยืนยัน</strong>{" "}
                (API Key เข้ารหัสด้วย Fernet ฝั่ง Server และเข้าถึงหน้าตั้งค่านี้ได้เฉพาะ SUPER_ADMIN / ADMIN เท่านั้น)
              </div>
            </div>

            {/* Kill Switch & Schedule Toggles */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <label className="flex items-start justify-between gap-3 p-3 rounded-lg border border-slate-200 bg-slate-50 cursor-pointer">
                <div>
                  <div className="text-xs font-bold text-slate-900">เปิดใช้งานการเชื่อมต่อ (Kill Switch)</div>
                  <div className="text-[11px] text-slate-600">ปิดได้ทันทีใน 1 คลิกหากต้องการหยุดการเทียบข้อมูลกับ HumanSoft</div>
                </div>
                <input
                  type="checkbox"
                  checked={config.enabled}
                  onChange={(e) => setConfig({ ...config, enabled: e.target.checked })}
                  className="w-4 h-4 mt-0.5 text-sky-600 rounded border-slate-300"
                />
              </label>

              <label className="flex items-start justify-between gap-3 p-3 rounded-lg border border-slate-200 bg-slate-50 cursor-pointer">
                <div>
                  <div className="text-xs font-bold text-slate-900 flex items-center gap-1">
                    <Clock className="w-3.5 h-3.5 text-sky-600" />
                    เปิดซิงก์อัตโนมัติตามเวลา (ICT)
                  </div>
                  <div className="text-[11px] text-slate-600">แนะนำให้ทดสอบกดซิงก์เองให้มั่นใจก่อนเปิด Schedule 08:00 / 16:00</div>
                </div>
                <input
                  type="checkbox"
                  checked={config.schedule_enabled}
                  onChange={(e) => setConfig({ ...config, schedule_enabled: e.target.checked })}
                  className="w-4 h-4 mt-0.5 text-sky-600 rounded border-slate-300"
                />
              </label>
            </div>

            {/* Credentials & Endpoint Parameters */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">สภาพแวดล้อม (Environment Allowlist)</label>
                <select
                  value={config.environment}
                  onChange={(e) => setConfig({ ...config, environment: e.target.value })}
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg bg-white focus:outline-none focus:border-sky-500"
                >
                  <option value="PROD">PROD — https://openapi.humansoft.co.th</option>
                  <option value="UAT">UAT — https://openapi.humansoft.co.th/uat</option>
                </select>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">รอบเวลาซิงก์อัตโนมัติ (คั่นด้วยจุลภาค, ICT)</label>
                <input
                  type="text"
                  value={scheduleInput}
                  onChange={(e) => setScheduleInput(e.target.value)}
                  placeholder="08:00, 16:00"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono focus:outline-none focus:border-sky-500"
                />
              </div>

              <div className="md:col-span-2">
                <label className="block font-bold text-slate-700 mb-1 flex items-center gap-1.5">
                  <Key className="w-3.5 h-3.5 text-slate-500" />
                  Ocp-Apim-Subscription-Key (WA-CIAM-EmployeeSync)
                  {config.has_api_key && (
                    <span className="px-2 py-0.5 text-[10px] font-mono rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                      บันทึกแล้ว: {config.api_key_masked}
                    </span>
                  )}
                </label>
                <div className="flex flex-col sm:flex-row gap-2">
                  <input
                    type="password"
                    autoComplete="off"
                    value={apiKeyInput}
                    onChange={(e) => {
                      setApiKeyInput(e.target.value);
                      if (e.target.value) setClearKey(false);
                    }}
                    placeholder={config.has_api_key ? "เว้นว่างเพื่อใช้ Key เดิม หรือวาง Key ใหม่เพื่อเปลี่ยน" : "วาง Primary/Secondary Subscription Key"}
                    className="flex-1 px-3 py-2 border border-slate-300 rounded-lg font-mono focus:outline-none focus:border-sky-500"
                  />
                  {config.has_api_key && (
                    <label className="flex items-center gap-1.5 px-3 py-2 rounded-lg border border-rose-200 bg-rose-50 text-rose-700 font-semibold cursor-pointer shrink-0">
                      <input
                        type="checkbox"
                        checked={clearKey}
                        onChange={(e) => {
                          setClearKey(e.target.checked);
                          if (e.target.checked) setApiKeyInput("");
                        }}
                      />
                      <span>ล้าง Key</span>
                    </label>
                  )}
                </div>
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">
                  Company ID (ค่า Raw จาก HumanSoft — ระบบแปลง Base64 ให้เอง)
                </label>
                <input
                  type="text"
                  value={config.company_id}
                  onChange={(e) => setConfig({ ...config, company_id: e.target.value })}
                  placeholder="เช่น WA-001 (หรือเว้นว่างแล้วกดค้นหาจาก API)"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono focus:outline-none focus:border-sky-500"
                />
                {config.company_id_base64 && (
                  <p className="text-[10px] text-slate-500 mt-1 font-mono truncate">
                    Base64 ที่ส่งจริง: {config.company_id_base64}
                  </p>
                )}
              </div>

              <div>
                <label className="block font-bold text-slate-700 mb-1">
                  Identify User ID (ไม่บังคับ — Raw, ระบบแปลง Base64 ให้)
                </label>
                <input
                  type="text"
                  value={config.identify_user_id}
                  onChange={(e) => setConfig({ ...config, identify_user_id: e.target.value })}
                  placeholder="เว้นว่างได้"
                  className="w-full px-3 py-2 border border-slate-300 rounded-lg font-mono focus:outline-none focus:border-sky-500"
                />
              </div>
            </div>

            {/* Notification & Polling Options */}
            <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
              <div>
                <label className="block font-bold text-slate-700 mb-1">จำนวนต่อหน้า (_NUMBER_PER_PAGE)</label>
                <input
                  type="number"
                  min={10}
                  max={200}
                  value={config.page_size}
                  onChange={(e) => setConfig({ ...config, page_size: Number(e.target.value) || 100 })}
                  className="w-full px-3 py-1.5 border border-slate-300 rounded-lg font-mono"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Cooldown แจ้งซ้ำ (ชั่วโมง)</label>
                <input
                  type="number"
                  min={1}
                  max={168}
                  value={config.alert_cooldown_hours}
                  onChange={(e) => setConfig({ ...config, alert_cooldown_hours: Number(e.target.value) || 24 })}
                  className="w-full px-3 py-1.5 border border-slate-300 rounded-lg font-mono"
                />
              </div>
              <div>
                <label className="block font-bold text-slate-700 mb-1">Lookback พนักงานใหม่รอบแรก (วัน)</label>
                <input
                  type="number"
                  min={1}
                  max={365}
                  value={config.new_hire_lookback_days}
                  onChange={(e) => setConfig({ ...config, new_hire_lookback_days: Number(e.target.value) || 30 })}
                  className="w-full px-3 py-1.5 border border-slate-300 rounded-lg font-mono"
                />
              </div>
            </div>

            <div className="flex flex-wrap gap-4 text-xs font-semibold text-slate-700">
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.notify_telegram}
                  onChange={(e) => setConfig({ ...config, notify_telegram: e.target.checked })}
                />
                <span>แจ้งเตือน Telegram</span>
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.notify_web_push}
                  onChange={(e) => setConfig({ ...config, notify_web_push: e.target.checked })}
                />
                <span>แจ้งเตือน Web Push / Inbox</span>
              </label>
              <label className="flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={config.include_in_daily_digest}
                  onChange={(e) => setConfig({ ...config, include_in_daily_digest: e.target.checked })}
                />
                <span>รวมสรุปในอีเมลรายงานเช้า 07:00 น.</span>
              </label>
            </div>

            {/* Last Run Status */}
            {config.last_run_at && (
              <div className="p-3 rounded-lg bg-slate-50 border border-slate-200 text-xs flex flex-col sm:flex-row sm:items-center justify-between gap-2">
                <div>
                  <span className="font-bold text-slate-800">ซิงก์ล่าสุด:</span>{" "}
                  <span className="font-mono text-slate-700">{formatDateTime(config.last_run_at)}</span>{" "}
                  <span
                    className={`px-2 py-0.5 rounded text-[10px] font-bold border ${
                      config.last_run_status === "SUCCESS"
                        ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                        : "bg-rose-50 text-rose-700 border-rose-200"
                    }`}
                  >
                    {config.last_run_status}
                  </span>
                  {config.last_run_summary && (
                    <div className="text-[11px] text-slate-600 mt-0.5">{config.last_run_summary}</div>
                  )}
                </div>
                <Link
                  href="/offboarding?tab=hr"
                  className="inline-flex items-center gap-1 text-sky-700 hover:text-sky-900 font-bold shrink-0"
                >
                  <span>เปิดตรวจสอบรายการ</span>
                  <ExternalLink className="w-3.5 h-3.5" />
                </Link>
              </div>
            )}

            {/* Connection Test & Company ID Discovery */}
            <div className="p-3 rounded-lg bg-sky-50/60 border border-sky-200 space-y-2">
              <div className="flex flex-col sm:flex-row gap-2">
                <input
                  type="text"
                  value={keyword}
                  onChange={(e) => setKeyword(e.target.value)}
                  placeholder="keyword ทดสอบค้นหาพนักงานรายคน (ไม่บังคับ)"
                  className="flex-1 px-3 py-1.5 text-xs bg-white border border-sky-200 rounded-lg focus:outline-none focus:border-sky-500"
                />
                <button
                  type="button"
                  onClick={handleTest}
                  disabled={testing}
                  className="px-3.5 py-1.5 bg-sky-700 hover:bg-sky-800 text-white text-xs font-bold rounded-lg flex items-center justify-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  {testing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Search className="w-3.5 h-3.5" />}
                  <span>{testing ? "กำลังทดสอบ..." : "ทดสอบเชื่อมต่อ & ค้นหา Company ID"}</span>
                </button>
              </div>

              {testResult && (
                <div
                  className={`p-2.5 rounded-lg border text-xs space-y-2 ${
                    testResult.success
                      ? "bg-emerald-50 border-emerald-200 text-emerald-950"
                      : "bg-rose-50 border-rose-200 text-rose-900"
                  }`}
                >
                  <div className="font-bold flex items-center gap-1.5">
                    {testResult.success ? (
                      <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
                    ) : (
                      <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
                    )}
                    <span>{testResult.message}</span>
                  </div>
                  {testResult.success && (
                    <div className="text-[11px] space-y-1.5">
                      <div>พบข้อมูลทั้งหมด (Active): <strong>{testResult.total_records}</strong> รายการ</div>
                      {testResult.discovered_companies.length > 0 && (
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="font-semibold">Company ID ที่พบ:</span>
                          {testResult.discovered_companies.map((c) => (
                            <button
                              key={c.company_id}
                              type="button"
                              onClick={() => setConfig({ ...config, company_id: c.company_id })}
                              className="px-2 py-0.5 rounded bg-white border border-emerald-300 hover:bg-emerald-100 font-mono text-[11px] font-bold text-emerald-900 cursor-pointer"
                            >
                              {c.company_id} (เลือกใช้)
                            </button>
                          ))}
                        </div>
                      )}
                    </div>
                  )}
                </div>
              )}
            </div>

            {syncResult && (
              <div
                className={`p-3 rounded-lg border text-xs ${
                  syncResult.status === "SUCCESS"
                    ? "bg-emerald-50 border-emerald-200 text-emerald-950"
                    : "bg-rose-50 border-rose-200 text-rose-900"
                }`}
              >
                <div className="font-bold">
                  ผลการซิงก์ ({syncResult.run_code}): {syncResult.status}
                </div>
                <div className="text-[11px] mt-0.5">
                  {syncResult.summary || syncResult.error_message || "-"}
                </div>
              </div>
            )}

            {saveMsg && (
              <div
                className={`p-2.5 rounded-lg border text-xs font-bold flex items-center gap-1.5 ${
                  saveMsg.type === "success"
                    ? "bg-emerald-50 border-emerald-200 text-emerald-800"
                    : "bg-rose-50 border-rose-200 text-rose-800"
                }`}
              >
                {saveMsg.type === "success" ? (
                  <CheckCircle2 className="w-4 h-4 shrink-0" />
                ) : (
                  <AlertTriangle className="w-4 h-4 shrink-0" />
                )}
                <span>{saveMsg.text}</span>
              </div>
            )}

            {/* Action Buttons */}
            <div className="flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={handleSyncNow}
                disabled={syncing || !config.has_api_key}
                className="px-4 py-2 bg-slate-800 hover:bg-slate-900 text-white text-xs font-bold rounded-lg flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                <RefreshCw className={`w-3.5 h-3.5 ${syncing ? "animate-spin" : ""}`} />
                <span>{syncing ? "กำลังซิงก์..." : "ซิงก์ HumanSoft ทันที (Read-Only)"}</span>
              </button>

              <button
                type="submit"
                disabled={saving}
                className="px-4 py-2 bg-sky-600 hover:bg-sky-700 text-white text-xs font-bold rounded-lg flex items-center gap-1.5 cursor-pointer shadow-sm disabled:opacity-50"
              >
                {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                <span>{saving ? "กำลังบันทึก..." : "บันทึกการตั้งค่า HumanSoft"}</span>
              </button>
            </div>
          </>
        )}
      </form>
    </div>
  );
}
