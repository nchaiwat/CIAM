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
