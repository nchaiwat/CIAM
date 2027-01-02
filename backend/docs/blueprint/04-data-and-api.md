# 04. โครงสร้างข้อมูลและช่องทาง API (Data Model, API Matrix & RBAC)

---

## 1. แผนภาพความสัมพันธ์ฐานข้อมูล (Core Entity-Relationship Diagram)

```mermaid
erDiagram
    master_identities ||--o{ app_account_mappings : "owns"
    master_identities ||--o{ hr_resignation_records : "matched_to"
    hr_resignation_batches ||--o{ hr_resignation_records : "contains"
    connected_applications ||--o{ app_account_mappings : "hosts"
    central_iam_admins ||--o{ web_push_subscriptions : "subscribes"
    central_iam_admins ||--o{ in_app_notifications : "receives"
    central_iam_admins ||--o{ user_passkeys : "enrolls"

    master_identities {
        int id PK
        string ad_guid UK
        string employee_id
        string username UK
        string full_name
        string full_name_th
        string email
        string department
        boolean is_active_in_ad
        string hr_status
        date resignation_date
        datetime hr_blocked_at
        string hr_source
        boolean is_approved_exception
        string exception_type
    }

    hr_resignation_batches {
        int id PK
        string batch_code UK
        string source_type
        string filename
        string uploaded_by
        int total_rows
        int matched_exact_count
        int auto_blocked_count
        boolean circuit_breaker_triggered
        string status
        datetime created_at
    }

    hr_resignation_records {
        int id PK
        int batch_id FK
        int row_number
        string employee_id_raw
        string full_name_th
        date resignation_date
        int match_confidence
        string match_method
        int matched_identity_id FK
        string enforcement_status
        boolean sso_blocked
    }

    connected_applications {
        int id PK
        string app_code UK
        string app_name
        string connector_type
        string base_url
        string client_id UK
        boolean sso_enabled
        string spoke_sso_status
        string spoke_framework_version
        string network_policy
        int idle_timeout_minutes
        string portal_color
        string portal_icon
        text portal_logo_url
        string health_status
    }

    app_account_mappings {
        int id PK
        int identity_id FK
        int application_id FK
        string app_username
        string app_group_name
        boolean is_active_in_app
        string status_origin
        boolean is_status_locked
        string last_sync_status
        boolean is_approved_exception
    }

    central_iam_admins {
        int id PK
        string username UK
        string full_name
        string email
        string role
        boolean is_active
        boolean must_change_password
        datetime password_changed_at
        datetime last_activity_at
        datetime session_revoked_before
        int failed_login_attempts
        datetime locked_until
    }

    iam_audit_logs {
        int id PK
        string actor_username
        string action_type
        string target_username
        string affected_app_code
        string execution_mode
        string ip_address
        string status
        datetime created_at
    }

    spoke_pending_commands {
        int id PK
        string command_id UK
        string app_code
        string action
        string username
        string status
        datetime created_at
    }

    system_settings {
        int id PK
        string key UK
        text value
        string category
    }

    web_push_subscriptions {
        int id PK
        int admin_user_id FK
        string endpoint UK
        boolean is_active
    }

    in_app_notifications {
        int id PK
        int admin_user_id FK
        string category
        string severity
        string title
        boolean is_read
    }

    user_passkeys {
        int id PK
        int user_id FK
        string username
        string credential_id UK
        text public_key_pem
        int algorithm
        int sign_count
        string device_label
        boolean backup_eligible
        boolean backup_state
        boolean is_active
        datetime created_at
        datetime last_used_at
    }

    webauthn_challenges {
        int id PK
        string challenge UK
        string challenge_type
        string username
        string rp_id
        datetime expires_at
        boolean is_used
    }
```

> **ข้อบังคับฐานข้อมูลสำคัญ:** ตาราง `app_account_mappings` มี Unique Constraint `uq_app_username_per_app (application_id, app_username)` ต้อง Match หรือ Query ก่อน Insert เสมอ

---

## 2. ทะเบียนช่องทาง API หลักและสถานะ (OWASP API9:2023 Inventory — `/api/v1` และ Root OIDC)

