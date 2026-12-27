"use client";

import { useEffect, useState, useCallback, useMemo, Suspense } from "react";
import {
  FolderLock,
  Folder,
  FolderOpen,
  Users,
  RefreshCw,
  Download,
  Search,
  ChevronRight,
  ChevronDown,
  ShieldAlert,
  AlertTriangle,
  KeyRound,
  Copy,
  Check,
  History,
  Settings,
  ArrowUpRight,
  ArrowDownLeft,
  ArrowLeftRight,
  FolderPlus,
  FolderMinus,
  FileSpreadsheet,
  FileText,
  Terminal,
  Loader2,
  ChevronLeft,
  ChevronsLeft,
  ChevronsRight,
  Eye,
  Save,
  Info,
  X,
} from "lucide-react";
import {
  ciamApi,
  FileShareSummary,
  FileShareFolderNode,
  FileSharePermissionItem,
  FileShareChangeItem,
  FileShareSyncRunItem,
  FileShareConfig,
} from "@/lib/api";
import { formatDateTime } from "@/lib/date";

type ActiveTab = "folders" | "users" | "changes" | "agent";

const ACCESS_BADGE_MAP: Record<string, { label: string; cls: string }> = {
  FULL_ACCESS: {
    label: "Full Access",
    cls: "bg-rose-50 text-rose-700 border-rose-200",
  },
  MODIFY: {
    label: "Read / Write",
    cls: "bg-amber-50 text-amber-800 border-amber-200",
  },
  READ_ONLY: {
    label: "Read Only",
    cls: "bg-emerald-50 text-emerald-700 border-emerald-200",
  },
  LIST_ONLY: {
    label: "List Only",
    cls: "bg-sky-50 text-sky-700 border-sky-200",
  },
  DENY: {
    label: "Deny",
    cls: "bg-slate-900 text-white border-slate-700",
  },
};

function formatFolderDisplay(rootName: string, folderName: string, depth: number): string {
  if (depth >= 2 && folderName && folderName.toLowerCase() !== rootName.toLowerCase()) {
    return `${rootName}\\${folderName}`;
  }
  return rootName;
}

function stripServerPrefix(folderPath: string): string {
  if (!folderPath) return "";
  return folderPath.replace(/^\\\\[^\\]+\\/, "");
}

const SOURCE_BADGE_MAP: Record<string, { label: string; cls: string }> = {
  DIRECT: {
    label: "Direct",
    cls: "bg-indigo-50 text-indigo-700 border-indigo-200",
  },
  GROUP: {
    label: "AD Group",
    cls: "bg-blue-50 text-blue-700 border-blue-200",
  },
  BOTH: {
    label: "Direct + Group",
    cls: "bg-purple-50 text-purple-700 border-purple-200",
  },
};

const RISK_LABEL_MAP: Record<string, { label: string; cls: string }> = {
  RESIGNED_HR: {
    label: "ลาออก (HR)",
    cls: "bg-rose-100 text-rose-800 border-rose-300",
  },
  AD_DISABLED: {
    label: "AD ปิดใช้งาน",
    cls: "bg-rose-50 text-rose-700 border-rose-200",
  },
  ORPHAN_SID: {
    label: "Orphan SID",
    cls: "bg-orange-100 text-orange-800 border-orange-300",
  },
  EVERYONE_WRITE: {
    label: "Everyone เขียนได้",
    cls: "bg-red-100 text-red-800 border-red-300",
  },
  NON_ADMIN_FULL_ACCESS: {
    label: "Full Access (ไม่ใช่ Admin)",
    cls: "bg-amber-50 text-amber-800 border-amber-300",
  },
  DIRECT_USER_ACE: {
    label: "ให้สิทธิ์รายบุคคล",
    cls: "bg-indigo-50 text-indigo-700 border-indigo-200",
  },
  CROSS_DEPARTMENT: {
    label: "ข้ามแผนก",
    cls: "bg-yellow-50 text-yellow-800 border-yellow-300",
  },
};

const CHANGE_BADGE_MAP: Record<
  string,
  { label: string; cls: string; icon: typeof ArrowUpRight }
> = {
  GRANTED: {
    label: "เพิ่มสิทธิ์ใหม่",
    cls: "bg-emerald-50 text-emerald-700 border-emerald-200",
    icon: ArrowUpRight,
  },
  REVOKED: {
    label: "ถอดถอน/ยกเลิกสิทธิ์",
    cls: "bg-rose-50 text-rose-700 border-rose-200",
    icon: ArrowDownLeft,
  },
  LEVEL_CHANGED: {
    label: "เปลี่ยนระดับสิทธิ์",
    cls: "bg-amber-50 text-amber-800 border-amber-200",
    icon: ArrowLeftRight,
  },
  FOLDER_ADDED: {
    label: "พบโฟลเดอร์ใหม่",
    cls: "bg-sky-50 text-sky-700 border-sky-200",
    icon: FolderPlus,
  },
  FOLDER_REMOVED: {
    label: "โฟลเดอร์ถูกลบ/ไม่พบ",
    cls: "bg-slate-100 text-slate-700 border-slate-300",
    icon: FolderMinus,
  },
};

function triggerBlobDownload(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  document.body.removeChild(a);
  URL.revokeObjectURL(url);
}

function AccessBadge({ level }: { level?: string | null }) {
  if (!level) return <span className="text-slate-400 text-xs">-</span>;
  const info = ACCESS_BADGE_MAP[level.toUpperCase()] || {
    label: level,
    cls: "bg-slate-100 text-slate-700 border-slate-200",
  };
  return (
    <span
      className={`inline-flex items-center px-2 py-0.5 rounded-md text-[11px] font-bold border whitespace-nowrap ${info.cls}`}
    >
      {info.label}
    </span>
  );
}

function SourceBadge({ source, viaGroups }: { source?: string | null; viaGroups?: string[] }) {
  if (!source) return null;
  const info = SOURCE_BADGE_MAP[source.toUpperCase()] || {
    label: source,
    cls: "bg-slate-100 text-slate-700 border-slate-200",
  };
  return (
    <div className="flex flex-col gap-0.5">
      <span
        className={`inline-flex w-fit items-center px-2 py-0.5 rounded text-[10px] font-bold border whitespace-nowrap ${info.cls}`}
      >
        {info.label}
      </span>
      {viaGroups && viaGroups.length > 0 && (
        <span
          className="text-[10px] text-slate-500 truncate max-w-[180px]"
          title={viaGroups.join(", ")}
        >
          ผ่าน: {viaGroups.join(", ")}
        </span>
      )}
    </div>
  );
}

