"use client";

import { useEffect, useState, useMemo, Suspense } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";
import {
  Users,
  Search,
  UserX,
  AlertTriangle,
  Layers,
  Shield,
  CheckCircle2,
  UserCheck,
  UserPlus,
  Plus,
  Loader2,
  Check,
  ChevronLeft,
  ChevronRight,
  ChevronsLeft,
  ChevronsRight,
  ExternalLink,
  ShieldAlert,
  Crown,
  Zap,
  Link2 as LinkIcon,
  Key,
  Copy,
  XCircle,
  Send,
  RefreshCw,
  ArrowUpDown,
  ArrowUp,
  ArrowDown,
  Settings,
  Lock,
  Unlock,
  X,
  Clock,
  FolderLock,
  Download,
} from "lucide-react";
import {
  ciamApi,
  UserListItem,
  ConnectedApp,
  UserCreateResponse,
  UserActivateResponse,
  AppAccountSummary,
  LocalPortalAccountResponse,
  FileSharePermissionItem,
} from "@/lib/api";
import { formatDate, formatDateTime } from "@/lib/date";
import * as XLSX from "xlsx";

function ExcelIcon({ className = "w-4 h-4" }: { className?: string }) {
  return (
    <svg className={className} viewBox="0 0 24 24" fill="none" xmlns="http://www.w3.org/2000/svg">
      <path
        d="M14 2H6C4.89543 2 4 2.89543 4 4V20C4 21.1046 4.89543 22 6 22H18C19.1046 22 20 21.1046 20 20V8L14 2Z"
        fill="#107C41"
      />
      <path
        d="M14 2V8H20"
        fill="#185C37"
      />
      <path
        d="M7.5 12.5L10.5 17.5M10.5 12.5L7.5 17.5"
        stroke="white"
        strokeWidth="1.8"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <rect x="13" y="12.5" width="4.5" height="1.2" fill="white" rx="0.3" />
      <rect x="13" y="14.5" width="4.5" height="1.2" fill="white" rx="0.3" />
      <rect x="13" y="16.5" width="4.5" height="1.2" fill="white" rx="0.3" />
    </svg>
  );
}