| กลุ่ม Endpoint | เส้นทางหลัก | สิทธิ์ขั้นต่ำ (RBAC) | วัตถุประสงค์ | สถานะ |
| :--- | :--- | :--- | :--- | :---: |
| **Authentication** | `/api/v1/auth/login-challenge`, `POST /login`, `POST /logout`, `GET /me`, `PUT /profile`, `PUT /portal-preferences`, `GET /admins`, `PATCH /admins/{u}/role` | Public (Login/Challenge) / `get_current_user` / `require_admin_write` (`role`) | ล็อกอินกลาง, ออก HMAC Challenge, เพิกถอนเซสชัน, จัดการโปรไฟล์ (`PORTAL_USER` แก้ email/name ของ AD ไม่ได้) | `ACTIVE` |
| **WebAuthn / Passkeys** | `/api/v1/auth/webauthn/register/*`, `/credentials*`, `/login/*` | `get_current_user` (Register/Manage + BOLA) / Public + Rate Limit (Login) | ลงทะเบียน จัดการ และเข้าสู่ระบบด้วย Face ID / Touch ID / Biometrics / Windows Hello (ES256 & RS256) | `ACTIVE` |
| **OIDC / Portal** | `/.well-known/*`, `/api/v1/oauth/authorize*` (รวม `/authorize/passkey`), `/token`, `/userinfo`, `/portal/apps`, `/portal/launch`, `/portal/rdp/{file}`, `/logout` | Public (OIDC/Logout + `post_logout_redirect_uri` Allowlist) / `get_current_user` (Portal & RDP) + Rate Limit | มาตรฐาน SSO OIDC PKCE + App Portal Launcher (`?launch=portal`) + Entry-Origin-Aware Logout (`return_to_portal=1`) + Dynamic `.rdp` | `ACTIVE` |
| **Governance & Directory** | `/api/v1/directory/*`, `/api/v1/offboarding/*`, `/api/v1/hr-offboarding/*`, `/api/v1/applications/*` | Read & Spec: `get_current_admin` / Ops Write: `require_ops_write` / Config & Creds: `require_admin_write` | ทะเบียนผู้ใช้ ข้อยกเว้น ล็อคสิทธิ์ Offboarding, HR Watchtower, ดู Key (มี Audit Log) และจัดการ Spoke | `ACTIVE` |
| **Mode C Agent** | `/api/v1/agent/heartbeat` | Spoke Key (`X-Spoke-API-Key`) | รับ Inventory และจ่าย Command Queue ให้ระบบ On-Premise | `ACTIVE` |
| **Monitoring & Alerts** | `/api/v1/dashboard/*`, `/api/v1/notifications/*`, `/api/v1/audit-logs/*` | Read: `get_current_admin` / Inbox: `get_current_user` (BOLA Filtered) / Config & Broadcast: `require_admin_write` | Monitor AD/SAP, Email Digest, Web Push (Domain Allowlist), Inbox, Audit CSV | `ACTIVE` |
| **AI & Blueprint** | `/api/v1/ai/*`, `/mcp/*`, `/api/v1/system/blueprint*` | `get_current_admin` + Chat Rate Limit / Blueprint: `SUPER_ADMIN`, `ADMIN`, `AUDITOR` / MCP: Header Token Only | AI Copilot, MCP Server และเอกสาร System Blueprint + Starter Kit | `ACTIVE` |

---

## 3. เมทริกซ์สิทธิ์การเข้าถึงตามบทบาท (RBAC Permission Matrix)

| Role | `/portal` (SSO Apps & Inbox) | อ่าน Dashboard / Directory / Apps / Audit | ปฏิบัติการ Directory & Offboarding (`require_ops_write`) | ตั้งค่า Spoke / ดู Credentials / Alert Config (`require_admin_write`) | แก้ไข Role `SUPER_ADMIN` | System Blueprint (`/settings/blueprint`) |
| :--- | :---: | :---: | :---: | :---: | :---: | :---: |
| `SUPER_ADMIN` | ✅ | ✅ | ✅ | ✅ | ✅ | ✅ (Full Access + Export) |
| `ADMIN` | ✅ | ✅ | ✅ | ✅ | ❌ (`403 Forbidden`) | ✅ (Full Access + Export) |
| `IT_HELPDESK` | ✅ | ✅ | ✅ | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) |
| `AUDITOR` | ✅ | ✅ (Read-Only) | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) | ✅ (Read + Export) |
| `PORTAL_USER` | ✅ (เฉพาะแอปและ Inbox ตนเอง) | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) |


