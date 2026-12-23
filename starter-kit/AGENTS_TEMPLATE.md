# AI Agent & Engineering Workspace Rules (AGENTS.md — Window Asia Standard)

> **คำแนะนำการติดตั้ง:** คัดลอกไฟล์นี้ไปวางที่ Root ของ Repository โดยตั้งชื่อเป็น `AGENTS.md` (และแนะนำให้คัดลอกหรืออ้างอิงใน `.cursorrules`, `CLAUDE.md`, หรือ `.github/copilot-instructions.md` เพื่อให้ AI ทุกตัวของทีมปฏิบัติตามกฎเดียวกัน)  
> **อ้างอิงมาตรฐานกลาง:** `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` (`v2.20.0`)

---

## 1. Session Startup Protocol (บังคับทุกครั้งที่เริ่ม Session)
ก่อนตอบคำถาม, ออกแบบ, หรือแก้ไขโค้ด AI Agent **ต้องเปิดอ่านไฟล์บริบทของโปรเจกต์โดยอัตโนมัติ** ทันที:
1. `docs/blueprint/01-architecture.md` — สถาปัตยกรรม พอร์ต และระบบที่พึ่งพากัน
2. `docs/blueprint/02-business-flows.md` — แผนผัง Flow การทำงานและ Security
3. `docs/blueprint/03-functions-catalog.md` — สารบัญ API, Service และ Function
4. `docs/blueprint/04-data-and-api.md` — ER Diagram, Database Tables และ RBAC Matrix
5. `docs/blueprint/05-decisions-and-gotchas.md` — การตัดสินใจเชิงสถาปัตยกรรมและข้อควรระวัง
6. `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` (หากมีการเชื่อมต่อ Central IAM / SSO / Directory / Audit Log)

---

## 2. กฎบังคับด้านสถาปัตยกรรมและความมั่นคงปลอดภัย (Non-Negotiable Rules)
1. **Zero `.env` Dependency สำหรับ Spoke Config:**
   - ค่าเชื่อมต่อ Central IAM (`ciam_base_url`, `ciam_client_id`, `ciam_client_secret`, `ciam_sso_enabled`, `ciam_break_glass_active`, `ciam_idle_timeout_minutes` ฯลฯ) ต้องเก็บและอ่านจากตารางฐานข้อมูล `system_settings` แบบ Real-time/Dynamic เพื่อให้สลับโหมด Break-Glass หรือหมุนเวียน Secret ได้ทันทีโดยไม่ต้อง Rebuild หรือแก้ไข `.env`
2. **Mandatory Audit Trail IP Logging (`transaction_logs`):**
   - ทุกเหตุการณ์ Security, Login, Setting Change, User Sync และ Action สำคัญต้องบันทึก `ip_address VARCHAR(50) NOT NULL` (สกัด Client IP จาก `X-Forwarded-For` ตัวแรกสุด → `X-Real-IP` → Remote Address หรือ `127.0.0.1 (SYSTEM)` สำหรับงาน Background) ห้ามปล่อยเป็น `NULL`
3. **OIDC PKCE + Break-Glass + Idle Timeout:**
   - ต้องรองรับ PKCE S256, ตรวจสอบ RS256 ผ่าน JWKS, มี **Step 0 Guard** ปฏิเสธ Callback (`HTTP 503`) เมื่อปิด SSO/Break-Glass, และมี Sliding Inactivity Idle Timeout ตามค่า `ciam_idle_timeout_minutes` (ระบุหน่วยเป็นนาที)
4. **3-Layer In-App Bot Defense (กรณีมีหน้า Login):**
   - ใช้ IP Rate Limiting + Honeypot (`corporate_fax`, `security_honey`) + **Server-Signed HMAC Challenge** (ห้ามนำ `Date.now()` ของ Client มาลบเวลา Server ตรงๆ เพื่อกันปัญหา Clock Skew) และใส่ `autoComplete="username"` / `autoComplete="current-password"` ในช่องจริง
5. **ISO 27001 Zero-Secrets Rule:**
   - ห้ามใส่ Secret Key, Password, Token หรือ Connection String จริงลงใน `docs/blueprint/*.md`, โค้ดตัวอย่าง หรือ Commit History เด็ดขาด
6. **OWASP API Security Top 10 (2023) Baseline (หมวด J):**
   - ห้ามมี Dev Auth Bypass/Fallback, ห้ามรับ `?token=` ใน Query String, บังคับตรวจ BOLA/BOPLA/BFLA ทุก Endpoint, ปิด `/docs`/`/openapi.json` บน Production, ห้ามตั้ง CORS `*` คู่กับ `allow_credentials=True`, บล็อก Cloud Metadata SSRF และลงทะเบียน API ใน `docs/blueprint/04-data-and-api.md`

---

## 3. ขั้นตอนหลังแก้ไขโค้ด (Post-Modification — "No Doc, No Done")
ทุกครั้งที่มีการเพิ่มฟีเจอร์, แก้ไขบั๊ก, หรือเปลี่ยน Business Logic:
1. **Verification:** รัน Unit Tests / Integration Tests ของ Backend และ Type-Check / Build ของ Frontend ให้ผ่าน 100%
2. **No Doc, No Done:** หากมีการเพิ่ม/แก้ไข API Route, Database Model, Service, Function หรือ Business Flow หลัก **ต้องอัปเดตไฟล์ที่เกี่ยวข้องใน `docs/blueprint/*.md` ให้ตรงกับโค้ดจริง 100% ก่อน `git commit`** (และตรวจสอบให้หน้า `/settings/blueprint` ของระบบอ่านไฟล์ล่าสุดได้จริง)
3. **Traceable Commit:** เขียน Commit Message แบบ Conventional Commits (`feat:`, `fix:`, `docs:`, `refactor:`) และอัปเดตเอกสาร Handover ของทีม