function FileSharesPageContent() {
  const [activeTab, setActiveTab] = useState<ActiveTab>("folders");
  const [userRole, setUserRole] = useState<string>("");
  const isSystemAdmin = userRole === "SUPER_ADMIN" || userRole === "ADMIN";

  const [summary, setSummary] = useState<FileShareSummary | null>(null);
  const [folders, setFolders] = useState<FileShareFolderNode[]>([]);
  const [loadingOverview, setLoadingOverview] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [toastMsg, setToastMsg] = useState<string | null>(null);

  // Tab 1: Folder tree selection & permissions
  const [folderSearch, setFolderSearch] = useState("");
  const [expandedRoots, setExpandedRoots] = useState<Record<string, boolean>>({});
  const [selectedFolder, setSelectedFolder] = useState<{
    rootFolderName: string;
    folderPath?: string;
    folderName: string;
    depth: number;
  } | null>(null);
  const [includeSubfolders, setIncludeSubfolders] = useState(false);
  const [folderPerms, setFolderPerms] = useState<FileSharePermissionItem[]>([]);
  const [folderPermsTotal, setFolderPermsTotal] = useState(0);
  const [folderPermPage, setFolderPermPage] = useState(1);
  const [folderPermSearch, setFolderPermSearch] = useState("");
  const [folderPermLevel, setFolderPermLevel] = useState("");
  const [folderPermSource, setFolderPermSource] = useState("");
  const [folderPermRiskOnly, setFolderPermRiskOnly] = useState(false);
  const [loadingFolderPerms, setLoadingFolderPerms] = useState(false);

  // Tab 2: Per-User permissions view
  const [userRootFilter, setUserRootFilter] = useState("");
  const [userLevelFilter, setUserLevelFilter] = useState("");
  const [userSourceFilter, setUserSourceFilter] = useState("");
  const [userRiskOnly, setUserRiskOnly] = useState(false);
  const [userSearch, setUserSearch] = useState("");
  const [userPage, setUserPage] = useState(1);
  const [userPerms, setUserPerms] = useState<FileSharePermissionItem[]>([]);
  const [userPermsTotal, setUserPermsTotal] = useState(0);
  const [loadingUserPerms, setLoadingUserPerms] = useState(false);

  // Tab 3: Changes / Revocation log
  const [changeDays, setChangeDays] = useState<number>(7);
  const [changeType, setChangeType] = useState<string>("");
  const [changeRootFilter, setChangeRootFilter] = useState<string>("");
  const [changeSearch, setChangeSearch] = useState<string>("");
  const [changePage, setChangePage] = useState(1);
  const [changes, setChanges] = useState<FileShareChangeItem[]>([]);
  const [changesTotal, setChangesTotal] = useState(0);
  const [loadingChanges, setLoadingChanges] = useState(false);

  // Tab 4: Admin Agent Config & Runs
  const [config, setConfig] = useState<FileShareConfig | null>(null);
  const [configDraft, setConfigDraft] = useState({
    enabled: true,
    server_name: "wa-files",
    root_path: "\\\\wa-files",
    schedule_hint: "03:30",
    excluded_folders_text: "",
    excluded_principals_text: "",
    include_in_daily_digest: true,
  });
  const [savingConfig, setSavingConfig] = useState(false);
  const [rotatingKey, setRotatingKey] = useState(false);
  const [newApiKey, setNewApiKey] = useState<string | null>(null);
  const [copiedKey, setCopiedKey] = useState(false);
  const [copiedSchtasks, setCopiedSchtasks] = useState(false);
  const [runs, setRuns] = useState<FileShareSyncRunItem[]>([]);
  const [loadingAgent, setLoadingAgent] = useState(false);
  const [exportingKey, setExportingKey] = useState<string | null>(null);

  const pageSize = 50;

  useEffect(() => {
    try {
      const raw = localStorage.getItem("ciam_user");
      if (raw) {
        const u = JSON.parse(raw);
        setUserRole(String(u?.role || "").toUpperCase());
      }
    } catch {}
  }, []);

  const showToast = useCallback((msg: string) => {
    setToastMsg(msg);
    setTimeout(() => setToastMsg(null), 4000);
  }, []);

  const loadOverview = useCallback(async () => {
    setLoadingOverview(true);
    setErrorMsg(null);
    try {
      const [sumData, treeData] = await Promise.all([
        ciamApi.getFileShareSummary(),
        ciamApi.getFileShareFolders(),
      ]);
      setSummary(sumData);
      setFolders(treeData);
      if (treeData.length > 0) {
        setSelectedFolder((prev) => {
          if (prev) return prev;
          const first = treeData[0];
          return {
            rootFolderName: first.root_folder_name,
            folderPath: first.folder_path,
            folderName: first.folder_name,
            depth: 1,
          };
        });
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "ไม่สามารถโหลดข้อมูลสิทธิ์ File Share ได้");
    } finally {
      setLoadingOverview(false);
    }
  }, []);

  useEffect(() => {
    loadOverview();
  }, [loadOverview]);

  const loadFolderPermissions = useCallback(async () => {
    setLoadingFolderPerms(true);
    try {
      const res = await ciamApi.getFileSharePermissions({
        root_folder_name: selectedFolder?.rootFolderName,
        folder_path: selectedFolder?.depth === 2 ? selectedFolder.folderPath : undefined,
        include_subfolders: selectedFolder?.depth === 1 ? includeSubfolders : false,
        access_level: folderPermLevel || undefined,
        access_source: folderPermSource || undefined,
        risk_only: folderPermRiskOnly || undefined,
        search: folderPermSearch.trim() || undefined,
        page: folderPermPage,
        page_size: pageSize,
      });
      setFolderPerms(res.items);
      setFolderPermsTotal(res.total);
    } catch (err: any) {
      setErrorMsg(err?.message || "โหลดรายการสิทธิ์โฟลเดอร์ไม่สำเร็จ");
    } finally {
      setLoadingFolderPerms(false);
    }
  }, [
    selectedFolder,
    includeSubfolders,
    folderPermLevel,
    folderPermSource,
    folderPermRiskOnly,
    folderPermSearch,
    folderPermPage,
  ]);

  useEffect(() => {
    if (activeTab === "folders") {
      loadFolderPermissions();
    }
  }, [activeTab, loadFolderPermissions]);

  const loadUserPermissions = useCallback(async () => {
    setLoadingUserPerms(true);
    try {
      const res = await ciamApi.getFileSharePermissions({
        root_folder_name: userRootFilter || undefined,
        access_level: userLevelFilter || undefined,
        access_source: userSourceFilter || undefined,
        risk_only: userRiskOnly || undefined,
        search: userSearch.trim() || undefined,
        page: userPage,
        page_size: pageSize,
      });
      setUserPerms(res.items);
      setUserPermsTotal(res.total);
    } catch (err: any) {
      setErrorMsg(err?.message || "โหลดรายชื่อผู้ใช้ File Share ไม่สำเร็จ");
    } finally {
      setLoadingUserPerms(false);
    }
  }, [userRootFilter, userLevelFilter, userSourceFilter, userRiskOnly, userSearch, userPage]);

  useEffect(() => {
    if (activeTab === "users") {
      loadUserPermissions();
    }
  }, [activeTab, loadUserPermissions]);

  const loadChanges = useCallback(async () => {
    setLoadingChanges(true);
    try {
      const res = await ciamApi.getFileShareChanges({
        days: changeDays,
        change_type: changeType || undefined,
        root_folder_name: changeRootFilter || undefined,
        search: changeSearch.trim() || undefined,
        page: changePage,
        page_size: pageSize,
      });
      setChanges(res.items);
      setChangesTotal(res.total);
    } catch (err: any) {
      setErrorMsg(err?.message || "โหลดประวัติการเปลี่ยนแปลงไม่สำเร็จ");
    } finally {
      setLoadingChanges(false);
    }
  }, [changeDays, changeType, changeRootFilter, changeSearch, changePage]);

  useEffect(() => {
    if (activeTab === "changes") {
      loadChanges();
    }
  }, [activeTab, loadChanges]);

  const loadAgentTab = useCallback(async () => {
    if (!isSystemAdmin) return;
    setLoadingAgent(true);
    try {
      const [cfg, runList] = await Promise.all([
        ciamApi.getFileShareConfig(),
        ciamApi.getFileShareRuns(30),
      ]);
      setConfig(cfg);
      setConfigDraft({
        enabled: cfg.enabled,
        server_name: cfg.server_name,
        root_path: cfg.root_path,
        schedule_hint: cfg.schedule_hint,
        excluded_folders_text: (cfg.excluded_folders || []).join("\n"),
        excluded_principals_text: (cfg.excluded_principals || []).join("\n"),
        include_in_daily_digest: cfg.include_in_daily_digest,
      });
      setRuns(runList);
    } catch (err: any) {
      setErrorMsg(err?.message || "โหลดการตั้งค่า File Share Agent ไม่สำเร็จ");
    } finally {
      setLoadingAgent(false);
    }
  }, [isSystemAdmin]);

  useEffect(() => {
    if (activeTab === "agent" && isSystemAdmin) {
      loadAgentTab();
    }
  }, [activeTab, isSystemAdmin, loadAgentTab]);

  const filteredFolders = useMemo(() => {
    const q = folderSearch.trim().toLowerCase();
    if (!q) return folders;
    return folders
      .map((root) => {
        const rootMatch =
          root.folder_name.toLowerCase().includes(q) ||
          root.folder_path.toLowerCase().includes(q);
        const matchingChildren = (root.children || []).filter(
          (ch) =>
            ch.folder_name.toLowerCase().includes(q) ||
            ch.folder_path.toLowerCase().includes(q)
        );
        if (rootMatch) return root;
        if (matchingChildren.length > 0) {
          return { ...root, children: matchingChildren };
        }
        return null;
      })
      .filter(Boolean) as FileShareFolderNode[];
  }, [folders, folderSearch]);

  const rootFolderNames = useMemo(
    () => folders.map((f) => f.root_folder_name),
    [folders]
  );

  const isSingleFolderView =
    selectedFolder !== null &&
    (selectedFolder.depth === 2 || !includeSubfolders);

  const currentViewCounts = useMemo(() => {
    const counts = { FULL_ACCESS: 0, MODIFY: 0, READ_ONLY: 0, LIST_ONLY: 0, DENY: 0 };
    for (const p of folderPerms) {
      const k = (p.access_level || "").toUpperCase();
      if (k in counts) {
        counts[k as keyof typeof counts] += 1;
      }
    }
    return counts;
  }, [folderPerms]);

  const handleExport = async (
    format: "xlsx" | "csv",
    scope: {
      key: string;
      root_folder_name?: string;
      folder_path?: string;
      include_subfolders?: boolean;
      username?: string;
      access_level?: string;
      access_source?: string;
      risk_only?: boolean;
      search?: string;
      days?: number;
    }
  ) => {
    setExportingKey(scope.key);
    try {
      const { blob, filename } = await ciamApi.exportFileShareReport(format, {
        root_folder_name: scope.root_folder_name,
        folder_path: scope.folder_path,
        include_subfolders: scope.include_subfolders,
        username: scope.username,
        access_level: scope.access_level,
        access_source: scope.access_source,
        risk_only: scope.risk_only,
        search: scope.search,
        days: scope.days,
      });
      triggerBlobDownload(blob, filename);
      showToast(`ดาวน์โหลดรายงาน ${filename} สำเร็จ`);
    } catch (err: any) {
      setErrorMsg(err?.message || "ดาวน์โหลดรายงานไม่สำเร็จ");
    } finally {
      setExportingKey(null);
    }
  };

  const handleSaveConfig = async (e: React.FormEvent) => {
    e.preventDefault();
    setSavingConfig(true);
    setErrorMsg(null);
    try {
      const updated = await ciamApi.updateFileShareConfig({
        enabled: configDraft.enabled,
        server_name: configDraft.server_name.trim(),
        root_path: configDraft.root_path.trim(),
        schedule_hint: configDraft.schedule_hint.trim(),
        excluded_folders: configDraft.excluded_folders_text
          .split(/\r?\n|,/)
          .map((s) => s.trim())
          .filter(Boolean),
        excluded_principals: configDraft.excluded_principals_text
          .split(/\r?\n|,/)
          .map((s) => s.trim())
          .filter(Boolean),
        include_in_daily_digest: configDraft.include_in_daily_digest,
      });
      setConfig(updated);
      showToast("บันทึกการตั้งค่า File Share Agent เรียบร้อยแล้ว");
    } catch (err: any) {
      setErrorMsg(err?.message || "บันทึกการตั้งค่าไม่สำเร็จ");
    } finally {
      setSavingConfig(false);
    }
  };

  const handleRotateKey = async () => {
    if (
      !window.confirm(
        "ต้องการสร้าง API Key ใหม่ใช่หรือไม่? Key เดิมที่ตั้งไว้บนเครื่อง wa-files จะใช้งานไม่ได้ทันที"
      )
    ) {
      return;
    }
    setRotatingKey(true);
    setErrorMsg(null);
    try {
      const res = await ciamApi.rotateFileShareApiKey();
      setNewApiKey(res.api_key);
      setConfig((prev) =>
        prev ? { ...prev, has_api_key: true, api_key_masked: res.api_key_masked } : prev
      );
      showToast("สร้าง API Key ใหม่สำเร็จ กรุณาคัดลอกเก็บไว้ทันที");
    } catch (err: any) {
      setErrorMsg(err?.message || "สร้าง API Key ไม่สำเร็จ");
    } finally {
      setRotatingKey(false);
    }
  };

  const handleDownloadScript = async () => {
    try {
      const { blob, filename } = await ciamApi.downloadFileShareAgentScript();
      triggerBlobDownload(blob, filename);
      showToast(`ดาวน์โหลดสคริปต์ ${filename} เรียบร้อย`);
    } catch (err: any) {
      setErrorMsg(err?.message || "ดาวน์โหลดสคริปต์ PowerShell ไม่สำเร็จ");
    }
  };

  const schtasksCmd = `schtasks /Create /SC DAILY /ST ${configDraft.schedule_hint || "03:30"} /TN "CIAM_FileShare_Monitor" /TR "powershell.exe -NoProfile -ExecutionPolicy Bypass -File C:\\CIAMFileShareAgent\\Invoke-CiamFileShareSync.ps1 -CiamUrl https://ciam.windowasia.com -ApiKey <YOUR_API_KEY>" /RU "SYSTEM" /RL HIGHEST /F`;

  const renderPagination = (
    page: number,
    total: number,
    onChange: (p: number) => void
  ) => {
    const totalPages = Math.max(1, Math.ceil(total / pageSize));
    if (total === 0) return null;
    const start = (page - 1) * pageSize + 1;
    const end = Math.min(total, page * pageSize);
    return (
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 border-t border-slate-200 bg-slate-50/70 text-xs text-slate-600">
        <span>
          แสดง <strong>{start}</strong> - <strong>{end}</strong> จาก{" "}
          <strong>{total.toLocaleString()}</strong> รายการ
        </span>
        <div className="flex items-center gap-1">
          <button
            onClick={() => onChange(1)}
            disabled={page <= 1}
            className="p-1.5 rounded border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
            title="หน้าแรก"
          >
            <ChevronsLeft className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => onChange(page - 1)}
            disabled={page <= 1}
            className="p-1.5 rounded border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
            title="ก่อนหน้า"
          >
            <ChevronLeft className="w-3.5 h-3.5" />
          </button>
          <span className="px-2.5 font-semibold text-slate-700">
            {page} / {totalPages}
          </span>
          <button
            onClick={() => onChange(page + 1)}
            disabled={page >= totalPages}
            className="p-1.5 rounded border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
            title="ถัดไป"
          >
            <ChevronRight className="w-3.5 h-3.5" />
          </button>
          <button
            onClick={() => onChange(totalPages)}
            disabled={page >= totalPages}
            className="p-1.5 rounded border border-slate-200 bg-white hover:bg-slate-100 disabled:opacity-40 cursor-pointer disabled:cursor-not-allowed"
            title="หน้าสุดท้าย"
          >
            <ChevronsRight className="w-3.5 h-3.5" />
          </button>
        </div>
      </div>
    );
  };

  return (
    <div className="space-y-5 pb-10">
      {/* Header */}
      <div className="bg-white border border-slate-200 rounded-2xl p-5 shadow-xs flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4">
        <div className="flex items-start gap-3.5">
          <div className="w-11 h-11 rounded-xl bg-gradient-to-br from-blue-600 to-indigo-700 text-white flex items-center justify-center shrink-0 shadow-md shadow-blue-600/20">
            <FolderLock className="w-6 h-6" />
          </div>
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="text-xl font-extrabold text-slate-900 tracking-tight">
                สิทธิ์การเข้าถึง File Share
              </h1>
              <span className="inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-bold rounded-full bg-slate-100 text-slate-700 border border-slate-200">
                <Eye className="w-3 h-3" /> Read-Only Monitor (2 Levels)
              </span>
              {summary?.server_name && (
                <span className="text-[11px] font-mono text-slate-400">
                  {summary.server_name}
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 mt-1">
              ตรวจสอบสิทธิ์เข้าถึงระดับโฟลเดอร์หลัก (Level 1) และโฟลเดอร์ย่อย (Level 2) ทั้ง Direct ACE และ AD Group พร้อมแจ้งเตือนการเพิ่ม/ถอดถอนสิทธิ์ในอีเมล 07:00 น.
            </p>
            <div className="flex flex-wrap items-center gap-3 mt-2 text-[11px] text-slate-500">
              <span>
                ซิงก์ล่าสุด:{" "}
                <strong className="text-slate-700">
                  {summary?.last_sync_at ? formatDateTime(summary.last_sync_at) : "ยังไม่เคยซิงก์ข้อมูล"}
                </strong>
              </span>
              {summary?.last_sync_run_code && (
                <span className="font-mono bg-slate-100 px-1.5 py-0.5 rounded text-slate-600">
                  {summary.last_sync_run_code}
                </span>
              )}
            </div>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 shrink-0">
          <button
            onClick={() => {
              loadOverview();
              if (activeTab === "folders") loadFolderPermissions();
              if (activeTab === "users") loadUserPermissions();
              if (activeTab === "changes") loadChanges();
              if (activeTab === "agent") loadAgentTab();
            }}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-slate-700 text-xs font-bold transition-colors cursor-pointer"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loadingOverview ? "animate-spin" : ""}`} />
            รีเฟรช
          </button>
          <button
            onClick={() => handleExport("csv", { key: "header-csv" })}
            disabled={exportingKey === "header-csv"}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg border border-slate-300 bg-white hover:bg-slate-50 text-slate-800 text-xs font-bold transition-colors cursor-pointer disabled:opacity-50"
          >
            {exportingKey === "header-csv" ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <FileText className="w-3.5 h-3.5 text-slate-600" />
            )}
            CSV ทั้งหมด
          </button>
          <button
            onClick={() => handleExport("xlsx", { key: "header-xlsx" })}
            disabled={exportingKey === "header-xlsx"}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm transition-colors cursor-pointer disabled:opacity-50"
          >
            {exportingKey === "header-xlsx" ? (
              <Loader2 className="w-3.5 h-3.5 animate-spin" />
            ) : (
              <FileSpreadsheet className="w-3.5 h-3.5" />
            )}
            ดาวน์โหลด Excel ทั้งหมด
          </button>
        </div>
      </div>

      {/* Toast / Error Banners */}
      {toastMsg && (
        <div className="bg-emerald-50 border border-emerald-200 text-emerald-800 rounded-xl px-4 py-2.5 text-xs font-semibold flex items-center justify-between">
          <span className="flex items-center gap-2">
            <Check className="w-4 h-4 text-emerald-600" />
            {toastMsg}
          </span>
          <button onClick={() => setToastMsg(null)} className="cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}
      {errorMsg && (
        <div className="bg-rose-50 border border-rose-200 text-rose-800 rounded-xl px-4 py-2.5 text-xs font-semibold flex items-center justify-between">
          <span className="flex items-center gap-2">
            <AlertTriangle className="w-4 h-4 text-rose-600" />
            {errorMsg}
          </span>
          <button onClick={() => setErrorMsg(null)} className="cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* 4 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 xl:grid-cols-4 gap-4">
        <button
          onClick={() => setActiveTab("folders")}
          className="text-left bg-white border border-slate-200 hover:border-blue-300 rounded-xl p-4 shadow-xs transition-all cursor-pointer"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-500">โฟลเดอร์ (L1 / L2)</span>
            <Folder className="w-4 h-4 text-blue-600" />
          </div>
          <div className="text-2xl font-extrabold text-slate-900 mt-2">
            {(summary?.total_folders || 0).toLocaleString()}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            หลัก L1: <strong>{summary?.level1_folders_count || 0}</strong> • ย่อย L2:{" "}
            <strong>{summary?.level2_folders_count || 0}</strong>
          </div>
        </button>

        <button
          onClick={() => {
            setUserRiskOnly(false);
            setActiveTab("users");
          }}
          className="text-left bg-white border border-slate-200 hover:border-indigo-300 rounded-xl p-4 shadow-xs transition-all cursor-pointer"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-500">ผู้ใช้ AD ที่มีสิทธิ์</span>
            <Users className="w-4 h-4 text-indigo-600" />
          </div>
          <div className="text-2xl font-extrabold text-slate-900 mt-2">
            {(summary?.total_unique_users || 0).toLocaleString()}
          </div>
          <div className="text-[11px] text-slate-500 mt-1">
            สิทธิ์ทั้งหมด: <strong>{(summary?.total_permissions || 0).toLocaleString()}</strong> • Direct ACE:{" "}
            <strong>{(summary?.direct_ace_count || 0).toLocaleString()}</strong>
          </div>
        </button>

        <button
          onClick={() => {
            setChangeDays(1);
            setActiveTab("changes");
          }}
          className="text-left bg-white border border-slate-200 hover:border-amber-300 rounded-xl p-4 shadow-xs transition-all cursor-pointer"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-slate-500">เปลี่ยนแปลง 24 ชม.</span>
            <History className="w-4 h-4 text-amber-600" />
          </div>
          <div className="text-2xl font-extrabold text-slate-900 mt-2">
            {(
              (summary?.granted_24h || 0) +
              (summary?.revoked_24h || 0) +
              (summary?.level_changed_24h || 0)
            ).toLocaleString()}
          </div>
          <div className="flex flex-wrap items-center gap-2 text-[11px] mt-1">
            <span className="text-emerald-700 font-semibold">
              +{summary?.granted_24h || 0} เพิ่ม
            </span>
            <span className="text-rose-700 font-semibold">
              -{summary?.revoked_24h || 0} ถอดถอน
            </span>
            <span className="text-amber-700 font-semibold">
              ~{summary?.level_changed_24h || 0} เปลี่ยน
            </span>
          </div>
        </button>

        <button
          onClick={() => {
            setUserRiskOnly(true);
            setUserPage(1);
            setActiveTab("users");
          }}
          className="text-left bg-white border border-rose-200 hover:border-rose-400 rounded-xl p-4 shadow-xs transition-all cursor-pointer"
        >
          <div className="flex items-center justify-between">
            <span className="text-xs font-bold text-rose-700">สิทธิ์ค้างเสี่ยง</span>
            <ShieldAlert className="w-4 h-4 text-rose-600" />
          </div>
          <div className="text-2xl font-extrabold text-rose-700 mt-2">
            {(summary?.stale_risk_count || 0).toLocaleString()}
          </div>
          <div className="text-[11px] text-slate-600 mt-1">
            ลาออก/AD ปิด: <strong className="text-rose-700">{summary?.resigned_or_disabled_count || 0}</strong> • Orphan SID:{" "}
            <strong className="text-orange-700">{summary?.orphan_sid_count || 0}</strong>
          </div>
        </button>
      </div>

      {/* Tabs */}
      <div className="bg-white border border-slate-200 rounded-xl p-1.5 inline-flex flex-wrap gap-1 shadow-xs">
        <button
          onClick={() => setActiveTab("folders")}
          className={`px-3.5 py-2 rounded-lg text-xs font-bold transition-all cursor-pointer flex items-center gap-1.5 ${
            activeTab === "folders"
              ? "bg-blue-600 text-white shadow-xs"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <FolderOpen className="w-3.5 h-3.5" />
          โครงสร้างโฟลเดอร์ (2 Level)
        </button>
        <button
          onClick={() => setActiveTab("users")}
          className={`px-3.5 py-2 rounded-lg text-xs font-bold transition-all cursor-pointer flex items-center gap-1.5 ${
            activeTab === "users"
              ? "bg-blue-600 text-white shadow-xs"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <Users className="w-3.5 h-3.5" />
          รายชื่อผู้ใช้ทั้งหมด (Per-User)
        </button>
        <button
          onClick={() => setActiveTab("changes")}
          className={`px-3.5 py-2 rounded-lg text-xs font-bold transition-all cursor-pointer flex items-center gap-1.5 ${
            activeTab === "changes"
              ? "bg-blue-600 text-white shadow-xs"
              : "text-slate-600 hover:bg-slate-100"
          }`}
        >
          <History className="w-3.5 h-3.5" />
          การเปลี่ยนแปลง & ถอดถอนสิทธิ์
        </button>
        {isSystemAdmin && (
          <button
            onClick={() => setActiveTab("agent")}
            className={`px-3.5 py-2 rounded-lg text-xs font-bold transition-all cursor-pointer flex items-center gap-1.5 ${
              activeTab === "agent"
                ? "bg-blue-600 text-white shadow-xs"
                : "text-slate-600 hover:bg-slate-100"
            }`}
          >
            <Settings className="w-3.5 h-3.5" />
            ตั้งค่า Agent & สคริปต์
          </button>
        )}
      </div>

      {/* Empty State when never synced */}
      {!loadingOverview && summary && !summary.has_synced && activeTab !== "agent" && (
        <div className="bg-amber-50 border border-amber-200 rounded-xl p-5 flex items-start gap-3">
          <Info className="w-5 h-5 text-amber-600 shrink-0 mt-0.5" />
          <div className="text-xs text-amber-900 space-y-1">
            <div className="font-bold text-sm">
              ยังไม่มีข้อมูลสิทธิ์จากเซิร์ฟเวอร์ {summary.root_path}
            </div>
            <p>
              ระบบพร้อมรับข้อมูลรายวันแบบ Read-Only แล้ว กรุณาให้ผู้ดูแลระบบ (Admin) เปิดแท็บ{" "}
              <strong>“ตั้งค่า Agent &amp; สคริปต์”</strong> เพื่อสร้าง API Key ดาวน์โหลดไฟล์{" "}
              <code className="bg-amber-100 px-1 py-0.5 rounded font-mono">
                Invoke-CiamFileShareSync.ps1
              </code>{" "}
              และตั้ง Task Scheduler บนเครื่อง On-Premise <code>wa-files</code>
            </p>
            {isSystemAdmin && (
              <button
                onClick={() => setActiveTab("agent")}
                className="mt-2 inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold cursor-pointer"
              >
                <Settings className="w-3.5 h-3.5" /> ไปหน้าตั้งค่า Agent
              </button>
            )}
          </div>
        </div>
      )}

      {/* TAB 1: 2-Level Folder Tree & Permissions */}
      {activeTab === "folders" && (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-4 items-start">
          {/* Left Tree Panel */}
          <div className="lg:col-span-4 xl:col-span-3 bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
            <div className="p-3 border-b border-slate-200 bg-slate-50/70 space-y-2">
              <div className="flex items-center justify-between">
                <span className="text-xs font-bold text-slate-800">
                  โฟลเดอร์ที่เปิด Share (L1)
                </span>
                <span className="text-[10px] font-bold text-slate-500">
                  {filteredFolders.length} หลัก
                </span>
              </div>
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  type="text"
                  value={folderSearch}
                  onChange={(e) => setFolderSearch(e.target.value)}
                  placeholder="ค้นหาโฟลเดอร์ L1 / L2..."
                  className="w-full pl-8 pr-3 py-1.5 text-xs bg-white border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/30"
                />
              </div>
              <button
                onClick={() => {
                  setSelectedFolder(null);
                  setFolderPermPage(1);
                }}
                className={`w-full text-left px-2.5 py-1.5 rounded-lg text-xs font-semibold flex items-center justify-between cursor-pointer ${
                  selectedFolder === null
                    ? "bg-blue-50 text-blue-700 border border-blue-200"
                    : "hover:bg-slate-100 text-slate-700"
                }`}
              >
                <span className="flex items-center gap-1.5">
                  <FolderLock className="w-3.5 h-3.5" /> แสดงทุกโฟลเดอร์
                </span>
                <span className="text-[10px] font-bold">
                  {summary?.total_unique_users || 0} คน
                </span>
              </button>
            </div>

            <div className="max-h-[600px] overflow-y-auto divide-y divide-slate-100">
              {filteredFolders.length === 0 ? (
                <div className="p-6 text-center text-xs text-slate-400">
                  ไม่พบโฟลเดอร์ในระบบ
                </div>
              ) : (
                filteredFolders.map((root) => {
                  const isExpanded = !!expandedRoots[root.root_folder_name];
                  const isRootSelected =
                    selectedFolder?.depth === 1 &&
                    selectedFolder.rootFolderName === root.root_folder_name;
                  return (
                    <div key={root.id} className="py-1">
                      <div
                        className={`flex items-center gap-1 px-2 py-1.5 mx-1 rounded-lg transition-colors ${
                          isRootSelected
                            ? "bg-blue-50 text-blue-800 border border-blue-200"
                            : "hover:bg-slate-50 text-slate-800"
                        }`}
                      >
                        <button
                          onClick={() =>
                            setExpandedRoots((prev) => ({
                              ...prev,
                              [root.root_folder_name]: !prev[root.root_folder_name],
                            }))
                          }
                          className="p-0.5 rounded hover:bg-slate-200/70 text-slate-500 cursor-pointer shrink-0"
                          title={isExpanded ? "ย่อ" : "ขยาย"}
                        >
                          {isExpanded ? (
                            <ChevronDown className="w-3.5 h-3.5" />
                          ) : (
                            <ChevronRight className="w-3.5 h-3.5" />
                          )}
                        </button>
                        <button
                          onClick={() => {
                            setSelectedFolder({
                              rootFolderName: root.root_folder_name,
                              folderPath: root.folder_path,
                              folderName: root.folder_name,
                              depth: 1,
                            });
                            setFolderPermPage(1);
                          }}
                          className="flex-1 min-w-0 flex items-center gap-1.5 text-left cursor-pointer"
                        >
                          {isExpanded ? (
                            <FolderOpen className="w-3.5 h-3.5 text-amber-500 shrink-0" />
                          ) : (
                            <Folder className="w-3.5 h-3.5 text-amber-500 shrink-0" />
                          )}
                          <span className="text-xs font-bold truncate" title={root.folder_path}>
                            {root.folder_name}
                          </span>
                        </button>
                        <div className="flex items-center gap-1 shrink-0">
                          <span
                            className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-slate-100 text-slate-700"
                            title="จำนวนบัญชี/Principal ที่มีสิทธิ์"
                          >
                            {root.user_count}
                          </span>
                          {root.risk_count > 0 && (
                            <span
                              className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-rose-100 text-rose-700"
                              title={`ความเสี่ยง ${root.risk_count} รายการ`}
                            >
                              !{root.risk_count}
                            </span>
                          )}
                          <button
                            onClick={(e) => {
                              e.stopPropagation();
                              handleExport("xlsx", {
                                key: `l1-${root.id}`,
                                root_folder_name: root.root_folder_name,
                                include_subfolders: true,
                              });
                            }}
                            disabled={exportingKey === `l1-${root.id}`}
                            className="p-1 rounded hover:bg-emerald-100 text-emerald-700 cursor-pointer disabled:opacity-40"
                            title={`ดาวน์โหลด Excel รายคนของโฟลเดอร์หลัก ${root.root_folder_name}`}
                          >
                            {exportingKey === `l1-${root.id}` ? (
                              <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            ) : (
                              <Download className="w-3.5 h-3.5" />
                            )}
                          </button>
                        </div>
                      </div>

                      {isExpanded && root.children && root.children.length > 0 && (
                        <div className="ml-6 mr-1 mt-0.5 space-y-0.5 border-l border-slate-200 pl-2">
                          {root.children.map((ch) => {
                            const isChildSelected =
                              selectedFolder?.depth === 2 &&
                              selectedFolder.folderPath === ch.folder_path;
                            return (
                              <button
                                key={ch.id}
                                onClick={() => {
                                  setSelectedFolder({
                                    rootFolderName: ch.root_folder_name,
                                    folderPath: ch.folder_path,
                                    folderName: ch.folder_name,
                                    depth: 2,
                                  });
                                  setFolderPermPage(1);
                                }}
                                className={`w-full flex items-center justify-between gap-1.5 px-2 py-1 rounded-md text-left cursor-pointer transition-colors ${
                                  isChildSelected
                                    ? "bg-blue-50 text-blue-800 border border-blue-200"
                                    : "hover:bg-slate-50 text-slate-700"
                                }`}
                              >
                                <span
                                  className="flex items-center gap-1.5 min-w-0 text-[11px] font-medium"
                                  title={formatFolderDisplay(ch.root_folder_name, ch.folder_name, 2)}
                                >
                                  <Folder className="w-3 h-3 text-slate-400 shrink-0" />
                                  <span className="truncate">{ch.folder_name}</span>
                                </span>
                                <span className="flex items-center gap-1 shrink-0">
                                  {ch.has_custom_acl && (
                                    <span
                                      className="px-1 py-0.5 text-[9px] font-bold rounded bg-amber-100 text-amber-800 border border-amber-200 whitespace-nowrap"
                                      title="โฟลเดอร์นี้มีสิทธิ์แตกต่างจากโฟลเดอร์หลัก"
                                    >
                                      สิทธิ์เฉพาะ
                                    </span>
                                  )}
                                  <span className="text-[10px] font-semibold text-slate-500">
                                    {ch.user_count}
                                  </span>
                                  {ch.risk_count > 0 && (
                                    <span className="w-2 h-2 rounded-full bg-rose-500" />
                                  )}
                                </span>
                              </button>
                            );
                          })}
                        </div>
                      )}
                    </div>
                  );
                })
              )}
            </div>
          </div>

          {/* Right Permissions Table */}
          <div className="lg:col-span-8 xl:col-span-9 bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
            <div className="p-4 border-b border-slate-200 space-y-3">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h2 className="text-sm font-bold text-slate-900 flex flex-wrap items-center gap-2">
                    {selectedFolder ? (
                      <>
                        <span>
                          {formatFolderDisplay(
                            selectedFolder.rootFolderName,
                            selectedFolder.folderName,
                            selectedFolder.depth
                          )}
                        </span>
                        <span className="px-2 py-0.5 text-[10px] font-bold rounded-full bg-blue-50 text-blue-700 border border-blue-200">
                          {selectedFolder.depth === 1
                            ? "Level 1 • โฟลเดอร์แชร์หลัก"
                            : "Level 2 • โฟลเดอร์ย่อย"}
                        </span>
                      </>
                    ) : (
                      "สิทธิ์ทั้งหมดทุกโฟลเดอร์"
                    )}
                  </h2>
                  <div className="flex flex-wrap items-center gap-2.5 text-[11px] text-slate-500 mt-1">
                    <span>พบ {folderPermsTotal.toLocaleString()} รายการ</span>
                    {folderPerms.length > 0 && (
                      <>
                        <span className="text-slate-300">|</span>
                        <span className="text-rose-700 font-semibold">
                          Full Access: {currentViewCounts.FULL_ACCESS}
                        </span>
                        <span className="text-amber-800 font-semibold">
                          Read / Write: {currentViewCounts.MODIFY}
                        </span>
                        <span className="text-emerald-700 font-semibold">
                          Read Only: {currentViewCounts.READ_ONLY}
                        </span>
                        {currentViewCounts.DENY > 0 && (
                          <span className="text-slate-900 font-semibold">
                            Deny: {currentViewCounts.DENY}
                          </span>
                        )}
                      </>
                    )}
                  </div>
                </div>

                <div className="flex flex-wrap items-center gap-2">
                  <button
                    onClick={() =>
                      handleExport("csv", {
                        key: "folder-csv",
                        root_folder_name: selectedFolder?.rootFolderName,
                        folder_path:
                          selectedFolder?.depth === 2 ? selectedFolder.folderPath : undefined,
                        include_subfolders:
                          selectedFolder?.depth === 1 ? includeSubfolders : true,
                        access_level: folderPermLevel || undefined,
                        access_source: folderPermSource || undefined,
                        risk_only: folderPermRiskOnly || undefined,
                        search: folderPermSearch.trim() || undefined,
                      })
                    }
                    disabled={exportingKey === "folder-csv"}
                    className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700 cursor-pointer disabled:opacity-50"
                  >
                    <FileText className="w-3.5 h-3.5" /> CSV
                  </button>
                  <button
                    onClick={() =>
                      handleExport("xlsx", {
                        key: "folder-xlsx",
                        root_folder_name: selectedFolder?.rootFolderName,
                        folder_path:
                          selectedFolder?.depth === 2 ? selectedFolder.folderPath : undefined,
                        include_subfolders:
                          selectedFolder?.depth === 1 ? includeSubfolders : true,
                        access_level: folderPermLevel || undefined,
                        access_source: folderPermSource || undefined,
                        risk_only: folderPermRiskOnly || undefined,
                        search: folderPermSearch.trim() || undefined,
                      })
                    }
                    disabled={exportingKey === "folder-xlsx"}
                    className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-xs font-bold text-white cursor-pointer disabled:opacity-50"
                  >
                    {exportingKey === "folder-xlsx" ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <FileSpreadsheet className="w-3.5 h-3.5" />
                    )}
                    Excel รายคน {selectedFolder ? `(${selectedFolder.rootFolderName})` : ""}
                  </button>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                <div className="relative flex-1 min-w-[200px]">
                  <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                  <input
                    type="text"
                    value={folderPermSearch}
                    onChange={(e) => {
                      setFolderPermSearch(e.target.value);
                      setFolderPermPage(1);
                    }}
                    placeholder="ค้นหาชื่อผู้ใช้ / Username / AD Group / โฟลเดอร์..."
                    className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:bg-white"
                  />
                </div>
                <select
                  value={folderPermLevel}
                  onChange={(e) => {
                    setFolderPermLevel(e.target.value);
                    setFolderPermPage(1);
                  }}
                  className="px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
                >
                  <option value="">ทุกระดับสิทธิ์</option>
                  <option value="FULL_ACCESS">Full Access</option>
                  <option value="MODIFY">Read / Write</option>
                  <option value="READ_ONLY">Read Only</option>
                  <option value="LIST_ONLY">List Only</option>
                  <option value="DENY">Deny</option>
                </select>
                <select
                  value={folderPermSource}
                  onChange={(e) => {
                    setFolderPermSource(e.target.value);
                    setFolderPermPage(1);
                  }}
                  className="px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
                >
                  <option value="">ทุกแหล่งสิทธิ์</option>
                  <option value="DIRECT">Direct ACE</option>
                  <option value="GROUP">AD Group</option>
                  <option value="BOTH">Direct + Group</option>
                </select>
                {selectedFolder?.depth === 1 && (
                  <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={includeSubfolders}
                      onChange={(e) => {
                        setIncludeSubfolders(e.target.checked);
                        setFolderPermPage(1);
                      }}
                    />
                    รวมโฟลเดอร์ย่อย (L2)
                  </label>
                )}
                <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs bg-rose-50 border border-rose-200 text-rose-700 font-semibold rounded-lg cursor-pointer select-none">
                  <input
                    type="checkbox"
                    checked={folderPermRiskOnly}
                    onChange={(e) => {
                      setFolderPermRiskOnly(e.target.checked);
                      setFolderPermPage(1);
                    }}
                  />
                  เฉพาะที่มีความเสี่ยง
                </label>
              </div>
            </div>

            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px] tracking-wider">
                  <tr>
                    <th className="px-3.5 py-2.5">ผู้ใช้ / Principal</th>
                    <th className="px-3 py-2.5">
                      {isSingleFolderView ? "รูปแบบสิทธิ์" : "โฟลเดอร์"}
                    </th>
                    <th className="px-3 py-2.5">ระดับสิทธิ์</th>
                    <th className="px-3 py-2.5">แหล่งที่มา</th>
                    <th className="px-3 py-2.5">สถานะ AD / HR & ความเสี่ยง</th>
                    <th className="px-3 py-2.5 text-right">Export</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {loadingFolderPerms ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-12 text-center text-slate-400">
                        <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />
                        กำลังโหลดรายการสิทธิ์...
                      </td>
                    </tr>
                  ) : folderPerms.length === 0 ? (
                    <tr>
                      <td colSpan={6} className="px-4 py-12 text-center text-slate-400">
                        ไม่พบข้อมูลสิทธิ์ตามเงื่อนไขที่เลือก
                      </td>
                    </tr>
                  ) : (
                    folderPerms.map((p) => (
                      <tr key={p.id} className="hover:bg-slate-50/70">
                        <td className="px-3.5 py-2.5">
                          <div className="font-bold text-slate-900">
                            {p.full_name_th || p.full_name || p.principal_name}
                          </div>
                          <div className="text-[11px] text-slate-500 font-mono">
                            {p.username || p.principal_sid || p.principal_name}
                            {p.department ? ` • ${p.department}` : ""}
                          </div>
                        </td>
                        <td className="px-3 py-2.5">
                          {isSingleFolderView ? (
                            p.is_inherited ? (
                              <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-semibold bg-slate-100 text-slate-600 border border-slate-200 whitespace-nowrap">
                                สืบทอดจากโฟลเดอร์หลัก
                              </span>
                            ) : (
                              <span className="inline-flex items-center px-2 py-0.5 rounded text-[10px] font-bold bg-amber-50 text-amber-800 border border-amber-200 whitespace-nowrap">
                                กำหนดเฉพาะโฟลเดอร์นี้
                              </span>
                            )
                          ) : (
                            <>
                              <div className="font-semibold text-slate-800">
                                {formatFolderDisplay(p.root_folder_name, p.folder_name, p.depth)}
                              </div>
                              <div className="text-[10px] text-slate-400">
                                Level {p.depth}
                              </div>
                            </>
                          )}
                        </td>
                        <td className="px-3 py-2.5">
                          <AccessBadge level={p.access_level} />
                        </td>
                        <td className="px-3 py-2.5">
                          <SourceBadge source={p.access_source} viaGroups={p.via_groups} />
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="flex flex-wrap gap-1">
                            {p.is_active_in_ad === true && (
                              <span className="px-1.5 py-0.5 text-[10px] font-bold rounded bg-emerald-50 text-emerald-700 border border-emerald-200">
                                AD Active
                              </span>
                            )}
                            {p.risk_flags.map((flag) => {
                              const info = RISK_LABEL_MAP[flag] || {
                                label: flag,
                                cls: "bg-slate-100 text-slate-700 border-slate-200",
                              };
                              return (
                                <span
                                  key={flag}
                                  className={`px-1.5 py-0.5 text-[10px] font-bold rounded border ${info.cls}`}
                                >
                                  {info.label}
                                </span>
                              );
                            })}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 text-right">
                          {p.username && (
                            <button
                              onClick={() =>
                                handleExport("xlsx", {
                                  key: `usr-${p.id}`,
                                  username: p.username || undefined,
                                })
                              }
                              disabled={exportingKey === `usr-${p.id}`}
                              className="inline-flex items-center gap-1 px-2 py-1 rounded border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 text-[10px] font-bold cursor-pointer disabled:opacity-40"
                              title={`ดาวน์โหลด Excel สิทธิ์ทั้งหมดของ ${p.username}`}
                            >
                              <Download className="w-3 h-3" /> Excel
                            </button>
                          )}
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
            {renderPagination(folderPermPage, folderPermsTotal, setFolderPermPage)}
          </div>
        </div>
      )}

      {/* TAB 2: Per-User All Permissions */}
      {activeTab === "users" && (
        <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
          <div className="p-4 border-b border-slate-200 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-slate-900">
                  รายชื่อผู้ใช้ทั้งหมดและสิทธิ์รายโฟลเดอร์ (Per-User Export)
                </h2>
                <p className="text-[11px] text-slate-500">
                  กรองตามโฟลเดอร์หลัก (Level 1) เพื่อดาวน์โหลดไฟล์ Excel ส่งให้หัวหน้าแผนกตรวจสอบได้ทันที
                </p>
              </div>
              <div className="flex items-center gap-2">
                <button
                  onClick={() =>
                    handleExport("csv", {
                      key: "users-csv",
                      root_folder_name: userRootFilter || undefined,
                      access_level: userLevelFilter || undefined,
                      access_source: userSourceFilter || undefined,
                      risk_only: userRiskOnly || undefined,
                      search: userSearch.trim() || undefined,
                    })
                  }
                  disabled={exportingKey === "users-csv"}
                  className="inline-flex items-center gap-1 px-3 py-1.5 rounded-lg border border-slate-200 bg-white hover:bg-slate-50 text-xs font-bold text-slate-700 cursor-pointer disabled:opacity-50"
                >
                  <FileText className="w-3.5 h-3.5" /> CSV
                </button>
                <button
                  onClick={() =>
                    handleExport("xlsx", {
                      key: "users-xlsx",
                      root_folder_name: userRootFilter || undefined,
                      access_level: userLevelFilter || undefined,
                      access_source: userSourceFilter || undefined,
                      risk_only: userRiskOnly || undefined,
                      search: userSearch.trim() || undefined,
                    })
                  }
                  disabled={exportingKey === "users-xlsx"}
                  className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-600 hover:bg-emerald-700 text-xs font-bold text-white cursor-pointer disabled:opacity-50"
                >
                  <FileSpreadsheet className="w-3.5 h-3.5" />
                  Excel {userRootFilter ? `(${userRootFilter})` : "ตามตัวกรอง"}
                </button>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="relative flex-1 min-w-[220px]">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  type="text"
                  value={userSearch}
                  onChange={(e) => {
                    setUserSearch(e.target.value);
                    setUserPage(1);
                  }}
                  placeholder="ค้นหาชื่อ-สกุล, Username, รหัสพนักงาน, แผนก, Group..."
                  className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:bg-white"
                />
              </div>
              <select
                value={userRootFilter}
                onChange={(e) => {
                  setUserRootFilter(e.target.value);
                  setUserPage(1);
                }}
                className="px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">ทุกโฟลเดอร์หลัก (Level 1)</option>
                {rootFolderNames.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>
              <select
                value={userLevelFilter}
                onChange={(e) => {
                  setUserLevelFilter(e.target.value);
                  setUserPage(1);
                }}
                className="px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">ทุกระดับสิทธิ์</option>
                <option value="FULL_ACCESS">Full Access</option>
                <option value="MODIFY">Read / Write</option>
                <option value="READ_ONLY">Read Only</option>
                <option value="LIST_ONLY">List Only</option>
                <option value="DENY">Deny</option>
              </select>
              <select
                value={userSourceFilter}
                onChange={(e) => {
                  setUserSourceFilter(e.target.value);
                  setUserPage(1);
                }}
                className="px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">ทุกแหล่งสิทธิ์</option>
                <option value="DIRECT">Direct ACE</option>
                <option value="GROUP">AD Group</option>
                <option value="BOTH">Direct + Group</option>
              </select>
              <label className="inline-flex items-center gap-1.5 px-2.5 py-1.5 text-xs bg-rose-50 border border-rose-200 text-rose-700 font-semibold rounded-lg cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={userRiskOnly}
                  onChange={(e) => {
                    setUserRiskOnly(e.target.checked);
                    setUserPage(1);
                  }}
                />
                เฉพาะมีความเสี่ยง
              </label>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px] tracking-wider">
                <tr>
                  <th className="px-3.5 py-2.5">ผู้ใช้ / AD Identity</th>
                  <th className="px-3 py-2.5">แผนก / รหัส</th>
                  <th className="px-3 py-2.5">โฟลเดอร์หลัก (L1)</th>
                  <th className="px-3 py-2.5">โฟลเดอร์ (L1 / L2)</th>
                  <th className="px-3 py-2.5">ระดับสิทธิ์</th>
                  <th className="px-3 py-2.5">แหล่งสิทธิ์</th>
                  <th className="px-3 py-2.5">ความเสี่ยง</th>
                  <th className="px-3 py-2.5 text-right">ดาวน์โหลด</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loadingUserPerms ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-12 text-center text-slate-400">
                      <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />
                      กำลังโหลดรายชื่อผู้ใช้...
                    </td>
                  </tr>
                ) : userPerms.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="px-4 py-12 text-center text-slate-400">
                      ไม่พบข้อมูลสิทธิ์ตามตัวกรอง
                    </td>
                  </tr>
                ) : (
                  userPerms.map((p) => (
                    <tr key={p.id} className="hover:bg-slate-50/70">
                      <td className="px-3.5 py-2.5">
                        <div className="font-bold text-slate-900">
                          {p.full_name_th || p.full_name || p.principal_name}
                        </div>
                        <div className="text-[11px] font-mono text-slate-500">
                          {p.username || p.principal_sid || p.principal_name}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-slate-600">
                        <div>{p.department || "-"}</div>
                        {p.employee_id && (
                          <div className="text-[10px] font-mono text-slate-400">{p.employee_id}</div>
                        )}
                      </td>
                      <td className="px-3 py-2.5 font-semibold text-slate-800">
                        {p.root_folder_name}
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="font-medium text-slate-800">
                          {formatFolderDisplay(p.root_folder_name, p.folder_name, p.depth)}
                        </div>
                        <div className="text-[10px] text-slate-400">
                          Level {p.depth}
                        </div>
                      </td>
                      <td className="px-3 py-2.5">
                        <AccessBadge level={p.access_level} />
                      </td>
                      <td className="px-3 py-2.5">
                        <SourceBadge source={p.access_source} viaGroups={p.via_groups} />
                      </td>
                      <td className="px-3 py-2.5">
                        <div className="flex flex-wrap gap-1">
                          {p.risk_flags.length === 0 ? (
                            <span className="text-slate-400 text-[11px]">-</span>
                          ) : (
                            p.risk_flags.map((flag) => {
                              const info = RISK_LABEL_MAP[flag] || {
                                label: flag,
                                cls: "bg-slate-100 text-slate-700 border-slate-200",
                              };
                              return (
                                <span
                                  key={flag}
                                  className={`px-1.5 py-0.5 text-[10px] font-bold rounded border ${info.cls}`}
                                >
                                  {info.label}
                                </span>
                              );
                            })
                          )}
                        </div>
                      </td>
                      <td className="px-3 py-2.5 text-right">
                        {p.username ? (
                          <button
                            onClick={() =>
                              handleExport("xlsx", {
                                key: `user-dl-${p.id}`,
                                username: p.username || undefined,
                              })
                            }
                            disabled={exportingKey === `user-dl-${p.id}`}
                            className="inline-flex items-center gap-1 px-2 py-1 rounded border border-emerald-200 bg-emerald-50 hover:bg-emerald-100 text-emerald-700 text-[10px] font-bold cursor-pointer whitespace-nowrap disabled:opacity-40"
                          >
                            <Download className="w-3 h-3" /> Excel คนนี้
                          </button>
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
          {renderPagination(userPage, userPermsTotal, setUserPage)}
        </div>
      )}

      {/* TAB 3: Changes & Revocation Tracking */}
      {activeTab === "changes" && (
        <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
          <div className="p-4 border-b border-slate-200 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <div>
                <h2 className="text-sm font-bold text-slate-900">
                  ประวัติการเปลี่ยนแปลง &amp; การถอดถอนสิทธิ์ (Read-Only Audit)
                </h2>
                <p className="text-[11px] text-slate-500">
                  เปรียบเทียบจาก Snapshot รายวัน แสดงทั้งการเพิ่มสิทธิ์ใหม่ การเปลี่ยนระดับสิทธิ์ และการถอดถอน/ยกเลิกสิทธิ์
                </p>
              </div>
              <span className="text-xs font-bold text-slate-600">
                พบ {changesTotal.toLocaleString()} เหตุการณ์
              </span>
            </div>

            <div className="flex flex-wrap items-center gap-2">
              <div className="inline-flex rounded-lg border border-slate-200 overflow-hidden bg-slate-50">
                {[
                  { label: "24 ชม.", val: 1 },
                  { label: "7 วัน", val: 7 },
                  { label: "30 วัน", val: 30 },
                  { label: "ทั้งหมด", val: 0 },
                ].map((opt) => (
                  <button
                    key={opt.val}
                    onClick={() => {
                      setChangeDays(opt.val);
                      setChangePage(1);
                    }}
                    className={`px-3 py-1.5 text-xs font-bold cursor-pointer transition-colors ${
                      changeDays === opt.val
                        ? "bg-blue-600 text-white"
                        : "text-slate-600 hover:bg-slate-100"
                    }`}
                  >
                    {opt.label}
                  </button>
                ))}
              </div>

              <select
                value={changeType}
                onChange={(e) => {
                  setChangeType(e.target.value);
                  setChangePage(1);
                }}
                className="px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">ทุกประเภทการเปลี่ยนแปลง</option>
                <option value="REVOKED">ถอดถอน/ยกเลิกสิทธิ์ (REVOKED)</option>
                <option value="GRANTED">เพิ่มสิทธิ์ใหม่ (GRANTED)</option>
                <option value="LEVEL_CHANGED">เปลี่ยนระดับสิทธิ์ (LEVEL_CHANGED)</option>
                <option value="FOLDER_ADDED">พบโฟลเดอร์ใหม่ (FOLDER_ADDED)</option>
                <option value="FOLDER_REMOVED">โฟลเดอร์ถูกลบ (FOLDER_REMOVED)</option>
              </select>

              <select
                value={changeRootFilter}
                onChange={(e) => {
                  setChangeRootFilter(e.target.value);
                  setChangePage(1);
                }}
                className="px-2.5 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg"
              >
                <option value="">ทุกโฟลเดอร์หลัก</option>
                {rootFolderNames.map((name) => (
                  <option key={name} value={name}>
                    {name}
                  </option>
                ))}
              </select>

              <div className="relative flex-1 min-w-[200px]">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-2.5 top-2.5" />
                <input
                  type="text"
                  value={changeSearch}
                  onChange={(e) => {
                    setChangeSearch(e.target.value);
                    setChangePage(1);
                  }}
                  placeholder="ค้นหาชื่อผู้ใช้ / โฟลเดอร์ / รายละเอียด..."
                  className="w-full pl-8 pr-3 py-1.5 text-xs bg-slate-50 border border-slate-200 rounded-lg focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:bg-white"
                />
              </div>
            </div>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-xs text-left">
              <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px] tracking-wider">
                <tr>
                  <th className="px-3.5 py-2.5">เวลาที่ตรวจพบ</th>
                  <th className="px-3 py-2.5">ประเภท</th>
                  <th className="px-3 py-2.5">ผู้ใช้ / Principal</th>
                  <th className="px-3 py-2.5">โฟลเดอร์</th>
                  <th className="px-3 py-2.5">การเปลี่ยนระดับสิทธิ์</th>
                  <th className="px-3 py-2.5">รายละเอียด</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100">
                {loadingChanges ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-12 text-center text-slate-400">
                      <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />
                      กำลังโหลดประวัติการเปลี่ยนแปลง...
                    </td>
                  </tr>
                ) : changes.length === 0 ? (
                  <tr>
                    <td colSpan={6} className="px-4 py-12 text-center text-slate-400">
                      ไม่พบการเปลี่ยนแปลงสิทธิ์ในช่วงเวลาที่เลือก
                    </td>
                  </tr>
                ) : (
                  changes.map((c) => {
                    const meta = CHANGE_BADGE_MAP[c.change_type] || {
                      label: c.change_type,
                      cls: "bg-slate-100 text-slate-700 border-slate-200",
                      icon: History,
                    };
                    const Icon = meta.icon;
                    return (
                      <tr key={c.id} className="hover:bg-slate-50/70">
                        <td className="px-3.5 py-2.5 whitespace-nowrap text-slate-600">
                          {formatDateTime(c.detected_at)}
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-md text-[11px] font-bold border whitespace-nowrap ${meta.cls}`}
                          >
                            <Icon className="w-3 h-3" />
                            {meta.label}
                          </span>
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="font-bold text-slate-900">
                            {c.username || c.principal_name}
                          </div>
                          {c.via_groups && c.via_groups.length > 0 && (
                            <div className="text-[10px] text-slate-500">
                              ผ่าน: {c.via_groups.join(", ")}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2.5">
                          <div className="font-semibold text-slate-800">
                            {stripServerPrefix(c.folder_path) || c.root_folder_name}
                          </div>
                          <div className="text-[10px] text-slate-400">
                            Level {c.depth}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <div className="flex items-center gap-1.5">
                            {c.previous_access_level ? (
                              <AccessBadge level={c.previous_access_level} />
                            ) : (
                              <span className="text-slate-400 text-[11px]">-</span>
                            )}
                            <span className="text-slate-400">→</span>
                            {c.new_access_level ? (
                              <AccessBadge level={c.new_access_level} />
                            ) : (
                              <span className="text-rose-600 text-[11px] font-bold">ไม่มีสิทธิ์</span>
                            )}
                          </div>
                        </td>
                        <td className="px-3 py-2.5 text-slate-700 max-w-[280px]">
                          {c.summary_th}
                        </td>
                      </tr>
                    );
                  })
                )}
              </tbody>
            </table>
          </div>
          {renderPagination(changePage, changesTotal, setChangePage)}
        </div>
      )}

      {/* TAB 4: Agent Config & PowerShell Script (Admin Only) */}
      {activeTab === "agent" && isSystemAdmin && (
        <div className="space-y-4">
          <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
            {/* Configuration Form */}
            <form
              onSubmit={handleSaveConfig}
              className="bg-white border border-slate-200 rounded-xl shadow-xs p-5 space-y-4"
            >
              <div className="flex items-center justify-between">
                <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                  <Settings className="w-4 h-4 text-blue-600" />
                  ตั้งค่าการรับข้อมูลจาก On-Premise Agent
                </h2>
                {loadingAgent && <Loader2 className="w-4 h-4 animate-spin text-slate-400" />}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">Server Name</label>
                  <input
                    type="text"
                    value={configDraft.server_name}
                    onChange={(e) =>
                      setConfigDraft((p) => ({ ...p, server_name: e.target.value }))
                    }
                    className="w-full px-3 py-2 border border-slate-200 rounded-lg"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">
                    เวลารันแนะนำ (Task Scheduler)
                  </label>
                  <input
                    type="text"
                    value={configDraft.schedule_hint}
                    onChange={(e) =>
                      setConfigDraft((p) => ({ ...p, schedule_hint: e.target.value }))
                    }
                    placeholder="03:30"
                    className="w-full px-3 py-2 border border-slate-200 rounded-lg font-mono"
                  />
                </div>
              </div>

              <div className="text-xs">
                <label className="block font-bold text-slate-700 mb-1">Root UNC Path</label>
                <input
                  type="text"
                  value={configDraft.root_path}
                  onChange={(e) =>
                    setConfigDraft((p) => ({ ...p, root_path: e.target.value }))
                  }
                  className="w-full px-3 py-2 border border-slate-200 rounded-lg font-mono"
                />
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
                <div>
                  <label className="block font-bold text-slate-700 mb-1">
                    โฟลเดอร์ที่ยกเว้น (บรรทัดละชื่อ)
                  </label>
                  <textarea
                    rows={3}
                    value={configDraft.excluded_folders_text}
                    onChange={(e) =>
                      setConfigDraft((p) => ({ ...p, excluded_folders_text: e.target.value }))
                    }
                    placeholder="System Volume Information&#10;$RECYCLE.BIN"
                    className="w-full px-3 py-2 border border-slate-200 rounded-lg font-mono text-[11px]"
                  />
                </div>
                <div>
                  <label className="block font-bold text-slate-700 mb-1">
                    Account/System ที่ยกเว้น (บรรทัดละชื่อ)
                  </label>
                  <textarea
                    rows={3}
                    value={configDraft.excluded_principals_text}
                    onChange={(e) =>
                      setConfigDraft((p) => ({
                        ...p,
                        excluded_principals_text: e.target.value,
                      }))
                    }
                    placeholder="NT AUTHORITY\SYSTEM&#10;BUILTIN\Administrators"
                    className="w-full px-3 py-2 border border-slate-200 rounded-lg font-mono text-[11px]"
                  />
                </div>
              </div>

              <div className="flex flex-wrap gap-4 text-xs">
                <label className="inline-flex items-center gap-2 font-semibold text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={configDraft.enabled}
                    onChange={(e) =>
                      setConfigDraft((p) => ({ ...p, enabled: e.target.checked }))
                    }
                  />
                  เปิดรับข้อมูล Snapshot จาก Agent
                </label>
                <label className="inline-flex items-center gap-2 font-semibold text-slate-700 cursor-pointer">
                  <input
                    type="checkbox"
                    checked={configDraft.include_in_daily_digest}
                    onChange={(e) =>
                      setConfigDraft((p) => ({
                        ...p,
                        include_in_daily_digest: e.target.checked,
                      }))
                    }
                  />
                  รวมสรุปในอีเมล 07:00 น. (Daily Digest)
                </label>
              </div>

              <div className="pt-2 flex justify-end">
                <button
                  type="submit"
                  disabled={savingConfig}
                  className="inline-flex items-center gap-1.5 px-4 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold cursor-pointer disabled:opacity-50"
                >
                  {savingConfig ? (
                    <Loader2 className="w-3.5 h-3.5 animate-spin" />
                  ) : (
                    <Save className="w-3.5 h-3.5" />
                  )}
                  บันทึกการตั้งค่า
                </button>
              </div>
            </form>

            {/* API Key & PowerShell Script Setup */}
            <div className="bg-white border border-slate-200 rounded-xl shadow-xs p-5 space-y-4">
              <h2 className="text-sm font-bold text-slate-900 flex items-center gap-2">
                <KeyRound className="w-4 h-4 text-amber-600" />
                API Key &amp; สคริปต์ PowerShell (Read-Only)
              </h2>

              <div className="bg-slate-50 border border-slate-200 rounded-lg p-3 space-y-2 text-xs">
                <div className="flex items-center justify-between gap-2">
                  <span className="font-bold text-slate-700">สถานะ API Key</span>
                  <span
                    className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                      config?.has_api_key
                        ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                        : "bg-amber-50 text-amber-800 border-amber-200"
                    }`}
                  >
                    {config?.has_api_key ? `ตั้งค่าแล้ว (${config.api_key_masked})` : "ยังไม่ได้สร้าง Key"}
                  </span>
                </div>

                {newApiKey && (
                  <div className="bg-amber-50 border border-amber-300 rounded-lg p-2.5 space-y-1.5">
                    <div className="text-[11px] font-bold text-amber-900">
                      ⚠️ API Key ใหม่ (แสดงครั้งเดียว โปรดคัดลอกทันที):
                    </div>
                    <div className="flex items-center gap-2">
                      <code className="flex-1 text-[11px] font-mono bg-white border border-amber-200 rounded px-2 py-1 break-all text-slate-900">
                        {newApiKey}
                      </code>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard.writeText(newApiKey);
                          setCopiedKey(true);
                          setTimeout(() => setCopiedKey(false), 2000);
                        }}
                        className="p-1.5 rounded bg-amber-600 hover:bg-amber-700 text-white cursor-pointer"
                        title="คัดลอก API Key"
                      >
                        {copiedKey ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                      </button>
                    </div>
                  </div>
                )}

                <div className="flex flex-wrap gap-2 pt-1">
                  <button
                    type="button"
                    onClick={handleRotateKey}
                    disabled={rotatingKey}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold cursor-pointer disabled:opacity-50"
                  >
                    {rotatingKey ? (
                      <Loader2 className="w-3.5 h-3.5 animate-spin" />
                    ) : (
                      <KeyRound className="w-3.5 h-3.5" />
                    )}
                    {config?.has_api_key ? "Rotate API Key ใหม่" : "สร้าง API Key"}
                  </button>
                  <button
                    type="button"
                    onClick={handleDownloadScript}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" />
                    ดาวน์โหลด Invoke-CiamFileShareSync.ps1
                  </button>
                </div>
              </div>

              <div className="space-y-2 text-xs">
                <div className="flex items-center justify-between">
                  <span className="font-bold text-slate-700 flex items-center gap-1.5">
                    <Terminal className="w-3.5 h-3.5 text-slate-500" />
                    คำสั่งตั้ง Task Scheduler บนเครื่อง wa-files
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard.writeText(schtasksCmd);
                      setCopiedSchtasks(true);
                      setTimeout(() => setCopiedSchtasks(false), 2000);
                    }}
                    className="inline-flex items-center gap-1 text-[11px] font-bold text-blue-600 hover:underline cursor-pointer"
                  >
                    {copiedSchtasks ? <Check className="w-3 h-3" /> : <Copy className="w-3 h-3" />}
                    {copiedSchtasks ? "คัดลอกแล้ว" : "คัดลอก"}
                  </button>
                </div>
                <pre className="p-3 bg-slate-950 text-slate-100 rounded-lg text-[10px] font-mono overflow-x-auto whitespace-pre-wrap break-all">
                  {schtasksCmd}
                </pre>
                <p className="text-[11px] text-slate-500">
                  * สคริปต์ทำงานแบบ <strong>Read-Only 100%</strong> (ใช้ Get-SmbShare, Get-Acl และ Get-ADGroupMember เท่านั้น ไม่แก้ไขสิทธิ์ใดๆ บนเซิร์ฟเวอร์) โดยส่งข้อมูลผ่าน HTTPS Port 443 และรับ Key ผ่านพารามิเตอร์{" "}
                  <code className="font-mono bg-slate-100 px-1 rounded">-ApiKey</code> (ไม่ฝัง API Key จริงในไฟล์สคริปต์ที่ดาวน์โหลด)
                </p>
              </div>
            </div>
          </div>

          {/* Sync Runs History */}
          <div className="bg-white border border-slate-200 rounded-xl shadow-xs overflow-hidden">
            <div className="px-4 py-3 border-b border-slate-200 flex items-center justify-between">
              <h3 className="text-sm font-bold text-slate-900">ประวัติการรับข้อมูล (Sync Runs)</h3>
              <span className="text-xs text-slate-500">{runs.length} รอบล่าสุด</span>
            </div>
            <div className="overflow-x-auto">
              <table className="w-full text-xs text-left">
                <thead className="bg-slate-50 border-b border-slate-200 text-slate-600 uppercase text-[10px]">
                  <tr>
                    <th className="px-3.5 py-2.5">Run Code</th>
                    <th className="px-3 py-2.5">เวลาเริ่ม</th>
                    <th className="px-3 py-2.5">Agent Host</th>
                    <th className="px-3 py-2.5">สถานะ</th>
                    <th className="px-3 py-2.5">โฟลเดอร์ / สิทธิ์ / ผู้ใช้</th>
                    <th className="px-3 py-2.5">เปลี่ยนแปลง (+ / - / ~)</th>
                    <th className="px-3 py-2.5">เวลาทำงาน</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-slate-100">
                  {runs.length === 0 ? (
                    <tr>
                      <td colSpan={7} className="px-4 py-8 text-center text-slate-400">
                        ยังไม่มีประวัติการซิงก์
                      </td>
                    </tr>
                  ) : (
                    runs.map((r) => (
                      <tr key={r.id} className="hover:bg-slate-50/70">
                        <td className="px-3.5 py-2.5 font-mono text-[11px] font-bold text-slate-800">
                          {r.run_code}
                          {r.is_baseline && (
                            <span className="ml-1.5 px-1.5 py-0.5 rounded bg-blue-50 text-blue-700 text-[9px]">
                              BASELINE
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap text-slate-600">
                          {formatDateTime(r.started_at)}
                        </td>
                        <td className="px-3 py-2.5 font-mono text-[11px] text-slate-600">
                          {r.agent_host || "-"}
                        </td>
                        <td className="px-3 py-2.5">
                          <span
                            className={`px-2 py-0.5 rounded-full text-[10px] font-bold border ${
                              r.status === "SUCCESS"
                                ? "bg-emerald-50 text-emerald-700 border-emerald-200"
                                : "bg-rose-50 text-rose-700 border-rose-200"
                            }`}
                          >
                            {r.status}
                          </span>
                          {r.error_message && (
                            <div className="text-[10px] text-rose-600 mt-0.5 max-w-[200px] truncate" title={r.error_message}>
                              {r.error_message}
                            </div>
                          )}
                        </td>
                        <td className="px-3 py-2.5 text-slate-700">
                          {r.total_folders} / {r.total_entries} / {r.total_unique_users}
                        </td>
                        <td className="px-3 py-2.5 whitespace-nowrap">
                          <span className="text-emerald-700 font-semibold">+{r.granted_count}</span>{" "}
                          / <span className="text-rose-700 font-semibold">-{r.revoked_count}</span>{" "}
                          / <span className="text-amber-700 font-semibold">~{r.changed_count}</span>
                        </td>
                        <td className="px-3 py-2.5 text-slate-500 font-mono text-[11px]">
                          {(r.duration_ms / 1000).toFixed(2)}s
                        </td>
                      </tr>
                    ))
                  )}
                </tbody>
              </table>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default function FileSharesPage() {
  return (
    <Suspense
      fallback={
        <div className="p-10 text-center text-slate-400 text-xs">
          <Loader2 className="w-5 h-5 animate-spin mx-auto mb-2" />
          กำลังโหลดหน้าสิทธิ์ File Share...
        </div>
      }
    >
      <FileSharesPageContent />
    </Suspense>
  );
}