---

## 4. ส่วนขยาย Data Model & API Inventory (`v2.20.0`)

### 4.1 คอลัมน์ใหม่ในตาราง `iam_audit_logs`
| คอลัมน์ | ชนิดข้อมูล | หน้าที่ |
| :--- | :--- | :--- |
| `event_id` | `INTEGER` (indexed) | รหัสเหตุการณ์มาตรฐานอิง Microsoft Windows Event IDs (`4624`–`4740`) และ `5101`–`5603` |
| `event_category` | `VARCHAR(40)` (indexed) | หมวดหมู่ (`AUTH`, `IDENTITY`, `POLICY`, `WEBAUTHN`, `SYNC`, `HR_GOVERNANCE`, `SYSTEM_ALERT`, `SPOKE_APP`) |
| `severity` | `VARCHAR(20)` (indexed) | ระดับความรุนแรง (`INFO`, `LOW`, `MEDIUM`, `HIGH`, `CRITICAL`) |
| `source_app_code` | `VARCHAR(50)` (indexed) | รหัสระบบต้นทาง (`CIAM` หรือ Spoke เช่น `IRM`, `QMS`, `APEX`, `PETTYCASH`, `MTPULSE`) |
| `source_app_name` | `VARCHAR(120)` | ชื่อระบบต้นทางสำหรับแสดงผล |
| `external_event_id` | `VARCHAR(120)` (indexed) | Idempotency Key จากระบบลูกเพื่อป้องกันการบันทึกซ้ำ |
| `user_agent` | `VARCHAR(255)` | ข้อมูล Client / Browser User-Agent |

### 4.2 ข้อกำหนด Admin-Only Settings RBAC (`v2.20.0`)
| Endpoint | สิทธิ์ขั้นต่ำ | หมายเหตุ |
| :--- | :---: | :--- |
| `GET /api/v1/ai/settings` | `SUPER_ADMIN` / `ADMIN` | ล็อกด้วย `require_system_admin` (`403` สำหรับ `IT_HELPDESK`, `AUDITOR`, `PORTAL_USER`) |
| `GET /api/v1/applications/sync-schedule` | `SUPER_ADMIN` / `ADMIN` | ล็อกด้วย `require_system_admin` |
| `GET /api/v1/applications/ad-cluster/config` | `SUPER_ADMIN` / `ADMIN` | ล็อกด้วย `require_system_admin` |
| `GET /api/v1/dashboard/daily-digest` (+ `/preview-html`) | `SUPER_ADMIN` / `ADMIN` | ล็อกด้วย `require_system_admin` |
| `GET /api/v1/notifications/config` | `SUPER_ADMIN` / `ADMIN` | ล็อกด้วย `require_system_admin` |
| `GET /api/v1/dashboard/health-monitor` | Console Roles | คืน `live_health` สำหรับ Header pills แต่ตั้ง `config: null` เมื่อไม่ใช่ `SUPER_ADMIN`/`ADMIN` |
| `GET/PUT/POST /api/v1/audit-logs/siem-config*` | `SUPER_ADMIN` / `ADMIN` | ล็อกด้วย `require_system_admin` (Masked `auth_token`) |
| `GET/PUT/POST /api/v1/audit-logs/threat-config*` | `SUPER_ADMIN` / `ADMIN` | ตั้งค่าและทดสอบ Threat Detection (`Event ID 5505`) |
| `GET /api/v1/audit-logs/threat-summary` | Console Roles | Read-only สรุปภัยคุกคามและ Top Suspicious IPs (24 ชม.) |
| `GET /api/v1/audit-logs`, `/meta`, `/export` | Console Roles | Read-only สำหรับ `AUDITOR` / `IT_HELPDESK` / `ADMIN` / `SUPER_ADMIN` (รองรับ `DD/MM/YYYY`, `severity`/`status` comma-separated, `SPOKES_ONLY`, `include_related=true`) |
| `GET /api/v1/audit-logs/{log_id}/related` | Console Roles | ค้นหาเหตุการณ์ที่เกี่ยวเนื่องก่อน/หลังรายการอ้างอิง (`window_minutes`, `limit`, คืน `correlation_criteria`, `relation_reasons`, `time_delta_seconds`) |
| `POST /api/v1/logs/ingest` | Spoke M2M API Key | `X-Spoke-App-Code` + `X-Management-API-Key` (`hmac.compare_digest`) |

