"use client";

import React, { useEffect, useState, useCallback } from "react";
import Link from "next/link";
import {
  ClipboardList,
  ArrowRight,
  Copy,
  Check,
  UserPlus,
  UserX,
  UserCheck,
  ShieldAlert,
  FolderLock,
  AlertTriangle,
  RefreshCw,
} from "lucide-react";
import {
  ciamApi,
  AccountChangeCategory,
  AccountChangeRange,
  AccountChangeReportResponse,
} from "@/lib/api";

interface DailyChangesWidgetProps {
  refreshSignal?: number;
}

const COMPACT_RANGES: Array<{ key: AccountChangeRange; label: string }> = [
  { key: "since_yesterday", label: "เมื่อวาน → ตอนนี้" },
  { key: "last_24h", label: "24 ชม." },
  { key: "today", label: "วันนี้" },
];

const CATEGORY_BADGE_STYLE: Record<string, { label: string; cls: string }> = {
  CREATED: { label: "สร้างใหม่", cls: "bg-emerald-100 text-emerald-800 border-emerald-200" },
  DISABLED: { label: "ปิด/ลาออก", cls: "bg-rose-100 text-rose-800 border-rose-200" },
  ENABLED: { label: "เปิดคืน", cls: "bg-sky-100 text-sky-800 border-sky-200" },
  GOVERNANCE: { label: "ควบคุมสิทธิ์", cls: "bg-amber-100 text-amber-800 border-amber-200" },
  FILE_SHARE: { label: "File Share", cls: "bg-indigo-100 text-indigo-800 border-indigo-200" },
};

