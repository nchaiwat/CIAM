# Go-Live & Enterprise Compliance Checklist (Window Asia Spoke Standard v2.20.0)

ใช้ตรวจสอบความพร้อมของระบบลูกทุกตัวก่อนเปิดใช้งานจริงร่วมกับ **Central IAM Production** (`https://ciam.windowasia.com`)

---

## 1. Documentation & Governance (ต้องผ่าน 100%)
- [ ] มีไฟล์ `AGENTS.md` (และ/หรือ `.cursorrules`) ที่ Root ของ Repo พร้อมกฎ **"No Doc, No Done"**
- [ ] มีชุดเอกสาร `docs/blueprint/` ครบ 5 หมวด (`01` ถึง `05`) ตรงกับโค้ดจริงล่าสุด
- [ ] มีหน้า **System Blueprint** ภายในหน้า System Settings ที่เปิดดูและ Export `.md` ได้เฉพาะ `SUPER_ADMIN` / `ADMIN` / `AUDITOR` (ผู้ใช้ทั่วไปต้องได้ `HTTP 403`)
- [ ] **Zero Secrets Check:** ตรวจสอบแล้วว่าไม่มีรหัสผ่าน, Secret Key, API Key หรือ Token จริงใน `docs/blueprint/*.md` และ Commit History

## 2. Authentication, OIDC SSO & Break-Glass
- [ ] รองรับ OIDC Authorization Code Flow + **PKCE (S256)** และตรวจสอบ ID Token ด้วย **RS256 Public Key** จาก `/.well-known/jwks.json`
- [ ] รองรับ RFC 9700 Seamless Launch ผ่าน Endpoint เริ่มต้นของระบบลูก (เช่น `/auth/start`) เมื่อเปิดจาก CIAM Portal
- [ ] **Step 0 Guard:** เมื่อปิด SSO (`ciam_sso_enabled = false`) หรือเปิด Break-Glass (`ciam_break_glass_active = true`) Callback ต้องปฏิเสธด้วย `HTTP 503` ทันที
- [ ] บัญชีที่ถูกระงับสิทธิ์ (`is_active = false`) ไม่สามารถ Login ผ่าน SSO เข้าได้ และระบบลูกไม่เปิดสถานะกลับเป็น Active เอง
- [ ] มี Break-Glass Login Route สำหรับผู้ดูแลระบบฉุกเฉินกรณี Central IAM ไม่สามารถติดต่อได้

## 3. Bot Defense, Session & Local Password Policy
- [ ] (หากมีหน้า Login) ผ่าน 3-Layer Bot Defense: IP Rate Limit (`10 req/60s`), Honeypot (`corporate_fax`, `security_honey`), และ **Server-Signed HMAC Timing Challenge** (รองรับ Google Password Manager `autoComplete`)
- [ ] มี Idle Session Timeout ตามค่า `ciam_idle_timeout_minutes` ใน `system_settings` พร้อม Warning Countdown ก่อนตัดเซสชัน และเมื่อตัดเซสชัน **เฉพาะเซสชัน SSO** ต้องเรียก Coordinated SSO Logout (`/api/v1/oauth/logout?full_logout=1&reason=idle_timeout`) รวมถึงแนบ `prompt=login` เมื่อกด SSO หลัง Idle Timeout (v2.17.0 / v2.19.0) — ส่วนเซสชัน Local ต้องกลับ `/login?reason=idle_timeout` ของระบบลูกเท่านั้น
- [ ] **Entry-Origin-Aware Logout (v2.19.0 ข้อ 5.3 / 10.6):** บันทึก `auth_provider` + `launch_origin` ของเซสชันปัจจุบัน (ห้ามเช็กจาก `ciam_enabled`/`ciam_sub`) — Local กลับ `/login` ของ Spoke, เข้าตรงแล้วกด SSO ➔ `full_logout=1` กลับ `/login` ของ Spoke, เปิดจาก Portal (`?launch=portal`) ➔ `return_to_portal=1`
- [ ] บัญชี Local Account ทุกบัญชีบังคับความซับซ้อน 8–16 ตัวอักษร ครบ 4 ประเภท และบังคับเปลี่ยนรหัสผ่านเมื่อครบ 90 วันหรือ `must_change_password = true`