---

## 5. ส่วนขยาย Data Model & API Inventory — HumanSoft Open API Shadow Sync (Sprint 91)

### 5.1 คอลัมน์เพิ่มเติมใน `master_identities`
| คอลัมน์ | ชนิดข้อมูล | หน้าที่ |
| :--- | :--- | :--- |
| `hr_company_id` | `VARCHAR(100)` (indexed, nullable) | Company ID แบบ Raw จาก HumanSoft สำหรับการจับคู่ 3-Key |
| `hr_external_id` | `VARCHAR(100)` (indexed, nullable) | `employee_id` ภายในของ HumanSoft (เช่น `HS-001`) |
| `hr_hire_date` | `DATE` (nullable) | วันเริ่มงาน (`begin_dt`) ที่ IT ยืนยันการผูก |

### 5.2 ตารางใหม่: `hr_employee_snapshots` & `hr_api_sync_runs`
- **`hr_employee_snapshots`** (`UNIQUE(provider, company_id, hr_external_id, employee_code)`): เก็บข้อมูลพนักงานแยกขาดจากตาราง AD (`sys_del_flag`, `begin_dt`, `effective_dt`, `signout_dt`, `info_fetched_at`, `matched_identity_id`, `link_status`, `link_confirmed_by`, `link_confirmed_at`, `anomaly_status`, `anomaly_reason`, `last_alerted_at`, `first_seen_at`, `last_synced_at`, `raw_payload_json`)
- **`hr_api_sync_runs`**: บันทึกผลซิงก์ทุกรอบ (`run_code`, `provider`, `environment`, `triggered_by`, `status`, `active_fetched`, `resigned_fetched`, `info_calls_count`, `pending_disable_count`, `new_hire_count`, `rehire_conflict_count`, `exception_exempt_count`, `needs_review_count`, `is_baseline`, `error_message`, `rate_limit_json`, `summary_json`, `started_at`, `finished_at`)

### 5.3 ทะเบียน Endpoint `/api/v1/hr-offboarding/humansoft/*`
| Endpoint | สิทธิ์ขั้นต่ำ | หมายเหตุ |
| :--- | :---: | :--- |
| `GET/PUT /api/v1/hr-offboarding/humansoft/config` | `require_system_admin` (`SUPER_ADMIN`, `ADMIN`) | เข้ารหัส API Key ด้วย Fernet, คืนเฉพาะ `api_key_masked` + `has_api_key` |
| `POST /api/v1/hr-offboarding/humansoft/test-connection` | `require_system_admin` (`SUPER_ADMIN`, `ADMIN`) | ทดสอบการเชื่อมต่อและค้นหา Raw `company_id` |
| `POST /api/v1/hr-offboarding/humansoft/sync-now` | `require_ops_write` (`SUPER_ADMIN`, `ADMIN`, `IT_HELPDESK`) | รัน Shadow Read-Only Sync ทันที (ไม่ปิดบัญชีอัตโนมัติ) |
| `GET /api/v1/hr-offboarding/humansoft/overview` | `get_current_admin` | สรุปสถานะ จำนวนเคส และ `recent_runs` |
| `GET /api/v1/hr-offboarding/humansoft/snapshots` | `get_current_admin` | รายการ Snapshot กรองตาม `anomaly_status`, `sys_del_flag`, `link_status`, `search` |
| `POST /api/v1/hr-offboarding/humansoft/snapshots/{id}/confirm-link` | `require_ops_write` | ยืนยันผูก 3-Key กับ `MasterIdentity` (ไม่แก้ `is_active_in_ad`) |
| `POST /api/v1/hr-offboarding/humansoft/snapshots/{id}/enforce-disable` | `require_ops_write` | สั่งระงับสิทธิ์จริงเมื่อ IT กดยืนยัน (บล็อก Re-hire conflict & Protected) |
| `POST /api/v1/hr-offboarding/humansoft/snapshots/{id}/dismiss` | `require_ops_write` | ข้าม/รับทราบรายการ |
| `POST /api/v1/hr-offboarding/humansoft/snapshots/{id}/refresh-info` | `require_ops_write` | เรียก `get-employee-info` รายคนเพื่ออัปเดต `signout_dt`/`begin_dt` |

