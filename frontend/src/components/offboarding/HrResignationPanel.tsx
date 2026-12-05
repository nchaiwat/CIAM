"use client";

import { useEffect, useMemo, useState } from "react";
import {
  FileSpreadsheet,
  Upload,
  ShieldAlert,
  CheckCircle2,
  Clock,
  AlertTriangle,
  Link2,
  XCircle,
  RefreshCw,
  Sliders,
  Database,
  History,
  Lock,
  Unlock,
  Zap,
  Send,
} from "lucide-react";
import {
  ciamApi,
  HrBatchCommitResult,
  HrBatchDetailOut,
  HrBatchSummaryOut,
  HrConfigOut,
  HrMasterSeedResult,
  HrRecordOut,
  HrWatchListItem,
  UserListItem,
} from "@/lib/api";

interface HrResignationPanelProps {
  allUsers: UserListItem[];
  onUsersRefresh?: () => void;
}

type SubTab = "upload" | "watchlist" | "seed" | "history";
type RowFilter = "ALL" | "READY_AUTO_BLOCK" | "READY_SCHEDULE" | "NEEDS_REVIEW" | "UNMATCHED";

export default function HrResignationPanel({ allUsers, onUsersRefresh }: HrResignationPanelProps) {
  const [subTab, setSubTab] = useState<SubTab>("upload");

  // Upload & Preview state
  const [selectedFile, setSelectedFile] = useState<File | null>(null);
  const [columnOverrides, setColumnOverrides] = useState<Record<string, string>>({});
  const [previewData, setPreviewData] = useState<HrBatchDetailOut | null>(null);
  const [commitResult, setCommitResult] = useState<HrBatchCommitResult | null>(null);
  const [rowFilter, setRowFilter] = useState<RowFilter>("ALL");
  const [immediateOnSameDay, setImmediateOnSameDay] = useState(true);
  const [forceOverrideCb, setForceOverrideCb] = useState(false);

  const [uploading, setUploading] = useState(false);
  const [committing, setCommitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState("");
  const [statusBanner, setStatusBanner] = useState("");

  // Manual Link Modal / Inline picker state
  const [linkingRecordId, setLinkingRecordId] = useState<number | null>(null);
  const [linkSearch, setLinkSearch] = useState("");
  const [linkSelectedIdentityId, setLinkSelectedIdentityId] = useState<string>("");
  const [linkingBusy, setLinkingBusy] = useState(false);

  // Watchlist, History, Config
  const [watchList, setWatchList] = useState<HrWatchListItem[]>([]);
  const [watchLoading, setWatchLoading] = useState(false);
  const [batches, setBatches] = useState<HrBatchSummaryOut[]>([]);
  const [hrConfig, setHrConfig] = useState<HrConfigOut | null>(null);
  const [savingConfig, setSavingConfig] = useState(false);

  // Master Seed
  const [seedFile, setSeedFile] = useState<File | null>(null);
  const [seedLoading, setSeedLoading] = useState(false);
  const [seedResult, setSeedResult] = useState<HrMasterSeedResult | null>(null);

  const loadWatchList = async () => {
    try {
      setWatchLoading(true);
      const data = await ciamApi.getHrWatchList();
      setWatchList(data);
    } catch (err) {
      console.error(err);
    } finally {
      setWatchLoading(false);
    }
  };

  const loadHistoryAndConfig = async () => {
    try {
      const [b, c] = await Promise.all([ciamApi.getHrBatches(20), ciamApi.getHrConfig()]);
      setBatches(b);
      setHrConfig(c);
    } catch (err) {
      console.error(err);
    }
  };

  useEffect(() => {
    loadWatchList();
    loadHistoryAndConfig();
  }, []);

  const handleUploadPreview = async (overrides?: Record<string, string>) => {
    if (!selectedFile) {
      setErrorMsg("กรุณาเลือกไฟล์ Excel (.xlsx) หรือ CSV จาก Humansoft ก่อน");
      return;
    }
    try {
      setUploading(true);
      setErrorMsg("");
      setStatusBanner("");
      setCommitResult(null);
      const cleanedOverrides: Record<string, string | null> | undefined = overrides
        ? Object.fromEntries(Object.entries(overrides).map(([k, v]) => [k, v === "__NONE__" ? null : v]))
        : undefined;
      const res = await ciamApi.uploadHrResignationPreview(selectedFile, cleanedOverrides, "HUMANSOFT_EXCEL");
      setPreviewData(res);
      const mapInit: Record<string, string> = {};
      Object.entries(res.batch.column_mapping || {}).forEach(([k, v]) => {
        if (v) mapInit[k] = v;
      });
      setColumnOverrides(mapInit);
      setForceOverrideCb(false);
    } catch (err: any) {
      setErrorMsg(err.message || "อัปโหลดไฟล์ไม่สำเร็จ");
    } finally {
      setUploading(false);
    }
  };

  const handleCommitBatch = async () => {
    if (!previewData) return;
    const readyCount = previewData.records.filter((r) => r.enforcement_status === "READY_AUTO_BLOCK").length;
    const schedCount = previewData.records.filter((r) => r.enforcement_status === "READY_SCHEDULE").length;
    if (
      !window.confirm(
        `ยืนยันดำเนินการตามไฟล์ HR (${previewData.batch.filename})?\n` +
          `• Block SSO + Force ปิดทุก Spoke ทันที: ${readyCount} ราย\n` +
          `• เข้าคิวรอวันที่มีผล: ${schedCount} ราย\n` +
          `• พร้อมส่งแจ้งเตือน Telegram และ Web Push`
      )
    ) {
      return;
    }

    try {
      setCommitting(true);
      setErrorMsg("");
      const res = await ciamApi.commitHrBatch(previewData.batch.id, {
        auto_enforce_exact: true,
        force_override_circuit_breaker: forceOverrideCb,
        save_column_preset: true,
        immediate_on_same_day: immediateOnSameDay,
      });
      setCommitResult(res);
      setPreviewData({
        batch: res.batch,
        records: res.records,
        circuit_breaker_warning: res.circuit_breaker_message,
      });
      if (res.circuit_breaker_blocked) {
        setErrorMsg(res.circuit_breaker_message || "ถูกระงับโดย Circuit Breaker");
      } else {
        setStatusBanner(
          `ดำเนินการสำเร็จ: Block SSO ทันที ${res.enforced_count} ราย, เข้าคิวรอวันลาออก ${res.scheduled_count} ราย`
        );
      }
      await Promise.all([loadWatchList(), loadHistoryAndConfig()]);
      onUsersRefresh?.();
    } catch (err: any) {
      setErrorMsg(err.message || "ดำเนินการไม่สำเร็จ");
    } finally {
      setCommitting(false);
    }
  };

  const handleLinkRecord = async (recordId: number, identityId: number) => {
    try {
      setLinkingBusy(true);
      const updated = await ciamApi.linkHrRecord(recordId, { identity_id: identityId, enforce_now: true });
      if (previewData) {
        setPreviewData({
          ...previewData,
          records: previewData.records.map((r) => (r.id === recordId ? updated : r)),
        });
      }
      setLinkingRecordId(null);
      setLinkSearch("");
      setLinkSelectedIdentityId("");
      setStatusBanner(`ผูกบัญชีและดำเนินการกับ '${updated.matched_username}' เรียบร้อยแล้ว`);
      await loadWatchList();
      onUsersRefresh?.();
    } catch (err: any) {
      alert(err.message || "ผูกบัญชีไม่สำเร็จ");
    } finally {
      setLinkingBusy(false);
    }
  };

  const handleDismissRecord = async (recordId: number) => {
    try {
      const updated = await ciamApi.dismissHrRecord(recordId);
      if (previewData) {
        setPreviewData({
          ...previewData,
          records: previewData.records.map((r) => (r.id === recordId ? updated : r)),
        });
      }
    } catch (err: any) {
      alert(err.message || "ดำเนินการไม่สำเร็จ");
    }
  };

  const handleUploadMasterSeed = async () => {
    if (!seedFile) {
      setErrorMsg("กรุณาเลือกไฟล์รายชื่อพนักงานจาก Humansoft ก่อน");
      return;
    }
    try {
      setSeedLoading(true);
      setErrorMsg("");
      const res = await ciamApi.uploadHrMasterSeed(seedFile);
      setSeedResult(res);
      onUsersRefresh?.();
    } catch (err: any) {
      setErrorMsg(err.message || "นำเข้า Master Seed ไม่สำเร็จ");
    } finally {
      setSeedLoading(false);
    }
  };

  const handleEnforceIdentity = async (item: HrWatchListItem) => {
    if (!window.confirm(`ยืนยัน Block SSO และ Force ปิดทุก Spoke ของ '${item.username}' ทันที?`)) return;
    try {
      await ciamApi.enforceHrIdentity(item.identity_id);
      await loadWatchList();
      onUsersRefresh?.();
    } catch (err: any) {
      alert(err.message || "ดำเนินการไม่สำเร็จ");
    }
  };

  const handleClearBlock = async (item: HrWatchListItem) => {
    if (!window.confirm(`ปลดสถานะ HR ลาออกของ '${item.username}' กลับมาเป็นปกติ?`)) return;
    try {
      await ciamApi.clearHrBlock(item.identity_id);
      await loadWatchList();
      onUsersRefresh?.();
    } catch (err: any) {
      alert(err.message || "ปลดล็อกไม่สำเร็จ");
    }
  };

  const handleSaveConfig = async () => {
    if (!hrConfig) return;
    try {
      setSavingConfig(true);
      const saved = await ciamApi.updateHrConfig({
        auto_block_on_100_match: hrConfig.auto_block_on_100_match,
        scheduled_cutoff_time: hrConfig.scheduled_cutoff_time,
        circuit_breaker_min_count: hrConfig.circuit_breaker_min_count,
        circuit_breaker_max_ratio: hrConfig.circuit_breaker_max_ratio,
        notify_telegram: hrConfig.notify_telegram,
        notify_web_push: hrConfig.notify_web_push,
      });
      setHrConfig(saved);
      setStatusBanner("บันทึกการตั้งค่า HR Watchtower เรียบร้อยแล้ว");
    } catch (err: any) {
      setErrorMsg(err.message || "บันทึกการตั้งค่าไม่สำเร็จ");
    } finally {
      setSavingConfig(false);
    }
  };

  const filteredRecords = useMemo(() => {
    if (!previewData) return [];
    const recs = previewData.records;
    if (rowFilter === "ALL") return recs;
    if (rowFilter === "READY_AUTO_BLOCK") {
      return recs.filter((r) => ["READY_AUTO_BLOCK", "AUTO_BLOCKED", "GUARD_BLOCKED"].includes(r.enforcement_status));
    }
    if (rowFilter === "READY_SCHEDULE") {
      return recs.filter((r) => ["READY_SCHEDULE", "SCHEDULED"].includes(r.enforcement_status));
    }
    if (rowFilter === "NEEDS_REVIEW") {
      return recs.filter((r) => r.enforcement_status === "NEEDS_REVIEW");
    }
    return recs.filter((r) => ["UNMATCHED_NO_IT_ACCOUNT", "DISMISSED"].includes(r.enforcement_status));
  }, [previewData, rowFilter]);

  const manualCandidates = useMemo(() => {
    if (!linkSearch.trim()) return allUsers.slice(0, 12);
    const q = linkSearch.toLowerCase();
    return allUsers
      .filter(
        (u) =>
          u.username.toLowerCase().includes(q) ||
          u.full_name.toLowerCase().includes(q) ||
          (u.full_name_th && u.full_name_th.toLowerCase().includes(q)) ||
          (u.employee_id && u.employee_id.toLowerCase().includes(q))
      )
      .slice(0, 12);
  }, [allUsers, linkSearch]);

  const hrGhostCount = watchList.filter((w) => w.is_hr_ghost).length;

  const renderStatusBadge = (rec: HrRecordOut) => {
    switch (rec.enforcement_status) {
      case "AUTO_BLOCKED":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-rose-100 text-rose-900 border border-rose-300">
            <Lock className="w-3 h-3" /> Block SSO + Spoke แล้ว
          </span>
        );
      case "READY_AUTO_BLOCK":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-red-50 text-red-800 border border-red-300">
            <Zap className="w-3 h-3" /> 100% พร้อม Block ทันที
          </span>
        );
      case "SCHEDULED":
      case "READY_SCHEDULE":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-amber-100 text-amber-900 border border-amber-300">
            <Clock className="w-3 h-3" /> {rec.enforcement_status === "SCHEDULED" ? "รอวันมีผล (คิว)" : "รอวันมีผล"}
          </span>
        );
      case "NEEDS_REVIEW":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-orange-100 text-orange-900 border border-orange-300">
            <AlertTriangle className="w-3 h-3" /> รอยืนยันจับคู่
          </span>
        );
      case "GUARD_BLOCKED":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-purple-100 text-purple-900 border border-purple-300">
            <ShieldAlert className="w-3 h-3" /> ติด Circuit Breaker
          </span>
        );
      case "DISMISSED":
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-600 border border-slate-300">
            ข้ามรายการ
          </span>
        );
      default:
        return (
          <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[11px] font-bold bg-slate-100 text-slate-700 border border-slate-300">
            ไม่มีบัญชี IT
          </span>
        );
    }
  };

  return (
    <div className="space-y-5">
      {/* Sub-navigation */}
      <div className="flex flex-wrap items-center gap-2 bg-white p-2 rounded-lg border-2 border-slate-200 shadow-2xs">
        <button
          onClick={() => setSubTab("upload")}
          className={`flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-bold transition-colors ${
            subTab === "upload" ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
          }`}
        >
          <FileSpreadsheet className="w-4 h-4" />
          <span>อัปโหลดไฟล์ลาออก (Humansoft Excel)</span>
        </button>

        <button
          onClick={() => {
            setSubTab("watchlist");
            loadWatchList();
          }}
          className={`flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-bold transition-colors ${
            subTab === "watchlist" ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
          }`}
        >
          <ShieldAlert className="w-4 h-4" />
          <span>รายการเฝ้าระวัง HR ({watchList.length})</span>
          {hrGhostCount > 0 && (
            <span className="px-1.5 py-0.5 text-[10px] rounded-full bg-rose-600 text-white">
              HR-Ghost {hrGhostCount}
            </span>
          )}
        </button>

        <button
          onClick={() => setSubTab("seed")}
          className={`flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-bold transition-colors ${
            subTab === "seed" ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
          }`}
        >
          <Database className="w-4 h-4" />
          <span>นำเข้าชื่อไทย-รหัสพนักงาน (Master Seed)</span>
        </button>

        <button
          onClick={() => {
            setSubTab("history");
            loadHistoryAndConfig();
          }}
          className={`flex items-center gap-1.5 px-3.5 py-2 rounded-md text-xs font-bold transition-colors ${
            subTab === "history" ? "bg-slate-900 text-white" : "text-slate-700 hover:bg-slate-100"
          }`}
        >
          <History className="w-4 h-4" />
          <span>ประวัติ & ตั้งค่า Guardrail</span>
        </button>
      </div>

      {errorMsg && (
        <div className="p-3 rounded-lg bg-rose-50 border border-rose-300 text-rose-900 text-xs font-semibold flex items-center gap-2">
          <XCircle className="w-4 h-4 shrink-0 text-rose-600" />
          <span>{errorMsg}</span>
        </div>
      )}

      {statusBanner && (
        <div className="p-3 rounded-lg bg-emerald-50 border border-emerald-300 text-emerald-900 text-xs font-semibold flex items-center gap-2">
          <CheckCircle2 className="w-4 h-4 shrink-0 text-emerald-600" />
          <span>{statusBanner}</span>
        </div>
      )}

      {/* SUBTAB 1: UPLOAD & PREVIEW */}
      {subTab === "upload" && (
        <div className="space-y-5">
          <div className="bg-white p-5 rounded-lg border-2 border-slate-300 shadow-sm space-y-4">
            <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
              <div>
                <h2 className="text-base font-bold text-slate-900 flex items-center gap-2">
                  <Upload className="w-4 h-4 text-blue-600" />
                  <span>นำเข้าไฟล์รายชื่อพนักงานลาออกจาก Humansoft (.xlsx / .csv)</span>
                </h2>
                <p className="text-xs text-slate-600 mt-0.5">
                  รองรับคอลัมน์สลับตำแหน่งกันได้อัตโนมัติ (รหัสพนักงาน, ชื่อ, นามสกุล, ฝ่าย, วันที่ลาออก พ.ศ./ค.ศ.)
                  — ระบบจะตรวจสอบและ Preview ก่อนเสมอ
                </p>
              </div>
              <label className="flex items-center gap-2 text-xs font-semibold text-slate-700 bg-slate-50 px-3 py-1.5 rounded border border-slate-200 cursor-pointer">
                <input
                  type="checkbox"
                  checked={immediateOnSameDay}
                  onChange={(e) => setImmediateOnSameDay(e.target.checked)}
                  className="rounded border-slate-400"
                />
                <span>วันที่ลาออกตรงกับวันนี้ให้ Block ทันที</span>
              </label>
            </div>

            <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
              <input
                type="file"
                accept=".xlsx,.xlsm,.csv"
                onChange={(e) => {
                  const f = e.target.files?.[0] || null;
                  setSelectedFile(f);
                  setErrorMsg("");
                }}
                className="flex-1 text-xs text-slate-700 file:mr-3 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-xs file:font-bold file:bg-blue-50 file:text-blue-700 hover:file:bg-blue-100 border border-slate-300 rounded-md p-1.5 bg-slate-50"
              />
              <button
                onClick={() => handleUploadPreview()}
                disabled={uploading || !selectedFile}
                className="px-5 py-2.5 bg-blue-600 hover:bg-blue-700 disabled:bg-slate-400 text-white text-xs font-bold rounded-md flex items-center justify-center gap-2 transition-colors shadow-sm"
              >
                {uploading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <FileSpreadsheet className="w-4 h-4" />}
                <span>{uploading ? "กำลังวิเคราะห์ไฟล์..." : "อ่านไฟล์และ Preview การจับคู่"}</span>
              </button>
            </div>
          </div>

          {previewData && (
            <div className="space-y-4">
              {/* Column Mapper Bar */}
              <div className="bg-white p-4 rounded-lg border border-slate-300 shadow-2xs space-y-3">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs font-bold text-slate-800">
                    <Sliders className="w-4 h-4 text-slate-600" />
                    <span>การจับคู่คอลัมน์อัตโนมัติ (Batch: {previewData.batch.batch_code})</span>
                  </div>
                  <button
                    onClick={() => handleUploadPreview(columnOverrides)}
                    disabled={uploading}
                    className="px-3 py-1 bg-slate-100 hover:bg-slate-200 text-slate-800 text-xs font-bold rounded border border-slate-300"
                  >
                    คำนวณจับคู่ใหม่ตามคอลัมน์ที่เลือก
                  </button>
                </div>

                <div className="grid grid-cols-2 md:grid-cols-6 gap-2.5 text-xs">
                  {[
                    { key: "employee_id", label: "รหัสพนักงาน" },
                    { key: "full_name", label: "ชื่อ-นามสกุล (รวม)" },
                    { key: "first_name", label: "ชื่อ (แยกช่อง)" },
                    { key: "last_name", label: "นามสกุล (แยกช่อง)" },
                    { key: "department", label: "ฝ่าย/แผนก" },
                    { key: "resignation_date", label: "วันที่ลาออก" },
                  ].map((field) => (
                    <div key={field.key}>
                      <label className="block text-[11px] font-bold text-slate-600 mb-1">{field.label}</label>
                      <select
                        value={columnOverrides[field.key] || "__NONE__"}
                        onChange={(e) =>
                          setColumnOverrides((prev) => ({ ...prev, [field.key]: e.target.value }))
                        }
                        className="w-full px-2 py-1.5 border border-slate-300 rounded bg-white text-xs text-slate-800"
                      >
                        <option value="__NONE__">-- ไม่ระบุ --</option>
                        {previewData.batch.available_headers.map((h) => (
                          <option key={h} value={h}>
                            {h}
                          </option>
                        ))}
                      </select>
                    </div>
                  ))}
                </div>
              </div>

              {/* Preview KPI Strip */}
              <div className="grid grid-cols-2 md:grid-cols-4 gap-3">
                <div className="bg-white p-3.5 rounded-lg border border-slate-300">
                  <div className="text-[11px] font-bold text-slate-500">รายการทั้งหมดในไฟล์</div>
                  <div className="text-2xl font-black text-slate-900 mt-0.5">{previewData.batch.total_rows}</div>
                </div>
                <div className="bg-rose-50 p-3.5 rounded-lg border border-rose-300">
                  <div className="text-[11px] font-bold text-rose-800">จับคู่ 100% (พร้อม Block / ดำเนินการแล้ว)</div>
                  <div className="text-2xl font-black text-rose-900 mt-0.5">{previewData.batch.matched_exact_count}</div>
                </div>
                <div className="bg-amber-50 p-3.5 rounded-lg border border-amber-300">
                  <div className="text-[11px] font-bold text-amber-800">รอยืนยันจับคู่ (ชื่อไทยไม่ตรง 100%)</div>
                  <div className="text-2xl font-black text-amber-900 mt-0.5">{previewData.batch.needs_review_count}</div>
                </div>
                <div className="bg-slate-50 p-3.5 rounded-lg border border-slate-300">
                  <div className="text-[11px] font-bold text-slate-600">ไม่พบบัญชี IT (ไม่มีสิทธิ์ระบบ)</div>
                  <div className="text-2xl font-black text-slate-700 mt-0.5">{previewData.batch.unmatched_count}</div>
                </div>
              </div>

              {/* Circuit Breaker Alert */}
              {previewData.circuit_breaker_warning && (
                <div className="p-4 rounded-lg bg-purple-50 border-2 border-purple-400 text-purple-950 space-y-2">
                  <div className="flex items-center gap-2 text-sm font-extrabold">
                    <ShieldAlert className="w-5 h-5 text-purple-700" />
                    <span>แจ้งเตือนเกราะป้องกันการปิดบัญชีหมู่ (HR Mass-Block Circuit Breaker)</span>
                  </div>
                  <p className="text-xs">{previewData.circuit_breaker_warning}</p>
                  <label className="inline-flex items-center gap-2 text-xs font-bold bg-white px-3 py-1.5 rounded border border-purple-300 cursor-pointer">
                    <input
                      type="checkbox"
                      checked={forceOverrideCb}
                      onChange={(e) => setForceOverrideCb(e.target.checked)}
                    />
                    <span>ยืนยันว่าได้ตรวจสอบไฟล์แล้ว และต้องการปลดล็อก Circuit Breaker เพื่อ Block ทั้งหมด</span>
                  </label>
                </div>
              )}

              {/* Filter & Commit Bar */}
              <div className="bg-white p-4 rounded-lg border-2 border-slate-300 shadow-sm space-y-3">
                <div className="flex flex-col md:flex-row md:items-center md:justify-between gap-3">
                  <div className="flex flex-wrap items-center gap-1.5">
                    {(
                      [
                        { id: "ALL", label: `ทั้งหมด (${previewData.records.length})` },
                        { id: "READY_AUTO_BLOCK", label: "100% Block ทันที" },
                        { id: "READY_SCHEDULE", label: "รอวันมีผล" },
                        { id: "NEEDS_REVIEW", label: "รอยืนยันจับคู่" },
                        { id: "UNMATCHED", label: "ไม่พบบัญชี IT" },
                      ] as Array<{ id: RowFilter; label: string }>
                    ).map((f) => (
                      <button
                        key={f.id}
                        onClick={() => setRowFilter(f.id)}
                        className={`px-3 py-1.5 rounded-md text-xs font-bold border transition-colors ${
                          rowFilter === f.id
                            ? "bg-slate-900 text-white border-slate-900"
                            : "bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100"
                        }`}
                      >
                        {f.label}
                      </button>
                    ))}
                  </div>

                  {previewData.batch.status !== "COMMITTED" && (
                    <button
                      onClick={handleCommitBatch}
                      disabled={committing}
                      className="px-5 py-2.5 bg-rose-600 hover:bg-rose-700 disabled:bg-slate-400 text-white text-xs font-extrabold rounded-md flex items-center justify-center gap-2 shadow-sm"
                    >
                      {committing ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Send className="w-4 h-4" />}
                      <span>
                        {committing
                          ? "กำลัง Block SSO และปิด Spoke..."
                          : "ยืนยัน Block SSO + Force Spoke + แจ้ง Telegram/Push"}
                      </span>
                    </button>
                  )}
                </div>

                {/* Records Table */}
                <div className="overflow-x-auto border border-slate-200 rounded-md">
                  <table className="w-full text-xs text-left border-collapse">
                    <thead className="bg-slate-100 text-slate-700 border-b border-slate-200">
                      <tr>
                        <th className="py-2.5 px-3 font-bold">แถว</th>
                        <th className="py-2.5 px-3 font-bold">รหัสพนักงาน</th>
                        <th className="py-2.5 px-3 font-bold">ชื่อ-สกุล (HR)</th>
                        <th className="py-2.5 px-3 font-bold">ฝ่าย</th>
                        <th className="py-2.5 px-3 font-bold">วันลาออก</th>
                        <th className="py-2.5 px-3 font-bold">บัญชี CIAM ที่จับคู่ได้</th>
                        <th className="py-2.5 px-3 font-bold">สถานะ / การดำเนินการ</th>
                        <th className="py-2.5 px-3 font-bold text-right">จัดการ</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100">
                      {filteredRecords.map((rec) => (
                        <tr key={rec.id} className="hover:bg-slate-50">
                          <td className="py-2.5 px-3 text-slate-500 font-mono">{rec.row_number}</td>
                          <td className="py-2.5 px-3 font-mono font-bold text-slate-800">{rec.employee_id_raw || "-"}</td>
                          <td className="py-2.5 px-3 font-semibold text-slate-900">{rec.full_name_th || "-"}</td>
                          <td className="py-2.5 px-3 text-slate-600">{rec.department_raw || "-"}</td>
                          <td className="py-2.5 px-3 font-mono text-slate-700">
                            {rec.resignation_date || rec.resignation_date_raw || "-"}
                          </td>
                          <td className="py-2.5 px-3">
                            {rec.matched_username ? (
                              <div>
                                <span className="font-mono font-bold text-blue-700">{rec.matched_username}</span>
                                <span className="ml-1.5 text-[10px] px-1.5 py-0.5 rounded bg-emerald-100 text-emerald-800 font-bold">
                                  {rec.match_confidence}% ({rec.match_method})
                                </span>
                                <div className="text-[11px] text-slate-500">
                                  {rec.matched_full_name} {rec.matched_is_active_in_ad ? "• AD: Active" : "• AD: Disabled"}
                                </div>
                              </div>
                            ) : rec.suggested_candidates.length > 0 ? (
                              <div className="space-y-1">
                                <div className="text-[11px] font-bold text-orange-800">ผู้ต้องสงสัยที่ใกล้เคียง:</div>
                                {rec.suggested_candidates.map((cand) => (
                                  <button
                                    key={cand.identity_id}
                                    onClick={() => handleLinkRecord(rec.id, cand.identity_id)}
                                    disabled={linkingBusy}
                                    className="mr-1 mb-1 px-2 py-0.5 rounded bg-orange-50 hover:bg-orange-100 border border-orange-300 text-[11px] text-orange-950 font-semibold"
                                  >
                                    ผูก {cand.username} ({cand.score}%)
                                  </button>
                                ))}
                              </div>
                            ) : (
                              <span className="text-slate-400">ไม่พบบัญชีที่ตรงกัน</span>
                            )}
                          </td>
                          <td className="py-2.5 px-3">
                            {renderStatusBadge(rec)}
                            {rec.enforcement_status === "AUTO_BLOCKED" && (
                              <div className="text-[10px] text-slate-600 mt-1">
                                ปิด Spoke {rec.spokes_disabled_count} • คิว Mode C {rec.spokes_queued_count}
                                {rec.spokes_failed_count > 0 ? ` • ล้มเหลว ${rec.spokes_failed_count}` : ""}
                              </div>
                            )}
                          </td>
                          <td className="py-2.5 px-3 text-right space-x-1">
                            {!["AUTO_BLOCKED", "DISMISSED"].includes(rec.enforcement_status) && (
                              <>
                                <button
                                  onClick={() => {
                                    setLinkingRecordId(linkingRecordId === rec.id ? null : rec.id);
                                    setLinkSearch(rec.department_raw || "");
                                  }}
                                  className="px-2 py-1 rounded bg-blue-50 hover:bg-blue-100 text-blue-800 border border-blue-200 text-[11px] font-bold inline-flex items-center gap-1"
                                >
                                  <Link2 className="w-3 h-3" />
                                  <span>เลือกผูกบัญชี</span>
                                </button>
                                {rec.match_confidence < 100 && (
                                  <button
                                    onClick={() => handleDismissRecord(rec.id)}
                                    className="px-2 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-600 text-[11px] font-bold"
                                  >
                                    ข้าม
                                  </button>
                                )}
                              </>
                            )}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {/* Inline Manual Linker Box */}
                {linkingRecordId && (
                  <div className="p-4 rounded-lg bg-blue-50 border-2 border-blue-300 space-y-3">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-blue-950">
                        จับคู่แถว #{previewData.records.find((r) => r.id === linkingRecordId)?.row_number} (
                        {previewData.records.find((r) => r.id === linkingRecordId)?.full_name_th}) กับบัญชีใน CIAM
                      </span>
                      <button
                        onClick={() => setLinkingRecordId(null)}
                        className="text-xs font-bold text-slate-600 hover:text-slate-900"
                      >
                        ปิด
                      </button>
                    </div>
                    <div className="grid grid-cols-1 md:grid-cols-3 gap-2">
                      <input
                        type="text"
                        value={linkSearch}
                        onChange={(e) => setLinkSearch(e.target.value)}
                        placeholder="ค้นหา username, ชื่ออังกฤษ, รหัส..."
                        className="px-3 py-1.5 rounded border border-blue-300 bg-white text-xs"
                      />
                      <select
                        value={linkSelectedIdentityId}
                        onChange={(e) => setLinkSelectedIdentityId(e.target.value)}
                        className="px-3 py-1.5 rounded border border-blue-300 bg-white text-xs"
                      >
                        <option value="">-- เลือกบัญชี AD / CIAM --</option>
                        {manualCandidates.map((u) => (
                          <option key={u.id} value={u.id}>
                            {u.username} — {u.full_name} ({u.department || "-"})
                          </option>
                        ))}
                      </select>
                      <button
                        disabled={!linkSelectedIdentityId || linkingBusy}
                        onClick={() => handleLinkRecord(linkingRecordId, Number(linkSelectedIdentityId))}
                        className="px-4 py-1.5 rounded bg-blue-700 hover:bg-blue-800 disabled:bg-slate-400 text-white text-xs font-bold"
                      >
                        {linkingBusy ? "กำลังดำเนินการ..." : "ผูกบัญชีถาวร & Block ทันที"}
                      </button>
                    </div>
                  </div>
                )}

                {commitResult && !commitResult.circuit_breaker_blocked && (
                  <div className="p-3 rounded bg-slate-50 border border-slate-200 text-xs text-slate-700 flex flex-wrap gap-4">
                    <span>
                      Telegram:{" "}
                      <strong>
                        {commitResult.notifications_sent?.telegram?.skipped
                          ? "ข้าม (ยังไม่ตั้งค่า Bot)"
                          : `ส่งแล้ว ${commitResult.notifications_sent?.telegram?.sent || 0} แชท`}
                      </strong>
                    </span>
                    <span>
                      Web Push:{" "}
                      <strong>ส่งแล้ว {commitResult.notifications_sent?.web_push?.sent_count || 0} อุปกรณ์</strong>
                    </span>
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      )}

      {/* SUBTAB 2: WATCHLIST */}
      {subTab === "watchlist" && (
        <div className="bg-white p-5 rounded-lg border-2 border-slate-300 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <div>
              <h2 className="text-base font-bold text-slate-900">รายการพนักงานที่ถูก Flag ลาออกจากระบบ HR</h2>
              <p className="text-xs text-slate-600">
                แสดงผู้ที่ถูก Block SSO แล้ว, ผู้ที่รอถึงวันลาออก, และรายการ HR-Ghost ที่ Active Directory ยังไม่ถูกปิด
              </p>
            </div>
            <button
              onClick={loadWatchList}
              disabled={watchLoading}
              className="px-3 py-1.5 bg-slate-100 hover:bg-slate-200 rounded border border-slate-300 text-xs font-bold flex items-center gap-1.5"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${watchLoading ? "animate-spin" : ""}`} />
              <span>รีเฟรช</span>
            </button>
          </div>

          <div className="overflow-x-auto border border-slate-200 rounded-md">
            <table className="w-full text-xs text-left border-collapse">
              <thead className="bg-slate-100 text-slate-700 border-b border-slate-200">
                <tr>
                  <th className="py-2.5 px-3 font-bold">Username</th>
                  <th className="py-2.5 px-3 font-bold">ชื่อ-สกุล (ไทย / อังกฤษ)</th>
                  <th className="py-2.5 px-3 font-bold">ฝ่าย</th>
                  <th className="py-2.5 px-3 font-bold">วันลาออก</th>
                  <th className="py-2.5 px-3 font-bold">สถานะ HR / SSO</th>
                  <th className="py-2.5 px-3 font-bold">AD & Spoke คงค้าง</th>
                  <th className="py-2.5 px-3 font-bold text-right">จัดการ</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {watchList.length === 0 ? (
                  <tr>
                    <td colSpan={7} className="py-8 text-center text-slate-500">
                      ยังไม่มีรายการพนักงานลาออกใน Watchlist
                    </td>
                  </tr>
                ) : (
                  watchList.map((w) => (
                    <tr key={w.identity_id} className={w.is_hr_ghost ? "bg-rose-50/40" : ""}>
                      <td className="py-2.5 px-3 font-mono font-bold text-slate-900">{w.username}</td>
                      <td className="py-2.5 px-3">
                        <div className="font-bold text-slate-900">{w.full_name_th || "-"}</div>
                        <div className="text-[11px] text-slate-500">{w.full_name}</div>
                      </td>
                      <td className="py-2.5 px-3 text-slate-700">{w.department || "-"}</td>
                      <td className="py-2.5 px-3 font-mono">{w.resignation_date || "-"}</td>
                      <td className="py-2.5 px-3">
                        {w.hr_status === "RESIGNED" ? (
                          <span className="px-2 py-0.5 rounded-full bg-rose-100 text-rose-900 border border-rose-300 font-bold text-[11px]">
                            🔒 SSO Blocked
                          </span>
                        ) : (
                          <span className="px-2 py-0.5 rounded-full bg-amber-100 text-amber-900 border border-amber-300 font-bold text-[11px]">
                            ⏳ รอวันลาออก
                          </span>
                        )}
                      </td>
                      <td className="py-2.5 px-3">
                        {w.is_hr_ghost ? (
                          <div className="space-y-0.5">
                            {w.is_active_in_ad && (
                              <span className="inline-block px-2 py-0.5 rounded bg-amber-200 text-amber-950 font-bold text-[10px]">
                                ⚠️ AD ยัง Active (HR-Ghost)
                              </span>
                            )}
                            {w.active_spokes_count > 0 && (
                              <div className="text-[11px] text-rose-700 font-semibold">
                                ค้างใน Spoke: {w.active_spokes.join(", ")}
                              </div>
                            )}
                          </div>
                        ) : (
                          <span className="text-emerald-700 font-semibold">ปิดครบแล้ว</span>
                        )}
                      </td>
                      <td className="py-2.5 px-3 text-right space-x-1.5">
                        {(w.hr_status === "RESIGNED_PENDING" || w.active_spokes_count > 0) && (
                          <button
                            onClick={() => handleEnforceIdentity(w)}
                            className="px-2.5 py-1 rounded bg-rose-600 hover:bg-rose-700 text-white text-[11px] font-bold"
                          >
                            Block ทันที
                          </button>
                        )}
                        <button
                          onClick={() => handleClearBlock(w)}
                          className="px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 text-slate-700 border border-slate-300 text-[11px] font-bold inline-flex items-center gap-1"
                        >
                          <Unlock className="w-3 h-3" />
                          <span>ปลดสถานะ</span>
                        </button>
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>
          </div>
        </div>
      )}

      {/* SUBTAB 3: MASTER SEED */}
      {subTab === "seed" && (
        <div className="bg-white p-5 rounded-lg border-2 border-slate-300 shadow-sm space-y-4">
          <div>
            <h2 className="text-base font-bold text-slate-900">นำเข้าฐานข้อมูลชื่อไทย & รหัสพนักงาน (Master Seed)</h2>
            <p className="text-xs text-slate-600 mt-0.5">
              ใช้ไฟล์รายชื่อพนักงานปัจจุบันจาก Humansoft เพื่อเติมข้อมูล <strong>รหัสพนักงาน</strong> และ{" "}
              <strong>ชื่อ-นามสกุลภาษาไทย</strong> เข้าสู่ CIAM <strong>(ไม่มีการระงับสิทธิ์ใดๆ)</strong>{" "}
              เพื่อให้ไฟล์ลาออกรอบถัดไปจับคู่ได้ 100% ทันที
            </p>
          </div>
          <div className="flex flex-col sm:flex-row items-stretch sm:items-center gap-3">
            <input
              type="file"
              accept=".xlsx,.xlsm,.csv"
              onChange={(e) => setSeedFile(e.target.files?.[0] || null)}
              className="flex-1 text-xs text-slate-700 file:mr-3 file:py-2 file:px-4 file:rounded-md file:border-0 file:text-xs file:font-bold file:bg-emerald-50 file:text-emerald-700 hover:file:bg-emerald-100 border border-slate-300 rounded-md p-1.5 bg-slate-50"
            />
            <button
              onClick={handleUploadMasterSeed}
              disabled={seedLoading || !seedFile}
              className="px-5 py-2.5 bg-emerald-600 hover:bg-emerald-700 disabled:bg-slate-400 text-white text-xs font-bold rounded-md flex items-center justify-center gap-2"
            >
              {seedLoading ? <RefreshCw className="w-4 h-4 animate-spin" /> : <Database className="w-4 h-4" />}
              <span>{seedLoading ? "กำลังอัปเดต..." : "นำเข้าชื่อไทย & รหัสพนักงาน"}</span>
            </button>
          </div>

          {seedResult && (
            <div className="p-4 rounded-lg bg-emerald-50 border border-emerald-300 text-xs text-emerald-950 space-y-2">
              <div className="font-bold">
                นำเข้าสำเร็จ: ทั้งหมด {seedResult.total_rows} แถว | จับคู่พบ {seedResult.matched_count} | อัปเดตใหม่{" "}
                {seedResult.updated_count} | ไม่พบบัญชี IT {seedResult.unmatched_count}
              </div>
              {seedResult.sample_updated.length > 0 && (
                <div className="grid grid-cols-1 md:grid-cols-3 gap-2 pt-1">
                  {seedResult.sample_updated.map((s) => (
                    <div key={s.username} className="bg-white px-2.5 py-1.5 rounded border border-emerald-200">
                      <span className="font-mono font-bold text-blue-700">{s.username}</span> •{" "}
                      <span>{s.employee_id || "-"}</span> • <span>{s.full_name_th || "-"}</span>
                    </div>
                  ))}
                </div>
              )}
            </div>
          )}
        </div>
      )}

      {/* SUBTAB 4: HISTORY & CONFIG */}
      {subTab === "history" && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 bg-white p-5 rounded-lg border-2 border-slate-300 shadow-sm space-y-3">
            <h3 className="text-sm font-bold text-slate-900">ประวัติการนำเข้าไฟล์ HR ล่าสุด</h3>
            <div className="overflow-x-auto border border-slate-200 rounded-md">
              <table className="w-full text-xs text-left border-collapse">
                <thead className="bg-slate-100 text-slate-700 border-b border-slate-200">
                  <tr>
                    <th className="py-2 px-3 font-bold">Batch</th>
                    <th className="py-2 px-3 font-bold">ไฟล์</th>
                    <th className="py-2 px-3 font-bold">ผู้อัปโหลด</th>
                    <th className="py-2 px-3 font-bold">รวม / Blocked / คิว</th>
                    <th className="py-2 px-3 font-bold">สถานะ</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {batches.map((b) => (
                    <tr key={b.id}>
                      <td className="py-2 px-3 font-mono font-bold text-slate-800">{b.batch_code}</td>
                      <td className="py-2 px-3 text-slate-700">{b.filename}</td>
                      <td className="py-2 px-3 text-slate-600">{b.uploaded_by}</td>
                      <td className="py-2 px-3 font-mono">
                        {b.total_rows} / {b.auto_blocked_count} / {b.scheduled_count}
                      </td>
                      <td className="py-2 px-3">
                        <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-300 font-bold text-[10px]">
                          {b.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                  {batches.length === 0 && (
                    <tr>
                      <td colSpan={5} className="py-6 text-center text-slate-500">
                        ยังไม่มีประวัติการนำเข้าไฟล์
                      </td>
                    </tr>
                  )}
                </tbody>
              </table>
            </div>
          </div>

          {hrConfig && (
            <div className="bg-white p-5 rounded-lg border-2 border-slate-300 shadow-sm space-y-3">
              <h3 className="text-sm font-bold text-slate-900">ตั้งค่า HR Watchtower & Guardrail</h3>
              <div className="space-y-3 text-xs">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">เวลาตัดรอบวันลาออก (Asia/Bangkok)</label>
                  <input
                    type="text"
                    value={hrConfig.scheduled_cutoff_time}
                    onChange={(e) => setHrConfig({ ...hrConfig, scheduled_cutoff_time: e.target.value })}
                    className="w-full px-3 py-1.5 border border-slate-300 rounded font-mono"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">Circuit Breaker ขั้นต่ำ (จำนวนคน)</label>
                  <input
                    type="number"
                    min={2}
                    value={hrConfig.circuit_breaker_min_count}
                    onChange={(e) =>
                      setHrConfig({ ...hrConfig, circuit_breaker_min_count: Number(e.target.value) || 10 })
                    }
                    className="w-full px-3 py-1.5 border border-slate-300 rounded font-mono"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">Circuit Breaker สัดส่วนสูงสุด (0.01 - 1.00)</label>
                  <input
                    type="number"
                    step="0.01"
                    min={0.01}
                    max={1}
                    value={hrConfig.circuit_breaker_max_ratio}
                    onChange={(e) =>
                      setHrConfig({ ...hrConfig, circuit_breaker_max_ratio: Number(e.target.value) || 0.1 })
                    }
                    className="w-full px-3 py-1.5 border border-slate-300 rounded font-mono"
                  />
                </div>
                <label className="flex items-center gap-2 font-semibold text-slate-700">
                  <input
                    type="checkbox"
                    checked={hrConfig.notify_telegram}
                    onChange={(e) => setHrConfig({ ...hrConfig, notify_telegram: e.target.checked })}
                  />
                  <span>แจ้งเตือน Telegram เมื่อ Block พนักงานลาออก</span>
                </label>
                <label className="flex items-center gap-2 font-semibold text-slate-700">
                  <input
                    type="checkbox"
                    checked={hrConfig.notify_web_push}
                    onChange={(e) => setHrConfig({ ...hrConfig, notify_web_push: e.target.checked })}
                  />
                  <span>แจ้งเตือน Web Push / Inbox เมื่อ Block พนักงานลาออก</span>
                </label>
                <button
                  onClick={handleSaveConfig}
                  disabled={savingConfig}
                  className="w-full py-2 rounded bg-slate-900 hover:bg-slate-800 text-white font-bold"
                >
                  {savingConfig ? "กำลังบันทึก..." : "บันทึกการตั้งค่า"}
                </button>
              </div>
            </div>
          )}
        </div>
      )}
    </div>
  );
}
