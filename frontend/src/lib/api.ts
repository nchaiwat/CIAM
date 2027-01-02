export const API_BASE_URL = process.env.NEXT_PUBLIC_API_URL || (typeof window !== "undefined" ? "/api/v1" : "http://127.0.0.1:8001/api/v1");

export interface KpiMetrics {
  total_identities: number;
  active_accounts: number;
  deprovisioned_accounts: number;
  connected_systems_online: number;
  connected_systems_total: number;
  ghost_accounts_count: number;
}

export interface DiscrepancyItem {
  identity_id: number;
  username: string;
  full_name: string;
  department: string | null;
  app_code: string;
  app_name: string;
  ad_status: string;
  app_status: string;
  reason: string;
  ghost_type?: "AD_GHOST" | "HR_GHOST" | string;
}

export interface ActivityItem {
  id: number;
  actor_username: string;
  action_type: string;
  target_username: string;
  affected_app_code: string | null;
  execution_mode: string;
  status: string;
  created_at: string;
}

export interface SpokeFrameworkItem {
  id: number;
  app_code: string;
  app_name: string;
  connector_type: string;
  health_status: string;
  sso_enabled: boolean;
  spoke_sso_status?: string | null;
  reported_version?: string | null;
  framework_status: "LATEST" | "OUTDATED" | "UNKNOWN" | string;
  is_latest: boolean;
}

export interface FrameworkComplianceSummary {
  latest_version: string;
  total_sso_spokes: number;
  compliant_count: number;
  outdated_count: number;
  unknown_count: number;
  compliance_rate: number;
  spokes: SpokeFrameworkItem[];
}

export interface DashboardSummary {
  kpi: KpiMetrics;
  discrepancies: DiscrepancyItem[];
  recent_activities: ActivityItem[];
  framework_compliance?: FrameworkComplianceSummary | null;
}

export type AccountChangeRange =
  | "since_yesterday"
  | "last_24h"
  | "today"
  | "yesterday_only"
  | "last_7d";

export type AccountChangeCategory =
  | "ALL"
  | "CREATED"
  | "DISABLED"
  | "ENABLED"
  | "GOVERNANCE"
  | "FILE_SHARE";

export interface AccountChangeWindow {
  range_key: AccountChangeRange | string;
  label_th: string;
  from_bkk: string;
  to_bkk: string;
  start_iso: string;
  end_iso: string;
  today_date_str: string;
  yesterday_date_str: string;
}

export interface AccountChangeSummaryStats {
  total_changes: number;
  affected_accounts_count: number;
  created_count: number;
  disabled_count: number;
  enabled_count: number;
  governance_count: number;
  file_share_count: number;
  file_share_granted_count: number;
  file_share_revoked_count: number;
  file_share_changed_count: number;
  failed_count: number;
}

export interface AccountChangeActionRequired {
  ghost_accounts_count: number;
  ad_ghost_count: number;
  hr_ghost_count: number;
  failed_changes_count: number;
  humansoft_enabled: boolean;
  humansoft_pending_disable_count: number;
  humansoft_new_hire_count: number;
  file_share_stale_risk_count: number;
}

export interface AccountChangeSystemBreakdown {
  system_code: string;
  system_name: string;
  total: number;
  added: number;
  removed: number;
  changed: number;
}

export interface AccountChangeEventItem {
  event_key: string;
  source_table: "AUDIT" | "FILE_SHARE" | string;
  id: number;
  event_id?: number | null;
  category: Exclude<AccountChangeCategory, "ALL"> | string;
  category_label: string;
  change_type: string;
  target_username: string;
  identity_id?: number | null;
  full_name?: string | null;
  full_name_th?: string | null;
  department?: string | null;
  employee_id?: string | null;
  is_active_in_ad?: boolean | null;
  hr_status?: string | null;
  resignation_date?: string | null;
  system_code: string;
  system_name: string;
  folder_path?: string | null;
  root_folder_name?: string | null;
  previous_value?: string | null;
  new_value?: string | null;
  via_groups: string[];
  actor: string;
  actor_source: "ADMIN" | "AUTO_SYNC" | "HR_AUTO" | "FILE_SHARE_AGENT" | string;
  actor_source_label: string;
  ip_address?: string | null;
  status: string;
  reason: string;
  timestamp: string;
  timestamp_bkk: string;
  time_only_bkk: string;
  day_group: "TODAY" | "YESTERDAY" | "EARLIER" | string;
}

export interface AccountChangeGroupItem {
  username: string;
  identity_id?: number | null;
  full_name?: string | null;
  full_name_th?: string | null;
  department?: string | null;
  employee_id?: string | null;
  is_active_in_ad?: boolean | null;
  hr_status?: string | null;
  resignation_date?: string | null;
  categories: string[];
  affected_systems: string[];
  affected_folders: string[];
  total_events: number;
  created_count: number;
  disabled_count: number;
  enabled_count: number;
  governance_count: number;
  file_share_count: number;
  failed_count: number;
  latest_at: string;
  latest_at_bkk: string;
  latest_day_group: "TODAY" | "YESTERDAY" | "EARLIER" | string;
  headline_th: string;
  events: AccountChangeEventItem[];
}

export interface AccountChangeReportResponse {
  window: AccountChangeWindow;
  summary: AccountChangeSummaryStats;
  action_required: AccountChangeActionRequired;
  by_system: AccountChangeSystemBreakdown[];
  grouped_by_account: AccountChangeGroupItem[];
  timeline: AccountChangeEventItem[];
  filtered_total: number;
  text_summary: string;
}

export interface AccountChangeReportQuery {
  range?: AccountChangeRange;
  category?: AccountChangeCategory;
  app_code?: string;
  source?: string;
  q?: string;
  include_file_share?: boolean;
}

export interface AppAccountSummary {
  mapping_id?: number;
  application_id: number;
  app_code: string;
  app_name: string;
  connector_type: string;
  app_username: string;
  app_group_name: string | null;
  is_active_in_app: boolean;
  last_sync_status: string;
  last_app_login_at: string | null;
  created_at?: string | null;
  days_since_last_login?: number | null;
  sso_enabled?: boolean;
  is_approved_exception?: boolean;
  exception_type?: string | null;
  exception_reason?: string | null;
  exception_approved_by?: string | null;
  exception_approved_at?: string | null;
  status_origin?: string | null;
  status_updated_at?: string | null;
  status_reason?: string | null;
  is_status_locked?: boolean;
  spoke_status_updated_at?: string | null;
}

export interface SpokeProvisionTarget {
  application_id: number;
  group_name?: string;
  custom_username?: string;
}

export interface UserCreatePayload {
  employee_id?: string;
  username: string;
  full_name: string;
  email?: string;
  department?: string;
  telephone?: string;
  telegram_id?: string;
  create_in_ad?: boolean;
  password?: string;
  must_change_password?: boolean;
  target_spokes: SpokeProvisionTarget[];
}

export interface SpokeProvisionResult {
  application_id: number;
  app_code: string;
  app_name: string;
  connector_type: string;
  execution_mode: string;
  success: boolean;
  status_code?: number;
  message: string;
  execution_time_ms: number;
}

export interface UserCreateResponse {
  identity_id: number;
  employee_id?: string;
  username: string;
  full_name: string;
  department?: string;
  ad_status: string;
  overall_status: string;
  temporary_password?: string | null;
  must_change_password?: boolean | null;
  spoke_results: SpokeProvisionResult[];
}

export interface AppActivationResult {
  app_code: string;
  app_name: string;
  connector_type: string;
  execution_mode: string;
  status: string;
  message: string;
  http_code?: number;
  execution_time_ms: number;
}

export interface UserActivateResponse {
  identity_id: number;
  username: string;
  full_name: string;
  ad_status: string;
  overall_status: string;
  checklist: AppActivationResult[];
}

export interface LocalPortalAccountResponse {
  status: string;
  message: string;
  username: string;
  full_name: string;
  temporary_password: string;
  role: string;
  is_approved_exception: boolean;
  must_change_password?: boolean;
}

export interface UserListItem {
  id: number;
  employee_id: string | null;
  username: string;
  full_name: string;
  full_name_th?: string | null;
  email: string | null;
  department: string | null;
  telephone: string | null;
  telegram_id?: string | null;
  is_active_in_ad: boolean;
  last_login_ad_at: string | null;
  hr_status?: "ACTIVE" | "RESIGNED_PENDING" | "RESIGNED" | string;
  resignation_date?: string | null;
  hr_blocked_at?: string | null;
  hr_source?: string | null;
  created_at?: string | null;
  last_access_at?: string | null;
  days_since_last_access?: number | null;
  connected_apps: AppAccountSummary[];
  has_discrepancy: boolean;
  is_ad_account?: boolean;
  is_approved_exception?: boolean;
  exception_type?: string | null;
  exception_reason?: string | null;
  exception_approved_by?: string | null;
}

export interface AccountLinkPayload {
  target_identity_id: number;
  reason: string;
}

export interface AccountExceptionPayload {
  exception_type: "NAME_MISMATCH" | "SERVICE_ACCOUNT" | "EXTERNAL_VENDOR" | "LEGACY_EXCEPTION" | "OTHER" | string;
  reason: string;
  expires_at?: string | null;
}

export interface AccountActionResponse {
  status: string;
  message: string;
  details?: Record<string, any>;
}



export interface ConnectedApp {
  id: number;
  app_code: string;
  app_name: string;
  connector_type: "REST_API" | "RPA_WORKER" | "SAP_B1" | "AD_PROXY" | "M365" | string;
  base_url: string | null;
  rpa_adapter_name: string | null;
  is_active: boolean;
  health_status: "ONLINE" | "OFFLINE" | "UNKNOWN";
  latency_ms: number | null;
  last_health_check_at: string | null;
  last_sync_at: string | null;
  total_linked_accounts: number;
  active_accounts_count?: number;
  inactive_accounts_count?: number;
  synced_ad_accounts_count?: number;
  unsynced_ad_accounts_count?: number;
  local_accounts_count?: number;
  client_id?: string | null;
  redirect_uris?: string | null;
  portal_launch_url?: string | null;
  portal_color?: string | null;
  portal_icon?: string | null;
  portal_logo_url?: string | null;
  sso_enabled?: boolean;
  spoke_sso_status?: "ACTIVE" | "DISABLED" | "UNKNOWN" | string;
  spoke_framework_version?: string | null;
  latest_framework_version?: string;
  sap_company_db?: string | null;
  sap_username?: string | null;
  sap_password?: string | null;
  ad_allow_status_patch?: boolean;
  network_policy?: "ANYWHERE" | "VPN_ONLY" | string;
  vpn_restriction_mode?: "HIDE" | "LOCK_WITH_BANNER" | string;
  allowed_network_cidrs?: string | null;
  idle_timeout_minutes?: number;
  created_at: string;
}

