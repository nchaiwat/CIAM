"use client";

import React, { Fragment, useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  Search,
  FileSpreadsheet,
  Maximize2,
  Minimize2,
  X,
  Terminal,
  Copy,
  Check,
  Server,
  Info,
  AlertTriangle,
  Mail,
  ChevronRight,
  ChevronDown,
  ChevronLeft,
  Filter,
  ShieldAlert,
  Layers,
  Radio,
  FileJson,
  FileCode,
  RotateCcw,
  ChevronsUpDown,
  Link2,
  Clock,
} from "lucide-react";
import {
  ciamApi,
  AuditEventDef,
  AuditLogItem,
  AuditLogMetaResponse,
  AuditLogQueryParams,
  AuditLogRelatedResponse,
  AuditLogSummaryStats,
  RelatedAuditLogItem,
} from "@/lib/api";
import { formatDateTime } from "@/lib/date";
import DateInputDMY from "@/components/ui/DateInputDMY";

const HIGH_CRITICAL_SEVERITY = "HIGH,CRITICAL";
const FAILED_ALL_STATUS = "FAILED,ERROR,PARTIAL_FAILED";
const SPOKES_ONLY_SOURCE = "SPOKES_ONLY";

const RELATED_WINDOW_OPTIONS = [
  { value: 15, label: "±15 นาที" },
  { value: 30, label: "±30 นาที" },
  { value: 120, label: "±2 ชม." },
  { value: 1440, label: "±24 ชม." },
];

function formatRelativeDelta(seconds: number): string {
  if (seconds === 0) return "เวลาเดียวกัน";
  const sign = seconds < 0 ? "-" : "+";
  const abs = Math.abs(seconds);
  if (abs < 60) return `${sign}${abs} วิ`;
  if (abs < 3600) return `${sign}${Math.round(abs / 60)} นาที`;
  if (abs < 86400) return `${sign}${(abs / 3600).toFixed(1)} ชม.`;
  return `${sign}${Math.round(abs / 86400)} วัน`;
}

function getPivotUser(raw?: string | null): string {
  if (!raw) return "";
  let s = raw.trim();
  for (const prefix of ["admin:", "user:", "system:"]) {
    if (s.toLowerCase().startsWith(prefix)) {
      s = s.slice(prefix.length).trim();
      break;
    }
  }
  const low = s.toLowerCase();
  if (
    !s ||
    [
      "-",
      "system",
      "all",
      "auto_scheduler",
      "ciam",
      "threat_engine",
      "siem_forwarder",
      "humansoft_open_api",
      "active_directory_all",
      "health_monitor",
      "unknown",
      "anonymous",
    ].includes(low)
  ) {
    return "";
  }
  return s;
}

const QUICK_EVENT_PILLS: { eventId: number; label: string; color: string }[] = [
  { eventId: 4624, label: "4624 Login สำเร็จ", color: "emerald" },
  { eventId: 4625, label: "4625 Login ล้มเหลว", color: "rose" },
  { eventId: 4725, label: "4725 ปิด/ระงับสิทธิ์", color: "amber" },
  { eventId: 4740, label: "4740 ล็อก/บอท", color: "red" },
  { eventId: 4719, label: "4719 แก้นโยบาย", color: "indigo" },
  { eventId: 5601, label: "5601 Break-Glass", color: "purple" },
  { eventId: 5505, label: "5505 ภัยคุกคาม", color: "red" },
];

const SEVERITY_STYLES: Record<string, string> = {
  CRITICAL: "bg-red-600 text-white border-red-700",
  HIGH: "bg-rose-100 text-rose-900 border-rose-300",
  MEDIUM: "bg-amber-100 text-amber-900 border-amber-300",
  LOW: "bg-sky-100 text-sky-900 border-sky-300",
  INFO: "bg-slate-100 text-slate-700 border-slate-300",
};

const SOURCE_BADGE_STYLES: Record<string, string> = {
  CIAM: "bg-blue-900 text-white border-blue-950",
  IRM: "bg-emerald-100 text-emerald-900 border-emerald-300",
  QMS: "bg-cyan-100 text-cyan-900 border-cyan-300",
  APEX: "bg-violet-100 text-violet-900 border-violet-300",
  PETTYCASH: "bg-amber-100 text-amber-900 border-amber-300",
  MTPULSE: "bg-indigo-100 text-indigo-900 border-indigo-300",
};

function getSourceBadgeClass(code?: string): string {
  const key = (code || "CIAM").toUpperCase();
  return SOURCE_BADGE_STYLES[key] || "bg-teal-100 text-teal-900 border-teal-300";
}

function getSeverityBadgeClass(sev?: string): string {
  return SEVERITY_STYLES[(sev || "INFO").toUpperCase()] || SEVERITY_STYLES.INFO;
}