export default function DailyChangesWidget({ refreshSignal = 0 }: DailyChangesWidgetProps) {
  const [range, setRange] = useState<AccountChangeRange>("since_yesterday");
  const [category, setCategory] = useState<AccountChangeCategory>("ALL");
  const [report, setReport] = useState<AccountChangeReportResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [copied, setCopied] = useState(false);

  const loadReport = useCallback(async () => {
    try {
      setLoading(true);
      const res = await ciamApi.getAccountChangeReport({
        range,
        category,
        include_file_share: true,
      });
      setReport(res);
    } catch (err) {
      console.warn("Could not load daily account changes widget:", err);
    } finally {
      setLoading(false);
    }
  }, [range, category]);

  useEffect(() => {
    loadReport();
  }, [loadReport, refreshSignal]);

  const toggleCategory = (cat: Exclude<AccountChangeCategory, "ALL">) => {
    setCategory((prev) => (prev === cat ? "ALL" : cat));
  };

  const handleCopySummary = async () => {
    if (!report?.text_summary) return;
    try {
      await navigator.clipboard.writeText(report.text_summary);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {}
  };

  const s = report?.summary;
  const ar = report?.action_required;
  const groups = report?.grouped_by_account || [];
  const previewGroups = groups.slice(0, 5);
  const hasActionWarning = Boolean(
    ar &&
      (ar.ghost_accounts_count > 0 ||
        (ar.humansoft_enabled && ar.humansoft_pending_disable_count > 0) ||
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
      sub: "AD / Spoke",
      icon: UserPlus,
      baseCls: "bg-emerald-50/60 border-emerald-200 hover:border-emerald-400",
      activeCls: "bg-emerald-50 border-emerald-500 ring-2 ring-emerald-200",
      valCls: "text-emerald-700",
    },
    {
      key: "DISABLED",
      label: "ปิดใช้งาน / ลาออก",
      value: s ? s.disabled_count : "-",
      sub: "Offboard / Block",
      icon: UserX,
      baseCls: "bg-rose-50/60 border-rose-200 hover:border-rose-400",
      activeCls: "bg-rose-50 border-rose-500 ring-2 ring-rose-200",
      valCls: "text-rose-700",
    },
    {
      key: "ENABLED",
      label: "เปิดใช้งานคืน",
      value: s ? s.enabled_count : "-",
      sub: "Re-activate",
      icon: UserCheck,
      baseCls: "bg-sky-50/60 border-sky-200 hover:border-sky-400",
      activeCls: "bg-sky-50 border-sky-500 ring-2 ring-sky-200",
      valCls: "text-sky-700",
    },
    {
      key: "GOVERNANCE",
      label: "ควบคุมสิทธิ์ / Role",
      value: s ? s.governance_count : "-",
      sub: "Link / Lock / Role",
      icon: ShieldAlert,
      baseCls: "bg-amber-50/60 border-amber-200 hover:border-amber-400",
      activeCls: "bg-amber-50 border-amber-500 ring-2 ring-amber-200",
      valCls: "text-amber-700",
    },
    {
      key: "FILE_SHARE",
      label: "File Share",
      value: s ? s.file_share_count : "-",
      sub: s
        ? `+${s.file_share_granted_count} / -${s.file_share_revoked_count} / ~${s.file_share_changed_count}`
        : "\\\\wa-files",
      icon: FolderLock,
      baseCls: "bg-indigo-50/60 border-indigo-200 hover:border-indigo-400",
      activeCls: "bg-indigo-50 border-indigo-500 ring-2 ring-indigo-200",
      valCls: "text-indigo-700",
    },
  ];

  const reportHref =
    category !== "ALL"
      ? `/daily-report?range=${range}&category=${category}`
      : `/daily-report?range=${range}`;

  return (
    <div className="bg-white p-4 rounded-lg border border-slate-300 shadow-xs space-y-3">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-2 pb-2.5 border-b border-slate-200">
        <div className="min-w-0">
          <div className="flex items-center gap-2 flex-wrap">
            <h2 className="text-xs sm:text-sm font-extrabold text-slate-900 flex items-center gap-1.5">
              <ClipboardList className="w-4 h-4 text-blue-600 shrink-0" />
              <span>สรุปความเคลื่อนไหวบัญชี &amp; File Share (เมื่อวาน → ตอนนี้)</span>
            </h2>
            {report?.window && (
              <span className="text-[10px] font-mono font-bold text-slate-600 bg-slate-100 border border-slate-200 px-2 py-0.5 rounded-full">
                {report.window.from_bkk} – {report.window.to_bkk}
              </span>
            )}
          </div>
          <p className="text-[10px] text-slate-500 font-medium mt-0.5">
            ติดตามการสร้าง ปิดใช้งาน เปลี่ยนสิทธิ์บัญชี (AD + Spoke) และสิทธิ์โฟลเดอร์ \\wa-files — กดที่การ์ดเพื่อกรองรายการทันที
          </p>
        </div>

        <div className="flex items-center gap-1.5 flex-wrap">
          <div className="flex items-center bg-slate-100 p-0.5 rounded-md border border-slate-200 text-[11px]">
            {COMPACT_RANGES.map((r) => (
              <button
                key={r.key}
                type="button"
                onClick={() => setRange(r.key)}
                className={`px-2 py-1 rounded font-bold transition-all cursor-pointer ${
                  range === r.key
                    ? "bg-white text-blue-700 shadow-2xs"
                    : "text-slate-600 hover:text-slate-900"
                }`}
              >
                {r.label}
              </button>
            ))}
          </div>

          <button
            type="button"
            onClick={handleCopySummary}
            disabled={!report?.text_summary}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-white border border-slate-300 text-slate-700 text-[11px] font-bold hover:bg-slate-50 disabled:opacity-50 transition-colors cursor-pointer"
            title="คัดลอกข้อความสรุปสำหรับส่งใน LINE / Telegram / Teams"
          >
            {copied ? (
              <>
                <Check className="w-3.5 h-3.5 text-emerald-600" />
                <span className="text-emerald-700">คัดลอกแล้ว</span>
              </>
            ) : (
              <>
                <Copy className="w-3.5 h-3.5 text-slate-500" />
                <span>คัดลอกสรุป</span>
              </>
            )}
          </button>

          <Link
            href={reportHref}
            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-[#0b1329] text-white text-[11px] font-bold hover:bg-slate-800 transition-colors shadow-2xs"
          >
            <span>เปิดรายงานฉบับเต็ม</span>
            <ArrowRight className="w-3.5 h-3.5" />
          </Link>
        </div>
      </div>

      {/* 5 Clickable Mini KPI Cards */}
      <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-2">
        {kpiCards.map((card) => {
          const Icon = card.icon;
          const isActive = category === card.key;
          return (
            <button
              key={card.key}
              type="button"
              onClick={() => toggleCategory(card.key)}
              className={`text-left px-3 py-2 rounded-lg border transition-all cursor-pointer flex items-center justify-between gap-2 ${
                isActive ? card.activeCls : card.baseCls
              }`}
              title={`คลิกเพื่อ${isActive ? "ยกเลิกการกรอง" : "กรอง"}: ${card.label}`}
            >
              <div className="min-w-0">
                <span className="text-[10px] font-bold text-slate-600 block truncate">
                  {card.label}
                </span>
                <div className={`text-lg font-black leading-tight mt-0.5 font-mono ${card.valCls}`}>
                  {loading && !report ? "..." : card.value}
                </div>
                <span className="text-[10px] text-slate-500 font-medium block truncate">
                  {card.sub}
                </span>
              </div>
              <Icon className={`w-4 h-4 shrink-0 ${card.valCls} opacity-80`} />
            </button>
          );
        })}
      </div>

      {/* Compact Action-Required Strip (No Spoke On/Off status) */}
      {hasActionWarning && ar && (
        <div className="flex flex-wrap items-center gap-2 px-3 py-2 rounded-md bg-amber-50 border border-amber-200 text-[11px]">
          <span className="font-extrabold text-amber-900 flex items-center gap-1">
            <AlertTriangle className="w-3.5 h-3.5 text-amber-600" />
            <span>ต้องติดตาม:</span>
          </span>
          {ar.ghost_accounts_count > 0 && (
            <Link
              href="/directory?ghostOnly=true"
              className="px-2 py-0.5 rounded bg-white border border-amber-300 text-amber-900 font-bold hover:bg-amber-100 transition-colors"
            >
              บัญชีผีค้าง {ar.ghost_accounts_count} ราย
            </Link>
          )}
          {ar.humansoft_enabled && ar.humansoft_pending_disable_count > 0 && (
            <Link
              href="/offboarding?tab=hr"
              className="px-2 py-0.5 rounded bg-white border border-rose-300 text-rose-800 font-bold hover:bg-rose-50 transition-colors"
            >
              HumanSoft รอปิดสิทธิ์ {ar.humansoft_pending_disable_count} ราย
            </Link>
          )}
          {ar.file_share_stale_risk_count > 0 && (
            <Link
              href="/file-shares"
              className="px-2 py-0.5 rounded bg-white border border-indigo-300 text-indigo-800 font-bold hover:bg-indigo-50 transition-colors"
            >
              สิทธิ์ File Share ค้างเสี่ยง {ar.file_share_stale_risk_count} รายการ
            </Link>
          )}
          {ar.failed_changes_count > 0 && (
            <Link
              href="/audit-logs"
              className="px-2 py-0.5 rounded bg-white border border-rose-300 text-rose-800 font-bold hover:bg-rose-50 transition-colors"
            >
              ทำรายการล้มเหลว {ar.failed_changes_count} รายการ
            </Link>
          )}
        </div>
      )}

      {/* Preview List: Top 5 Affected Accounts */}
      <div className="space-y-1.5">
        <div className="flex items-center justify-between text-[11px] text-slate-500">
          <span>
            รายการเปลี่ยนแปลงล่าสุด{" "}
            {category !== "ALL" && (
              <button
                type="button"
                onClick={() => setCategory("ALL")}
                className="ml-1 text-blue-600 hover:underline font-bold cursor-pointer"
              >
                (ล้างตัวกรอง {CATEGORY_BADGE_STYLE[category]?.label || category})
              </button>
            )}
          </span>
          {loading && report && (
            <span className="inline-flex items-center gap-1 text-blue-600 font-semibold">
              <RefreshCw className="w-3 h-3 animate-spin" />
              กำลังอัปเดต...
            </span>
          )}
        </div>

        {loading && !report ? (
          <div className="py-5 text-center text-xs text-slate-400 bg-slate-50 rounded-md border border-dashed border-slate-200">
            กำลังโหลดสรุปความเคลื่อนไหวบัญชี...
          </div>
        ) : previewGroups.length === 0 ? (
          <div className="py-5 text-center text-xs text-slate-500 bg-slate-50 rounded-md border border-dashed border-slate-200">
            ไม่พบการเปลี่ยนแปลงบัญชีหรือสิทธิ์ File Share ในช่วงเวลาและตัวกรองที่เลือก
          </div>
        ) : (
          <div className="divide-y divide-slate-200 border border-slate-200 rounded-lg overflow-hidden">
            {previewGroups.map((grp) => {
              const displayName = grp.full_name_th || grp.full_name || grp.username;
              const isSystemRow = grp.username.toUpperCase() === "SYSTEM";
              return (
                <div
                  key={grp.username}
                  className="px-3 py-2 bg-white hover:bg-slate-50/80 transition-colors flex flex-col sm:flex-row sm:items-center sm:justify-between gap-2"
                >
                  <div className="min-w-0 flex-1 space-y-0.5">
                    <div className="flex items-center gap-1.5 flex-wrap">
                      <span className="text-xs font-extrabold text-slate-900 truncate">
                        {isSystemRow ? "โครงสร้างโฟลเดอร์ File Share" : displayName}
                      </span>
                      {isSystemRow ? (
                        <span className="text-[10px] font-bold text-indigo-700 bg-indigo-50 border border-indigo-200 px-1.5 py-0.2 rounded">
                          โครงสร้างโฟลเดอร์
                        </span>
                      ) : (
                        displayName !== grp.username && (
                          <span className="font-mono text-[10px] text-slate-600 bg-slate-100 border border-slate-200 px-1 rounded">
                            {grp.username}
                          </span>
                        )
                      )}
                      {grp.department && (
                        <span className="text-[10px] text-slate-500">• {grp.department}</span>
                      )}
                      {grp.categories.map((cat) => {
                        const st = CATEGORY_BADGE_STYLE[cat] || {
                          label: cat,
                          cls: "bg-slate-100 text-slate-700 border-slate-200",
                        };
                        return (
                          <span
                            key={cat}
                            className={`text-[9px] font-bold px-1.5 py-0.2 rounded border ${st.cls}`}
                          >
                            {st.label}
                          </span>
                        );
                      })}
                    </div>
                    <p className="text-[11px] text-slate-600 truncate" title={grp.headline_th}>
                      {grp.headline_th}
                    </p>
                  </div>

                  <div className="flex items-center gap-2 shrink-0 text-[10px]">
                    <span className="font-mono text-slate-500 bg-slate-100 px-1.5 py-0.5 rounded">
                      {grp.latest_day_group === "TODAY" ? "วันนี้ " : grp.latest_day_group === "YESTERDAY" ? "เมื่อวาน " : ""}
                      {grp.latest_at_bkk.split(" ")[1] || grp.latest_at_bkk}
                    </span>
                    <span className="font-bold text-slate-700 bg-slate-100 border border-slate-200 px-1.5 py-0.5 rounded">
                      {grp.total_events} รายการ
                    </span>
                    {!isSystemRow && (
                      <Link
                        href={`/directory?search=${encodeURIComponent(grp.username)}`}
                        className="text-blue-600 hover:text-blue-800 font-bold underline"
                      >
                        ดูบัญชี
                      </Link>
                    )}
                  </div>
                </div>
              );
            })}
          </div>
        )}

        {groups.length > 5 && (
          <div className="flex justify-end pt-0.5">
            <Link
              href={reportHref}
              className="text-[11px] font-bold text-blue-600 hover:text-blue-800 underline inline-flex items-center gap-1"
            >
              <span>ดูทั้งหมด {groups.length} บัญชีในรายงานฉบับเต็ม</span>
              <ArrowRight className="w-3 h-3" />
            </Link>
          </div>
        )}
      </div>
    </div>
  );
}