export interface SyncSchedule {
  enabled: boolean;
  time: string;
  timezone: string;
  last_run_at: string | null;
  last_status: string | null;
  last_summary: string | null;
  next_run_at: string | null;
}

export interface SyncScheduleUpdate {
  enabled?: boolean;
  time?: string;
}

export interface SyncAppResult {
  app_code: string;
  app_name: string;
  success: boolean;
  accounts_synced: number;
  spoke_framework_version?: string | null;
  latest_framework_version?: string;
  error: string | null;
}

export interface SyncAllResult {
  success: boolean;
  total_apps: number;
  success_count: number;
  fail_count: number;
  summary: string;
  results: SyncAppResult[];
  timestamp: string;
}


export interface AffectedAppInfo {
  application_id: number;
  app_code: string;
  app_name: string;
  connector_type: string;
  app_username: string;
  current_status: string;
  action_to_take: string;
}

export interface OffboardPreview {
  identity_id: number;
  employee_id: string | null;
  username: string;
  full_name: string;
  department: string | null;
  ad_current_status: string;
  affected_applications: AffectedAppInfo[];
  total_apps_affected: number;
}

export interface AppExecutionResult {
  app_code: string;
  app_name: string;
  connector_type: string;
  execution_mode: string;
  status: string;
  message: string;
  http_code: number | null;
  execution_time_ms: number;
}

export interface OffboardExecuteResult {
  certificate_id: string;
  executed_at: string;
  actor_username: string;
  target_username: string;
  target_full_name: string;
  target_employee_id: string | null;
  target_department: string | null;
  reason: string;
  effective_date: string;
  overall_status: string;
  checklist: AppExecutionResult[];
}

export interface RelatedAuditLogItem extends AuditLogItem {
  relation_reasons: string[];
  time_delta_seconds: number;
}

export interface AuditLogRelatedResponse {
  anchor: AuditLogItem;
  window_minutes: number;
  correlation_criteria: string[];
  total_related: number;
  related_events: RelatedAuditLogItem[];
}

export interface AuditLogItem {
  id: number;
  event_id?: number | null;
  event_category?: string | null;
  event_label_th?: string | null;
  event_label_en?: string | null;
  windows_ref?: string | null;
  severity?: "INFO" | "LOW" | "MEDIUM" | "HIGH" | "CRITICAL" | string;
  source_app_code?: string;
  source_app_name?: string;
  external_event_id?: string | null;
  user_agent?: string | null;
  actor_username: string;
  action_type: string;
  target_username: string;
  affected_app_code: string | null;
  previous_status: string | null;
  new_status: string | null;
  execution_mode: string;
  reason: string | null;
  ip_address: string | null;
  status: string;
  details: string | null;
  created_at: string;
  related_events?: RelatedAuditLogItem[];
  related_count?: number;
}

export interface AuditLogSummaryStats {
  total: number;
  critical_high_count: number;
  failed_count: number;
  spoke_events_count: number;
}

export interface AuditLogsResponse {
  items: AuditLogItem[];
  total: number;
  page: number;
  page_size: number;
  summary?: AuditLogSummaryStats | null;
}

export interface AuditEventDef {
  event_id: number;
  code: string;
  category: string;
  category_th: string;
  label_th: string;
  label_en: string;
  default_severity: string;
  windows_ref?: string | null;
}

export interface AuditSourceOption {
  code: string;
  name: string;
  is_ciam: boolean;
}

export interface AuditLogMetaResponse {
  event_catalog: AuditEventDef[];
  categories: { code: string; label_th: string }[];
  severities: string[];
  sources: AuditSourceOption[];
}

export interface AuditLogQueryParams {
  search?: string;
  action_type?: string;
  status?: string;
  source_app?: string;
  event_id?: number;
  category?: string;
  severity?: string;
  date_from?: string;
  date_to?: string;
  include_related?: boolean;
  related_window_minutes?: number;
  related_limit?: number;
  page?: number;
  page_size?: number;
}

export interface SiemTelemetry {
  total_forwarded: number;
  total_failed: number;
  last_forwarded_at: string | null;
  last_error: string | null;
}

export interface SiemConfig {
  enabled: boolean;
  protocol: "SYSLOG_UDP" | "SYSLOG_TCP" | "SYSLOG_TLS" | "HTTP_WEBHOOK" | string;
  payload_format: "CEF" | "RFC5424_JSON" | "JSON" | "SPLUNK_HEC" | string;
  host: string;
  port: number;
  webhook_url: string;
  auth_header_name: string;
  has_auth_token: boolean;
  auth_token_masked: string;
  verify_tls: boolean;
  min_severity: string;
  forward_spoke_logs: boolean;
  include_event_ids: number[];
  timeout_seconds: number;
  facility: number;
  telemetry?: SiemTelemetry;
}

export interface SiemConfigUpdatePayload {
  enabled?: boolean;
  protocol?: string;
  payload_format?: string;
  host?: string;
  port?: number;
  webhook_url?: string;
  auth_header_name?: string;
  auth_token?: string;
  verify_tls?: boolean;
  min_severity?: string;
  forward_spoke_logs?: boolean;
  include_event_ids?: number[];
  timeout_seconds?: number;
  facility?: number;
}

export interface SiemTestResponse {
  success: boolean;
  message: string;
  latency_ms: number;
  protocol: string;
  payload_format: string;
  sample_payload: string;
}

export interface ThreatDetectionConfig {
  enabled: boolean;
  notify_telegram: boolean;
  notify_web_push: boolean;
  include_in_daily_digest: boolean;
  cooldown_minutes: number;
  brute_force_threshold: number;
  brute_force_window_minutes: number;
  password_spray_user_threshold: number;
  password_spray_window_minutes: number;
  enable_brute_force_then_success: boolean;
  enable_critical_event_alerts: boolean;
  enable_sensitive_admin_alerts: boolean;
  enable_resigned_probing_alert: boolean;
  enable_off_hours_admin_login: boolean;
  business_hours_start: number;
  business_hours_end: number;
}

export interface ThreatDetectionSummary {
  window_hours: number;
  total_alerts: number;
  critical_count: number;
  high_count: number;
  medium_count: number;
  failed_logins_24h: number;
  lockouts_bot_24h: number;
  break_glass_24h: number;
  resigned_probing_24h: number;
  sensitive_admin_ops_24h: number;
  spoke_security_events_24h: number;
  top_suspicious_ips: { ip: string; failed_count: number; distinct_users: number; sources: string[] }[];
  top_targeted_users: { username: string; failed_count: number; distinct_ips: number }[];
  detected_patterns: {
    rule_id: string;
    severity: string;
    title_th: string;
    summary_th: string;
    source_app_code: string;
    ip_address: string;
    target_username: string;
    match_count?: number | null;
    timestamp: string;
  }[];
}

export interface ThreatTestAlertResponse {
  success: boolean;
  partial_failed: boolean;
  summary: string;
  recipients_count: number;
  success_deliveries: number;
  deliveries: { chat_id: string; success: boolean; message: string }[];
  errors: string[];
}

// Fetch helper
async function fetchApi<T>(endpoint: string, options?: RequestInit): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;
  try {
    const token = typeof window !== "undefined" ? localStorage.getItem("ciam_token") : null;
    const authHeader: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};

    const res = await fetch(url, {
      ...options,
      headers: {
        "Content-Type": "application/json",
        ...authHeader,
        ...(options?.headers || {}),
      },
      cache: "no-store",
    });
    if (!res.ok) {
      if (res.status === 401 && typeof window !== "undefined") {
        const expiredHeader = (res.headers.get("X-Session-Expired") || "").trim().toLowerCase();
        const reasonParam =
          expiredHeader === "idle_timeout"
            ? "idle_timeout"
            : expiredHeader === "reauth_required" || expiredHeader === "max_age_exceeded"
            ? "idle_timeout"
            : "revoked";
        const currentPath = window.location.pathname;
        if (
          !currentPath.includes("/login") &&
          !currentPath.includes("/portal/callback") &&
          !currentPath.includes("/oauth/authorize") &&
          !currentPath.includes("/oauth/logout")
        ) {
          localStorage.removeItem("ciam_token");
          localStorage.removeItem("ciam_user");
          window.location.href = `/login?expired=1&reason=${reasonParam}&redirect=${encodeURIComponent(currentPath + window.location.search)}`;
          return Promise.reject(new Error("เซสชันการใช้งานของคุณหมดอายุแล้ว กำลังนำทางไปหน้าเข้าสู่ระบบ...")) as any;
        }
      }

      const errBody = await res.text();
      let errorMsg = `API Error [${res.status}]: ${errBody}`;
      try {
        const parsed = JSON.parse(errBody);
        if (parsed.detail) {
          errorMsg = typeof parsed.detail === "string" ? parsed.detail : JSON.stringify(parsed.detail);
        }
      } catch {}
      throw new Error(errorMsg);
    }
    return await res.json();
  } catch (err: any) {
    // Avoid noisy console.error that triggers Next.js dev overlays for normal API operational errors
    throw err;
  }
}

async function fetchMultipart<T>(endpoint: string, formData: FormData): Promise<T> {
  const url = `${API_BASE_URL}${endpoint}`;
  const token = typeof window !== "undefined" ? localStorage.getItem("ciam_token") : null;
  const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
  const res = await fetch(url, {
    method: "POST",
    headers,
    body: formData,
    cache: "no-store",
  });
  if (!res.ok) {
    const errBody = await res.text();
    let errorMsg = `API Error [${res.status}]: ${errBody}`;
    try {
      const parsed = JSON.parse(errBody);
      if (parsed.detail) {
        errorMsg = typeof parsed.detail === "string" ? parsed.detail : JSON.stringify(parsed.detail);
      }
    } catch {}
    throw new Error(errorMsg);
  }
  return await res.json();
}