function DirectoryPageContent() {
  const searchParams = useSearchParams();
  const ghostParam = searchParams.get("ghostOnly") || searchParams.get("has_ghost");
  const appCodeParam = searchParams.get("app_code") || searchParams.get("app");
  const statusParam = searchParams.get("status");
  const searchParam = searchParams.get("search");

  const [users, setUsers] = useState<UserListItem[]>([]);
  const [apps, setApps] = useState<ConnectedApp[]>([]);
  const [adminRoles, setAdminRoles] = useState<Record<string, string>>({});
  const [loading, setLoading] = useState(true);
  const [search, setSearch] = useState("");
  const [debouncedSearch, setDebouncedSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("active");
  const [appFilter, setAppFilter] = useState("");
  const [ghostOnly, setGhostOnly] = useState(false);
  const [filtersReady, setFiltersReady] = useState(false);
  const [selectedUser, setSelectedUser] = useState<UserListItem | null>(null);
  const [selectedUserFileShares, setSelectedUserFileShares] = useState<FileSharePermissionItem[]>([]);
  const [loadingUserFileShares, setLoadingUserFileShares] = useState(false);
  const [exportingUserFileShare, setExportingUserFileShare] = useState(false);

  // Debounce search input by 300ms for instant real-time typing response
  useEffect(() => {
    const handler = setTimeout(() => {
      setDebouncedSearch(search);
    }, 300);
    return () => clearTimeout(handler);
  }, [search]);

  // Initialize filters with URL query parameter priority over localStorage
  useEffect(() => {
    const isGhostFromUrl = ghostParam === "true" || ghostParam === "1";

    if (isGhostFromUrl) {
      setGhostOnly(true);
      setStatusFilter(statusParam || "all");
      setAppFilter(appCodeParam || "");
      setSearch(searchParam || "");
      setDebouncedSearch(searchParam || "");
    } else if (appCodeParam) {
      setAppFilter(appCodeParam);
      setStatusFilter(statusParam || "all");
      setGhostOnly(false);
      setSearch(searchParam || "");
      setDebouncedSearch(searchParam || "");
    } else {
      try {
        const savedStatus = localStorage.getItem("ciam_dir_status");
        if (savedStatus) setStatusFilter(savedStatus);
        const savedApp = localStorage.getItem("ciam_dir_app");
        if (savedApp !== null) setAppFilter(savedApp);
      } catch {}
      setGhostOnly(false);
    }

    try {
      // Clean up any old sticky ghost-only filter so directory starts clean
      localStorage.removeItem("ciam_dir_ghost");
    } catch {}
    setFiltersReady(true);
  }, [ghostParam, appCodeParam, statusParam, searchParam]);

  const handleStatusFilterChange = (val: string) => {
    setStatusFilter(val);
    if (val === "all" || val === "ad_active" || val === "terminated") {
      setGhostOnly(false);
    }
    try {
      localStorage.setItem("ciam_dir_status", val);
    } catch {}
  };

  const handleAppFilterChange = (val: string) => {
    setAppFilter(val);
    try {
      localStorage.setItem("ciam_dir_app", val);
    } catch {}
  };

  const handleGhostToggle = () => {
    setGhostOnly((prev) => {
      const next = !prev;
      if (next && (statusFilter === "ad_active" || statusFilter === "terminated")) {
        setStatusFilter("all");
      }
      return next;
    });
  };

  // Role Management State
  const [selectedRole, setSelectedRole] = useState("PORTAL_USER");
  const [roleSaving, setRoleSaving] = useState(false);
  const [roleSaveMessage, setRoleSaveMessage] = useState<string | null>(null);

  // Pagination State
  const [currentPage, setCurrentPage] = useState(1);
  const [pageSize, setPageSize] = useState(25);

  // Create User Modal State (One-Way AD Assignment vs New Local Account)
  const [isCreateModalOpen, setIsCreateModalOpen] = useState(false);
  const [createMode, setCreateMode] = useState<"ad_assign" | "local_create">("ad_assign");
  const [adPoolUsers, setAdPoolUsers] = useState<UserListItem[]>([]);
  const [adSearchQuery, setAdSearchQuery] = useState("");
  const [selectedAdUser, setSelectedAdUser] = useState<UserListItem | null>(null);
  const [createForm, setCreateForm] = useState({
    employee_id: "",
    username: "",
    full_name: "",
    email: "",
    department: "",
    telephone: "",
    telegram_id: "",
    password: "",
    must_change_password: true,
  });
  const [selectedSpokes, setSelectedSpokes] = useState<Record<number, { selected: boolean; group_name: string }>>({});
  const [createLoading, setCreateLoading] = useState(false);
  const [createResult, setCreateResult] = useState<UserCreateResponse | null>(null);
  const [createError, setCreateError] = useState<string | null>(null);
  const [copiedCreatePwd, setCopiedCreatePwd] = useState(false);

  // Activate User Modal State
  const [isActivateModalOpen, setIsActivateModalOpen] = useState(false);
  const [activateTarget, setActivateTarget] = useState<UserListItem | null>(null);
  const [activateReason, setActivateReason] = useState("พนักงานกลับมาปฏิบัติงาน / HR อนุมัติคืนสิทธิ์");
  const [activateLoading, setActivateLoading] = useState(false);
  const [activateResult, setActivateResult] = useState<UserActivateResponse | null>(null);

  // Identity Link Modal State
  const [isLinkModalOpen, setIsLinkModalOpen] = useState(false);
  const [linkTargetAccount, setLinkTargetAccount] = useState<{
    mapping_id?: number;
    source_user_id?: number;
    app_name: string;
    app_username: string;
    current_identity_name: string;
  } | null>(null);
  const [linkTargetIdentityId, setLinkTargetIdentityId] = useState<number | "">("");
  const [linkReason, setLinkReason] = useState("ชื่อสะกดไม่ตรงกันในระบบลูก (Spelling mismatch) - ขอผูกเข้ากับตัวตนหลักใน AD");
  const [linkSearchAd, setLinkSearchAd] = useState("");
  const [linkLoading, setLinkLoading] = useState(false);
  const [linkError, setLinkError] = useState<string | null>(null);
  const [linkSuccessMsg, setLinkSuccessMsg] = useState<string | null>(null);

  // Exception Modal State
  const [isExceptionModalOpen, setIsExceptionModalOpen] = useState(false);
  const [exceptionTarget, setExceptionTarget] = useState<{
    mapping_id?: number;
    identity_id?: number;
    name: string;
    app_name?: string;
    current_type?: string;
    current_reason?: string;
  } | null>(null);
  const [exceptionType, setExceptionType] = useState("NAME_MISMATCH");
  const [exceptionReason, setExceptionReason] = useState("");
  const [exceptionLoading, setExceptionLoading] = useState(false);
  const [exceptionError, setExceptionError] = useState<string | null>(null);
  const [exceptionSuccessMsg, setExceptionSuccessMsg] = useState<string | null>(null);

  // Local Portal Account Modal State
  const [isLocalAccountModalOpen, setIsLocalAccountModalOpen] = useState(false);
  const [localAccountTarget, setLocalAccountTarget] = useState<UserListItem | null>(null);
  const [localPassword, setLocalPassword] = useState("");
  const [localNotes, setLocalNotes] = useState("");
  const [localAccountLoading, setLocalAccountLoading] = useState(false);
  const [localAccountError, setLocalAccountError] = useState<string | null>(null);
  const [localAccountResult, setLocalAccountResult] = useState<LocalPortalAccountResponse | null>(null);
  const [copiedPassword, setCopiedPassword] = useState(false);
  const [localMustChangePassword, setLocalMustChangePassword] = useState(true);

  // Assign Spoke App to Existing User State
  const [isAssignAppOpen, setIsAssignAppOpen] = useState(false);
  const [assignAppId, setAssignAppId] = useState<number | "">("");
  const [assignAppUsername, setAssignAppUsername] = useState("");
  const [assignAppRole, setAssignAppRole] = useState("Standard User");
  const [assignAppLoading, setAssignAppLoading] = useState(false);
  const [assignAppError, setAssignAppError] = useState<string | null>(null);

  // Telegram Direct Message Test State
  const [testingDmUserId, setTestingDmUserId] = useState<number | null>(null);

  // Table Sorting State (Point 1: Click header to sort)
  type SortField = "name" | "department" | "ad_status" | "spokes" | "last_access";
  type SortOrder = "asc" | "desc";
  const [sortField, setSortField] = useState<SortField>("name");
  const [sortOrder, setSortOrder] = useState<SortOrder>("asc");

  const handleSort = (field: SortField) => {
    if (sortField === field) {
      if (sortOrder === "asc") {
        setSortOrder("desc");
      } else {
        // Reset to default sort by name asc
        setSortField("name");
        setSortOrder("asc");
      }
    } else {
      setSortField(field);
      setSortOrder("asc");
    }
  };

  const renderSortIcon = (field: SortField) => {
    if (sortField !== field) {
      return <ArrowUpDown className="w-3.5 h-3.5 text-slate-400 group-hover:text-slate-600 transition-colors shrink-0" />;
    }
    return sortOrder === "asc" ? (
      <ArrowUp className="w-3.5 h-3.5 text-blue-600 font-bold shrink-0" />
    ) : (
      <ArrowDown className="w-3.5 h-3.5 text-blue-600 font-bold shrink-0" />
    );
  };

  const [isSyncingAd, setIsSyncingAd] = useState(false);
  const handleSyncAd = async () => {
    setIsSyncingAd(true);
    try {
      const res = await ciamApi.syncAdDirectory();
      if (res.success) {
        alert(`✅ ${res.message}`);
        await fetchUsers();
      } else {
        alert(`⚠️ ${res.message}`);
      }
    } catch (err: any) {
      alert(`❌ เกิดข้อผิดพลาดในการซิงก์ AD: ${err.message || err}`);
    } finally {
      setIsSyncingAd(false);
    }
  };

  const handleTestUserTelegramDm = async (user: UserListItem) => {
    if (!user.telegram_id) {
      alert(`ผู้ใช้ ${user.full_name} ยังไม่มีหมายเลข Telegram ID ในระบบ (AD Pager ว่าง)`);
      return;
    }
    try {
      setTestingDmUserId(user.id);
      const res = await ciamApi.testUserTelegramDm(user.id);
      alert(res.message);
    } catch (err: any) {
      alert(`ไม่สามารถส่งข้อความ DM ได้: ${err.message || err}`);
    } finally {
      setTestingDmUserId(null);
    }
  };

  const fetchUsers = async (searchTerm?: string) => {
    try {
      setLoading(true);
      const querySearch = searchTerm !== undefined ? searchTerm : debouncedSearch;
      const data = await ciamApi.getUsers({
        search: querySearch.trim() || undefined,
        status: statusFilter || undefined,
        app_code: appFilter || undefined,
        has_ghost: ghostOnly ? true : undefined,
      });
      setUsers(data);
    } catch (err) {
      console.error("Error fetching users:", err);
    } finally {
      setLoading(false);
    }
  };

  const fetchAdminUsers = async () => {
    try {
      const admins = await ciamApi.getAdminUsers();
      const roleMap: Record<string, string> = {};
      admins.forEach((a) => {
        roleMap[a.username.toLowerCase()] = a.role;
      });
      setAdminRoles(roleMap);
    } catch (err) {
      console.error("Error fetching admin roles:", err);
    }
  };

  const fetchApplications = async () => {
    try {
      const appList = await ciamApi.getApplications();
      setApps(appList);
      const initialSpokes: Record<number, { selected: boolean; group_name: string }> = {};
      appList.forEach((app) => {
        let defaultRole = "Standard User";
        if (app.app_code === "irm") defaultRole = "PU User";
        else if (app.app_code === "qms") defaultRole = "QA Inspector";
        initialSpokes[app.id] = { selected: false, group_name: defaultRole };
      });
      setSelectedSpokes(initialSpokes);
    } catch (err) {
      console.error("Error fetching applications:", err);
    }
  };

  useEffect(() => {
    try {
      const savedLimit = localStorage.getItem("ciam_directory_page_size");
      if (savedLimit !== null) {
        const parsed = parseInt(savedLimit, 10);
        if ([0, 25, 50, 100].includes(parsed)) {
          setPageSize(parsed);
        }
      }
    } catch {}
    fetchApplications();
    fetchAdminUsers();
  }, []);

  useEffect(() => {
    if (!filtersReady) return;
    setCurrentPage(1);
    fetchUsers(debouncedSearch);
  }, [filtersReady, statusFilter, appFilter, ghostOnly, debouncedSearch]);

  const handleSearchSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    setCurrentPage(1);
    setDebouncedSearch(search);
    fetchUsers(search);
  };

  // When selectedUser changes, initialize selectedRole and reset assign app state
  useEffect(() => {
    if (selectedUser) {
      const currentRole = adminRoles[selectedUser.username.toLowerCase()] || "PORTAL_USER";
      setSelectedRole(currentRole);
      setRoleSaveMessage(null);
      setIsAssignAppOpen(false);
      setAssignAppId("");
      setAssignAppUsername(selectedUser.username);
      setAssignAppRole("Standard User");
      setAssignAppError(null);
    }
  }, [selectedUser, adminRoles]);

  const handleSaveRole = async () => {
    if (!selectedUser) return;
    try {
      setRoleSaving(true);
      setRoleSaveMessage(null);
      await ciamApi.updateUserRole(selectedUser.username, selectedRole);
      setAdminRoles((prev) => ({
        ...prev,
        [selectedUser.username.toLowerCase()]: selectedRole,
      }));
      setRoleSaveMessage("อัปเดตสิทธิ์สำเร็จแล้ว");
      setTimeout(() => setRoleSaveMessage(null), 3000);
    } catch (err: any) {
      alert(`อัปเดตสิทธิ์ล้มเหลว: ${err.message}`);
    } finally {
      setRoleSaving(false);
    }
  };

  const handleAssignSpokeApp = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!selectedUser || !assignAppId) return;

    try {
      setAssignAppLoading(true);
      setAssignAppError(null);
      const res = await ciamApi.assignSpokeApp(selectedUser.id, {
        application_id: Number(assignAppId),
        app_username: assignAppUsername.trim() || selectedUser.username,
        app_group_name: assignAppRole.trim() || "Standard User",
      });
      alert(res.message || "มอบสิทธิ์ระบบลูกสำเร็จเรียบร้อย");
      setIsAssignAppOpen(false);
      // Refresh user detail & users list
      const refreshed = await ciamApi.getUserDetail(selectedUser.id);
      setSelectedUser(refreshed.user);
      await fetchUsers();
    } catch (err: any) {
      setAssignAppError(err.message || "เกิดข้อผิดพลาดในการมอบสิทธิ์ระบบลูก");
    } finally {
      setAssignAppLoading(false);
    }
  };

  // Calculate Sorting & Pagination
  const sortedUsers = useMemo(() => {
    if (!sortField) return users;
    return [...users].sort((a, b) => {
      let cmp = 0;
      if (sortField === "name") {
        // Prioritize actual employee accounts over branch shop VPN accounts
        const aIsShop = a.is_ad_account === false && (
          a.username.toLowerCase().startsWith("wa-shop") ||
          a.username.toLowerCase().startsWith("ws-") ||
          a.username.toLowerCase().includes("shop") ||
          /^\d{2}/.test(a.username)
        );
        const bIsShop = b.is_ad_account === false && (
          b.username.toLowerCase().startsWith("wa-shop") ||
          b.username.toLowerCase().startsWith("ws-") ||
          b.username.toLowerCase().includes("shop") ||
          /^\d{2}/.test(b.username)
        );
        if (aIsShop !== bIsShop) {
          return aIsShop ? 1 : -1;
        }

        const aName = (a.full_name || a.username || "").toLowerCase();
        const bName = (b.full_name || b.username || "").toLowerCase();
        cmp = aName.localeCompare(bName, "th");
        return sortOrder === "asc" ? cmp : -cmp;
      } else if (sortField === "department") {
        const aDept = (a.department || "").toLowerCase();
        const bDept = (b.department || "").toLowerCase();
        cmp = aDept.localeCompare(bDept, "th");
      } else if (sortField === "ad_status") {
        const aScore = a.is_ad_account === false ? 0 : a.is_active_in_ad ? 2 : 1;
        const bScore = b.is_ad_account === false ? 0 : b.is_active_in_ad ? 2 : 1;
        cmp = aScore - bScore;
      } else if (sortField === "spokes") {
        cmp = (a.connected_apps?.length || 0) - (b.connected_apps?.length || 0);
      } else if (sortField === "last_access") {
        const aDays = a.days_since_last_access !== null && a.days_since_last_access !== undefined ? a.days_since_last_access : 999999;
        const bDays = b.days_since_last_access !== null && b.days_since_last_access !== undefined ? b.days_since_last_access : 999999;
        cmp = aDays - bDays;
      }
      return sortOrder === "asc" ? cmp : -cmp;
    });
  }, [users, sortField, sortOrder]);

  const totalUsers = sortedUsers.length;
  const effectivePageSize = pageSize === 0 ? (totalUsers || 1) : pageSize;
  const totalPages = Math.max(1, Math.ceil(totalUsers / effectivePageSize));
  const safeCurrentPage = Math.min(Math.max(1, currentPage), totalPages);
  const paginatedUsers = pageSize === 0 ? sortedUsers : sortedUsers.slice((safeCurrentPage - 1) * effectivePageSize, safeCurrentPage * effectivePageSize);
  const startIndex = totalUsers === 0 ? 0 : (safeCurrentPage - 1) * effectivePageSize + 1;
  const endIndex = Math.min(safeCurrentPage * effectivePageSize, totalUsers);

  const handlePageChange = (page: number) => {
    setCurrentPage(page);
    window.scrollTo({ top: 0, behavior: "smooth" });
  };

  const provisionableApps = useMemo(() => {
    const directInfraCodes = new Set(["ad", "m365", "pfsense_ho", "pfsense_fac", "sap_b1", "wa_rdt2"]);
    return apps.filter((a) => a.is_active && !directInfraCodes.has(a.app_code.toLowerCase()));
  }, [apps]);

  const adCandidatesForModal = useMemo(() => {
    const source = adPoolUsers.length > 0 ? adPoolUsers : users;
    const q = adSearchQuery.trim().toLowerCase();
    return source
      .filter((u) => u.is_ad_account !== false && u.is_active_in_ad)
      .filter((u) => {
        if (!q) return true;
        return (
          u.username.toLowerCase().includes(q) ||
          u.full_name.toLowerCase().includes(q) ||
          (u.department && u.department.toLowerCase().includes(q)) ||
          (u.employee_id && u.employee_id.toLowerCase().includes(q))
        );
      });
  }, [adPoolUsers, users, adSearchQuery]);

  const resetSelectedSpokes = () => {
    const resetMap: Record<number, { selected: boolean; group_name: string }> = {};
    apps.forEach((app) => {
      let defaultRole = "Standard User";
      if (app.app_code === "irm") defaultRole = "PU User";
      else if (app.app_code === "qms") defaultRole = "QA Inspector";
      resetMap[app.id] = { selected: false, group_name: defaultRole };
    });
    setSelectedSpokes(resetMap);
  };

  const handleOpenCreateModal = async () => {
    setCreateResult(null);
    setCreateError(null);
    setCreateMode("ad_assign");
    setAdSearchQuery("");
    setSelectedAdUser(null);
    setCopiedCreatePwd(false);
    resetSelectedSpokes();
    setCreateForm({
      employee_id: "",
      username: "",
      full_name: "",
      email: "",
      department: "",
      telephone: "",
      telegram_id: "",
      password: "",
      must_change_password: true,
    });
    setIsCreateModalOpen(true);
    try {
      const adList = await ciamApi.getUsers({ status: "ad_active" });
      setAdPoolUsers(adList);
    } catch {
      // Fallback to currently loaded users list
    }
  };

  const handleCreateSubmit = async (e: React.FormEvent) => {
    e.preventDefault();

    const target_spokes = Object.entries(selectedSpokes)
      .filter(([_, val]) => val.selected)
      .map(([appId, val]) => ({
        application_id: Number(appId),
        group_name: val.group_name || "Standard User",
      }));

    if (createMode === "ad_assign") {
      if (!selectedAdUser) {
        setCreateError("กรุณาค้นหาและเลือกพนักงานที่มีบัญชีใน Active Directory ก่อน");
        return;
      }
      if (target_spokes.length === 0) {
        setCreateError("กรุณาเลือกอย่างน้อย 1 ระบบลูก (Spoke App) ที่ต้องการเพิ่มสิทธิ์");
        return;
      }

      try {
        setCreateLoading(true);
        setCreateError(null);
        const res = await ciamApi.createUser({
          employee_id: selectedAdUser.employee_id || undefined,
          username: selectedAdUser.username,
          full_name: selectedAdUser.full_name,
          email: selectedAdUser.email || undefined,
          department: selectedAdUser.department || undefined,
          telephone: selectedAdUser.telephone || undefined,
          telegram_id: selectedAdUser.telegram_id || undefined,
          create_in_ad: true,
          target_spokes,
        });
        setCreateResult(res);
        await fetchUsers();
        await fetchAdminUsers();
      } catch (err: any) {
        setCreateError(err.message || "เกิดข้อผิดพลาดในการเพิ่มผู้ใช้ AD เข้า Spoke App");
      } finally {
        setCreateLoading(false);
      }
      return;
    }

    // Local Account creation mode (create_in_ad = false)
    if (!createForm.username.trim() || !createForm.full_name.trim()) {
      setCreateError("กรุณากรอก Username และชื่อ-นามสกุล");
      return;
    }

    try {
      setCreateLoading(true);
      setCreateError(null);

      const res = await ciamApi.createUser({
        employee_id: createForm.employee_id.trim() || undefined,
        username: createForm.username.trim(),
        full_name: createForm.full_name.trim(),
        email: createForm.email.trim() || undefined,
        department: createForm.department.trim() || undefined,
        telephone: createForm.telephone.trim() || undefined,
        telegram_id: createForm.telegram_id.trim() || undefined,
        create_in_ad: false,
        password: createForm.password.trim() || undefined,
        must_change_password: createForm.must_change_password,
        target_spokes,
      });

      setCreateResult(res);
      await fetchUsers();
      await fetchAdminUsers();
    } catch (err: any) {
      setCreateError(err.message || "เกิดข้อผิดพลาดในการสร้างบัญชี Local Account");
    } finally {
      setCreateLoading(false);
    }
  };

  const handleOpenActivateModal = (user: UserListItem) => {
    setActivateTarget(user);
    setActivateReason("พนักงานกลับมาปฏิบัติงาน / HR อนุมัติคืนสิทธิ์");
    setActivateResult(null);
    setIsActivateModalOpen(true);
  };

  const handleActivateSubmit = async () => {
    if (!activateTarget) return;
    try {
      setActivateLoading(true);
      const res = await ciamApi.activateUser(activateTarget.id, activateReason);
      setActivateResult(res);
      await fetchUsers();
      if (selectedUser && selectedUser.id === activateTarget.id) {
        setSelectedUser(null);
      }
    } catch (err: any) {
      alert(`การเปิดสิทธิ์คืนล้มเหลว: ${err.message}`);
    } finally {
      setActivateLoading(false);
    }
  };

  const handleInspectUser = async (user: UserListItem) => {
    setSelectedUser(user);
    setSelectedUserFileShares([]);
    setLoadingUserFileShares(true);
    try {
      const detail = await ciamApi.getUserDetail(user.id);
      if (detail?.user) {
        setSelectedUser((prev) => (prev && prev.id === user.id ? detail.user : prev));
      }
    } catch {
      // Keep list summary fallback if detail fetch fails
    }
    try {
      const fsItems = await ciamApi.getFileShareUserAccess(user.username);
      setSelectedUserFileShares(fsItems || []);
    } catch {
      setSelectedUserFileShares([]);
    } finally {
      setLoadingUserFileShares(false);
    }
  };

  const handleDownloadUserFileShareExcel = async (username: string) => {
    setExportingUserFileShare(true);
    try {
      const { blob, filename } = await ciamApi.exportFileShareReport("xlsx", { username });
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = filename;
      document.body.appendChild(a);
      a.click();
      document.body.removeChild(a);
      URL.revokeObjectURL(url);
    } catch (err: any) {
      alert(`ดาวน์โหลดรายงาน File Share ไม่สำเร็จ: ${err.message}`);
    } finally {
      setExportingUserFileShare(false);
    }
  };

  // Link & Exception Handlers
  const handleOpenLinkModalForAccount = (app: AppAccountSummary, user: UserListItem) => {
    setLinkTargetAccount({
      mapping_id: app.mapping_id,
      source_user_id: user.id,
      app_name: app.app_name,
      app_username: app.app_username,
      current_identity_name: user.full_name,
    });
    setLinkTargetIdentityId("");
    setLinkSearchAd("");
    setLinkReason(`ชื่อสะกดไม่ตรงกันใน ${app.app_name} (${app.app_username}) ผูกเข้ากับตัวตนหลักใน AD`);
    setLinkError(null);
    setLinkSuccessMsg(null);
    setIsLinkModalOpen(true);
  };

  const handleOpenLinkModalForUser = (user: UserListItem) => {
    const firstMapping = user.connected_apps[0];
    setLinkTargetAccount({
      mapping_id: firstMapping?.mapping_id,
      source_user_id: user.id,
      app_name: firstMapping ? firstMapping.app_name : "ระบบลูก",
      app_username: firstMapping ? firstMapping.app_username : user.username,
      current_identity_name: user.full_name,
    });
    setLinkTargetIdentityId("");
    setLinkSearchAd("");
    setLinkReason(`ชื่อสะกดไม่ตรงกัน หรือเป็นบัญชีระบบลูก (${user.username}) ผูกเข้ากับตัวตนหลักใน AD`);
    setLinkError(null);
    setLinkSuccessMsg(null);
    setIsLinkModalOpen(true);
  };

  const handleLinkSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!linkTargetAccount || !linkTargetIdentityId) {
      setLinkError("กรุณาเลือกตัวตนหลักใน Active Directory ที่ต้องการผูก");
      return;
    }
    if (!linkReason.trim()) {
      setLinkError("กรุณาระบุเหตุผลการผูกบัญชี");
      return;
    }

    try {
      setLinkLoading(true);
      setLinkError(null);
      let res;
      if (linkTargetAccount.mapping_id) {
        res = await ciamApi.linkAccountToIdentity(linkTargetAccount.mapping_id, {
          target_identity_id: Number(linkTargetIdentityId),
          reason: linkReason.trim(),
        });
      } else if (linkTargetAccount.source_user_id) {
        res = await ciamApi.mergeIdentityToTarget(linkTargetAccount.source_user_id, Number(linkTargetIdentityId), {
          target_identity_id: Number(linkTargetIdentityId),
          reason: linkReason.trim(),
        });
      } else {
        throw new Error("ไม่พบข้อมูลบัญชีต้นทาง");
      }

      setLinkSuccessMsg(res.message);
      await fetchUsers();
      if (selectedUser) {
        setSelectedUser(null);
      }
    } catch (err: any) {
      setLinkError(err.message || "เกิดข้อผิดพลาดในการผูกบัญชี");
    } finally {
      setLinkLoading(false);
    }
  };

  const handleOpenExceptionModalForAccount = (app: AppAccountSummary, user: UserListItem) => {
    setExceptionTarget({
      mapping_id: app.mapping_id,
      identity_id: user.id,
      name: `${app.app_name} (${app.app_username})`,
      app_name: app.app_name,
      current_type: app.exception_type || undefined,
      current_reason: app.exception_reason || undefined,
    });
    setExceptionType(app.exception_type || "NAME_MISMATCH");
    setExceptionReason(app.exception_reason || "ชื่อผู้ใช้สะกดไม่ตรงกับ Active Directory (เป็นคนเดียวกัน ได้รับการรับรองแล้ว)");
    setExceptionError(null);
    setExceptionSuccessMsg(null);
    setIsExceptionModalOpen(true);
  };

  const handleOpenExceptionModalForUser = (user: UserListItem) => {
    setExceptionTarget({
      identity_id: user.id,
      name: `${user.full_name} (${user.username})`,
      current_type: user.exception_type || undefined,
      current_reason: user.exception_reason || undefined,
    });
    setExceptionType(user.exception_type || "NAME_MISMATCH");
    setExceptionReason(user.exception_reason || "ชื่อผู้ใช้สะกดไม่ตรงกับ Active Directory (เป็นคนเดียวกัน ได้รับการรับรองแล้ว)");
    setExceptionError(null);
    setExceptionSuccessMsg(null);
    setIsExceptionModalOpen(true);
  };

  const handleExceptionSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!exceptionTarget) return;
    if (!exceptionReason.trim()) {
      setExceptionError("กรุณาระบุเหตุผลการอนุมัติข้อยกเว้น");
      return;
    }

    try {
      setExceptionLoading(true);
      setExceptionError(null);
      let res;
      if (exceptionTarget.mapping_id) {
        res = await ciamApi.approveAccountException(exceptionTarget.mapping_id, {
          exception_type: exceptionType,
          reason: exceptionReason.trim(),
        });
      } else if (exceptionTarget.identity_id) {
        res = await ciamApi.approveUserException(exceptionTarget.identity_id, {
          exception_type: exceptionType,
          reason: exceptionReason.trim(),
        });
      }
      setExceptionSuccessMsg(res?.message || "อนุมัติข้อยกเว้นสำเร็จ");
      await fetchUsers();
      if (selectedUser) {
        const refreshed = await ciamApi.getUserDetail(selectedUser.id);
        setSelectedUser(refreshed.user);
      }
    } catch (err: any) {
      setExceptionError(err.message || "เกิดข้อผิดพลาดในการอนุมัติข้อยกเว้น");
    } finally {
      setExceptionLoading(false);
    }
  };

  const handleRevokeException = async (user: UserListItem, mappingId?: number) => {
    const confirmMsg = mappingId
      ? "คุณต้องการยกเลิกข้อยกเว้นของบัญชีนี้ใช่หรือไม่?"
      : `คุณต้องการยกเลิกข้อยกเว้นของ ${user.full_name} (${user.username}) ใช่หรือไม่?`;
    if (!confirm(confirmMsg)) return;

    try {
      if (mappingId) {
        await ciamApi.revokeAccountException(mappingId);
      } else {
        await ciamApi.revokeUserException(user.id);
      }
      alert("ยกเลิกข้อยกเว้นเรียบร้อยแล้ว");
      await fetchUsers();
      if (selectedUser) {
        const refreshed = await ciamApi.getUserDetail(selectedUser.id);
        setSelectedUser(refreshed.user);
      }
    } catch (err: any) {
      alert(`ยกเลิกข้อยกเว้นไม่สำเร็จ: ${err.message}`);
    }
  };

  const [togglingMappingId, setTogglingMappingId] = useState<number | null>(null);
  const [lockingMappingId, setLockingMappingId] = useState<number | null>(null);

  const handleToggleAppLock = async (user: UserListItem, app: AppAccountSummary) => {
    if (!app.mapping_id) return;
    const newLockStatus = !app.is_status_locked;
    const actionName = newLockStatus ? "ล็อคสิทธิ์เด็ดขาด (ห้าม Spoke แก้ไขกลับ)" : "ปลดล็อคสิทธิ์";
    const confirmMsg = `ยืนยัน${actionName} ของระบบ "${app.app_name} (${app.app_code.toUpperCase()})" ให้กับ ${user.full_name} หรือไม่?`;
    if (!confirm(confirmMsg)) return;

    try {
      setLockingMappingId(app.mapping_id);
      const res = await ciamApi.toggleAccountLock(app.mapping_id, {
        is_status_locked: newLockStatus,
        reason: `สั่ง${actionName}ผ่านหน้าเว็บ CIAM Console`,
      });

      setSelectedUser((prev) => {
        if (!prev) return null;
        const updatedApps = prev.connected_apps.map((a) =>
          a.mapping_id === app.mapping_id ? { ...a, is_status_locked: newLockStatus } : a
        );
        return { ...prev, connected_apps: updatedApps };
      });

      setUsers((prev) =>
        prev.map((u) => {
          if (u.id !== user.id) return u;
          const updatedApps = u.connected_apps.map((a) =>
            a.mapping_id === app.mapping_id ? { ...a, is_status_locked: newLockStatus } : a
          );
          return { ...u, connected_apps: updatedApps };
        })
      );

      alert(res.message || `${actionName}สำเร็จเรียบร้อย`);
    } catch (err: any) {
      alert(`ไม่สามารถ${actionName}ได้: ${err.message || err}`);
    } finally {
      setLockingMappingId(null);
    }
  };

  const handleToggleAppStatus = async (user: UserListItem, app: AppAccountSummary) => {
    if (!app.mapping_id) return;
    const newStatus = !app.is_active_in_app;
    const actionName = newStatus ? "เปิดใช้งานสิทธิ์" : "ระงับสิทธิ์เฉพาะระบบ";
    const confirmMsg = `ยืนยัน${actionName} "${app.app_name} (${app.app_code.toUpperCase()})" สำหรับ ${user.full_name} หรือไม่?`;
    if (!confirm(confirmMsg)) return;

    try {
      setTogglingMappingId(app.mapping_id);
      const res = await ciamApi.updateAccountStatus(app.mapping_id, {
        is_active: newStatus,
        reason: `ผู้ดูแลระบบ${actionName}เฉพาะระบบผ่านหน้ารายละเอียดผู้ใช้`,
      });

      // Update selectedUser state in real time
      setSelectedUser((prev) => {
        if (!prev) return null;
        const updatedApps = prev.connected_apps.map((a) =>
          a.mapping_id === app.mapping_id ? { ...a, is_active_in_app: newStatus } : a
        );
        const updatedAdStatus = app.app_code.toLowerCase() === "ad" ? newStatus : prev.is_active_in_ad;
        return { ...prev, connected_apps: updatedApps, is_active_in_ad: updatedAdStatus };
      });

      // Update users list in real time
      setUsers((prev) =>
        prev.map((u) => {
          if (u.id !== user.id) return u;
          const updatedApps = u.connected_apps.map((a) =>
            a.mapping_id === app.mapping_id ? { ...a, is_active_in_app: newStatus } : a
          );
          const updatedAdStatus = app.app_code.toLowerCase() === "ad" ? newStatus : u.is_active_in_ad;
          return { ...u, connected_apps: updatedApps, is_active_in_ad: updatedAdStatus };
        })
      );

      alert(res.message || `${actionName}สำเร็จเรียบร้อย`);
    } catch (err: any) {
      alert(`ไม่สามารถ${actionName}ได้: ${err.message || err}`);
    } finally {
      setTogglingMappingId(null);
    }
  };

  const handleOpenLocalAccountModal = (user: UserListItem) => {
    setLocalAccountTarget(user);
    setLocalPassword("");
    const appNames = user.connected_apps.map((a) => a.app_name).join(", ");
    setLocalNotes(
      user.exception_reason ||
        `บัญชีผู้ใช้งานเฉพาะระบบ ${appNames || "IRM"} (Non-AD Local Portal Account)`
    );
    setLocalAccountError(null);
    setLocalAccountResult(null);
    setCopiedPassword(false);
    setLocalMustChangePassword(true);
    setIsLocalAccountModalOpen(true);
  };

  const handleLocalAccountSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!localAccountTarget) return;

    try {
      setLocalAccountLoading(true);
      setLocalAccountError(null);
      const res = await ciamApi.createLocalPortalAccount(localAccountTarget.id, {
        password: localPassword.trim() || undefined,
        notes: localNotes.trim() || undefined,
        must_change_password: localMustChangePassword,
      });
      setLocalAccountResult(res);
      await fetchUsers();
      if (selectedUser && selectedUser.id === localAccountTarget.id) {
        const refreshed = await ciamApi.getUserDetail(selectedUser.id);
        setSelectedUser(refreshed.user);
      }
    } catch (err: any) {
      setLocalAccountError(err.message || "เกิดข้อผิดพลาดในการสร้างบัญชี Local Portal");
    } finally {
      setLocalAccountLoading(false);
    }
  };

  const handleCopyPassword = (pwd: string) => {
    if (!pwd) return;
    navigator.clipboard.writeText(pwd);
    setCopiedPassword(true);
    setTimeout(() => setCopiedPassword(false), 2500);
  };

  const adCandidates = users.filter((u) => {
    if (u.is_ad_account === false) return false;
    if (linkTargetAccount?.source_user_id && u.id === linkTargetAccount.source_user_id) return false;
    if (!linkSearchAd.trim()) return true;
    const q = linkSearchAd.toLowerCase();
    return (
      u.username.toLowerCase().includes(q) ||
      u.full_name.toLowerCase().includes(q) ||
      (u.department && u.department.toLowerCase().includes(q)) ||
      (u.employee_id && u.employee_id.toLowerCase().includes(q))
    );
  });

  // Metrics
  const activeAdCount = users.filter((u) => u.is_ad_account !== false && u.is_active_in_ad).length;
  const ghostCount = users.filter((u) => u.has_discrepancy).length;
  const powerUserCount = Object.values(adminRoles).filter((r) => r === "SUPER_ADMIN" || r === "ADMIN").length;

  const handleExportExcel = () => {
    if (!users || users.length === 0) {
      alert("ไม่พบข้อมูลผู้ใช้สำหรับดาวน์โหลด");
      return;
    }

    const exportData = sortedUsers.map((u, idx) => {
      const role = adminRoles[u.username.toLowerCase()] || "PORTAL_USER";
      const roleText =
        role === "SUPER_ADMIN"
          ? "Super Admin"
          : role === "ADMIN"
          ? "Power User"
          : role === "IT_HELPDESK"
          ? "IT Helpdesk"
          : role === "AUDITOR"
          ? "Auditor"
          : "Portal User";

      const spokeNames = u.connected_apps.map((a) => a.app_name).join(", ");
      const spokeDetails = u.connected_apps
        .map(
          (a) =>
            `${a.app_name} (${a.is_active_in_app ? "Active" : "Inactive"}${a.sso_enabled ? " - SSO" : " - Direct"})`
        )
        .join("; ");

      return {
        "ลำดับ": idx + 1,
        "รหัสพนักงาน": u.employee_id || "-",
        "Username": u.username,
        "ชื่อ - นามสกุล": u.full_name,
        "อีเมล": u.email || "-",
        "แผนก": u.department || "-",
        "เบอร์โทรศัพท์": u.telephone || "-",
        "Telegram ID": u.telegram_id || "-",
        "สถานะ AD": u.is_active_in_ad ? "Active (เปิดใช้งาน)" : "Inactive (ระงับสิทธิ์)",
        "สิทธิ์ในระบบ CIAM": roleText,
        "จำนวนระบบลูกที่ผูกสิทธิ์": u.connected_apps.length,
        "รายชื่อระบบลูก (Spokes)": spokeNames || "-",
        "รายละเอียดสิทธิ์รายระบบ": spokeDetails || "-",
        "สถานะความผิดปกติ": u.has_discrepancy ? "⚠️ บัญชีตกค้าง (Discrepancy)" : "ปกติ (In Sync)",
        "ข้อยกเว้น": u.is_approved_exception ? `ข้อยกเว้น: ${u.exception_type || "LOCAL"}` : "ไม่มี",
        "เข้าสู่ระบบ AD ล่าสุด": u.last_login_ad_at ? formatDateTime(u.last_login_ad_at) : "-",
        "เข้าใช้งานระบบลูกล่าสุด": u.last_access_at ? formatDateTime(u.last_access_at) : "-",
        "วันที่บันทึกในระบบ": u.created_at ? formatDate(u.created_at) : "-",
      };
    });

    const ws = XLSX.utils.json_to_sheet(exportData);

    ws["!cols"] = [
      { wch: 6 },  // ลำดับ
      { wch: 14 }, // รหัสพนักงาน
      { wch: 18 }, // Username
      { wch: 28 }, // ชื่อ - นามสกุล
      { wch: 30 }, // อีเมล
      { wch: 18 }, // แผนก
      { wch: 15 }, // เบอร์โทรศัพท์
      { wch: 15 }, // Telegram ID
      { wch: 20 }, // สถานะ AD
      { wch: 16 }, // สิทธิ์ในระบบ CIAM
      { wch: 14 }, // จำนวนระบบลูก
      { wch: 35 }, // รายชื่อระบบลูก
      { wch: 50 }, // รายละเอียดสิทธิ์รายระบบ
      { wch: 24 }, // สถานะความผิดปกติ
      { wch: 18 }, // ข้อยกเว้น
      { wch: 22 }, // เข้าสู่ระบบ AD ล่าสุด
      { wch: 22 }, // เข้าใช้งานระบบลูกล่าสุด
      { wch: 18 }, // วันที่บันทึก
    ];

    const wb = XLSX.utils.book_new();
    XLSX.utils.book_append_sheet(wb, ws, "ทะเบียนผู้ใช้งาน");

    const dateStr = new Date().toISOString().slice(0, 10);
    const filterDesc = appFilter ? `_${appFilter.toUpperCase()}` : "";
    const filename = `CIAM_User_Directory${filterDesc}_${dateStr}.xlsx`;

    XLSX.writeFile(wb, filename);
  };

  const renderRoleBadge = (username: string) => {
    const role = adminRoles[username.toLowerCase()];
    if (!role || role === "PORTAL_USER") return null;

    if (role === "SUPER_ADMIN") {
      return (
        <span className="inline-flex items-center space-x-1 px-1.5 py-0.5 rounded text-[10px] font-black bg-purple-100 text-purple-900 border border-purple-300">
          <Crown className="w-2.5 h-2.5 text-purple-700" />
          <span>Super Admin</span>
        </span>
      );
    }
    if (role === "ADMIN") {
      return (
        <span className="inline-flex items-center space-x-1 px-1.5 py-0.5 rounded text-[10px] font-black bg-blue-100 text-blue-900 border border-blue-300">
          <Zap className="w-2.5 h-2.5 text-blue-700" />
          <span>Power User</span>
        </span>
      );
    }
    if (role === "IT_HELPDESK") {
      return (
        <span className="inline-flex items-center space-x-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-slate-100 text-slate-800 border border-slate-300">
          <span>Helpdesk</span>
        </span>
      );
    }
    if (role === "AUDITOR") {
      return (
        <span className="inline-flex items-center space-x-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-amber-100 text-amber-900 border border-amber-300">
          <span>Auditor</span>
        </span>
      );
    }
    return null;
  };

  return (
    <div className="space-y-2">
      {/* Header (Ultra-compact, no wasted space) */}
      <div className="flex flex-col sm:flex-row sm:items-center sm:justify-between gap-1.5 pb-0.5">
        <div className="flex items-center gap-2 flex-wrap">
          <h1 className="text-base sm:text-lg font-extrabold tracking-tight text-slate-900">
            ทะเบียนผู้ใช้และสิทธิ์ระบบ
          </h1>
          <span className="px-2 py-0.2 text-[10px] font-bold bg-blue-100 text-blue-900 border border-blue-300 rounded-full shadow-2xs">
            {users.length} บัญชี
          </span>
          <span className="hidden md:inline text-[11px] text-slate-400 font-medium">
            • ข้อมูลตัวตนพนักงานใน AD, สิทธิ์ระบบลูก (Spokes), และ Power User
          </span>
        </div>

        <div className="flex items-center space-x-1.5 shrink-0">
          <button
            onClick={handleOpenCreateModal}
            className="flex items-center space-x-1 px-2.5 py-1 rounded-md bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold transition-colors shadow-2xs cursor-pointer"
          >
            <UserPlus className="w-3.5 h-3.5" />
            <span>+ เพิ่มผู้ใช้เข้า Spoke / Local</span>
          </button>

          <Link
            href="/offboarding"
            className="flex items-center space-x-1 px-2.5 py-1 rounded-md bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold transition-colors shadow-2xs"
          >
            <UserX className="w-3.5 h-3.5" />
            <span>ศูนย์ระงับสิทธิ์</span>
          </Link>
        </div>
      </div>

      {/* KPI Summary Cards (Ultra-compact single-row cards) */}
      <div className="grid grid-cols-2 md:grid-cols-4 gap-2">
        <div className="bg-white px-3 py-1.5 rounded-md border border-slate-200 shadow-2xs flex items-center justify-between">
          <span className="text-[11px] font-bold text-slate-600">ผู้ใช้ทั้งหมด</span>
          <span className="text-sm font-black text-slate-900 font-mono">{totalUsers}</span>
        </div>

        <div className="bg-white px-3 py-1.5 rounded-md border border-slate-200 shadow-2xs flex items-center justify-between">
          <span className="text-[11px] font-bold text-emerald-800">ACTIVE ใน AD</span>
          <span className="text-sm font-black text-emerald-700 font-mono">{activeAdCount}</span>
        </div>

        <div
          onClick={handleGhostToggle}
          className={`px-3 py-1.5 rounded-md border cursor-pointer transition-colors shadow-2xs flex items-center justify-between ${
            ghostOnly
              ? "bg-amber-100 border-amber-400"
              : "bg-white border-slate-200 hover:border-amber-300"
          }`}
          title="คลิกเพื่อกรองเฉพาะรายการตกค้าง"
        >
          <div className="flex items-center space-x-1">
            <span className="text-[11px] font-bold text-amber-900">บัญชีผี / ตกค้าง</span>
            {ghostOnly && <span className="text-[9px] font-black bg-amber-400 text-amber-950 px-1 rounded">กรองอยู่</span>}
          </div>
          <span className="text-sm font-black text-amber-700 font-mono">{ghostCount}</span>
        </div>

        <div className="bg-white px-3 py-1.5 rounded-md border border-slate-200 shadow-2xs flex items-center justify-between">
          <span className="text-[11px] font-bold text-blue-800">POWER USER / ADMIN</span>
          <span className="text-sm font-black text-blue-700 font-mono">{powerUserCount}</span>
        </div>
      </div>

      {/* Search & Filters Toolbar (Sticky Freeze on Scroll) */}
      <div className="sticky top-11 z-20 bg-white/95 backdrop-blur-xs p-2 rounded-md border border-slate-300 shadow-xs">
        <form onSubmit={handleSearchSubmit} className="flex flex-col md:flex-row items-center gap-2">
          {/* Search Input with Instant Clear */}
          <div className="relative flex-1 w-full">
            <Search className="w-4 h-4 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
            <input
              type="text"
              placeholder="ค้นหาด้วย รหัสพนักงาน, ชื่อ, Username หรือ แผนก..."
              value={search}
              onChange={(e) => setSearch(e.target.value)}
              className="w-full pl-9 pr-8 py-1.5 bg-white border border-slate-300 rounded-md text-xs text-slate-900 font-medium placeholder:text-slate-400 focus:outline-none focus:border-blue-600 focus:ring-1 focus:ring-blue-100"
            />
            {search && (
              <button
                type="button"
                onClick={() => {
                  setSearch("");
                  setDebouncedSearch("");
                }}
                className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 p-0.5 rounded-full hover:bg-slate-100 cursor-pointer"
                title="ล้างคำค้นหา"
              >
                <X className="w-3.5 h-3.5" />
              </button>
            )}
          </div>

          {/* Filters */}
          <div className="flex flex-wrap items-center gap-2 w-full md:w-auto">
            <select
              value={statusFilter}
              onChange={(e) => handleStatusFilterChange(e.target.value)}
              className="px-2.5 py-1.5 bg-white border border-slate-300 rounded-md text-xs font-bold text-slate-700 focus:outline-none focus:border-blue-600"
            >
              <option value="active">🟢 เฉพาะที่ยังใช้งานอยู่ (Active)</option>
              <option value="terminated">⚪ ปิดใช้งานทั้งหมดแล้ว (Terminated)</option>
              <option value="ad_active">เฉพาะเปิดใช้งานใน AD</option>
              <option value="ad_inactive">เฉพาะปิดใช้งานใน AD</option>
              <option value="all">แสดงทั้งหมด (All Accounts)</option>
            </select>

            <select
              value={appFilter}
              onChange={(e) => handleAppFilterChange(e.target.value)}
              className="px-2.5 py-1.5 bg-white border border-slate-300 rounded-md text-xs font-bold text-slate-700 focus:outline-none focus:border-blue-600"
            >
              <option value="">ทุกระบบลูก</option>
              {apps.map((app) => (
                <option key={app.id} value={app.app_code}>
                  {app.app_name}
                </option>
              ))}
            </select>

            <button
              type="button"
              onClick={handleGhostToggle}
              className={`flex items-center space-x-1 px-2.5 py-1.5 rounded-md text-xs font-bold transition-all border cursor-pointer ${
                ghostOnly
                  ? "bg-amber-400 text-amber-950 border-amber-500 shadow-2xs hover:bg-amber-500"
                  : "bg-slate-100 text-slate-700 border-slate-300 hover:bg-slate-200"
              }`}
              title={ghostOnly ? "กำลังกรองเฉพาะบัญชีตกค้าง คลิกเพื่อยกเลิกและดูบัญชีทั้งหมด" : "กรองเฉพาะบัญชีตกค้าง"}
            >
              <AlertTriangle className={`w-3.5 h-3.5 ${ghostOnly ? "text-amber-950" : "text-slate-500"}`} />
              <span>{ghostOnly ? "✓ กรองบัญชีตกค้าง (คลิกเพื่อยกเลิก)" : "เฉพาะบัญชีตกค้าง"}</span>
            </button>

            <button
              type="submit"
              className="px-3.5 py-1.5 bg-slate-900 hover:bg-slate-800 text-white rounded-md text-xs font-bold transition-colors shadow-xs cursor-pointer"
            >
              ค้นหา
            </button>

            <button
              type="button"
              onClick={handleExportExcel}
              title="ดาวน์โหลดข้อมูลเป็นไฟล์ Excel (.xlsx)"
              className="p-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded-md transition-all shadow-xs cursor-pointer shrink-0 flex items-center justify-center border border-emerald-700 hover:scale-105 active:scale-95"
            >
              <ExcelIcon className="w-5 h-5" />
            </button>

            <button
              type="button"
              onClick={handleSyncAd}
              disabled={isSyncingAd}
              title="ดึงข้อมูลสดล่าสุดจาก Active Directory ทันที (OU, แผนก, สถานะ)"
              className="flex items-center space-x-1.5 px-3 py-1.5 bg-blue-600 hover:bg-blue-700 disabled:bg-blue-400 text-white rounded-md text-xs font-bold transition-all shadow-xs cursor-pointer shrink-0 hover:scale-[1.02] active:scale-[0.98]"
            >
              <RefreshCw className={`w-3.5 h-3.5 ${isSyncingAd ? "animate-spin" : ""}`} />
              <span>{isSyncingAd ? "กำลังซิงก์ AD..." : "ซิงก์จาก AD"}</span>
            </button>
          </div>
        </form>
      </div>



      {/* Directory Table */}
      <div className="bg-white rounded-lg border border-slate-300 shadow-sm overflow-hidden">
        <div className="overflow-x-auto max-h-[calc(100vh-210px)]">
          <table className="w-full text-left text-xs text-slate-800">
            {/* Table Header with interactive sorting */}
            <thead className="sticky top-0 z-10 bg-slate-100 border-b-2 border-slate-300 text-xs font-extrabold text-slate-800 uppercase tracking-wider shadow-2xs">
              <tr>
                <th
                  onClick={() => handleSort("name")}
                  className="py-2.5 px-4 cursor-pointer select-none hover:bg-slate-200/80 transition-colors group"
                  title="คลิกเพื่อเรียงลำดับตาม บัญชีผู้ใช้"
                >
                  <div className="flex items-center space-x-1.5">
                    <span>บัญชีผู้ใช้</span>
                    {renderSortIcon("name")}
                  </div>
                </th>
                <th
                  onClick={() => handleSort("department")}
                  className="py-2.5 px-4 cursor-pointer select-none hover:bg-slate-200/80 transition-colors group"
                  title="คลิกเพื่อเรียงลำดับตาม แผนก"
                >
                  <div className="flex items-center space-x-1.5">
                    <span>แผนก</span>
                    {renderSortIcon("department")}
                  </div>
                </th>
                <th
                  onClick={() => handleSort("ad_status")}
                  className="py-2.5 px-3 text-center w-28 cursor-pointer select-none hover:bg-slate-200/80 transition-colors group"
                  title="คลิกเพื่อเรียงลำดับตาม สถานะ AD"
                >
                  <div className="flex items-center justify-center space-x-1.5">
                    <span>สถานะ AD</span>
                    {renderSortIcon("ad_status")}
                  </div>
                </th>
                <th
                  onClick={() => handleSort("spokes")}
                  className="py-2.5 px-4 cursor-pointer select-none hover:bg-slate-200/80 transition-colors group"
                  title="คลิกเพื่อเรียงลำดับตาม สิทธิ์ระบบลูก"
                >
                  <div className="flex items-center space-x-1.5">
                    <span>สิทธิ์ระบบลูก (SPOKES)</span>
                    {renderSortIcon("spokes")}
                  </div>
                </th>
                <th
                  onClick={() => handleSort("last_access")}
                  className="py-2.5 px-4 cursor-pointer select-none hover:bg-slate-200/80 transition-colors group"
                  title="คลิกเพื่อเรียงลำดับตาม การเข้าใช้งาน"
                >
                  <div className="flex items-center space-x-1.5">
                    <span>การเข้าใช้งาน</span>
                    {renderSortIcon("last_access")}
                  </div>
                </th>
                <th className="py-2.5 px-4 text-center w-20">การจัดการ</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-200">
              {loading ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center text-slate-500 text-sm font-semibold">
                    กำลังโหลดข้อมูลทะเบียนผู้ใช้...
                  </td>
                </tr>
              ) : users.length === 0 ? (
                <tr>
                  <td colSpan={6} className="py-12 text-center">
                    {ghostOnly && search.trim() ? (
                      <div className="space-y-3 max-w-md mx-auto">
                        <div className="inline-flex items-center justify-center w-10 h-10 rounded-full bg-amber-100 text-amber-700">
                          <AlertTriangle className="w-5 h-5" />
                        </div>
                        <p className="text-slate-800 font-bold text-sm">
                          ไม่พบบัญชีตกค้างที่ตรงกับคำค้นหา &ldquo;{search}&rdquo;
                        </p>
                        <p className="text-xs text-slate-500 leading-relaxed">
                          เนื่องจากกำลังเปิดตัวกรอง <strong>&ldquo;เฉพาะบัญชีตกค้าง&rdquo;</strong> จึงแสดงเฉพาะบัญชีที่ Inactive ใน AD แต่ยังค้างสิทธิ์ในระบบลูก (หากต้องการค้นหาพนักงานปกติ กรุณากดปุ่มด้านล่าง)
                        </p>
                        <button
                          type="button"
                          onClick={() => setGhostOnly(false)}
                          className="inline-flex items-center space-x-1.5 px-4 py-2 bg-blue-600 hover:bg-blue-700 text-white rounded-md text-xs font-bold transition-all shadow-sm cursor-pointer hover:scale-105 active:scale-95"
                        >
                          <Search className="w-3.5 h-3.5" />
                          <span>ค้นหา &ldquo;{search}&rdquo; จากบัญชีพนักงานทั้งหมด</span>
                        </button>
                      </div>
                    ) : (
                      <div className="text-slate-500 text-sm font-semibold">
                        ไม่พบข้อมูลผู้ใช้ที่ตรงตามเงื่อนไข
                      </div>
                    )}
                  </td>
                </tr>
              ) : (
                paginatedUsers.map((user) => (
                  <tr
                    key={user.id}
                    className={`hover:bg-blue-50/50 transition-colors ${
                      user.has_discrepancy ? "bg-amber-50/80 border-l-4 border-l-amber-500" : ""
                    }`}
                  >
                    {/* Identity Details */}
                    <td className="py-2.5 px-4">
                      <div className="flex items-center space-x-2.5">
                        <div className="w-8 h-8 rounded-full bg-blue-100 border border-blue-300 flex items-center justify-center font-bold text-xs text-blue-800 shrink-0">
                          {user.full_name.charAt(0)}
                        </div>
                        <div>
                          <div className="font-bold text-slate-900 flex items-center space-x-1.5 flex-wrap">
                            <span>{user.full_name}</span>
                            {user.full_name_th && (
                              <span className="text-xs font-medium text-slate-600">({user.full_name_th})</span>
                            )}
                            {renderRoleBadge(user.username)}
                            {user.hr_status === "RESIGNED" && (
                              <span
                                title={`HR แจ้งลาออกแล้ว (วันที่มีผล: ${user.resignation_date || "-"})`}
                                className="bg-rose-100 text-rose-900 border border-rose-300 px-1.5 py-0.2 rounded text-[10px] font-black"
                              >
                                🚨 HR ลาออก
                              </span>
                            )}
                            {user.hr_status === "RESIGNED_PENDING" && (
                              <span
                                title={`รอวันที่มีผลลาออก: ${user.resignation_date || "-"}`}
                                className="bg-amber-100 text-amber-900 border border-amber-300 px-1.5 py-0.2 rounded text-[10px] font-bold"
                              >
                                ⏳ รอลาออก
                              </span>
                            )}
                            {user.is_ad_account === false && (
                              <span
                                className="bg-slate-200 text-slate-700 border border-slate-300 px-1.5 py-0.2 rounded text-[10px] font-bold"
                                title="Local Account (ไม่มีบัญชีใน Active Directory)"
                              >
                                Local Acc
                              </span>
                            )}
                            {user.is_approved_exception ? (
                              <span
                                title={`ข้อยกเว้นที่อนุมัติแล้ว: ${user.exception_type || ""} - ${user.exception_reason || ""}`}
                                className="bg-purple-100 text-purple-900 border border-purple-300 px-1.5 py-0.2 rounded text-[10px] font-bold flex items-center space-x-1"
                              >
                                <span>🛡️ ข้อยกเว้น</span>
                              </span>
                            ) : user.has_discrepancy ? (
                              <span className="bg-amber-300 text-amber-950 border border-amber-500 px-1.5 py-0.2 rounded text-[10px] font-black">
                                บัญชีผี
                              </span>
                            ) : null}
                          </div>
                          <div className="text-[11px] text-slate-600 font-medium flex items-center flex-wrap gap-1.5 mt-0.5">
                            <span className="font-mono text-blue-700 font-bold bg-blue-50 px-1 py-0.2 rounded border border-blue-200">
                              {user.username}
                            </span>
                            {user.email && (
                              <>
                                <span className="text-slate-400">•</span>
                                <span className="text-slate-600 font-normal text-[11px]">{user.email}</span>
                              </>
                            )}
                            {user.telegram_id ? (
                              <>
                                <span className="text-slate-400">•</span>
                                <span
                                  className="inline-flex items-center space-x-1 bg-sky-50 text-sky-800 border border-sky-300 px-1.5 py-0.2 rounded text-[10px] font-mono font-bold"
                                  title="Telegram ID (คลิกลูกศรด้านหน้าเพื่อทดสอบส่ง DM)"
                                >
                                  <button
                                    type="button"
                                    onClick={(e) => {
                                      e.stopPropagation();
                                      handleTestUserTelegramDm(user);
                                    }}
                                    disabled={testingDmUserId === user.id}
                                    title={`คลิกเพื่อทดสอบส่งข้อความ DM ไปยัง Telegram ID: ${user.telegram_id}`}
                                    className="p-0.5 text-sky-600 hover:text-sky-900 hover:bg-sky-200/80 rounded transition cursor-pointer flex items-center justify-center shrink-0"
                                  >
                                    {testingDmUserId === user.id ? (
                                      <RefreshCw className="w-2.5 h-2.5 animate-spin text-sky-600" />
                                    ) : (
                                      <Send className="w-2.5 h-2.5 hover:scale-125 transition-transform" />
                                    )}
                                  </button>
                                  <span>{user.telegram_id}</span>
                                </span>
                              </>
                            ) : user.employee_id ? (
                              <>
                                <span className="text-slate-400">•</span>
                                <span className="font-mono text-slate-500">{user.employee_id}</span>
                              </>
                            ) : null}
                          </div>
                        </div>
                      </div>
                    </td>

                    {/* Department */}
                    <td className="py-2.5 px-4 text-xs font-semibold text-slate-700">
                      {user.department ? (
                        <span className="px-2 py-0.5 rounded bg-slate-100 border border-slate-200 text-slate-800 text-xs font-medium">
                          {user.department}
                        </span>
                      ) : (
                        <span className="text-slate-400 font-normal">-</span>
                      )}
                    </td>

                    {/* AD Status (Point 1: Green circle if active in AD, Gray circle if inactive) */}
                    <td className="py-2.5 px-3 text-center">
                      <div className="flex items-center justify-center">
                        {user.is_ad_account === false ? (
                          <span
                            className="inline-flex items-center justify-center text-[10px] font-bold text-slate-400 bg-slate-100 px-1.5 py-0.5 rounded border border-slate-200"
                            title="Local Account: ไม่มีบัญชีใน Active Directory (ไม่ใช่บัญชี AD)"
                          >
                            -
                          </span>
                        ) : user.is_active_in_ad ? (
                          <span
                            className="inline-flex items-center justify-center"
                            title="Active: บัญชีเปิดใช้งานปกติใน Active Directory"
                          >
                            <span className="relative flex h-3.5 w-3.5">
                              <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-40"></span>
                              <span className="relative inline-flex rounded-full h-3.5 w-3.5 bg-emerald-500 shadow-2xs border border-white ring-2 ring-emerald-200"></span>
                            </span>
                          </span>
                        ) : (
                          <span
                            className="inline-flex items-center justify-center"
                            title="Inactive: บัญชีถูกปิดใช้งาน หรือไม่มีตัวตนใน Active Directory"
                          >
                            <span className="inline-flex rounded-full h-3.5 w-3.5 bg-slate-300 shadow-2xs border border-white ring-2 ring-slate-200"></span>
                          </span>
                        )}
                      </div>
                    </td>

                    {/* Connected Apps Badges (Point 2: Separate SSO vs Non-SSO spokes) */}
                    <td className="py-2.5 px-4">
                      {user.connected_apps.length === 0 ? (
                        <span className="text-xs text-slate-400 font-medium">-</span>
                      ) : (() => {
                        const ssoList = user.connected_apps.filter(
                          (ca) =>
                            (ca.sso_enabled ??
                              apps.find(
                                (a) =>
                                  a.id === ca.application_id ||
                                  a.app_code.toLowerCase() === ca.app_code.toLowerCase()
                              )?.sso_enabled) === true
                        );
                        const nonSsoList = user.connected_apps.filter(
                          (ca) =>
                            (ca.sso_enabled ??
                              apps.find(
                                (a) =>
                                  a.id === ca.application_id ||
                                  a.app_code.toLowerCase() === ca.app_code.toLowerCase()
                              )?.sso_enabled) !== true
                        );

                        const renderAppBadge = (app: typeof user.connected_apps[0], isSsoGroup: boolean) => {
                          const isEffectiveActive =
                            app.app_code.toLowerCase() === "ad"
                              ? (user.is_active_in_ad ?? app.is_active_in_app)
                              : app.is_active_in_app;

                          const isSpokeDisabled = !isEffectiveActive && app.status_origin === "SPOKE_APP";
                          const isPendingProvision = app.last_sync_status === "PENDING_PROVISION" && isSsoGroup;
                          const isLocked = Boolean(app.is_status_locked);

                          return (
                            <span
                              key={`${app.application_id}-${app.app_username}`}
                              title={
                                app.is_approved_exception
                                  ? `ข้อยกเว้น: ${app.exception_type} (${app.exception_reason})`
                                  : isLocked
                                  ? `${app.app_name}: 🔒 ล็อคสิทธิ์โดย CIAM Admin (Spoke ห้ามแก้ไขกลับ)`
                                  : isPendingProvision
                                  ? `${app.app_name}: มอบสิทธิ์แล้ว รอสร้างบนระบบลูก (Pending Provision)`
                                  : isSpokeDisabled
                                  ? `${app.app_name}: ปิดใช้งานโดยระบบลูก (${app.status_reason || "ระงับสิทธิ์จาก Spoke"})`
                                  : `${app.app_name} (${isSsoGroup ? "รองรับ SSO" : "Non-SSO / Direct"}): ${
                                      isEffectiveActive ? "Active" : "Inactive"
                                    }${app.status_origin ? ` [ต้นทาง: ${app.status_origin}]` : ""}`
                              }
                              className={`px-1.5 py-0.5 rounded text-[10px] font-bold inline-flex items-center space-x-1 border shadow-2xs ${
                                app.is_approved_exception
                                  ? "bg-purple-50 text-purple-900 border-purple-200"
                                  : !user.is_active_in_ad && isEffectiveActive && app.app_code.toLowerCase() !== "ad"
                                  ? "bg-amber-100 text-amber-950 border-amber-300"
                                  : isLocked
                                  ? "bg-amber-50 text-amber-950 border-amber-300 ring-1 ring-amber-400"
                                  : isPendingProvision
                                  ? "bg-sky-50 text-sky-900 border-sky-300"
                                  : isSpokeDisabled
                                  ? "bg-slate-100 text-slate-400 border-slate-300"
                                  : isSsoGroup
                                  ? isEffectiveActive
                                    ? "bg-sky-50 text-sky-900 border-sky-300"
                                    : "bg-slate-50 text-slate-400 border-slate-200 line-through"
                                  : isEffectiveActive
                                  ? "bg-slate-100 text-slate-800 border-slate-300"
                                  : "bg-slate-50 text-slate-400 border-slate-200 line-through"
                              }`}
                            >
                              <span
                                className={`w-1.5 h-1.5 rounded-full ${
                                  app.is_approved_exception
                                    ? "bg-purple-600"
                                    : isPendingProvision
                                    ? "bg-sky-500 animate-pulse"
                                    : isSpokeDisabled
                                    ? "bg-rose-400"
                                    : isEffectiveActive
                                    ? isSsoGroup
                                      ? "bg-sky-500"
                                      : "bg-emerald-600"
                                    : "bg-rose-500"
                                }`}
                              ></span>
                              <span
                                className={`uppercase ${
                                  !isEffectiveActive && !isPendingProvision && !app.is_approved_exception
                                    ? "line-through"
                                    : ""
                                }`}
                              >
                                {app.app_code}
                              </span>
                              {isLocked && (
                                <span className="text-[9px]" title="ล็อคสิทธิ์เด็ดขาด">
                                  🔒
                                </span>
                              )}
                              {isSpokeDisabled && (
                                <span className="text-[8px] bg-slate-200 text-slate-600 px-1 rounded font-bold">
                                  ปิดแล้ว
                                </span>
                              )}
                              {isPendingProvision && (
                                <span className="text-[8px] bg-sky-200 text-sky-950 px-0.5 rounded font-black">
                                  WAIT
                                </span>
                              )}
                            </span>
                          );
                        };

                        return (
                          <div className="flex flex-col gap-1">
                            {ssoList.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1">
                                <span className="text-[9px] font-black tracking-wider uppercase text-sky-700 bg-sky-100 px-1 py-0.2 rounded border border-sky-200 shrink-0">
                                  SSO
                                </span>
                                {ssoList.map((app) => renderAppBadge(app, true))}
                              </div>
                            )}
                            {nonSsoList.length > 0 && (
                              <div className="flex flex-wrap items-center gap-1">
                                <span className="text-[9px] font-black tracking-wider uppercase text-slate-600 bg-slate-100 px-1 py-0.2 rounded border border-slate-200 shrink-0">
                                  Direct
                                </span>
                                {nonSsoList.map((app) => renderAppBadge(app, false))}
                              </div>
                            )}
                          </div>
                        );
                      })()}
                    </td>

                    {/* Activity */}
                    <td className="py-2.5 px-4 text-xs">
                      <div>
                        {user.days_since_last_access !== null && user.days_since_last_access !== undefined ? (
                          user.days_since_last_access === 0 ? (
                            <span className="text-emerald-700 font-bold">วันนี้</span>
                          ) : (
                            <span className="text-slate-600 font-medium">{user.days_since_last_access} วันที่แล้ว</span>
                          )
                        ) : (
                          <span className="text-slate-400">ไม่เคยเข้าใช้</span>
                        )}
                      </div>
                    </td>

                    {/* Actions: Icon-only button as requested by user */}
                    <td className="py-2.5 px-4 text-center">
                      <button
                        onClick={() => handleInspectUser(user)}
                        className="p-1.5 rounded-md bg-blue-50 hover:bg-blue-100 text-blue-700 hover:text-blue-900 border border-blue-200 hover:border-blue-300 transition-all shadow-2xs hover:shadow-xs cursor-pointer inline-flex items-center justify-center hover:scale-110 active:scale-95"
                        title={`จัดการสิทธิ์ / กำหนดค่า: ${user.full_name} (${user.username})`}
                      >
                        <Settings className="w-4 h-4 text-blue-600 hover:text-blue-800" />
                      </button>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>

        {/* Pagination Controls */}
        {!loading && totalUsers > 0 && (
          <div className="bg-slate-50 px-4 py-3 border-t-2 border-slate-200 flex flex-col sm:flex-row items-center justify-between gap-3 text-xs text-slate-700">
            <div className="flex items-center gap-3 w-full sm:w-auto justify-between sm:justify-start">
              <span className="font-medium text-slate-600">
                แสดง <strong className="text-slate-900 font-bold">{startIndex} - {endIndex}</strong> จากทั้งหมด{" "}
                <strong className="text-slate-900 font-bold">{totalUsers}</strong> บัญชี
              </span>

              <div className="flex items-center space-x-1.5 pl-2 border-l border-slate-300">
                <span className="text-slate-500 font-medium">ต่อหน้า:</span>
                <select
                  value={pageSize}
                  onChange={(e) => {
                    const newSize = Number(e.target.value);
                    setPageSize(newSize);
                    setCurrentPage(1);
                    try {
                      localStorage.setItem("ciam_directory_page_size", String(newSize));
                    } catch {}
                  }}
                  className="px-2 py-1 bg-white border border-slate-300 rounded font-bold text-slate-800 focus:outline-none focus:border-blue-600 cursor-pointer"
                >
                  <option value={25}>25</option>
                  <option value={50}>50</option>
                  <option value={100}>100</option>
                  <option value={0}>ทั้งหมด ({totalUsers})</option>
                </select>
              </div>
            </div>

            {totalPages > 1 && (
              <div className="flex items-center space-x-1">
                <button
                  type="button"
                  onClick={() => handlePageChange(1)}
                  disabled={safeCurrentPage <= 1}
                  className="p-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-100 disabled:opacity-40 text-slate-700 font-bold cursor-pointer disabled:cursor-not-allowed"
                >
                  <ChevronsLeft className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => handlePageChange(safeCurrentPage - 1)}
                  disabled={safeCurrentPage <= 1}
                  className="p-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-100 disabled:opacity-40 text-slate-700 font-bold cursor-pointer disabled:cursor-not-allowed"
                >
                  <ChevronLeft className="w-4 h-4" />
                </button>

                <span className="px-2 font-bold text-slate-800">
                  หน้า {safeCurrentPage} / {totalPages}
                </span>

                <button
                  type="button"
                  onClick={() => handlePageChange(safeCurrentPage + 1)}
                  disabled={safeCurrentPage >= totalPages}
                  className="p-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-100 disabled:opacity-40 text-slate-700 font-bold cursor-pointer disabled:cursor-not-allowed"
                >
                  <ChevronRight className="w-4 h-4" />
                </button>
                <button
                  type="button"
                  onClick={() => handlePageChange(totalPages)}
                  disabled={safeCurrentPage >= totalPages}
                  className="p-1.5 rounded-md border border-slate-300 bg-white hover:bg-slate-100 disabled:opacity-40 text-slate-700 font-bold cursor-pointer disabled:cursor-not-allowed"
                >
                  <ChevronsRight className="w-4 h-4" />
                </button>
              </div>
            )}
          </div>
        )}
      </div>

      {/* Inspect Modal Drawer & Role Assignment */}
      {selectedUser && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white max-w-lg w-full p-6 space-y-4 rounded-lg border-2 border-slate-300 shadow-2xl relative max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between pb-3 border-b-2 border-slate-200">
              <div className="flex items-center space-x-3">
                <div className="w-11 h-11 rounded-full bg-blue-100 border-2 border-blue-300 flex items-center justify-center text-blue-800 font-extrabold text-lg">
                  {selectedUser.full_name.charAt(0)}
                </div>
                <div>
                  <h3 className="text-lg font-bold text-slate-900">{selectedUser.full_name}</h3>
                  <div className="text-xs text-slate-600 font-medium flex items-center space-x-1.5">
                    <span className="font-mono text-blue-700 font-bold">{selectedUser.username}</span>
                    <span>•</span>
                    <span className="font-semibold text-slate-700">{selectedUser.department}</span>
                  </div>
                </div>
              </div>

              <button
                onClick={() => setSelectedUser(null)}
                className="w-8 h-8 rounded-md bg-slate-100 text-slate-600 hover:text-slate-900 hover:bg-slate-200 flex items-center justify-center font-bold"
              >
                ✕
              </button>
            </div>

            {/* Reconciliation / Exception Banner */}
            {(selectedUser.is_ad_account === false || selectedUser.has_discrepancy || selectedUser.is_approved_exception) && (
              <div
                className={`p-3.5 rounded-lg border-2 text-xs space-y-2.5 ${
                  selectedUser.is_approved_exception
                    ? selectedUser.exception_type === "LOCAL_ACCOUNT"
                      ? "bg-emerald-50 border-emerald-300 text-emerald-950"
                      : "bg-purple-50 border-purple-300 text-purple-950"
                    : "bg-amber-50 border-amber-400 text-amber-950"
                }`}
              >
                <div className="flex items-center justify-between">
                  <div className="flex items-center space-x-2 font-black">
                    {selectedUser.exception_type === "LOCAL_ACCOUNT" ? (
                      <Key className="w-4 h-4 text-emerald-700 shrink-0" />
                    ) : (
                      <ShieldAlert className="w-4 h-4 text-amber-600 shrink-0" />
                    )}
                    <span>
                      {selectedUser.is_approved_exception
                        ? selectedUser.exception_type === "LOCAL_ACCOUNT"
                          ? "บัญชี Local Portal (เข้าใช้งาน App Portal ได้)"
                          : `ได้รับการอนุมัติข้อยกเว้น (${selectedUser.exception_type})`
                        : "ตรวจพบบัญชีที่ไม่ตรงกับ AD (Spoke Account Discrepancy)"}
                    </span>
                  </div>
                  {selectedUser.is_approved_exception && (
                    <button
                      onClick={() => handleRevokeException(selectedUser)}
                      className="text-[11px] text-rose-700 hover:text-rose-900 font-bold underline cursor-pointer"
                    >
                      ยกเลิกข้อยกเว้น
                    </button>
                  )}
                </div>

                <p className="text-[11px] leading-relaxed text-slate-700">
                  {selectedUser.is_approved_exception
                    ? selectedUser.exception_type === "LOCAL_ACCOUNT"
                      ? `ผู้ใช้งานนี้ได้รับอนุมัติให้มีรหัสผ่านกลางสำหรับล็อกอินเข้า App Portal ได้โดยตรง (ระบบกรองแสดงเฉพาะแอปที่เชื่อมต่อ: ${selectedUser.connected_apps.map((a) => a.app_name).join(", ") || "IRM"})`
                      : `เหตุผล: ${selectedUser.exception_reason || "ไม่ได้ระบุ"} (อนุมัติโดย: ${selectedUser.exception_approved_by || "Admin"})`
                    : "บัญชีนี้สร้างขึ้นจากระบบลูก (Spoke) หรือไม่มีอยู่ใน Active Directory คุณสามารถผูกเข้ากับ AD หรืออนุมัติเป็น Local Portal Account พร้อมตั้งรหัสผ่านกลางให้เขาเข้าใช้งาน App Portal ได้"}
                </p>

                <div className="flex flex-wrap gap-2 pt-1">
                  {!selectedUser.is_approved_exception ? (
                    <>
                      <button
                        onClick={() => handleOpenLocalAccountModal(selectedUser)}
                        className="flex items-center space-x-1.5 px-3 py-1.5 bg-emerald-600 hover:bg-emerald-700 text-white rounded font-bold text-xs cursor-pointer shadow-xs"
                      >
                        <Key className="w-3.5 h-3.5" />
                        <span>อนุมัติเป็น Local Portal Account (ตั้งรหัสผ่าน)</span>
                      </button>
                      <button
                        onClick={() => handleOpenLinkModalForUser(selectedUser)}
                        className="flex items-center space-x-1.5 px-3 py-1.5 bg-indigo-600 hover:bg-indigo-700 text-white rounded font-bold text-xs cursor-pointer shadow-xs"
                      >
                        <LinkIcon className="w-3.5 h-3.5" />
                        <span>ผูกบัญชีเข้ากับตัวตนใน AD</span>
                      </button>
                      <button
                        onClick={() => handleOpenExceptionModalForUser(selectedUser)}
                        className="flex items-center space-x-1.5 px-3 py-1.5 bg-white border-2 border-amber-400 hover:bg-amber-100 text-amber-900 rounded font-bold text-xs cursor-pointer shadow-xs"
                      >
                        <Shield className="w-3.5 h-3.5 text-amber-700" />
                        <span>ยอมรับเป็นข้อยกเว้นทั่วไป</span>
                      </button>
                    </>
                  ) : selectedUser.exception_type === "LOCAL_ACCOUNT" ? (
                    <button
                      onClick={() => handleOpenLocalAccountModal(selectedUser)}
                      className="flex items-center space-x-1.5 px-3 py-1.5 bg-emerald-700 hover:bg-emerald-800 text-white rounded font-bold text-xs cursor-pointer shadow-xs"
                    >
                      <Key className="w-3.5 h-3.5" />
                      <span>รีเซ็ต / ตั้งรหัสผ่าน Portal ใหม่</span>
                    </button>
                  ) : null}
                </div>
              </div>
            )}

            {/* Central-IAM Power User / Administrator Assignment */}
            <div className="p-4 rounded-lg bg-blue-50/80 border-2 border-blue-300 text-xs space-y-2.5">
              <div className="flex items-center justify-between">
                <div className="flex items-center space-x-2">
                  <Shield className="w-4 h-4 text-blue-700" />
                  <span className="font-extrabold text-slate-900">กำหนดสิทธิ์ใน Central-IAM (Power User)</span>
                </div>
                <span className="text-[10px] text-blue-800 font-bold px-1.5 py-0.5 bg-blue-100 rounded border border-blue-200">
                  สิทธิ์ผู้ดูแลระบบ
                </span>
              </div>
              <p className="text-slate-600 text-[11px] leading-relaxed">
                กำหนดว่าผู้ใช้นี้สามารถล็อกอินเข้า Admin Console เพื่อจัดการผู้ใช้, สิทธิ์ระบบลูก, และระงับสิทธิ์ได้หรือไม่
              </p>

              <div className="flex flex-col sm:flex-row items-center gap-2 pt-1">
                <select
                  value={selectedRole}
                  onChange={(e) => setSelectedRole(e.target.value)}
                  className="w-full sm:flex-1 px-3 py-2 bg-white border-2 border-slate-300 rounded font-bold text-slate-900 text-xs focus:outline-none focus:border-blue-600"
                >
                  <option value="PORTAL_USER">👤 PORTAL_USER (พนักงานทั่วไป - เข้าได้เฉพาะ App Portal / SSO)</option>
                  <option value="ADMIN">⚡ ADMIN / Power User (ผู้ดูแลระบบ - จัดการข้อมูลและระงับสิทธิ์ได้)</option>
                  <option value="SUPER_ADMIN">👑 SUPER_ADMIN (ผู้ดูแลระบบสูงสุด - จัดการได้ทุกฟังก์ชัน)</option>
                  <option value="IT_HELPDESK">🛠️ IT_HELPDESK (เจ้าหน้าที่ซัพพอร์ต)</option>
                  <option value="AUDITOR">📋 AUDITOR (ดู Audit Trail อย่างเดียว)</option>
                </select>
                <button
                  type="button"
                  onClick={handleSaveRole}
                  disabled={roleSaving}
                  className="w-full sm:w-auto px-4 py-2 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded font-bold text-xs shrink-0 cursor-pointer shadow-sm"
                >
                  {roleSaving ? "กำลังบันทึก..." : "บันทึกบทบาท"}
                </button>
              </div>

              {roleSaveMessage && (
                <div className="text-[11px] text-emerald-800 font-bold flex items-center space-x-1">
                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                  <span>{roleSaveMessage}</span>
                </div>
              )}
            </div>

            {/* AD & Identity Activity Details */}
            <div className="p-4 rounded-lg bg-slate-50 border-2 border-slate-300 text-xs space-y-2">
              <div className="flex justify-between">
                <span className="text-slate-600 font-medium">รหัสพนักงาน:</span>
                <span className="font-mono text-slate-900 font-bold">{selectedUser.employee_id || "N/A"}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600 font-medium">อีเมล:</span>
                <span className="text-slate-900 font-bold">{selectedUser.email || "N/A"}</span>
              </div>
              <div className="flex justify-between">
                <span className="text-slate-600 font-medium">เบอร์โทรศัพท์:</span>
                <span className="text-slate-900 font-bold">{selectedUser.telephone || "N/A"}</span>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-slate-600 font-medium">Telegram ID (Pager):</span>
                <div className="flex items-center space-x-2">
                  <span className="font-mono text-blue-700 font-bold">{selectedUser.telegram_id || "-"}</span>
                  {selectedUser.telegram_id && (
                    <button
                      type="button"
                      onClick={() => handleTestUserTelegramDm(selectedUser)}
                      disabled={testingDmUserId === selectedUser.id}
                      className="px-2 py-0.5 bg-sky-600 hover:bg-sky-700 disabled:opacity-50 text-white rounded font-bold text-[10px] cursor-pointer shadow-xs inline-flex items-center space-x-1"
                    >
                      {testingDmUserId === selectedUser.id ? (
                        <RefreshCw className="w-2.5 h-2.5 animate-spin" />
                      ) : (
                        <Send className="w-2.5 h-2.5" />
                      )}
                      <span>ทดสอบส่ง DM</span>
                    </button>
                  )}
                </div>
              </div>
              <div className="flex justify-between items-center">
                <span className="text-slate-600 font-medium">สถานะใน Active Directory:</span>
                {selectedUser.is_ad_account === false ? (
                  <span className="text-slate-600 font-bold bg-slate-200 px-2 py-0.5 rounded border border-slate-300 text-xs">
                    Local Acc (ไม่มีใน AD)
                  </span>
                ) : (
                  <span className={selectedUser.is_active_in_ad ? "text-emerald-800 font-extrabold" : "text-rose-800 font-extrabold"}>
                    {selectedUser.is_active_in_ad ? "เปิดใช้งานใน AD" : "ปิดใช้งานใน AD"}
                  </span>
                )}
              </div>
            </div>

            {/* Cross-App Access Matrix */}
            <div>
              <div className="flex items-center justify-between mb-2">
                <h4 className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                  สิทธิ์การเข้าถึงระบบลูก (Spokes)
                </h4>
                <button
                  type="button"
                  onClick={() => setIsAssignAppOpen(!isAssignAppOpen)}
                  className="px-2.5 py-1 rounded bg-blue-50 hover:bg-blue-100 text-blue-700 border border-blue-300 text-[11px] font-bold flex items-center gap-1 cursor-pointer transition shadow-2xs"
                >
                  <Plus className="w-3.5 h-3.5" />
                  <span>+ มอบสิทธิ์ระบบลูกใหม่</span>
                </button>
              </div>

              {/* Inline Form to Assign Spoke App */}
              {isAssignAppOpen && (
                <form
                  onSubmit={handleAssignSpokeApp}
                  className="mb-3 p-3.5 bg-blue-50/70 border-2 border-blue-200 rounded-lg space-y-3 text-xs"
                >
                  <div className="flex items-center justify-between pb-1.5 border-b border-blue-200">
                    <span className="font-bold text-blue-900 flex items-center gap-1.5">
                      <Zap className="w-3.5 h-3.5 text-blue-600" />
                      <span>มอบสิทธิ์การเข้าใช้งานระบบใหม่ให้ {selectedUser.username}</span>
                    </span>
                    <button
                      type="button"
                      onClick={() => setIsAssignAppOpen(false)}
                      className="text-slate-400 hover:text-slate-600 text-xs font-bold"
                    >
                      ✕ ยกเลิก
                    </button>
                  </div>

                  {assignAppError && (
                    <div className="p-2 bg-rose-100 border border-rose-300 text-rose-800 rounded text-[11px] font-bold">
                      {assignAppError}
                    </div>
                  )}

                  <div className="grid grid-cols-1 sm:grid-cols-3 gap-2.5">
                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 mb-1">
                        เลือกระบบลูก (Spoke Application) *
                      </label>
                      <select
                        value={assignAppId}
                        onChange={(e) => {
                          const val = e.target.value ? Number(e.target.value) : "";
                          setAssignAppId(val);
                          const targetApp = apps.find((a) => a.id === val);
                          if (targetApp) {
                            if (targetApp.app_code === "irm") setAssignAppRole("PU User");
                            else if (targetApp.app_code === "qms") setAssignAppRole("QA Inspector");
                            else if (targetApp.app_code === "sap_b1") setAssignAppRole("SAP B1 User");
                            else setAssignAppRole("Standard User");
                          }
                        }}
                        required
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded text-xs font-bold text-slate-900 focus:outline-none focus:border-blue-600"
                      >
                        <option value="">-- เลือกระบบที่ต้องการมอบสิทธิ์ --</option>
                        {apps
                          .filter(
                            (a) =>
                              !selectedUser.connected_apps.some(
                                (ca) => ca.application_id === a.id || ca.app_code.toLowerCase() === a.app_code.toLowerCase()
                              )
                          )
                          .map((a) => (
                            <option key={a.id} value={a.id}>
                              {a.app_name} ({a.app_code.toUpperCase()})
                            </option>
                          ))}
                      </select>
                    </div>

                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 mb-1">
                        Username ในระบบลูก
                      </label>
                      <input
                        type="text"
                        value={assignAppUsername}
                        onChange={(e) => setAssignAppUsername(e.target.value)}
                        placeholder={selectedUser.username}
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded text-xs font-mono font-bold text-slate-900 focus:outline-none focus:border-blue-600"
                      />
                    </div>

                    <div>
                      <label className="block text-[11px] font-bold text-slate-700 mb-1">
                        บทบาท / กลุ่มสิทธิ์ (Group)
                      </label>
                      <input
                        type="text"
                        value={assignAppRole}
                        onChange={(e) => setAssignAppRole(e.target.value)}
                        placeholder="Standard User"
                        className="w-full px-2.5 py-1.5 bg-white border border-slate-300 rounded text-xs text-slate-900 focus:outline-none focus:border-blue-600"
                      />
                    </div>
                  </div>

                  <div className="flex justify-end items-center gap-2 pt-1">
                    <button
                      type="button"
                      onClick={() => setIsAssignAppOpen(false)}
                      className="px-3 py-1 bg-white border border-slate-300 hover:bg-slate-100 text-slate-700 rounded font-bold text-xs"
                    >
                      ยกเลิก
                    </button>
                    <button
                      type="submit"
                      disabled={assignAppLoading || !assignAppId}
                      className="px-4 py-1 bg-blue-600 hover:bg-blue-700 disabled:opacity-50 text-white rounded font-bold text-xs flex items-center gap-1 shadow-xs cursor-pointer"
                    >
                      {assignAppLoading ? (
                        <>
                          <Loader2 className="w-3.5 h-3.5 animate-spin" />
                          <span>กำลังบันทึก...</span>
                        </>
                      ) : (
                        <span>บันทึกมอบสิทธิ์</span>
                      )}
                    </button>
                  </div>
                </form>
              )}
              <div className="space-y-2">
                {selectedUser.connected_apps.length === 0 ? (
                  <div className="p-3 text-center text-slate-400 text-xs bg-slate-50 rounded border border-slate-200">
                    ไม่มีบัญชีในระบบลูก
                  </div>
                ) : (
                  [...selectedUser.connected_apps]
                    .sort((a, b) => a.app_code.localeCompare(b.app_code))
                    .map((app) => {
                      const isEffectiveActive =
                        app.app_code.toLowerCase() === "ad"
                          ? (selectedUser.is_active_in_ad ?? app.is_active_in_app)
                          : app.is_active_in_app;

                      return (
                        <div
                          key={app.mapping_id || `${app.application_id}-${app.app_username}`}
                          className={`p-3 rounded-lg border-2 ${
                            app.is_approved_exception
                              ? "bg-purple-50/60 border-purple-200"
                              : "bg-slate-50 border-slate-200"
                          } space-y-2`}
                        >
                          <div className="flex items-center justify-between">
                            <div className="flex items-center space-x-2.5">
                              <div
                                className={`w-2.5 h-2.5 rounded-full ${
                                  isEffectiveActive ? "bg-emerald-600" : "bg-rose-600"
                                }`}
                              ></div>
                              <div>
                                <div className="text-xs font-bold text-slate-900 flex items-center space-x-1.5">
                                  <span>{app.app_name}</span>
                                  <span className="text-[10px] px-1.5 py-0.2 rounded font-mono bg-blue-100 text-blue-800 border border-blue-200 font-bold">
                                    {app.connector_type}
                                  </span>
                                </div>
                                <div className="text-[11px] text-slate-600 font-medium">
                                  Username ในระบบ:{" "}
                                  <strong className="font-mono text-slate-900 bg-white px-1.5 py-0.5 rounded border border-slate-300">
                                    {app.app_username}
                                  </strong>
                                  {app.app_username.toLowerCase() !== selectedUser.username.toLowerCase() && (
                                    <span className="ml-1 text-[10px] text-amber-800 bg-amber-100 px-1 rounded border border-amber-300 font-bold">
                                      ต่างจาก AD ({selectedUser.username})
                                    </span>
                                  )}
                                </div>
                                <div className="text-[11px] text-slate-600 font-medium mt-0.5">
                                  บทบาท: <strong className="text-slate-800">{app.app_group_name || "Standard User"}</strong>
                                </div>
                              </div>
                            </div>

                            <div className="flex flex-col items-end gap-1">
                              {app.is_status_locked && (
                                <span className="px-2 py-0.5 rounded text-[10.5px] font-bold bg-amber-100 text-amber-950 border border-amber-300 flex items-center space-x-1" title="สถานะนี้ถูกล็อคเด็ดขาดโดย CIAM Admin ระบบลูกจะไม่สามารถเขียนทับได้">
                                  <Lock className="w-3 h-3 text-amber-800" />
                                  <span>ล็อคสิทธิ์โดย CIAM</span>
                                </span>
                              )}
                              {app.last_sync_status === "PENDING_PROVISION" && app.sso_enabled ? (
                                <span className="px-2 py-0.5 rounded text-xs font-bold bg-sky-100 text-sky-900 border border-sky-300">
                                  ⏳ รอสร้างในระบบลูก
                                </span>
                              ) : isEffectiveActive ? (
                                <span className="px-2 py-0.5 rounded text-xs font-bold bg-emerald-100 text-emerald-900 border border-emerald-300 flex items-center space-x-1">
                                  <span>เปิดใช้งาน</span>
                                  {app.status_origin === "SPOKE_APP" && (
                                    <span className="text-[10px] bg-emerald-200 text-emerald-950 px-1 rounded font-normal">
                                      (จาก Spoke)
                                    </span>
                                  )}
                                </span>
                              ) : (
                                <span
                                  className={`px-2 py-0.5 rounded text-xs font-bold flex items-center space-x-1 ${
                                    app.status_origin === "SPOKE_APP"
                                      ? "bg-amber-100 text-amber-950 border border-amber-300"
                                      : "bg-rose-100 text-rose-900 border border-rose-300"
                                  }`}
                                  title={app.status_reason || undefined}
                                >
                                  <span>ถูกระงับ</span>
                                  <span className="text-[10px] px-1 rounded font-normal bg-black/10">
                                    {app.status_origin === "SPOKE_APP"
                                      ? `โดย ${app.app_name}`
                                      : app.status_origin === "AD_INHERITED"
                                      ? "ตาม AD"
                                      : "โดย CIAM"}
                                  </span>
                                </span>
                              )}

                              {app.status_reason && (
                                <div
                                  className="text-[10px] text-slate-500 max-w-[200px] text-right truncate"
                                  title={app.status_reason}
                                >
                                  {app.status_reason}
                                </div>
                              )}

                              {app.is_approved_exception && (
                                <span className="text-[10px] bg-purple-100 text-purple-900 border border-purple-300 font-bold px-1.5 py-0.5 rounded">
                                  🛡️ ข้อยกเว้น ({app.exception_type})
                                </span>
                              )}
                            </div>
                          </div>

                          {/* App Action Buttons */}
                          <div className="pt-2 border-t border-slate-200/80 flex items-center justify-end space-x-2">
                            {app.mapping_id && (
                              <>
                                {/* Granular Per-System Access Toggle */}
                                <button
                                  type="button"
                                  onClick={() => handleToggleAppStatus(selectedUser, app)}
                                  disabled={togglingMappingId === app.mapping_id}
                                  className={`px-2.5 py-1 rounded text-[11px] font-bold transition-colors cursor-pointer flex items-center space-x-1 border ${
                                    isEffectiveActive
                                      ? "bg-rose-50 hover:bg-rose-100 text-rose-700 border-rose-300"
                                      : "bg-emerald-50 hover:bg-emerald-100 text-emerald-800 border-emerald-300"
                                  }`}
                                  title={isEffectiveActive ? "ระงับสิทธิ์เฉพาะระบบนี้ (ไม่กระทบระบบอื่น)" : "เปิดใช้งานสิทธิ์ระบบนี้"}
                                >
                                  {togglingMappingId === app.mapping_id ? (
                                    <Loader2 className="w-3 h-3 animate-spin" />
                                  ) : isEffectiveActive ? (
                                    <XCircle className="w-3 h-3 text-rose-600" />
                                  ) : (
                                    <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                                  )}
                                  <span>{isEffectiveActive ? "ระงับสิทธิ์ระบบนี้" : "เปิดใช้งานระบบนี้"}</span>
                                </button>

                                {/* CIAM Authority Lock Button */}
                                <button
                                  type="button"
                                  onClick={() => handleToggleAppLock(selectedUser, app)}
                                  disabled={lockingMappingId === app.mapping_id}
                                  className={`px-2.5 py-1 rounded text-[11px] font-bold transition-colors cursor-pointer flex items-center space-x-1 border ${
                                    app.is_status_locked
                                      ? "bg-amber-100 hover:bg-amber-200 text-amber-950 border-amber-400"
                                      : "bg-slate-50 hover:bg-slate-100 text-slate-700 border-slate-300"
                                  }`}
                                  title={
                                    app.is_status_locked
                                      ? "ปลดล็อคสิทธิ์ (อนุญาตให้ Spoke อัปเดตสถานะ)"
                                      : "ล็อคสิทธิ์เด็ดขาด (ห้าม Spoke แก้ไขสถานะกลับ)"
                                  }
                                >
                                  {lockingMappingId === app.mapping_id ? (
                                    <Loader2 className="w-3 h-3 animate-spin" />
                                  ) : app.is_status_locked ? (
                                    <Lock className="w-3 h-3 text-amber-800" />
                                  ) : (
                                    <Unlock className="w-3 h-3 text-slate-500" />
                                  )}
                                  <span>{app.is_status_locked ? "ปลดล็อค" : "🔒 ล็อคสิทธิ์"}</span>
                                </button>

                                <button
                                  type="button"
                                  onClick={() => handleOpenLinkModalForAccount(app, selectedUser)}
                                  className="px-2.5 py-1 rounded bg-indigo-50 hover:bg-indigo-100 text-indigo-700 border border-indigo-300 text-[11px] font-bold transition-colors cursor-pointer flex items-center space-x-1"
                                >
                                  <LinkIcon className="w-3 h-3" />
                                  <span>ย้าย/ผูกกับ AD</span>
                                </button>

                                {app.is_approved_exception ? (
                                  <button
                                    type="button"
                                    onClick={() => handleRevokeException(selectedUser, app.mapping_id)}
                                    className="px-2 py-1 rounded bg-purple-50 hover:bg-purple-100 text-purple-700 border border-purple-300 text-[11px] font-bold transition-colors cursor-pointer"
                                  >
                                    ยกเลิกยกเว้น
                                  </button>
                                ) : (
                                  <button
                                    type="button"
                                    onClick={() => handleOpenExceptionModalForAccount(app, selectedUser)}
                                    className="px-2 py-1 rounded bg-amber-50 hover:bg-amber-100 text-amber-800 border border-amber-300 text-[11px] font-bold transition-colors cursor-pointer"
                                  >
                                    อนุมัติข้อยกเว้น
                                  </button>
                                )}
                              </>
                            )}
                          </div>
                        </div>
                      );
                    })
                )}
              </div>
            </div>

            {/* Read-Only File Share Access Section (\\wa-files) */}
            <div className="space-y-2 pt-3 border-t border-slate-200">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div className="flex items-center gap-1.5 text-xs font-bold text-slate-800">
                  <FolderLock className="w-4 h-4 text-blue-600" />
                  <span>สิทธิ์ File Share (\\wa-files)</span>
                  <span className="px-1.5 py-0.5 rounded bg-slate-100 text-slate-600 text-[10px] font-bold">
                    {selectedUserFileShares.length} โฟลเดอร์
                  </span>
                </div>
                {selectedUserFileShares.length > 0 && (
                  <button
                    type="button"
                    onClick={() => handleDownloadUserFileShareExcel(selectedUser.username)}
                    disabled={exportingUserFileShare}
                    className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-emerald-50 hover:bg-emerald-100 text-emerald-700 border border-emerald-300 text-[11px] font-bold cursor-pointer disabled:opacity-50"
                  >
                    {exportingUserFileShare ? (
                      <Loader2 className="w-3 h-3 animate-spin" />
                    ) : (
                      <Download className="w-3 h-3" />
                    )}
                    <span>ดาวน์โหลด Excel ของคนนี้</span>
                  </button>
                )}
              </div>

              {loadingUserFileShares ? (
                <div className="text-[11px] text-slate-400 flex items-center gap-1.5 py-2">
                  <Loader2 className="w-3.5 h-3.5 animate-spin" /> กำลังตรวจสอบสิทธิ์ File Share...
                </div>
              ) : selectedUserFileShares.length === 0 ? (
                <div className="text-[11px] text-slate-400 py-1">
                  ไม่พบสิทธิ์เข้าถึงโฟลเดอร์บน \\wa-files (หรือยังไม่ได้ซิงก์ข้อมูล)
                </div>
              ) : (
                <div className="max-h-40 overflow-y-auto divide-y divide-slate-100 border border-slate-200 rounded-lg bg-slate-50/50">
                  {selectedUserFileShares.map((fs) => (
                    <div
                      key={fs.id}
                      className="px-3 py-1.5 flex items-center justify-between gap-2 text-[11px]"
                    >
                      <div className="min-w-0">
                        <div className="font-semibold text-slate-800 truncate" title={fs.folder_path}>
                          {fs.depth === 2 ? `${fs.root_folder_name}\\${fs.folder_name}` : fs.root_folder_name}
                        </div>
                        <div className="text-[10px] text-slate-500">
                          {fs.access_source === "BOTH"
                            ? "Direct + Group"
                            : fs.access_source === "GROUP"
                            ? `AD Group${fs.via_groups?.length ? ` (${fs.via_groups.join(", ")})` : ""}`
                            : "Direct ACE"}
                        </div>
                      </div>
                      <span
                        className={`px-2 py-0.5 rounded text-[10px] font-bold border shrink-0 ${
                          fs.access_level === "FULL_ACCESS"
                            ? "bg-rose-50 text-rose-700 border-rose-200"
                            : fs.access_level === "MODIFY"
                            ? "bg-amber-50 text-amber-800 border-amber-200"
                            : fs.access_level === "DENY"
                            ? "bg-slate-900 text-white border-slate-700"
                            : "bg-emerald-50 text-emerald-700 border-emerald-200"
                        }`}
                      >
                        {fs.access_level === "FULL_ACCESS"
                          ? "Full Access"
                          : fs.access_level === "MODIFY"
                          ? "Read / Write"
                          : fs.access_level === "READ_ONLY"
                          ? "Read Only"
                          : fs.access_level === "LIST_ONLY"
                          ? "List Only"
                          : fs.access_level === "DENY"
                          ? "Deny"
                          : fs.access_level}
                      </span>
                    </div>
                  ))}
                </div>
              )}
            </div>

            {/* Action Bar */}
            <div className="pt-3 border-t-2 border-slate-200 flex items-center justify-between">
              <button
                onClick={() => setSelectedUser(null)}
                className="px-4 py-2 rounded-md bg-white border-2 border-slate-300 hover:bg-slate-100 text-slate-800 text-xs font-bold cursor-pointer"
              >
                ปิด
              </button>

              <div className="flex items-center space-x-2">
                {(!selectedUser.is_active_in_ad || selectedUser.connected_apps.some((a) => !a.is_active_in_app)) && (
                  <button
                    onClick={() => {
                      const u = selectedUser;
                      setSelectedUser(null);
                      handleOpenActivateModal(u);
                    }}
                    className="flex items-center space-x-1.5 px-3.5 py-2 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm cursor-pointer"
                  >
                    <UserCheck className="w-4 h-4" />
                    <span>เปิดสิทธิ์คืน</span>
                  </button>
                )}

                <Link
                  href={`/offboarding?username=${selectedUser.username}`}
                  className="flex items-center space-x-1.5 px-4 py-2 rounded-md bg-rose-600 hover:bg-rose-700 text-white text-xs font-bold shadow-sm"
                >
                  <UserX className="w-4 h-4" />
                  <span>ระงับสิทธิ์พนักงาน</span>
                </Link>
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Create / Assign User Modal (One-Way AD Assignment & Local Account Provisioning) */}
      {isCreateModalOpen && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white max-w-xl w-full p-6 space-y-4 rounded-lg border-2 border-slate-300 shadow-2xl relative max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between border-b-2 border-slate-200 pb-3">
              <div className="flex items-center space-x-2.5">
                <div className="w-10 h-10 rounded-lg bg-blue-100 border border-blue-300 flex items-center justify-center text-blue-700 font-bold">
                  <UserPlus className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900">เพิ่มสิทธิ์ผู้ใช้เข้า Spoke App / สร้าง Local Account</h3>
                  <p className="text-xs text-slate-600 font-medium">
                    AD เป็นแบบ One-Way (ดึงบัญชีที่มีอยู่แล้วใน AD) หรือสร้างบัญชี Local พร้อมรหัสผ่านเริ่มต้น
                  </p>
                </div>
              </div>

              <button
                onClick={() => setIsCreateModalOpen(false)}
                className="w-8 h-8 rounded-md bg-slate-100 text-slate-600 hover:text-slate-900 flex items-center justify-center font-bold text-xs cursor-pointer"
              >
                ✕
              </button>
            </div>

            {createResult ? (
              <div className="space-y-4">
                <div className="p-4 rounded-md bg-emerald-50 border-2 border-emerald-300 text-emerald-950 text-xs space-y-1.5">
                  <div className="font-bold flex items-center space-x-1.5 text-sm">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span>ดำเนินการบันทึกและส่งข้อมูลไปยังระบบลูกเรียบร้อย</span>
                  </div>
                  <div>
                    Username: <strong className="font-mono text-emerald-900">{createResult.username}</strong> ({createResult.full_name})
                  </div>
                  <div>
                    ประเภทตัวตน:{" "}
                    <strong>
                      {createResult.ad_status === "LOCAL_ACCOUNT"
                        ? "Local Account (Non-AD • ยืนยันตัวตนผ่าน CIAM)"
                        : "Active Directory Account (One-Way Sync)"}
                    </strong>
                  </div>
                </div>

                {createResult.temporary_password && (
                  <div className="p-3.5 rounded-md bg-white border-2 border-emerald-400 text-xs space-y-2 shadow-2xs">
                    <div className="font-bold text-emerald-900 flex items-center space-x-1.5">
                      <Key className="w-4 h-4 text-emerald-600" />
                      <span>รหัสผ่านเริ่มต้นสำหรับ Local Account (กรุณาส่งมอบให้ผู้ใช้งาน)</span>
                    </div>
                    <div className="flex items-center justify-between bg-slate-50 px-3 py-2 rounded border border-slate-200">
                      <span className="font-mono font-bold text-sm text-emerald-700 select-all">
                        {createResult.temporary_password}
                      </span>
                      <button
                        type="button"
                        onClick={() => {
                          navigator.clipboard.writeText(createResult.temporary_password || "");
                          setCopiedCreatePwd(true);
                          setTimeout(() => setCopiedCreatePwd(false), 2500);
                        }}
                        className="inline-flex items-center space-x-1 px-2.5 py-1 rounded bg-emerald-600 hover:bg-emerald-700 text-white font-bold text-[11px] cursor-pointer"
                      >
                        {copiedCreatePwd ? <Check className="w-3.5 h-3.5" /> : <Copy className="w-3.5 h-3.5" />}
                        <span>{copiedCreatePwd ? "คัดลอกแล้ว" : "คัดลอกรหัสผ่าน"}</span>
                      </button>
                    </div>
                    <p className="text-[11px] text-slate-600 leading-relaxed">
                      • ใช้รหัสผ่านนี้เข้าสู่ระบบที่หน้า <strong>CIAM Portal (SSO)</strong> เพื่อเข้าใช้งานระบบลูกที่ได้รับสิทธิ์
                      {createResult.must_change_password ? " (ระบบจะบังคับให้เปลี่ยนรหัสผ่านเมื่อล็อกอินครั้งแรก)" : ""}
                    </p>
                  </div>
                )}

                {createResult.spoke_results && createResult.spoke_results.length > 0 && (
                  <div className="space-y-2">
                    <div className="text-xs font-bold text-slate-700 uppercase tracking-wider">
                      ผลการส่งคำสั่งไปยังระบบลูก (Spoke Provisioning Status)
                    </div>
                    <div className="space-y-1.5">
                      {createResult.spoke_results.map((sr) => {
                        const isQueuedOrPending = !sr.success || sr.status_code === 202;
                        return (
                          <div
                            key={sr.application_id}
                            className={`p-2.5 rounded-md border text-xs flex items-start justify-between gap-2 ${
                              sr.success && sr.status_code !== 202
                                ? "bg-emerald-50/70 border-emerald-300 text-emerald-950"
                                : "bg-amber-50 border-amber-300 text-amber-950"
                            }`}
                          >
                            <div className="space-y-0.5">
                              <div className="font-bold flex items-center space-x-1.5">
                                {sr.success && sr.status_code !== 202 ? (
                                  <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 shrink-0" />
                                ) : (
                                  <Clock className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                                )}
                                <span>{sr.app_name}</span>
                                <span className="text-[10px] font-mono px-1.5 py-0.2 rounded bg-white border border-slate-200 text-slate-700">
                                  {sr.connector_type}
                                </span>
                              </div>
                              <div className="text-[11px] text-slate-700 pl-5">{sr.message}</div>
                            </div>
                            <span
                              className={`text-[10px] font-black px-2 py-0.5 rounded shrink-0 ${
                                sr.success && sr.status_code !== 202
                                  ? "bg-emerald-200 text-emerald-900"
                                  : isQueuedOrPending
                                  ? "bg-amber-200 text-amber-950"
                                  : "bg-rose-200 text-rose-900"
                              }`}
                            >
                              {sr.success && sr.status_code !== 202 ? "สร้างสำเร็จ" : "รอซิงก์ / WAIT"}
                            </span>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                )}

                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() => setIsCreateModalOpen(false)}
                    className="px-5 py-2 rounded-md bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-sm cursor-pointer"
                  >
                    เสร็จสิ้น
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleCreateSubmit} className="space-y-4">
                {/* Mode Tabs */}
                <div className="grid grid-cols-2 gap-2 p-1 bg-slate-100 rounded-lg border border-slate-200 text-xs">
                  <button
                    type="button"
                    onClick={() => {
                      setCreateMode("ad_assign");
                      setCreateError(null);
                    }}
                    className={`py-2 px-3 rounded-md font-bold transition-all cursor-pointer flex items-center justify-center space-x-1.5 ${
                      createMode === "ad_assign"
                        ? "bg-white text-blue-700 shadow-xs border border-blue-200"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    <Shield className="w-3.5 h-3.5" />
                    <span>เพิ่มผู้ใช้ AD เข้า Spoke App</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => {
                      setCreateMode("local_create");
                      setCreateError(null);
                    }}
                    className={`py-2 px-3 rounded-md font-bold transition-all cursor-pointer flex items-center justify-center space-x-1.5 ${
                      createMode === "local_create"
                        ? "bg-white text-emerald-700 shadow-xs border border-emerald-200"
                        : "text-slate-600 hover:text-slate-900"
                    }`}
                  >
                    <Key className="w-3.5 h-3.5" />
                    <span>สร้าง Local Account ใหม่</span>
                  </button>
                </div>

                {createError && (
                  <div className="p-3 rounded-md bg-rose-50 border-2 border-rose-400 text-rose-900 text-xs font-bold">
                    {createError}
                  </div>
                )}

                {createMode === "ad_assign" ? (
                  <div className="space-y-3 text-xs">
                    <div className="p-3 rounded-lg bg-blue-50/70 border border-blue-200 text-[11px] text-blue-950 leading-relaxed">
                      <strong>One-Way AD Sync:</strong> ระบบ Central IAM จะไม่สร้างบัญชีใหม่บน Active Directory — กรุณาเลือกพนักงานที่มีบัญชีใน AD อยู่แล้วเพื่อส่งสิทธิ์เข้า Spoke App (ล็อกอินด้วยรหัสผ่าน Windows/AD เดิม)
                    </div>

                    <div>
                      <label className="block text-slate-700 mb-1 font-bold">
                        ค้นหาพนักงานจาก Active Directory *
                      </label>
                      <div className="relative">
                        <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                        <input
                          type="text"
                          placeholder="พิมพ์ชื่อ, Username หรือแผนก (เช่น Chaiwat.N)..."
                          value={adSearchQuery}
                          onChange={(e) => setAdSearchQuery(e.target.value)}
                          className="w-full pl-8 pr-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-medium focus:outline-none focus:border-blue-600"
                        />
                      </div>
                    </div>

                    <div className="max-h-44 overflow-y-auto border-2 border-slate-300 rounded-md divide-y divide-slate-200 bg-white">
                      {adCandidatesForModal.length === 0 ? (
                        <div className="p-3 text-center text-xs text-slate-500">
                          ไม่พบบัญชี Active Directory ที่ตรงกับคำค้นหา (กรุณากดปุ่ม &ldquo;ซิงก์จาก AD&rdquo; หากเพิ่งสร้างใน AD)
                        </div>
                      ) : (
                        adCandidatesForModal.slice(0, 50).map((cand) => {
                          const isSelected = selectedAdUser?.id === cand.id;
                          return (
                            <div
                              key={cand.id}
                              onClick={() => setSelectedAdUser(cand)}
                              className={`p-2.5 flex items-center justify-between cursor-pointer transition-colors text-xs ${
                                isSelected
                                  ? "bg-blue-50 border-l-4 border-l-blue-600 font-bold"
                                  : "hover:bg-slate-50"
                              }`}
                            >
                              <div>
                                <div className="text-slate-900 font-bold">{cand.full_name}</div>
                                <div className="text-[11px] text-slate-600 flex items-center space-x-2">
                                  <span className="font-mono text-blue-700 font-bold">{cand.username}</span>
                                  {cand.department && (
                                    <>
                                      <span>•</span>
                                      <span>{cand.department}</span>
                                    </>
                                  )}
                                </div>
                              </div>
                              {isSelected && (
                                <span className="bg-blue-600 text-white p-1 rounded-full shrink-0">
                                  <Check className="w-3 h-3" />
                                </span>
                              )}
                            </div>
                          );
                        })
                      )}
                    </div>

                    {selectedAdUser && (
                      <div className="p-2.5 rounded-md bg-slate-50 border border-slate-300 flex items-center justify-between text-xs">
                        <div>
                          <span className="text-slate-500">ผู้ที่เลือก:</span>{" "}
                          <strong className="text-slate-900">{selectedAdUser.full_name}</strong>{" "}
                          <span className="font-mono text-blue-700 font-bold">({selectedAdUser.username})</span>
                        </div>
                        <button
                          type="button"
                          onClick={() => setSelectedAdUser(null)}
                          className="text-[11px] text-rose-600 hover:underline font-bold cursor-pointer"
                        >
                          เปลี่ยนคน
                        </button>
                      </div>
                    )}
                  </div>
                ) : (
                  <div className="space-y-3 text-xs">
                    <div className="p-3 rounded-lg bg-emerald-50/70 border border-emerald-200 text-[11px] text-emerald-950 leading-relaxed">
                      <strong>Local Account (Non-AD):</strong> สำหรับผู้ใช้งานภายนอก/เฉพาะกิจที่ไม่มีบัญชีใน Active Directory — ระบบจะตั้งรหัสผ่านให้ใช้เข้าสู่ระบบผ่าน CIAM SSO และส่งให้ Spoke App ทันที
                    </div>

                    <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
                      <div>
                        <label className="block text-slate-700 mb-1 font-bold">Username *</label>
                        <input
                          type="text"
                          required
                          placeholder="เช่น supplier.01 หรือ test.1"
                          value={createForm.username}
                          onChange={(e) => setCreateForm({ ...createForm, username: e.target.value })}
                          className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-slate-900 font-medium focus:outline-none focus:border-emerald-600"
                        />
                      </div>

                      <div>
                        <label className="block text-slate-700 mb-1 font-bold">ชื่อ-นามสกุล *</label>
                        <input
                          type="text"
                          required
                          placeholder="เช่น สมชาย ภายนอก"
                          value={createForm.full_name}
                          onChange={(e) => setCreateForm({ ...createForm, full_name: e.target.value })}
                          className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-slate-900 font-medium focus:outline-none focus:border-emerald-600"
                        />
                      </div>

                      <div>
                        <label className="block text-slate-700 mb-1 font-bold">แผนก / หน่วยงาน</label>
                        <input
                          type="text"
                          placeholder="เช่น Outsource, จัดซื้อ, IT"
                          value={createForm.department}
                          onChange={(e) => setCreateForm({ ...createForm, department: e.target.value })}
                          className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-slate-900 font-medium focus:outline-none focus:border-emerald-600"
                        />
                      </div>

                      <div>
                        <label className="block text-slate-700 mb-1 font-bold">อีเมลติดต่อ</label>
                        <input
                          type="email"
                          placeholder="เช่น partner@company.com"
                          value={createForm.email}
                          onChange={(e) => setCreateForm({ ...createForm, email: e.target.value })}
                          className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-slate-900 font-medium focus:outline-none focus:border-emerald-600"
                        />
                      </div>

                      <div>
                        <label className="block text-slate-700 mb-1 font-bold">เบอร์โทรศัพท์</label>
                        <input
                          type="text"
                          placeholder="เช่น 081-234-5678"
                          value={createForm.telephone}
                          onChange={(e) => setCreateForm({ ...createForm, telephone: e.target.value })}
                          className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-slate-900 font-medium focus:outline-none focus:border-emerald-600"
                        />
                      </div>

                      <div>
                        <label className="block text-slate-700 mb-1 font-bold">Telegram ID</label>
                        <input
                          type="text"
                          placeholder="เช่น @somchai หรือ 123456789"
                          value={createForm.telegram_id}
                          onChange={(e) => setCreateForm({ ...createForm, telegram_id: e.target.value })}
                          className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-slate-900 font-medium focus:outline-none focus:border-emerald-600"
                        />
                      </div>
                    </div>

                    {/* Initial Password for Local Account */}
                    <div className="p-3.5 rounded-lg bg-emerald-50/70 border-2 border-emerald-300 space-y-2.5">
                      <div>
                        <label className="block text-xs font-bold text-slate-800 mb-1">
                          รหัสผ่านเริ่มต้น (Initial Password)
                        </label>
                        <input
                          type="text"
                          maxLength={16}
                          value={createForm.password}
                          onChange={(e) => setCreateForm({ ...createForm, password: e.target.value })}
                          placeholder="ปล่อยว่างไว้เพื่อให้ระบบสุ่มรหัสผ่านให้อัตโนมัติ (8-16 ตัวอักษร)"
                          className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-mono focus:outline-none focus:border-emerald-600"
                        />
                        <p className="text-[11px] text-slate-600 mt-1">
                          นโยบายความปลอดภัย: ความยาว 8-16 ตัวอักษร มีตัวพิมพ์ใหญ่, พิมพ์เล็ก, ตัวเลข และอักขระพิเศษ (ห้ามมี Username)
                        </p>
                      </div>

                      <label className="flex items-start gap-2 cursor-pointer select-none">
                        <input
                          type="checkbox"
                          checked={createForm.must_change_password}
                          onChange={(e) =>
                            setCreateForm({ ...createForm, must_change_password: e.target.checked })
                          }
                          className="w-4 h-4 mt-0.5 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500 cursor-pointer"
                        />
                        <span className="text-xs font-bold text-slate-800">
                          บังคับให้ผู้ใช้เปลี่ยนรหัสผ่านเมื่อเข้าสู่ระบบครั้งแรก (90-Day Rotation Policy)
                        </span>
                      </label>
                    </div>
                  </div>
                )}

                {/* Spoke Systems */}
                <div className="space-y-2">
                  <label className="text-xs font-bold text-slate-700 uppercase tracking-wider block">
                    เลือกระบบลูกที่ต้องการสร้างบัญชีและกำหนดบทบาท
                  </label>

                  <div className="space-y-2 max-h-56 overflow-y-auto pr-1">
                    {provisionableApps.map((app) => {
                      const spokeState = selectedSpokes[app.id] || { selected: false, group_name: "Standard User" };
                      const alreadyAssigned =
                        createMode === "ad_assign" &&
                        selectedAdUser?.connected_apps.some(
                          (ca) => ca.application_id === app.id || ca.app_code.toLowerCase() === app.app_code.toLowerCase()
                        );
                      return (
                        <div
                          key={app.id}
                          className={`p-3 rounded-lg border-2 transition-colors flex items-center justify-between gap-2 text-xs ${
                            spokeState.selected
                              ? "bg-blue-50 border-blue-400"
                              : "bg-white border-slate-300"
                          }`}
                        >
                          <label className="flex items-center space-x-2.5 cursor-pointer select-none">
                            <input
                              type="checkbox"
                              checked={spokeState.selected}
                              onChange={(e) =>
                                setSelectedSpokes({
                                  ...selectedSpokes,
                                  [app.id]: { ...spokeState, selected: e.target.checked },
                                })
                              }
                              className="w-4 h-4 rounded border-slate-300 text-blue-600 focus:ring-blue-500 cursor-pointer"
                            />
                            <span className="font-bold text-slate-900">{app.app_name}</span>
                            <span className="text-[10px] px-1.5 py-0.2 bg-slate-100 text-slate-700 border border-slate-200 rounded font-bold">
                              {app.connector_type === "SSO_ONLY" ? "Mode C (Agent)" : app.connector_type}
                            </span>
                            {alreadyAssigned && (
                              <span className="text-[10px] px-1.5 py-0.2 bg-emerald-100 text-emerald-800 border border-emerald-200 rounded font-bold">
                                มีสิทธิ์แล้ว (ซิงก์ซ้ำได้)
                              </span>
                            )}
                          </label>

                          {spokeState.selected && (
                            <div className="flex items-center space-x-1.5">
                              <span className="text-xs text-slate-600 font-bold">บทบาท:</span>
                              <input
                                type="text"
                                value={spokeState.group_name}
                                onChange={(e) =>
                                  setSelectedSpokes({
                                    ...selectedSpokes,
                                    [app.id]: { ...spokeState, group_name: e.target.value },
                                  })
                                }
                                className="px-2.5 py-1 bg-white border-2 border-slate-300 rounded text-xs text-slate-900 font-bold focus:outline-none focus:border-blue-600 w-36"
                              />
                            </div>
                          )}
                        </div>
                      );
                    })}
                  </div>
                </div>

                <div className="pt-3 border-t-2 border-slate-200 flex items-center justify-end space-x-2.5">
                  <button
                    type="button"
                    onClick={() => setIsCreateModalOpen(false)}
                    className="px-4 py-2 rounded-md bg-white border-2 border-slate-300 hover:bg-slate-100 text-slate-800 text-xs font-bold cursor-pointer"
                  >
                    ยกเลิก
                  </button>
                  <button
                    type="submit"
                    disabled={createLoading}
                    className="flex items-center space-x-1.5 px-5 py-2 rounded-md bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-sm disabled:opacity-50 cursor-pointer"
                  >
                    {createLoading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>กำลังดำเนินการ...</span>
                      </>
                    ) : (
                      <>
                        <Check className="w-4 h-4" />
                        <span>
                          {createMode === "ad_assign" ? "ส่งสิทธิ์ผู้ใช้ AD เข้า Spoke App" : "สร้างบัญชี Local Account"}
                        </span>
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Activate User Modal */}
      {isActivateModalOpen && activateTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white max-w-md w-full p-6 space-y-4 rounded-lg border-2 border-slate-300 shadow-2xl relative">
            <div className="flex items-start justify-between border-b-2 border-slate-200 pb-3">
              <div className="flex items-center space-x-2.5">
                <div className="w-9 h-9 rounded-md bg-emerald-100 border border-emerald-300 flex items-center justify-center text-emerald-800 font-bold">
                  <UserCheck className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900">เปิดใช้งานสิทธิ์พนักงานคืน</h3>
                  <div className="text-xs text-slate-600 font-medium">
                    เปิดสิทธิ์ <span className="font-mono text-emerald-800 font-bold">{activateTarget.username}</span> ใน AD และระบบลูก
                  </div>
                </div>
              </div>
              <button
                onClick={() => setIsActivateModalOpen(false)}
                className="w-8 h-8 rounded-md bg-slate-100 text-slate-600 hover:text-slate-900 flex items-center justify-center font-bold text-xs"
              >
                ✕
              </button>
            </div>

            {activateResult ? (
              <div className="space-y-3">
                <div className="p-3.5 rounded-md bg-emerald-50 border-2 border-emerald-300 text-emerald-950 text-xs">
                  <div className="font-bold flex items-center space-x-1.5 mb-1 text-sm">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span>เปิดใช้งานสิทธิ์คืนสำเร็จเรียบร้อย</span>
                  </div>
                  <span className="font-medium">สถานะบัญชีได้รับการตั้งค่าเป็น ACTIVE ในระบบทั้งหมด</span>
                </div>

                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() => setIsActivateModalOpen(false)}
                    className="px-4 py-2 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm cursor-pointer"
                  >
                    เสร็จสิ้น
                  </button>
                </div>
              </div>
            ) : (
              <div className="space-y-4">
                <div className="p-3 rounded-md bg-slate-50 border-2 border-slate-300 text-xs space-y-1.5">
                  <div className="flex justify-between">
                    <span className="text-slate-600 font-medium">พนักงาน:</span>
                    <span className="font-bold text-slate-900">{activateTarget.full_name}</span>
                  </div>
                  <div className="flex justify-between">
                    <span className="text-slate-600 font-medium">Username:</span>
                    <span className="font-mono text-blue-700 font-bold">{activateTarget.username}</span>
                  </div>
                </div>

                <div>
                  <label className="block text-xs text-slate-700 mb-1 font-bold">เหตุผลการคืนสิทธิ์</label>
                  <textarea
                    rows={2}
                    value={activateReason}
                    onChange={(e) => setActivateReason(e.target.value)}
                    className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-medium focus:outline-none focus:border-emerald-600"
                  />
                </div>

                <div className="pt-2 border-t-2 border-slate-200 flex items-center justify-end space-x-2.5">
                  <button
                    onClick={() => setIsActivateModalOpen(false)}
                    className="px-4 py-2 rounded-md bg-white border-2 border-slate-300 hover:bg-slate-100 text-slate-800 text-xs font-bold cursor-pointer"
                  >
                    ยกเลิก
                  </button>
                  <button
                    onClick={handleActivateSubmit}
                    disabled={activateLoading}
                    className="flex items-center space-x-1.5 px-4 py-2 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm disabled:opacity-50 cursor-pointer"
                  >
                    {activateLoading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>กำลังดำเนินการ...</span>
                      </>
                    ) : (
                      <>
                        <UserCheck className="w-4 h-4" />
                        <span>ยืนยันคืนสิทธิ์</span>
                      </>
                    )}
                  </button>
                </div>
              </div>
            )}
          </div>
        </div>
      )}
      {/* Identity Link Modal */}
      {isLinkModalOpen && linkTargetAccount && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white max-w-lg w-full p-6 space-y-4 rounded-lg border-2 border-slate-300 shadow-2xl relative max-h-[90vh] overflow-y-auto">
            <div className="flex items-start justify-between border-b-2 border-slate-200 pb-3">
              <div className="flex items-center space-x-2.5">
                <div className="w-10 h-10 rounded-lg bg-indigo-100 border border-indigo-300 flex items-center justify-center text-indigo-700 font-bold">
                  <LinkIcon className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900">ผูกบัญชีเข้ากับตัวตนหลักใน AD</h3>
                  <p className="text-xs text-slate-600 font-medium">
                    แก้ปัญหาชื่อสะกดไม่ตรงกัน (เช่น Nattcha.S vs Natcha.S) หรือรวมบัญชีระบบลูก
                  </p>
                </div>
              </div>

              <button
                onClick={() => setIsLinkModalOpen(false)}
                className="w-8 h-8 rounded-md bg-slate-100 text-slate-600 hover:text-slate-900 flex items-center justify-center font-bold text-xs"
              >
                ✕
              </button>
            </div>

            {linkSuccessMsg ? (
              <div className="space-y-4">
                <div className="p-4 rounded-md bg-emerald-50 border-2 border-emerald-300 text-emerald-950 text-xs space-y-1">
                  <div className="font-bold flex items-center space-x-1.5 text-sm">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span>ผูกบัญชีเรียบร้อยแล้ว</span>
                  </div>
                  <p className="font-medium text-slate-700">{linkSuccessMsg}</p>
                </div>

                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() => setIsLinkModalOpen(false)}
                    className="px-5 py-2 rounded-md bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm cursor-pointer"
                  >
                    เสร็จสิ้น
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleLinkSubmit} className="space-y-4">
                {linkError && (
                  <div className="p-3 rounded-md bg-rose-50 border-2 border-rose-400 text-rose-900 text-xs font-bold">
                    {linkError}
                  </div>
                )}

                {/* Source Account Info */}
                <div className="p-3 bg-slate-50 border-2 border-slate-300 rounded-md text-xs space-y-1">
                  <span className="text-[11px] font-bold text-slate-500 uppercase block">บัญชีระบบลูกที่ต้องการผูก:</span>
                  <div className="font-bold text-slate-900 flex items-center space-x-2">
                    <span className="bg-slate-200 px-2 py-0.5 rounded text-slate-800">{linkTargetAccount.app_name}</span>
                    <span className="font-mono text-indigo-700 bg-indigo-50 px-2 py-0.5 rounded border border-indigo-200">
                      {linkTargetAccount.app_username}
                    </span>
                    <span className="text-slate-500">({linkTargetAccount.current_identity_name})</span>
                  </div>
                </div>

                {/* Target AD Identity Selection */}
                <div className="space-y-1.5">
                  <label className="block text-xs font-bold text-slate-700">
                    เลือกตัวตนหลักใน Active Directory ที่ต้องการผูกเข้า *
                  </label>
                  <input
                    type="text"
                    placeholder="พิมพ์ค้นหาชื่อ หรือ Username ใน AD เช่น Natcha..."
                    value={linkSearchAd}
                    onChange={(e) => setLinkSearchAd(e.target.value)}
                    className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-medium placeholder:text-slate-400 focus:outline-none focus:border-indigo-600"
                  />

                  <div className="max-h-48 overflow-y-auto border-2 border-slate-300 rounded-md divide-y divide-slate-200 bg-white">
                    {adCandidates.length === 0 ? (
                      <div className="p-3 text-center text-xs text-slate-500">ไม่พบตัวตนใน AD ที่ตรงกับคำค้นหา</div>
                    ) : (
                      adCandidates.map((cand) => (
                        <div
                          key={cand.id}
                          onClick={() => setLinkTargetIdentityId(cand.id)}
                          className={`p-2.5 flex items-center justify-between cursor-pointer transition-colors text-xs ${
                            linkTargetIdentityId === cand.id
                              ? "bg-indigo-50 border-l-4 border-l-indigo-600 font-bold"
                              : "hover:bg-slate-50"
                          }`}
                        >
                          <div>
                            <div className="text-slate-900 font-bold">{cand.full_name}</div>
                            <div className="text-[11px] text-slate-600 flex items-center space-x-2">
                              <span className="font-mono text-indigo-700">{cand.username}</span>
                              <span>•</span>
                              <span>{cand.department || "-"}</span>
                            </div>
                          </div>
                          {linkTargetIdentityId === cand.id && (
                            <span className="bg-indigo-600 text-white p-1 rounded-full">
                              <Check className="w-3 h-3" />
                            </span>
                          )}
                        </div>
                      ))
                    )}
                  </div>
                </div>

                {/* Reason */}
                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    เหตุผลในการผูกบัญชี (Audit Justification) *
                  </label>
                  <textarea
                    rows={2}
                    required
                    value={linkReason}
                    onChange={(e) => setLinkReason(e.target.value)}
                    placeholder="เช่น สะกดชื่อต่างกันใน SAP B1 (Nattcha.S) ตรงกับ AD (Natcha.S)"
                    className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-medium focus:outline-none focus:border-indigo-600"
                  />
                </div>

                <div className="pt-2 border-t-2 border-slate-200 flex items-center justify-end space-x-2.5">
                  <button
                    type="button"
                    onClick={() => setIsLinkModalOpen(false)}
                    className="px-4 py-2 rounded-md bg-white border-2 border-slate-300 hover:bg-slate-100 text-slate-800 text-xs font-bold cursor-pointer"
                  >
                    ยกเลิก
                  </button>
                  <button
                    type="submit"
                    disabled={linkLoading || !linkTargetIdentityId}
                    className="flex items-center space-x-1.5 px-5 py-2 rounded-md bg-indigo-600 hover:bg-indigo-700 text-white text-xs font-bold shadow-sm disabled:opacity-50 cursor-pointer"
                  >
                    {linkLoading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>กำลังดำเนินการ...</span>
                      </>
                    ) : (
                      <>
                        <LinkIcon className="w-4 h-4" />
                        <span>ยืนยันการผูกบัญชี</span>
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Exception Modal */}
      {isExceptionModalOpen && exceptionTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white max-w-md w-full p-6 space-y-4 rounded-lg border-2 border-slate-300 shadow-2xl relative">
            <div className="flex items-start justify-between border-b-2 border-slate-200 pb-3">
              <div className="flex items-center space-x-2.5">
                <div className="w-10 h-10 rounded-lg bg-amber-100 border border-amber-300 flex items-center justify-center text-amber-800 font-bold">
                  <Shield className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900">อนุมัติข้อยกเว้นบัญชี (Exception Approval)</h3>
                  <p className="text-xs text-slate-600 font-medium">
                    ยอมรับการคงอยู่ของบัญชี พร้อมระบุเหตุผลเพื่อไม่ให้นับเป็นบัญชีผี
                  </p>
                </div>
              </div>

              <button
                onClick={() => setIsExceptionModalOpen(false)}
                className="w-8 h-8 rounded-md bg-slate-100 text-slate-600 hover:text-slate-900 flex items-center justify-center font-bold text-xs"
              >
                ✕
              </button>
            </div>

            {exceptionSuccessMsg ? (
              <div className="space-y-4">
                <div className="p-4 rounded-md bg-emerald-50 border-2 border-emerald-300 text-emerald-950 text-xs space-y-1">
                  <div className="font-bold flex items-center space-x-1.5 text-sm">
                    <CheckCircle2 className="w-4 h-4 text-emerald-600" />
                    <span>บันทึกข้อยกเว้นเรียบร้อยแล้ว</span>
                  </div>
                  <p className="font-medium text-slate-700">{exceptionSuccessMsg}</p>
                </div>

                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() => setIsExceptionModalOpen(false)}
                    className="px-5 py-2 rounded-md bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold shadow-sm cursor-pointer"
                  >
                    เสร็จสิ้น
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleExceptionSubmit} className="space-y-4">
                {exceptionError && (
                  <div className="p-3 rounded-md bg-rose-50 border-2 border-rose-400 text-rose-900 text-xs font-bold">
                    {exceptionError}
                  </div>
                )}

                <div className="p-3 bg-slate-50 border-2 border-slate-300 rounded-md text-xs space-y-1">
                  <span className="text-[11px] font-bold text-slate-500 uppercase block">บัญชีที่ต้องการอนุมัติ:</span>
                  <div className="font-bold text-slate-900">{exceptionTarget.name}</div>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    ประเภทข้อยกเว้น (Exception Type) *
                  </label>
                  <select
                    value={exceptionType}
                    onChange={(e) => setExceptionType(e.target.value)}
                    className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-bold focus:outline-none focus:border-amber-600"
                  >
                    <option value="NAME_MISMATCH">🔤 NAME_MISMATCH - ชื่อสะกดต่างกันในระบบเดิม (เช่น Nattcha.S vs Natcha.S)</option>
                    <option value="SERVICE_ACCOUNT">⚙️ SERVICE_ACCOUNT - บัญชีระบบ หรือ งานประมวลผลอัตโนมัติ (Batch / RPA)</option>
                    <option value="EXTERNAL_VENDOR">🏢 EXTERNAL_VENDOR - ที่ปรึกษา หรือ บัญชีคู่ค้าภายนอก</option>
                    <option value="LEGACY_EXCEPTION">📁 LEGACY_EXCEPTION - บัญชีเฉพาะระบบเก่าที่ยกเว้นการมีตัวตนใน AD</option>
                    <option value="OTHER">📝 OTHER - อื่นๆ (ตามเหตุผลแนบ)</option>
                  </select>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    เหตุผลความจำเป็นทางธุรกิจ (Business Justification) *
                  </label>
                  <textarea
                    rows={3}
                    required
                    value={exceptionReason}
                    onChange={(e) => setExceptionReason(e.target.value)}
                    placeholder="ระบุเหตุผล เช่น สะกดชื่อเพิ่ม 't' ใน SAP B1 เพื่อใช้งานต่อเนื่อง ได้รับการตรวจสอบและรับรองแล้ว"
                    className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-medium focus:outline-none focus:border-amber-600"
                  />
                </div>

                <div className="pt-2 border-t-2 border-slate-200 flex items-center justify-end space-x-2.5">
                  <button
                    type="button"
                    onClick={() => setIsExceptionModalOpen(false)}
                    className="px-4 py-2 rounded-md bg-white border-2 border-slate-300 hover:bg-slate-100 text-slate-800 text-xs font-bold cursor-pointer"
                  >
                    ยกเลิก
                  </button>
                  <button
                    type="submit"
                    disabled={exceptionLoading}
                    className="flex items-center space-x-1.5 px-5 py-2 rounded-md bg-amber-600 hover:bg-amber-700 text-white text-xs font-bold shadow-sm disabled:opacity-50 cursor-pointer"
                  >
                    {exceptionLoading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>กำลังดำเนินการ...</span>
                      </>
                    ) : (
                      <>
                        <Shield className="w-4 h-4" />
                        <span>อนุมัติข้อยกเว้น</span>
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}

      {/* Local Portal Account Modal */}
      {isLocalAccountModalOpen && localAccountTarget && (
        <div className="fixed inset-0 z-50 flex items-center justify-center p-4 bg-slate-900/60 backdrop-blur-xs">
          <div className="bg-white max-w-md w-full p-6 space-y-4 rounded-lg border-2 border-slate-300 shadow-2xl relative">
            <div className="flex items-start justify-between border-b-2 border-slate-200 pb-3">
              <div className="flex items-center space-x-2.5">
                <div className="w-10 h-10 rounded-lg bg-emerald-100 border border-emerald-300 flex items-center justify-center text-emerald-800 font-bold">
                  <Key className="w-5 h-5" />
                </div>
                <div>
                  <h3 className="text-base font-bold text-slate-900">
                    {localAccountTarget.is_approved_exception && localAccountTarget.exception_type === "LOCAL_ACCOUNT"
                      ? "รีเซ็ตรหัสผ่าน Local Portal"
                      : "อนุมัติเป็น Local Portal Account"}
                  </h3>
                  <p className="text-xs text-slate-600 font-medium">
                    กำหนดรหัสผ่านกลางสำหรับล็อกอินเข้า App Portal โดยตรง
                  </p>
                </div>
              </div>

              <button
                onClick={() => setIsLocalAccountModalOpen(false)}
                className="w-8 h-8 rounded-md bg-slate-100 text-slate-600 hover:text-slate-900 flex items-center justify-center font-bold text-xs"
              >
                ✕
              </button>
            </div>

            {localAccountResult ? (
              <div className="space-y-4">
                <div className="p-4 rounded-md bg-emerald-50 border-2 border-emerald-300 text-emerald-950 text-xs space-y-3">
                  <div className="font-bold flex items-center space-x-1.5 text-sm text-emerald-900">
                    <CheckCircle2 className="w-5 h-5 text-emerald-600" />
                    <span>บันทึกบัญชี Local Portal เรียบร้อยแล้ว</span>
                  </div>
                  <p className="font-medium text-slate-700 leading-relaxed">
                    ผู้ใช้งานสามารถนำข้อมูลด้านล่างไปล็อกอินที่หน้าต่าง <strong>Single Sign-On (App Portal)</strong> เพื่อเข้าสู่ระบบได้ทันที
                  </p>

                  <div className="p-3 bg-white rounded-md border border-emerald-300 space-y-2">
                    <div className="flex justify-between items-center text-xs">
                      <span className="text-slate-500 font-medium">ชื่อผู้ใช้ (Username):</span>
                      <span className="font-mono font-bold text-slate-900">{localAccountResult.username}</span>
                    </div>
                    <div className="flex justify-between items-center text-xs">
                      <span className="text-slate-500 font-medium">รหัสผ่านเริ่มต้น (Password):</span>
                      <div className="flex items-center space-x-1.5">
                        <span className="font-mono font-bold text-emerald-700 bg-emerald-50 px-2 py-0.5 rounded border border-emerald-200">
                          {localAccountResult.temporary_password}
                        </span>
                        <button
                          type="button"
                          onClick={() => handleCopyPassword(localAccountResult.temporary_password)}
                          className="p-1 rounded hover:bg-slate-100 text-slate-600 cursor-pointer"
                          title="คัดลอกรหัสผ่าน"
                        >
                          {copiedPassword ? (
                            <Check className="w-4 h-4 text-emerald-600" />
                          ) : (
                            <Copy className="w-4 h-4" />
                          )}
                        </button>
                      </div>
                    </div>
                  </div>
                </div>

                <div className="pt-2 flex justify-end">
                  <button
                    onClick={() => setIsLocalAccountModalOpen(false)}
                    className="px-5 py-2 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm cursor-pointer"
                  >
                    เสร็จสิ้น
                  </button>
                </div>
              </div>
            ) : (
              <form onSubmit={handleLocalAccountSubmit} className="space-y-4">
                {localAccountError && (
                  <div className="p-3 rounded-md bg-rose-50 border-2 border-rose-400 text-rose-900 text-xs font-bold">
                    {localAccountError}
                  </div>
                )}

                <div className="p-3 bg-slate-50 border-2 border-slate-300 rounded-md text-xs space-y-1">
                  <span className="text-[11px] font-bold text-slate-500 uppercase block">บัญชีเป้าหมาย:</span>
                  <div className="font-bold text-slate-900 text-sm">{localAccountTarget.full_name}</div>
                  <div className="font-mono text-blue-700 text-xs">{localAccountTarget.username}</div>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    รหัสผ่านเริ่มต้น (Temporary Password)
                  </label>
                  <input
                    type="text"
                    maxLength={16}
                    value={localPassword}
                    onChange={(e) => setLocalPassword(e.target.value)}
                    placeholder="ปล่อยว่างไว้เพื่อให้ระบบสุ่มรหัสผ่านให้อัตโนมัติ"
                    className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-mono focus:outline-none focus:border-emerald-600"
                  />
                  <p className="text-[11px] text-slate-500 mt-1 leading-snug">
                    หากไม่ระบุ ระบบจะสุ่มรหัสผ่านตามนโยบายอัตโนมัติ (8-16 ตัวอักษร: ตัวพิมพ์ใหญ่, ตัวพิมพ์เล็ก, ตัวเลข และอักขระพิเศษ, หมดอายุทุก 90 วัน)
                  </p>
                </div>

                <div className="p-3 bg-emerald-50/70 border border-emerald-300 rounded-md">
                  <label className="flex items-start gap-2.5 cursor-pointer select-none">
                    <input
                      type="checkbox"
                      checked={localMustChangePassword}
                      onChange={(e) => setLocalMustChangePassword(e.target.checked)}
                      className="w-4 h-4 mt-0.5 rounded border-slate-300 text-emerald-600 focus:ring-emerald-500 cursor-pointer"
                    />
                    <div>
                      <span className="text-xs font-bold text-slate-800 block">
                        บังคับให้ผู้ใช้เปลี่ยนรหัสผ่านเมื่อเข้าสู่ระบบครั้งแรก
                      </span>
                      <span className="text-[11px] text-slate-600 block leading-tight mt-0.5">
                        ระบบจะแสดงหน้าต่างให้ตั้งรหัสผ่านใหม่ (8-16 ตัวอักษร, พิมพ์ใหญ่, เล็ก, ตัวเลข, อักขระพิเศษ) ทันทีที่ล็อกอินเข้าสู่ App Portal
                      </span>
                    </div>
                  </label>
                </div>

                <div>
                  <label className="block text-xs font-bold text-slate-700 mb-1">
                    บันทึกเหตุผล / หมายเหตุ (Audit Justification) *
                  </label>
                  <textarea
                    rows={2}
                    required
                    value={localNotes}
                    onChange={(e) => setLocalNotes(e.target.value)}
                    placeholder="เช่น ผู้รับเหมาภายนอก ประจำคลัง IRM อนุมัติโดยหัวหน้างาน"
                    className="w-full px-3 py-2 bg-white border-2 border-slate-300 rounded-md text-xs text-slate-900 font-medium focus:outline-none focus:border-emerald-600"
                  />
                </div>

                <div className="pt-2 border-t-2 border-slate-200 flex items-center justify-end space-x-2.5">
                  <button
                    type="button"
                    onClick={() => setIsLocalAccountModalOpen(false)}
                    className="px-4 py-2 rounded-md bg-white border-2 border-slate-300 hover:bg-slate-100 text-slate-800 text-xs font-bold cursor-pointer"
                  >
                    ยกเลิก
                  </button>
                  <button
                    type="submit"
                    disabled={localAccountLoading}
                    className="flex items-center space-x-1.5 px-5 py-2 rounded-md bg-emerald-600 hover:bg-emerald-700 text-white text-xs font-bold shadow-sm disabled:opacity-50 cursor-pointer"
                  >
                    {localAccountLoading ? (
                      <>
                        <Loader2 className="w-4 h-4 animate-spin" />
                        <span>กำลังบันทึก...</span>
                      </>
                    ) : (
                      <>
                        <Key className="w-4 h-4" />
                        <span>ยืนยันสร้างรหัสผ่าน Portal</span>
                      </>
                    )}
                  </button>
                </div>
              </form>
            )}
          </div>
        </div>
      )}
    </div>
  );
}

export default function DirectoryPage() {
  return (
    <Suspense
      fallback={
        <div className="py-16 text-center text-slate-500 text-sm font-semibold">
          กำลังโหลดทะเบียนผู้ใช้...
        </div>
      }
    >
      <DirectoryPageContent />
    </Suspense>
  );
}

