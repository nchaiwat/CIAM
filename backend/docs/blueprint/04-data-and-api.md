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
```

> **ข้อบังคับฐานข้อมูลสำคัญ:** ตาราง `app_account_mappings` มี Unique Constraint `uq_app_username_per_app (application_id, app_username)` ต้อง Match หรือ Query ก่อน Insert เสมอ

---

## 2. สรุปช่องทาง API หลัก (`/api/v1` และ Root OIDC)

| กลุ่ม Endpoint | เส้นทางหลัก | วัตถุประสงค์ |
| :--- | :--- | :--- |
| **Authentication** | `/api/v1/auth/login-challenge`, `/api/v1/auth/login`, `/api/v1/auth/logout`, `/api/v1/auth/me`, `/api/v1/auth/profile` | ล็อกอินกลาง, ออก HMAC Challenge, เพิกถอนเซสชัน, จัดการโปรไฟล์ |
| **OIDC / Portal** | `/.well-known/*`, `/api/v1/oauth/authorize*`, `/token`, `/userinfo`, `/portal/*` | มาตรฐาน SSO OIDC PKCE + App Portal Launcher |
| **Governance & Directory** | `/api/v1/directory/*`, `/api/v1/offboarding/*`, `/api/v1/hr-offboarding/*`, `/api/v1/applications/*` | ทะเบียนผู้ใช้ ข้อยกเว้น ล็อคสิทธิ์ Offboarding, HR Watchtower และจัดการ Spoke |
| **Mode C Agent** | `/api/v1/agent/heartbeat` | รับ Inventory และจ่าย Command Queue ให้ระบบ On-Premise |
| **Monitoring & Alerts** | `/api/v1/dashboard/*`, `/api/v1/notifications/*`, `/api/v1/audit-logs/*` | Monitor AD/SAP, Email Digest, Web Push, Inbox, Audit CSV |
| **AI & Blueprint** | `/api/v1/ai/*`, `/mcp`, `/api/v1/system/blueprint*` | AI Copilot, MCP Server และเอกสาร System Blueprint |

---

## 3. เมทริกซ์สิทธิ์การเข้าถึงตามบทบาท (RBAC Permission Matrix)

| Role | `/portal` (SSO Apps) | Dashboard / Directory / Apps | Offboarding / Lock / Role Mgmt | System Settings & Blueprint (`/settings/blueprint`) |
| :--- | :---: | :---: | :---: | :---: |
| `SUPER_ADMIN` | ✅ | ✅ | ✅ | ✅ (Full Access + Export) |
| `ADMIN` | ✅ | ✅ | ✅ | ✅ (Full Access + Export) |
| `AUDITOR` | ✅ | ✅ (Read/Audit) | ตาม Endpoint Admin | ✅ (Read + Export) |
| `IT_HELPDESK` | ✅ | ✅ (Admin Console) | ตามสิทธิ์ Admin API | ❌ (จำกัดเฉพาะ Admin/Auditor ใน Blueprint) |
| `PORTAL_USER` | ✅ (เฉพาะแอปที่มีสิทธิ์) | ❌ (ถูก Redirect กลับ `/portal`) | ❌ (`403 Forbidden`) | ❌ (`403 Forbidden`) |