function parseLogDetails(detailsStr: string | null): Record<string, any> | null {
  if (!detailsStr) return null;
  try {
    const parsed = JSON.parse(detailsStr);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

function buildCefPreview(log: AuditLogItem): string {
  const esc = (v: unknown) =>
    String(v ?? "")
      .replace(/\\/g, "\\\\")
      .replace(/=/g, "\\=")
      .replace(/[\r\n]+/g, " ");
  const escHdr = (v: unknown) =>
    String(v ?? "")
      .replace(/\\/g, "\\\\")
      .replace(/\|/g, "\\|")
      .replace(/[\r\n]+/g, " ");
  const sevMap: Record<string, number> = { INFO: 1, LOW: 3, MEDIUM: 5, HIGH: 8, CRITICAL: 10 };
  const sev = sevMap[(log.severity || "INFO").toUpperCase()] ?? 1;
  const rt = new Date(log.created_at).getTime() || Date.now();
  const src = (log.source_app_code || "CIAM").toUpperCase();
  return [
    `CEF:0|WindowAsia|CentralIAM|2.20.0|${escHdr(log.event_id ?? 5999)}|${escHdr(
      log.event_label_en || log.action_type
    )}|${sev}|rt=${rt}`,
    `src=${esc(log.ip_address || "0.0.0.0")}`,
    `suser=${esc(log.actor_username)}`,
    `duser=${esc(log.target_username)}`,
    `cs1=${esc(src)} cs1Label=SourceApp`,
    `cs2=${esc(log.action_type)} cs2Label=ActionType`,
    `cs3=${esc(log.event_category || "GENERAL")} cs3Label=Category`,
    `outcome=${esc(log.status)}`,
    log.reason ? `msg=${esc(log.reason.slice(0, 500))}` : "",
  ]
    .filter(Boolean)
    .join(" ");
}

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

export default function AuditLogsPage() {
  const [logs, setLogs] = useState<AuditLogItem[]>([]);
  const [total, setTotal] = useState(0);
  const [summary, setSummary] = useState<AuditLogSummaryStats>({
    total: 0,
    critical_high_count: 0,
    failed_count: 0,
    spoke_events_count: 0,
  });
  const [meta, setMeta] = useState<AuditLogMetaResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [exportingFmt, setExportingFmt] = useState<string | null>(null);
  const [isSystemAdmin, setIsSystemAdmin] = useState(false);

  // Filters
  const [search, setSearch] = useState("");
  const [sourceFilter, setSourceFilter] = useState("");
  const [eventIdFilter, setEventIdFilter] = useState("");
  const [categoryFilter, setCategoryFilter] = useState("");
  const [severityFilter, setSeverityFilter] = useState("");
  const [statusFilter, setStatusFilter] = useState("");
  const [dateFrom, setDateFrom] = useState("");
  const [dateTo, setDateTo] = useState("");
  const [includeRelated, setIncludeRelated] = useState(false);
  const [relatedWindowMinutes, setRelatedWindowMinutes] = useState(30);
  const [page, setPage] = useState(1);
  const pageSize = 25;

  // Expandable inline row state + inline related sub-panels + deep-dive cache + fullscreen modal
  const [expandedIds, setExpandedIds] = useState<Set<number>>(new Set());
  const [expandedRelatedIds, setExpandedRelatedIds] = useState<Set<number>>(new Set());
  const [drawerRelatedMap, setDrawerRelatedMap] = useState<
    Record<number, { loading: boolean; data: AuditLogRelatedResponse | null; windowMinutes: number; error?: string }>
  >({});
  const [fullscreenLog, setFullscreenLog] = useState<AuditLogItem | null>(null);
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const activeFilters: AuditLogQueryParams = useMemo(
    () => ({
      search: search.trim() || undefined,
      source_app: sourceFilter || undefined,
      event_id: eventIdFilter ? Number(eventIdFilter) : undefined,
      category: categoryFilter || undefined,
      severity: severityFilter || undefined,
      status: statusFilter || undefined,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      include_related: includeRelated || undefined,
      related_window_minutes: includeRelated ? relatedWindowMinutes : undefined,
      related_limit: includeRelated ? 8 : undefined,
      page,
      page_size: pageSize,
    }),
    [
      search,
      sourceFilter,
      eventIdFilter,
      categoryFilter,
      severityFilter,
      statusFilter,
      dateFrom,
      dateTo,
      includeRelated,
      relatedWindowMinutes,
      page,
    ]
  );

  useEffect(() => {
    try {
      const raw = localStorage.getItem("ciam_user");
      if (raw) {
        const u = JSON.parse(raw);
        setIsSystemAdmin(["SUPER_ADMIN", "ADMIN"].includes(String(u?.role || "").toUpperCase()));
      }
    } catch {}
    ciamApi
      .getAuditLogMeta()
      .then(setMeta)
      .catch(() => null);
  }, []);

  const fetchLogs = async (overrideParams?: AuditLogQueryParams) => {
    const paramsToUse = overrideParams ?? activeFilters;
    try {
      setLoading(true);
      const res = await ciamApi.getAuditLogs(paramsToUse);
      setLogs(res.items);
      setTotal(res.total);
      setSummary(
        res.summary || {
          total: res.total,
          critical_high_count: res.items.filter((i) => i.severity === "HIGH" || i.severity === "CRITICAL").length,
          failed_count: res.items.filter((i) => i.status === "FAILED").length,
          spoke_events_count: res.items.filter((i) => (i.source_app_code || "CIAM") !== "CIAM").length,
        }
      );
      if (paramsToUse.include_related && res.items.length <= 10) {
        setExpandedRelatedIds(
          new Set(res.items.filter((i) => (i.related_events?.length || 0) > 0).map((i) => i.id))
        );
      } else if (!paramsToUse.include_related) {
        setExpandedRelatedIds(new Set());
      } else {
        setExpandedRelatedIds(new Set());
      }
    } catch (err) {
      console.error("Failed to load audit logs:", err);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchLogs();
  }, [sourceFilter, eventIdFilter, categoryFilter, severityFilter, statusFilter, dateFrom, dateTo, includeRelated, relatedWindowMinutes, page]);

  const fetchDrawerRelated = async (logId: number, windowMin: number) => {
    setDrawerRelatedMap((prev) => ({
      ...prev,
      [logId]: { loading: true, data: prev[logId]?.data ?? null, windowMinutes: windowMin },
    }));
    try {
      const data = await ciamApi.getRelatedAuditLogs(logId, windowMin, 20);
      setDrawerRelatedMap((prev) => ({
        ...prev,
        [logId]: { loading: false, data, windowMinutes: windowMin },
      }));
    } catch (err: any) {
      setDrawerRelatedMap((prev) => ({
        ...prev,
        [logId]: {
          loading: false,
          data: null,
          windowMinutes: windowMin,
          error: err?.message || "ไม่สามารถโหลดเหตุการณ์ที่เกี่ยวเนื่องได้",
        },
      }));
    }
  };

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setPage(1);
    fetchLogs({ ...activeFilters, page: 1 });
  };

  const handleClearFilters = () => {
    setSearch("");
    setSourceFilter("");
    setEventIdFilter("");
    setCategoryFilter("");
    setSeverityFilter("");
    setStatusFilter("");
    setDateFrom("");
    setDateTo("");
    setIncludeRelated(false);
    setExpandedRelatedIds(new Set());
    setPage(1);
    fetchLogs({ page: 1, page_size: pageSize });
  };

  const handlePivotSearch = (term: string) => {
    const clean = term.trim();
    if (!clean) return;
    setSearch(clean);
    setSeverityFilter("");
    setStatusFilter("");
    setEventIdFilter("");
    setCategoryFilter("");
    setIncludeRelated(false);
    setFullscreenLog(null);
    setPage(1);
    fetchLogs({
      search: clean,
      source_app: sourceFilter || undefined,
      date_from: dateFrom || undefined,
      date_to: dateTo || undefined,
      page: 1,
      page_size: pageSize,
    });
  };

  const handleKpiAllClick = () => {
    setSeverityFilter("");
    setStatusFilter("");
    if (sourceFilter === SPOKES_ONLY_SOURCE) setSourceFilter("");
    setIncludeRelated(false);
    setExpandedRelatedIds(new Set());
    setPage(1);
  };

  const handleKpiHighRiskClick = () => {
    if (severityFilter === HIGH_CRITICAL_SEVERITY) {
      setSeverityFilter("");
      setIncludeRelated(false);
      setExpandedRelatedIds(new Set());
    } else {
      setSeverityFilter(HIGH_CRITICAL_SEVERITY);
      setStatusFilter("");
      setIncludeRelated(true);
    }
    setPage(1);
  };

  const handleKpiFailedClick = () => {
    if (statusFilter === FAILED_ALL_STATUS) {
      setStatusFilter("");
      setIncludeRelated(false);
      setExpandedRelatedIds(new Set());
    } else {
      setStatusFilter(FAILED_ALL_STATUS);
      setSeverityFilter("");
      setIncludeRelated(true);
    }
    setPage(1);
  };

  const handleKpiSpokeClick = () => {
    setSourceFilter((prev) => (prev === SPOKES_ONLY_SOURCE ? "" : SPOKES_ONLY_SOURCE));
    setPage(1);
  };

  const toggleExpandRow = (id: number) => {
    setExpandedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) {
        next.delete(id);
      } else {
        next.add(id);
        const existing = drawerRelatedMap[id];
        if (!existing || existing.windowMinutes !== relatedWindowMinutes) {
          fetchDrawerRelated(id, relatedWindowMinutes);
        }
      }
      return next;
    });
  };

  const toggleRelatedSubPanel = (id: number, e?: React.MouseEvent) => {
    if (e) e.stopPropagation();
    setExpandedRelatedIds((prev) => {
      const next = new Set(prev);
      if (next.has(id)) next.delete(id);
      else next.add(id);
      return next;
    });
  };

  const handleExpandCollapseAllRelated = () => {
    const withRelated = logs.filter((l) => (l.related_events?.length || 0) > 0).map((l) => l.id);
    if (expandedRelatedIds.size > 0) {
      setExpandedRelatedIds(new Set());
    } else {
      setExpandedRelatedIds(new Set(withRelated));
    }
  };

  const handleExpandCollapseAll = () => {
    if (expandedIds.size > 0) {
      setExpandedIds(new Set());
    } else {
      setExpandedIds(new Set(logs.map((l) => l.id)));
      logs.forEach((l) => {
        const existing = drawerRelatedMap[l.id];
        if (!existing || existing.windowMinutes !== relatedWindowMinutes) {
          fetchDrawerRelated(l.id, relatedWindowMinutes);
        }
      });
    }
  };

  const handleCopy = (key: string, text: string) => {
    navigator.clipboard.writeText(text);
    setCopiedKey(key);
    setTimeout(() => setCopiedKey(null), 1800);
  };

  const handleExport = async (fmt: "csv" | "json" | "cef") => {
    try {
      setExportingFmt(fmt);
      const { blob, filename } = await ciamApi.exportAuditLogs(fmt, {
        ...activeFilters,
        page: undefined,
        page_size: undefined,
      });
      triggerBlobDownload(blob, filename);
    } catch (err: any) {
      alert(`ส่งออกไฟล์ ${fmt.toUpperCase()} ล้มเหลว: ${err?.message || err}`);
    } finally {
      setExportingFmt(null);
    }
  };

  const groupedEvents = useMemo(() => {
    const groups: Record<string, { label: string; items: AuditEventDef[] }> = {};
    for (const ev of meta?.event_catalog || []) {
      if (!groups[ev.category]) {
        groups[ev.category] = { label: ev.category_th, items: [] };
      }
      groups[ev.category].items.push(ev);
    }
    return Object.entries(groups);
  }, [meta]);

  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  const hasAnyFilter = Boolean(
    search || sourceFilter || eventIdFilter || categoryFilter || severityFilter || statusFilter || dateFrom || dateTo
  );
  const isHighRiskActive = severityFilter === HIGH_CRITICAL_SEVERITY;
  const isFailedActive = statusFilter === FAILED_ALL_STATUS;
  const isSpokesOnlyActive = sourceFilter === SPOKES_ONLY_SOURCE;
  const logsWithRelatedCount = useMemo(
    () => logs.filter((l) => (l.related_events?.length || 0) > 0).length,
    [logs]
  );

  const renderRelatedTimelineItems = (relItems: RelatedAuditLogItem[], compact = false) => (
    <div className="space-y-1.5">
      {relItems.map((rel) => {
        const relSrc = (rel.source_app_code || "CIAM").toUpperCase();
        return (
          <div
            key={rel.id}
            onClick={(e) => {
              e.stopPropagation();
              setFullscreenLog(rel);
            }}
            className="bg-white hover:bg-indigo-50/70 rounded-md border border-indigo-200/80 px-2.5 py-2 transition cursor-pointer flex flex-col sm:flex-row sm:items-center justify-between gap-2 min-w-0"
            title="คลิกเพื่อเปิดรายละเอียดเหตุการณ์นี้"
          >
            <div className="flex flex-wrap items-center gap-1.5 min-w-0">
              <span
                className={`font-mono text-[10px] font-extrabold px-1.5 py-0.5 rounded border shrink-0 ${
                  rel.time_delta_seconds < 0
                    ? "bg-slate-100 text-slate-700 border-slate-300"
                    : "bg-indigo-100 text-indigo-900 border-indigo-300"
                }`}
              >
                {formatRelativeDelta(rel.time_delta_seconds)}
              </span>
              <span className="font-mono text-[10px] text-slate-500 whitespace-nowrap">
                {formatDateTime(rel.created_at)}
              </span>
              <span
                className={`px-1.5 py-0.5 rounded text-[10px] font-extrabold border shrink-0 ${getSourceBadgeClass(
                  relSrc
                )}`}
              >
                {relSrc}
              </span>
              <span className="font-mono text-[10px] font-black px-1.5 py-0.5 rounded bg-slate-900 text-amber-300 shrink-0">
                {rel.event_id ?? 5999}
              </span>
              <span className="font-bold text-slate-900 text-[11px] truncate max-w-[260px]">
                {rel.event_label_th || rel.action_type}
              </span>
              <span
                className={`px-1.5 py-0.5 rounded text-[9px] font-extrabold border shrink-0 ${getSeverityBadgeClass(
                  rel.severity
                )}`}
              >
                {rel.severity || "INFO"}
              </span>
              <span
                className={`px-1.5 py-0.5 rounded text-[9px] font-extrabold border shrink-0 ${
                  rel.status === "SUCCESS" || rel.status === "COMPLETED"
                    ? "text-emerald-900 bg-emerald-100 border-emerald-300"
                    : rel.status === "QUEUED"
                    ? "text-sky-900 bg-sky-100 border-sky-300"
                    : "text-rose-900 bg-rose-100 border-rose-300"
                }`}
              >
                {rel.status}
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-1.5 text-[10px] shrink-0">
              {!compact && (
                <span className="font-mono text-slate-600 break-all">
                  {rel.actor_username}
                  {rel.target_username && rel.target_username !== rel.actor_username
                    ? ` → ${rel.target_username}`
                    : ""}
                  {rel.ip_address ? ` • ${rel.ip_address}` : ""}
                </span>
              )}
              {(rel.relation_reasons || []).map((reasonTag, idx) => (
                <span
                  key={idx}
                  className="px-1.5 py-0.5 rounded-full bg-indigo-100 text-indigo-800 border border-indigo-200 font-bold"
                >
                  {reasonTag}
                </span>
              ))}
            </div>
          </div>
        );
      })}
    </div>
  );

  const renderInlineRelatedPanel = (log: AuditLogItem) => {
    const relItems = log.related_events || [];
    const relCount = log.related_count ?? relItems.length;
    if (relItems.length === 0) return null;
    return (
      <div className="px-3 sm:px-4 py-2.5 bg-indigo-50/60 border-l-4 border-indigo-400 border-t border-indigo-200/80 space-y-2">
        <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
          <div className="flex items-center gap-1.5 font-extrabold text-indigo-950">
            <Link2 className="w-3.5 h-3.5 text-indigo-600" />
            <span>
              เหตุการณ์ที่เกี่ยวเนื่องกับ Log #{log.id} (±{relatedWindowMinutes >= 60 ? `${relatedWindowMinutes / 60} ชม.` : `${relatedWindowMinutes} นาที`}) — แสดง {relItems.length}
              {relCount > relItems.length ? ` จาก ${relCount}` : ""} รายการ
            </span>
          </div>
          {relCount > relItems.length && (
            <button
              type="button"
              onClick={(e) => {
                e.stopPropagation();
                if (!expandedIds.has(log.id)) {
                  toggleExpandRow(log.id);
                }
              }}
              className="text-indigo-700 hover:text-indigo-900 font-bold underline cursor-pointer"
            >
              ดูทั้งหมดในรายละเอียดแถว
            </button>
          )}
        </div>
        {renderRelatedTimelineItems(relItems)}
      </div>
    );
  };

  const renderExpandedDetails = (log: AuditLogItem) => {
    const parsedDetails = parseLogDetails(log.details);
    const failedApps =
      parsedDetails?.failed_apps ||
      (Array.isArray(parsedDetails?.results) ? parsedDetails.results.filter((r: any) => !r.success) : null);
    const probes = Array.isArray(parsedDetails?.ad_gateway_probes) ? parsedDetails.ad_gateway_probes : null;
    const cefLine = buildCefPreview(log);
    const prettyJson = parsedDetails ? JSON.stringify(parsedDetails, null, 2) : log.details || "";
    const drawerRel = drawerRelatedMap[log.id];
    const pivotIp =
      log.ip_address &&
      !["-", "127.0.0.1", "::1", "localhost", "127.0.0.1 (system)", "system", "n/a", "none"].includes(
        log.ip_address.trim().toLowerCase()
      )
        ? log.ip_address.trim()
        : "";
    const pivotUser = getPivotUser(log.target_username) || getPivotUser(log.actor_username);

    return (
      <div className="p-3 sm:p-4 lg:p-5 bg-slate-50/95 border-t border-b-2 border-blue-200/80 space-y-3.5 min-w-0 max-w-full overflow-hidden">
        {/* Top Action Bar inside Expanded Drawer */}
        <div className="flex flex-wrap items-center justify-between gap-2 pb-3 border-b border-slate-200">
          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span className="font-mono font-extrabold text-slate-700 bg-white px-2 py-0.5 rounded border border-slate-300">
              Log #{log.id}
            </span>
            <span className="font-mono font-extrabold px-2 py-0.5 rounded bg-slate-900 text-amber-300">
              Event ID {log.event_id ?? 5999}
            </span>
            {log.windows_ref && (
              <span className="text-[11px] font-semibold px-2 py-0.5 rounded bg-blue-50 text-blue-800 border border-blue-200">
                {log.windows_ref}
              </span>
            )}
            <span className={`text-[11px] font-bold px-2 py-0.5 rounded border ${getSourceBadgeClass(log.source_app_code)}`}>
              แหล่งที่มา: {log.source_app_name || log.source_app_code || "Central IAM"}
            </span>
            {log.external_event_id && (
              <span className="text-[11px] font-mono px-2 py-0.5 rounded bg-slate-100 text-slate-600 border border-slate-300">
                Ext ID: {log.external_event_id}
              </span>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            <button
              type="button"
              onClick={() => handleCopy(`cef-${log.id}`, cefLine)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-[11px] font-bold bg-white hover:bg-slate-100 text-slate-700 border border-slate-300 transition cursor-pointer"
            >
              {copiedKey === `cef-${log.id}` ? <Check className="w-3 h-3 text-emerald-600" /> : <FileCode className="w-3 h-3" />}
              <span>{copiedKey === `cef-${log.id}` ? "คัดลอก CEF แล้ว" : "คัดลอก CEF"}</span>
            </button>
            <button
              type="button"
              onClick={() => handleCopy(`json-${log.id}`, prettyJson || "{}")}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-[11px] font-bold bg-white hover:bg-slate-100 text-slate-700 border border-slate-300 transition cursor-pointer"
            >
              {copiedKey === `json-${log.id}` ? <Check className="w-3 h-3 text-emerald-600" /> : <Copy className="w-3 h-3" />}
              <span>{copiedKey === `json-${log.id}` ? "คัดลอก JSON แล้ว" : "คัดลอก JSON"}</span>
            </button>
            <button
              type="button"
              onClick={() => setFullscreenLog(log)}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded text-[11px] font-bold bg-slate-900 hover:bg-slate-800 text-white transition cursor-pointer"
            >
              <Maximize2 className="w-3 h-3" />
              <span>เต็มจอ</span>
            </button>
          </div>
        </div>

        {/* Metadata Grid */}
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-2.5 text-xs">
          <div className="bg-white p-2.5 rounded-lg border border-slate-200 min-w-0">
            <span className="text-[10px] font-bold text-slate-500 uppercase block">ผู้ดำเนินการ (Actor)</span>
            <span className="font-mono font-bold text-slate-900 break-words">{log.actor_username}</span>
          </div>
          <div className="bg-white p-2.5 rounded-lg border border-slate-200 min-w-0">
            <span className="text-[10px] font-bold text-slate-500 uppercase block">เป้าหมาย (Target)</span>
            <span className="font-mono font-bold text-blue-700 break-words">{log.target_username}</span>
          </div>
          <div className="bg-white p-2.5 rounded-lg border border-slate-200 min-w-0">
            <span className="text-[10px] font-bold text-slate-500 uppercase block">IP Address</span>
            <span className="font-mono font-bold text-slate-900 break-words">{log.ip_address || "N/A"}</span>
          </div>
          <div className="bg-white p-2.5 rounded-lg border border-slate-200 min-w-0">
            <span className="text-[10px] font-bold text-slate-500 uppercase block">หมวดหมู่ / โหมด</span>
            <span className="font-mono font-bold text-slate-800 break-words">
              {log.event_category || "GENERAL"} • {log.execution_mode}
            </span>
          </div>
          <div className="bg-white p-2.5 rounded-lg border border-slate-200 min-w-0">
            <span className="text-[10px] font-bold text-slate-500 uppercase block">ระบบที่ได้รับผล</span>
            <span className="font-mono font-bold text-slate-800 uppercase break-words">{log.affected_app_code || "ALL"}</span>
          </div>
          <div className="bg-white p-2.5 rounded-lg border border-slate-200 min-w-0">
            <span className="text-[10px] font-bold text-slate-500 uppercase block">การเปลี่ยนสถานะ</span>
            <span className="font-mono font-bold text-slate-800 break-words">
              {log.previous_status || log.new_status
                ? `${log.previous_status || "-"} → ${log.new_status || "-"}`
                : "-"}
            </span>
          </div>
          <div className="bg-white p-2.5 rounded-lg border border-slate-200 sm:col-span-2 min-w-0">
            <span className="text-[10px] font-bold text-slate-500 uppercase block">User-Agent / Client</span>
            <span className="font-mono text-[11px] text-slate-700 break-all">{log.user_agent || "-"}</span>
          </div>
        </div>

        {/* Full Reason */}
        <div className="bg-white p-3 rounded-lg border border-slate-200">
          <div className="flex items-center gap-1.5 text-[11px] font-bold text-slate-600 mb-1">
            <Info className="w-3.5 h-3.5 text-blue-600" />
            <span>รายละเอียด / เหตุผลฉบับเต็ม (Reason)</span>
          </div>
          <div className="text-xs text-slate-900 font-medium leading-relaxed whitespace-pre-wrap break-words">
            {log.reason || "ไม่มีข้อความเหตุผลเพิ่มเติม"}
          </div>
        </div>

        {/* Smart Renderer: Failed Spokes */}
        {failedApps && Array.isArray(failedApps) && failedApps.length > 0 && (
          <div className="bg-rose-50 rounded-lg border border-rose-300 overflow-hidden">
            <div className="px-3.5 py-2 bg-rose-100 border-b border-rose-200 flex items-center gap-2 text-xs font-extrabold text-rose-950">
              <AlertTriangle className="w-4 h-4 text-rose-700" />
              <span>ระบบที่ซิงก์ล้มเหลว ({failedApps.length} ระบบ)</span>
            </div>
            <div className="p-3 grid grid-cols-1 md:grid-cols-2 gap-2">
              {failedApps.map((f: any, idx: number) => (
                <div key={idx} className="bg-white p-2.5 rounded border border-rose-200 text-xs">
                  <div className="font-bold text-slate-900">
                    {f.app_name || f.app_code}{" "}
                    <code className="text-[10px] bg-slate-100 px-1 rounded">{f.app_code}</code>
                  </div>
                  <div className="text-rose-800 font-mono text-[11px] mt-1 break-words">
                    {f.error || "Connection / Timeout Error"}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Smart Renderer: Daily Email Digest */}
        {(log.action_type === "DAILY_EMAIL_DIGEST" || log.affected_app_code === "CIAM_MAILER") && parsedDetails && (
          <div className="bg-indigo-50/70 rounded-lg border border-indigo-200 p-3 space-y-2">
            <div className="flex items-center gap-2 text-xs font-extrabold text-indigo-950">
              <Mail className="w-4 h-4 text-indigo-700" />
              <span>สรุปการส่ง Daily Security Digest</span>
            </div>
            <div className="grid grid-cols-2 sm:grid-cols-4 gap-2 text-xs">
              <div className="bg-white p-2 rounded border border-indigo-100">
                <span className="text-[10px] text-slate-500 block">SMTP</span>
                <span className="font-mono font-bold text-slate-800">{parsedDetails.smtp_host || "-"}</span>
              </div>
              <div className="bg-white p-2 rounded border border-indigo-100">
                <span className="text-[10px] text-slate-500 block">ผู้รับ</span>
                <span className="font-mono font-bold text-indigo-700">
                  {parsedDetails.recipients?.length || parsedDetails.recipients_count || 0} อีเมล
                </span>
              </div>
              <div className="bg-white p-2 rounded border border-indigo-100">
                <span className="text-[10px] text-slate-500 block">Risk Level</span>
                <span className="font-mono font-bold text-slate-800">{parsedDetails.risk_level || "-"}</span>
              </div>
              <div className="bg-white p-2 rounded border border-indigo-100">
                <span className="text-[10px] text-slate-500 block">บัญชีผี</span>
                <span className="font-mono font-bold text-rose-700">{parsedDetails.ghost_count ?? 0}</span>
              </div>
            </div>
          </div>
        )}

        {/* Smart Renderer: AD Gateway Probes */}
        {probes && probes.length > 0 && (
          <div className="bg-blue-50/60 rounded-lg border border-blue-200 overflow-hidden">
            <div className="px-3.5 py-2 bg-blue-100/80 border-b border-blue-200 flex items-center gap-2 text-xs font-extrabold text-blue-950">
              <Server className="w-4 h-4 text-blue-700" />
              <span>ผลการตอบกลับจาก AD Sync Agent ({probes.length} ครั้ง)</span>
            </div>
            <div className="p-3 space-y-2">
              {probes.map((probe: any, idx: number) => (
                <div key={idx} className="bg-white p-2.5 rounded border border-blue-200 text-xs space-y-1.5">
                  <div className="flex flex-wrap items-center justify-between gap-2 font-mono text-[11px]">
                    <span className="font-bold text-slate-800">
                      #{idx + 1} App {probe.app_id} • {probe.url}
                    </span>
                    <span
                      className={`px-1.5 py-0.5 rounded font-bold ${
                        probe.status_code === 200 ? "bg-emerald-100 text-emerald-900" : "bg-rose-100 text-rose-900"
                      }`}
                    >
                      {probe.status_code ? `HTTP ${probe.status_code}` : "CONNECTION FAILED"}
                    </span>
                  </div>
                  <pre className="p-2 bg-slate-950 text-emerald-400 font-mono text-[11px] rounded overflow-x-auto whitespace-pre-wrap break-all">
                    {probe.response || probe.error || "ไม่มีเนื้อหาตอบกลับ"}
                  </pre>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Structured Details + Raw JSON */}
        {log.details && (
          <div className="bg-white rounded-lg border border-slate-200 overflow-hidden">
            <div className="px-3.5 py-2 bg-slate-100 border-b border-slate-200 flex items-center gap-2 text-[11px] font-bold text-slate-700">
              <Terminal className="w-3.5 h-3.5" />
              <span>ข้อมูลรายละเอียดทางเทคนิค (Details / JSON — Secrets Redacted)</span>
            </div>
            <pre className="p-3 bg-slate-950 text-slate-200 font-mono text-[11px] leading-relaxed overflow-x-auto whitespace-pre-wrap break-all max-h-64">
              {prettyJson}
            </pre>
          </div>
        )}

        {/* Smart Renderer: Telegram Per-Channel Deliveries */}
        {Array.isArray(parsedDetails?.deliveries) && parsedDetails.deliveries.length > 0 && (
          <div className="bg-white rounded-lg border border-sky-200 overflow-hidden">
            <div className="px-3.5 py-2 bg-sky-50 border-b border-sky-200 flex items-center justify-between text-xs font-extrabold text-sky-950">
              <span>ผลการจัดส่ง Telegram รายช่องทาง</span>
              <span className="font-mono text-[11px]">
                {parsedDetails.success_deliveries ?? 0}/{parsedDetails.recipients_count ?? parsedDetails.deliveries.length}
              </span>
            </div>
            <div className="p-3 grid grid-cols-1 md:grid-cols-2 gap-2">
              {parsedDetails.deliveries.map((d: any, idx: number) => (
                <div
                  key={idx}
                  className={`p-2.5 rounded border text-xs min-w-0 ${
                    d.success ? "bg-emerald-50/70 border-emerald-200" : "bg-rose-50/80 border-rose-200"
                  }`}
                >
                  <div className="flex items-center justify-between gap-2">
                    <span className="font-mono font-bold text-slate-900 break-all">Chat ID: {d.chat_id}</span>
                    <span
                      className={`px-1.5 py-0.5 rounded text-[10px] font-extrabold shrink-0 ${
                        d.success ? "bg-emerald-200 text-emerald-950" : "bg-rose-200 text-rose-950"
                      }`}
                    >
                      {d.success ? "สำเร็จ" : "ล้มเหลว"}
                    </span>
                  </div>
                  <div className="font-mono text-[11px] text-slate-700 mt-1 break-words">{d.message}</div>
                </div>
              ))}
            </div>
          </div>
        )}

        {/* Smart Renderer: Deep-Dive Correlated Related Events */}
        <div className="bg-indigo-50/50 rounded-lg border border-indigo-200 overflow-hidden">
          <div className="px-3.5 py-2 bg-indigo-100/80 border-b border-indigo-200 flex flex-wrap items-center justify-between gap-2 text-xs">
            <div className="flex items-center gap-1.5 font-extrabold text-indigo-950">
              <Link2 className="w-4 h-4 text-indigo-700" />
              <span>
                เหตุการณ์ที่เกี่ยวเนื่อง (
                {(drawerRel?.windowMinutes ?? relatedWindowMinutes) >= 60
                  ? `±${(drawerRel?.windowMinutes ?? relatedWindowMinutes) / 60} ชม.`
                  : `±${drawerRel?.windowMinutes ?? relatedWindowMinutes} นาที`}
                )
              </span>
              {drawerRel?.data && (
                <span className="px-1.5 py-0.5 rounded-full bg-indigo-700 text-white text-[10px] font-mono">
                  {drawerRel.data.total_related}
                </span>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <select
                value={drawerRel?.windowMinutes ?? relatedWindowMinutes}
                onChange={(e) => fetchDrawerRelated(log.id, Number(e.target.value))}
                className="px-2 py-0.5 bg-white border border-indigo-300 rounded text-[11px] font-bold text-indigo-900 focus:outline-none"
                aria-label="ช่วงเวลาเหตุการณ์ที่เกี่ยวเนื่อง"
              >
                {RELATED_WINDOW_OPTIONS.map((opt) => (
                  <option key={opt.value} value={opt.value}>
                    {opt.label}
                  </option>
                ))}
              </select>
              {pivotIp && (
                <button
                  type="button"
                  onClick={() => handlePivotSearch(pivotIp)}
                  className="px-2 py-0.5 rounded bg-white hover:bg-indigo-50 border border-indigo-300 text-[10px] font-bold text-indigo-800 cursor-pointer"
                >
                  ค้นหา IP นี้
                </button>
              )}
              {pivotUser && (
                <button
                  type="button"
                  onClick={() => handlePivotSearch(pivotUser)}
                  className="px-2 py-0.5 rounded bg-white hover:bg-indigo-50 border border-indigo-300 text-[10px] font-bold text-indigo-800 cursor-pointer"
                >
                  ค้นหาผู้ใช้นี้
                </button>
              )}
              <button
                type="button"
                onClick={() => fetchDrawerRelated(log.id, drawerRel?.windowMinutes ?? relatedWindowMinutes)}
                className="px-2 py-0.5 rounded bg-indigo-600 hover:bg-indigo-700 text-white text-[10px] font-bold cursor-pointer"
              >
                {drawerRel?.loading ? "กำลังโหลด..." : "รีเฟรช"}
              </button>
            </div>
          </div>

          <div className="p-3 space-y-2">
            {drawerRel?.data?.correlation_criteria && drawerRel.data.correlation_criteria.length > 0 && (
              <div className="flex flex-wrap items-center gap-1.5 text-[10px]">
                <span className="font-bold text-indigo-800">เกณฑ์เชื่อมโยง:</span>
                {drawerRel.data.correlation_criteria.map((c, idx) => (
                  <span
                    key={idx}
                    className="px-1.5 py-0.5 rounded bg-white border border-indigo-200 font-mono text-indigo-900"
                  >
                    {c}
                  </span>
                ))}
              </div>
            )}

            {drawerRel?.loading ? (
              <div className="text-xs text-indigo-700 font-semibold py-2">กำลังค้นหาเหตุการณ์ที่เกี่ยวเนื่อง...</div>
            ) : drawerRel?.error ? (
              <div className="text-xs text-rose-700 font-semibold py-2">{drawerRel.error}</div>
            ) : !drawerRel ? (
              <div className="flex items-center justify-between gap-2 text-xs text-indigo-800">
                <span>กดเพื่อดึงเหตุการณ์ก่อน/หลังที่เกิดจาก IP, บัญชี หรือระบบเดียวกัน</span>
                <button
                  type="button"
                  onClick={() => fetchDrawerRelated(log.id, relatedWindowMinutes)}
                  className="px-2.5 py-1 rounded bg-indigo-600 hover:bg-indigo-700 text-white font-bold text-[11px] cursor-pointer"
                >
                  โหลดเหตุการณ์ที่เกี่ยวเนื่อง
                </button>
              </div>
            ) : drawerRel.data && drawerRel.data.related_events.length > 0 ? (
              renderRelatedTimelineItems(drawerRel.data.related_events)
            ) : (
              <div className="text-xs text-slate-600 py-1">
                ไม่พบเหตุการณ์ที่เกี่ยวเนื่องในช่วงเวลาที่เลือก — ลองขยายช่วงเวลาเป็น ±2 ชม. หรือ ±24 ชม.
              </div>
            )}
          </div>
        </div>

        {/* CEF Preview line */}
        <div className="bg-slate-900 text-sky-300 font-mono text-[10px] px-3 py-2 rounded-md whitespace-pre-wrap break-all border border-slate-800">
          <span className="text-slate-400 mr-2 font-bold">SIEM CEF:</span>
          {cefLine}
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-4 min-w-0 max-w-full">
      {/* Header */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-3 pb-3 border-b-2 border-slate-300">
        <div>
          <div className="flex flex-wrap items-center gap-2.5">
            <h1 className="text-2xl sm:text-3xl font-extrabold tracking-tight text-slate-900">
              ประวัติการใช้งานและตรวจสอบกลาง
            </h1>
            <span className="px-2.5 py-0.5 text-xs font-bold bg-emerald-100 text-emerald-900 border border-emerald-300 rounded-full">
              ISO 27001
            </span>
            <span className="px-2.5 py-0.5 text-xs font-mono font-bold bg-blue-100 text-blue-900 border border-blue-300 rounded-full">
              Spec v2.20.0 • Event ID
            </span>
          </div>
          <p className="text-xs sm:text-sm text-slate-600 font-medium mt-1">
            รวมศูนย์ Log จาก Central IAM และระบบลูก (Spoke Apps) พร้อมรหัสเหตุการณ์มาตรฐาน Windows-aligned Event ID และส่งต่อ SIEM ได้
          </p>
        </div>

        {/* Actions */}
        <div className="flex flex-wrap items-center gap-2">
          {isSystemAdmin && (
            <Link
              href="/settings#siem-forwarding"
              className="flex items-center gap-1.5 px-3 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-md text-xs font-bold transition shadow-xs"
            >
              <Radio className="w-3.5 h-3.5 text-sky-400" />
              <span>ตั้งค่า SIEM / Syslog</span>
            </Link>
          )}
          <button
            type="button"
            onClick={() => handleExport("csv")}
            disabled={exportingFmt !== null}
            className="flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-100 text-slate-900 border-2 border-slate-300 rounded-md text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
          >
            <FileSpreadsheet className="w-3.5 h-3.5 text-emerald-700" />
            <span>{exportingFmt === "csv" ? "กำลังส่งออก..." : "CSV"}</span>
          </button>
          <button
            type="button"
            onClick={() => handleExport("json")}
            disabled={exportingFmt !== null}
            className="flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-100 text-slate-900 border-2 border-slate-300 rounded-md text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
          >
            <FileJson className="w-3.5 h-3.5 text-blue-700" />
            <span>{exportingFmt === "json" ? "..." : "JSON (ECS)"}</span>
          </button>
          <button
            type="button"
            onClick={() => handleExport("cef")}
            disabled={exportingFmt !== null}
            className="flex items-center gap-1.5 px-3 py-2 bg-white hover:bg-slate-100 text-slate-900 border-2 border-slate-300 rounded-md text-xs font-bold transition shadow-xs cursor-pointer disabled:opacity-50"
          >
            <FileCode className="w-3.5 h-3.5 text-indigo-700" />
            <span>{exportingFmt === "cef" ? "..." : "CEF (SIEM)"}</span>
          </button>
        </div>
      </div>

      {/* KPI Summary Strip (Clickable Filter Cards) */}
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3">
        <button
          type="button"
          onClick={handleKpiAllClick}
          className={`text-left bg-white rounded-lg border-2 px-4 py-3 shadow-2xs flex items-center justify-between transition cursor-pointer hover:shadow-sm ${
            !isHighRiskActive && !isFailedActive && !isSpokesOnlyActive
              ? "border-blue-400 ring-1 ring-blue-200 bg-blue-50/30"
              : "border-slate-200 hover:border-blue-300"
          }`}
        >
          <div className="min-w-0">
            <div className="text-[11px] font-bold text-slate-500 uppercase">รายการที่ตรงเงื่อนไข</div>
            <div className="text-2xl font-black text-slate-900 mt-0.5">{summary.total.toLocaleString()}</div>
            <div className="text-[10px] font-semibold text-slate-500 mt-0.5">
              {isHighRiskActive || isFailedActive || isSpokesOnlyActive
                ? "คลิกเพื่อล้างตัวกรอง KPI"
                : "แสดงทั้งหมดตามเงื่อนไข"}
            </div>
          </div>
          <Layers className="w-7 h-7 text-blue-500/80 shrink-0" />
        </button>

        <button
          type="button"
          onClick={handleKpiHighRiskClick}
          className={`text-left rounded-lg border-2 px-4 py-3 shadow-2xs flex items-center justify-between transition cursor-pointer hover:shadow-sm ${
            isHighRiskActive
              ? "bg-rose-50 border-rose-500 ring-2 ring-rose-300"
              : "bg-white border-rose-200 hover:border-rose-400 hover:bg-rose-50/40"
          }`}
        >
          <div className="min-w-0">
            <div className="text-[11px] font-bold text-rose-700 uppercase">ความเสี่ยงสูง / วิกฤต</div>
            <div className="text-2xl font-black text-rose-700 mt-0.5">
              {summary.critical_high_count.toLocaleString()}
            </div>
            <div className="text-[10px] font-bold text-rose-600/90 mt-0.5">
              {isHighRiskActive ? "กำลังกรอง • คลิกอีกครั้งเพื่อยกเลิก" : "คลิกกรอง + ดูเหตุการณ์เกี่ยวเนื่อง"}
            </div>
          </div>
          <ShieldAlert className="w-7 h-7 text-rose-500/80 shrink-0" />
        </button>

        <button
          type="button"
          onClick={handleKpiFailedClick}
          className={`text-left rounded-lg border-2 px-4 py-3 shadow-2xs flex items-center justify-between transition cursor-pointer hover:shadow-sm ${
            isFailedActive
              ? "bg-amber-50 border-amber-500 ring-2 ring-amber-300"
              : "bg-white border-amber-200 hover:border-amber-400 hover:bg-amber-50/40"
          }`}
        >
          <div className="min-w-0">
            <div className="text-[11px] font-bold text-amber-800 uppercase">สถานะล้มเหลว (FAILED)</div>
            <div className="text-2xl font-black text-amber-700 mt-0.5">{summary.failed_count.toLocaleString()}</div>
            <div className="text-[10px] font-bold text-amber-700/90 mt-0.5">
              {isFailedActive ? "กำลังกรอง • คลิกอีกครั้งเพื่อยกเลิก" : "คลิกกรอง + ดูเหตุการณ์เกี่ยวเนื่อง"}
            </div>
          </div>
          <AlertTriangle className="w-7 h-7 text-amber-500/80 shrink-0" />
        </button>

        <button
          type="button"
          onClick={handleKpiSpokeClick}
          className={`text-left rounded-lg border-2 px-4 py-3 shadow-2xs flex items-center justify-between transition cursor-pointer hover:shadow-sm ${
            isSpokesOnlyActive
              ? "bg-teal-50 border-teal-500 ring-2 ring-teal-300"
              : "bg-white border-teal-200 hover:border-teal-400 hover:bg-teal-50/40"
          }`}
        >
          <div className="min-w-0">
            <div className="text-[11px] font-bold text-teal-800 uppercase">Log จากระบบลูก (Spoke)</div>
            <div className="text-2xl font-black text-teal-700 mt-0.5">
              {summary.spoke_events_count.toLocaleString()}
            </div>
            <div className="text-[10px] font-bold text-teal-700/90 mt-0.5">
              {isSpokesOnlyActive ? "กำลังกรองเฉพาะ Spokes • คลิกยกเลิก" : "คลิกดูเฉพาะ Log ระบบลูก"}
            </div>
          </div>
          <Server className="w-7 h-7 text-teal-500/80 shrink-0" />
        </button>
      </div>

      {/* Filter Bar */}
      <div className="bg-white p-4 rounded-lg border-2 border-slate-300 shadow-xs space-y-3">
        <form onSubmit={handleSearchSubmit} className="space-y-3">
          <div className="flex flex-col md:flex-row gap-2.5">
            <div className="relative flex-1">
              <Search className="w-4 h-4 text-slate-500 absolute left-3 top-1/2 -translate-y-1/2" />
              <input
                type="text"
                placeholder="ค้นหา Actor, Target, IP, เหตุผล, Spoke หรือพิมพ์เลข Event ID เช่น 4624..."
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                className="w-full pl-9 pr-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs sm:text-sm text-slate-900 font-medium placeholder:text-slate-400 focus:outline-none focus:border-blue-600"
              />
            </div>

            <button
              type="submit"
              className="inline-flex items-center justify-center gap-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-md text-xs font-bold transition shadow-xs cursor-pointer"
            >
              <Filter className="w-3.5 h-3.5" />
              <span>ค้นหา / กรอง</span>
            </button>

            {hasAnyFilter && (
              <button
                type="button"
                onClick={handleClearFilters}
                className="inline-flex items-center justify-center gap-1 px-3 py-2 bg-slate-100 hover:bg-slate-200 text-slate-700 rounded-md text-xs font-bold transition cursor-pointer"
              >
                <RotateCcw className="w-3.5 h-3.5" />
                <span>ล้างตัวกรอง</span>
              </button>
            )}
          </div>

          {/* Multi-dimension dropdowns */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6 gap-2 min-w-0">
            {/* Source App (Spoke) */}
            <select
              value={sourceFilter}
              onChange={(e) => {
                setSourceFilter(e.target.value);
                setPage(1);
              }}
              className="w-full min-w-0 px-2.5 py-2 bg-white border border-slate-300 rounded-md text-xs font-bold text-slate-800 focus:outline-none focus:border-blue-600"
              aria-label="แหล่งที่มาของ Log"
            >
              <option value="">ทุกแหล่งที่มา (CIAM + Spokes)</option>
              <option value={SPOKES_ONLY_SOURCE}>🧩 เฉพาะระบบลูกทั้งหมด (Spokes Only)</option>
              {(meta?.sources || [{ code: "CIAM", name: "Central IAM (IdP)", is_ciam: true }]).map((s) => (
                <option key={s.code} value={s.code}>
                  {s.is_ciam ? `🏛️ ${s.code} — ${s.name}` : `🧩 ${s.code} — ${s.name}`}
                </option>
              ))}
            </select>

            {/* Event ID */}
            <select
              value={eventIdFilter}
              onChange={(e) => {
                setEventIdFilter(e.target.value);
                setPage(1);
              }}
              className="w-full min-w-0 px-2.5 py-2 bg-white border border-slate-300 rounded-md text-xs font-bold text-slate-800 focus:outline-none focus:border-blue-600 xl:col-span-2"
              aria-label="รหัสเหตุการณ์ Event ID"
            >
              <option value="">ทุก Event ID (ทั้งหมด)</option>
              {groupedEvents.map(([cat, grp]) => (
                <optgroup key={cat} label={`${cat} — ${grp.label}`}>
                  {grp.items.map((ev) => (
                    <option key={ev.event_id} value={String(ev.event_id)}>
                      {ev.event_id} — {ev.label_th}
                    </option>
                  ))}
                </optgroup>
              ))}
            </select>

            {/* Category */}
            <select
              value={categoryFilter}
              onChange={(e) => {
                setCategoryFilter(e.target.value);
                setPage(1);
              }}
              className="w-full min-w-0 px-2.5 py-2 bg-white border border-slate-300 rounded-md text-xs font-bold text-slate-800 focus:outline-none focus:border-blue-600"
              aria-label="หมวดหมู่เหตุการณ์"
            >
              <option value="">ทุกหมวดหมู่</option>
              {(meta?.categories || []).map((c) => (
                <option key={c.code} value={c.code}>
                  {c.label_th}
                </option>
              ))}
            </select>

            {/* Severity */}
            <select
              value={severityFilter}
              onChange={(e) => {
                setSeverityFilter(e.target.value);
                setPage(1);
              }}
              className="w-full min-w-0 px-2.5 py-2 bg-white border border-slate-300 rounded-md text-xs font-bold text-slate-800 focus:outline-none focus:border-blue-600"
              aria-label="ระดับความรุนแรง"
            >
              <option value="">ทุกระดับความรุนแรง</option>
              <option value={HIGH_CRITICAL_SEVERITY}>HIGH + CRITICAL (ความเสี่ยงสูง / วิกฤต)</option>
              <option value="CRITICAL">CRITICAL (วิกฤต)</option>
              <option value="HIGH">HIGH (สูง)</option>
              <option value="MEDIUM">MEDIUM (ปานกลาง)</option>
              <option value="LOW">LOW (ต่ำ)</option>
              <option value="INFO">INFO (ข้อมูลทั่วไป)</option>
            </select>

            {/* Status */}
            <select
              value={statusFilter}
              onChange={(e) => {
                setStatusFilter(e.target.value);
                setPage(1);
              }}
              className="w-full min-w-0 px-2.5 py-2 bg-white border border-slate-300 rounded-md text-xs font-bold text-slate-800 focus:outline-none focus:border-blue-600"
              aria-label="สถานะผลลัพธ์"
            >
              <option value="">ทุกสถานะ</option>
              <option value={FAILED_ALL_STATUS}>ล้มเหลวทั้งหมด (FAILED / PARTIAL / ERROR)</option>
              <option value="SUCCESS">สำเร็จ (SUCCESS)</option>
              <option value="FAILED">ล้มเหลว (FAILED)</option>
              <option value="PARTIAL_FAILED">ล้มเหลวบางส่วน</option>
              <option value="QUEUED">รอดำเนินการ (QUEUED)</option>
            </select>
          </div>

          {/* Quick Event ID Pills + Date Range */}
          <div className="flex flex-col xl:flex-row xl:items-center xl:justify-between gap-2.5 pt-1 border-t border-slate-200">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[11px] font-bold text-slate-500 mr-1">กรองด่วน:</span>
              {QUICK_EVENT_PILLS.map((pill) => {
                const isSelected = eventIdFilter === String(pill.eventId);
                return (
                  <button
                    key={pill.eventId}
                    type="button"
                    onClick={() => {
                      setEventIdFilter(isSelected ? "" : String(pill.eventId));
                      setPage(1);
                    }}
                    className={`px-2 py-0.5 rounded-full text-[11px] font-mono font-bold border transition cursor-pointer ${
                      isSelected
                        ? "bg-slate-900 text-amber-300 border-slate-900 shadow-2xs"
                        : "bg-slate-50 hover:bg-slate-100 text-slate-700 border-slate-300"
                    }`}
                  >
                    {pill.label}
                  </button>
                );
              })}
            </div>

            <div className="flex flex-wrap items-center gap-2 text-xs">
              <div className="flex items-center gap-1 text-slate-600 font-semibold">
                <span>ตั้งแต่:</span>
                <DateInputDMY
                  value={dateFrom}
                  onChange={(iso) => {
                    setDateFrom(iso);
                    setPage(1);
                  }}
                  ariaLabel="วันที่เริ่มต้น (dd/mm/yyyy)"
                />
              </div>
              <div className="flex items-center gap-1 text-slate-600 font-semibold">
                <span>ถึง:</span>
                <DateInputDMY
                  value={dateTo}
                  onChange={(iso) => {
                    setDateTo(iso);
                    setPage(1);
                  }}
                  ariaLabel="วันที่สิ้นสุด (dd/mm/yyyy)"
                />
              </div>
              <button
                type="button"
                onClick={handleExpandCollapseAll}
                className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-slate-100 hover:bg-slate-200 border border-slate-300 text-slate-700 text-[11px] font-bold cursor-pointer"
              >
                <ChevronsUpDown className="w-3 h-3" />
                <span>{expandedIds.size > 0 ? "ย่อทั้งหมด" : "ขยายทั้งหมด"}</span>
              </button>
            </div>
          </div>
        </form>
      </div>

      {/* Active KPI Filter & Related Events Control Strip */}
      {(isHighRiskActive || isFailedActive || isSpokesOnlyActive || includeRelated) && (
        <div className="bg-indigo-50/90 border-2 border-indigo-200 rounded-lg px-4 py-2.5 flex flex-col md:flex-row md:items-center md:justify-between gap-2 text-xs">
          <div className="flex flex-wrap items-center gap-2">
            {isHighRiskActive && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-rose-600 text-white font-bold">
                <ShieldAlert className="w-3 h-3" />
                กรอง: ความเสี่ยงสูง / วิกฤต (HIGH + CRITICAL)
              </span>
            )}
            {isFailedActive && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-amber-600 text-white font-bold">
                <AlertTriangle className="w-3 h-3" />
                กรอง: สถานะล้มเหลว (FAILED / PARTIAL / ERROR)
              </span>
            )}
            {isSpokesOnlyActive && (
              <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-teal-700 text-white font-bold">
                <Server className="w-3 h-3" />
                กรอง: เฉพาะ Log ระบบลูก (Spokes)
              </span>
            )}
            <label className="inline-flex items-center gap-1.5 font-bold text-indigo-950 cursor-pointer ml-1">
              <input
                type="checkbox"
                checked={includeRelated}
                onChange={(e) => {
                  setIncludeRelated(e.target.checked);
                  if (!e.target.checked) setExpandedRelatedIds(new Set());
                }}
                className="w-3.5 h-3.5 accent-indigo-600"
              />
              <Link2 className="w-3.5 h-3.5 text-indigo-600" />
              <span>แสดง Event ที่เกี่ยวเนื่อง</span>
            </label>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            {includeRelated && (
              <>
                <div className="inline-flex items-center gap-1 text-indigo-900 font-semibold">
                  <Clock className="w-3.5 h-3.5 text-indigo-600" />
                  <span>ช่วงเวลา:</span>
                  <select
                    value={relatedWindowMinutes}
                    onChange={(e) => setRelatedWindowMinutes(Number(e.target.value))}
                    className="px-2 py-0.5 bg-white border border-indigo-300 rounded text-xs font-bold text-indigo-900 focus:outline-none"
                    aria-label="ช่วงเวลาค้นหาเหตุการณ์เกี่ยวเนื่อง"
                  >
                    {RELATED_WINDOW_OPTIONS.map((opt) => (
                      <option key={opt.value} value={opt.value}>
                        {opt.label}
                      </option>
                    ))}
                  </select>
                </div>
                {logsWithRelatedCount > 0 && (
                  <button
                    type="button"
                    onClick={handleExpandCollapseAllRelated}
                    className="px-2.5 py-1 rounded bg-white hover:bg-indigo-100 border border-indigo-300 text-indigo-800 text-[11px] font-bold cursor-pointer"
                  >
                    {expandedRelatedIds.size > 0
                      ? "ซ่อนเหตุการณ์ที่เกี่ยวเนื่องทั้งหมด"
                      : `เปิดดูที่เกี่ยวเนื่องทั้งหมด (${logsWithRelatedCount})`}
                  </button>
                )}
              </>
            )}
          </div>
        </div>
      )}

      {/* Expandable Audit List (Responsive: Cards on Mobile/Tablet, Compact Table on Desktop) */}
      <div className="bg-white rounded-lg border-2 border-slate-300 shadow-sm overflow-hidden min-w-0 max-w-full">
        {/* Mobile & Tablet Card View (< lg) */}
        <div className="lg:hidden divide-y divide-slate-200">
          {loading ? (
            <div className="py-12 text-center text-slate-500 font-semibold text-sm">
              กำลังโหลดประวัติการตรวจสอบ...
            </div>
          ) : logs.length === 0 ? (
            <div className="py-12 text-center text-slate-500 font-semibold text-sm">
              ไม่พบรายการประวัติที่ตรงตามเงื่อนไข
            </div>
          ) : (
            logs.map((log) => {
              const isExpanded = expandedIds.has(log.id);
              const srcCode = (log.source_app_code || "CIAM").toUpperCase();
              return (
                <div key={log.id} className={isExpanded ? "bg-blue-50/40" : "bg-white"}>
                  <div
                    onClick={() => toggleExpandRow(log.id)}
                    className="p-3.5 space-y-2 cursor-pointer hover:bg-blue-50/40 transition-colors"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div className="flex flex-wrap items-center gap-1.5">
                        {isExpanded ? (
                          <ChevronDown className="w-4 h-4 text-blue-700 shrink-0" />
                        ) : (
                          <ChevronRight className="w-4 h-4 text-slate-500 shrink-0" />
                        )}
                        <span className="font-mono text-[11px] font-black px-1.5 py-0.5 rounded bg-slate-900 text-amber-300">
                          {log.event_id ?? 5999}
                        </span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-extrabold border ${getSourceBadgeClass(
                            srcCode
                          )}`}
                        >
                          {srcCode}
                        </span>
                        <span
                          className={`px-1.5 py-0.5 rounded text-[10px] font-extrabold border ${getSeverityBadgeClass(
                            log.severity
                          )}`}
                        >
                          {log.severity || "INFO"}
                        </span>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-extrabold border ${
                          log.status === "SUCCESS" || log.status === "COMPLETED"
                            ? "text-emerald-900 bg-emerald-100 border-emerald-300"
                            : log.status === "QUEUED"
                            ? "text-sky-900 bg-sky-100 border-sky-300"
                            : "text-rose-900 bg-rose-100 border-rose-300"
                        }`}
                      >
                        {log.status}
                      </span>
                    </div>

                    <div>
                      <div className="font-bold text-slate-900 text-xs leading-snug">
                        {log.event_label_th || log.action_type}
                      </div>
                      <div className="font-mono text-[10px] text-slate-500">{log.action_type}</div>
                    </div>

                    <div className="flex flex-wrap items-center justify-between gap-x-3 gap-y-1 text-[11px]">
                      <div className="text-slate-800 font-semibold break-all">
                        {log.actor_username}
                        {log.target_username && log.target_username !== log.actor_username && (
                          <>
                            <span className="text-slate-400 font-normal"> → </span>
                            <span className="font-mono text-blue-700">{log.target_username}</span>
                          </>
                        )}
                      </div>
                      <div className="font-mono text-[10px] text-slate-500">
                        {formatDateTime(log.created_at)}
                        {log.ip_address ? ` • ${log.ip_address}` : ""}
                      </div>
                    </div>

                    {log.reason && (
                      <div className="text-[11px] text-slate-600 line-clamp-2 break-words">
                        {log.reason}
                      </div>
                    )}

                    {includeRelated && (log.related_events?.length || 0) > 0 && (
                      <button
                        type="button"
                        onClick={(e) => toggleRelatedSubPanel(log.id, e)}
                        className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-100 hover:bg-indigo-200 border border-indigo-300 text-[10px] font-extrabold text-indigo-900 cursor-pointer"
                      >
                        <Link2 className="w-3 h-3" />
                        <span>
                          เกี่ยวเนื่อง {log.related_count ?? log.related_events?.length} รายการ{" "}
                          {expandedRelatedIds.has(log.id) ? "(ซ่อน)" : "(แสดง)"}
                        </span>
                      </button>
                    )}
                  </div>
                  {includeRelated && expandedRelatedIds.has(log.id) && renderInlineRelatedPanel(log)}
                  {isExpanded && renderExpandedDetails(log)}
                </div>
              );
            })
          )}
        </div>

        {/* Desktop Compact Table View (lg+) */}
        <div className="hidden lg:block overflow-x-auto">
          <table className="w-full table-fixed text-left text-xs text-slate-800">
            <thead className="bg-slate-100 border-b-2 border-slate-300 text-[11px] font-extrabold text-slate-800 uppercase tracking-wider">
              <tr>
                <th className="py-3 px-2 w-8"></th>
                <th className="py-3 px-2.5 w-[138px]">วันและเวลา</th>
                <th className="py-3 px-2 w-[78px]">แหล่งที่มา</th>
                <th className="py-3 px-2.5">Event ID &amp; เหตุการณ์</th>
                <th className="py-3 px-2 w-[90px]">ความรุนแรง</th>
                <th className="py-3 px-2.5 w-[200px] xl:w-[230px]">ผู้ดำเนินการ → เป้าหมาย</th>
                <th className="py-3 px-2 w-[112px]">สถานะ</th>
                <th className="py-3 px-2.5 hidden 2xl:table-cell w-[240px]">สรุปเหตุผล</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {loading ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-slate-500 font-semibold text-sm">
                    กำลังโหลดประวัติการตรวจสอบ...
                  </td>
                </tr>
              ) : logs.length === 0 ? (
                <tr>
                  <td colSpan={8} className="py-12 text-center text-slate-500 font-semibold text-sm">
                    ไม่พบรายการประวัติที่ตรงตามเงื่อนไข
                  </td>
                </tr>
              ) : (
                logs.map((log) => {
                  const isExpanded = expandedIds.has(log.id);
                  const srcCode = (log.source_app_code || "CIAM").toUpperCase();
                  return (
                    <Fragment key={log.id}>
                      <tr
                        onClick={() => toggleExpandRow(log.id)}
                        className={`transition-colors cursor-pointer align-top ${
                          isExpanded ? "bg-blue-50/90" : "hover:bg-blue-50/50"
                        }`}
                        title="คลิกเพื่อขยาย/ย่อรายละเอียด"
                      >
                        <td className="py-3 px-2 text-slate-500">
                          {isExpanded ? (
                            <ChevronDown className="w-4 h-4 text-blue-700" />
                          ) : (
                            <ChevronRight className="w-4 h-4" />
                          )}
                        </td>
                        <td className="py-3 px-2.5 font-mono text-[11px] text-slate-600 font-semibold whitespace-nowrap">
                          {formatDateTime(log.created_at)}
                        </td>
                        <td className="py-3 px-2">
                          <span
                            className={`inline-flex items-center px-1.5 py-0.5 rounded text-[10px] font-extrabold border truncate max-w-full ${getSourceBadgeClass(
                              srcCode
                            )}`}
                            title={log.source_app_name || srcCode}
                          >
                            {srcCode}
                          </span>
                        </td>
                        <td className="py-3 px-2.5 min-w-0">
                          <div className="flex items-start gap-2 min-w-0">
                            <span className="font-mono text-[11px] font-black px-1.5 py-0.5 rounded bg-slate-900 text-amber-300 shrink-0 mt-0.5">
                              {log.event_id ?? 5999}
                            </span>
                            <div className="min-w-0 flex-1">
                              <div className="font-bold text-slate-900 leading-snug break-words">
                                {log.event_label_th || log.action_type}
                              </div>
                              <div className="font-mono text-[10px] text-slate-500 truncate">
                                {log.action_type}
                              </div>
                              {log.reason && (
                                <div
                                  className="2xl:hidden text-[11px] text-slate-600 truncate mt-0.5"
                                  title={log.reason}
                                >
                                  {log.reason}
                                </div>
                              )}
                              {includeRelated && (log.related_events?.length || 0) > 0 && (
                                <button
                                  type="button"
                                  onClick={(e) => toggleRelatedSubPanel(log.id, e)}
                                  className="mt-1 inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-100 hover:bg-indigo-200 border border-indigo-300 text-[10px] font-extrabold text-indigo-900 cursor-pointer"
                                >
                                  <Link2 className="w-3 h-3" />
                                  <span>
                                    เกี่ยวเนื่อง {log.related_count ?? log.related_events?.length} รายการ{" "}
                                    {expandedRelatedIds.has(log.id) ? "(ซ่อน)" : "(แสดง)"}
                                  </span>
                                </button>
                              )}
                            </div>
                          </div>
                        </td>
                        <td className="py-3 px-2">
                          <span
                            className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-extrabold border ${getSeverityBadgeClass(
                              log.severity
                            )}`}
                          >
                            {log.severity || "INFO"}
                          </span>
                        </td>
                        <td className="py-3 px-2.5 min-w-0">
                          <div className="font-bold text-slate-900 text-xs break-words">
                            {log.actor_username}
                            {log.target_username && log.target_username !== log.actor_username && (
                              <span className="text-slate-400 font-normal"> → </span>
                            )}
                            {log.target_username && log.target_username !== log.actor_username && (
                              <span className="font-mono text-blue-700 break-all">{log.target_username}</span>
                            )}
                          </div>
                          {log.ip_address && (
                            <div className="font-mono text-[10px] text-slate-500 truncate">{log.ip_address}</div>
                          )}
                        </td>
                        <td className="py-3 px-2">
                          <span
                            className={`inline-block px-1.5 py-0.5 rounded text-[10px] font-extrabold border whitespace-nowrap ${
                              log.status === "SUCCESS" || log.status === "COMPLETED"
                                ? "text-emerald-900 bg-emerald-100 border-emerald-300"
                                : log.status === "QUEUED"
                                ? "text-sky-900 bg-sky-100 border-sky-300"
                                : "text-rose-900 bg-rose-100 border-rose-300"
                            }`}
                          >
                            {log.status}
                          </span>
                        </td>
                        <td className="py-3 px-2.5 hidden 2xl:table-cell min-w-0">
                          <div className="truncate text-xs text-slate-700 font-medium" title={log.reason || ""}>
                            {log.reason || "-"}
                          </div>
                        </td>
                      </tr>

                      {includeRelated && expandedRelatedIds.has(log.id) && (log.related_events?.length || 0) > 0 && (
                        <tr>
                          <td colSpan={8} className="p-0">
                            {renderInlineRelatedPanel(log)}
                          </td>
                        </tr>
                      )}

                      {isExpanded && (
                        <tr>
                          <td colSpan={8} className="p-0">
                            {renderExpandedDetails(log)}
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })
              )}
            </tbody>
          </table>
        </div>

        {/* Footer & Pagination */}
        <div className="p-3.5 border-t-2 border-slate-200 bg-slate-100/90 flex flex-col sm:flex-row sm:items-center justify-between gap-2 text-xs text-slate-700 font-bold">
          <span>
            แสดง {logs.length} จากทั้งหมด {total.toLocaleString()} รายการ • คลิกแถวเพื่อ Expand ดูรายละเอียดทันที
          </span>
          <div className="flex items-center gap-2">
            <button
              type="button"
              onClick={() => setPage((p) => Math.max(1, p - 1))}
              disabled={page <= 1 || loading}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-white border border-slate-300 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
            >
              <ChevronLeft className="w-3.5 h-3.5" />
              <span>ก่อนหน้า</span>
            </button>
            <span className="font-mono px-2">
              หน้า {page} / {totalPages}
            </span>
            <button
              type="button"
              onClick={() => setPage((p) => Math.min(totalPages, p + 1))}
              disabled={page >= totalPages || loading}
              className="inline-flex items-center gap-1 px-2.5 py-1 rounded bg-white border border-slate-300 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
            >
              <span>ถัดไป</span>
              <ChevronRight className="w-3.5 h-3.5" />
            </button>
          </div>
        </div>
      </div>

      {/* Optional Fullscreen Modal for Large Payloads */}
      {fullscreenLog && (
        <div className="fixed inset-0 z-50 bg-slate-950/80 backdrop-blur-xs flex flex-col p-3 sm:p-6">
          <div className="bg-white rounded-xl shadow-2xl border-2 border-slate-400 flex flex-col w-full h-full overflow-hidden">
            <div className="flex items-center justify-between px-5 py-3.5 bg-slate-900 text-white shrink-0">
              <div className="flex items-center gap-3">
                <Terminal className="w-5 h-5 text-amber-400" />
                <div>
                  <h3 className="text-sm sm:text-base font-extrabold">
                    Event ID {fullscreenLog.event_id ?? 5999} — {fullscreenLog.event_label_th || fullscreenLog.action_type} (Log #{fullscreenLog.id})
                  </h3>
                  <p className="text-xs text-slate-400">
                    {formatDateTime(fullscreenLog.created_at)} • Source: {fullscreenLog.source_app_code || "CIAM"} • {fullscreenLog.actor_username}
                  </p>
                </div>
              </div>
              <button
                type="button"
                onClick={() => setFullscreenLog(null)}
                className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-slate-800 hover:bg-slate-700 text-xs font-bold cursor-pointer"
              >
                <Minimize2 className="w-4 h-4" />
                <span>ย่อ / ปิด</span>
              </button>
            </div>
            <div className="flex-1 overflow-y-auto">{renderExpandedDetails(fullscreenLog)}</div>
            <div className="px-5 py-3 border-t border-slate-200 bg-white flex justify-end shrink-0">
              <button
                type="button"
                onClick={() => setFullscreenLog(null)}
                className="inline-flex items-center gap-1.5 px-4 py-2 bg-slate-900 hover:bg-slate-800 text-white rounded-md text-xs font-bold cursor-pointer"
              >
                <X className="w-3.5 h-3.5" />
                <span>ปิดหน้าต่าง</span>
              </button>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