export const ciamApi = {
  // Dashboard
  getDashboardSummary: () => fetchApi<DashboardSummary>("/dashboard/summary"),
  getAccountChangeReport: (params?: AccountChangeReportQuery) => {
    const query = new URLSearchParams();
    if (params?.range) query.set("range", params.range);
    if (params?.category) query.set("category", params.category);
    if (params?.app_code) query.set("app_code", params.app_code);
    if (params?.source) query.set("source", params.source);
    if (params?.q) query.set("q", params.q);
    if (params?.include_file_share !== undefined) {
      query.set("include_file_share", String(params.include_file_share));
    }
    const qs = query.toString();
    return fetchApi<AccountChangeReportResponse>(`/dashboard/account-changes${qs ? `?${qs}` : ""}`);
  },
  exportAccountChangeReport: (
    format: "xlsx" | "csv",
    params?: AccountChangeReportQuery
  ) => {
    const query = new URLSearchParams({ format });
    if (params?.range) query.set("range", params.range);
    if (params?.category) query.set("category", params.category);
    if (params?.app_code) query.set("app_code", params.app_code);
    if (params?.source) query.set("source", params.source);
    if (params?.q) query.set("q", params.q);
    if (params?.include_file_share !== undefined) {
      query.set("include_file_share", String(params.include_file_share));
    }
    const rangeTag = params?.range || "since_yesterday";
    return fetchAuthenticatedBlob(
      `/dashboard/account-changes/export?${query.toString()}`,
      `ciam_account_changes_${rangeTag}.${format}`
    );
  },

  // Directory
  getUsers: (params?: { search?: string; status?: string; app_code?: string; has_ghost?: boolean }) => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.status) query.set("status", params.status);
    if (params?.app_code) query.set("app_code", params.app_code);
    if (params?.has_ghost !== undefined) query.set("has_ghost", String(params.has_ghost));
    const qs = query.toString();
    return fetchApi<UserListItem[]>(`/directory/users${qs ? `?${qs}` : ""}`);
  },

  getUserDetail: (id: number) => fetchApi<{ user: UserListItem; accounts: AppAccountSummary[] }>(`/directory/users/${id}`),

  createUser: (payload: UserCreatePayload) =>
    fetchApi<UserCreateResponse>("/directory/users", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  activateUser: (userId: number, reason: string) =>
    fetchApi<UserActivateResponse>(`/directory/users/${userId}/activate`, {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  // Account Linking & Approved Exceptions
  linkAccountToIdentity: (mappingId: number, payload: AccountLinkPayload) =>
    fetchApi<AccountActionResponse>(`/directory/accounts/${mappingId}/link-identity`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  mergeIdentityToTarget: (sourceIdentityId: number, targetIdentityId: number, payload: AccountLinkPayload) =>
    fetchApi<AccountActionResponse>(`/directory/users/${sourceIdentityId}/link-to/${targetIdentityId}`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  approveAccountException: (mappingId: number, payload: AccountExceptionPayload) =>
    fetchApi<AccountActionResponse>(`/directory/accounts/${mappingId}/exception`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revokeAccountException: (mappingId: number) =>
    fetchApi<AccountActionResponse>(`/directory/accounts/${mappingId}/exception`, {
      method: "DELETE",
    }),

  updateAccountStatus: (mappingId: number, payload: { is_active: boolean; reason?: string; is_status_locked?: boolean }) =>
    fetchApi<AccountActionResponse>(`/directory/accounts/${mappingId}/status`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  toggleAccountLock: (mappingId: number, payload: { is_status_locked: boolean; reason?: string }) =>
    fetchApi<AccountActionResponse>(`/directory/accounts/${mappingId}/lock`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  approveUserException: (identityId: number, payload: AccountExceptionPayload) =>
    fetchApi<AccountActionResponse>(`/directory/users/${identityId}/exception`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  revokeUserException: (identityId: number) =>
    fetchApi<AccountActionResponse>(`/directory/users/${identityId}/exception`, {
      method: "DELETE",
    }),

  createLocalPortalAccount: (
    identityId: number,
    payload: { password?: string; notes?: string; must_change_password?: boolean }
  ) =>
    fetchApi<LocalPortalAccountResponse>(`/directory/users/${identityId}/local-account`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  assignSpokeApp: (
    identityId: number,
    payload: {
      application_id: number;
      app_username?: string;
      app_group_name?: string;
      reason?: string;
    }
  ) =>
    fetchApi<AccountActionResponse>(`/directory/users/${identityId}/assign-app`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  syncAdDirectory: () =>
    fetchApi<{ success: boolean; message: string; accounts_updated: number; notice?: string }>(
      "/directory/sync-ad",
      { method: "POST" }
    ),

  testUserTelegramDm: (userId: number) =>
    fetchApi<{ success: boolean; message: string; telegram_id?: string }>(`/directory/users/${userId}/test-telegram`, {
      method: "POST",
    }),

  // Offboarding
  previewOffboard: (username: string) =>
    fetchApi<OffboardPreview>("/offboarding/preview", {
      method: "POST",
      body: JSON.stringify({ username }),
    }),

  executeOffboard: (payload: { username: string; effective_date: string; reason: string; notes?: string }) =>
    fetchApi<OffboardExecuteResult>("/offboarding/execute", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // HR Resignation Watchtower (Humansoft Excel / HRM)
  getHrConfig: () => fetchApi<HrConfigOut>("/hr-offboarding/config"),

  updateHrConfig: (payload: HrConfigUpdatePayload) =>
    fetchApi<HrConfigOut>("/hr-offboarding/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  uploadHrResignationPreview: (file: File, columnOverrides?: Record<string, string | null>, sourceType = "HUMANSOFT_EXCEL") => {
    const fd = new FormData();
    fd.append("file", file);
    fd.append("source_type", sourceType);
    if (columnOverrides) {
      fd.append("column_overrides", JSON.stringify(columnOverrides));
    }
    return fetchMultipart<HrBatchDetailOut>("/hr-offboarding/upload-preview", fd);
  },

  commitHrBatch: (batchId: number, payload: HrBatchCommitPayload) =>
    fetchApi<HrBatchCommitResult>(`/hr-offboarding/batches/${batchId}/commit`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  linkHrRecord: (recordId: number, payload: { identity_id: number; enforce_now?: boolean }) =>
    fetchApi<HrRecordOut>(`/hr-offboarding/records/${recordId}/link`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  dismissHrRecord: (recordId: number) =>
    fetchApi<HrRecordOut>(`/hr-offboarding/records/${recordId}/dismiss`, {
      method: "POST",
    }),

  uploadHrMasterSeed: (file: File, columnOverrides?: Record<string, string | null>) => {
    const fd = new FormData();
    fd.append("file", file);
    if (columnOverrides) {
      fd.append("column_overrides", JSON.stringify(columnOverrides));
    }
    return fetchMultipart<HrMasterSeedResult>("/hr-offboarding/master-seed", fd);
  },

  getHrBatches: (limit = 20) => fetchApi<HrBatchSummaryOut[]>(`/hr-offboarding/batches?limit=${limit}`),

  getHrBatchDetail: (batchId: number) => fetchApi<HrBatchDetailOut>(`/hr-offboarding/batches/${batchId}`),

  getHrWatchList: () => fetchApi<HrWatchListItem[]>("/hr-offboarding/watch-list"),

  enforceHrIdentity: (identityId: number) =>
    fetchApi<any>(`/hr-offboarding/identities/${identityId}/enforce`, {
      method: "POST",
    }),

  clearHrBlock: (identityId: number) =>
    fetchApi<{ identity_id: number; username: string; hr_status: string; message: string }>(
      `/hr-offboarding/identities/${identityId}/clear-block`,
      { method: "POST" }
    ),

  // HumanSoft Open API Shadow Read-Only HR Sync (Sprint 91)
  getHumanSoftConfig: () => fetchApi<HumanSoftConfig>("/hr-offboarding/humansoft/config"),

  updateHumanSoftConfig: (payload: HumanSoftConfigUpdatePayload) =>
    fetchApi<HumanSoftConfig>("/hr-offboarding/humansoft/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  testHumanSoftConnection: (payload?: {
    environment?: string;
    api_key?: string;
    company_id?: string;
    identify_user_id?: string;
    keyword?: string;
  }) =>
    fetchApi<HumanSoftTestResult>("/hr-offboarding/humansoft/test-connection", {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }),

  triggerHumanSoftSyncNow: () =>
    fetchApi<HumanSoftSyncRun>("/hr-offboarding/humansoft/sync-now", {
      method: "POST",
    }),

  getHumanSoftOverview: () => fetchApi<HumanSoftOverview>("/hr-offboarding/humansoft/overview"),

  getHumanSoftSnapshots: (params?: {
    anomaly_status?: string;
    sys_del_flag?: string;
    link_status?: string;
    search?: string;
    limit?: number;
  }) => {
    const q = new URLSearchParams();
    if (params?.anomaly_status) q.set("anomaly_status", params.anomaly_status);
    if (params?.sys_del_flag) q.set("sys_del_flag", params.sys_del_flag);
    if (params?.link_status) q.set("link_status", params.link_status);
    if (params?.search) q.set("search", params.search);
    if (params?.limit) q.set("limit", String(params.limit));
    const qs = q.toString();
    return fetchApi<HumanSoftSnapshot[]>(`/hr-offboarding/humansoft/snapshots${qs ? `?${qs}` : ""}`);
  },

  confirmHumanSoftLink: (snapshotId: number, identityId: number) =>
    fetchApi<HumanSoftSnapshot>(`/hr-offboarding/humansoft/snapshots/${snapshotId}/confirm-link`, {
      method: "POST",
      body: JSON.stringify({ identity_id: identityId }),
    }),

  enforceHumanSoftDisable: (snapshotId: number) =>
    fetchApi<any>(`/hr-offboarding/humansoft/snapshots/${snapshotId}/enforce-disable`, {
      method: "POST",
    }),

  dismissHumanSoftSnapshot: (snapshotId: number, reason?: string) =>
    fetchApi<HumanSoftSnapshot>(`/hr-offboarding/humansoft/snapshots/${snapshotId}/dismiss`, {
      method: "POST",
      body: JSON.stringify({ reason: reason || "" }),
    }),

  refreshHumanSoftSnapshotInfo: (snapshotId: number) =>
    fetchApi<HumanSoftSnapshot>(`/hr-offboarding/humansoft/snapshots/${snapshotId}/refresh-info`, {
      method: "POST",
    }),

  // Applications
  getApplications: () => fetchApi<ConnectedApp[]>("/applications"),

  registerApplication: (payload: {
    app_code: string;
    app_name: string;
    connector_type: "REST_API" | "SSO_ONLY" | "RPA_WORKER" | "SAP_B1" | string;
    base_url?: string;
    api_key?: string;
    rpa_adapter_name?: string;
    sap_company_db?: string;
    sap_username?: string;
    sap_password?: string;
    network_policy?: string;
    vpn_restriction_mode?: string;
    allowed_network_cidrs?: string;
    portal_launch_url?: string;
    portal_color?: string;
    portal_icon?: string;
    portal_logo_url?: string;
  }) =>
    fetchApi<ConnectedApp>("/applications", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getApplicationCredentials: (id: number) =>
    fetchApi<{
      id: number;
      app_code: string;
      app_name: string;
      connector_type: string;
      base_url: string | null;
      api_key: string | null;
      header_name: string;
      client_id?: string | null;
      client_secret?: string | null;
      redirect_uris?: string | null;
      portal_launch_url?: string | null;
      portal_color?: string | null;
      portal_icon?: string | null;
      portal_logo_url?: string | null;
      sso_enabled?: boolean;
      sap_company_db?: string | null;
      sap_username?: string | null;
      sap_password?: string | null;
      network_policy?: string | null;
      vpn_restriction_mode?: string | null;
      allowed_network_cidrs?: string | null;
      idle_timeout_minutes?: number | null;
    }>(`/applications/${id}/credentials`),

  updateApplication: (
    id: number,
    payload: {
      app_name?: string;
      connector_type?: string;
      base_url?: string;
      api_key?: string;
      rpa_adapter_name?: string;
      is_active?: boolean;
      client_id?: string;
      client_secret?: string;
      redirect_uris?: string;
      portal_launch_url?: string;
      portal_color?: string;
      portal_icon?: string;
      portal_logo_url?: string;
      sso_enabled?: boolean;
      sap_company_db?: string;
      sap_username?: string;
      sap_password?: string;
      ad_allow_status_patch?: boolean;
      network_policy?: string;
      vpn_restriction_mode?: string;
      allowed_network_cidrs?: string;
      idle_timeout_minutes?: number;
    }
  ) =>
    fetchApi<ConnectedApp>(`/applications/${id}`, {
      method: "PATCH",
      body: JSON.stringify(payload),
    }),

  pingApplication: (id: number) =>
    fetchApi<{ app_code: string; status: string; latency_ms: number; message: string; spoke_framework_version?: string | null; latest_framework_version?: string }>(`/applications/${id}/ping`, {
      method: "POST",
    }),

  getApplicationInventory: (id: number) =>
    fetchApi<{
      application_name: string;
      total_accounts: number;
      active_accounts?: number;
      accounts: any[];
      notice?: string;
      is_agent_mode?: boolean;
      mode?: string;
      last_sync_at?: string;
    }>(`/applications/${id}/inventory`),

  syncApplicationInventory: (id: number) =>
    fetchApi<{ success: boolean; app_code: string; total_accounts_fetched: number; synced_count: number; spoke_framework_version?: string | null; synced_at: string }>(
      `/applications/${id}/sync`,
      { method: "POST" }
    ),

  syncAllApplications: () =>
    fetchApi<SyncAllResult>("/applications/sync-all", {
      method: "POST",
    }),

  getSyncSchedule: () =>
    fetchApi<SyncSchedule>("/applications/sync-schedule"),

  updateSyncSchedule: (payload: SyncScheduleUpdate) =>
    fetchApi<SyncSchedule>("/applications/sync-schedule", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),


  deleteApplication: (id: number) =>
    fetchApi<{ success: boolean; message: string; deleted_app_code: string; removed_mappings: number }>(
      `/applications/${id}`,
      { method: "DELETE" }
    ),

  // Audit Logs (v2.20.0 Event ID, Source Filtering, Multi-Format Export & External SIEM Forwarding)
  getAuditLogMeta: () => fetchApi<AuditLogMetaResponse>("/audit-logs/meta"),

  getAuditLogs: (params?: AuditLogQueryParams) => {
    const query = new URLSearchParams();
    if (params?.search) query.set("search", params.search);
    if (params?.action_type) query.set("action_type", params.action_type);
    if (params?.status) query.set("status", params.status);
    if (params?.source_app) query.set("source_app", params.source_app);
    if (params?.event_id !== undefined) query.set("event_id", String(params.event_id));
    if (params?.category) query.set("category", params.category);
    if (params?.severity) query.set("severity", params.severity);
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    if (params?.include_related) query.set("include_related", "true");
    if (params?.related_window_minutes !== undefined) {
      query.set("related_window_minutes", String(params.related_window_minutes));
    }
    if (params?.related_limit !== undefined) {
      query.set("related_limit", String(params.related_limit));
    }
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    const qs = query.toString();
    return fetchApi<AuditLogsResponse>(`/audit-logs${qs ? `?${qs}` : ""}`);
  },

  getRelatedAuditLogs: (logId: number, windowMinutes = 30, limit = 20) =>
    fetchApi<AuditLogRelatedResponse>(
      `/audit-logs/${logId}/related?window_minutes=${windowMinutes}&limit=${limit}`
    ),

  exportAuditLogs: (format: "csv" | "json" | "cef", params?: AuditLogQueryParams) => {
    const query = new URLSearchParams();
    query.set("format", format);
    if (params?.search) query.set("search", params.search);
    if (params?.action_type) query.set("action_type", params.action_type);
    if (params?.status) query.set("status", params.status);
    if (params?.source_app) query.set("source_app", params.source_app);
    if (params?.event_id !== undefined) query.set("event_id", String(params.event_id));
    if (params?.category) query.set("category", params.category);
    if (params?.severity) query.set("severity", params.severity);
    if (params?.date_from) query.set("date_from", params.date_from);
    if (params?.date_to) query.set("date_to", params.date_to);
    return fetchAuthenticatedBlob(`/audit-logs/export?${query.toString()}`, `ciam_audit_logs.${format}`);
  },

  getExportCsvUrl: () => `${API_BASE_URL}/audit-logs/export-csv`,

  getSiemConfig: () => fetchApi<SiemConfig>("/audit-logs/siem-config"),

  updateSiemConfig: (payload: SiemConfigUpdatePayload) =>
    fetchApi<SiemConfig>("/audit-logs/siem-config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  testSiemForwarding: (payload?: SiemConfigUpdatePayload) =>
    fetchApi<SiemTestResponse>("/audit-logs/siem-config/test", {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }),

  getThreatConfig: () => fetchApi<ThreatDetectionConfig>("/audit-logs/threat-config"),

  updateThreatConfig: (payload: Partial<ThreatDetectionConfig>) =>
    fetchApi<ThreatDetectionConfig>("/audit-logs/threat-config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getThreatSummary: (hours = 24) =>
    fetchApi<ThreatDetectionSummary>(`/audit-logs/threat-summary?hours=${hours}`),

  testThreatAlert: () =>
    fetchApi<ThreatTestAlertResponse>("/audit-logs/threat-config/test-alert", {
      method: "POST",
    }),

  // Portal & SSO
  getPortalApps: () => fetchApi<PortalAppItem[]>("/oauth/portal/apps"),

  launchPortalApp: (clientId: string, state?: string, targetRedirectUri?: string, clientVpnVerified?: boolean) =>
    fetchApi<PortalLaunchResponse>("/oauth/portal/launch", {
      method: "POST",
      body: JSON.stringify({
        client_id: clientId,
        state,
        target_redirect_uri: targetRedirectUri,
        client_vpn_verified: clientVpnVerified,
      }),
    }),

  exchangePortalCode: (code: string, redirectUri: string) =>
    fetchApi<PortalExchangeResponse>("/oauth/portal/exchange", {
      method: "POST",
      body: JSON.stringify({ code, redirect_uri: redirectUri }),
    }),

  getAuthorizeMeta: (params: Record<string, string>) => {
    const qs = new URLSearchParams({ ...params, format: "json" }).toString();
    return fetchApi<AuthorizeMeta>(`/oauth/authorize?${qs}`);
  },

  submitAuthorizeLogin: (payload: PortalLoginPayload) =>
    fetchApi<PortalLoginResponse>("/oauth/authorize", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  submitSeamlessAuthorize: (payload: {
    client_id: string;
    redirect_uri: string;
    scope?: string;
    state?: string;
    code_challenge?: string;
    code_challenge_method?: string;
    nonce?: string;
    prompt?: string;
    max_age?: number;
    reason?: string;
  }) =>
    fetchApi<PortalLoginResponse>("/oauth/authorize/seamless", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  logoutSession: (reason: string = "manual") =>
    fetchApi<{ status: string; reason: string; revoked_username?: string | null }>("/auth/logout", {
      method: "POST",
      body: JSON.stringify({ reason }),
    }),

  getLoginChallenge: () => fetchApi<LoginChallengeResponse>("/auth/login-challenge"),

  loginAdmin: (payload: LoginPayload) =>
    fetchApi<AdminTokenResponse>("/auth/login", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getAdminMe: () => fetchApi<AdminUserOut>("/auth/me"),

  getAdminUsers: () => fetchApi<AdminUserOut[]>("/auth/admins"),

  updateUserRole: (username: string, role: string) =>
    fetchApi<AdminUserOut>(`/auth/admins/${encodeURIComponent(username)}/role`, {
      method: "PATCH",
      body: JSON.stringify({ role }),
    }),

  updateAdminProfile: (payload: {
    full_name?: string;
    email?: string;
    telegram_id?: string;
    new_password?: string;
  }) =>
    fetchApi<AdminUserOut>("/auth/profile", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  getHealthMonitorStatus: () =>
    fetchApi<{
      config: HealthMonitorConfig;
      live_health: LiveHealthSnapshot;
      ad_monitor: AdMonitorState;
      sap_monitor?: SapMonitorState;
    }>("/dashboard/health-monitor"),

  updateHealthMonitor: (payload: Partial<HealthMonitorConfig> & { sap_check_interval_seconds?: number; sap_monitor_enabled?: boolean }) =>
    fetchApi<{
      status: string;
      message: string;
      config: HealthMonitorConfig;
      ad_monitor?: AdMonitorState;
      sap_monitor?: SapMonitorState;
    }>("/dashboard/health-monitor", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  triggerTestHealthAlert: (payload?: { bot_token?: string; chat_id?: string }) =>
    fetchApi<{
      success: boolean;
      partial_failed?: boolean;
      summary: string;
      health: LiveHealthSnapshot;
      recipients_count: number;
      success_deliveries: number;
      errors: string[];
      timestamp: string;
      error?: string;
    }>("/dashboard/health-monitor/test-alert", {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }),

  discoverTelegramChats: (payload?: { bot_token?: string }) =>
    fetchApi<TelegramDiscoverChatsResponse>("/dashboard/health-monitor/discover-chats", {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }),

  triggerTestAdAlert: (payload?: { alert_type?: string; bot_token?: string; chat_id?: string }) =>
    fetchApi<{
      success: boolean;
      message: string;
      recipients_delivered: number;
      alert_type: string;
    }>("/dashboard/health-monitor/test-ad-alert", {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }),

  checkAdNow: () =>
    fetchApi<{
      status: string;
      is_online: boolean;
      alert_sent: boolean;
      alert_type: string | null;
      state: AdMonitorState;
    }>("/dashboard/health-monitor/check-ad-now", {
      method: "POST",
    }),

  updateAdInterval: (check_interval_seconds: number) =>
    fetchApi<{
      status: string;
      message: string;
      ad_monitor: AdMonitorState;
    }>("/dashboard/health-monitor/ad-interval", {
      method: "PUT",
      body: JSON.stringify({ check_interval_seconds }),
    }),

  triggerTestSapAlert: (payload?: { alert_type?: string; bot_token?: string; chat_id?: string }) =>
    fetchApi<{
      success: boolean;
      message: string;
      recipients_delivered: number;
      alert_type: string;
    }>("/dashboard/health-monitor/test-sap-alert", {
      method: "POST",
      body: JSON.stringify(payload || {}),
    }),

  checkSapNow: () =>
    fetchApi<{
      status: string;
      is_online: boolean;
      alert_sent: boolean;
      alert_type: string | null;
      state: SapMonitorState;
    }>("/dashboard/health-monitor/check-sap-now", {
      method: "POST",
    }),

  updateSapInterval: (check_interval_seconds: number, enabled?: boolean) =>
    fetchApi<{
      status: string;
      message: string;
      sap_monitor: SapMonitorState;
    }>("/dashboard/health-monitor/sap-interval", {
      method: "PUT",
      body: JSON.stringify({ check_interval_seconds, enabled }),
    }),

  // AI Copilot & Intelligence Engine
  getAICopilotSettings: () => fetchApi<AICopilotSettings>("/ai/settings"),
  updateAICopilotSettings: (payload: AICopilotSettingsUpdate) =>
    fetchApi<AICopilotSettings>("/ai/settings", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  testAICopilotConnection: (payload: AITestRequest) =>
    fetchApi<AITestResponse>("/ai/test", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  sendAIChat: (payload: AIChatRequest) =>
    fetchApi<AIChatResponse>("/ai/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // Daily Security & Identity Email Digest
  getDailyDigestStatus: () => fetchApi<DailyDigestStatusResponse>("/dashboard/daily-digest"),
  updateDailyDigestConfig: (payload: Partial<DailyDigestConfig>) =>
    fetchApi<{
      status: string;
      message: string;
      config: DailyDigestConfig;
    }>("/dashboard/daily-digest", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  triggerTestDailyDigest: (customRecipients?: string[]) =>
    fetchApi<DailyDigestTestResult>("/dashboard/daily-digest/test-send", {
      method: "POST",
      body: JSON.stringify({ custom_recipients: customRecipients }),
    }),
  getDailyDigestPreviewHtmlUrl: () => `${API_BASE_URL}/dashboard/daily-digest/preview-html`,

  // User Portal Preferences (Drag-and-drop Card Order & Light/Dark Theme)
  updatePortalPreferences: (payload: { app_order?: string[]; theme?: "light" | "dark" }) =>
    fetchApi<AdminUserOut>("/auth/portal-preferences", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  // Redundant AD Gateway Cluster Settings
  getAdClusterConfig: () => fetchApi<AdGatewayClusterConfig>("/applications/ad-cluster/config"),
  updateAdClusterConfig: (payload: Partial<AdGatewayClusterConfig>) =>
    fetchApi<{ status: string; message: string; config: AdGatewayClusterConfig }>("/applications/ad-cluster/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  pingAdCluster: (servers?: AdGatewayServer[]) =>
    fetchApi<{ results: AdGatewayPingResult[]; online_count: number; total_count: number }>("/applications/ad-cluster/ping", {
      method: "POST",
      body: JSON.stringify(servers ? { servers } : {}),
    }),

  // PWA Web Push & In-App Notification Inbox
  getVapidPublicKey: () =>
    fetchApi<{ enabled: boolean; public_key: string }>("/notifications/vapid-public-key"),
  registerPushSubscription: (payload: {
    endpoint: string;
    keys: { p256dh: string; auth: string };
    device_label?: string;
    user_agent?: string;
  }) =>
    fetchApi<{ status: string; id: number; device_label: string; endpoint: string; is_active: boolean }>(
      "/notifications/subscriptions",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
  deletePushSubscription: (endpoint: string) =>
    fetchApi<{ status: string; deactivated: boolean }>(
      `/notifications/subscriptions?endpoint=${encodeURIComponent(endpoint)}`,
      { method: "DELETE" }
    ),
  getMyPushSubscriptions: () =>
    fetchApi<WebPushSubscriptionItem[]>("/notifications/subscriptions/me"),
  sendTestSelfPush: () =>
    fetchApi<{ success: boolean; sent_count: number; total_devices: number; message: string; errors?: string[] }>(
      "/notifications/test-self",
      { method: "POST" }
    ),
  getNotificationInbox: (limit = 30) =>
    fetchApi<NotificationInboxResponse>(`/notifications/inbox?limit=${limit}`),
  markNotificationRead: (id: number) =>
    fetchApi<{ status: string; id: number; is_read: boolean }>(`/notifications/inbox/${id}/read`, {
      method: "POST",
    }),
  markAllNotificationsRead: () =>
    fetchApi<{ status: string; updated_count: number }>("/notifications/inbox/read-all", {
      method: "POST",
    }),
  getWebPushConfig: () => fetchApi<WebPushConfig>("/notifications/config"),
  updateWebPushConfig: (payload: Partial<WebPushConfig>) =>
    fetchApi<{ status: string; message: string; config: WebPushConfig }>("/notifications/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),
  broadcastWebPush: (payload: WebPushBroadcastRequest) =>
    fetchApi<{ status: string; sent_count: number; total_devices: number; target: string; message: string }>(
      "/notifications/broadcast",
      {
        method: "POST",
        body: JSON.stringify(payload),
      }
    ),
  getSystemBlueprint: () => fetchApi<SystemBlueprintResponse>("/system/blueprint"),
  downloadSystemBlueprint: () =>
    fetchAuthenticatedBlob("/system/blueprint/export", "CIAM_SYSTEM_BLUEPRINT.md"),
  getStarterKitManifest: () =>
    fetchApi<StarterKitManifestResponse>("/system/blueprint/starter-kit"),
  downloadStarterKitZip: () =>
    fetchAuthenticatedBlob(
      "/system/blueprint/starter-kit/download",
      "WindowAsia_Enterprise_Dev_Starter_Kit.zip"
    ),

  // WebAuthn / Passkeys (Face ID / Touch ID / Android Biometrics / Windows Hello)
  getPasskeyRegisterOptions: () =>
    fetchApi<Record<string, any>>("/auth/webauthn/register/options", { method: "POST" }),
  verifyPasskeyRegister: (payload: Record<string, any>) =>
    fetchApi<PasskeyCredentialItem>("/auth/webauthn/register/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  listMyPasskeys: () => fetchApi<PasskeyCredentialItem[]>("/auth/webauthn/credentials"),
  renameMyPasskey: (id: number, device_label: string) =>
    fetchApi<PasskeyCredentialItem>(`/auth/webauthn/credentials/${id}`, {
      method: "PATCH",
      body: JSON.stringify({ device_label }),
    }),
  deleteMyPasskey: (id: number) =>
    fetchApi<{ status: string; id: number }>(`/auth/webauthn/credentials/${id}`, {
      method: "DELETE",
    }),
  getPasskeyLoginOptions: (username?: string) =>
    fetchApi<Record<string, any>>("/auth/webauthn/login/options", {
      method: "POST",
      body: JSON.stringify(username ? { username } : {}),
    }),
  verifyPasskeyLogin: (payload: Record<string, any>) =>
    fetchApi<AdminTokenResponse>("/auth/webauthn/login/verify", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitOidcAuthorizePasskey: (payload: {
    client_id: string;
    redirect_uri: string;
    scope?: string;
    state?: string;
    nonce?: string;
    code_challenge?: string;
    code_challenge_method?: string;
    assertion: Record<string, any>;
  }) =>
    fetchApi<{
      status: string;
      code: string;
      state?: string;
      redirect_to: string;
      access_token: string;
      token_type: string;
      user: { username: string; full_name: string; department?: string; role?: string };
    }>("/oauth/authorize/passkey", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  // File Share Access Governance (Read-Only Monitor for \\wa-files)
  getFileShareSummary: () =>
    fetchApi<FileShareSummary>("/file-shares/summary"),

  getFileShareFolders: (search?: string) => {
    const qs = search ? `?search=${encodeURIComponent(search)}` : "";
    return fetchApi<FileShareFolderNode[]>(`/file-shares/folders${qs}`);
  },

  getFileSharePermissions: (params?: FileSharePermissionQuery) => {
    const query = new URLSearchParams();
    if (params?.root_folder_name) query.set("root_folder_name", params.root_folder_name);
    if (params?.folder_path) query.set("folder_path", params.folder_path);
    if (params?.include_subfolders !== undefined) {
      query.set("include_subfolders", String(params.include_subfolders));
    }
    if (params?.username) query.set("username", params.username);
    if (params?.access_level) query.set("access_level", params.access_level);
    if (params?.access_source) query.set("access_source", params.access_source);
    if (params?.risk_flag) query.set("risk_flag", params.risk_flag);
    if (params?.risk_only) query.set("risk_only", "true");
    if (params?.search) query.set("search", params.search);
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    const qs = query.toString();
    return fetchApi<FileSharePermissionListResponse>(`/file-shares/permissions${qs ? `?${qs}` : ""}`);
  },

  getFileShareUserAccess: (username: string) =>
    fetchApi<FileSharePermissionItem[]>(`/file-shares/users/${encodeURIComponent(username)}`),

  getFileShareChanges: (params?: {
    days?: number;
    change_type?: string;
    root_folder_name?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }) => {
    const query = new URLSearchParams();
    if (params?.days !== undefined) query.set("days", String(params.days));
    if (params?.change_type) query.set("change_type", params.change_type);
    if (params?.root_folder_name) query.set("root_folder_name", params.root_folder_name);
    if (params?.search) query.set("search", params.search);
    if (params?.page) query.set("page", String(params.page));
    if (params?.page_size) query.set("page_size", String(params.page_size));
    const qs = query.toString();
    return fetchApi<FileShareChangeListResponse>(`/file-shares/changes${qs ? `?${qs}` : ""}`);
  },

  getFileShareRuns: (limit = 30) =>
    fetchApi<FileShareSyncRunItem[]>(`/file-shares/runs?limit=${limit}`),

  getFileShareConfig: () =>
    fetchApi<FileShareConfig>("/file-shares/config"),

  updateFileShareConfig: (payload: FileShareConfigUpdate) =>
    fetchApi<FileShareConfig>("/file-shares/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  rotateFileShareApiKey: () =>
    fetchApi<FileShareKeyRotateResponse>("/file-shares/config/rotate-key", {
      method: "POST",
    }),

  exportFileShareReport: (
    format: "xlsx" | "csv",
    params?: Omit<FileSharePermissionQuery, "page" | "page_size"> & { days?: number }
  ) => {
    const query = new URLSearchParams();
    query.set("format", format);
    if (params?.root_folder_name) query.set("root_folder_name", params.root_folder_name);
    if (params?.folder_path) query.set("folder_path", params.folder_path);
    if (params?.include_subfolders !== undefined) {
      query.set("include_subfolders", String(params.include_subfolders));
    }
    if (params?.username) query.set("username", params.username);
    if (params?.access_level) query.set("access_level", params.access_level);
    if (params?.access_source) query.set("access_source", params.access_source);
    if (params?.risk_flag) query.set("risk_flag", params.risk_flag);
    if (params?.risk_only) query.set("risk_only", "true");
    if (params?.search) query.set("search", params.search);
    if (params?.days !== undefined) query.set("days", String(params.days));
    const scopeTag = params?.username || params?.root_folder_name || "all_folders";
    return fetchAuthenticatedBlob(
      `/file-shares/export?${query.toString()}`,
      `wa_files_permissions_${scopeTag}.${format}`
    );
  },

  downloadFileShareAgentScript: () =>
    fetchAuthenticatedBlob("/file-shares/agent/script", "Invoke-CiamFileShareSync.ps1"),

  // Automated Encrypted Database Backup & On-Premise Pull (Admin-Only)
  getBackupOverview: (limit = 50) =>
    fetchApi<BackupOverviewResponse>(`/backups/overview?limit=${limit}`),

  updateBackupConfig: (payload: BackupConfigUpdate) =>
    fetchApi<BackupConfig>("/backups/config", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  runBackupNow: () =>
    fetchApi<BackupRunItem>("/backups/run-now", {
      method: "POST",
    }),

  downloadBackupFile: (backupId: number, fallbackFilename: string) =>
    fetchAuthenticatedBlob(`/backups/${backupId}/download`, fallbackFilename),

  deleteBackupRun: (backupId: number) =>
    fetchApi<BackupRunItem>(`/backups/${backupId}`, {
      method: "DELETE",
    }),

  rotateBackupPullKey: () =>
    fetchApi<BackupKeyRotateResponse>("/backups/config/rotate-key", {
      method: "POST",
    }),

  rotateBackupPassphrase: () =>
    fetchApi<BackupPassphraseRotateResponse>("/backups/config/rotate-passphrase", {
      method: "POST",
    }),

  downloadBackupScript: (scriptType: "windows" | "linux" | "decrypt") => {
    const names = {
      windows: "Invoke-CiamBackupPull.ps1",
      linux: "pull-ciam-backup.sh",
      decrypt: "decrypt_ciam_backup.py",
    };
    return fetchAuthenticatedBlob(`/backups/scripts/${scriptType}`, names[scriptType]);
  },
};

export interface PasskeyCredentialItem {
  id: number;
  credential_id: string;
  device_label: string;
  backup_eligible: boolean;
  backup_state: boolean;
  created_at: string | null;
  last_used_at: string | null;
}

async function fetchAuthenticatedBlob(
  endpoint: string,
  defaultFilename: string
): Promise<{ blob: Blob; filename: string }> {
  const token = typeof window !== "undefined" ? localStorage.getItem("ciam_token") : null;
  const headers: Record<string, string> = token ? { Authorization: `Bearer ${token}` } : {};
  const res = await fetch(`${API_BASE_URL}${endpoint}`, {
    method: "GET",
    headers,
    cache: "no-store",
  });
  if (!res.ok) {
    const errText = await res.text().catch(() => "");
    throw new Error(errText || `Download failed (${res.status})`);
  }
  const disp = res.headers.get("Content-Disposition") || "";
  const match = disp.match(/filename="?([^"]+)"?/i);
  const filename = match?.[1] || defaultFilename;
  const blob = await res.blob();
  return { blob, filename };
}

export const api = ciamApi;


export interface PortalAppItem {
  id: number;
  app_code: string;
  app_name: string;
  category: string;
  description?: string;
  connector_type: string;
  base_url?: string;
  client_id?: string;
  sso_enabled: boolean;
  spoke_sso_status?: string;
  health_status: string;
  latency_ms?: number;
  launch_url?: string;
  portal_launch_url?: string | null;
  portal_color?: string | null;
  portal_icon?: string | null;
  portal_logo_url?: string | null;
  redirect_uris?: string;
  network_policy?: string;
  is_vpn_locked?: boolean;
  vpn_lock_message?: string | null;
  detected_client_ip?: string | null;
}

export interface PortalLaunchResponse {
  status: string;
  app_code: string;
  app_name: string;
  launch_url: string;
  code?: string | null;
  expires_in: number;
}

export interface PortalExchangeResponse {
  status: string;
  app_code: string;
  app_name: string;
  access_token: string;
  id_token: string;
  token_type: string;
  expires_in: number;
  user_info: {
    sub?: string;
    username?: string;
    full_name?: string;
    email?: string;
    employee_id?: string;
    department?: string;
    roles?: Record<string, string>;
    [key: string]: any;
  };
}

export interface AuthorizeMeta {
  client_id: string;
  app_name: string;
  redirect_uri: string;
  scope: string;
  state?: string;
  nonce?: string;
  code_challenge?: string;
  code_challenge_method?: string;
  prompt?: string | null;
  max_age?: number | null;
  reason?: string | null;
  status: string;
}

export interface PortalLoginPayload {
  username: string;
  password: string;
  client_id: string;
  redirect_uri: string;
  scope?: string;
  state?: string;
  nonce?: string;
  code_challenge?: string;
  code_challenge_method?: string;
}

export interface PortalLoginResponse {
  status: string;
  code: string;
  state?: string;
  redirect_to: string;
  access_token?: string;
  token_type?: string;
  user: {
    username: string;
    full_name: string;
    department?: string;
  };
}

export interface LoginChallengeResponse {
  challenge_token: string;
  server_ts_ms: number;
  min_elapsed_ms: number;
  ttl_seconds: number;
}

export interface LoginPayload {
  username: string;
  password: string;
  corporate_fax?: string;
  security_honey?: string;
  form_render_ts?: number;
  login_challenge?: string;
  client_elapsed_ms?: number;
}

export interface AdminUserOut {
  id: number;
  username: string;
  full_name: string;
  email: string | null;
  role: string;
  is_active: boolean;
  department?: string | null;
  employee_id?: string | null;
  telegram_id?: string | null;
  is_ad_user?: boolean;
  must_change_password?: boolean;
  password_changed_at?: string | null;
  password_expires_at?: string | null;
  days_until_password_expiry?: number | null;
  is_password_expired?: boolean;
  portal_preferences?: PortalPreferences | null;
}

export interface PortalPreferences {
  app_order?: string[];
  theme?: "light" | "dark";
}

export interface AdGatewayServer {
  id: string;
  name: string;
  url: string;
  channel_type: string;
  priority: number;
  enabled: boolean;
  timeout_seconds: number;
  notes?: string;
}

export interface AdGatewayClusterConfig {
  servers: AdGatewayServer[];
  base_dn: string;
  allow_status_patch: boolean;
  failover_strategy: string;
}

export interface AdGatewayPingResult {
  id?: string | null;
  name?: string | null;
  url: string;
  channel_type?: string | null;
  enabled: boolean;
  is_online: boolean;
  latency_ms: number;
  message: string;
}

export interface AdminTokenResponse {
  access_token: string;
  token_type: string;
  user: AdminUserOut;
}

export interface TelegramDiscoveredChat {
  chat_id: string;
  title: string;
  type: "supergroup" | "group" | "channel" | "private" | string;
  username?: string | null;
  thread_id?: number | null;
  suggested_target: string;
}

export interface TelegramDiscoverChatsResponse {
  success: boolean;
  bot_username: string | null;
  bot_name: string | null;
  bot_id: number | null;
  chats: TelegramDiscoveredChat[];
  message?: string;
  error?: string;
}

export interface HealthMonitorConfig {
  enabled: boolean;
  start_time: string;
  interval_hours: number;
  bot_token?: string;
  chat_id?: string;
  notify_admins_enabled: boolean;
  last_run_at?: string | null;
  last_status?: string;
  last_summary?: string | null;
  last_error?: string | null;
  next_run_at?: string | null;
}

export interface AdGatewayNodeHealth {
  id: string;
  name: string;
  short_label: string;
  role_label: string;
  priority: number;
  is_primary: boolean;
  url: string;
  channel_type: string;
  enabled: boolean;
  is_online: boolean;
  latency_ms: number;
  message: string;
}

export interface AdMonitorNodeState {
  id: string;
  name: string;
  short_label: string;
  role_label: string;
  priority: number;
  is_primary: boolean;
  url: string;
  channel_type: string;
  current_status: "ONLINE" | "OFFLINE";
  is_online: boolean;
  offline_since: string | null;
  last_notified_at: string | null;
  total_offline_alerts_sent: number;
  last_check_at: string | null;
  last_latency_ms: number;
  last_message: string;
}

export interface LiveHealthSnapshot {
  timestamp_bkk: string;
  all_healthy: boolean;
  database: {
    is_connected: boolean;
    latency_ms: number;
    engine: string;
  };
  ad_sync_agent: {
    is_online: boolean;
    all_online?: boolean;
    cluster_status?: "ONLINE" | "DEGRADED" | "OFFLINE";
    online_count?: number;
    total_count?: number;
    latency_ms: number;
    message: string;
    base_url: string;
    servers?: AdGatewayNodeHealth[];
  };
  sap_b1?: {
    is_online: boolean;
    latency_ms: number;
    message: string;
    base_url: string;
    company_db?: string | null;
    monitor_enabled?: boolean;
  };
  connected_apps: {
    total: number;
    online: number;
    offline: number;
  };
}

export interface AdMonitorState {
  current_status: "ONLINE" | "DEGRADED" | "OFFLINE";
  is_online: boolean;
  all_online?: boolean;
  online_count?: number;
  total_count?: number;
  offline_since: string | null;
  last_notified_at: string | null;
  total_offline_alerts_sent: number;
  last_check_at: string | null;
  last_latency_ms: number;
  last_message: string;
  check_interval_seconds: number;
  servers?: Record<string, AdMonitorNodeState>;
  servers_list?: AdMonitorNodeState[];
}

export interface SapMonitorState {
  enabled: boolean;
  current_status: "ONLINE" | "OFFLINE";
  is_online: boolean;
  offline_since: string | null;
  last_notified_at: string | null;
  total_offline_alerts_sent: number;
  last_check_at: string | null;
  last_latency_ms: number;
  last_message: string;
  check_interval_seconds: number;
}

export interface AICopilotSettings {
  enabled: boolean;
  provider: string;
  model: string;
  api_key_masked?: string | null;
  has_api_key: boolean;
  base_url?: string | null;
  system_prompt?: string | null;
  allow_mcp_tools: boolean;
}

export interface AICopilotSettingsUpdate {
  enabled?: boolean;
  provider?: string;
  model?: string;
  api_key?: string;
  base_url?: string;
  system_prompt?: string;
  allow_mcp_tools?: boolean;
}

export interface ChatMessage {
  role: "user" | "assistant" | "system" | "tool";
  content: string;
  tool_calls?: any[] | null;
}

export interface AIChatRequest {
  messages: ChatMessage[];
  session_id?: string;
}

export interface AIChatResponse {
  message: ChatMessage;
  tools_used: string[];
  session_id?: string;
  model_used?: string | null;
}


export interface AITestRequest {
  provider?: string;
  model?: string;
  api_key?: string;
  base_url?: string;
}

export interface AITestResponse {
  success: boolean;
  message: string;
  latency_ms?: number;
  suggested_model?: string | null;
  available_models?: string[] | null;
}

export interface DailyDigestConfig {
  enabled: boolean;
  send_time: string;
  smtp_host: string;
  smtp_port: number;
  smtp_user: string;
  smtp_password?: string;
  smtp_password_masked?: string;
  has_password?: boolean;
  use_tls: boolean;
  from_email: string;
  recipients: string[];
  notify_admins_enabled: boolean;
  last_run_at?: string | null;
  last_status?: string | null;
  last_summary?: string | null;
  last_error?: string | null;
  next_run_at?: string | null;
}

export interface DailyDigestStatusResponse {
  config: DailyDigestConfig;
  preview_metrics: any;
}

export interface DailyDigestTestResult {
  success: boolean;
  message: string;
  recipients_count: number;
  recipients: string[];
  risk_level?: string;
  ghost_accounts_count?: number;
  timestamp: string;
  error?: string | null;
}

export interface WebPushConfig {
  enabled: boolean;
  vapid_public_key: string;
  vapid_subject: string;
  notify_on_ad_alert: boolean;
  notify_on_sap_alert: boolean;
  notify_on_health_report: boolean;
  notify_on_daily_digest: boolean;
  last_sent_at?: string | null;
  total_sent: number;
  active_subscriptions_count: number;
  subscribed_users_count: number;
}

export interface WebPushSubscriptionItem {
  id: number;
  endpoint: string;
  provider_host?: string | null;
  device_label?: string | null;
  is_active: boolean;
  failure_count?: number;
  last_used_at?: string | null;
  created_at?: string | null;
}

export interface InAppNotificationItem {
  id: number;
  category: string;
  severity: "critical" | "warning" | "success" | "info" | string;
  title: string;
  body: string;
  url: string;
  is_read: boolean;
  push_sent_count: number;
  created_at?: string | null;
}

export interface NotificationInboxResponse {
  items: InAppNotificationItem[];
  unread_count: number;
}

export interface WebPushBroadcastRequest {
  title: string;
  body: string;
  url?: string;
  target: "admins" | "all";
  severity?: "info" | "warning" | "critical" | "success";
}

export interface BlueprintSection {
  id: string;
  order: number;
  filename: string;
  title: string;
  subtitle: string;
  category: string;
  content: string;
  updated_at: string;
  size_bytes: number;
  line_count: number;
  has_mermaid: boolean;
}

export interface SystemBlueprintResponse {
  app_name: string;
  app_code: string;
  framework_version: string;
  total_sections: number;
  last_updated_at: string;
  viewer_username: string;
  viewer_role: string;
  sections: BlueprintSection[];
}

export interface StarterKitFileItem {
  path: string;
  filename: string;
  order: number;
  title: string;
  category: string;
  description: string;
  content: string;
  size_bytes: number;
}

export interface StarterKitManifestResponse {
  kit_name: string;
  version: string;
  total_files: number;
  viewer_username: string;
  files: StarterKitFileItem[];
}

export interface HrConfigOut {
  auto_block_on_100_match: boolean;
  scheduled_cutoff_time: string;
  circuit_breaker_min_count: number;
  circuit_breaker_max_ratio: number;
  notify_telegram: boolean;
  notify_web_push: boolean;
  saved_column_preset: Record<string, any>;
  hrm_provider: string;
}

export interface HrConfigUpdatePayload {
  auto_block_on_100_match?: boolean;
  scheduled_cutoff_time?: string;
  circuit_breaker_min_count?: number;
  circuit_breaker_max_ratio?: number;
  notify_telegram?: boolean;
  notify_web_push?: boolean;
  saved_column_preset?: Record<string, any>;
  hrm_provider?: string;
}

export interface HrSuggestedCandidate {
  identity_id: number;
  username: string;
  full_name: string;
  full_name_th?: string | null;
  employee_id?: string | null;
  department?: string | null;
  is_active_in_ad: boolean;
  score: number;
  reason?: string | null;
}

export interface HrRecordOut {
  id: number;
  batch_id: number;
  row_number: number;
  employee_id_raw?: string | null;
  first_name_th?: string | null;
  last_name_th?: string | null;
  full_name_th?: string | null;
  department_raw?: string | null;
  resignation_date?: string | null;
  resignation_date_raw?: string | null;
  match_confidence: number;
  match_method: string;
  matched_identity_id?: number | null;
  matched_username?: string | null;
  matched_full_name?: string | null;
  matched_department?: string | null;
  matched_is_active_in_ad?: boolean | null;
  matched_hr_status?: string | null;
  suggested_candidates: HrSuggestedCandidate[];
  enforcement_status: string;
  sso_blocked: boolean;
  spokes_disabled_count: number;
  spokes_queued_count: number;
  spokes_failed_count: number;
  enforcement_details?: Record<string, any> | null;
  enforced_at?: string | null;
  created_at?: string | null;
}

export interface HrBatchSummaryOut {
  id: number;
  batch_code: string;
  source_type: string;
  filename: string;
  uploaded_by: string;
  total_rows: number;
  matched_exact_count: number;
  needs_review_count: number;
  unmatched_count: number;
  auto_blocked_count: number;
  scheduled_count: number;
  circuit_breaker_triggered: boolean;
  status: string;
  column_mapping: Record<string, string | null>;
  available_headers: string[];
  created_at?: string | null;
  committed_at?: string | null;
}

export interface HrBatchDetailOut {
  batch: HrBatchSummaryOut;
  records: HrRecordOut[];
  circuit_breaker_warning?: string | null;
}

export interface HrBatchCommitPayload {
  auto_enforce_exact: boolean;
  force_override_circuit_breaker: boolean;
  save_column_preset: boolean;
  immediate_on_same_day: boolean;
}

export interface HrBatchCommitResult {
  batch: HrBatchSummaryOut;
  enforced_count: number;
  scheduled_count: number;
  already_inactive_count: number;
  needs_review_count: number;
  unmatched_count: number;
  failed_count: number;
  circuit_breaker_blocked: boolean;
  circuit_breaker_message?: string | null;
  notifications_sent: Record<string, any>;
  records: HrRecordOut[];
}

export interface HrWatchListItem {
  identity_id: number;
  username: string;
  full_name: string;
  full_name_th?: string | null;
  employee_id?: string | null;
  department?: string | null;
  hr_status: string;
  resignation_date?: string | null;
  hr_blocked_at?: string | null;
  hr_source?: string | null;
  is_active_in_ad: boolean;
  active_spokes_count: number;
  active_spokes: string[];
  is_hr_ghost: boolean;
}

export interface HrMasterSeedResult {
  total_rows: number;
  matched_count: number;
  updated_count: number;
  unmatched_count: number;
  detected_mapping: Record<string, string | null>;
  available_headers: string[];
  sample_updated: Array<{ username: string; employee_id?: string | null; full_name_th?: string | null }>;
}

export interface HumanSoftConfig {
  enabled: boolean;
  schedule_enabled: boolean;
  schedule_times: string[];
  environment: "PROD" | "UAT" | string;
  base_url: string;
  sync_mode: string;
  has_api_key: boolean;
  api_key_masked: string;
  company_id: string;
  company_id_base64: string;
  identify_user_id: string;
  language_code: "TH" | "EN" | string;
  page_size: number;
  notify_telegram: boolean;
  notify_web_push: boolean;
  include_in_daily_digest: boolean;
  alert_cooldown_hours: number;
  new_hire_lookback_days: number;
  baseline_completed: boolean;
  last_run_at?: string | null;
  last_run_status?: string | null;
  last_run_summary?: string | null;
}

export interface HumanSoftConfigUpdatePayload {
  enabled?: boolean;
  schedule_enabled?: boolean;
  schedule_times?: string[];
  environment?: string;
  api_key?: string;
  clear_api_key?: boolean;
  company_id?: string;
  identify_user_id?: string;
  language_code?: string;
  page_size?: number;
  notify_telegram?: boolean;
  notify_web_push?: boolean;
  include_in_daily_digest?: boolean;
  alert_cooldown_hours?: number;
  new_hire_lookback_days?: number;
}

export interface HumanSoftTestResult {
  success: boolean;
  environment: string;
  base_url: string;
  latency_ms: number;
  total_records: number;
  sample_count: number;
  discovered_companies: Array<{ company_id: string; company_id_base64: string }>;
  samples: Array<{
    employee_id?: string | null;
    employee_code?: string | null;
    full_name_th?: string | null;
    company_id?: string | null;
    begin_dt?: string | null;
  }>;
  rate_limits: Record<string, string>;
  message: string;
}

export interface HumanSoftSyncRun {
  id: number;
  run_code: string;
  provider: string;
  environment: string;
  triggered_by: string;
  status: string;
  active_fetched: number;
  resigned_fetched: number;
  info_calls_count: number;
  pending_disable_count: number;
  new_hire_count: number;
  rehire_conflict_count: number;
  exception_exempt_count: number;
  needs_review_count: number;
  is_baseline: boolean;
  error_message?: string | null;
  rate_limits?: Record<string, string> | null;
  summary?: string | null;
  started_at?: string | null;
  finished_at?: string | null;
}

export interface HumanSoftSnapshot {
  id: number;
  provider: string;
  company_id: string;
  hr_external_id: string;
  employee_code: string;
  first_name_th?: string | null;
  last_name_th?: string | null;
  full_name_th?: string | null;
  sys_del_flag: string;
  begin_dt?: string | null;
  effective_dt?: string | null;
  signout_dt?: string | null;
  info_fetched_at?: string | null;
  matched_identity_id?: number | null;
  matched_username?: string | null;
  matched_full_name?: string | null;
  matched_department?: string | null;
  matched_is_active_in_ad?: boolean | null;
  matched_hr_status?: string | null;
  active_spokes: string[];
  link_status: string;
  link_confirmed_by?: string | null;
  link_confirmed_at?: string | null;
  anomaly_status: string;
  anomaly_reason?: string | null;
  last_synced_at?: string | null;
}

export interface HumanSoftOverview {
  enabled: boolean;
  schedule_enabled: boolean;
  schedule_times: string[];
  environment: string;
  sync_mode: string;
  has_api_key: boolean;
  company_id: string;
  last_run_at?: string | null;
  last_run_status?: string | null;
  last_run_summary?: string | null;
  counts: {
    total_snapshots: number;
    pending_disable: number;
    new_hire: number;
    rehire_conflict: number;
    exception_exempt: number;
    needs_review: number;
  };
  recent_runs: HumanSoftSyncRun[];
}

// ---------------------------------------------------------------------------
// File Share Access Governance Types (\\wa-files 2-Level Read-Only Monitor)
// ---------------------------------------------------------------------------

export interface FileShareSummary {
  server_name: string;
  root_path: string;
  has_synced: boolean;
  last_sync_at?: string | null;
  last_sync_status?: string | null;
  last_sync_run_code?: string | null;
  level1_folders_count: number;
  level2_folders_count: number;
  total_folders: number;
  total_permissions: number;
  total_unique_users: number;
  granted_24h: number;
  revoked_24h: number;
  level_changed_24h: number;
  folder_changes_24h: number;
  stale_risk_count: number;
  resigned_or_disabled_count: number;
  orphan_sid_count: number;
  everyone_write_count: number;
  direct_ace_count: number;
}

export interface FileShareFolderNode {
  id: number;
  server_name: string;
  share_name?: string | null;
  root_folder_name: string;
  folder_name: string;
  folder_path: string;
  parent_path?: string | null;
  depth: number;
  is_active: boolean;
  user_count: number;
  direct_count: number;
  group_count: number;
  risk_count: number;
  orphan_count: number;
  has_custom_acl?: boolean;
  last_seen_at?: string | null;
  children: FileShareFolderNode[];
}

export interface FileSharePermissionItem {
  id: number;
  folder_id: number;
  server_name: string;
  root_folder_name: string;
  folder_name: string;
  folder_path: string;
  depth: number;
  principal_type: string;
  username?: string | null;
  principal_name: string;
  principal_sid?: string | null;
  identity_id?: number | null;
  full_name?: string | null;
  full_name_th?: string | null;
  employee_id?: string | null;
  department?: string | null;
  is_active_in_ad?: boolean | null;
  hr_status?: string | null;
  resignation_date?: string | null;
  access_level: string;
  raw_rights?: string | null;
  access_source: string;
  via_groups: string[];
  is_inherited: boolean;
  share_permission?: string | null;
  risk_flags: string[];
  first_seen_at?: string | null;
  last_seen_at?: string | null;
}

export interface FileSharePermissionListResponse {
  items: FileSharePermissionItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface FileSharePermissionQuery {
  root_folder_name?: string;
  folder_path?: string;
  include_subfolders?: boolean;
  username?: string;
  access_level?: string;
  access_source?: string;
  risk_flag?: string;
  risk_only?: boolean;
  search?: string;
  page?: number;
  page_size?: number;
}

export interface FileShareChangeItem {
  id: number;
  sync_run_id?: number | null;
  change_type: string;
  server_name: string;
  root_folder_name: string;
  folder_path: string;
  depth: number;
  username?: string | null;
  principal_name: string;
  identity_id?: number | null;
  previous_access_level?: string | null;
  new_access_level?: string | null;
  previous_source?: string | null;
  new_source?: string | null;
  via_groups: string[];
  summary_th: string;
  detected_at: string;
}

export interface FileShareChangeListResponse {
  items: FileShareChangeItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface FileShareSyncRunItem {
  id: number;
  run_code: string;
  server_name: string;
  root_path: string;
  agent_host?: string | null;
  status: string;
  is_baseline: boolean;
  total_folders: number;
  total_entries: number;
  total_unique_users: number;
  granted_count: number;
  revoked_count: number;
  changed_count: number;
  stale_risk_count: number;
  orphan_sid_count: number;
  duration_ms: number;
  error_message?: string | null;
  started_at: string;
  completed_at?: string | null;
}

export interface FileShareConfig {
  enabled: boolean;
  server_name: string;
  root_path: string;
  max_depth: number;
  schedule_hint: string;
  excluded_folders: string[];
  excluded_principals: string[];
  include_in_daily_digest: boolean;
  has_api_key: boolean;
  api_key_masked: string;
  last_sync_at?: string | null;
  last_sync_status?: string | null;
  last_sync_summary?: string | null;
}

export interface FileShareConfigUpdate {
  enabled?: boolean;
  server_name?: string;
  root_path?: string;
  schedule_hint?: string;
  excluded_folders?: string[];
  excluded_principals?: string[];
  include_in_daily_digest?: boolean;
}

export interface FileShareKeyRotateResponse {
  api_key: string;
  api_key_masked: string;
  message: string;
}

export interface BackupConfig {
  enabled: boolean;
  schedule_time: string;
  retention_count: number;
  encrypt_backups: boolean;
  include_oidc_keys: boolean;
  notify_telegram: boolean;
  notify_web_push_on_failure: boolean;
  pull_api_enabled: boolean;
  has_pull_api_key: boolean;
  pull_api_key_masked: string;
  has_passphrase: boolean;
  passphrase_masked: string;
  backup_dir: string;
  last_run_at?: string | null;
  last_status?: string | null;
  last_summary?: string | null;
  last_scheduled_date?: string | null;
  next_run_at?: string | null;
}

export interface BackupConfigUpdate {
  enabled?: boolean;
  schedule_time?: string;
  retention_count?: number;
  encrypt_backups?: boolean;
  include_oidc_keys?: boolean;
  notify_telegram?: boolean;
  notify_web_push_on_failure?: boolean;
  pull_api_enabled?: boolean;
  passphrase?: string;
}

export interface BackupRunItem {
  id: number;
  backup_code: string;
  filename: string;
  storage_exists: boolean;
  status: string;
  triggered_by: string;
  trigger_type: string;
  db_engine: string;
  backup_method: string;
  is_encrypted: boolean;
  includes_oidc_keys: boolean;
  size_bytes: number;
  sha256?: string | null;
  table_count: number;
  total_rows: number;
  duration_ms: number;
  error_message?: string | null;
  last_pulled_at?: string | null;
  last_pulled_by_ip?: string | null;
  created_at: string;
}

export interface BackupOverviewResponse {
  config: BackupConfig;
  total_stored_backups: number;
  total_stored_bytes: number;
  latest_backup?: BackupRunItem | null;
  runs: BackupRunItem[];
}

export interface BackupKeyRotateResponse {
  api_key: string;
  api_key_masked: string;
  message: string;
}

export interface BackupPassphraseRotateResponse {
  passphrase: string;
  passphrase_masked: string;
  message: string;
}





