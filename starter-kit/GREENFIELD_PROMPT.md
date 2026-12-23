# Greenfield Project Prompt — เริ่มโปรเจกต์ใหม่ตามมาตรฐาน Window Asia (v2.20.0)

> **วิธีใช้:** คัดลอกข้อความด้านล่างทั้งหมด ส่งให้ AI Coding Assistant ของทีม **ก่อนเริ่มสร้างโค้ดโปรเจกต์ใหม่** โดยแทนที่ค่าใน `[...]` ให้ตรงกับโปรเจกต์ของคุณ

---

```text
คุณกำลังช่วยพัฒนาโปรเจกต์ใหม่ในเครือ บริษัท วินโดว์ เอเชีย จำกัด (มหาชน)
ชื่อระบบ: [ระบุชื่อระบบ เช่น WMS / QMS / ERP-Module]
App Code: [ระบุ app_code ตัวพิมพ์เล็ก เช่น wms]
Tech Stack: [ระบุ เช่น FastAPI + Next.js หรือ Node.js Express + React]
โหมดการเชื่อมต่อ Central IAM: [เลือก Mode A: Cloud Two-Way | Mode B: On-Prem SSO-Only | Mode C: On-Prem Outbound Agent]

กรุณาอ่านไฟล์ `AGENTS.md`, `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` (v2.20.0) และเทมเพลตใน `docs/blueprint/` ก่อนลงมือเขียนโค้ด แล้ววางโครงสร้างพื้นฐานของระบบให้เป็นไปตามมาตรฐานองค์กรตั้งแต่วันแรก ดังนี้:

1. Database Standard Tables:
   - สร้างตาราง `system_settings` (เก็บ config แบบ Dynamic โดยไม่พึ่ง `.env` บน Production ตามหมวด 2.1 เช่น `ciam_base_url`, `ciam_client_id`, `ciam_client_secret`, `ciam_sso_enabled`, `ciam_break_glass_active`, `ciam_idle_timeout_minutes`, `ciam_idle_warning_seconds`)
   - สร้างตาราง `transaction_logs` ที่มีคอลัมน์ `ip_address VARCHAR(50) NOT NULL` และ Index `idx_trans_logs_ip` พร้อม Helper สกัด Client IP (`X-Forwarded-For` ตัวแรกสุด / `X-Real-IP` / `127.0.0.1 (SYSTEM)`)
   - สำหรับตารางผู้ใช้ (`users`): รองรับทั้งบัญชี AD (`use_ad_auth = true`) และบัญชีท้องถิ่น (`use_ad_auth = false`) ที่มี `password_changed_at`, `must_change_password` และบังคับ Policy รหัสผ่าน 8-16 ตัวอักษร + หมุนเวียนทุก 90 วันตามหมวด G

2. Central IAM SSO & Directory Integration (ตามโหมดที่เลือก):
   - วาง Group A (`system_settings` API + UI ที่ Mask ค่า Secret), Group B (OIDC PKCE S256 + RFC 9700 `/auth/start` & `/callback` พร้อม Step 0 Guard คืน HTTP 503 เมื่อปิด SSO/Break-Glass + ตรวจ JWT RS256 จาก JWKS ของ CIAM)
   - ถ้าเลือก Mode A: วาง Group C Directory API (`/api/v1/directory/accounts`, `PATCH .../status`) และส่ง `framework_version: "2.20.0"`
- **v2.20.0 Logging & Admin Settings:** ซ่อน/บล็อก Settings เฉพาะ `SUPER_ADMIN`/`ADMIN` และส่ง Security Events อิง Event ID (`4624`, `4625`, `4634`, `4647`, `4719`, `4725`, `4740`, `5601`–`5603`) ไปยัง CIAM `POST /api/v1/logs/ingest` (หรือ `logs[]` ใน Mode C Heartbeat)
   - ถ้าเลือก Mode C: วางสคริปต์/Worker Outbound Heartbeat Agent (Group D) และปุ่ม Immediate Sync ในหน้า Settings

3. Security & Session Standards (หมวด F, G, H, J — OWASP API Top 10 2023):
   - ระบบ Entry-Origin-Aware Logout (ข้อ 5.3 / 10.6): บันทึก `auth_provider` + `launch_origin` (`?launch=portal` vs `direct`) เพื่อแยกเส้นทาง Logout: Local Login กลับ `/login` ของ Spoke, Direct SSO เรียก `full_logout=1` กลับ `/login` ของ Spoke, Portal Launch เรียก `return_to_portal=1` กลับ `/portal` เฉพาะเมื่อยังมี CIAM Session
   - ระบบ Session Idle Timeout ตาม `ciam_idle_timeout_minutes` (หมวด H) พร้อม Warning Countdown Modal 60 วินาทีก่อนตัดเซสชัน และ Coordinated SSO Logout เฉพาะเซสชัน SSO (`full_logout=1&reason=idle_timeout` + `prompt=login`) ตามข้อ 14.7
   - หากระบบมีหน้า Login ของตนเอง (Break-Glass / Local Auth): ต้องติด 3-Layer Bot Defense ตามหมวด F โดย Layer 3 ใช้ Server-Signed HMAC Challenge (`GET .../login-challenge`) ห้ามลบ `Date.now()` ของ Client กับ Server ตรงๆ และต้องใส่ `autoComplete="username"` / `autoComplete="current-password"` ในช่องจริง
   - ปฏิบัติตาม OWASP API Security Top 10 (2023) หมวด J: ห้ามมี Dev Auth Bypass, บังคับ BOLA/BOPLA/BFLA ฝั่ง Server, Rate Limit ครอบคลุม Endpoint สำคัญ + Max Payload Cap, ป้องกัน SSRF, ปิด `/docs` & `/openapi.json` บน Production, Strict CORS Allowlist และ Security Headers

4. Admin-Only System Blueprint (หมวด I ข้อ 15):
   - สร้าง Backend API `GET /api/v1/system/blueprint` และ `GET /api/v1/system/blueprint/export` (เฉพาะ Admin/Auditor เท่านั้น, ผู้ใช้ทั่วไปตอบ 403, บันทึก Audit Log + IP) อ่านตรงจาก `docs/blueprint/*.md`
   - สร้างหน้า `System Blueprint` ในหน้า System Settings ของระบบที่แสดง Markdown + แผนภาพ Mermaid และ Export `.md` ได้
   - เขียนรายละเอียดจริงของโครงสร้างที่สร้างลงใน `docs/blueprint/01-architecture.md` ถึง `05-decisions-and-gotchas.md` โดยห้ามใส่ Secret, Password หรือ Token จริงลงในเอกสารเด็ดขาด

5. Verification:
   - สร้าง Unit/Integration Tests พื้นฐาน (RBAC, Bot Defense Challenge, Audit IP, SSO Guard) และรัน Test + Type-check ให้ผ่าน 100% ก่อนจบงาน
```
