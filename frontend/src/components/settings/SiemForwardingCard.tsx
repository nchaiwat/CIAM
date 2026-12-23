"use client";

import React, { useEffect, useState } from "react";
import {
  Radio,
  Save,
  Send,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Eye,
  EyeOff,
  Shield,
} from "lucide-react";
import { ciamApi, SiemConfig, SiemTestResponse } from "@/lib/api";
import { formatDateTime } from "@/lib/date";

export default function SiemForwardingCard() {
  const [config, setConfig] = useState<SiemConfig>({
    enabled: false,
    protocol: "SYSLOG_UDP",
    payload_format: "CEF",
    host: "",
    port: 514,
    webhook_url: "",
    auth_header_name: "Authorization",
    has_auth_token: false,
    auth_token_masked: "",
    verify_tls: true,
    min_severity: "INFO",
    forward_spoke_logs: true,
    include_event_ids: [],
    timeout_seconds: 3,
    facility: 10,
  });
  const [inputToken, setInputToken] = useState("");
  const [showToken, setShowToken] = useState(false);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [testing, setTesting] = useState(false);
  const [saveMsg, setSaveMsg] = useState<{ type: "success" | "error"; text: string } | null>(null);
  const [testResult, setTestResult] = useState<SiemTestResponse | null>(null);

  const loadConfig = async () => {
    try {
      setLoading(true);
      const data = await ciamApi.getSiemConfig();
      setConfig(data);
    } catch (err: any) {
      setSaveMsg({ type: "error", text: err?.message || "ไม่สามารถโหลดการตั้งค่า SIEM ได้" });
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadConfig();
  }, []);

  const isSyslog = config.protocol.startsWith("SYSLOG_");

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      setSaving(true);
      setSaveMsg(null);
      const updated = await ciamApi.updateSiemConfig({
        enabled: config.enabled,
        protocol: config.protocol,
        payload_format: config.payload_format,
        host: config.host.trim(),
        port: Number(config.port) || 514,
        webhook_url: config.webhook_url.trim(),
        auth_header_name: config.auth_header_name.trim() || "Authorization",
        auth_token: inputToken.trim() ? inputToken.trim() : undefined,
        verify_tls: config.verify_tls,
        min_severity: config.min_severity,
        forward_spoke_logs: config.forward_spoke_logs,
        timeout_seconds: Number(config.timeout_seconds) || 3,
        facility: Number(config.facility),
      });
      setConfig(updated);
      setInputToken("");
      setSaveMsg({ type: "success", text: "บันทึกการตั้งค่าส่งต่อ Log ไปยัง External SIEM สำเร็จ" });
      setTimeout(() => setSaveMsg(null), 5000);
    } catch (err: any) {
      setSaveMsg({ type: "error", text: err?.message || "บันทึกการตั้งค่า SIEM ล้มเหลว" });
    } finally {
      setSaving(false);
    }
  };

  const handleTest = async () => {
    try {
      setTesting(true);
      setTestResult(null);
      const res = await ciamApi.testSiemForwarding({
        protocol: config.protocol,
        payload_format: config.payload_format,
        host: config.host.trim(),
        port: Number(config.port) || 514,
        webhook_url: config.webhook_url.trim(),
        auth_header_name: config.auth_header_name.trim() || "Authorization",
        auth_token: inputToken.trim() || undefined,
        verify_tls: config.verify_tls,
        timeout_seconds: Number(config.timeout_seconds) || 3,
        facility: Number(config.facility),
      });
      setTestResult(res);
    } catch (err: any) {
      setTestResult({
        success: false,
        message: err?.message || "ไม่สามารถทดสอบส่ง Log ได้",
        latency_ms: 0,
        protocol: config.protocol,
        payload_format: config.payload_format,
        sample_payload: "",
      });
    } finally {
      setTesting(false);
    }
  };

  return (
    <div id="siem-forwarding" className="bg-white rounded-xl border border-slate-200 shadow-xs overflow-hidden">
      {/* Card Header */}
      <div className="px-5 py-4 bg-gradient-to-r from-slate-900 to-indigo-950 text-white flex flex-col sm:flex-row sm:items-center justify-between gap-2">
        <div className="flex items-center space-x-3">
          <div className="w-9 h-9 rounded-lg bg-sky-500/20 border border-sky-400/30 flex items-center justify-center">
            <Radio className="w-5 h-5 text-sky-300" />
          </div>
          <div>
            <h2 className="text-sm font-black tracking-tight flex items-center gap-2">
              ส่งต่อ Log ไปยัง External SIEM / Log System (Standard)
              <span className="px-1.5 py-0.5 text-[10px] font-mono rounded bg-white/10 text-sky-200 border border-white/20">
                v2.20.0
              </span>
            </h2>
            <p className="text-[11px] text-slate-300">
              รองรับ Syslog RFC 5424 (UDP/TCP/TLS), CEF, ECS JSON และ Splunk HEC แบบ Non-blocking Queue (Admin Only)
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
          {config.enabled ? "🟢 เปิดใช้งานการส่งต่อ" : "⚪ ปิดใช้งาน"}
        </span>
      </div>

      {/* Body */}
      <form onSubmit={handleSave} className="p-5 space-y-4">
        {loading ? (
          <div className="py-6 text-center text-xs text-slate-500 font-semibold">กำลังโหลดการตั้งค่า SIEM...</div>
        ) : (
          <>
            {/* Telemetry Strip */}
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2.5 text-xs">
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-[10px] font-bold text-slate-500 uppercase">ส่งสำเร็จ (รอบรันนี้)</div>
                <div className="font-mono font-black text-emerald-700 text-base">
                  {config.telemetry?.total_forwarded ?? 0}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="text-[10px] font-bold text-slate-500 uppercase">ส่งล้มเหลว</div>
                <div className="font-mono font-black text-rose-700 text-base">
                  {config.telemetry?.total_failed ?? 0}
                </div>
              </div>
              <div className="p-2.5 rounded-lg bg-slate-50 border border-slate-200 col-span-2">
                <div className="text-[10px] font-bold text-slate-500 uppercase">ส่งสำเร็จล่าสุด / สถานะผิดพลาด</div>
                <div className="font-mono text-[11px] font-semibold text-slate-700 truncate mt-0.5">
                  {config.telemetry?.last_error
                    ? `⚠️ ${config.telemetry.last_error}`
                    : config.telemetry?.last_forwarded_at
                    ? formatDateTime(config.telemetry.last_forwarded_at)
                    : "ยังไม่มีรายการส่งต่อ"}
                </div>
              </div>
            </div>

            {/* Master Toggles */}
            <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
              <label className="flex items-center justify-between p-3 rounded-lg border border-blue-200 bg-blue-50/50 cursor-pointer">
                <div>
                  <div className="text-xs font-extrabold text-blue-950">เปิดส่งต่อ Log ไปยัง External SIEM</div>
                  <div className="text-[11px] text-blue-700">ส่งออกแบบ Real-time หลังบันทึก DB สำเร็จ</div>
                </div>
                <input
                  type="checkbox"
                  checked={config.enabled}
                  onChange={(e) => setConfig({ ...config, enabled: e.target.checked })}
                  className="w-4 h-4 text-blue-600 rounded border-slate-300"
                />
              </label>
              <label className="flex items-center justify-between p-3 rounded-lg border border-teal-200 bg-teal-50/50 cursor-pointer">
                <div>
                  <div className="text-xs font-extrabold text-teal-950">ส่งต่อ Log จากระบบลูก (Spoke Apps) ด้วย</div>
                  <div className="text-[11px] text-teal-700">รวม Event ที่ Spoke ส่งเข้ามาผ่าน /api/v1/logs/ingest</div>
                </div>
                <input
                  type="checkbox"
                  checked={config.forward_spoke_logs}
                  onChange={(e) => setConfig({ ...config, forward_spoke_logs: e.target.checked })}
                  className="w-4 h-4 text-teal-600 rounded border-slate-300"
                />
              </label>
            </div>

            {/* Protocol / Format / Severity / Timeout */}
            <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3">
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">Protocol (มาตรฐานส่งต่อ)</label>
                <select
                  value={config.protocol}
                  onChange={(e) => {
                    const nextProto = e.target.value;
                    setConfig({
                      ...config,
                      protocol: nextProto,
                      port: nextProto === "SYSLOG_TLS" ? 6514 : 514,
                    });
                  }}
                  className="w-full px-2.5 py-2 text-xs font-bold border border-slate-300 rounded-lg bg-white"
                >
                  <option value="SYSLOG_UDP">Syslog UDP (RFC 5424)</option>
                  <option value="SYSLOG_TCP">Syslog TCP (RFC 5424)</option>
                  <option value="SYSLOG_TLS">Syslog TLS (Encrypted)</option>
                  <option value="HTTP_WEBHOOK">HTTP Webhook / Splunk HEC</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">Payload Format</label>
                <select
                  value={config.payload_format}
                  onChange={(e) => setConfig({ ...config, payload_format: e.target.value })}
                  className="w-full px-2.5 py-2 text-xs font-bold border border-slate-300 rounded-lg bg-white"
                >
                  <option value="CEF">CEF (ArcSight / QRadar / Wazuh)</option>
                  <option value="RFC5424_JSON">RFC 5424 + ECS JSON</option>
                  <option value="JSON">ECS 8.11 JSON</option>
                  <option value="SPLUNK_HEC">Splunk HEC Envelope</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">ความรุนแรงขั้นต่ำ (Min Severity)</label>
                <select
                  value={config.min_severity}
                  onChange={(e) => setConfig({ ...config, min_severity: e.target.value })}
                  className="w-full px-2.5 py-2 text-xs font-bold border border-slate-300 rounded-lg bg-white"
                >
                  <option value="INFO">INFO (ส่งทั้งหมด)</option>
                  <option value="LOW">LOW ขึ้นไป</option>
                  <option value="MEDIUM">MEDIUM ขึ้นไป</option>
                  <option value="HIGH">HIGH ขึ้นไป</option>
                  <option value="CRITICAL">CRITICAL เท่านั้น</option>
                </select>
              </div>
              <div>
                <label className="block text-[11px] font-bold text-slate-700 mb-1">Timeout (วินาที)</label>
                <input
                  type="number"
                  min={1}
                  max={15}
                  step={0.5}
                  value={config.timeout_seconds}
                  onChange={(e) => setConfig({ ...config, timeout_seconds: Number(e.target.value) })}
                  className="w-full px-2.5 py-2 text-xs font-mono border border-slate-300 rounded-lg"
                />
              </div>
            </div>

            {/* Destination Settings */}
            {isSyslog ? (
              <div className="grid grid-cols-1 sm:grid-cols-4 gap-3 p-3.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="sm:col-span-2">
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">Syslog Host / IP Address</label>
                  <input
                    type="text"
                    value={config.host}
                    onChange={(e) => setConfig({ ...config, host: e.target.value })}
                    placeholder="เช่น siem.windowasia.com หรือ 192.168.10.50"
                    className="w-full px-3 py-2 text-xs font-mono border border-slate-300 rounded-lg bg-white"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">Port</label>
                  <input
                    type="number"
                    min={1}
                    max={65535}
                    value={config.port}
                    onChange={(e) => setConfig({ ...config, port: Number(e.target.value) })}
                    className="w-full px-3 py-2 text-xs font-mono border border-slate-300 rounded-lg bg-white"
                  />
                </div>
                <div className="flex items-end pb-1">
                  <label className="flex items-center gap-2 text-xs font-bold text-slate-700 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={config.verify_tls}
                      onChange={(e) => setConfig({ ...config, verify_tls: e.target.checked })}
                      className="w-4 h-4 rounded border-slate-300"
                    />
                    <span>Verify TLS Cert</span>
                  </label>
                </div>
              </div>
            ) : (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3 p-3.5 rounded-lg bg-slate-50 border border-slate-200">
                <div className="md:col-span-2">
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">HTTP Webhook / Splunk HEC URL</label>
                  <input
                    type="url"
                    value={config.webhook_url}
                    onChange={(e) => setConfig({ ...config, webhook_url: e.target.value })}
                    placeholder="https://siem.windowasia.com:8088/services/collector/event"
                    className="w-full px-3 py-2 text-xs font-mono border border-slate-300 rounded-lg bg-white"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">Auth Header Name</label>
                  <input
                    type="text"
                    value={config.auth_header_name}
                    onChange={(e) => setConfig({ ...config, auth_header_name: e.target.value })}
                    placeholder="Authorization"
                    className="w-full px-3 py-2 text-xs font-mono border border-slate-300 rounded-lg bg-white"
                  />
                </div>
                <div>
                  <label className="block text-[11px] font-bold text-slate-700 mb-1">
                    Auth Token {config.has_auth_token && `(บันทึกแล้ว: ${config.auth_token_masked})`}
                  </label>
                  <div className="relative">
                    <input
                      type={showToken ? "text" : "password"}
                      value={inputToken}
                      onChange={(e) => setInputToken(e.target.value)}
                      placeholder={config.has_auth_token ? "เว้นว่างเพื่อคงค่าเดิม" : "เช่น Splunk <TOKEN> หรือ Bearer <TOKEN>"}
                      className="w-full pr-9 pl-3 py-2 text-xs font-mono border border-slate-300 rounded-lg bg-white"
                    />
                    <button
                      type="button"
                      onClick={() => setShowToken((v) => !v)}
                      className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-700"
                    >
                      {showToken ? <EyeOff className="w-3.5 h-3.5" /> : <Eye className="w-3.5 h-3.5" />}
                    </button>
                  </div>
                </div>
              </div>
            )}

            <div className="text-[11px] text-slate-500 flex items-center gap-1.5">
              <Shield className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
              <span>ระบบป้องกัน SSRF (บล็อก Cloud Metadata 169.254.169.254), ปิด HTTP Redirects และ Mask Secret ใน Audit Details อัตโนมัติ</span>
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
                className={`p-3 rounded-lg border space-y-2 text-xs ${
                  testResult.success
                    ? "bg-emerald-50 border-emerald-200 text-emerald-950"
                    : "bg-rose-50 border-rose-200 text-rose-950"
                }`}
              >
                <div className="font-extrabold flex items-center justify-between gap-2">
                  <span>
                    {testResult.success ? "✅ ทดสอบส่ง Log สำเร็จ" : "❌ ทดสอบส่ง Log ล้มเหลว"} ({testResult.protocol} /{" "}
                    {testResult.payload_format})
                  </span>
                  <span className="font-mono text-[11px]">{testResult.latency_ms} ms</span>
                </div>
                <div className="font-mono text-[11px] break-words">{testResult.message}</div>
                {testResult.sample_payload && (
                  <pre className="p-2 bg-slate-950 text-sky-300 font-mono text-[10px] rounded overflow-x-auto whitespace-pre-wrap break-all">
                    {testResult.sample_payload}
                  </pre>
                )}
              </div>
            )}

            <div className="flex flex-col sm:flex-row items-center justify-end gap-2 pt-2 border-t border-slate-200">
              <button
                type="button"
                onClick={handleTest}
                disabled={testing}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-sky-50 hover:bg-sky-100 text-sky-800 border border-sky-300 rounded-lg text-xs font-bold transition cursor-pointer disabled:opacity-50"
              >
                {testing ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Send className="w-3.5 h-3.5" />}
                <span>{testing ? "กำลังทดสอบส่ง..." : "ทดสอบส่ง Event ID 5504"}</span>
              </button>
              <button
                type="submit"
                disabled={saving}
                className="w-full sm:w-auto inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-lg text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
              >
                {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                <span>{saving ? "กำลังบันทึก..." : "บันทึกการตั้งค่า SIEM"}</span>
              </button>
            </div>
          </>
        )}
      </form>
    </div>
  );
}
