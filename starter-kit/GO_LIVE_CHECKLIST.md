# Go-Live & Enterprise Compliance Checklist (Window Asia Spoke Standard v2.17.0)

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
- [ ] มี Idle Session Timeout ตามค่า `ciam_idle_timeout_minutes` ใน `system_settings` พร้อม Warning Countdown ก่อนตัดเซสชัน และเมื่อตัดเซสชันต้องเรียก Coordinated SSO Logout (`/api/v1/oauth/logout?full_logout=1&reason=idle_timeout`) รวมถึงแนบ `prompt=login` เมื่อกด SSO หลัง Idle Timeout (v2.17.0)
- [ ] บัญชี Local Account ทุกบัญชีบังคับความซับซ้อน 8–16 ตัวอักษร ครบ 4 ประเภท และบังคับเปลี่ยนรหัสผ่านเมื่อครบ 90 วันหรือ `must_change_password = true`

## 4. Directory Sync, Audit Trail & Zero `.env`
- [ ] ค่าเชื่อมต่อ Central IAM ทั้งหมดอ่านจากตาราง `system_settings` แบบ Dynamic (เปลี่ยน Secret / URL / Break-Glass ได้โดยไม่ต้อง Rebuild Container)
- [ ] ส่งค่า `framework_version` (`2.17.0`) กลับมายัง CIAM ใน `GET /api/v1/directory/accounts`, `/api/auth/sso/config`, หรือ `/api/v1/agent/heartbeat`
- [ ] อนุญาต CIAM Origin IP และสกัด IP แรกจาก `X-Forwarded-For` (`.split(',')[0].trim()`) รวมถึง `X-CIAM-Origin-IP`
- [ ] ตาราง `transaction_logs` มี `ip_address VARCHAR(50) NOT NULL` และบันทึก IP จริง (หรือ `127.0.0.1 (SYSTEM)`) ครบทุก Security/Setting Event

## 5. CIAM Registration & Testing
- [ ] ลงทะเบียน Client ID, Redirect URIs, Portal Launch URL และ Network Policy (`ANYWHERE` / `VPN_ONLY`) บน Central IAM `/applications` เรียบร้อย
- [ ] ทดสอบ End-to-End: Portal Launch → SSO Login → Logout กลับ `/portal` → 1-Click Offboarding → Re-activation ผ่านครบถ้วน
- [ ] Backend Tests และ Frontend Type-Check / Build ผ่าน 100% ก่อน Tag Release
