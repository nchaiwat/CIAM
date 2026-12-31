"use client";

import React, { Suspense, useCallback, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  ClipboardList,
  RefreshCw,
  Copy,
  Check,
  Download,
  FileSpreadsheet,
  Search,
  UserPlus,
  UserX,
  UserCheck,
  ShieldAlert,
  FolderLock,
  AlertTriangle,
  ChevronDown,
  ChevronRight,
  Users,
  Clock,
  ArrowRight,
  ExternalLink,
  X,
} from "lucide-react";
import {
  ciamApi,
  AccountChangeCategory,
  AccountChangeEventItem,
  AccountChangeGroupItem,
  AccountChangeRange,
  AccountChangeReportResponse,
} from "@/lib/api";

const RANGE_OPTIONS: Array<{ key: AccountChangeRange; label: string }> = [
  { key: "since_yesterday", label: "เมื่อวาน → ตอนนี้" },
  { key: "last_24h", label: "24 ชม. ล่าสุด" },
  { key: "today", label: "วันนี้เท่านั้น" },
  { key: "yesterday_only", label: "เฉพาะเมื่อวาน" },
  { key: "last_7d", label: "7 วันล่าสุด" },
];

const SOURCE_OPTIONS = [
  { value: "ALL", label: "ทุกแหล่งที่มา" },
  { value: "ADMIN", label: "Admin ดำเนินการ" },
  { value: "AUTO_SYNC", label: "Auto Sync / Agent" },
  { value: "HR_AUTO", label: "HR Auto-Block" },
  { value: "FILE_SHARE_AGENT", label: "File Share Agent" },
];

const VALID_RANGES = new Set<string>(RANGE_OPTIONS.map((r) => r.key));
const VALID_CATEGORIES = new Set<string>([
  "ALL",
  "CREATED",
  "DISABLED",
  "ENABLED",
  "GOVERNANCE",
  "FILE_SHARE",
]);

const CATEGORY_STYLE: Record<string, { label: string; cls: string; dotCls: string }> = {
  CREATED: {
    label: "สร้างบัญชีใหม่",
    cls: "bg-emerald-100 text-emerald-800 border-emerald-200",
    dotCls: "bg-emerald-500",
  },
  DISABLED: {
    label: "ปิดใช้งาน / ลาออก",
    cls: "bg-rose-100 text-rose-800 border-rose-200",
    dotCls: "bg-rose-500",
  },
  ENABLED: {
    label: "เปิดใช้งานคืน",
    cls: "bg-sky-100 text-sky-800 border-sky-200",
    dotCls: "bg-sky-500",
  },
  GOVERNANCE: {
    label: "ควบคุมสิทธิ์ / Role",
    cls: "bg-amber-100 text-amber-800 border-amber-200",
    dotCls: "bg-amber-500",
  },
  FILE_SHARE: {
    label: "สิทธิ์ File Share",
    cls: "bg-indigo-100 text-indigo-800 border-indigo-200",
    dotCls: "bg-indigo-500",
  },
};

const DAY_GROUP_LABEL: Record<string, string> = {
  TODAY: "วันนี้",
  YESTERDAY: "เมื่อวาน",
  EARLIER: "ก่อนหน้า",
};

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