---

## 6. ส่วนขยาย Data Model & API Inventory — Read-Only File Share Access Governance (Sprint 92)

### 6.1 ตารางใหม่ (4 ตาราง)
- **`file_share_sync_runs`**: ประวัติรอบรับ Snapshot รายวัน (`run_code`, `server_name`, `root_path`, `agent_host`, `status`, `is_baseline`, `total_folders`, `total_entries`, `total_unique_users`, `granted_count`, `revoked_count`, `changed_count`, `stale_risk_count`, `orphan_sid_count`, `duration_ms`, `error_message`, `started_at`, `completed_at`)
- **`file_share_folders`**: โครงสร้างโฟลเดอร์ 2 ระดับ (`server_name`, `share_name`, `root_folder_name`, `folder_name`, `folder_path`, `parent_path`, `depth` ∈ {1, 2}, `is_active`, `first_seen_at`, `last_seen_at`)
- **`file_share_permissions`** (`UNIQUE(folder_id, principal_key)`): สิทธิ์สุทธิต่อโฟลเดอร์/ผู้ใช้ (`principal_type`, `username`, `principal_name`, `principal_sid`, `identity_id`, `access_level`, `raw_rights`, `access_source` ∈ {`DIRECT`,`GROUP`,`BOTH`}, `via_groups_json`, `is_inherited`, `share_permission`, `risk_flags_json`, `is_active`, `first_seen_at`, `last_seen_at`)
- **`file_share_change_logs`**: บันทึก Diff รายวัน (`sync_run_id`, `change_type` ∈ {`GRANTED`,`REVOKED`,`LEVEL_CHANGED`,`FOLDER_ADDED`,`FOLDER_REMOVED`}, `server_name`, `root_folder_name`, `folder_path`, `depth`, `username`, `principal_name`, `identity_id`, `previous_access_level`, `new_access_level`, `previous_source`, `new_source`, `via_groups_json`, `summary_th`, `detected_at`)

### 6.2 ทะเบียน Endpoint `/api/v1/file-shares/*`
| Endpoint | สิทธิ์ขั้นต่ำ | หมายเหตุ |
| :--- | :---: | :--- |
| `POST /api/v1/file-shares/agent/sync` | M2M API Key (`X-FileShare-API-Key`) | Rate Limit `30/min`, Fail-Closed Empty Wipe Guard (`409 Conflict`), อ้างอิง `MAX_UPLOAD_BODY_BYTES` |
| `GET /api/v1/file-shares/summary` | `get_current_admin` | สรุป KPI โฟลเดอร์ L1/L2, ผู้ใช้, เปลี่ยนแปลง 24 ชม., สิทธิ์ค้างเสี่ยง |
| `GET /api/v1/file-shares/folders` | `get_current_admin` | โครงสร้างต้นไม้โฟลเดอร์ 2 ระดับพร้อมจำนวนผู้ใช้/ความเสี่ยง |
| `GET /api/v1/file-shares/permissions` | `get_current_admin` | กรองตาม `root_folder_name`, `folder_path`, `include_subfolders`, `username`, `access_level`, `access_source`, `risk_flag`, `risk_only`, `search` |
| `GET /api/v1/file-shares/users/{username}` | `get_current_admin` | รายการโฟลเดอร์และสิทธิ์ทั้งหมดของพนักงานรายบุคคล (ใช้ใน Directory Modal) |
| `GET /api/v1/file-shares/changes` | `get_current_admin` | ประวัติการเพิ่ม/เปลี่ยนระดับ/ถอดถอนสิทธิ์ กรองตาม `days`, `change_type`, `root_folder_name`, `search` |
| `GET /api/v1/file-shares/runs` | `get_current_admin` | ประวัติรอบการรับข้อมูลจาก Agent |
| `GET /api/v1/file-shares/export` | `get_current_admin` | ดาวน์โหลดรายงาน `xlsx` (2 ชีต) หรือ `csv` (UTF-8 BOM) พร้อมบันทึก Audit Log `FILE_SHARE_REPORT_EXPORT` (`5602`) + Client IP |
| `GET/PUT /api/v1/file-shares/config` | `require_system_admin` | ตั้งค่า Agent (`enabled`, `server_name`, `root_path`, `schedule_hint`, exclusions, digest flag) ไม่คืน Key จริง |
| `POST /api/v1/file-shares/config/rotate-key` | `require_system_admin` | สร้าง API Key ใหม่ (แสดงครั้งเดียว, เก็บแบบเข้ารหัส Fernet ใน `system_settings`) |
| `GET /api/v1/file-shares/agent/script` | `require_system_admin` | ดาวน์โหลดสคริปต์ `Invoke-CiamFileShareSync.ps1` (ไม่ฝัง API Key จริง) |

