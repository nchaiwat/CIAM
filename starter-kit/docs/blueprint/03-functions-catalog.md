# 03. สารบัญโมดูลและฟังก์ชันสำคัญ (Functions & Modules Catalog)

---

## 1. Backend API Endpoints / Routers

| Module / File | Prefix | Endpoints หลัก | สิทธิ์ขั้นต่ำ | หน้าที่และ Business Rules |
| :--- | :--- | :--- | :--- | :--- |
| `[auth / sso]` | `/api/auth` | `/sso/start`, `/sso/callback`, `/sso/config`, `/sso/logout` | Public / Auth | `[รายละเอียด]` |
| `[directory]` | `/api/v1/directory` | `GET/POST /accounts`, `PATCH /accounts/{u}/status` | `X-Management-API-Key` | `[รายละเอียด (Mode A)]` |
| `[settings]` | `/api/settings` | `GET/PUT /` | Admin | `[จัดการ system_settings และ Mask Secret]` |
| `[blueprint]` | `/api/v1/system/blueprint` | `GET /`, `GET /export` | Admin / Auditor | `[อ่านและ Export เอกสาร Blueprint พร้อม Audit IP]` |

## 2. Core Services & Background Workers

| Service / Helper | ฟังก์ชันสำคัญ | อินพุต / ผลลัพธ์ | ไฟล์อ้างอิง |
| :--- | :--- | :--- | :--- |
| `[เช่น Client IP Resolver]` | `extract_client_ip()` | `X-Forwarded-For` IP แรก / `127.0.0.1 (SYSTEM)` | `[path/to/file]` |
| `[เช่น Idle Session Guard]` | `[middleware / hook]` | ตัดเซสชันตาม `ciam_idle_timeout_minutes` | `[path/to/file]` |
