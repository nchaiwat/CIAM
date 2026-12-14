# 04. โครงสร้างข้อมูลและสิทธิ์การใช้งาน (Data Model, API & RBAC)

---

## 1. Entity-Relationship Diagram (ER Diagram)

```mermaid
erDiagram
    users ||--o{ transaction_logs : "triggers"

    users {
        int id PK
        string username UK
        string full_name
        string role
        boolean use_ad_auth
        boolean is_active
        boolean must_change_password
        datetime password_changed_at
    }

    system_settings {
        int id PK
        string key UK
        text value
        string category
        string data_type
        datetime updated_at
    }

    transaction_logs {
        int id PK
        string category
        string action
        string status
        string ip_address
        string message
        string triggered_by
        datetime created_at
    }
```

## 2. เมทริกซ์สิทธิ์ตามบทบาท (RBAC Permission Matrix)

| Role | ใช้งานระบบหลัก | จัดการผู้ใช้ / Directory | ตั้งค่า `system_settings` | ดู `System Blueprint` |
| :--- | :---: | :---: | :---: | :---: |
| `ADMIN` | ✅ | ✅ | ✅ | ✅ |
| `AUDITOR` | ✅ (Read) | ❌ | ❌ | ✅ |
| `USER` | ✅ (ตามสิทธิ์) | ❌ | ❌ | ❌ (`403 Forbidden`) |

## 3. ทะเบียน API Endpoints (OWASP API9:2023 Inventory)

| Method | Path | Auth / Role ขั้นต่ำ | หน้าที่ | สถานะ |
| :--- | :--- | :--- | :--- | :---: |
| `GET` | `/api/v1/health` | Public | ตรวจสอบสถานะระบบ | `ACTIVE` |
| `GET` | `/api/v1/system/blueprint` | `ADMIN` / `AUDITOR` | อ่านเอกสาร Blueprint | `ACTIVE` |
| `GET` | `/api/v1/directory/accounts` | `X-Management-API-Key` | ซิงก์บัญชีกับ Central IAM | `ACTIVE` |