### 6.3 Audit Event IDs ที่เพิ่มใหม่ (`audit_events.py`)
- **`4670`** (`FILE_SHARE_PERMISSION_CHANGED`, `IDENTITY`, `MEDIUM`): แมพกับ `FILE_SHARE_ACCESS_GRANTED` / `REVOKED` / `CHANGED`
- **`5304`** (`FILE_SHARE_SYNC`, `SYNC`, `INFO`): แมพกับ `FILE_SHARE_SYNC_COMPLETED`
- Reuse รหัสเดิม: `4719` (Config/Key Rotate), `5104` (View Key), `5303` (Empty Sync Blocked), `5602` (Report Export)

---

## 7. ส่วนขยาย API Inventory — Daily Account & File Share Change Report (Sprint 93)

| Endpoint | สิทธิ์ขั้นต่ำ | หมายเหตุ |
| :--- | :---: | :--- |
| `GET /api/v1/dashboard/account-changes` | `get_current_admin` | รายงานความเคลื่อนไหวบัญชี (AD + Spoke) และ File Share (`\\wa-files`) รองรับ `range` (`since_yesterday`, `last_24h`, `today`, `yesterday_only`, `last_7d`), `category`, `app_code`, `source`, `q`, `include_file_share` — **ไม่รวมสถานะ On/Off ของ Spoke Server** |
| `GET /api/v1/dashboard/account-changes/export` | `get_current_admin` | ดาวน์โหลด `xlsx` (2 ชีต `Summary by Account` + `All Change Events`) หรือ `csv` (UTF-8 BOM) พร้อมบันทึก Audit Log `ACCOUNT_CHANGE_REPORT_EXPORT` (`5602`) + Client IP |

---

## 8. ส่วนขยาย Data Model & API Inventory — Automated Encrypted DB Backup & On-Premise Pull (Sprint 94)

### 8.1 ตารางใหม่: `backup_runs`
- ฟิลด์หลัก: `backup_code` (unique), `filename` (unique), `file_path`, `storage_exists`, `status` (`SUCCESS`/`FAILED`/`PRUNED`/`DELETED`), `triggered_by`, `trigger_type` (`MANUAL`/`AUTO_SCHEDULED`), `db_engine`, `backup_method` (`pg_dump`/`logical_snapshot`/`sqlite_backup`), `is_encrypted`, `includes_oidc_keys`, `size_bytes`, `sha256`, `table_count`, `total_rows`, `duration_ms`, `error_message`, `last_pulled_at`, `last_pulled_by_ip`, `created_at`