function DailyReportContent() {
  const searchParams = useSearchParams();

  const initialRangeRaw = searchParams.get("range") || "since_yesterday";
  const initialRange: AccountChangeRange = VALID_RANGES.has(initialRangeRaw)
    ? (initialRangeRaw as AccountChangeRange)
    : "since_yesterday";

  const initialCatRaw = (searchParams.get("category") || "ALL").toUpperCase();
  const initialCat: AccountChangeCategory = VALID_CATEGORIES.has(initialCatRaw)
    ? (initialCatRaw as AccountChangeCategory)
    : "ALL";

  const [range, setRange] = useState<AccountChangeRange>(initialRange);
  const [category, setCategory] = useState<AccountChangeCategory>(initialCat);
  const [appCode, setAppCode] = useState<string>("ALL");
  const [source, setSource] = useState<string>("ALL");
  const [searchInput, setSearchInput] = useState<string>("");
  const [debouncedQ, setDebouncedQ] = useState<string>("");
  const [viewMode, setViewMode] = useState<"GROUPED" | "TIMELINE">("GROUPED");

  const [report, setReport] = useState<AccountChangeReportResponse | null>(null);
  const [loading, setLoading] = useState<boolean>(true);
  const [refreshing, setRefreshing] = useState<boolean>(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState<boolean>(false);
  const [exporting, setExporting] = useState<"xlsx" | "csv" | null>(null);
  const [expandedKeys, setExpandedKeys] = useState<Set<string>>(new Set());

  useEffect(() => {
    const timer = setTimeout(() => {
      setDebouncedQ(searchInput.trim());
    }, 280);
    return () => clearTimeout(timer);
  }, [searchInput]);

  const loadReport = useCallback(
    async (isManual = false) => {
      try {
        if (isManual) setRefreshing(true);
        else setLoading(true);
        setError(null);
        const res = await ciamApi.getAccountChangeReport({
          range,
          category,
          app_code: appCode !== "ALL" ? appCode : undefined,
          source,
          q: debouncedQ || undefined,
          include_file_share: true,
        });
        setReport(res);
      } catch (err: any) {
        setError(err?.message || "ไม่สามารถโหลดรายงานความเคลื่อนไหวบัญชีได้");
      } finally {
        setLoading(false);
        setRefreshing(false);
      }
    },
    [range, category, appCode, source, debouncedQ]
  );

  useEffect(() => {
    loadReport(false);
  }, [loadReport]);

  const toggleExpand = (key: string) => {
    setExpandedKeys((prev) => {
      const next = new Set(prev);
      if (next.has(key)) next.delete(key);
      else next.add(key);
      return next;
    });
  };

  const toggleCategory = (cat: Exclude<AccountChangeCategory, "ALL">) => {
    setCategory((prev) => (prev === cat ? "ALL" : cat));
  };

  const resetFilters = () => {
    setCategory("ALL");
    setAppCode("ALL");
    setSource("ALL");
    setSearchInput("");
    setDebouncedQ("");
  };

  const handleCopySummary = async () => {
    if (!report?.text_summary) return;
    try {
      await navigator.clipboard.writeText(report.text_summary);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {}
  };

  const handleExport = async (format: "xlsx" | "csv") => {
    try {
      setExporting(format);
      const { blob, filename } = await ciamApi.exportAccountChangeReport(format, {
        range,
        category,
        app_code: appCode !== "ALL" ? appCode : undefined,
        source,
        q: debouncedQ || undefined,
        include_file_share: true,
      });
      triggerBlobDownload(blob, filename);
    } catch (err: any) {
      setError(err?.message || `ส่งออกไฟล์ ${format.toUpperCase()} ไม่สำเร็จ`);
    } finally {
      setExporting(null);
    }
  };

  const timelineByDay = useMemo(() => {
    const sections: Array<{ dayKey: string; label: string; items: AccountChangeEventItem[] }> = [];
    const buckets: Record<string, AccountChangeEventItem[]> = {
      TODAY: [],
      YESTERDAY: [],
      EARLIER: [],
    };
    for (const ev of report?.timeline || []) {
      const dk = buckets[ev.day_group] ? ev.day_group : "EARLIER";
      buckets[dk].push(ev);
    }
    for (const dk of ["TODAY", "YESTERDAY", "EARLIER"]) {
      if (buckets[dk].length > 0) {
        sections.push({ dayKey: dk, label: DAY_GROUP_LABEL[dk] || dk, items: buckets[dk] });
      }
    }
    return sections;
  }, [report?.timeline]);

  const s = report?.summary;
  const ar = report?.action_required;
  const groups: AccountChangeGroupItem[] = report?.grouped_by_account || [];
  const hasActiveFilter =
    category !== "ALL" || appCode !== "ALL" || source !== "ALL" || debouncedQ !== "";

  const hasActionWarning = Boolean(
    ar &&
      (ar.ghost_accounts_count > 0 ||
        (ar.humansoft_enabled && (ar.humansoft_pending_disable_count > 0 || ar.humansoft_new_hire_count > 0)) ||
        ar.file_share_stale_risk_count > 0 ||
        ar.failed_changes_count > 0)
  );

  const kpiCards: Array<{
    key: Exclude<AccountChangeCategory, "ALL">;
    label: string;
    value: string | number;
    sub: string;
    icon: React.ComponentType<{ className?: string }>;
    baseCls: string;
    activeCls: string;
    valCls: string;
  }> = [
    {
      key: "CREATED",
      label: "สร้างบัญชีใหม่",
      value: s ? `+${s.created_count}` : "-",
      sub: "AD / Spoke Account",
      icon: UserPlus,
      baseCls: "bg-white border-emerald-200 hover:border-emerald-400",
      activeCls: "bg-emerald-50 border-emerald-500 ring-2 ring-emerald-200",
      valCls: "text-emerald-700",
    },
    {
      key: "DISABLED",
      label: "ปิดใช้งาน / ลาออก",
      value: s ? s.disabled_count : "-",
      sub: "Offboard / HR Block",
      icon: UserX,
      baseCls: "bg-white border-rose-200 hover:border-rose-400",
      activeCls: "bg-rose-50 border-rose-500 ring-2 ring-rose-200",
      valCls: "text-rose-700",
    },
    {
      key: "ENABLED",
      label: "เปิดใช้งานคืน",
      value: s ? s.enabled_count : "-",
      sub: "Re-activate",
      icon: UserCheck,
      baseCls: "bg-white border-sky-200 hover:border-sky-400",
      activeCls: "bg-sky-50 border-sky-500 ring-2 ring-sky-200",
      valCls: "text-sky-700",
    },
    {
      key: "GOVERNANCE",
      label: "ควบคุมสิทธิ์ / Role",
      value: s ? s.governance_count : "-",
      sub: "Link / Lock / Role",
      icon: ShieldAlert,
      baseCls: "bg-white border-amber-200 hover:border-amber-400",
      activeCls: "bg-amber-50 border-amber-500 ring-2 ring-amber-200",
      valCls: "text-amber-700",
    },
    {
      key: "FILE_SHARE",
      label: "สิทธิ์ File Share (\\\\wa-files)",
      value: s ? s.file_share_count : "-",
      sub: s
        ? `+${s.file_share_granted_count} เพิ่ม / -${s.file_share_revoked_count} ถอดถอน / ~${s.file_share_changed_count} เปลี่ยนระดับ`
        : "2-Level ACL Monitor",
      icon: FolderLock,
      baseCls: "bg-white border-indigo-200 hover:border-indigo-400",
      activeCls: "bg-indigo-50 border-indigo-500 ring-2 ring-indigo-200",
      valCls: "text-indigo-700",
    },
  ];

  return (
    <div className="space-y-4">
      {/* Header & Top Action Controls */}
      <div className="flex flex-col xl:flex-row xl:items-center xl:justify-between gap-3 pb-3 border-b border-slate-200">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h1 className="text-lg sm:text-xl font-extrabold tracking-tight text-slate-900 flex items-center gap-2">
              <ClipboardList className="w-5 h-5 text-blue-600 shrink-0" />
              <span>รายงานความเคลื่อนไหวบัญชีประจำวัน</span>
            </h1>
            {report?.window && (
              <span className="px-2.5 py-0.5 text-[11px] font-mono font-bold bg-blue-50 text-blue-800 border border-blue-200 rounded-full">
                {report.window.from_bkk} – {report.window.to_bkk} (เวลาไทย)
              </span>
            )}
          </div>
          <p className="text-[11px] text-slate-500 font-medium mt-0.5">
            สรุปทุกการสร้าง ปิดใช้งาน เปลี่ยนสิทธิ์บัญชี (AD + Spoke Apps) และสิทธิ์โฟลเดอร์ File Share (\\wa-files) แบบรวมศูนย์
          </p>
        </div>

        <div className="flex items-center gap-2 flex-wrap">
          <button
            type="button"
            onClick={handleCopySummary}
            disabled={!report?.text_summary}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-slate-300 text-slate-700 text-xs font-bold hover:bg-slate-50 disabled:opacity-50 transition-colors cursor-pointer shadow-2xs"
          >
            {copied ? (
              <>
                <Check className="w-3.5 h-3.5 text-emerald-600" />
                <span className="text-emerald-700">คัดลอกสรุปแล้ว</span>
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5 text-slate-500" />
                <span>คัดลอกสรุป (แชท)</span>
              </>
            )}
          </button>

          <button
            type="button"
            onClick={() => handleExport("xlsx")}
            disabled={exporting !== null}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-emerald-700 text-white text-xs font-bold hover:bg-emerald-800 disabled:opacity-50 transition-colors cursor-pointer shadow-2xs"
          >
            <FileSpreadsheet className="w-3.5 h-3.5" />
            <span>{exporting === "xlsx" ? "กำลังส่งออก..." : "Excel (.xlsx)"}</span>
          </button>

          <button
            type="button"
            onClick={() => handleExport("csv")}
            disabled={exporting !== null}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-slate-300 text-slate-700 text-xs font-bold hover:bg-slate-50 disabled:opacity-50 transition-colors cursor-pointer shadow-2xs"
          >
            <Download className="w-3.5 h-3.5 text-slate-500" />
            <span>{exporting === "csv" ? "กำลังส่งออก..." : "CSV"}</span>
          </button>

          <button
            type="button"
            onClick={() => loadReport(true)}
            disabled={refreshing}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-white border border-slate-300 text-slate-700 text-xs font-bold hover:bg-slate-50 disabled:opacity-50 transition-colors cursor-pointer shadow-2xs"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${refreshing ? "animate-spin text-blue-600" : "text-slate-600"}`} />
            <span>{refreshing ? "กำลังรีเฟรช..." : "รีเฟรช"}</span>
          </button>
        </div>
      </div>

      {/* Quick Range Selector */}
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-1.5 bg-slate-200/70 p-1 rounded-lg border border-slate-300">
          {RANGE_OPTIONS.map((opt) => (
            <button
              key={opt.key}
              type="button"
              onClick={() => setRange(opt.key)}
              className={`px-3 py-1 rounded-md text-xs font-bold transition-all cursor-pointer ${
                range === opt.key
                  ? "bg-[#0b1329] text-white shadow-2xs"
                  : "text-slate-700 hover:bg-white/70"
              }`}
            >
              {opt.label}
            </button>
          ))}
        </div>

        {s && (
          <div className="text-xs text-slate-600 font-semibold">
            รวมทั้งหมด{" "}
            <span className="font-mono font-black text-slate-900">{s.total_changes}</span> รายการ •
            กระทบ{" "}
            <span className="font-mono font-black text-blue-700">{s.affected_accounts_count}</span> บัญชี
          </div>
        )}
      </div>

      {error && (
        <div className="px-3.5 py-2.5 rounded-lg bg-rose-50 border border-rose-300 text-rose-800 text-xs font-semibold flex items-center justify-between gap-2">
          <span>{error}</span>
          <button type="button" onClick={() => setError(null)} className="cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* 5 Clickable KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-5 gap-2.5">
        {kpiCards.map((card) => {
          const Icon = card.icon;
          const isActive = category === card.key;
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => toggleCategory(card.key)}
              className={`text-left px-3.5 py-3 rounded-lg border shadow-2xs transition-all cursor-pointer flex items-center justify-between gap-2 ${
                isActive ? card.activeCls : card.baseCls
              }`}
            >
              <div className="min-w-0">
                <span className="text-[11px] font-bold text-slate-600 block truncate">
                  {card.label}
                </span>
                <div className={`text-2xl font-black font-mono mt-0.5 leading-none ${card.valCls}`}>
                  {loading && !report ? "..." : card.value}
                </div>
                <span className="text-[10px] text-slate-500 font-medium block mt-1 truncate">
                  {card.sub}
                </span>
              </div>
              <div className="w-9 h-9 rounded-lg bg-slate-50 border border-slate-200 flex items-center justify-center shrink-0">
                <Icon className={`w-4 h-4 ${card.valCls}`} />
              </div>
            </button>
          );
        })}
      </div>

      {/* Action Required Banner (Strictly No Spoke On/Off health status) */}
      {hasActionWarning && ar && (
        <div className="p-3 rounded-lg bg-amber-50 border border-amber-300 flex flex-wrap items-center gap-2 text-xs">
          <span className="font-extrabold text-amber-950 flex items-center gap-1.5 mr-1">
            <AlertTriangle className="w-4 h-4 text-amber-600" />
            <span>รายการที่ต้องติดตามเพิ่มเติม:</span>
          </span>

          {ar.ghost_accounts_count > 0 && (
            <Link
              href="/directory?ghostOnly=true"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-amber-300 text-amber-900 font-bold hover:bg-amber-100 transition-colors"
            >
              <span>
                บัญชีผีค้าง {ar.ghost_accounts_count} ราย (AD {ar.ad_ghost_count} / HR {ar.hr_ghost_count})
              </span>
              <ArrowRight className="w-3 h-3" />
            </Link>
          )}

          {ar.humansoft_enabled && ar.humansoft_pending_disable_count > 0 && (
            <Link
              href="/offboarding?tab=hr"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-rose-300 text-rose-800 font-bold hover:bg-rose-50 transition-colors"
            >
              <span>HumanSoft รอปิดสิทธิ์ {ar.humansoft_pending_disable_count} ราย</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
          )}

          {ar.humansoft_enabled && ar.humansoft_new_hire_count > 0 && (
            <Link
              href="/offboarding?tab=hr"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-sky-300 text-sky-800 font-bold hover:bg-sky-50 transition-colors"
            >
              <span>พนักงานใหม่ (HumanSoft) {ar.humansoft_new_hire_count} ราย</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
          )}

          {ar.file_share_stale_risk_count > 0 && (
            <Link
              href="/file-shares"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-indigo-300 text-indigo-800 font-bold hover:bg-indigo-50 transition-colors"
            >
              <span>สิทธิ์ File Share ค้างเสี่ยง {ar.file_share_stale_risk_count} รายการ</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
          )}

          {ar.failed_changes_count > 0 && (
            <Link
              href="/audit-logs"
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-rose-300 text-rose-800 font-bold hover:bg-rose-50 transition-colors"
            >
              <span>ทำรายการล้มเหลว {ar.failed_changes_count} รายการ</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
          )}
        </div>
      )}

      {/* Per-System Impact Pills */}
      {report && report.by_system.length > 0 && (
        <div className="bg-white p-3 rounded-lg border border-slate-200 shadow-2xs space-y-2">
          <div className="text-[11px] font-bold text-slate-600">
            แยกตามระบบที่เกิดการเปลี่ยนแปลง:
          </div>
          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => setAppCode("ALL")}
              className={`px-2.5 py-1 rounded-full border text-[11px] font-bold transition-all cursor-pointer ${
                appCode === "ALL"
                  ? "bg-slate-900 text-white border-slate-900"
                  : "bg-slate-50 text-slate-700 border-slate-300 hover:bg-slate-100"
              }`}
            >
              ทั้งหมด ({report.summary.total_changes})
            </button>
            {report.by_system.map((sys) => {
              const active = appCode === sys.system_code;
              return (
                <button
                  key={sys.system_code}
                  type="button"
                  onClick={() => setAppCode(active ? "ALL" : sys.system_code)}
                  className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full border text-[11px] font-bold transition-all cursor-pointer ${
                    active
                      ? "bg-blue-700 text-white border-blue-700 shadow-2xs"
                      : "bg-white text-slate-800 border-slate-300 hover:border-blue-400 hover:bg-blue-50/50"
                  }`}
                  title={sys.system_name}
                >
                  <span>{sys.system_code === "FILE_SHARE" ? "📂 File Share" : sys.system_code}</span>
                  <span className="font-mono text-[10px] opacity-90">
                    {sys.added > 0 ? `+${sys.added}` : ""}
                    {sys.added > 0 && sys.removed > 0 ? "/" : ""}
                    {sys.removed > 0 ? `-${sys.removed}` : ""}
                    {sys.added === 0 && sys.removed === 0 ? sys.total : ""}
                  </span>
                </button>
              );
            })}
          </div>
        </div>
      )}

      {/* Search, Source Filter & View Switcher */}
      <div className="bg-white p-3 rounded-lg border border-slate-200 shadow-2xs flex flex-col lg:flex-row lg:items-center lg:justify-between gap-2.5">
        <div className="flex flex-col sm:flex-row sm:items-center gap-2 flex-1">
          <div className="relative flex-1 max-w-md">
            <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              value={searchInput}
              onChange={(e) => setSearchInput(e.target.value)}
              placeholder="ค้นหาชื่อ, username, แผนก, โฟลเดอร์, เหตุผล..."
              className="w-full pl-8 pr-8 py-1.5 rounded-md border border-slate-300 text-xs focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-500"
            />
            {searchInput && (
              <button
                type="button"
                onClick={() => {
                  setSearchInput("");
                  setDebouncedQ("");
                }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          <select
            value={source}
            onChange={(e) => setSource(e.target.value)}
            className="px-2.5 py-1.5 rounded-md border border-slate-300 text-xs font-semibold text-slate-700 bg-white focus:outline-none focus:ring-2 focus:ring-blue-500/30"
          >
            {SOURCE_OPTIONS.map((opt) => (
              <option key={opt.value} value={opt.value}>
                {opt.label}
              </option>
            ))}
          </select>

          {hasActiveFilter && (
            <button
              type="button"
              onClick={resetFilters}
              className="px-2.5 py-1.5 rounded-md text-xs font-bold text-rose-700 bg-rose-50 border border-rose-200 hover:bg-rose-100 transition-colors cursor-pointer"
            >
              ล้างตัวกรอง
            </button>
          )}
        </div>

        <div className="flex items-center gap-2 justify-between sm:justify-end">
          <span className="text-[11px] font-semibold text-slate-500">
            แสดงผล {report?.filtered_total ?? 0} รายการ ({groups.length} บัญชี)
          </span>
          <div className="flex items-center bg-slate-100 p-0.5 rounded-md border border-slate-200 text-xs">
            <button
              type="button"
              onClick={() => setViewMode("GROUPED")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded font-bold transition-all cursor-pointer ${
                viewMode === "GROUPED"
                  ? "bg-white text-blue-700 shadow-2xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Users className="w-3.5 h-3.5" />
              <span>รวมรายบุคคล</span>
            </button>
            <button
              type="button"
              onClick={() => setViewMode("TIMELINE")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded font-bold transition-all cursor-pointer ${
                viewMode === "TIMELINE"
                  ? "bg-white text-blue-700 shadow-2xs"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <Clock className="w-3.5 h-3.5" />
              <span>ไทม์ไลน์</span>
            </button>
          </div>
        </div>
      </div>

      {/* Main Content */}
      {loading && !report ? (
        <div className="bg-white rounded-lg border border-slate-200 p-10 text-center text-sm text-slate-500">
          <RefreshCw className="w-6 h-6 animate-spin text-blue-600 mx-auto mb-2" />
          กำลังโหลดรายงานความเคลื่อนไหวบัญชี &amp; File Share...
        </div>
      ) : viewMode === "GROUPED" ? (
        /* Grouped by Account View */
        <div className="space-y-2">
          {groups.length === 0 ? (
            <div className="bg-white rounded-lg border border-dashed border-slate-300 p-10 text-center text-xs text-slate-500">
              ไม่พบรายการเปลี่ยนแปลงบัญชีหรือสิทธิ์ File Share ตามเงื่อนไขที่เลือก
            </div>
          ) : (
            groups.map((grp) => {
              const gKey = grp.username.toLowerCase();
              const isOpen = expandedKeys.has(gKey);
              const displayName = grp.full_name_th || grp.full_name || grp.username;
              const isSystem = grp.username.toUpperCase() === "SYSTEM";

              return (
                <div
                  key={gKey}
                  className="bg-white rounded-lg border border-slate-300 shadow-2xs overflow-hidden"
                >
                  <button
                    type="button"
                    onClick={() => toggleExpand(gKey)}
                    className="w-full text-left px-4 py-3 hover:bg-slate-50/90 transition-colors flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2 cursor-pointer"
                  >
                    <div className="flex items-start gap-2.5 min-w-0 flex-1">
                      <span className="mt-0.5 text-slate-400 shrink-0">
                        {isOpen ? (
                          <ChevronDown className="w-4 h-4" />
                        ) : (
                          <ChevronRight className="w-4 h-4" />
                        )}
                      </span>
                      <div className="min-w-0 flex-1 space-y-1">
                        <div className="flex items-center gap-1.5 flex-wrap">
                          <span className="text-sm font-extrabold text-slate-900">
                            {isSystem ? "โครงสร้างโฟลเดอร์ File Share" : displayName}
                          </span>
                          {isSystem ? (
                            <span className="text-[10px] font-bold text-indigo-700 bg-indigo-50 border border-indigo-200 px-1.5 py-0.2 rounded">
                              โครงสร้างโฟลเดอร์
                            </span>
                          ) : (
                            displayName !== grp.username && (
                              <span className="font-mono text-[11px] font-bold text-slate-700 bg-slate-100 border border-slate-200 px-1.5 py-0.2 rounded">
                                {grp.username}
                              </span>
                            )
                          )}
                          {grp.department && (
                            <span className="text-[11px] text-slate-500">
                              • แผนก {grp.department}
                            </span>
                          )}
                          {grp.is_active_in_ad !== null && grp.is_active_in_ad !== undefined && (
                            <span
                              className={`text-[10px] font-bold px-1.5 py-0.2 rounded border ${
                                grp.is_active_in_ad
                                  ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                  : "bg-rose-50 text-rose-700 border-rose-200"
                              }`}
                            >
                              AD: {grp.is_active_in_ad ? "Active" : "Disabled"}
                            </span>
                          )}
                          {grp.hr_status && grp.hr_status !== "ACTIVE" && (
                            <span className="text-[10px] font-bold px-1.5 py-0.2 rounded border bg-amber-100 text-amber-900 border-amber-300">
                              HR: {grp.hr_status}
                            </span>
                          )}
                        </div>
                        <p className="text-xs text-slate-600">{grp.headline_th}</p>
                        <div className="flex items-center gap-1.5 flex-wrap pt-0.5">
                          {grp.categories.map((cat) => {
                            const st = CATEGORY_STYLE[cat] || {
                              label: cat,
                              cls: "bg-slate-100 text-slate-700 border-slate-200",
                              dotCls: "bg-slate-400",
                            };
                            return (
                              <span
                                key={cat}
                                className={`text-[10px] font-bold px-1.5 py-0.2 rounded border ${st.cls}`}
                              >
                                {st.label}
                              </span>
                            );
                          })}
                          {grp.failed_count > 0 && (
                            <span className="text-[10px] font-bold px-1.5 py-0.2 rounded border bg-rose-600 text-white border-rose-700">
                              ล้มเหลว {grp.failed_count}
                            </span>
                          )}
                        </div>
                      </div>
                    </div>

                    <div className="flex items-center gap-2 shrink-0 text-[11px] pl-6 sm:pl-0">
                      <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 font-bold text-slate-700">
                        {grp.total_events} เหตุการณ์
                      </span>
                      <span className="font-mono text-slate-600">
                        {DAY_GROUP_LABEL[grp.latest_day_group]
                          ? `${DAY_GROUP_LABEL[grp.latest_day_group]} `
                          : ""}
                        {grp.latest_at_bkk}
                      </span>
                    </div>
                  </button>

                  {isOpen && (
                    <div className="border-t border-slate-200 bg-slate-50/70 px-4 py-3 space-y-2.5">
                      <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
                        <span className="font-bold text-slate-700">
                          รายละเอียดเหตุการณ์ทั้งหมดของ {grp.username} ({grp.events.length} รายการ)
                        </span>
                        <div className="flex items-center gap-2">
                          {!isSystem && (
                            <Link
                              href={`/directory?search=${encodeURIComponent(grp.username)}`}
                              className="inline-flex items-center gap-1 text-blue-700 hover:text-blue-900 font-bold underline"
                            >
                              <span>ดูบัญชีในทะเบียนผู้ใช้</span>
                              <ExternalLink className="w-3 h-3" />
                            </Link>
                          )}
                          {grp.file_share_count > 0 && (
                            <Link
                              href="/file-shares"
                              className="inline-flex items-center gap-1 text-indigo-700 hover:text-indigo-900 font-bold underline"
                            >
                              <span>เปิดหน้า File Share</span>
                              <ExternalLink className="w-3 h-3" />
                            </Link>
                          )}
                        </div>
                      </div>

                      <div className="space-y-1.5">
                        {grp.events.map((ev) => {
                          const st = CATEGORY_STYLE[ev.category] || {
                            label: ev.category_label,
                            cls: "bg-slate-100 text-slate-700 border-slate-200",
                            dotCls: "bg-slate-400",
                          };
                          return (
                            <div
                              key={ev.event_key}
                              className="bg-white rounded-md border border-slate-200 px-3 py-2 text-xs flex flex-col md:flex-row md:items-start md:justify-between gap-2"
                            >
                              <div className="space-y-1 min-w-0 flex-1">
                                <div className="flex items-center gap-1.5 flex-wrap">
                                  <span className="font-mono text-[11px] font-bold text-slate-600">
                                    {ev.timestamp_bkk}
                                  </span>
                                  <span className={`text-[10px] font-bold px-1.5 py-0.2 rounded border ${st.cls}`}>
                                    {ev.category_label}
                                  </span>
                                  <span className="font-mono text-[10px] font-bold bg-slate-100 text-slate-700 px-1.5 py-0.2 rounded border border-slate-200">
                                    {ev.system_code === "FILE_SHARE"
                                      ? ev.folder_path || "FILE_SHARE"
                                      : ev.system_name}
                                  </span>
                                  <span className="font-mono text-[10px] text-slate-500">
                                    {ev.change_type}
                                  </span>
                                  {(ev.previous_value || ev.new_value) && (
                                    <span className="font-mono text-[10px] font-bold text-blue-800 bg-blue-50 border border-blue-200 px-1.5 py-0.2 rounded">
                                      {ev.previous_value || "NONE"} → {ev.new_value || "REVOKED"}
                                    </span>
                                  )}
                                </div>
                                <p className="text-[11px] text-slate-700 break-words">{ev.reason}</p>
                                {ev.via_groups.length > 0 && (
                                  <p className="text-[10px] text-indigo-700 font-medium">
                                    ผ่าน AD Group: {ev.via_groups.join(", ")}
                                  </p>
                                )}
                              </div>

                              <div className="flex flex-wrap items-center gap-1.5 shrink-0 text-[10px] text-slate-600">
                                <span className="px-1.5 py-0.5 rounded bg-slate-100 border border-slate-200 font-semibold">
                                  {ev.actor}
                                </span>
                                {ev.ip_address && (
                                  <span className="font-mono text-slate-500">{ev.ip_address}</span>
                                )}
                                <span
                                  className={`px-1.5 py-0.5 rounded font-bold border ${
                                    ev.status === "SUCCESS"
                                      ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                      : "bg-rose-50 text-rose-700 border-rose-200"
                                  }`}
                                >
                                  {ev.status}
                                </span>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    </div>
                  )}
                </div>
              );
            })
          )}
        </div>
      ) : (
        /* Chronological Timeline View */
        <div className="space-y-4">
          {timelineByDay.length === 0 ? (
            <div className="bg-white rounded-lg border border-dashed border-slate-300 p-10 text-center text-xs text-slate-500">
              ไม่พบเหตุการณ์ตามเงื่อนไขที่เลือก
            </div>
          ) : (
            timelineByDay.map((sec) => (
              <div key={sec.dayKey} className="space-y-2">
                <div className="flex items-center gap-2">
                  <span className="px-2.5 py-0.5 rounded-full text-xs font-extrabold bg-[#0b1329] text-white">
                    {sec.label}
                  </span>
                  <span className="text-[11px] font-semibold text-slate-500">
                    {sec.items.length} รายการ
                  </span>
                  <div className="flex-1 h-px bg-slate-300"></div>
                </div>

                {/* Desktop Table */}
                <div className="hidden lg:block bg-white rounded-lg border border-slate-300 shadow-2xs overflow-x-auto">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-100 border-b border-slate-300 text-[10px] font-extrabold text-slate-700 uppercase">
                      <tr>
                        <th className="py-2 px-3 w-32">เวลา</th>
                        <th className="py-2 px-3 w-36">ประเภท</th>
                        <th className="py-2 px-3 w-44">บัญชีผู้ใช้</th>
                        <th className="py-2 px-3 w-44">ระบบ / โฟลเดอร์</th>
                        <th className="py-2 px-3 w-36">ก่อน → หลัง</th>
                        <th className="py-2 px-3">รายละเอียด</th>
                        <th className="py-2 px-3 w-36">ผู้ดำเนินการ</th>
                        <th className="py-2 px-3 w-20 text-center">สถานะ</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-200">
                      {sec.items.map((ev) => {
                        const st = CATEGORY_STYLE[ev.category] || {
                          label: ev.category_label,
                          cls: "bg-slate-100 text-slate-700 border-slate-200",
                          dotCls: "bg-slate-400",
                        };
                        return (
                          <tr key={ev.event_key} className="hover:bg-blue-50/40 transition-colors">
                            <td className="py-2 px-3 font-mono text-[11px] text-slate-600 whitespace-nowrap">
                              {ev.timestamp_bkk}
                            </td>
                            <td className="py-2 px-3">
                              <span className={`inline-block text-[10px] font-bold px-2 py-0.5 rounded border whitespace-nowrap ${st.cls}`}>
                                {ev.category_label}
                              </span>
                            </td>
                            <td className="py-2 px-3">
                              <div className="font-bold text-slate-900 truncate max-w-[170px]">
                                {ev.full_name_th || ev.full_name || ev.target_username}
                              </div>
                              <div className="font-mono text-[10px] text-slate-500">
                                {ev.target_username}
                              </div>
                            </td>
                            <td className="py-2 px-3">
                              <div className="font-semibold text-slate-800 truncate max-w-[180px]" title={ev.folder_path || ev.system_name}>
                                {ev.system_code === "FILE_SHARE"
                                  ? ev.folder_path || "FILE_SHARE"
                                  : ev.system_name}
                              </div>
                              <div className="font-mono text-[10px] text-slate-500">{ev.change_type}</div>
                            </td>
                            <td className="py-2 px-3 font-mono text-[10px] text-blue-800 whitespace-nowrap">
                              {ev.previous_value || ev.new_value
                                ? `${ev.previous_value || "NONE"} → ${ev.new_value || "REVOKED"}`
                                : "-"}
                            </td>
                            <td className="py-2 px-3 text-[11px] text-slate-700 break-words">
                              {ev.reason}
                            </td>
                            <td className="py-2 px-3 text-[11px]">
                              <div className="font-semibold text-slate-800 truncate max-w-[140px]">
                                {ev.actor}
                              </div>
                              <div className="text-[10px] text-slate-500">{ev.actor_source_label}</div>
                            </td>
                            <td className="py-2 px-3 text-center">
                              <span
                                className={`inline-block text-[10px] font-bold px-1.5 py-0.5 rounded border ${
                                  ev.status === "SUCCESS"
                                    ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                    : "bg-rose-50 text-rose-700 border-rose-200"
                                }`}
                              >
                                {ev.status}
                              </span>
                            </td>
                          </tr>
                        );
                      })}
                    </tbody>
                  </table>
                </div>

                {/* Mobile Cards */}
                <div className="lg:hidden space-y-2">
                  {sec.items.map((ev) => {
                    const st = CATEGORY_STYLE[ev.category] || {
                      label: ev.category_label,
                      cls: "bg-slate-100 text-slate-700 border-slate-200",
                      dotCls: "bg-slate-400",
                    };
                    return (
                      <div
                        key={ev.event_key}
                        className="bg-white rounded-lg border border-slate-300 p-3 space-y-1.5 shadow-2xs"
                      >
                        <div className="flex items-center justify-between gap-2 flex-wrap">
                          <span className={`text-[10px] font-bold px-2 py-0.5 rounded border ${st.cls}`}>
                            {ev.category_label}
                          </span>
                          <span className="font-mono text-[10px] text-slate-500">
                            {ev.timestamp_bkk}
                          </span>
                        </div>
                        <div className="text-xs font-extrabold text-slate-900">
                          {ev.full_name_th || ev.full_name || ev.target_username}{" "}
                          <span className="font-mono text-[10px] text-slate-500 font-normal">
                            ({ev.target_username})
                          </span>
                        </div>
                        <div className="text-[11px] font-semibold text-slate-700">
                          {ev.system_code === "FILE_SHARE"
                            ? ev.folder_path || "FILE_SHARE"
                            : ev.system_name}
                          {(ev.previous_value || ev.new_value) && (
                            <span className="ml-1.5 font-mono text-[10px] text-blue-800 bg-blue-50 px-1 rounded border border-blue-200">
                              {ev.previous_value || "NONE"} → {ev.new_value || "REVOKED"}
                            </span>
                          )}
                        </div>
                        <p className="text-[11px] text-slate-600">{ev.reason}</p>
                        <div className="flex items-center justify-between text-[10px] text-slate-500 pt-1 border-t border-slate-100">
                          <span>{ev.actor}</span>
                          <span
                            className={`font-bold ${
                              ev.status === "SUCCESS" ? "text-emerald-700" : "text-rose-700"
                            }`}
                          >
                            {ev.status}
                          </span>
                        </div>
                      </div>
                    );
                  })}
                </div>
              </div>
            ))
          )}
        </div>
      )}
    </div>
  );
}

export default function DailyReportPage() {
  return (
    <Suspense
      fallback={
        <div className="bg-white rounded-lg border border-slate-200 p-10 text-center text-sm text-slate-500">
          กำลังเตรียมหน้ารายงานประจำวัน...
        </div>
      }
    >
      <DailyReportContent />
    </Suspense>
  );
}
