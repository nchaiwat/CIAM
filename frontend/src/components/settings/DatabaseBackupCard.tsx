"use client";

import React, { useCallback, useEffect, useState } from "react";
import {
  Database,
  Download,
  RefreshCw,
  Save,
  Key,
  Lock,
  Trash2,
  Copy,
  Check,
  Terminal,
  ShieldCheck,
  AlertTriangle,
  HardDrive,
} from "lucide-react";
import {
  ciamApi,
  BackupConfig,
  BackupOverviewResponse,
  BackupRunItem,
} from "@/lib/api";
import { formatDateTime } from "@/lib/date";

function formatBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(2)} MB`;
}

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export default function DatabaseBackupCard() {
  const [overview, setOverview] = useState<BackupOverviewResponse | null>(null);
  const [cfg, setCfg] = useState<BackupConfig | null>(null);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [running, setRunning] = useState(false);
  const [message, setMessage] = useState<{ type: "ok" | "err"; text: string } | null>(null);

  const [newPullKey, setNewPullKey] = useState<string | null>(null);
  const [newPassphrase, setNewPassphrase] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState<"key" | "pw" | "ps" | "sh" | null>(null);
  const [downloadingId, setDownloadingId] = useState<number | null>(null);
  const [deletingId, setDeletingId] = useState<number | null>(null);

  const loadOverview = useCallback(async () => {
    try {
      setLoading(true);
      const data = await ciamApi.getBackupOverview(50);
      setOverview(data);
      setCfg(data.config);
    } catch (err: any) {
      setMessage({
        type: "err",
        text: err?.message || "ไม่สามารถโหลดข้อมูลการสำรองข้อมูลได้",
      });
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const copyText = async (text: string, tag: "key" | "pw" | "ps" | "sh") => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(tag);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {}
  };

  const handleSave = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!cfg) return;
    try {
      setSaving(true);
      setMessage(null);
      const updated = await ciamApi.updateBackupConfig({
        enabled: cfg.enabled,
        schedule_time: cfg.schedule_time,
        retention_count: cfg.retention_count,
        encrypt_backups: cfg.encrypt_backups,
        include_oidc_keys: cfg.include_oidc_keys,
        notify_telegram: cfg.notify_telegram,
        notify_web_push_on_failure: cfg.notify_web_push_on_failure,
        pull_api_enabled: cfg.pull_api_enabled,
      });
      setCfg(updated);
      setMessage({ type: "ok", text: "บันทึกการตั้งค่าการสำรองข้อมูลเรียบร้อยแล้ว" });
    } catch (err: any) {
      setMessage({ type: "err", text: err?.message || "บันทึกการตั้งค่าไม่สำเร็จ" });
    } finally {
      setSaving(false);
    }
  };

  const handleRunNow = async () => {
    try {
      setRunning(true);
      setMessage(null);
      const run = await ciamApi.runBackupNow();
      if (run.status === "SUCCESS") {
        setMessage({
          type: "ok",
          text: `สำรองข้อมูลสำเร็จ: ${run.filename} (${formatBytes(run.size_bytes)})`,
        });
      } else {
        setMessage({
          type: "err",
          text: `สำรองข้อมูลล้มเหลว: ${run.error_message || "Unknown error"}`,
        });
      }
      await loadOverview();
    } catch (err: any) {
      setMessage({ type: "err", text: err?.message || "ไม่สามารถสั่งสำรองข้อมูลได้" });
    } finally {
      setRunning(false);
    }
  };

  const handleRotateKey = async () => {
    if (
      cfg?.has_pull_api_key &&
      !confirm("การหมุนเวียน Pull API Key จะทำให้ Key เดิมใช้ไม่ได้ทันที ต้องการดำเนินการต่อหรือไม่?")
    ) {
      return;
    }
    try {
      setMessage(null);
      const res = await ciamApi.rotateBackupPullKey();
      setNewPullKey(res.api_key);
      setMessage({ type: "ok", text: res.message });
      await loadOverview();
    } catch (err: any) {
      setMessage({ type: "err", text: err?.message || "สร้าง Pull API Key ไม่สำเร็จ" });
    }
  };

  const handleRotatePassphrase = async () => {
    if (
      cfg?.has_passphrase &&
      !confirm(
        "รหัสผ่านเข้ารหัสใหม่จะใช้กับ Backup รอบถัดไป (Backup เก่าต้องใช้รหัสเดิมในการถอดรหัส!) โปรดเก็บรหัสเดิมไว้ให้ปลอดภัย ต้องการสร้างใหม่หรือไม่?"
      )
    ) {
      return;
    }
    try {
      setMessage(null);
      const res = await ciamApi.rotateBackupPassphrase();
      setNewPassphrase(res.passphrase);
      setMessage({ type: "ok", text: res.message });
      await loadOverview();
    } catch (err: any) {
      setMessage({ type: "err", text: err?.message || "สร้างรหัสผ่านเข้ารหัสไม่สำเร็จ" });
    }
  };

  const handleDownloadBackup = async (run: BackupRunItem) => {
    try {
      setDownloadingId(run.id);
      const { blob, filename } = await ciamApi.downloadBackupFile(run.id, run.filename);
      triggerBlobDownload(blob, filename);
    } catch (err: any) {
      setMessage({ type: "err", text: err?.message || "ดาวน์โหลดไฟล์ Backup ไม่สำเร็จ" });
    } finally {
      setDownloadingId(null);
    }
  };

  const handleDeleteBackup = async (run: BackupRunItem) => {
    if (!confirm(`ต้องการลบไฟล์ Backup "${run.filename}" ออกจาก VPS หรือไม่?`)) return;
    try {
      setDeletingId(run.id);
      await ciamApi.deleteBackupRun(run.id);
      setMessage({ type: "ok", text: `ลบไฟล์ ${run.filename} เรียบร้อยแล้ว` });
      await loadOverview();
    } catch (err: any) {
      setMessage({ type: "err", text: err?.message || "ลบไฟล์ Backup ไม่สำเร็จ" });
    } finally {
      setDeletingId(null);
    }
  };

  const handleDownloadScript = async (type: "windows" | "linux" | "decrypt") => {
    try {
      const { blob, filename } = await ciamApi.downloadBackupScript(type);
      triggerBlobDownload(blob, filename);
    } catch (err: any) {
      setMessage({ type: "err", text: err?.message || "ดาวน์โหลดสคริปต์ไม่สำเร็จ" });
    }
  };

  const psCmdSample = `powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\\CIAMBackup\\Invoke-CiamBackupPull.ps1 -CiamUrl https://ciam.windowasia.com -ApiKey <YOUR_BACKUP_API_KEY> -DestDir D:\\CIAM_Backups -RetentionDays 30`;
  const shCmdSample = `0 3 * * * CIAM_BACKUP_API_KEY="<YOUR_BACKUP_API_KEY>" /opt/ciam/pull-ciam-backup.sh --dest /volume1/backups/ciam --retention-days 30`;

  return (
    <div id="database-backup" className="bg-white rounded-xl border border-slate-300 shadow-xs overflow-hidden">
      {/* Header */}
      <div className="px-5 py-4 bg-gradient-to-r from-[#0b1329] to-slate-900 text-white flex flex-col sm:flex-row sm:items-center sm:justify-between gap-3">
        <div className="flex items-start space-x-3">
          <div className="w-10 h-10 rounded-lg bg-sky-500/20 border border-sky-400/30 flex items-center justify-center shrink-0">
            <Database className="w-5 h-5 text-sky-300" />
          </div>
          <div>
            <div className="flex items-center gap-2 flex-wrap">
              <h2 className="text-sm sm:text-base font-extrabold">
                สำรองข้อมูลฐานข้อมูล &amp; ดึงเก็บ On-Premise (Encrypted Backup)
              </h2>
              <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-emerald-500/20 text-emerald-300 border border-emerald-400/30">
                AES-256-GCM
              </span>
            </div>
            <p className="text-[11px] text-slate-300 mt-0.5">
              ตั้งเวลา Backup รายวันพร้อมเข้ารหัส, ดาวน์โหลดผ่านหน้าเว็บ หรือใช้ Script ดึงไฟล์ไปเก็บ Off-site ที่ On-Premise NAS / Server ผ่าน HTTPS 443
            </p>
          </div>
        </div>

        <button
          type="button"
          onClick={handleRunNow}
          disabled={running || loading}
          className="inline-flex items-center justify-center gap-1.5 px-4 py-2 rounded-lg bg-sky-500 hover:bg-sky-400 text-slate-950 text-xs font-extrabold transition-colors disabled:opacity-50 cursor-pointer shrink-0 shadow-sm"
        >
          {running ? (
            <RefreshCw className="w-3.5 h-3.5 animate-spin" />
          ) : (
            <HardDrive className="w-3.5 h-3.5" />
          )}
          <span>{running ? "กำลังสำรองข้อมูล..." : "สำรองข้อมูลทันที (Backup Now)"}</span>
        </button>
      </div>

      <div className="p-5 space-y-5">
        {message && (
          <div
            className={`px-3.5 py-2.5 rounded-lg border text-xs font-semibold flex items-center gap-2 ${
              message.type === "ok"
                ? "bg-emerald-50 border-emerald-300 text-emerald-900"
                : "bg-rose-50 border-rose-300 text-rose-900"
            }`}
          >
            {message.type === "ok" ? (
              <ShieldCheck className="w-4 h-4 text-emerald-600 shrink-0" />
            ) : (
              <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
            )}
            <span>{message.text}</span>
          </div>
        )}

        {/* One-time revealed secrets */}
        {newPullKey && (
          <div className="p-3.5 rounded-lg bg-amber-50 border border-amber-400 space-y-1.5 text-xs">
            <div className="font-extrabold text-amber-950">
              ⚠️ Backup Pull API Key ใหม่ (แสดงครั้งเดียว — โปรดคัดลอกเก็บทันที)
            </div>
            <div className="flex items-center gap-2">
              <code className="flex-1 font-mono text-[11px] bg-white px-2.5 py-1.5 rounded border border-amber-300 break-all">
                {newPullKey}
              </code>
              <button
                type="button"
                onClick={() => copyText(newPullKey, "key")}
                className="px-2.5 py-1.5 rounded bg-amber-600 hover:bg-amber-700 text-white font-bold inline-flex items-center gap-1 cursor-pointer shrink-0"
              >
                {copiedKey === "key" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copiedKey === "key" ? "คัดลอกแล้ว" : "คัดลอก"}</span>
              </button>
            </div>
          </div>
        )}

        {newPassphrase && (
          <div className="p-3.5 rounded-lg bg-rose-50 border border-rose-400 space-y-1.5 text-xs">
            <div className="font-extrabold text-rose-950">
              🔐 รหัสผ่านเข้ารหัส Backup ใหม่ (แสดงครั้งเดียว — ต้องใช้ตอนกู้คืนข้อมูล Off-site!)
            </div>
            <div className="flex items-center gap-2">
              <code className="flex-1 font-mono text-[11px] bg-white px-2.5 py-1.5 rounded border border-rose-300 break-all">
                {newPassphrase}
              </code>
              <button
                type="button"
                onClick={() => copyText(newPassphrase, "pw")}
                className="px-2.5 py-1.5 rounded bg-rose-600 hover:bg-rose-700 text-white font-bold inline-flex items-center gap-1 cursor-pointer shrink-0"
              >
                {copiedKey === "pw" ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                <span>{copiedKey === "pw" ? "คัดลอกแล้ว" : "คัดลอก"}</span>
              </button>
            </div>
          </div>
        )}

        {/* Quick Storage Stats */}
        {overview && (
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5 text-xs">
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-[10px] font-bold text-slate-500 uppercase">ไฟล์ Backup บน VPS</div>
              <div className="text-lg font-black text-slate-900 font-mono mt-0.5">
                {overview.total_stored_backups} <span className="text-xs font-sans font-semibold text-slate-500">ไฟล์</span>
              </div>
              <div className="text-[11px] text-slate-600">
                พื้นที่ใช้รวม {formatBytes(overview.total_stored_bytes)}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-[10px] font-bold text-slate-500 uppercase">รอบถัดไป (Auto)</div>
              <div className="text-sm font-extrabold text-slate-900 mt-1">
                {cfg?.enabled
                  ? `${cfg.schedule_time} น. (ทุกวัน)`
                  : "ปิดใช้งาน Auto Backup"}
              </div>
              <div className="text-[11px] text-slate-500 truncate">
                {cfg?.last_summary || "ยังไม่เคยสำรองข้อมูล"}
              </div>
            </div>
            <div className="p-3 rounded-lg bg-slate-50 border border-slate-200">
              <div className="text-[10px] font-bold text-slate-500 uppercase">ดึงเก็บ On-Premise ล่าสุด</div>
              <div className="text-sm font-extrabold text-slate-900 mt-1">
                {overview.latest_backup?.last_pulled_at
                  ? formatDateTime(overview.latest_backup.last_pulled_at)
                  : "ยังไม่ถูกดึงออกไป On-Prem"}
              </div>
              <div className="text-[11px] text-slate-500 font-mono">
                {overview.latest_backup?.last_pulled_by_ip
                  ? `จาก IP: ${overview.latest_backup.last_pulled_by_ip}`
                  : "ใช้สคริปต์ด้านล่างเพื่อตั้งค่า Pull อัตโนมัติ"}
              </div>
            </div>
          </div>
        )}

        {/* Settings Form */}
        {cfg && (
          <form onSubmit={handleSave} className="grid grid-cols-1 md:grid-cols-2 gap-4 p-4 rounded-lg bg-slate-50 border border-slate-200 text-xs">
            <div className="space-y-3">
              <div className="flex items-center justify-between">
                <label className="font-bold text-slate-800">เปิดใช้งาน Auto Backup รายวัน</label>
                <input
                  type="checkbox"
                  checked={cfg.enabled}
                  onChange={(e) => setCfg({ ...cfg, enabled: e.target.checked })}
                  className="w-4 h-4 text-blue-600 rounded cursor-pointer"
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">เวลา Backup (ICT)</label>
                  <input
                    type="time"
                    value={cfg.schedule_time}
                    onChange={(e) => setCfg({ ...cfg, schedule_time: e.target.value })}
                    className="w-full px-2.5 py-1.5 rounded border border-slate-300 bg-white font-mono"
                  />
                </div>
                <div>
                  <label className="block font-semibold text-slate-700 mb-1">เก็บย้อนหลัง (ไฟล์)</label>
                  <input
                    type="number"
                    min={3}
                    max={90}
                    value={cfg.retention_count}
                    onChange={(e) =>
                      setCfg({ ...cfg, retention_count: Math.max(3, Math.min(90, Number(e.target.value) || 14)) })
                    }
                    className="w-full px-2.5 py-1.5 rounded border border-slate-300 bg-white font-mono"
                  />
                </div>
              </div>
            </div>

            <div className="space-y-2.5">
              <label className="flex items-center justify-between cursor-pointer">
                <span className="font-semibold text-slate-800">เข้ารหัสไฟล์ด้วย AES-256-GCM</span>
                <input
                  type="checkbox"
                  checked={cfg.encrypt_backups}
                  onChange={(e) => setCfg({ ...cfg, encrypt_backups: e.target.checked })}
                  className="w-4 h-4 text-blue-600 rounded"
                />
              </label>
              <label className="flex items-center justify-between cursor-pointer">
                <span className="font-semibold text-slate-800">รวม OIDC Signing Keys (*.pem)</span>
                <input
                  type="checkbox"
                  checked={cfg.include_oidc_keys}
                  onChange={(e) => setCfg({ ...cfg, include_oidc_keys: e.target.checked })}
                  className="w-4 h-4 text-blue-600 rounded"
                />
              </label>
              <label className="flex items-center justify-between cursor-pointer">
                <span className="font-semibold text-slate-800">แจ้งเตือนผล Backup ทาง Telegram</span>
                <input
                  type="checkbox"
                  checked={cfg.notify_telegram}
                  onChange={(e) => setCfg({ ...cfg, notify_telegram: e.target.checked })}
                  className="w-4 h-4 text-blue-600 rounded"
                />
              </label>
              <label className="flex items-center justify-between cursor-pointer">
                <span className="font-semibold text-slate-800">เปิดใช้งาน On-Premise Pull API</span>
                <input
                  type="checkbox"
                  checked={cfg.pull_api_enabled}
                  onChange={(e) => setCfg({ ...cfg, pull_api_enabled: e.target.checked })}
                  className="w-4 h-4 text-blue-600 rounded"
                />
              </label>
            </div>

            <div className="md:col-span-2 flex flex-wrap items-center justify-between gap-2 pt-2 border-t border-slate-200">
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  onClick={handleRotatePassphrase}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-slate-300 text-slate-700 font-bold hover:bg-slate-100 cursor-pointer"
                >
                  <Lock className="w-3.5 h-3.5 text-rose-600" />
                  <span>
                    {cfg.has_passphrase ? "เปลี่ยนรหัสผ่านเข้ารหัส" : "สร้างรหัสผ่านเข้ารหัส"}
                  </span>
                </button>
                {cfg.has_passphrase && (
                  <span className="font-mono text-[10px] text-slate-500">
                    ({cfg.passphrase_masked})
                  </span>
                )}
              </div>

              <button
                type="submit"
                disabled={saving}
                className="inline-flex items-center gap-1.5 px-4 py-1.5 rounded-md bg-blue-600 hover:bg-blue-700 text-white font-bold disabled:opacity-50 cursor-pointer"
              >
                {saving ? <RefreshCw className="w-3.5 h-3.5 animate-spin" /> : <Save className="w-3.5 h-3.5" />}
                <span>{saving ? "กำลังบันทึก..." : "บันทึกการตั้งค่า Backup"}</span>
              </button>
            </div>
          </form>
        )}

        {/* On-Premise Pull Script & Key Panel */}
        <div className="p-4 rounded-lg bg-indigo-50/50 border border-indigo-200 space-y-3 text-xs">
          <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2">
            <div>
              <h3 className="font-extrabold text-indigo-950 flex items-center gap-1.5">
                <Terminal className="w-4 h-4 text-indigo-600" />
                <span>สคริปต์ดึงไฟล์ Backup ลงไปเก็บที่ On-Premise (Pull-Only HTTPS 443)</span>
              </h3>
              <p className="text-[11px] text-indigo-800 mt-0.5">
                ตรวจสอบ SHA-256 อัตโนมัติ, ไม่ต้องเปิดพอร์ต Firewall ขาเข้าฝั่งออฟฟิศ และไม่ฝัง API Key จริงในไฟล์สคริปต์
              </p>
            </div>

            <div className="flex items-center gap-2 shrink-0">
              {cfg?.has_pull_api_key && (
                <span className="font-mono text-[10px] bg-white px-2 py-1 rounded border border-indigo-200 text-indigo-900">
                  Key: {cfg.pull_api_key_masked}
                </span>
              )}
              <button
                type="button"
                onClick={handleRotateKey}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-md bg-indigo-600 hover:bg-indigo-700 text-white font-bold cursor-pointer"
              >
                <Key className="w-3.5 h-3.5" />
                <span>{cfg?.has_pull_api_key ? "หมุนเวียน Pull API Key" : "สร้าง Pull API Key"}</span>
              </button>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <button
              type="button"
              onClick={() => handleDownloadScript("windows")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-indigo-300 text-indigo-900 font-bold hover:bg-indigo-100 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Windows PowerShell (.ps1)</span>
            </button>
            <button
              type="button"
              onClick={() => handleDownloadScript("linux")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-indigo-300 text-indigo-900 font-bold hover:bg-indigo-100 cursor-pointer"
            >
              <Download className="w-3.5 h-3.5" />
              <span>Linux / Synology NAS (.sh)</span>
            </button>
            <button
              type="button"
              onClick={() => handleDownloadScript("decrypt")}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-slate-300 text-slate-800 font-bold hover:bg-slate-100 cursor-pointer"
            >
              <Lock className="w-3.5 h-3.5" />
              <span>สคริปต์ถอดรหัส Offline (.py)</span>
            </button>
          </div>

          <div className="space-y-2">
            <div className="bg-slate-900 text-slate-100 rounded-md p-2.5 font-mono text-[10px] flex items-start justify-between gap-2">
              <div className="break-all">
                <span className="text-sky-400 font-bold"># Windows Task Scheduler (03:00 น.):</span>
                <br />
                {psCmdSample}
              </div>
              <button
                type="button"
                onClick={() => copyText(psCmdSample, "ps")}
                className="text-slate-300 hover:text-white shrink-0 cursor-pointer"
                title="คัดลอกคำสั่ง"
              >
                {copiedKey === "ps" ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              </button>
            </div>
            <div className="bg-slate-900 text-slate-100 rounded-md p-2.5 font-mono text-[10px] flex items-start justify-between gap-2">
              <div className="break-all">
                <span className="text-emerald-400 font-bold"># Linux / NAS Crontab (03:00 น.):</span>
                <br />
                {shCmdSample}
              </div>
              <button
                type="button"
                onClick={() => copyText(shCmdSample, "sh")}
                className="text-slate-300 hover:text-white shrink-0 cursor-pointer"
                title="คัดลอกคำสั่ง"
              >
                {copiedKey === "sh" ? <Check className="w-3.5 h-3.5 text-emerald-400" /> : <Copy className="w-3.5 h-3.5" />}
              </button>
            </div>
          </div>
        </div>

        {/* Stored Backups Table */}
        <div className="space-y-2">
          <div className="flex items-center justify-between">
            <h3 className="text-xs font-extrabold text-slate-800">ประวัติและไฟล์ Backup ล่าสุด</h3>
            <button
              type="button"
              onClick={loadOverview}
              className="text-[11px] font-bold text-blue-600 hover:text-blue-800 inline-flex items-center gap-1 cursor-pointer"
            >
              <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} />
              <span>รีเฟรชรายการ</span>
            </button>
          </div>

          <div className="border border-slate-200 rounded-lg overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-100 border-b border-slate-200 text-[10px] font-extrabold text-slate-600 uppercase">
                <tr>
                  <th className="py-2 px-3">ไฟล์ Backup</th>
                  <th className="py-2 px-3">วัน-เวลา</th>
                  <th className="py-2 px-3">วิธี / การเข้ารหัส</th>
                  <th className="py-2 px-3 text-right">ขนาด</th>
                  <th className="py-2 px-3">SHA-256</th>
                  <th className="py-2 px-3">สถานะ / Pull ล่าสุด</th>
                  <th className="py-2 px-3 text-right">จัดการ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200">
                {!overview || overview.runs.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-6 text-center text-slate-500">
                      ยังไม่มีประวัติการสำรองข้อมูล — กด &ldquo;สำรองข้อมูลทันที&rdquo; ด้านบนเพื่อสร้างไฟล์แรก
                    </td>
                  </tr>
                ) : (
                  overview.runs.map((run) => (
                    <tr key={run.id} className="hover:bg-slate-50">
                      <td className="py-2 px-3">
                        <div className="font-mono font-bold text-slate-900 text-[11px]">{run.filename}</div>
                        <div className="text-[10px] text-slate-500">
                          {run.backup_code} • โดย {run.triggered_by}
                        </div>
                      </td>
                      <td className="py-2 px-3 font-mono text-[11px] text-slate-600 whitespace-nowrap">
                        {formatDateTime(run.created_at)}
                      </td>
                      <td className="py-2 px-3 whitespace-nowrap">
                        <div className="font-mono text-[10px] font-bold text-slate-700">{run.backup_method}</div>
                        <span
                          className={`inline-block text-[9px] font-bold px-1.5 py-0.2 rounded border mt-0.5 ${
                            run.is_encrypted
                              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                              : "bg-slate-100 text-slate-600 border-slate-200"
                          }`}
                        >
                          {run.is_encrypted ? "AES-256-GCM" : "Plain .tar.gz"}
                        </span>
                      </td>
                      <td className="py-2 px-3 text-right font-mono text-[11px] text-slate-800 whitespace-nowrap">
                        {formatBytes(run.size_bytes)}
                      </td>
                      <td className="py-2 px-3 font-mono text-[10px] text-slate-600" title={run.sha256 || ""}>
                        {run.sha256 ? `${run.sha256.slice(0, 12)}…` : "-"}
                      </td>
                      <td className="py-2 px-3 text-[11px]">
                        <span
                          className={`inline-block text-[10px] font-bold px-1.5 py-0.2 rounded border ${
                            run.status === "SUCCESS" && run.storage_exists
                              ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                              : run.status === "FAILED"
                              ? "bg-rose-50 text-rose-700 border-rose-200"
                              : "bg-slate-100 text-slate-500 border-slate-200"
                          }`}
                        >
                          {run.status}
                        </span>
                        {run.last_pulled_at && (
                          <div className="text-[10px] text-indigo-700 mt-0.5">
                            Pulled: {formatDateTime(run.last_pulled_at)}
                          </div>
                        )}
                      </td>
                      <td className="py-2 px-3 text-right whitespace-nowrap">
                        {run.status === "SUCCESS" && run.storage_exists ? (
                          <div className="inline-flex items-center gap-1.5">
                            <button
                              type="button"
                              onClick={() => handleDownloadBackup(run)}
                              disabled={downloadingId === run.id}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded bg-blue-50 border border-blue-200 text-blue-700 text-[10px] font-bold hover:bg-blue-100 cursor-pointer"
                            >
                              <Download className="w-3 h-3" />
                              <span>{downloadingId === run.id ? "..." : "โหลด"}</span>
                            </button>
                            <button
                              type="button"
                              onClick={() => handleDeleteBackup(run)}
                              disabled={deletingId === run.id}
                              className="p-1 rounded bg-rose-50 border border-rose-200 text-rose-600 hover:bg-rose-100 cursor-pointer"
                              title="ลบไฟล์ออกจาก VPS"
                            >
                              <Trash2 className="w-3 h-3" />
                            </button>
                          </div>
                        ) : (
                          <span className="text-[10px] text-slate-400">-</span>
                        )}
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      </div>
    </div>
  );
}