### 8.2 ทะเบียน Endpoint `/api/v1/backups/*`
| Endpoint | สิทธิ์ขั้นต่ำ | หมายเหตุ |
| :--- | :---: | :--- |
| `GET /api/v1/backups/overview` | `require_system_admin` | Config (masked), สถิติพื้นที่ และรายการ Backup ล่าสุด |
| `PUT /api/v1/backups/config` | `require_system_admin` | ตั้งค่า Auto Backup, เวลา, retention, AES-256-GCM, OIDC keys, Telegram, Pull API |
| `POST /api/v1/backups/run-now` | `require_system_admin` | สั่งสำรองข้อมูลทันที (+ Rate Limit + Event ID `5305`) |
| `GET /api/v1/backups/{id}/download` | `require_system_admin` | ดาวน์โหลดไฟล์ Backup พร้อม Header `X-Backup-SHA256` (+ Event ID `5602`) |
| `DELETE /api/v1/backups/{id}` | `require_system_admin` | ลบไฟล์ Backup ออกจาก VPS (+ Event ID `4719`) |
| `POST /api/v1/backups/config/rotate-key` | `require_system_admin` | สร้าง/หมุนเวียน `X-Backup-API-Key` (แสดงครั้งเดียว, Event ID `4719`) |
| `POST /api/v1/backups/config/rotate-passphrase` | `require_system_admin` | สร้าง/เปลี่ยน Encryption Passphrase (แสดงครั้งเดียว, Event ID `4719`) |
| `GET /api/v1/backups/scripts/{windows\|linux\|decrypt}` | `require_system_admin` | ดาวน์โหลดสคริปต์ Pull/Decrypt (ไม่ฝัง Secret จริง) |
| `GET /api/v1/backups/pull/latest` | M2M (`X-Backup-API-Key`) | Metadata + SHA-256 ของ Backup ล่าสุด (Rate Limit `30/min`) |
| `GET /api/v1/backups/pull/latest/download` | M2M (`X-Backup-API-Key`) | ดาวน์โหลด Backup ล่าสุด + อัปเดต `last_pulled_at`/`last_pulled_by_ip` (`5602`) |
| `GET /api/v1/backups/pull/{backup_code}/download` | M2M (`X-Backup-API-Key`) | ดาวน์โหลดตามรหัส `backup_code` (`5602`) |

---

## 9. ส่วนขยาย Data Model — Per-Spoke SSO Portal Branding (Sprint 95)

### 9.1 คอลัมน์เพิ่มเติมใน `connected_applications`
| คอลัมน์ | ชนิดข้อมูล | หน้าที่ |
| :--- | :--- | :--- |
| `portal_color` | `VARCHAR(40)` (nullable) | คีย์สีธีมการ์ดบน `/portal` (`amber`, `emerald`, `blue`, `indigo`, `cyan`, `violet`, `rose`, `lime`, `gold`, `teal`, `purple`, `crimson`, `sky`, `orange`, `fuchsia`, `cobalt`, `mint`, `slate`) |
| `portal_icon` | `VARCHAR(60)` (nullable) | คีย์ไอคอนมาตรฐาน Lucide (30 แบบ ตรวจสอบผ่าน `app/core/portal_branding.py`) |
| `portal_logo_url` | `TEXT` (nullable) | โลโก้เฉพาะของระบบ (รองรับ `https://`/`http://` ผ่าน `validate_outbound_service_url` หรือ Base64 PNG/JPEG/WebP/GIF/ICO ไม่เกิน 200 KB; ปฏิเสธ SVG Data URI ดิบเพื่อป้องกัน XSS) |

- Endpoints ที่เกี่ยวข้อง: `POST /api/v1/applications`, `GET /api/v1/applications`, `GET /api/v1/applications/{app_id}/credentials`, `PATCH /api/v1/applications/{app_id}` (ใช้ `model_fields_set` เพื่อให้ส่ง `portal_logo_url: ""` ล้างค่าเป็น `NULL` ได้), และ `GET /api/v1/oauth/portal/apps`
- นโยบายกันซ้ำ: **Soft Warning** ฝั่ง UI เท่านั้น (ไม่บล็อกการบันทึกฝั่ง Backend) พร้อม Auto-pick สี/ไอคอนที่ยังว่างตอนลงทะเบียนระบบใหม่ และ Backfill ค่าเริ่มต้นที่ไม่ซ้ำกันผ่าน `init_db()` โดยไม่ทับค่าที่ Admin ตั้งไว้


### 8.3 Audit Event IDs ที่เพิ่มใหม่ (`audit_events.py`)
- **`5305`** (`BACKUP_EXECUTED`, `SYNC`, `INFO`): `BACKUP_CREATED`, `BACKUP_FAILED`
- Reuse รหัสเดิม: `5602` (`BACKUP_DOWNLOADED`, `BACKUP_PULL_DOWNLOADED`), `4719` (`BACKUP_CONFIG_UPDATED`, `BACKUP_KEY_ROTATED`, `BACKUP_PASSPHRASE_UPDATED`, `BACKUP_DELETED`)