## 4. Directory Sync, Audit Trail & Zero `.env`
- [ ] ค่าเชื่อมต่อ Central IAM ทั้งหมดอ่านจากตาราง `system_settings` แบบ Dynamic (เปลี่ยน Secret / URL / Break-Glass ได้โดยไม่ต้อง Rebuild Container)
- [ ] ส่งค่า `framework_version` (`2.20.0`) กลับมายัง CIAM ใน `GET /api/v1/directory/accounts`, `/api/auth/sso/config`, หรือ `/api/v1/agent/heartbeat`
- [ ] **Admin-Only Settings Visibility (v2.20.0 ข้อ 17.1):** เมนูและ API การตั้งค่าระบบทั้งหมดซ่อนบน UI และบล็อก `403` ฝั่ง Backend สำหรับบทบาทที่ไม่ใช่ `SUPER_ADMIN` / `ADMIN`
- [ ] **Centralized Event-ID Logging (v2.20.0 ข้อ 17.2–17.3):** ส่ง Security & Audit Events พร้อมรหัส Windows-aligned Event IDs (`4624`, `4625`, `4634`, `4647`, `4719`, `4725`, `4740`, `5601`–`5603`) ขึ้นมายัง `POST /api/v1/logs/ingest` (หรือ `logs[]` ใน Mode C Heartbeat) แบบ Non-blocking พร้อม `external_event_id`
- [ ] อนุญาต CIAM Origin IP และสกัด IP แรกจาก `X-Forwarded-For` (`.split(',')[0].trim()`) รวมถึง `X-CIAM-Origin-IP`
- [ ] ตาราง `transaction_logs` มี `ip_address VARCHAR(50) NOT NULL` และบันทึก IP จริง (หรือ `127.0.0.1 (SYSTEM)`) ครบทุก Security/Setting Event

## 5. CIAM Registration & Testing
- [ ] ลงทะเบียน Client ID, Redirect URIs, Portal Launch URL และ Network Policy (`ANYWHERE` / `VPN_ONLY`) บน Central IAM `/applications` เรียบร้อย
- [ ] ทดสอบ End-to-End: Portal Launch → SSO Login → Logout กลับ `/portal`, Direct SSO Login → Logout กลับ `/login` ของ Spoke, Local Login → Logout กลับ `/login` ของ Spoke, และ 1-Click Offboarding → Re-activation ผ่านครบถ้วน
- [ ] Backend Tests และ Frontend Type-Check / Build ผ่าน 100% ก่อน Tag Release

## 6. OWASP API Security Top 10 (2023) Compliance (v2.18.0 — หมวด J)
- [ ] **API1/3/5 (BOLA/BOPLA/BFLA):** ตรวจ Ownership ระดับ Record, ใช้ Schema Allowlist (กัน Mass Assignment & Secret/Hash Leak), แยก Middleware ตาม Role ชัดเจน (`AUDITOR` เป็น Read-Only)
- [ ] **API2 (Auth & Token Hygiene):** ไม่มี Dev Auth Fallback/Bypass บน Production, ไม่รับ Token/Key ผ่าน `?token=` Query String, และหากมีข้อยกเว้นบัญชี PIN หน้างาน ต้องจำกัดเฉพาะ Role หน้างาน + Hash + Lockout + Rate Limit + Audit IP
- [ ] **API4/6 (Rate Limit & Payload Cap):** ติด Rate Limit ครอบคลุม Auth/OAuth/AI Chat/Alerts/Export และจำกัดขนาด Request Body (`413`) + Pagination Limit
- [ ] **API7/10 (SSRF & 3rd-Party Guard):** บล็อก Cloud Metadata (`169.254.0.0/16`), ปิด `follow_redirects=False` และ Validate ข้อมูลจาก External API
- [ ] **API8/9 (Prod Hardening & Inventory):** ปิด `/docs`, `/redoc`, `/openapi.json` บน Production, ตั้ง Strict CORS Allowlist (ห้าม `*` + `allow_credentials=True`), ใส่ Security Headers, ปิด Stack Trace Error 500, และลงทะเบียน API ครบถ้วนใน `docs/blueprint/04-data-and-api.md`
