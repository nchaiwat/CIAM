# ข้อกำหนดมาตรฐานกลาง: การเชื่อมต่อระบบลูกกับ Central IAM ผ่าน System Settings & Transaction Logs
**Standard Specification:** Enterprise Central IAM Integration for Spoke Applications  
**Current Version:** 2.20.0 (Admin-Only Settings, Windows-Aligned Event IDs, Centralized Spoke Log Ingestion & External SIEM Forwarding)  
**Effective Date:** 23 ธันวาคม 2026 (23/12/2026)  
**Organization:** บริษัท วินโดว์ เอเชีย จำกัด (มหาชน) (Window Asia Public Company Limited)  
**Target Systems:** IRM, QMS, QOL (QT-Online), PettyCash, APEX, FleetSys, SAP B1 Service, MTPulse, ระบบงาน On-Premise ในโรงงาน และระบบงานทั้งหมดที่จะพัฒนาขึ้นใหม่  
**Compliance:** ISO 27001 (A.9.4.2) / NIST SP 800-63B / OWASP API Security Top 10 (2023) / OWASP Session Management / OpenID Connect (OIDC) / OAuth 2.0 with PKCE (RFC 7636) / OAuth 2.0 Security BCP (RFC 9700) / Model Context Protocol (MCP)

---

## 0. ประวัติการแก้ไขเอกสารและบันทึกการเปลี่ยนแปลง (Document Revision History & Changelog)

ตารางบันทึกประวัติการปรับปรุงข้อกำหนดมาตรฐาน เพื่อให้ทีมพัฒนาทุกระบบ (Spoke Teams) สามารถตรวจสอบย้อนกลับและทราบความแตกต่างของข้อกำหนดในแต่ละเวอร์ชันตามมาตรฐาน ISO 27001:

| เวอร์ชัน (Version) | วันที่มีผล (Date) | สถานะ (Status) | สรุปรายการปรับปรุงจากเวอร์ชันก่อนหน้า (Change Summary & Key Differences) |
| :---: | :---: | :---: | :--- |
| **v2.20.0** | 23/12/2026 | **Current Active** | • **หมวด K (ข้อ 17): Admin-Only Settings Visibility, Standard Event ID Taxonomy, Centralized Spoke Log Ingestion & External SIEM Interoperability:**<br/>1) **Strict Admin-Only Settings Visibility & RBAC (ข้อ 17.1):** เมนูและ API การตั้งค่าระบบทั้งหมด (`System Settings` / `AI` / `SIEM` / `Sync` / `AD Cluster` / `Web Push Config` / `Daily Digest`) **ต้องมองเห็นและเข้าถึงได้เฉพาะ `SUPER_ADMIN` และ `ADMIN` เท่านั้น** (ซ่อนเมนูบน UI และตอบ `403 Forbidden` ฝั่ง Backend สำหรับ `IT_HELPDESK`, `AUDITOR`, `USER`)<br/>2) **Standard Windows-Aligned Numeric Event ID Taxonomy (ข้อ 17.2):** กำหนดรหัสเหตุการณ์มาตรฐานแบบตัวเลขอิง **Microsoft Windows Security Event IDs** (`4624` Login Success, `4625` Login Failed, `4634` Logoff, `4647` Idle Timeout, `4648` SSO/OIDC, `4719` Policy/Setting Changed, `4720`–`4740` Identity & Lockout) พร้อมรหัส CIAM `5101`–`5603` เพื่อการกรองและการเชื่อมโยงข้ามระบบ<br/>3) **Centralized Spoke-to-CIAM Log Ingestion (ข้อ 17.3):** เปิด Endpoint กลาง `POST /api/v1/logs/ingest` (Mode A/B/C) และรองรับ `logs[]` ใน `POST /api/v1/agent/heartbeat` (Mode C) พร้อม Idempotency (`external_event_id`), Rate Limit (`120/min`), และ Automatic Secret Redaction<br/>4) **Standard External SIEM Forwarding (ข้อ 17.4):** Central IAM รองรับการส่งต่อ Log (ทั้ง CIAM และ Spoke) แบบ Real-time Non-blocking ไปยังระบบ Log ภายนอกด้วยมาตรฐาน **Syslog RFC 5424 (UDP/TCP/TLS)**, **CEF**, **ECS 8.11 JSON**, และ **Splunk HEC** รวมถึง Export `CSV` / `JSON (ECS)` / `CEF`<br/>5) **Expandable Audit Log Explorer & Handshake:** อัปเกรดหน้า `/audit-logs` เป็นตารางแบบคลิกขยายแถว (Expandable Drawer) แยก Filter ตาม **Source App**, **Event ID**, **Category**, **Severity** และอัปเดต `"framework_version": "2.20.0"` |
| **v2.19.0** | 14/12/2026 | Superseded | • **Entry-Origin-Aware Logout & Strict Local Logout Isolation (หมวด 5.3, 10.6, 14.3, 14.6.1, 14.7):**<br/>1) **Strict Local Logout Isolation:** เมื่อผู้ใช้ล็อกอินเข้า Spoke App ด้วยบัญชี Local / Break-Glass ตรงๆ (`auth_provider = "local"`) ทั้งการกด Logout เองและ Idle Timeout **ต้องกลับไปยังหน้า `/login` ของ Spoke App เท่านั้น** ห้ามเด้งไป Central IAM Portal (`/portal`) หรือผ่าน `/api/v1/oauth/logout` เด็ดขาด (ห้ามเช็คจาก `ciam_enabled`, `user.ciam_sub`, `is_ad_user`, หรือใช้ `else -> ciamPortalUrl`)<br/>2) **Entry-Origin-Aware SSO Logout (`?launch=portal` & `return_to_portal=1`):** แยกต้นทางการเข้าสู่ระบบเป็น 3 กรณีชัดเจน ได้แก่ (ก) Local Login ➔ กลับ Spoke `/login`, (ข) เข้า Spoke ตรงๆ แล้วกดปุ่ม SSO (`launch_origin = "direct"`) ➔ เมื่อ Logout เรียก `/api/v1/oauth/logout?full_logout=1&post_logout_redirect_uri=<spoke_/login>` เพื่อล้าง CIAM Session แล้วกลับมาหยุดที่ `/login` ของ Spoke (ไม่เด้งเข้า `/portal`), (ค) เปิดจาก Central IAM Portal (`/portal` ที่แนบ `?launch=portal` มาให้อัตโนมัติ, `launch_origin = "portal"`) ➔ เมื่อ Manual Logout เรียก `/api/v1/oauth/logout?return_to_portal=1&post_logout_redirect_uri=<spoke_/login>` ให้กลับ `/portal` เฉพาะเมื่อยังมี CIAM Session อยู่จริงเท่านั้น (ถ้าไม่มี CIAM Session จะกลับไป `/login` ของ Spoke)<br/>3) **Open Redirect Protection:** `/api/v1/oauth/logout` ตรวจสอบ `post_logout_redirect_uri` กับ Origin ของ Spoke ที่ลงทะเบียนไว้ใน Central IAM<br/>4) **Framework Compliance Handshake:** อัปเดตค่า `"framework_version": "2.19.0"` |
| **v2.18.0** | 14/12/2026 | Superseded | • **หมวด J (ข้อ 16): OWASP API Security Top 10 (2023) Compliance & ThaiCERT Advisory Baseline:**<br/>1) **Object / Property / Function Authorization (API1, API3, API5):** บังคับตรวจ Ownership ระดับ Record, ใช้ Schema Allowlist ทั้งขาเข้า/ขาออก (ห้าม Mass Assignment และห้ามหลุด Hash/Secret), แยก Middleware ตาม Role ชัดเจน (`SUPER_ADMIN`, `ADMIN`, `IT_HELPDESK`, `AUDITOR` Read-Only, `USER`) และห้ามมี Dev Auth Bypass/Fallback บน Production เด็ดขาด<br/>2) **Authentication, Token Hygiene & Operational PIN Exception (API2):** ห้ามรับ Token/Key ผ่าน URL Query String (`?token=`), ใช้ Constant-time comparison สำหรับ Secret, และกำหนดเกราะป้องกันบังคับสำหรับบัญชีหน้างาน/คนขับรถที่ใช้ PIN (เฉพาะ Role หน้างานเท่านั้น + `bcrypt`/`argon2` + Lockout + Rate Limit + Audit IP)<br/>3) **Global & Cost-Sensitive Rate Limiting & Payload Caps (API4, API6):** ขยาย Rate Limit จากหน้า Login ไปยัง Endpoint SSO, AI Copilot (`/chat`), การแจ้งเตือน/ส่งอีเมล, และ Export พร้อมกำหนด Max Payload Size และ Pagination Limit สูงสุด<br/>4) **SSRF & Third-Party API Guard (API7, API10):** บล็อก Cloud Metadata (`169.254.169.254`), บังคับ Domain Allowlist สำหรับบริการภายนอก/Web Push, ปิด `follow_redirects`, และกำหนด Timeout<br/>5) **Production Hardening & Mandatory API Inventory (API8, API9):** ปิด Swagger/OpenAPI (`/docs`, `/redoc`, `/openapi.json`) จากอินเทอร์เน็ตสาธารณะบน Production, ห้ามตั้ง CORS `*` คู่กับ `allow_credentials=True`, ใส่ Security Headers, ปิด Stack Trace ใน Error 500, และบังคับจัดทำทะเบียน API (`ACTIVE`/`DEPRECATED`) ใน `docs/blueprint/04-data-and-api.md`<br/>6) **Framework Compliance Handshake:** อัปเดตค่า `"framework_version": "2.18.0"` |
| **v2.17.0** | 09/12/2026 | Superseded | • **Zero-Trust Cross-App Idle Timeout Enforcement & Coordinated SSO Logout (หมวด H ข้อ 14.3, 14.6.1, 14.7):** ปิดช่องโหว่กรณีผู้ใช้งานปล่อย Spoke App จนครบ Idle Timeout แล้วกดปุ่ม SSO หรือย้อนกลับ CIAM Portal แล้วกลับเข้าใช้งานต่อได้โดยไม่ต้องกรอกรหัสผ่านใหม่ โดยกำหนดให้:<br/>1) **Coordinated SSO Logout on Idle Timeout:** เมื่อ Spoke App ตัดเซสชันจาก Idle Timeout ต้องล้าง Session/Token ภายในแอป **และ** นำทางผ่าน `GET {ciam_base_url}/api/v1/oauth/logout?full_logout=1&reason=idle_timeout&post_logout_redirect_uri=<encoded_spoke_login_url>` เพื่อล้าง/เพิกถอน Session กลางที่ Central IAM ทันที<br/>2) **Mandatory `prompt=login` on Idle Re-Login:** หน้า Login ของ Spoke App ที่มี `?reason=idle_timeout` เมื่อผู้ใช้กดปุ่ม **เข้าสู่ระบบด้วย Window Asia SSO** ต้องแนบ `&prompt=login&reason=idle_timeout` ไปที่ `/oauth/authorize` เพื่อให้ CIAM บังคับกรอกรหัสผ่านใหม่เสมอ (ห้ามทำ Seamless SSO อัตโนมัติ)<br/>3) **CIAM Strict 30-Min Idle & Server-Side Revocation:** Central IAM บังคับตรวจ Idle Timeout ทั้งฝั่ง Client และ Server (`last_activity_at`, `POST /api/v1/auth/logout`) โดยไม่หยุดนับเวลาข้ามแอป และรองรับ `prompt=login` / `max_age` ตามมาตรฐาน OIDC Core<br/>4) **Framework Compliance Handshake:** อัปเดตค่า `"framework_version": "2.17.0"` |
| **v2.16.0** | 02/12/2026 | Superseded | • **Clock-Skew-Proof Bot Timing Guard & Password Manager Compatibility (หมวด F.4, F.5):** อัปเกรด Layer 3 Submission Velocity Guard จากการนำเวลา `Date.now()` ฝั่ง Client มาลบเวลากับ Server โดยตรง มาใช้ **Server-Signed HMAC Challenge (`GET /api/v1/auth/login-challenge`)** ที่เปรียบเทียบเฉพาะเวลาฝั่ง Server (`server_now - signed_server_ts >= 350ms`) ตัดปัญหา Clock Skew และเปิดแท็บค้างเกิน 24 ชม. พร้อมกำหนด `autoComplete="username"` / `autoComplete="current-password"` ให้รองรับ Google Password Manager สมบูรณ์<br/>• **Mandatory In-App System Blueprint & AI Docs-as-Code Standard (หมวด I ข้อ 15):** กำหนดให้ทุกระบบงานมีชุดเอกสาร `docs/blueprint/*.md` (5 หมวด + Mermaid Diagrams + Zero Secrets) พร้อม Admin-Only API `GET /api/v1/system/blueprint`, หน้า **System Blueprint** ในหน้า System Settings และไฟล์กฎ `AGENTS.md` บังคับให้ AI ของทีม Dev สร้าง/อัปเดตเอกสารอัตโนมัติทุกครั้งที่แก้โค้ด |
| **v2.15.0** | 19/11/2026 | Superseded | • **Configurable Per-Application Idle Timeout (หมวด H, 14.1, 14.2):** ปรับปรุงมาตรฐานการตัดเซสชันเมื่อไม่มีการใช้งาน (Inactivity / Idle Timeout) ให้แต่ละระบบลูกสามารถกำหนดระยะเวลาได้อย่างอิสระตามความเหมาะสมของลักษณะงานและความเสี่ยง (Risk Profile) เช่น 30, 60, 120 นาที (ระบุหน่วยเป็น "นาที" เสมอ) โดยสามารถกำหนดค่าผ่านหน้า Setting ของ Spoke App (ตาราง `system_settings` คีย์ `ciam_idle_timeout_minutes`) หรือกำหนดจากศูนย์กลางผ่านหน้า Application Management บน Central IAM (ฟิลด์ `idle_timeout_minutes`) พร้อมระบบแจ้งเตือน Warning Countdown Modal ล่วงหน้า 60 วินาทีก่อนตัดเซสชัน<br/>• **Mandatory Audit Trail Transaction IP Logging (Section 2.2, Section 4):** บังคับให้ตาราง `transaction_logs` ของระบบลูกทุกระบบต้องมีคอลัมน์ `ip_address VARCHAR(50) NOT NULL` พร้อม Index `idx_trans_logs_ip` และใน Log Matrix ทุก Event ต้องบันทึก IP Address จริงของ Client (สกัดจาก Header `X-Forwarded-For` ตัวแรกสุด หรือ `X-Real-IP`) เสมอ สำหรับการทำงานอัตโนมัติของระบบ (System Background Job) ให้บันทึกเป็น `127.0.0.1 (SYSTEM)` ห้ามปล่อยเป็น NULL หรือเว้นว่าง เพื่อให้สอดคล้องตามข้อกำหนด ISO 27001 และ พ.ร.บ. คอมพิวเตอร์ฯ |
| **v2.14.0** | 19/11/2026 | Superseded | • **หมวด H (ข้อกำหนดที่ 14): Enterprise 30-Minute Idle Session Timeout & Invalidation Framework Standard (มาตรฐานความปลอดภัยการจัดการเซสชันและการตัดเซสชันเมื่อไม่มีการใช้งาน 30 นาที สำหรับระบบลูก):**<br/>1) **Mandatory 30-Minute Inactivity Limit:** ตามมาตรฐาน ISO 27001 Control A.9.4.2 และ NIST SP 800-63B กำหนดให้ทุกระบบลูกต้องมีกลไกตรวจจับการไม่มีการใช้งาน (Idle / Inactivity Timeout) ไม่เกิน 30 นาที (1,800 วินาที) หากผู้ใช้งานเปิดหน้าจอทิ้งไว้เกิน 30 นาที ระบบต้องตัดเซสชัน (Invalidate Session / Clear Token & Cookie) และบังคับออกจากระบบไปยังหน้า Login ทันที<br/>2) **Dual-Timer Session Architecture:** แยกการจัดการเวลาเซสชันเป็น 2 รูปแบบควบคู่กัน: Hard Limit สูงสุด 8 ชั่วโมง (`ciam_session_ttl_minutes = 480`) และ Sliding Inactivity Limit 30 นาที (`ciam_idle_timeout_minutes = 30`)<br/>3) **Dynamic Settings Configuration:** บันทึกค่า `ciam_idle_timeout_minutes: 30` และ `ciam_idle_warning_seconds: 60` ลงตาราง `system_settings` (Zero `.env` Dependency)<br/>4) **Full-Stack Execution & Warning Modal:** ฝั่ง Frontend มี Event Listener ดักจับ User Activity พร้อมแสดง Warning Modal นับถอยหลัง 60 วินาทีที่นาทีที่ 29 และฝั่ง Backend มี Session Middleware ตรวจสอบ `last_activity_at` ทุกคำขอ ป้องกันการปิดฝาเครื่องหรือทิ้งแท็บเบราว์เซอร์ไว้<br/>5) **Ready-to-Use Framework Implementation:** โค้ดตัวอย่างสำเร็จรูป React Hook (`useIdleTimeout`), Python FastAPI Middleware (`IdleTimeoutMiddleware`), Node.js Express Guard (`idleTimeoutGuard`) และการบันทึก `transaction_logs` หมวด `session_idle_timeout` |
| **v2.13.0** | 18/11/2026 | Superseded | • **One-Way Active Directory, Local Account Initial Password, Real DB Persistence & Framework Version Handshake (หมวด B.1, C.1, C.2, C.4, D.2, D.5, 10.1, 10.2):**<br/>1) **One-Way AD Enforcement:** Central IAM ไม่สร้างบัญชีขึ้นบน Active Directory (AD เป็นแหล่งข้อมูลหลักแบบทางเดียว) พนักงาน AD ต้องสร้างบน AD ก่อน แล้ว CIAM จึงนำบัญชีมาจ่ายสิทธิ์เข้า Spoke App หรือหากสร้างที่หน้า Spoke App และติ๊ก `use_ad_auth: true` ระบบจะจับคู่เข้ากับตัวตน AD ให้อัตโนมัติตอน Sync<br/>2) **Local Account Password Provisioning (`password`, `must_change_password`):** เมื่อ CIAM สร้างบัญชี Local Account (`use_ad_auth: false`) พร้อมมอบสิทธิ์ให้ Spoke App CIAM จะแนบฟิลด์ `password` และ `must_change_password` ไปใน Payload `POST /api/v1/directory/accounts` เพื่อให้ Spoke App นำไป Hash ด้วย `bcrypt` ลงฐานข้อมูล (รองรับการ Login ตรงที่ Spoke App คู่กับ SSO)<br/>3) **Strict Real DB Persistence (ห้ามใช้ Mock/Stub Response):** ระบบลูก Mode A ต้องทำการ `INSERT`/`UPSERT` ลงตาราง `users` และ `COMMIT` จริงก่อนตอบ `201 Created` (รองรับ Endpoint `/api/v1/directory/accounts` และ Fallback `/api/directory/accounts`) รวมถึงปรับ `ciam_agent.py` (Mode C) ให้ประมวลผล `PROVISION_USER` และ `assigned_accounts` (พร้อม `use_ad_auth`) สำหรับทั้งบัญชี AD และ Local Account ครบถ้วน<br/>4) **Framework Version Compliance Handshake (`framework_version`):** ทุกระบบลูกต้องส่งฟิลด์ `"framework_version": "2.13.0"` กลับมายัง CIAM ใน `GET /api/v1/directory/accounts` (หรือ Header `X-CIAM-Framework-Version`), `GET /api/auth/sso/config`, และ `POST /api/v1/agent/heartbeat` เพื่อให้ CIAM ตรวจสอบและแสดงเวอร์ชันปัจจุบันของแต่ละแอปบนหน้า `/applications` ได้แบบเรียลไทม์<br/>5) **Complete 4-Case Login Matrix (หมวด C.4):** ระบุแนวทาง Login ผ่าน SSO และ Login ตรงบน Spoke App สำหรับทั้งบัญชีที่สร้างจาก CIAM และบัญชีที่สร้างจาก Spoke App โดยตรง |
| **v2.12.0** | 12/11/2026 | Superseded | • **หมวด G (ข้อกำหนดที่ 13): Enterprise Local Password Policy & 90-Day Rotation Framework Standard (มาตรฐานความปลอดภัยรหัสผ่านบัญชีท้องถิ่น และการบังคับเปลี่ยนรหัสผ่านทุก 90 วัน สำหรับระบบลูก):**<br/>1) **90-Day Forced Password Rotation:** บัญชีท้องถิ่น (Local Accounts), บัญชีฉุกเฉิน (Break-Glass Local Admin), และบัญชีเฉพาะระบบที่ไม่ได้ยืนยันตัวตนผ่าน Active Directory ในระบบลูกทุกระบบ ต้องมีคอลัมน์ `password_changed_at` และมีกลไกบังคับเปลี่ยนรหัสผ่านทุกๆ 90 วันโดยเด็ดขาด<br/>2) **Strict Password Complexity Requirements:** ความยาว 8 - 16 ตัวอักษร, มีตัวพิมพ์ใหญ่ (A-Z) &ge; 1, ตัวพิมพ์เล็ก (a-z) &ge; 1, ตัวเลข (0-9) &ge; 1, อักขระพิเศษ (!@#$%^&*...) &ge; 1 และห้ามมี Username ปะปนอยู่ในรหัสผ่าน<br/>3) **Forced Password Change Interception:** เมื่อรหัสผ่านครบ 90 วัน หรือ `must_change_password = true` ระบบลูกต้องบล็อกการเข้าสู่หน้าระบบงาน และบังคับเปิด Modal เปลี่ยนรหัสผ่านทันที (ห้ามข้าม)<br/>4) **Ready-to-Use Framework Implementation:** โค้ดตัวอย่างสำเร็จรูปสำหรับ Python (FastAPI/SQLAlchemy), Node.js (Express/TypeScript), PHP (PDO/Native) และ React Form |
| **v2.11.0** | 10/11/2026 | Superseded | • **หมวด D.7: มาตรฐานการแบ่งแยกระบบ Direct Infra vs SSO Spoke, สิทธิ์ต่ำสุด (Least Privilege), การเทียบเวลา (Timestamp Reconciliation) และการล็อคสิทธิ์เด็ดขาด (CIAM Authority Lock):**<br/>1) **Direct Infrastructure Isolation:** แยกความแตกต่างระหว่างระบบโครงสร้างพื้นฐานระดับ Network/Directory (pfSense, M365, SAP B1, AD) ที่เป็น Read-Only Inventory กับระบบลูก SSO แบบสมบูรณ์ (IRM, QMS, MTPulse) อย่างเด็ดขาด โดยระบบ Direct Infra จะไม่มีสถานะ `WAIT` (`PENDING_PROVISION`) ค้าง หากไม่พบบัญชีในระบบจริงจะถูกตัดออกจากรายการทันที<br/>2) **Least Privilege Auto-Provisioning:** การสร้างบัญชีผู้ใช้ใหม่จาก CIAM หรือเมื่อระบบลูกดึงบัญชีไปสร้าง ต้องกำหนดสิทธิ์เริ่มต้นเป็นบทบาทต่ำสุดเสมอ (`Standard User` / `Viewer`) ตาม `ciam_auto_provision_group` ห้ามตั้งสิทธิ์ Admin โดยพลการ<br/>3) **Timestamp Reconciliation:** ใช้เวลาการเปลี่ยนแปลงล่าสุด (`status_updated_at` เทียบกับ `spoke_status_updated_at`) เป็นเกณฑ์ตัดสินสถานะจริง (Latest Update Wins)<br/>4) **CIAM Authority Lock Standard (`is_status_locked`):** แอดมิน CIAM สามารถกดล็อคสิทธิ์เด็ดขาดเพื่อตรึงสถานะ ป้องกันไม่ให้ระบบลูกส่งสถานะมาทับหรือเปิดใช้งานคืนโดยพลการ |
| **v2.10.0** | 09/11/2026 | Superseded | • **หมวด F: Enterprise In-App Bot Defense & Anti-Brute-Force Framework Standard:** กำหนดมาตรฐานการป้องกันบอทและ Brute-Force ภายในแอปพลิเคชัน 3 ชั้น (3-Layer Defense) สำหรับ Spoke ทุกระบบ ได้แก่ 1) Sliding-Window IP Rate Limiting 10 req/min, 2) Decoy Honeypot Trap ฟิลด์หลอก `corporate_fax` / `security_honey`, 3) Form Submission Velocity & Timing Guard (< 400ms rejection) เพื่อความปลอดภัยสูงสุดโดยไม่ต้องพึ่งพาบริการภายนอกหรือย้าย DNS |
| **v2.9.0** | 22/10/2026 | Superseded | • **หมวด D.6: True 2-Way Bi-directional Status Sync & Origin Tracking (มาตรฐานการซิงก์สถานะสองทางแบบใครเริ่มก่อนมีผลทันที):** กำหนดให้การเปลี่ยนแปลงสถานะบัญชี (เปิดใช้งาน / ระงับสิทธิ์) ที่เริ่มต้นจากฝั่งใด (ไม่ว่าจะเริ่มที่หน้าเว็บ CIAM หรือเริ่มที่หลังบ้านของ App Client) ต้องส่งผลไปยังอีกฝั่งโดยตรง (First-Action Wins with Origin Tracking)<br/>• **Status Origin Tracking (`status_origin`, `status_updated_at`, `status_reason`):** ระบบ CIAM จะบันทึกที่มาของการเปลี่ยนสถานะอย่างโปร่งใส (`CIAM_ADMIN`, `SPOKE_APP`, `AD_INHERITED`) หากระบบลูกส่งสถานะ Inactive มา CIAM จะยอมรับสถานะและไม่ส่งคำสั่ง `PROVISION_USER` หรือ `ENABLE_USER` ไปบังคับเปิดคืนให้ Spoke โดยเด็ดขาด<br/>• **Account Preservation (No Blind Deletion):** ป้องกันปัญหาบัญชีหาย โดยกำหนดให้ CIAM ไม่ลบการผูกสิทธิ์ (`AppAccountMapping`) ที่สร้างจากระบบกลางทิ้งแบบเงียบๆ หาก Spoke ยังไม่ได้สร้างในระบบตนเอง ให้คงสถานะเป็น `PENDING_PROVISION` เพื่อรอการซิงก์<br/>• **SSO Callback Inactive Guard (หมวด B.3):** กำหนดให้ Spoke ตรวจสอบสถานะบัญชีในระบบตนเอง หากบัญชีถูกระงับสิทธิ์จากฝั่ง Spoke เอง หรือถูกระงับสิทธิ์จาก CIAM ต้องปฏิเสธการล็อกอิน และห้ามปลดล็อก Active คืนอัตโนมัติเด็ดขาด |
| **v2.8.0** | 17/10/2026 | Superseded | • **หมวด E: ข้อกำหนดมาตรฐาน In-App AI Copilot & MCP Tools ประจำระบบลูก (Spoke AI Assistant & Dynamic Settings Standard):** กำหนดมาตรฐานสำหรับ Spoke Application ที่ต้องการมีหน้าต่างแชท AI ประจำระบบของตนเอง ให้จัดเก็บการตั้งค่าแบบไดนามิกลงในตาราง `system_settings` (`ai_copilot_enabled`, `ai_provider`, `ai_api_key`, `ai_model`, `ai_system_prompt`) และบังคับให้ปิดการแสดงผลหน้า Chat หรือ Floating Widget อัตโนมัติเมื่อ `ai_copilot_enabled: false` หรือยังไม่ได้ระบุ API Key เพื่อความปลอดภัยและประหยัดค่าใช้จ่าย<br/>• **Model Context Protocol (MCP) Integration:** กำหนดแนวทางให้ AI ประจำ Spoke สามารถเรียกใช้งาน Central IAM Core MCP Server (Remote SSE over HTTPS via Bearer token) เพื่อตรวจเช็คความปลอดภัยของบัญชีผู้ใช้ และอนุญาตให้ Spoke พัฒนา MCP Tools ประจำระบบของตนเองได้ |
| **v2.7.0** | 08/10/2026 | Superseded | • **Mode C Two-Way Directory Reconciliation & Auto-Provisioning (หมวด D.2, D.4):** กำหนดให้การเชื่อมต่อ Mode C เป็นแบบ Two-Way Reconciliation อย่างแท้จริง โดยเมื่อ Spoke ส่ง Heartbeat / Full Sync ขึ้นมา CIAM จะเปรียบเทียบกับบัญชีที่ได้รับสิทธิ์ใน CIAM (`AppAccountMapping`). หาก CIAM มีบัญชีใหม่ที่ Spoke ยังไม่มี CIAM จะส่ง `assigned_accounts` และคำสั่ง `PROVISION_USER` กลับไปเพื่อให้ Spoke สร้างบัญชีใน Local Database ทันที (Role เริ่มต้นตาม `ciam_auto_provision_group`, `is_active: true`) และส่งคำสั่ง `DISABLE_USER` หากถูกระงับสิทธิ์ ทำให้จำนวนและสถานะตรงกัน 100% โดยไม่ต้องรอ User ล็อกอิน<br/>• **Mandatory Spoke Mode C Immediate Sync Button (หมวด D.4, 5.1):** ข้อบังคับสำหรับ Spoke Mode C ต้องมีปุ่ม **`[ ⚡ ซิงก์บัญชีผู้ใช้กับ CIAM ทันที ]` (Immediate Account Sync)** บนหน้าจอ System Setting เพื่อให้ Admin สั่งแลกเปลี่ยนข้อมูลและปรับยอดจำนวนบัญชีรวมถึงสถานะ Active/Inactive ให้ตรงกันได้แบบเรียลไทม์โดยไม่ต้องรอรอบเวลา 120 วินาที<br/>• **RFC 9700 Seamless SSO Bounce Standard (หมวด B.3):** กำหนดมาตรฐานการเปิดใช้งานจาก Employee Portal ผ่าน SSO Start Endpoint (`/auth/start`) เพื่อให้ Spoke ผูก Client State & PKCE กับเบราว์เซอร์ได้สมบูรณ์ 100% ตามคำแนะนำ RFC 9700 |
| **v2.6.0** | 07/10/2026 | Superseded | • **RFC 9700 Seamless SSO Bounce Standard (หมวด B.3):** กำหนดมาตรฐานการเปิดใช้งานจาก Employee Portal ผ่าน SSO Start Endpoint (`/auth/start`)<br/>• **Architecture Equivalence Principles (หมวด 1.4):** บรรจุหลักการยอมรับสถาปัตยกรรมภายในที่เทียบเท่า<br/>• **Mode C Full Sync Trigger Protocol (หมวด D.2):** เพิ่มคำสั่ง `REQUEST_FULL_SYNC` ใน Heartbeat Command Queue |
| **v2.5.0** | 07/10/2026 | Superseded | • **Dual-Mode SSO & Portal Launch Support:** เพิ่มข้อกำหนดการรองรับการเปิดจาก Portal และข้อกำหนดความปลอดภัยของ Callback |
| **v2.4.0** | 05/10/2026 | Superseded | • **Mode C Outbound Agent Specification:** เพิ่มมาตรฐาน Reverse Heartbeat & Command Pull (`POST /api/v1/agent/heartbeat`) สำหรับระบบ On-Premise ที่ไม่มี Inbound Public Port |
| **v2.3.0** | 03/10/2026 | Superseded | • **Zero-Trust Network Policy:** กำหนดมาตรฐานการจำกัดการเข้าถึงผ่าน VPN (`VPN_ONLY`, `HIDE`, `LOCK_WITH_BANNER`) พร้อมระบุ Corporate Subnets |
| **v2.2.0** | 01/10/2026 | Superseded | • **Local Account Management:** รองรับบัญชีที่ไม่ใช่ Active Directory ผ่านฟิลด์ `use_ad_auth: false` |
| **v2.1.0** | 28/09/2026 | Superseded | • **Break-Glass Emergency Switch:** กำหนดมาตรฐานโหมดปลดระบบฉุกเฉินระดับ ISO 27001 ให้สลับไปใช้ Direct AD Gateway หรือ Local Credential |
| **v2.0.0** | 25/09/2026 | Superseded | • **OIDC PKCE S256 & Asymmetric RS256 Verification:** ยกระดับความปลอดภัยการยืนยันตัวตนด้วย Asymmetric RS256 Public Key ผ่าน JWKS |
| **v1.0.0** | 15/09/2026 | Superseded | • ร่างข้อกำหนดการเชื่อมต่อระบบลูกเวอร์ชันแรก (REST M2M API, Two-Way Directory Sync และ System Settings) |

---

## 1. บทนำและหลักการออกแบบ (Architecture Principles)

เอกสารฉบับนี้กำหนดมาตรฐานการเชื่อมต่อระบบสารสนเทศภายในเครือบริษัท วินโดว์ เอเชีย จำกัด (มหาชน) ทั้งหมด เข้ากับระบบพิสูจน์ตัวตนกลาง **Window Asia Central IAM** เพื่อให้ทุกระบบย่อย (Spoke Applications) มีโครงสร้าง API, สถาปัตยกรรมการจัดเก็บการตั้งค่า และรูปแบบการบันทึก Audit Log เป็น **Template มาตรฐานเดียวกัน 100%**

### 1.1 รูปแบบสภาพแวดล้อมระบบและการเชื่อมต่อเครือข่าย (Deployment Topologies)
Central IAM รองรับสภาพแวดล้อมระบบลูกทั้ง Cloud และ On-Premise โดยแบ่งการเชื่อมต่อเป็น **3 รูปแบบหลัก** ที่ Developer ต้องเลือกใช้ให้ตรงกับระบบของตนเอง:

| มิติการพิจารณา | 🌐 Mode A: Cloud Two-Way (เช่น IRM, QMS) | 🏢 Mode B: On-Premise SSO-Only (ระบบทั่วไป) | 🚀 Mode C: On-Prem Outbound Agent (แนะนำสำหรับ On-Prem) |
| :--- | :--- | :--- | :--- |
| **ตำแหน่งติดตั้ง** | Hostinger, AWS, GCP หรือ Public Cloud | สำนักงานใหญ่ / ในโรงงาน / Local Private Network | สำนักงานใหญ่ / เครื่องในโรงงาน / Local Private Network |
| **การเข้าถึงจากภายนอก** | มี Public Domain / IP เข้าถึงได้จากอินเทอร์เน็ต | **ไม่มี Inbound Tunnel จากภายนอก** (Private IP/Local) | **ไม่มี Inbound Tunnel จากภายนอก** (Private IP/Local) |
| **พอร์ต Inbound ขาเข้า** | ต้องเปิด Inbound HTTPS (Port 443) ให้ CIAM ยิงเข้ามาได้ | **❌ ไม่ต้องเปิด Inbound Port ใดๆ จากภายนอก** | **❌ ไม่ต้องเปิด Inbound Port ใดๆ จากภายนอก** |
| **พอร์ต Outbound ขาออก** | HTTPS (Port 443) ออกอินเทอร์เน็ต | HTTPS (Port 443) ออกอินเทอร์เน็ตเพื่อแลก Token | HTTPS (Port 443) ออกอินเทอร์เน็ตเพื่อแลก Token และยิง Heartbeat |
| **การจัดการบัญชีผู้ใช้** | CIAM กวาด Directory Sync และสั่ง 1-Click Offboard ตรง | Just-In-Time (JIT) Provisioning เมื่อ User ล็อกอินครั้งแรก | **Two-Way Reconciliation (CIAM ส่งบัญชีที่เพิ่มขึ้นไปให้ Spoke สร้างทันที + กวาด Sync + 1-Click Offboard)** |
| **ตรวจสถานะ Online/Offline** | CIAM ยิง Ping Inbound ตรง | ระบบมองเป็น Client Mode (พร้อมรับ SSO เสมอ) | **มี Heartbeat แท้จริง** (ถ้าไม่ส่งตามเวลาระบบจะปรับเป็น Offline) |
| **ความซับซ้อนฝั่ง Dev** | ทำ Endpoint กลุ่ม A, B, C | ทำ Endpoint กลุ่ม A, B (ไม่ต้องเขียน Background Service) | ทำกลุ่ม A, B + รันสคริปต์ **Agent เล็กๆ ยิง Heartbeat (กลุ่ม D)** + ปุ่ม Sync ทันที |
| **นโยบายเครือข่ายบน CIAM** | `network_policy: ANYWHERE` | `network_policy: VPN_ONLY` | `network_policy: VPN_ONLY` |

### 1.2 โหมดการเชื่อมต่อของระบบลูก (Spoke Integration Modes)
1. **Mode A: Full Two-Way Integration (SSO + Governance Webhooks):**  
   - สำหรับระบบที่มี Public Domain หรือเชื่อมต่อผ่าน Site-to-Site Tunnel ที่ Cloud ยิงเข้ามาได้  
   - พัฒนาครบทั้ง **Group A (Settings)**, **Group B (SSO Flow)**, และ **Group C (Directory & Status Inbound Webhook)**  
   - ข้อดี: CIAM สามารถตรวจเช็ค Health แบบ Inbound, กวาด Reconciliation บัญชีผีเวลา 04:00 น., และสั่ง 1-Click Deprovisioning ระงับสิทธิ์ทันทีเมื่อพนักงานลาออก
2. **Mode B: SSO-Only Client Mode (สำหรับ Isolated On-Premise แบบเรียบง่าย):**  
   - สำหรับระบบ On-Premise ที่ไม่มี Inbound Tunnel และ**ไม่ต้องการรัน Background Worker ใดๆ**  
   - พัฒนาเฉพาะ **Group B (SSO Flow - OIDC/PKCE)** และ **Group A (Settings)**  
   - **ไม่ต้องเปิด Group C (Inbound API)** ให้กับ CIAM  
   - การยืนยันตัวตนทำงานได้ 100% ผ่าน Client-side Browser Redirect และใช้ Just-In-Time (JIT) Provisioning
3. **Mode C: Outbound Agent Mode (Reverse Heartbeat & Command Queue — แนะนำสำหรับ On-Premise สำคัญ เช่น MTPulse, WMS, ERP):**  
   - สำหรับระบบ On-Premise ที่ต้องการฟังก์ชันระดับ Enterprise ครบถ้วน (กวาดรายชื่อบัญชีขึ้น CIAM + สั่งระงับสิทธิ์ 1-Click Offboarding + ตรวจสอบสถานะ Live Online/Offline) **โดยไม่ต้องเปิดพอร์ต Inbound ใดๆ บน Firewall ออฟฟิศ**  
   - พัฒนา **Group A (Settings)**, **Group B (SSO Flow)** และรันสคริปต์ **Group D (Outbound Heartbeat Agent)**  
   - Spoke จะตั้งเวลา (Cronjob หรือ Background Task ทุก 120 วินาที) ยิง Outbound HTTPS 443 ไปรายงานตัวที่ `POST https://ciam.windowasia.com/api/v1/agent/heartbeat` และดึงคำสั่งระงับสิทธิ์กลับมาทำงานในเครื่องตนเองโดยอัตโนมัติ

### 1.3 นโยบายความปลอดภัยเครือข่าย Zero-Trust VPN Access Control
เมื่อระบบลูกได้รับการตั้งค่านโยบายเครือข่ายเป็น `VPN_ONLY` บน Central IAM:
* **การตรวจสอบ Client IP แบบเรียลไทม์:** เมื่อพนักงานเปิดหน้า Employee Portal (`/portal`) เซิร์ฟเวอร์ CIAM จะตรวจสอบ Egress Public IP ของพนักงาน
* **Restriction Behavior:**
  * **โหมด `HIDE` (แนะนำสำหรับ On-Prem):** การ์ดระบบนี้จะถูกซ่อนออกจาก Portal ทันทีหากพนักงานไม่ได้เชื่อมต่อ VPN (เพื่อป้องกันความสับสน)
  * **โหมด `LOCK_WITH_BANNER`:** การ์ดจะแสดงพร้อมไอคอน 🔒 และปุ่มเปิดระบบจะถูกปิดใช้งาน (Disabled) พร้อมข้อความแจ้งเตือน *"กรุณาเชื่อมต่อ VPN ก่อนเข้าใช้งาน"*
* **รายการวงเครือข่ายที่อนุญาต (Corporate VPN & Office CIDRs):**
  * `49.231.185.245/32` (Window Asia HQ Gateway WAN - Egress IP หลักเมื่อต่อ Full Tunnel OpenVPN)
  * `58.8.190.63/32` (สำนักงานสำรอง)
  * `10.8.0.0/24` (OpenVPN Client Subnet)
  * `192.168.0.0/16` (Office LAN Subnet)
  * `157.173.219.153` (Public IP VPS ของเซิร์ฟเวอร์ Central IAM)

### ❌ ข้อห้ามสำคัญ (Zero `.env` Dependency):
* **ห้าม Hardcode ค่าการเชื่อมต่อ Central IAM ลงในไฟล์ `.env` บน Production:**  
  การเปลี่ยน URL, หมุนเวียน Client Secret หรือสลับโหมด Break-Glass จะต้องทำได้ทันทีผ่านฐานข้อมูล/หน้าจอ System Setting **โดยไม่ต้อง SSH เข้าเซิร์ฟเวอร์ VPS, ไม่ต้องแก้ไฟล์ `.env`, และไม่ต้องสั่ง Rebuild หรือ Restart Docker Containers**
* **Dynamic Configuration:**  
  ระบบลูกสามารถอ่านค่าคอนฟิกจากตารางฐานข้อมูล `system_settings` ตรงต่อคำขอ หรือแคชไว้ในหน่วยความจำ/Redis โดยต้องอัปเดตทันทีเมื่อมีการแก้ไขค่า

### 1.4 หลักความยืดหยุ่นเชิงสถาปัตยกรรมภายในระบบลูก (Architecture Equivalence Principles)

เอกสารฉบับนี้กำหนดมาตรฐานในเชิง **สัญญาการเชื่อมต่อและความปลอดภัย (Contract & Security Outcome)** เป็นหลัก โค้ดตัวอย่างที่แนบในเอกสารเป็นแนวทางอ้างอิง (Reference Implementation) ระบบลูกแต่ละระบบ**ไม่จำเป็นต้องแก้ไขระบบเดิมให้เหมือนตัวอย่างทุกบรรทัด** หากระบบลูกมีสถาปัตยกรรมภายในที่บรรลุผลลัพธ์ความปลอดภัยเทียบเท่าหรือรัดกุมกว่าตามมาตรฐานสากล:

1. **การจัดเก็บ PKCE State & Verifier:**
   * ตัวอย่างเอกสารแสดงการใช้ `sessionStorage` ฝั่ง Frontend
   * *รูปแบบเทียบเท่าที่ยอมรับและสนับสนุน:* ระบบลูกสามารถสร้างและจัดเก็บ PKCE Verifier ไว้บน Backend เช่น ใน Encrypted Session Cookie (HttpOnly, SameSite=Lax), Server-side Session Cache หรือตารางในฐานข้อมูล ซึ่งเป็นรูปแบบที่มีความปลอดภัยสูง ป้องกัน XSS ได้ดียิ่งขึ้น
2. **การจัดการ Session หลังยืนยันตัวตนสำเร็จ:**
   * ตัวอย่างเอกสารแสดงการส่ง Access Token คืนให้ Frontend
   * *รูปแบบเทียบเท่าที่ยอมรับ:* ระบบลูกสามารถออก Session Cookie แบบ HttpOnly เพื่อควบคุมสิทธิ์การเข้าใช้งานภายในระบบของตนเอง โดยไม่ต้องส่งต่อ Token ให้ JavaScript ฝั่ง Frontend
3. **การจับคู่ตัวตนผู้ใช้งาน (Identity Resolution):**
   * ระบบลูกสามารถผูกบัญชีเข้ากับตัวตนหลักใน Central IAM ได้โดยใช้ Claim: `sub` (CIAM Master ID), `preferred_username` (AD Username) หรือ `email` ตามความเหมาะสมของโครงสร้างฐานข้อมูลระบบลูก
4. **ความถี่และการอ่านค่าการตั้งค่า:**
   * ระบบลูกสามารถอ่านค่าจากฐานข้อมูลในแต่ละ Request หรือทำ In-memory Caching ก็ได้ ตราบใดที่ยังคงหลักการ **Zero `.env` Dependency** (เปลี่ยนการเชื่อมต่อได้ทันทีโดยไม่ต้อง Rebuild หรือ Deploy ใหม่)

---

## 2. โครงสร้างฐานข้อมูลมาตรฐาน (Database Schema Standard)

ระบบลูกทุกระบบต้องมีตารางฐานข้อมูล 2 ตารางนี้ (หรือเทียบเท่า) เพื่อรองรับการตั้งค่าและการตรวจสอบย้อนกลับ:

### 2.1 ตาราง `system_settings` (Dynamic Runtime Configuration)

```sql
CREATE TABLE system_settings (
    id SERIAL PRIMARY KEY,
    key VARCHAR(100) UNIQUE NOT NULL,
    value TEXT NULL,
    description VARCHAR(250) NULL,
    category VARCHAR(50) DEFAULT 'general',
    data_type VARCHAR(20) DEFAULT 'string', -- 'string', 'boolean', 'integer', 'encrypted'
    updated_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_system_settings_category ON system_settings(category);
CREATE INDEX idx_system_settings_key ON system_settings(key);
```

#### ชุดข้อมูลมาตรฐานตั้งต้น (Seed Data) สำหรับหมวด `central_iam`:

| Key | Data Type | Default Value ตัวอย่าง (IRM) | คำอธิบาย |
| :--- | :---: | :--- | :--- |
| `ciam_base_url` | string | `https://ciam.windowasia.com` | URL หลักของ Central IAM Engine (ห้ามมี `/` ต่อท้าย) |
| `ciam_client_id` | string | `irm-spoke-client` | Client ID ที่ลงทะเบียนไว้ในหน้า Central IAM Portal |
| `ciam_client_secret` | encrypted | `sec_irm_oauth_secret_2026` | รหัสลับเฉพาะของระบบลูก (ห้ามส่งคืนค่าเต็มผ่าน GET API) |
| `ciam_sso_enabled` | boolean | `true` | สวิตช์หลักเปิด/ปิดการเข้าใช้งานด้วย Central IAM SSO |
| `ciam_break_glass_active` | boolean | `false` | โหมดปลดระบบฉุกเฉิน (สลับไปล็อกอินตรงด้วย AD Gateway) |
| `ciam_ad_gateway_url` | string | `http://172.18.0.1:3100` | URL เซิร์ฟเวอร์ AD Gateway ภายในองค์กร |
| `ciam_auto_provision_group`| string | `PU Staff` | ชื่อกลุ่มสิทธิ์เริ่มต้นสำหรับพนักงานใหม่ที่ล็อกอินผ่าน SSO ครั้งแรก |
| `ciam_session_ttl_minutes` | integer | `480` | อายุสูงสุดของเซสชันหรือ Access Token (Hard Limit ค่าแนะนำ: 8 ชั่วโมง / 480 นาที) |
| `ciam_idle_timeout_minutes`| integer | `30` | ระยะเวลาที่อนุญาตให้ผู้ใช้ไม่มีการใช้งาน (Inactivity / Idle Timeout) ก่อนระบบจะตัดเซสชันและบังคับออกจากระบบอัตโนมัติ (มาตรฐาน ISO 27001 / NIST SP 800-63B: 30 นาที) |
| `ciam_idle_warning_seconds`| integer | `60` | ระยะเวลานับถอยหลังแจ้งเตือนผู้ใช้งานบนหน้าจอก่อนตัดเซสชันอัตโนมัติ (หน่วย: วินาที แสดงกล่องเตือนที่นาทีที่ 29) |

#### ชุดข้อมูลมาตรฐานตั้งต้น (Seed Data) สำหรับหมวด `ai_copilot` (กรณีระบบลูกมีฟีเจอร์ AI Assistant):

| Key | Data Type | Default Value ตัวอย่าง (MTPulse/IRM) | คำอธิบาย |
| :--- | :---: | :--- | :--- |
| `ai_copilot_enabled` | boolean | `false` | สวิตช์หลักเปิด/ปิดการแสดงผลหน้า Chat หรือ Floating Widget ประจำระบบลูก |
| `ai_provider` | string | `google` | ผู้ให้บริการ AI: `google`, `openai`, `anthropic`, `ollama`, `custom` |
| `ai_model` | string | `gemini-1.5-flash` | รหัสโมเดล เช่น `gemini-1.5-flash`, `gpt-4o-mini`, `claude-3-5-sonnet` |
| `ai_api_key` | encrypted | `null` | API Key ของผู้ให้บริการ AI (ห้ามส่งคืนค่าเต็มผ่าน GET API ต้อง Masking เสมอ) |
| `ai_base_url` | string | `null` | Endpoint URL กำหนดเอง (จำเป็นกรณีใช้ Ollama หรือ Private LLM Proxy) |
| `ai_system_prompt` | string | `คุณคือผู้ช่วย AI ประจำระบบ MTPulse...` | ข้อความกำกับบทบาท หน้าที่ และข้อจำกัดความปลอดภัยของ AI ประจำระบบ |
| `ai_allow_mcp_tools` | boolean | `true` | สวิตช์อนุญาตให้ AI เรียกใช้งาน Central IAM และ Spoke MCP Tools |

---

### 2.2 ตาราง `transaction_logs` (ISO 27001 Security Audit Trail)

```sql
CREATE TABLE transaction_logs (
    id SERIAL PRIMARY KEY,
    category VARCHAR(50) NOT NULL,          -- 'ciam_sso', 'security_break_glass', 'system_setting'
    action VARCHAR(100) NOT NULL,           -- เช่น 'login_success', 'login_failed', 'toggle_break_glass'
    status VARCHAR(20) DEFAULT 'success',   -- 'success', 'failed', 'warning', 'info'
    ip_address VARCHAR(50) NOT NULL,        -- IP Address ของ Client หรือ '127.0.0.1 (SYSTEM)'
    message VARCHAR(500) NOT NULL,          -- ข้อความสรุปเหตุการณ์ภาษาไทยที่อ่านเข้าใจง่าย
    details TEXT NULL,                      -- บันทึก JSON String รายละเอียด เช่น Claims, Error, Diff
    records_count INT DEFAULT 0,
    duration_ms INT DEFAULT 0,
    triggered_by VARCHAR(100) NOT NULL,     -- 'user:<username>', 'system:ciam', 'system:emergency_admin'
    created_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP
);

CREATE INDEX idx_trans_logs_category ON transaction_logs(category);
CREATE INDEX idx_trans_logs_ip ON transaction_logs(ip_address);
CREATE INDEX idx_trans_logs_created_at ON transaction_logs(created_at DESC);
```

---

## 3. ช่องทาง API มาตรฐานที่ระบบลูกต้องพัฒนา (Required API Channels)

ระบบลูกต้องเปิดหรือใช้งาน Endpoint ตามโครงสร้างมาตรฐาน **4 กลุ่มหลัก** (ขึ้นอยู่กับ Mode ที่เลือกตามข้อ 1.1):
* **Mode A (Cloud Two-Way):** พัฒนา **Group A, Group B และ Group C** (มี Public IP/Tunnel ให้ CIAM ยิงเข้ามา)
* **Mode B (On-Prem SSO-Only):** พัฒนา **Group A และ Group B** (ไม่มี Inbound Port, ผู้ใช้เข้าผ่าน SSO)
* **Mode C (On-Prem Outbound Agent เช่น MTPulse):** พัฒนา **Group A, Group B และ Group D** (**❌ ไม่ต้องเปิด Group C ใดๆ ทั้งสิ้น** ให้ใช้สคริปต์ Agent หมวด D ยิงออกไปรายงานตัวและดึงคำสั่งแทน)

```
┌────────────────────────────────────────────────────────────────────────────────────────────────────────┐
│                                     SPOKE APPLICATION API CHANNELS                                     │
├──────────────────────────────┬──────────────────────────────────┬──────────────────┬───────────────────┤
│ Group A: Settings Channel    │ Group B: SSO Authentication Flow │ Group C: Inbound │ Group D: Outbound │
│ (สิทธิ์เฉพาะ Admin ของระบบ)   │ (ยืนยันตัวตนกับ AD ผ่าน CIAM)     │ Directory (Mode A)│ Agent (Mode C)    │
│ [ทุกระบบต้องมี]               │ [ทุกระบบต้องมี]                   │ [เฉพาะ Mode A]   │ [เฉพาะ Mode C]    │
├──────────────────────────────┼──────────────────────────────────┼──────────────────┼───────────────────┤
│ • GET  /api/settings/ciam-sso│ • GET  /api/auth/sso/config      │ • GET  accounts  │ • POST /api/v1/   │
│ • PUT  /api/settings/ciam-sso│ • POST /api/auth/sso/            │ • POST accounts  │   agent/heartbeat │
│ • POST /api/settings/ciam-sso│         authorize-url            │ • PATCH accounts │ (On-Prem ยิงขึ้นหา│
│        /test-connection      │ • POST /api/auth/sso/callback    │   /{user}/status │  CIAM ทุก 120s)   │
│                              │ • POST /api/auth/sso/            │ (CIAM ยิงตรงเข้า │ (ดึงคำสั่ง &      │
│                              │         break-glass-toggle       │  หา Spoke Server)│  Sync บัญชี)      │
└──────────────────────────────┴──────────────────────────────────┴──────────────────┴───────────────────┘
```

---

### หมวด A: System Settings Management Channel (สำหรับ Admin)

#### A.1 `GET /api/settings/ciam-sso` (ดึงค่าคอนฟิกปัจจุบัน)
* **การจำกัดสิทธิ์:** ต้องตรวจสอบ JWT ของผู้ดูแลระบบ (`require_admin` หรือสิทธิ์ดู System Settings)
* **เงื่อนไขความปลอดภัย:** ต้อง Mask รหัสลับ `ciam_client_secret` ให้แสดงเฉพาะ 4 ตัวท้าย เช่น `sec_****_2026`

**Response Example (200 OK):**
```json
{
  "status": "success",
  "settings": {
    "ciam_base_url": "https://ciam.windowasia.com",
    "ciam_client_id": "irm-spoke-client",
    "ciam_client_secret_masked": "sec_****_2026",
    "ciam_sso_enabled": true,
    "ciam_break_glass_active": false,
    "ciam_ad_gateway_url": "http://172.18.0.1:3100",
    "ciam_auto_provision_group": "PU Staff",
    "ciam_session_ttl_minutes": 480,
    "updated_at": "2026-09-11T07:15:30Z"
  }
}
```

---

#### A.2 `PUT /api/settings/ciam-sso` (แก้ไขค่าคอนฟิก Central IAM แบบ Real-Time)
* **การจำกัดสิทธิ์:** Administrator เท่านั้น
* **พฤติกรรมระบบ:**
  1. บันทึกค่าใหม่ลงตาราง `system_settings`
  2. หากฟิลด์ `ciam_client_secret` ส่งมาเป็นค่าว่าง หรือขึ้นต้นด้วย `sec_****` ให้คงค่าเดิมไว้ ไม่เขียนทับ
  3. ล้าง In-Memory Cache เพื่อให้ Service อ่านค่าใหม่ทันที
  4. บันทึก `transaction_logs` หมวด `system_setting` พร้อมระบุ username ผู้แก้ไข และรายการฟิลด์ที่เปลี่ยน

**Request Body:**
```json
{
  "ciam_base_url": "https://ciam.windowasia.com",
  "ciam_client_id": "irm-spoke-client",
  "ciam_client_secret": "sec_irm_oauth_new_secret_2026", // ใส่เฉพาะเมื่อต้องการเปลี่ยน
  "ciam_sso_enabled": true,
  "ciam_ad_gateway_url": "http://172.18.0.1:3100",
  "ciam_auto_provision_group": "PU Staff",
  "ciam_session_ttl_minutes": 480
}
```

---

#### A.3 `POST /api/settings/ciam-sso/test-connection` (ทดสอบการเชื่อมต่อจาก VPS)
* **วัตถุประสงค์:** ใช้ตรวจสอบว่าเซิร์ฟเวอร์ IRM บน VPS สามารถยิงออกไปหาเซิร์ฟเวอร์ Central IAM ได้จริงหรือไม่
* **การทำงาน:**
  1. ดึง `ciam_base_url` จาก `system_settings`
  2. ยิง HTTP GET ไปยัง `${ciam_base_url}/.well-known/openid-configuration` ด้วย Timeout 3 วินาที
  3. ตรวจสอบสถานะการเชื่อมต่อ และทดสอบดึง JWKS Public Keys
  4. ส่งผลสรุปสถานะ ค่า Latency (ms) และ Key ID (kid) ให้ Admin ทราบ

**Response Example (200 OK):**
```json
{
  "status": "connected",
  "latency_ms": 38,
  "ciam_issuer": "https://ciam.windowasia.com",
  "jwks_uri": "https://ciam.windowasia.com/.well-known/jwks.json",
  "keys_found": 1,
  "key_id": "ciam-key-2026-01",
  "message": "สามารถเชื่อมต่อไปยัง Window Asia Central IAM ได้อย่างสมบูรณ์"
}
```

---

### หมวด B: Single Sign-On Execution Channel (สำหรับพนักงานและระบบ)

#### B.1 `GET /api/auth/sso/config` (อ่านสถานะเพื่อนำไปแสดงผลบนหน้าจอ Login)
* **การจำกัดสิทธิ์:** Public (ไม่ต้องล็อกอิน)

**Response Example (200 OK):**
```json
{
  "sso_enabled": true,
  "break_glass_active": false,
  "ciam_base_url": "https://ciam.windowasia.com",
  "client_id": "irm-spoke-client",
  "framework_version": "2.13.0",
  "login_button_label": "เข้าสู่ระบบด้วย Central IAM (SSO)",
  "fallback_ad_available": true
}
```
* **ข้อกำหนดการแสดงผลฝั่ง Frontend:** หาก `sso_enabled == false` ให้ Frontend ซ่อนปุ่ม SSO และเข้าสู่โหมด Clean Standard Login ตามข้อ 5.2 โดยอัตโนมัติ (ไม่แสดงปุ่ม SSO และไม่แสดงข้อความเตือนใดๆ)

---

#### B.2 `POST /api/auth/sso/authorize-url` (สร้างความปลอดภัย PKCE S256)
* **การจำกัดสิทธิ์:** Public
* **พฤติกรรมระบบ:**
  1. ตรวจสอบว่า `ciam_sso_enabled == true` และ `ciam_break_glass_active == false` (หากปิดอยู่ ให้ตอบกลับ HTTP 503 เพื่อให้ Frontend สลับไปใช้ AD Password แทน)
  2. สุ่มสร้าง `code_verifier` ความยาวขั้นต่ำ 64 ตัวอักษร
  3. คำนวณ SHA-256 Digest แล้วเข้ารหัสแบบ Base64URL ได้เป็น `code_challenge` (ตาม RFC 7636)
  4. ส่งค่า `authorize_url`, `code_verifier`, และ `state` คืนให้ Frontend

**Request Body:**
```json
{
  "redirect_uri": "https://irm.windowasia.com/auth/callback"
}
```

**Response Example (200 OK):**
```json
{
  "authorize_url": "https://ciam.windowasia.com/oauth/authorize?response_type=code&client_id=irm-spoke-client&redirect_uri=https%3A%2F%2Firm.windowasia.com%2Fauth%2Fcallback&scope=openid+profile+email&state=state_1726038491&code_challenge=E9Mel-2Gq3...&code_challenge_method=S256",
  "code_verifier": "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk...",
  "state": "state_1726038491"
}
```

---

#### B.3 `POST /api/auth/sso/callback` (แลกเปลี่ยน One-Time Code และออก Session ประจำระบบลูก)
* **การจำกัดสิทธิ์:** Public (เบราว์เซอร์ส่งมาหลัง Redirect จาก Central IAM)
* **ข้อกำหนดสำคัญระดับ Enterprise: รูปแบบการเข้าใช้งาน SSO (SSO Launch Modes):**

  1. **แบบที่ 1: Spoke-Initiated SSO (ผู้ใช้กดปุ่ม SSO จากหน้า Login ของระบบลูกเอง):**
     * เบราว์เซอร์เรียกขอ URL จาก `/api/auth/sso/authorize-url`
     * ระบบลูกสร้าง `code_verifier` (PKCE) และ `state` บันทึกผูกกับ Client Browser (ผ่าน `sessionStorage`, HttpOnly Session Cookie หรือ Backend Database ตามความเหมาะสม)
     * Redirect เบราว์เซอร์ไปยัง Central IAM เพื่อยืนยันตัวตน และรับ Authorization Code กลับมาที่ Callback พร้อมส่ง `code_verifier` และ `state` ไปตรวจสอบความถูกต้อง 100%

  2. **แบบที่ 2: Employee Portal Launch (ผู้ใช้คลิกเปิดแอปจากการ์ดใน Central IAM Portal):**
     
     * **🏆 แนวทางมาตรฐานแนะนำสูงสุด (RFC 9700 Compliant: Seamless SSO Initiation Bounce):**
       เพื่อป้องกันปัญหา CSRF และ Login Injection ตามคำแนะนำด้านความปลอดภัยระดับสากล [RFC 9700 §4.7](https://www.rfc-editor.org/rfc/rfc9700.html#section-4.7) โดยยังคงประสบการณ์ผู้ใช้งานแบบ **คลิกครั้งเดียวเข้าใช้งานได้ทันที (Seamless 1-Click Launch):**
       1. การ์ดบน Central IAM Portal จะกำหนด Launch URL เป็น SSO Start Endpoint ของระบบลูก เช่น `https://spoke.windowasia.com/auth/start` (หรือเส้นทางที่ Spoke กำหนดไว้บนหน้าทะเบียนแอป)
       2. เมื่อผู้ใช้คลิกการ์ด เบราว์เซอร์จะเปิดไปยัง `/auth/start` ของระบบลูก
       3. ระบบลูกสร้างรายการ Login ใหม่ตามกลไกมาตรฐานเดิมของตนเอง (สร้าง `code_verifier`, `code_challenge` และ `state` ผูกกับ Session ของเบราว์เซอร์นั้น 100%)
       4. ระบบลูกสั่ง 302 Redirect เบราว์เซอร์ไปยัง Central IAM:  
          `${ciam_base_url}/oauth/authorize?response_type=code&client_id=...&redirect_uri=...&state=...&code_challenge=...&code_challenge_method=S256`
       5. **Zero-Prompt Auto-Approval:** เนื่องจากผู้ใช้ล็อกอินอยู่บนหน้า Central IAM Portal อยู่แล้ว CIAM จะตรวจสอบ Active Session Cookie บนเบราว์เซอร์ และทำ Auto-Approval ให้ทันทีโดยไม่ต้องถามรหัสผ่านซ้ำ
       6. CIAM ส่ง 302 Redirect พร้อม Authorization Code และ `state` เดิม กลับมายัง `/auth/callback` ของระบบลูก
       7. ระบบลูกตรวจสอบ `state` และ `code_verifier` ได้อย่างสมบูรณ์แบบตาม RFC 7636 ปลอดภัย ไร้ช่องโหว่ และผู้ใช้เข้าใช้งานระบบได้ภายในเวลาไม่เกิน 400ms

     * **แนวทางรอง (Legacy Direct Callback Launch):**
       กรณีที่ระบบลูกยังไม่ได้จัดเตรียม Endpoint เริ่มต้น SSO (`/auth/start`) และตั้งค่าให้ Portal ยิง Code ตรงเข้า Callback:
       * ในกรณีนี้ บนโดเมนของระบบลูกจะไม่มีค่า verifier หรือ state ผูกกับ Session มาก่อน
       * ⚠️ หากเลือกใช้แนวทางนี้ Backend ของระบบลูกต้องผ่อนปรนให้ฟิลด์ `code_verifier` และ `state` เป็น Optional และตรวจสอบความถูกต้องของ Token ผ่าน RS256 Signature และ Claims (`iss`, `aud`, `exp`) แทน
       * *ข้อแนะนำ:* แนะนำให้ทุกระบบลูกปรับมาใช้ **แนวทางมาตรฐาน RFC 9700 Seamless SSO Initiation Bounce (`/auth/start`)** เพื่อให้มีการผูก State กับเบราว์เซอร์อย่างถูกต้องตามมาตรฐานความปลอดภัยร่วมกัน

* **ขั้นตอนการประมวลผล (Backend-to-Backend):**
  0. **SSO Active & Break-Glass Guard:** ตรวจสอบว่า `ciam_sso_enabled == true` และ `ciam_break_glass_active == false` หากปิดอยู่ ให้ตอบกลับ `HTTP 503 Service Unavailable` และบันทึก `transaction_logs` หมวด `ciam_sso` ทันที เพื่อป้องกันไม่ให้ผู้ใช้แอบล็อกอินผ่าน Central IAM Portal เข้ามาได้ในขณะที่ระบบลูกปิดรับ SSO ชั่วคราว
  1. **แลกเปลี่ยน Authorization Code:** Backend ของระบบลูกส่งคำขอ HTTP POST ไปยัง `${ciam_base_url}/api/v1/oauth/token` พร้อม:
     * `grant_type`: `"authorization_code"`
     * `client_id`: ค่า Client ID ของตนเอง
     * `client_secret`: ค่า Client Secret ของตนเอง
     * `code`: รหัสที่ได้รับมา
     * `redirect_uri`: Callback URL ที่ลงทะเบียนไว้
     * `code_verifier`: (แนบเฉพาะกรณีที่มีค่าส่งมาจาก Frontend หากเปิดจาก Portal และไม่มีค่า verifier ให้ละเว้นฟิลด์นี้)
  2. ตรวจสอบ Asymmetric Signature ของ `id_token` ที่ได้รับด้วย Public Key จาก `${ciam_base_url}/.well-known/jwks.json` (อัลกอริทึม RS256)
  3. ตรวจสอบค่า Claims:
     * `iss` ต้องตรงกับ `ciam_base_url`
     * `aud` ต้องตรงกับ `client_id` ของตนเอง
     * `exp` ต้องยังไม่หมดอายุ
     * `ciam_origin_ip` (`"157.173.219.153"` — และส่งซ้ำใน HTTP Response Header `X-CIAM-Origin-IP` ของ `/token` และ `/userinfo`)
  4. **User Resolution & Auto-Provisioning:**
     * ค้นหาผู้ใช้จากตาราง `users` ด้วย `username` หรือ `email`
     * หากยังไม่เคยมีบัญชีในระบบลูก ให้สร้างบัญชีใหม่ทันที โดยผูกกับกลุ่มสิทธิ์ตามค่า `ciam_auto_provision_group` ใน System Settings และตั้งสถานะ `is_active = true`
  5. บันทึก `transaction_logs` หมวด `ciam_sso` โดยใช้ `ciam_origin_ip` (`157.173.219.153`) เป็น IP หลักของธุรกรรม SSO และบันทึก IP เบราว์เซอร์ของพนักงานไว้ใน `details.browser_ip` / `details.client_ip` (ทุกจุดที่อ่าน IP จาก `X-Forwarded-For` ต้องใช้ `.split(',')[0].trim()` เสมอ เพื่อไม่ให้เกิดค่าซ้อนเช่น `"58.8.185.18, 172.18.0.2"`)
  6. ออก Session Token (JWT) ประจำระบบลูก และตอบกลับให้เบราว์เซอร์

**Request Body:**
```json
{
  "code": "auth_code_9a8b7c6d5e...",
  "code_verifier": "dBjftJeZ4CVP-mB92K27uhbUJU1p1r_wW1gFWFOEjXk...",
  "redirect_uri": "https://irm.windowasia.com/auth/callback",
  "state": "state_1726038491"
}
```
*(หมายเหตุ: `code_verifier` และ `state` เป็น Optional สามารถส่งเป็น string เปล่าหรือ null ได้เมื่อเป็นการเปิดใช้งานผ่าน Central IAM Portal)*

**Response Example (200 OK):**
```json
{
  "access_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "refresh_token": "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9...",
  "token_type": "bearer",
  "user": {
    "id": 14,
    "username": "somchai.p",
    "full_name": "นายสมชาย พร้อมพงษ์",
    "email": "somchai.p@windowasia.com",
    "department": "Purchasing",
    "group_id": 2,
    "group_name": "PU Staff"
  }
}
```

---

#### B.4 `POST /api/auth/sso/break-glass-toggle` (สวิตช์ปลดระบบฉุกเฉินระดับ ISO 27001)
* **การจำกัดสิทธิ์:** ต้องตรวจสอบสิทธิ์ Admin พิเศษ (Security Administrator)
* **พฤติกรรมระบบ:**
  1. อัปเดตฟิลด์ `ciam_break_glass_active` ในตาราง `system_settings`
  2. บันทึก Audit Log ระดับความสำคัญสูงสุด
  3. ส่งแจ้งเตือนฉุกเฉินไปยัง Telegram / LINE Notify ของทีมผู้บริหารไอทีทันที
  4. เมื่อ Break-Glass เปิดอยู่ หน้าจอ Login ของระบบลูกจะอนุญาตให้พนักงานกรอกรหัสผ่าน Active Directory หรือ Local Admin เพื่อยิงตรงไปยัง `ciam_ad_gateway_url` ได้ทันที

**Request Body:**
```json
{
  "break_glass_active": true,
  "reason": "Central IAM Cloud Network Partition Maintenance"
}
```

---

### หมวด C: Directory Governance & Remote Provisioning Channel (CIAM สั่งการเข้ามาแบบ M2M)

> [!IMPORTANT]
> **ความปลอดภัยระดับองค์กร (Enterprise Security Constraints สำหรับ Mode A):**
> 1. **IP Whitelist & Origin Headers:** ไฟร์วอลล์และ Reverse Proxy ของระบบลูกต้องอนุญาต IP VPS ของ Central IAM: **`157.173.219.153`** โดยระบบ CIAM จะแนบ **`X-CIAM-Origin-IP: 157.173.219.153`**, **`X-Origin-IP: 157.173.219.153`** และ `X-Forwarded-For: 157.173.219.153` มาด้วยเสมอ ระบบลูกควรอ่าน Header ตามลำดับ `x-ciam-origin-ip` → `x-origin-ip` → `x-forwarded-for` และสกัด IP แรกด้วย `.split(',')[0].trim()` เสมอ (เพื่อป้องกัน Nginx/Docker Reverse Proxy เขียนทับหรือต่อท้าย Proxy Hop ลงใน `X-Forwarded-For`)
> 2. **Authentication Header:** ทุก Endpoint ในหมวด C ต้องส่ง HTTP Header: **`X-Management-API-Key: <SPOKE_API_KEY>`** (นำมาจากปุ่ม `🔑 M2M Key` ในหน้าทะเบียนระบบลูกของ Central IAM)
> 3. **Timestamp Verification:** CIAM จะส่ง `X-Request-Timestamp` เพื่อตรวจสอบและป้องกัน Replay Attacks
> 4. **Idempotent:** ทุก Endpoint ต้องรองรับการเรียกซ้ำได้โดยไม่เกิด Error ซ้ำซ้อน (Idempotent Execution)
>
> 💡 **ข้อกำหนดสำคัญสำหรับระบบ Mode C (เช่น MTPulse):**
> ระบบที่ใช้ **Mode C (On-Prem Outbound Agent)** ไม่ต้องพัฒนาหรือเปิด Endpoint ในหมวด C นี้ใดๆ ทั้งสิ้น การส่งรายชื่อบัญชี (Directory Sync) และการรับคำสั่งระงับสิทธิ์จะทำผ่าน **หมวด D (Reverse Heartbeat & Outbound Sync)** แทน 100% เพื่อความปลอดภัยโดยไม่ต้องเปิด Inbound Port

---

#### C.1 `GET /api/v1/directory/accounts` (Ping, Health Check & 04:00 AM Reconciliation)
* **วัตถุประสงค์:** 
  1. ใช้เป็น **Health Check & Latency Ping** แบบ Real-Time เมื่อ Central IAM ทดสอบสถานะระบบลูก
  2. ใช้สำหรับ **Auto-Reconciliation ประจำวันเวลา 04:00 น.** เพื่อดึงบัญชีผู้ใช้ทั้งหมดมาตรวจสอบ Ghost Account เปรียบเทียบกับ Active Directory
* **Query Parameters ที่รองรับ:**
  * `status`: กรองสถานะ เช่น `all` (ค่าเริ่มต้น), `active`, `inactive`
  * `department`: กรองตามแผนก (Optional)
  * `search`: ค้นหาชื่อหรือ username (Optional)
* **Response Header / Payload สำหรับตรวจเวอร์ชัน Framework (MANDATORY v2.13.0):**
  * ระบบลูกต้องแนบ `"framework_version": "2.13.0"` ใน Root JSON ของ Response (และสามารถส่ง HTTP Header `X-CIAM-Framework-Version: 2.13.0` ควบคู่กันได้) เพื่อให้ Central IAM บันทึกและแสดงสถานะความสอดคล้องของโค้ดบนหน้า `/applications` เมื่อกด Sync หรือ Ping
* **Response Example (200 OK):**
```json
{
  "application_name": "IRM (Incoming Raw Material)",
  "framework_version": "2.13.0",
  "total_accounts": 2,
  "active_accounts": 2,
  "inactive_accounts": 0,
  "accounts": [
    {
      "id": 1,
      "username": "somchai.p",
      "full_name": "นายสมชาย พร้อมพงษ์",
      "email": "somchai.p@windowasia.com",
      "department": "Purchasing",
      "telegram_chat_id": "@somchai_p",
      "group_name": "PU User",
      "use_ad_auth": true,
      "is_active": true,
      "last_login_at": "2026-09-30T08:30:00Z",
      "created_at": "2026-09-20T10:00:00Z",
      "updated_at": "2026-09-30T08:30:00Z"
    },
    {
      "id": 2,
      "username": "local_supplier_01",
      "full_name": "Supplier Partner User",
      "email": "supplier01@partner.com",
      "department": "External Partner",
      "telegram_chat_id": null,
      "group_name": "Supplier Portal",
      "use_ad_auth": false,
      "is_active": true,
      "last_login_at": null,
      "created_at": "2026-09-25T14:20:00Z",
      "updated_at": "2026-09-25T14:20:00Z"
    }
  ]
}
```

---

#### C.2 `POST /api/v1/directory/accounts` (Remote User Provisioning)
* **วัตถุประสงค์:** เรียกใช้เมื่อ Super Admin จ่ายสิทธิ์บัญชีพนักงาน AD หรือสร้าง Local Account ใหม่จาก Central IAM ไปยังระบบลูก (รองรับทั้ง Path มาตรฐาน `/api/v1/directory/accounts` และ Fallback `/api/directory/accounts`)
* **ความปลอดภัยต้นทาง:** ระบบลูกต้องอนุญาต IP `157.173.219.153` โดยอ่านจาก Header `x-ciam-origin-ip` → `x-origin-ip` → `x-forwarded-for` (`.split(',')[0].trim()`) พร้อมตรวจสอบ `X-Management-API-Key`
* **Request Body (กรณีบัญชี AD — `use_ad_auth: true`):**
```json
{
  "username": "somchai.p",
  "full_name": "นายสมชาย พร้อมพงษ์",
  "email": "somchai.p@windowasia.com",
  "department": "Purchasing",
  "group_name": "PU User",
  "use_ad_auth": true,
  "created_by": "Central-IAM-Service"
}
```
* **Request Body (กรณี Local Account จาก CIAM — `use_ad_auth: false`):**
```json
{
  "username": "supplier.01",
  "full_name": "ผู้ใช้งานภายนอก 01",
  "email": "supplier01@partner.com",
  "department": "External Partner",
  "group_name": "Standard User",
  "use_ad_auth": false,
  "password": "Wa@Local2026!",
  "must_change_password": true,
  "created_by": "Central-IAM-Service"
}
```
* **คำอธิบายฟิลด์เพิ่มเติมสำหรับ Local Account:**
  * `use_ad_auth`: `true` = ยืนยันตัวตนผ่าน AD/SSO (ไม่ส่ง `password`), `false` = Local Account ที่ไม่ได้อยู่ใน AD
  * `password` *(Optional, ส่งเฉพาะเมื่อสร้าง Local Account จาก CIAM)*: รหัสผ่านเริ่มต้นที่แอดมินกำหนด/ระบบสุ่มบน CIAM (8–16 ตัวอักษร) หาก Spoke App รองรับการ Login ด้วยฟอร์ม Local คู่กับ SSO ให้นำค่านี้ไป Hash ด้วย `bcrypt` เก็บลงฐานข้อมูล
  * `must_change_password` *(Optional boolean, default `true`)*: บังคับให้ผู้ใช้เปลี่ยนรหัสผ่านเมื่อเข้าสู่ระบบครั้งแรกตามหมวด G
* **พฤติกรรมระบบลูก (CRITICAL):**
  1. ค้นหา `username` (แบบ Case-insensitive) ในตาราง `users`
  2. หากยังไม่มี **ต้องทำการ `INSERT` สร้างบัญชีจริงลงฐานข้อมูลของระบบลูกและ `COMMIT` ให้เสร็จสมบูรณ์ก่อนส่ง `201 Created`** (**ห้ามคืนค่า Stub/Mock Response โดยไม่บันทึกลง DB เด็ดขาด**) โดยกำหนดกลุ่มสิทธิ์ตาม `group_name`, ตั้ง `is_active = true`, และบันทึก `use_ad_auth`
  3. หาก `use_ad_auth == false` และมีฟิลด์ `password` แนบมา ให้ Hash รหัสผ่านด้วย `bcrypt` บันทึกลง `hashed_password` พร้อมตั้ง `must_change_password` และ `password_changed_at = CURRENT_TIMESTAMP` (หากไม่มี `password` และเป็นการใช้ผ่าน SSO ให้ตั้ง Dummy Random Hash หรืออนุญาตให้เข้าผ่าน SSO Callback ได้)
  4. หากมีบัญชีอยู่แล้ว ให้คืนสถานะ `409 Conflict` (Central IAM จะถือว่ามีบัญชีอยู่แล้วและทำการ Link เข้าสู่ระบบอย่างถูกต้อง)
  5. บันทึกเหตุการณ์ลงใน `transaction_logs`
* **Response Example (201 Created):**
```json
{
  "success": true,
  "id": 15,
  "username": "somchai.p",
  "message": "Account 'somchai.p' created successfully.",
  "group_name": "PU User",
  "use_ad_auth": true,
  "is_active": true,
  "created_at": "2026-11-18T12:00:00Z"
}
```

---

#### C.3 `PATCH /api/v1/directory/accounts/{username}/status` (1-Click Offboarding & Reactivate)
* **วัตถุประสงค์:** 
  1. **1-Click Offboarding:** ตัดสิทธิ์และระงับบัญชีทันทีเมื่อพนักงานลาออกหรือพ้นสภาพ
  2. **Reactivate:** คืนสิทธิ์การใช้งานเมื่อพนักงานกลับมาปฏิบัติหน้าที่
* **Request Body:**
```json
{
  "is_active": false,
  "reason": "1-Click Offboarding via Central Identity Management",
  "updated_by": "Central-IAM-Service"
}
```
* **พฤติกรรมระบบลูก (CRITICAL):**
  1. อัปเดต `is_active = false` (หรือ `true` กรณีคืนสิทธิ์)
  2. **Revoke Active Sessions ทันที (เมื่อ is_active = false):** ล้าง Refresh Token และยกเลิก Session ของผู้ใช้นี้ทันที เพื่อให้หลุดจากระบบแบบ Real-time
  3. บันทึก `transaction_logs` หมวด `ciam_sso` ระบุเหตุการณ์ระงับสิทธิ์หรือคืนสิทธิ์
* **Response Example (200 OK):**
```json
{
  "username": "somchai.p",
  "is_active": false,
  "message": "Account status updated successfully",
  "updated_at": "2026-09-30T22:00:00Z"
}
```

---

#### C.4 การจัดการผู้ใช้ AD Account (One-Way AD) vs Local Account ตลอดวงจรชีวิตทั้ง 2 ทิศทาง
* **หลักการสำคัญ (One-Way Active Directory Governance):**
  * **Active Directory เป็นแบบ One-Way 100%:** ระบบ Central IAM **ไม่สร้างบัญชีใหม่ขึ้นบน Active Directory** พนักงานใหม่จะต้องถูกสร้างบน AD Domain Controller ก่อน จากนั้น CIAM จึงซิงก์รายชื่อเข้ามาเพื่อจ่ายสิทธิ์เข้าสู่ระบบลูก (`use_ad_auth: true`)
  * หากผู้ดูแลระบบของ Spoke App สร้างบัญชีขึ้นที่หน้าเว็บ Spoke App โดยตรง และติ๊กเปิด **"Login ด้วย AD (`use_ad_auth: true`)"** ด้วย Username ที่ตรงกับ AD เมื่อ CIAM ทำการ Sync ข้อมูล ระบบจะจับคู่บัญชีนั้นเข้ากับตัวตนหลักใน AD ให้อัตโนมัติ

* **ตารางสรุปแนวทางการสร้างบัญชีและการ Login (4 กรณีมาตรฐาน):**

| แหล่งที่สร้างบัญชี | ประเภทบัญชี (`use_ad_auth`) | รหัสผ่านที่ใช้ Login | เข้าผ่าน Central IAM SSO ได้ไหม? | Login ตรงหน้าเว็บ Spoke App ได้ไหม? |
| :--- | :---: | :--- | :--- | :--- |
| **1. ดึงบัญชี AD จาก CIAM จ่ายให้ Spoke App** | `true` (AD Account) | ใช้รหัสผ่าน Windows / AD (`wa.net`) เดิมของพนักงาน | **ได้ทันที 100%** (CIAM ยืนยันกับ AD Gateway) | **ได้เฉพาะกรณีระบบลูกเปิดหน้า AD/Break-Glass Login** (แนะนำให้เข้าผ่านปุ่ม SSO) |
| **2. สร้างบัญชี Local Account จาก CIAM** | `false` (`LOCAL_ACCOUNT`) | ใช้รหัสผ่านเริ่มต้นที่แอดมินกำหนด/สุ่มตอนสร้างใน CIAM (ส่งต่อฟิลด์ `password` ให้ Spoke ใน `POST /accounts`) | **ได้ทันที 100%** (CIAM สร้าง `PORTAL_USER` ให้ทันที) | **ได้** หาก Spoke App นำฟิลด์ `password` จาก API ไป Hash เก็บใน DB และเปิดฟอร์ม Local Login คู่ขนาน |
| **3. สร้างบัญชีที่ Spoke App แล้วติ๊ก Login ด้วย AD** | `true` (AD Account) | ใช้รหัสผ่าน Windows / AD (`wa.net`) ของพนักงาน | **ได้ทันที 100%** หลัง Sync หรือ JIT ผูกกับตัวตน AD | **ได้** หาก Spoke App รองรับ AD/Break-Glass Login |
| **4. สร้าง Local Account ที่ Spoke App โดยตรง** | `false` (Spoke Local) | ใช้รหัสผ่านที่ตั้งไว้ในหน้า Admin ของ Spoke App เอง | **ได้ 100%** เมื่อ Sync ขึ้นมา CIAM แล้วให้แอดมินกด **`[ 🔑 อนุมัติเป็น Local Portal Account ]`** ตั้งรหัสผ่านกลางบน CIAM | **ได้ทันที** ด้วยรหัสผ่าน Local ของ Spoke App |

* **มาตรฐานการเชื่อมต่อเพิ่มเติมสำหรับ Local Account:**
  1. เมื่อ Central IAM สั่ง Sync ผ่าน `GET /api/v1/directory/accounts` หรือ Heartbeat ระบบลูกต้องส่งฟิลด์ `use_ad_auth: false` กลับมาในรายการบัญชีให้ถูกต้องเสมอ
  2. เมื่อผู้ดูแลระบบตั้งค่า Local Portal Account ในหน้า `/directory` ของ CIAM ระบบจะอนุญาตให้ผู้ใช้ล็อกอินที่หน้า `https://ciam.windowasia.com/login` และหน้า App Portal จะแสดงเฉพาะแอปที่เขามีสิทธิ์เท่านั้น
  3. หากผู้ใช้รายเดียวกันมีบัญชีใน 2 ระบบลูกที่ไม่ได้ใช้ AD ทั้งคู่ ผู้ดูแลระบบสามารถใช้ฟังก์ชัน **"รวมตัวตน (Unified Identity Link)"** บน Central IAM เพื่อผูกเข้ากับ Portal Identity เดียวกันได้

### หมวด D: Reverse Heartbeat & Outbound Sync Channel (สำหรับ Mode C: On-Premise Spoke Applications)

หมวดนี้ออกแบบมาสำหรับระบบลูกที่ติดตั้งอยู่ภายในเครือข่ายองค์กร (On-Premise / Local LAN เช่น MTPulse, WMS, ERP ในโรงงาน) ที่**ไม่มี Inbound Public Tunnel จากภายนอก** แต่ต้องการให้:
1. Central IAM สามารถ**กวาดรายชื่อผู้ใช้ทั้งหมด (Directory Sync)** มาเก็บไว้เพื่อตรวจสอบสิทธิ์และการจัดการแบบศูนย์กลาง
2. สามารถสั่ง**ระงับสิทธิ์บัญชีผู้ใช้ (1-Click Offboarding)** หรือคืนสิทธิ์ได้จาก Central IAM Cloud
3. Central IAM แสดงสถานะ **🟢 ออนไลน์ / 🔴 ออฟไลน์** ได้อย่างแท้จริง ผ่านระบบ **Dead Man's Switch Heartbeat** โดยไม่ต้องเจาะไฟร์วอลล์ออฟฟิศ

---

#### D.1 สถาปัตยกรรมการทำงาน (Reverse Heartbeat & Pull Pattern)
แทนที่เซิร์ฟเวอร์ CIAM บน Cloud จะยิง Inbound เข้ามา (ซึ่งทำไม่ได้เพราะติด NAT/Firewall):
1. **ระบบลูก (Spoke) เป็นฝ่ายยิง Outbound HTTPS 443 ออกไปหา CIAM เป็นระยะ:** (ค่าแนะนำ: ทุก 120 วินาที / 2 นาที)
2. **รายงานตัว (Heartbeat):** แจ้ง CIAM ว่าเครื่องยังทำงานอยู่ปกติ CIAM จะอัปเดตสถานะเป็น `ONLINE`
3. **ส่งผลลัพธ์คำสั่งเดิม (Command Acknowledgment):** หากรอบที่แล้วได้รับคำสั่งระงับสิทธิ์ ให้ส่งสถานะกลับว่าระงับสิทธิ์ในฐานข้อมูลตนเองสำเร็จแล้ว (`COMPLETED`)
4. **ดึงคำสั่งใหม่กลับมาทำ (Pull Pending Commands):** CIAM จะส่งรายการคำสั่งที่รออยู่ (เช่น `DISABLE_USER`) กลับมาใน Response เพื่อให้ Spoke นำไป execute ในเครื่องตนเอง
5. **กวาดรายชื่อขึ้น Cloud (Push Directory Sync):** ส่งรายชื่อบัญชีทั้งหมด (`accounts`) ขึ้นมาอัปเดตบน CIAM (ส่งวันละครั้ง หรือส่งเมื่อมีการสร้าง User ภายใน)

---

#### D.2 `POST https://ciam.windowasia.com/api/v1/agent/heartbeat` (เอนด์พอยต์รายงานตัวบน CIAM)
* **ผู้เรียก:** ฝั่งระบบลูก (Spoke Agent Background Worker)
* **ผู้รับ:** Central IAM Engine บน Cloud
* **Authentication Headers:**
  * `Content-Type: application/json`
  * `X-Spoke-Client-ID`: ค่า Client ID ของระบบลูก (เช่น `mtpulse-spoke-client`)
  * `X-Spoke-API-Key`: ค่า M2M Secret API Key (หรือ Client Secret ที่ผูกไว้บน CIAM)
  * `X-Request-Timestamp`: Unix Timestamp (วินาที)

##### รูปแบบ Request Body:
```json
{
  "app_code": "mtpulse",
  "status": "HEALTHY",
  "app_version": "1.0.4",
  "framework_version": "2.13.0",
  "sync_type": "HEARTBEAT",
  "command_results": [
    {
      "command_id": "cmd_a1b2c3d4",
      "action": "DISABLE_USER",
      "username": "somchai.k",
      "status": "COMPLETED",
      "message": "User deactivated successfully in local SQLite/PostgreSQL database"
    }
  ],
  "accounts": [
    {
      "username": "chaiwat.n",
      "full_name": "Chaiwat Nilawan",
      "email": "chaiwat.n@windowasia.com",
      "department": "IT",
      "role": "PU Staff",
      "is_active": true
    }
  ]
}
```
> **หมายเหตุเรื่อง Accounts Payload:** ฟิลด์ `accounts` ให้ส่งเฉพาะเมื่อ `sync_type == "FULL_SYNC"` (เช่น วันละครั้ง) เพื่อประหยัด Bandwidth ในรอบ Heartbeat ปกติทุก 2 นาทีให้ส่ง `sync_type: "HEARTBEAT"` และละเว้นฟิลด์ `accounts` ได้

##### รูปแบบ Response Example (200 OK):
```json
{
  "status": "ACKNOWLEDGED",
  "app_code": "mtpulse",
  "server_time": "2026-10-08T10:00:00Z",
  "next_heartbeat_seconds": 120,
  "latest_framework_version": "2.13.0",
  "detected_framework_version": "2.13.0",
  "pending_commands": [
    {
      "command_id": "cmd_prov_9a8b",
      "action": "PROVISION_USER",
      "username": "ronnakorn.p",
      "reason": "Auto-Reconciliation: Account assigned on Central IAM for วิเคราะห์การขาย Modern Trade",
      "issued_at": "2026-10-08T10:00:00Z"
    },
    {
      "command_id": "cmd_e5f6g7h8",
      "action": "DISABLE_USER",
      "username": "resigned_user_01",
      "reason": "1-Click Offboarding via Central IAM",
      "issued_at": "2026-10-08T09:58:30Z"
    },
    {
      "command_id": "cmd_sync_0912",
      "action": "REQUEST_FULL_SYNC",
      "username": "ALL_ACCOUNTS",
      "reason": "On-demand Full Directory Sync triggered from Central IAM (or 04:00 AM Reconciliation)",
      "issued_at": "2026-10-08T10:00:00Z"
    }
  ],
  "assigned_accounts": [
    {
      "username": "chaiwat.n",
      "full_name": "Chaiwat Nilawan",
      "email": "chaiwat.n@windowasia.com",
      "department": "Purchasing",
      "role": "System Admin",
      "use_ad_auth": true,
      "is_active": true
    },
    {
      "username": "supplier.01",
      "full_name": "External Supplier 01",
      "email": null,
      "department": "External Partner",
      "role": "Viewer",
      "use_ad_auth": false,
      "is_active": true
    }
  ],
  "message": "Heartbeat received for วิเคราะห์การขาย Modern Trade. 3 pending command(s) dispatched."
}
```

##### รายการคำสั่งมาตรฐานใน Pending Commands Queue (`action`):
| Action | ค่า `username` | คำอธิบาย & พฤติกรรมที่ระบบลูกต้องปฏิบัติ |
| :--- | :---: | :--- |
| `PROVISION_USER` | ชื่อ Username พนักงาน | **คำสั่งสร้างบัญชีผู้ใช้ใหม่จาก CIAM (Two-Way Reconciliation):** เมื่อ CIAM มีการมอบสิทธิ์การเข้าใช้งาน Spoke ให้แก่พนักงาน แต่ใน Spoke ยังไม่มีบัญชีนี้ Agent ของ Spoke ต้องสร้างบัญชีนี้ลงในฐานข้อมูลภายในทันที โดยกำหนดสิทธิ์เริ่มต้นตามค่า `ciam_auto_provision_group` (เช่น `Viewer`) และตั้งสถานะ `is_active = true` เพื่อให้จำนวนบัญชีตรงกันทันทีโดยไม่ต้องรอพนักงานล็อกอิน |
| `DISABLE_USER` | ชื่อ Username พนักงาน | สั่งระงับสิทธิ์บัญชีผู้ใช้ในระบบลูก (`is_active = false`) และ Revoke Session/Refresh Token ทั้งหมดทันที |
| `ENABLE_USER` | ชื่อ Username พนักงาน | สั่งเปิดหรือคืนสิทธิ์การใช้งานบัญชีผู้ใช้ในระบบลูก (`is_active = true`) |
| `REQUEST_FULL_SYNC` | `"ALL_ACCOUNTS"` | **คำสั่งขอ Full Directory Sync จาก CIAM:** เกิดขึ้นเมื่อ Admin กดปุ่ม "⚡ ซิงค์ข้อมูล" บน Central IAM หรือรอบตรวจสอบ 04:00 น. Reconciliation โดย Agent ต้องดึงรายชื่อผู้ใช้ทั้งหมดจากฐานข้อมูลภายใน แล้วส่งคืนใน Heartbeat รอบถัดไปด้วย `sync_type: "FULL_SYNC"` พร้อม Payload `accounts: [...]` |

---

#### D.3 กฎเกณฑ์วงจรชีวิตคำสั่งและความปลอดภัย (Command Lifecycle & Safety Governance)

##### 1. วงจรชีวิตสถานะคำสั่งแบบ Asynchronous (Asynchronous Deprovisioning Lifecycle)
เนื่องจากการเชื่อมต่อ Mode C เป็นการที่เซิร์ฟเวอร์ On-Premise ยิง Outbound ออกมาติดต่อ CIAM การส่งคำสั่งจึงเป็นแบบ Asynchronous ซึ่งมีขั้นตอนดังนี้:
1. **`PENDING` (รอส่งคำสั่ง):** เมื่อผู้ดูแลระบบคลิก 1-Click Offboard บน Central IAM คำสั่งจะถูกบันทึกเข้าสู่ Command Queue ของแอปพลิเคชันนั้น
2. **`SENT` (ส่งคำสั่งแล้ว):** เมื่อ Agent ของระบบลูกยิง Heartbeat เข้ามา CIAM จะส่งคำสั่งในคิวออกไปพร้อม Response และเปลี่ยนสถานะคำสั่งเป็น `SENT`
3. **`COMPLETED` (ระบบลูกดำเนินการสำเร็จ):** Agent นำคำสั่งไปประมวลผล อัปเดตฐานข้อมูล ยกเลิก Session และรายงานผล `status: "COMPLETED"` กลับมาใน Heartbeat รอบถัดไป CIAM จึงจะบันทึกสถานะ Success และปิด Job คำสั่งนั้น
4. **`FAILED` (ระบบลูกดำเนินการไม่สำเร็จ):** หากเกิดข้อผิดพลาดในการประมวลผล หรือคำสั่งขัดต่อนโยบายความปลอดภัยของระบบลูก Agent จะรายงาน `status: "FAILED"` พร้อมระบุ `message` เหตุผล
* **ระยะเวลาประมวลผล (SLA):** ในสภาวะเครือข่ายปกติ กระบวนการจะเสร็จสิ้นภายใน **รอบ Heartbeat ไม่เกิน 2 นาที + เวลาประมวลผลภายในระบบลูก** หากเครือข่ายสำนักงานขัดข้อง คำสั่งจะรออยู่ในคิวจนกว่า Agent จะติดต่อกลับมา
* **การแสดงผลบนหน้าจอ Central IAM:** หน้าจอ Central IAM จะแยกแยะระหว่างการตัดสิทธิ์ Single Sign-On ส่วนกลาง (ตัดสิทธิ์ทันที) กับสถานะการปิดบัญชีภายในระบบลูก (แสดงสถานะตามจริง: "รอส่งคำสั่งไปยัง Agent" ➔ "ส่งคำสั่งแล้ว" ➔ "ระบบลูกยืนยันสำเร็จ")

##### 2. นโยบายการปกป้องบัญชี Local Admin ฉุกเฉิน (Local & Break-Glass Administrator Protection)
Central IAM ตระหนักและสนับสนุนอย่างยิ่งให้นโยบายความปลอดภัยภายในของระบบลูกมีกลไกป้องกันตนเอง (Local Guardrails):
* ระบบลูก**ต้องไม่อนุญาต**ให้คำสั่งภายนอกระงับสิทธิ์บัญชีผู้ดูแลระบบฉุกเฉิน (Break-Glass / Emergency Local Administrator) หรือบัญชี Admin คนสุดท้ายของระบบลูกได้
* หาก Central IAM ส่งคำสั่ง `DISABLE_USER` ไปยังบัญชีที่ได้รับการปกป้องดังกล่าว Agent ของระบบลูกสามารถปฏิเสธคำสั่ง โดยส่งผลลัพธ์:
  ```json
  {
    "command_id": "cmd_e5f6g7h8",
    "action": "DISABLE_USER",
    "username": "emergency_admin",
    "status": "FAILED",
    "message": "Protected account: Cannot disable emergency local administrator"
  }
  ```
* **การจัดการฝั่ง Central IAM:** Engine ของ Central IAM รองรับสถานะ `FAILED` นี้โดยสมบูรณ์ จะบันทึกเหตุผลลงใน Audit Trail (`IamAuditLog`) และแสดงข้อความเตือนให้ผู้ดูแลระบบ CIAM ทราบอย่างชัดเจน โดยไม่ถือว่าเป็น Error ของระบบเชื่อมต่อ

##### 3. กฎเกณฑ์การตรวจจับ Online / Offline (Dead Man's Switch)
* **ความถี่ Heartbeat:** แนะนำให้ Spoke ยิง Heartbeat ทุก **120 วินาที (2 นาที)**
* **เงื่อนไขสถานะออนไลน์ (`ONLINE`):** เมื่อ CIAM ได้รับ Heartbeat ล่าสุดภายใน **300 วินาที (5 นาที)**
* **เงื่อนไขสถานะออฟไลน์ (`OFFLINE`):** หากเซิร์ฟเวอร์ On-Premise ไฟดับ, อินเทอร์เน็ตสำนักงานขัดข้อง หรือ Agent หยุดทำงานเกิน **5 นาที** CIAM จะปรับสถานะของระบบนี้เป็น **`🔴 ออฟไลน์`** โดยอัตโนมัติ และปุ่มบนหน้า Employee Portal จะถูกล็อกเป็น *"ระบบปิดปรับปรุงชั่วคราว (Offline)"* ทันที เพื่อป้องกันพนักงานเข้าใช้งานระบบที่ล่ม

---

#### D.4 มาตรฐานการซิงก์แบบสองทางและการสร้างปุ่มซิงก์ทันทีบนหน้าจอ Spoke (Two-Way Directory Reconciliation & Mandatory Immediate Sync Button)

เพื่อให้การจัดการบัญชีผู้ใช้งานระหว่าง Central IAM และระบบลูก Mode C ทำงานสอดประสานกันได้อย่างสมบูรณ์เทียบเท่าระบบ Cloud (Two-Way Equivalence):

##### 1. หลักการทำงาน Two-Way Reconciliation สำหรับ Mode C
1. **เมื่อมีการเพิ่มหรือมอบสิทธิ์บัญชีบน Central IAM:**  
   เช่น Admin กำหนดสิทธิ์ให้ `Ronnakorn.P` เข้าใช้งาน MTPulse ในระบบ CIAM (แสดงแท็ก `• MTPULSE` บนหน้าจอ CIAM)
2. **การตรวจจับความแตกต่าง (Reconciliation Diff):**  
   เมื่อ Spoke ส่งรายชื่อบัญชีขึ้นมาในรอบ Full Sync หรือ Heartbeat:
   * **กรณี CIAM มี แต่ Spoke ยังไม่มี:** CIAM จะส่งรายชื่อบัญชีที่ได้รับสิทธิ์ในฟิลด์ `assigned_accounts` และออกคำสั่ง **`PROVISION_USER`** ส่งกลับไปใน `pending_commands`
   * **กรณีพนักงานถูกระงับสิทธิ์บน CIAM (ลาออก / ย้ายแผนก):** หากใน Spoke บัญชียังเปิดใช้งานอยู่ (`is_active = true`) CIAM จะส่งคำสั่ง **`DISABLE_USER`** กลับไปสั่งปิดทันที
   * **กรณีพนักงานได้รับการเปิดสิทธิ์คืน:** หากใน Spoke บัญชีถูกปิดอยู่ CIAM จะส่งคำสั่ง **`ENABLE_USER`** กลับไปเปิดใช้งาน
3. **การประมวลผลฝั่ง Spoke (Local Auto-Creation):**  
   เมื่อ Spoke ได้รับคำสั่ง `PROVISION_USER`:
   * ให้สร้างบัญชีนั้นลงในตาราง `users` ของฐานข้อมูลตนเองทันที
   * กำหนด Role เริ่มต้นตามค่า `ciam_auto_provision_group` (เช่น `Viewer`)
   * ตั้งสถานะ `active = true`
   * **ผลลัพธ์:** ทั้ง Central IAM และ Spoke จะมี **จำนวนบัญชีผู้ใช้เท่ากัน และสถานะ Active/Inactive ของแต่ละบัญชีตรงกัน 100% ในทันที** โดยไม่จำเป็นต้องรอให้พนักงานคนนั้นกดล็อกอิน SSO เข้ามาก่อน

##### 2. ข้อบังคับหน้าจอ Spoke UI: ปุ่ม "ซิงก์บัญชีผู้ใช้กับ CIAM ทันที" (Mandatory Immediate Sync Button)
ระบบลูกที่เป็น Mode C **ต้องมีปุ่มสำหรับสั่งซิงก์ข้อมูลทันทีบนหน้าจอ System Setting** (ในแท็บ User Management หรือแท็บ Central IAM / AD):

* **ข้อความบนปุ่ม:** **`[ ⚡ ซิงก์บัญชีผู้ใช้กับ CIAM ทันที ]`** (Immediate Account Sync)
* **พฤติกรรมเมื่อผู้ดูแลระบบกดปุ่ม:**
  1. Frontend เรียก Internal API ของตนเอง เช่น `POST /api/settings/ciam-agent/sync-now`
  2. Spoke Backend สั่งให้ Agent ทำงานรอบพิเศษทันทีแบบ Synchronous (ไม่ต้องรอรอบเวลา 120 วินาที) โดยกำหนด `sync_type: "FULL_SYNC"`
  3. Agent ส่งรายชื่อบัญชีทั้งหมดที่มีในเครื่องขึ้นไปรายงานตัวที่ CIAM
  4. CIAM คำนวณความต่าง (Diff) และส่งคำสั่ง `PROVISION_USER`, `DISABLE_USER`, `ENABLE_USER` พร้อม `assigned_accounts` กลับมาใน Response ทันที
  5. Spoke Backend นำคำสั่งไปสร้างบัญชีที่ขาดลงฐานข้อมูล และปรับสถานะ Active/Inactive ให้ตรงกับ CIAM ทันที
  6. Frontend ทำการรีเฟรชตารางรายชื่อผู้ใช้ และแสดง Alert แจ้งผลสำเร็จ เช่น:  
     *"ซิงก์ข้อมูลกับ Central IAM สำเร็จ: ปรับปรุงสถานะตรงกัน 100% (สร้างใหม่ 1 บัญชี, ปรับสถานะ 0 บัญชี)"*

---

#### D.5 ตัวอย่างโค้ดมาตรฐานสำหรับ Developer ระบบลูก (Production-Ready Python Agent)
ทีมพัฒนา Spoke สามารถนำไฟล์สคริปต์นี้ (เช่น `ciam_agent.py`) ไปวางในโปรเจกต์ของระบบตนเอง และตั้งเวลารันได้ทันที:

```python
\"\"\"
ciam_agent.py — Reverse Heartbeat & Command Worker for On-Premise Spoke Applications
Organization: Window Asia Public Company Limited
Supported Mode: Mode C (Outbound Reverse Heartbeat & Command Queue)
\"\"\"

import time
import logging
import requests
from datetime import datetime

logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(message)s")
logger = logging.getLogger("ciam_spoke_agent")

# --- 1. การกำหนดค่าเชื่อมต่อ (ดึงจาก system_settings ใน DB หรือ Config File) ---
CIAM_BASE_URL = "https://ciam.windowasia.com"
APP_CODE = "mtpulse"                            # รหัสระบบลูกตัวพิมพ์เล็ก
SPOKE_CLIENT_ID = "mtpulse-spoke-client"        # Client ID ที่ลงทะเบียนไว้บน CIAM
SPOKE_API_KEY = "sec_mtpulse_mgmt_xxxxxxxxx"   # M2M API Key หรือ Client Secret
CIAM_FRAMEWORK_VERSION = "2.13.0"              # เวอร์ชัน Framework ที่ติดตั้งในระบบลูกนี้
HEARTBEAT_INTERVAL = 120                       # วินาที (2 นาที)

def execute_local_command(action: str, username: str, account_meta: dict = None) -> tuple[bool, str]:
    """
    ฟังก์ชันสำหรับจัดการฐานข้อมูลภายในระบบลูกเมื่อได้รับคำสั่งจาก CIAM
    * แก้ไขฟังก์ชันนี้ให้ปรับปรุงหรือสร้างผู้ใช้ในตาราง users หรือฐานข้อมูลจริงของระบบคุณ *
    """
    try:
        logger.info(f"⚡ กำลังดำเนินการคำสั่ง '{action}' สำหรับผู้ใช้ '{username}' ในระบบภายใน...")

        if action == "PROVISION_USER":
            meta = account_meta or {}
            full_name = meta.get("full_name") or username
            role = meta.get("role") or "Viewer"
            use_ad_auth = bool(meta.get("use_ad_auth", True))
            # ตัวอย่าง SQL / ORM สำหรับสร้างบัญชีหรืออัปเดตสิทธิ์จริงในระบบลูก (Idempotent):
            # existing = db.query(User).filter(func.lower(User.username) == username.lower()).first()
            # if not existing:
            #     db.add(User(username=username, full_name=full_name, role=role, use_ad_auth=use_ad_auth, is_active=True))
            #     db.commit()
            return True, f"User '{username}' provisioned locally (role={role}, use_ad_auth={use_ad_auth})."

        elif action == "DISABLE_USER":
            # 🛡️ Local Admin & Safety Protection: ป้องกันการปิดบัญชีผู้ดูแลระบบฉุกเฉิน
            PROTECTED_ACCOUNTS = {"admin", "superadmin", "emergency_admin", "local_admin"}
            if username.lower() in PROTECTED_ACCOUNTS:
                logger.warning(f"🛡️ ปฏิเสธคำสั่ง DISABLE_USER: บัญชี '{username}' เป็น Emergency Local Administrator ประจำระบบลูก")
                return False, f"Protected account: Cannot disable emergency local administrator '{username}'"

            # ตัวอย่าง SQL หรือ ORM ดำเนินการระงับสิทธิ์จริงในระบบลูก:
            # db.execute("UPDATE users SET is_active = FALSE WHERE username = ?", (username,))
            # db.execute("DELETE FROM user_active_sessions WHERE username = ?", (username,))
            return True, f"User '{username}' disabled and sessions revoked successfully."
            
        elif action == "ENABLE_USER":
            # db.execute("UPDATE users SET is_active = TRUE WHERE username = ?", (username,))
            return True, f"User '{username}' enabled successfully."
            
        return False, f"Unknown action: {action}"
    except Exception as exc:
        logger.error(f"❌ ดำเนินการคำสั่งไม่สำเร็จ: {exc}")
        return False, str(exc)

def fetch_local_accounts() -> list[dict]:
    """
    ฟังก์ชันดึงรายชื่อผู้ใช้ทั้งหมดจากฐานข้อมูลภายใน เพื่อส่งขึ้นไปกวาด Sync บน CIAM
    (เรียกเฉพาะเมื่อต้องการทำ Full Directory Sync)
    """
    # ตัวอย่างคืนค่าบัญชี:
    return [
        # {"username": "somchai", "full_name": "สมชาย ใจดี", "email": "somchai@wa.com", "role": "Staff", "use_ad_auth": True, "is_active": True}
    ]

def run_agent_cycle(is_full_sync: bool = False, previous_results: list = None) -> tuple[list, bool]:
    """
    ยิง Outbound POST 1 รอบไปยัง Central IAM:
    1. ส่ง Heartbeat
    2. ส่งผลลัพธ์คำสั่งรอบก่อนหน้า (ถ้ามี)
    3. สร้างบัญชีที่ได้รับมอบสิทธิ์จาก assigned_accounts และประมวลผลคำสั่งใหม่
    """
    endpoint = f"{CIAM_BASE_URL}/api/v1/agent/heartbeat"
    headers = {
        "Content-Type": "application/json",
        "X-Spoke-Client-ID": SPOKE_CLIENT_ID,
        "X-Spoke-API-Key": SPOKE_API_KEY,
        "X-Request-Timestamp": str(int(time.time()))
    }
    payload = {
        "app_code": APP_CODE,
        "status": "HEALTHY",
        "framework_version": CIAM_FRAMEWORK_VERSION,
        "sync_type": "FULL_SYNC" if is_full_sync else "HEARTBEAT",
        "command_results": previous_results or []
    }
    
    if is_full_sync:
        payload["accounts"] = fetch_local_accounts()

    try:
        res = requests.post(endpoint, json=payload, headers=headers, timeout=15)
        if res.status_code == 200:
            data = res.json()
            logger.info(f"✅ Heartbeat สำเร็จ: ตอบรับจาก CIAM ({data.get('server_time')})")

            # สร้างแผนที่ metadata ของบัญชีที่ CIAM มอบหมาย (รองรับทั้ง AD และ Local Account)
            assigned_map = {
                (a.get("username") or "").strip().lower(): a
                for a in (data.get("assigned_accounts") or [])
                if a.get("username")
            }

            # ตรวจสอบและประมวลผลคำสั่งที่ส่งมาจาก CIAM
            pending_commands = data.get("pending_commands", [])
            new_results = []
            should_sync_next = False
            for cmd in pending_commands:
                cmd_id = cmd["command_id"]
                action = cmd["action"]
                target_user = cmd["username"]

                # รองรับคำสั่งขอ Full Sync จากหน้าจอ CIAM หรือรอบ 04:00 น.
                if action == "REQUEST_FULL_SYNC":
                    logger.info("⚡ ได้รับคำสั่ง REQUEST_FULL_SYNC: เตรียมส่งข้อมูลบัญชีทั้งหมดในรอบถัดไป")
                    should_sync_next = True
                    new_results.append({
                        "command_id": cmd_id,
                        "action": action,
                        "username": target_user,
                        "status": "COMPLETED",
                        "message": "Full sync command acknowledged. Directory inventory will be pushed."
                    })
                else:
                    meta = assigned_map.get(target_user.strip().lower())
                    success, msg = execute_local_command(action, target_user, account_meta=meta)
                    new_results.append({
                        "command_id": cmd_id,
                        "action": action,
                        "username": target_user,
                        "status": "COMPLETED" if success else "FAILED",
                        "message": msg
                    })
            return new_results, should_sync_next
        else:
            logger.warning(f"⚠️ CIAM ตอบกลับสถานะ {res.status_code}: {res.text[:200]}")
            return previous_results or [], False
    except Exception as exc:
        logger.error(f"❌ ไม่สามารถเชื่อมต่อไปยัง Central IAM: {exc}")
        return previous_results or [], False

def main():
    logger.info(f"🚀 เริ่มต้นการทำงาน Window Asia CIAM Agent สำหรับระบบ '{APP_CODE}'")
    
    # รอบแรกสุด: ทำ Full Sync กวาดบัญชีขึ้น CIAM ทันทีที่สตาร์ท
    pending_results, force_sync = run_agent_cycle(is_full_sync=True)
    
    sync_counter = 0
    while True:
        try:
            time.sleep(HEARTBEAT_INTERVAL)
            sync_counter += 1
            
            # กวาด Full Directory Sync ทุกๆ 720 รอบ (ประมาณ 24 ชั่วโมง) หรือเมื่อได้รับคำสั่ง REQUEST_FULL_SYNC
            is_daily_sync = (sync_counter % 720 == 0) or force_sync
            
            pending_results, force_sync = run_agent_cycle(is_full_sync=is_daily_sync, previous_results=pending_results)
        except KeyboardInterrupt:
            logger.info("หยุดการทำงานของ Agent")
            break
        except Exception as exc:
            logger.error(f"ข้อผิดพลาดใน Loop: {exc}")
            time.sleep(30)

if __name__ == "__main__":
    main()
```

---

#### D.5 การตั้งเวลาให้ Agent ทำงานอัตโนมัติ (Deployment Options)

Developer สามารถเลือกติดตั้ง Agent ให้ทำงานตลอด 24 ชั่วโมงได้ 3 วิธี:

##### วิธีที่ 1: ติดตั้งเป็น Linux Systemd Service (แนะนำสำหรับ Linux Server)
สร้างไฟล์ `/etc/systemd/system/ciam-agent.service`:
```ini
[Unit]
Description=Window Asia Central IAM Spoke Reverse Agent
After=network.target

[Service]
Type=simple
User=root
WorkingDirectory=/var/www/mtpulse
ExecStart=/var/www/mtpulse/venv/bin/python /var/www/mtpulse/ciam_agent.py
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```
เปิดใช้งาน service:
```bash
sudo systemctl daemon-reload
sudo systemctl enable ciam-agent
sudo systemctl start ciam-agent
```

##### วิธีที่ 2: รันผ่าน Crontab บน Linux
```bash
# ส่ง Heartbeat ทุก 2 นาที
*/2 * * * * cd /var/www/mtpulse && /var/www/mtpulse/venv/bin/python ciam_agent.py --once >> /var/log/ciam_agent.log 2>&1
```

##### วิธีที่ 3: ตั้งเวลาผ่าน Windows Task Scheduler (สำหรับ Windows Server)
* Action: `Start a program`
* Program/script: `python.exe` (หรือ `pythonw.exe` เพื่อซ่อนหน้าต่าง cmd)
* Add arguments: `C:\inetpub\wwwroot\mtpulse\ciam_agent.py`
* Trigger: `At startup` หรือ `Daily, repeat every 2 minutes indefinitely`

---

#### D.6 ข้อกำหนดมาตรฐานการซิงก์สถานะสองทาง (True 2-Way Bi-directional Status Sync & Origin Tracking Standard)

เพื่อให้การจัดการสถานะบัญชี (เปิดใช้งาน / ระงับสิทธิ์) และการเพิ่ม/ลดสิทธิ์ระหว่าง Central IAM และระบบลูกทุกระบบ (Mode A, Mode B, Mode C) สอดคล้องตรงกัน 100% ตามหลักการ **"ใครเริ่มก่อน ส่งผลให้อีกฝั่งด้วย พร้อมป้ายระบุที่มาชัดเจน (First-Action Wins with Origin Tracking)"**:

##### 1. กฎการเปลี่ยนแปลงสถานะที่เริ่มจากระบบลูก (Spoke-Initiated Status Changes)
* หากผู้ดูแลระบบลูกทำการ **ปิดสิทธิ์ (Disable / Inactive)** หรือ **เปิดสิทธิ์ (Enable / Active)** บัญชีผู้ใช้ใดๆ ที่หลังบ้านของระบบตนเอง:
  1. ระบบลูกต้องส่งสถานะจริงล่าสุด (`is_active: false` หรือ `true`) ผ่านก้อนข้อมูล `accounts: [...]` ในรอบ Heartbeat / Full Sync (Mode C) หรือ Inventory Webhook (Mode A)
  2. เมื่อ Central IAM ได้รับข้อมูล:
     - CIAM จะทำการอัปเดตสถานะของบัญชีนั้นในระบบกลางตามทันที (`mapping.is_active_in_app = false/true`)
     - CIAM จะบันทึกที่มาของการเปลี่ยนสถานะเป็น **`status_origin = 'SPOKE_APP'`** พร้อมบันทึก `status_updated_at` และ `status_reason` เช่น *"ระงับสิทธิ์โดยระบบลูก (MTPulse)"*
     - **กฎเหล็กเพื่อป้องกันการเด้งคืน (No Blind Re-activation):** เมื่อสถานะล่าสุดระบุว่าระบบลูกเป็นผู้สั่งปิดเอง (`status_origin == 'SPOKE_APP'`) ในรอบ Sync หรือ Heartbeat ถัดไป Central IAM จะ **ไม่ส่งคำสั่ง `PROVISION_USER` หรือ `ENABLE_USER` ไปบังคับเปิดคืนให้ Spoke โดยเด็ดขาด** จนกว่าผู้ดูแลระบบจะสั่งเปิดใช้งานใหม่จากหน้าจอ CIAM Console
  3. **ข้อบังคับใน SSO Callback ของระบบลูก (SSO Callback Inactive Guard):**
     - หากบัญชีในระบบลูกถูกระงับสิทธิ์อยู่ (`users.is_active == false` ใน DB ของระบบลูก) แม้ผู้ใช้คนนั้นจะได้รับ SSO Token ที่ถูกต้องจาก Central IAM ระบบลูก **ต้องปฏิเสธการล็อกอิน (HTTP 403 Forbidden หรือแสดงหน้าแจ้งเตือนบัญชีถูกระงับสิทธิ์)**
     - ❌ **ห้ามสั่ง `user.is_active = True` คืนอัตโนมัติใน SSO Callback เด็ดขาด** หากบัญชีนั้นยังอยู่ในสถานะถูกระงับสิทธิ์จากฝั่งระบบลูก

##### 2. กฎการเปลี่ยนแปลงสถานะที่เริ่มจาก Central IAM (CIAM-Initiated Status Changes)
* หากผู้ดูแลระบบทำการ **ปิดสิทธิ์ (Disable)** หรือ **เปิดสิทธิ์ (Enable)** จากหน้าจอ Central IAM (`/directory`):
  1. CIAM จะทำการส่งคำสั่ง `DISABLE_USER` หรือ `ENABLE_USER` ไปยังระบบลูกทันที (ผ่าน Inbound Webhook สำหรับ Mode A หรือใส่คิวคำสั่งสำหรับ Mode C)
  2. CIAM บันทึกที่มาเป็น **`status_origin = 'CIAM_ADMIN'`**
  3. เมื่อระบบลูกได้รับคำสั่ง ให้ทำการอัปเดตฐานข้อมูลภายในของตนเอง (`UPDATE users SET is_active = ...`) และส่งผลการประมวลผลกลับมา

##### 3. กฎการรักษาสิทธิ์เพื่อป้องกันบัญชีหาย (Account Preservation & No Blind Deletion)
* **ปัญหาเดิม:** เมื่อผู้ดูแลระบบมอบสิทธิ์ให้พนักงานใน CIAM แต่ระบบลูกยังไม่ได้สร้างบัญชีลงในฐานข้อมูลจริง (เช่น เป็น Mode B ที่รอ JIT หรือ Mode C ที่รอ Agent) เมื่อถึงรอบ Auto-Sync (04:00 น.) CIAM ดึงรายชื่อมาแล้วไม่พบ Username นั้น จึงสั่งลบการผูกสิทธิ์ (`AppAccountMapping`) ทิ้ง ทำให้สิทธิ์ที่เคยมอบไว้ "หายไป"
* **มาตรฐานใหม่:**
  1. Central IAM จะ **ไม่ลบการผูกสิทธิ์ทิ้งแบบเงียบๆ** หากบัญชีนั้นถูกสร้างหรือมอบหมายจากระบบกลาง (`status_origin == 'CIAM_ADMIN'`) หรือยังมีสถานะ Active อยู่
  2. CIAM จะปรับสถานะการซิงก์เป็น **`PENDING_PROVISION`** (รอสร้างในระบบลูก) และคงการ์ดสิทธิ์ไว้บนหน้าจอ เพื่อรอให้ระบบลูกประมวลผลคำสั่งหรือพนักงานล็อกอิน SSO ครั้งแรกสำเร็จ
  3. **การลบการผูกสิทธิ์สำหรับบัญชีที่ถูกลบออกจากระบบลูก (Prune Stale Inactive Mappings):** หากเป็นบัญชีที่เคยมีสถานะถูกปิดใช้งานในระบบลูกแล้ว (`is_active_in_app == false` และ `status_origin != 'CIAM_ADMIN'`) และถูกลบออกจากฐานข้อมูลของระบบลูกแล้วจริง เมื่อระบบลูกส่ง Full Sync ขึ้นมา (ไม่ว่าจะผ่าน Inbound Webhook ของ Mode A หรือ Outbound Heartbeat / ปุ่มกด Immediate Sync ของ Mode C) Central IAM จะทำการลบการผูกสิทธิ์ (`AppAccountMapping`) ออกจากฐานข้อมูลกลางทันที พร้อมกวาดตัวตนกำพร้าที่ไม่มีระบบใดใช้งานแล้ว (`cleanup_orphan_identities`) ออกจากหน้า Directory
  4. การลบการผูกสิทธิ์โดยตรงจากผู้ดูแลระบบ จะเกิดขึ้นเมื่อกดปุ่ม "ยกเลิกสิทธิ์ระบบนี้" (Unassign / Revoke) จากหน้าจอ CIAM

---

#### D.7 ข้อกำหนดมาตรฐานการแบ่งแยกระบบ Direct Infra vs SSO Spoke, สิทธิ์ต่ำสุด, การเทียบเวลา และการล็อคสิทธิ์เด็ดขาดโดย Central IAM (Authority Lock Standard)

เพื่อให้สถาปัตยกรรมการควบคุมตัวตนขององค์กรมีความโปร่งใส แม่นยำ และลดความสับสนระหว่างระบบโครงสร้างพื้นฐานระดับ Core Network กับระบบงานสารสนเทศ (Spoke Business Applications):

##### 1. การแบ่งแยกระบบโครงสร้างพื้นฐาน (Direct Infrastructure Systems) ออกจากระบบลูก SSO
1. **ระบบประเภทโครงสร้างพื้นฐานตรง (Direct Infrastructure Systems เช่น pfSense HO, pfSense FAC, M365, SAP B1, Active Directory):**
   - เป็นระบบระดับเครือข่าย อีเมล หรือ ERP หลักขององค์กร ซึ่งไม่ได้เป็น SSO Spoke Client และ CIAM ทำหน้าที่เป็น **Inventory Auditor (อ่านข้อมูลและตรวจสอบบัญชีผี)** เท่านั้น ไม่สามารถส่งคำสั่ง Auto-Provisioning หรือสร้างบัญชีจากหน้า CIAM ไปยังระบบเหล่านี้ได้
   - **กฎเหล็กการแสดงผลสถานะ WAIT:** ระบบ Direct Infrastructure จะ **ไม่มีสถานะ WAIT (`PENDING_PROVISION`) โดยเด็ดขาด 100%**
   - หากในรอบซิงก์ 04:00 น. หรือ Immediate Sync ไม่พบบัญชีผู้ใช้ใน Live Inventory ของระบบเหล่านี้ ระบบ CIAM จะทำการตัด Mapping ออกจากตารางแสดงผลทันที เพื่อไม่ให้เกิดความเข้าใจผิดว่ากำลัง "รอระบบปลายทางสร้างบัญชี"
2. **ระบบลูกที่รองรับ SSO และการ Provisioning (Provisionable SSO Spokes เช่น IRM, QMS, MTPulse, QOL, WorkSync):**
   - เป็นระบบงานที่รองรับการมอบสิทธิ์และสร้างบัญชีจากส่วนกลาง (Centralized Access Assignment)
   - หากผู้ดูแลระบบ CIAM ทำการมอบสิทธิ์ระบบลูกเหล่านี้ให้กับพนักงาน แต่ระบบลูกยังไม่มีบัญชีใน Local Database ระบบจะคงสถานะ **`WAIT` (`PENDING_PROVISION`)** ไว้บนหน้าจออย่างถูกต้อง เพื่อรอคำสั่ง Provisioning ทำงาน หรือรอให้พนักงานล็อกอิน SSO ครั้งแรก (Just-In-Time)

##### 2. มาตรฐานการสร้างบัญชีตามหลักสิทธิ์ต่ำสุด (Least Privilege Auto-Provisioning)
* **การสร้างบัญชีผู้ใช้ใหม่ (User Creation Lifecycle):**
  1. ระบบลูกสามารถสร้างบัญชีผู้ใช้ใหม่ที่หน้างานหรือหลังบ้านของระบบตนเองได้ตาม Work Process ปกติ เมื่อถึงรอบซิงก์ 04:00 น. หรือเมื่อกดปุ่ม Immediate Sync ข้อมูลบัญชีจะวิ่งขึ้นมารายงานตัวที่ Central IAM Console โดยอัตโนมัติ
  2. ในกรณีที่สร้างหรือมอบหมายสิทธิ์จากหน้าจอ Central IAM ไปยังระบบลูก: ระบบลูก **ต้องกำหนดบทบาทเริ่มต้นด้วยสิทธิ์ต่ำสุดเสมอ (Lowest Privilege / Standard User / Viewer)** ตามกลุ่มที่กำหนดไว้ใน `ciam_auto_provision_group` ห้ามมอบหมายสิทธิ์ระดับสูง (Admin, Approver, Financial Privileges) ให้โดยพลการ
  3. หากพนักงานต้องการสิทธิ์เพิ่มเติม ให้ผู้ดูแลระบบของระบบลูกเป็นผู้ปรับระดับสิทธิ์ในระบบตนเอง หรือส่งคำร้องขอสิทธิ์ตามขั้นตอน IT Governance

##### 3. การเทียบเวลาเพื่อตัดสินสถานะจริง (Timestamp Reconciliation Standard)
* ในการซิงก์แลกเปลี่ยนสถานะผู้ใช้งาน (Active / Inactive) ระหว่าง Central IAM และระบบลูก (ทั้งรอบ Auto-Sync 04:00 น. และ Immediate Sync):
  - ระบบจะเปรียบเทียบวันเวลาที่มีการเปลี่ยนแปลงสถานะล่าสุดระหว่างทั้งสองฝั่ง:
    - เวลาที่สถานะถูกแก้ไขบน CIAM (`status_updated_at`)
    - เวลาที่สถานะถูกแก้ไขบน Spoke (`spoke_status_updated_at` หรือ `updated_at` จากก้อนข้อมูลบัญชี)
  - **หลักการ Timestamp Reconciliation:** ฝั่งที่มีการแก้ไข **ล่าสุดที่สุด (Latest Timestamp Wins)** จะเป็นฝ่ายชนะ และสถานะนั้นจะมีผลบังคับใช้ เพื่อให้ทั้งสองระบบมีข้อมูลสอดคล้องตรงกันตามการปฏิบัติงานจริง

##### 4. มาตรฐานการล็อคสิทธิ์เด็ดขาดโดย Central IAM (CIAM Authority Lock Standard)
* สำหรับบัญชีผู้ใช้ที่ผู้บริหาร IT หรือ Security Auditor ต้องการควบคุมอย่างเข้มงวดเป็นพิเศษ ป้องกันไม่ให้แอดมินระบบลูกแอบเปิดใช้งานหรือเปลี่ยนแปลงสถานะคืน:
  - ผู้ดูแลระบบ Super Admin ของ Central IAM สามารถกดปุ่ม **`[ 🔒 ล็อคสิทธิ์ ]` (`is_status_locked = true`)** ที่หน้ารายละเอียดผู้ใช้งาน (`/directory`)
  - **ผลบังคับใช้ระดับระบบ (Enforcement Rule):**
    1. เมื่อบัญชีนั้นถูกล็อคสิทธิ์ (`is_status_locked == true`) ไม่ว่าจะอยู่ในสถานะ `Active` หรือ `Inactive` ระบบลูกจะ **ไม่สามารถเปลี่ยนแปลงสถานะนี้ได้อีกต่อไป**
    2. ในรอบการซิงก์ หากระบบลูกส่งสถานะที่ขัดแย้งกับสถานะที่ CIAM ล็อคไว้ ระบบ CIAM จะ **ปฏิเสธการเปลี่ยนแปลงจาก Spoke ทันที (Reject Spoke Override)**
    3. ระบบ CIAM จะบันทึก Audit Log ชนิด **`SPOKE_OVERRIDE_REJECTED`** เพื่อแจ้งเตือนว่ามีความพยายามเปลี่ยนสถานะบัญชีที่ถูกล็อคโดยส่วนกลาง
    4. การปลดล็อคสามารถทำได้โดย Super Admin จากหน้าจอ Central IAM เท่านั้น ผ่านปุ่ม **`[ ปลดล็อค ]`**

---

## 4. มาตรฐานการบันทึก Audit Logs ในระบบลูก (Log Matrix Specification)

ระบบลูกทุกระบบต้องบันทึกเหตุการณ์ลงในตาราง `transaction_logs` ตามเงื่อนไขดังต่อไปนี้อย่างครบถ้วน:

> [!IMPORTANT]
> **ข้อบังคับ ISO 27001 & พ.ร.บ. ว่าด้วยการกระทำความผิดเกี่ยวกับคอมพิวเตอร์ (Mandatory Client IP Logging):**  
> ทุกธุรกรรมและทุกเหตุการณ์ที่บันทึกลงตาราง `transaction_logs` **ต้องระบุค่าในคอลัมน์ `ip_address` เสมอ (ห้ามเป็น NULL หรือ Empty String โดยเด็ดขาด)**:
> 1. กรณีคำขอผ่าน HTTP/Web/API: ให้สกัด IP ของผู้กระทำจริงจาก Reverse Proxy Header ตัวแรกสุด เช่น `X-Forwarded-For` (`req.headers.get("x-forwarded-for").split(",")[0].strip()`) หรือ `X-Real-IP` หากไม่มีให้ใช้ Client Remote Host
> 2. กรณีการทำงานอัตโนมัติภายในระบบ (Cron Job, Scheduler, Background Task, CIAM Agent Outbound): ให้ระบุเป็น `'127.0.0.1 (SYSTEM)'` เพื่อให้ทราบที่มาของการทำงานอย่างโปร่งใส

| Event Code | Category | Action | Status | Client IP (Mandatory) | Message ภาษาไทย | Triggered By | ข้อมูลในฟิลด์ Details (JSON String) |
| :--- | :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| **SSO-01** | `ciam_sso` | `login_success` | `success` | Client IP จริง | เข้าสู่ระบบผ่าน Central IAM SSO สำเร็จ: ผู้ใช้ '{username}' | `user:{username}` | `{"username":"...", "ciam_issuer":"...", "auth_method":"OIDC_PKCE_S256", "roles":{...}}` |
| **SSO-02** | `ciam_sso` | `login_failed` | `failed` | Client IP จริง | การยืนยันตัวตน SSO ล้มเหลว: {สาเหตุ} | `user:{username}` | `{"error":"SignatureVerificationFailed", "detail":"Token expired or tampered"}` |
| **SSO-03** | `ciam_sso` | `auto_provision_user` | `info` | `127.0.0.1 (SYSTEM)` หรือ Client IP | สร้างบัญชีผู้ใช้ใหม่อัตโนมัติจาก Central IAM: '{username}' | `system:ciam` | `{"username":"...", "email":"...", "group_assigned":"PU Staff", "claims":{...}}` |
| **SSO-04** | `ciam_sso` | `account_deactivated` | `warning` | Client IP จริง | ปฏิเสธการเข้าสู่ระบบ: บัญชีพนักงาน '{username}' ถูกระงับสิทธิ์ในระบบนี้ | `user:{username}` | `{"username":"...", "reason":"is_active is false"}` |
| **BG-01** | `security_break_glass` | `toggle_break_glass` | `warning` / `success` | Client IP จริง | สลับสถานะระบบ Break-Glass: {ENABLED/DISABLED} | `user:{admin_user}` | `{"break_glass_active":true, "reason":"...", "prev_state":false}` |
| **BG-02** | `security_break_glass` | `fallback_ad_login` | `success` | Client IP จริง | เข้าสู่ระบบผ่าน AD Gateway สำรองในช่วง Break-Glass: '{username}' | `user:{username}` | `{"username":"...", "gateway":"http://172.18.0.1:3100"}` |
| **CFG-01**| `system_setting` | `update_ciam_settings`| `success` | Client IP จริง | แก้ไขการตั้งค่าระบบ Central IAM SSO | `user:{admin_user}` | `{"changed_fields":["ciam_base_url","ciam_session_ttl_minutes"]}` |
| **TO-01** | `ciam_sso` | `session_idle_timeout` | `info` | Client IP จริง | ระบบตัดเซสชันและออกจากระบบอัตโนมัติเนื่องจากไม่มีการใช้งานเกินกำหนด (Idle Timeout) | `system:idle_timeout` | `{"idle_minutes": 30, "user": "{username}"}` |

---

## 5. มาตรฐานหน้าจอจัดการบน Frontend (UI Guidelines)

### 5.1 หน้าจอ System Settings (แท็บ "Central IAM SSO")
ให้ผู้พัฒนาฝั่ง Frontend สร้างฟอร์มการตั้งค่าในหน้าผู้ดูแลระบบ ประกอบด้วย:

1. **การ์ดสถานะการเชื่อมต่อ (Health & Status Banner):**
   * ป้ายไฟสถานะ: `🟢 เชื่อมต่อปกติ (Online)` หรือ `🔴 ไม่สามารถเชื่อมต่อได้ (Offline)`
   * ปุ่ม `[ ⚡ ทดสอบการเชื่อมต่อไปยัง Central IAM ]` เรียกใช้ API `POST /api/settings/ciam-sso/test-connection`
2. **ฟิลด์แบบฟอร์มการตั้งค่า:**
   * `Central IAM Base URL` (Text Input, เช่น `https://ciam.windowasia.com`)
   * `OIDC Client ID` (Text Input, เช่น `irm-spoke-client`)
   * `OIDC Client Secret` (Password Input มีปุ่มคลิกเพื่อเปิดดู และปุ่มสลับเพื่อกรอก Secret ใหม่)
   * `Active Directory Gateway URL` (Text Input, ค่าเริ่มต้น `http://172.18.0.1:3100`)
   * `กลุ่มสิทธิ์เริ่มต้น (Default Group)` (Dropdown รายชื่อ Group เช่น PU Staff, User)
   * `สวิตช์เปิด/ปิด SSO (Enforce SSO Toggle)`
3. **การ์ดสวิตช์ฉุกเฉิน (Break-Glass Emergency Panel):**
   * กล่องสีเหลือง/แดง พร้อมคำเตือน
   * สวิตช์เปิดโหมด Break-Glass (ต้องพิมพ์ยืนยันเหตุผลก่อนกดยืนยัน)
4. **ปุ่มสั่งซิงก์บัญชีผู้ใช้กับ CIAM ทันที (Mandatory Immediate Sync Button for Mode C):**
   * สำหรับระบบลูกที่เป็น Mode C (เช่น MTPulse): ต้องมีปุ่ม **`[ ⚡ ซิงก์บัญชีผู้ใช้กับ CIAM ทันที ]`** ในแท็บ User Management หรือแท็บ Central IAM
   * เมื่อคลิก ระบบจะส่ง Full Sync ไปยัง CIAM เพื่อตรวจเทียบและนำบัญชีที่ CIAM มอบหมายเพิ่มมาสร้างในเครื่องตนเองทันที รวมถึงปรับสถานะ Active/Inactive ให้ตรงกัน 100% โดยไม่ต้องรอรอบ 120 วินาที

---

### 5.2 มาตรฐานหน้าจอล็อกอินแบบ Responsive: คุ้นเคยเดิมบน Mobile 100% & เลือกได้ยืดหยุ่นบน Desktop (Mobile Familiarity & Desktop Dual-Option)

> [!IMPORTANT]
> **หลักการออกแบบหน้าจอล็อกอินระบบลูก (User-Centric Responsive Login Standard):**  
> จากการใช้งานจริงในองค์กร พนักงานแบ่งออกเป็น 2 กลุ่มอย่างชัดเจน:
> 1. **ผู้ใช้งานผ่าน Mobile (หน้างาน / คลังสินค้า / จัดซื้อ / ฝ่ายผลิต):** มักเข้าใช้งานแอปพลิเคชันนั้นๆ เพียงแอปเดียวบนโทรศัพท์มือถือ **หน้าตา Login ต้องแทบจะเหมือนเดิม 100%** เพื่อไม่ให้พนักงานรู้สึกว่ามีอะไรเปลี่ยนแปลงไปจากเดิมที่เคยใช้งาน
> 2. **ผู้ใช้งานผ่าน Desktop (สำนักงาน / แล็ปท็อป):** มักทำงานหลายระบบพร้อมกัน **ปุ่ม SSO ต้องมีขนาดกะทัดรัด (Compact)** และแสดงควบคู่ไปกับฟอร์มมาตรฐาน เพื่อเปิดโอกาสให้พนักงานเลือกวิธีล็อกอินตามความต้องการได้อย่างอิสระ

---

#### 1. รายละเอียดการแสดงผลแยกตามขนาดหน้าจอ (Responsive Behavior)

| มิติ / หน้าจอ | 📱 เข้าใช้งานด้วย Mobile (จอมือถือ / แท็บเล็ตหน้างาน) | 💻 เข้าใช้งานด้วย Desktop (คอมพิวเตอร์ / แล็ปท็อป) |
| :--- | :--- | :--- |
| **เป้าหมายประสบการณ์ (UX Goal)** | **คงความคุ้นเคยเดิม 100%** ไม่สะดุด ไม่สับสน | **เปิดโอกาสให้เลือก (Freedom of Choice)** รวดเร็วและสะดวก |
| **ฟอร์ม Username & Password** | **แสดงเด่นชัดเป็นฟอร์มหลักทันทีตั้งแต่เปิดหน้าจอ** (ไม่ต้องกดลิงก์ใดๆ เพื่อเปิด) | **แสดงควบคู่กันบนหน้าจอทันที** สามารถกรอกข้อมูลเข้าใช้งานได้ทันที |
| **ปุ่ม Sign In ของระบบเดิม** | เป็นปุ่มหลัก (Primary CTA) สีเด่นชัด ขนาดเต็มแผง | เป็นปุ่มมาตรฐานด้านล่างฟอร์ม |
| **ตำแหน่งและขนาดปุ่ม SSO** | **อยู่ด้านล่างต่อจากฟอร์มหลัก** คั่นด้วยเส้นแบ่ง `— หรือเข้าสู่ระบบด้วย —` ปุ่มขนาดกะทัดรัด (Secondary Option) ไม่แย่งความเด่น | **วางไว้ด้านบนฟอร์มหลัก** คั่นด้วย `— หรือเข้าสู่ระบบด้วยชื่อผู้ใช้งาน —` **ปุ่มขนาดเล็กลง (Compact height `py-2.5`, text-xs/sm)** ไม่ครอบงำหน้าจอ |

---

#### 2. พฤติกรรมตามสถานะระบบ (State-Driven Logic)

##### สถานการณ์ที่ 1: เปิดใช้งาน SSO ปกติ (`ciam_sso_enabled = true` และ `ciam_break_glass_active = false`)
* **บน Desktop:** แสดงปุ่ม SSO ขนาดกะทัดรัด (Compact Button) ด้านบนฟอร์ม คั่นด้วยเส้นแบ่ง `— หรือเข้าสู่ระบบด้วยชื่อผู้ใช้งาน —` ตามด้วยฟอร์ม Username & Password ปกติ
* **บน Mobile:** แสดงฟอร์ม Username & Password ดั้งเดิมเป็นหลัก พร้อมปุ่ม Submit สีเด่นชัด และมีเส้นแบ่ง `— หรือเข้าสู่ระบบด้วย —` พร้อมปุ่ม SSO ขนาดย่อมด้านล่างสุด
* **True SSO:** เมื่อกดปุ่ม SSO หากมีเซสชันเดิมบน Central IAM ระบบจะ Redirect แลก Token และเข้าสู่ระบบทันทีภายใน ~0.8 วินาที

##### สถานการณ์ที่ 2: ปิดใช้งาน SSO ในระบบลูก (`ciam_sso_enabled = false`)
* ❌ **ซ่อนปุ่ม SSO และเส้นแบ่งทั้งหมด 100%:** ไม่ต้องเรนเดอร์ปุ่ม SSO และไม่ต้องมีเส้นคั่นใดๆ ทั้งบน Desktop และ Mobile
* ❌ **ห้ามแสดงข้อความเตือนหรือคำว่า "สำรอง":** ห้ามขึ้นว่า "SSO Disabled" หรือ "เข้าสู่ระบบสำรอง"
* **ผลลัพธ์:** หน้าจอจะกลายเป็นฟอร์ม Login ดั้งเดิมของระบบลูก 100%

##### สถานการณ์ที่ 3: โหมดฉุกเฉิน Break-Glass (`ciam_break_glass_active = true`)
* แสดงกล่องแจ้งเตือนสีส้ม/เหลืองด้านบน: `⚠️ ระบบอยู่ในโหมดฉุกเฉิน (Break-Glass Active) - กรุณาเข้าใช้งานด้วยรหัสผ่านตรง`
* ซ่อนปุ่ม SSO และให้พนักงานล็อกอินผ่านฟอร์ม Username / Password ดั้งเดิมตรงไปยังระบบหรือ AD Gateway

---

#### 3. ตัวอย่างโค้ดมาตรฐานสำหรับ Dev ระบบลูก (React / Next.js + Tailwind CSS)

ทีมพัฒนาของแต่ละ Spoke สามารถนำโครงสร้าง JSX และ Tailwind Responsive Classes (`hidden md:block` และ `block md:hidden`) ไปปรับใช้ได้ทันที:

```tsx
export default function SpokeLoginPage() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [ssoConfig, setSsoConfig] = useState({ sso_enabled: true, break_glass_active: false });

  return (
    <div className="w-full max-w-md bg-slate-900 rounded-2xl p-6 sm:p-8 border border-slate-800">
      {/* 1. Header & Logo ระบบลูก */}
      <div className="text-center mb-6">
        <div className="w-12 h-12 mx-auto mb-3 rounded-xl bg-blue-600 flex items-center justify-center font-bold text-white">
          APP
        </div>
        <h1 className="text-xl font-bold text-white">ชื่อระบบงาน (Spoke App)</h1>
        <p className="text-xs text-slate-400 mt-1">คำอธิบายระบบงาน</p>
      </div>

      {/* 2. Desktop SSO Button: ขนาดย่อมลงมา (Compact) อยู่ด้านบนสำหรับ Desktop */}
      {ssoConfig?.sso_enabled && !ssoConfig.break_glass_active && (
        <div className="hidden md:block mb-5">
          <button
            type="button"
            onClick={handleCiamSso}
            className="w-full py-2.5 px-3 bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-500 hover:to-indigo-500 text-white font-medium text-xs rounded-xl shadow-md flex items-center justify-center gap-2 transition cursor-pointer"
          >
            <span>🛡️ เข้าสู่ระบบด้วย Window Asia SSO ✨</span>
          </button>
          
          <div className="relative my-4">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-slate-800" />
            </div>
            <div className="relative flex justify-center text-[11px]">
              <span className="bg-slate-900 px-3 text-slate-500">หรือเข้าสู่ระบบด้วยชื่อผู้ใช้งาน</span>
            </div>
          </div>
        </div>
      )}

      {/* 3. Standard Login Form: แสดงเด่นชัดเสมอ ทั้งบน Mobile และ Desktop */}
      <form onSubmit={handleSubmit} className="space-y-4">
        <div>
          <label className="block text-xs font-semibold text-slate-300 mb-1.5">ชื่อผู้ใช้งาน (Username)</label>
          <input
            type="text"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
            placeholder="ชื่อผู้ใช้งาน AD หรือ Local"
            className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm text-white focus:outline-none focus:border-blue-500"
          />
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-300 mb-1.5">รหัสผ่าน (Password)</label>
          <input
            type="password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            placeholder="กรอกรหัสผ่าน"
            className="w-full px-3.5 py-2.5 bg-slate-950 border border-slate-800 rounded-xl text-sm text-white focus:outline-none focus:border-blue-500"
          />
        </div>

        {/* ปุ่มเข้าสู่ระบบหลัก (Primary CTA) */}
        <button
          type="submit"
          className="w-full mt-2 py-2.5 px-4 bg-blue-600 hover:bg-blue-500 text-white font-semibold text-sm rounded-xl shadow-md transition cursor-pointer"
        >
          เข้าสู่ระบบ (Sign In)
        </button>
      </form>

      {/* 4. Mobile Secondary SSO: อยู่ด้านล่างฟอร์มหลักในขนาดกะทัดรัด สำหรับจอมือถือ */}
      {ssoConfig?.sso_enabled && !ssoConfig.break_glass_active && (
        <div className="block md:hidden pt-4 mt-1">
          <div className="relative mb-3">
            <div className="absolute inset-0 flex items-center">
              <div className="w-full border-t border-slate-800" />
            </div>
            <div className="relative flex justify-center text-[10px]">
              <span className="bg-slate-900 px-2.5 text-slate-500">หรือเข้าสู่ระบบด้วย</span>
            </div>
          </div>
          <button
            type="button"
            onClick={handleCiamSso}
            className="w-full py-2.5 px-3 bg-slate-800 hover:bg-slate-700 border border-slate-700 text-slate-300 hover:text-white text-xs rounded-xl flex items-center justify-center gap-2 transition cursor-pointer"
          >
            <span>🛡️ Window Asia SSO ✨</span>
          </button>
        </div>
      )}
    </div>
  );
}
```

---

### 5.3 มาตรฐานการออกจากระบบและการหมดอายุของเซสชัน (Entry-Origin-Aware Logout & Strict Local Isolation — v2.19.0)

เพื่อไม่ให้ผู้ใช้ที่ล็อกอินตรงบน Spoke App (ทั้งแบบ Local Account หรือเข้า URL ของ Spoke ตรงๆ แล้วกดปุ่ม SSO) ถูกดีดกลับไปหน้า **Central IAM SSO Portal (`/portal`)** โดยไม่ได้ตั้งใจ ระบบลูกทุกระบบต้องบันทึก **วิธีการยืนยันตัวตนของเซสชันปัจจุบัน (`auth_provider`)** และ **ต้นทางการเข้าใช้งาน (`launch_origin`)** ไว้ใน Session/Token จริง (ห้ามอนุมานจาก `ciam_enabled`, `user.ciam_sub`, หรือ `is_ad_user`) และปฏิบัติตามตาราง 3 กรณีดังนี้:

| กรณีการใช้งาน | ค่าที่ต้องบันทึกใน Session | เมื่อกด Logout เอง (Manual) | เมื่อโดน Idle Timeout / 401 |
| :--- | :--- | :--- | :--- |
| **1. Login Local / Break-Glass ตรงที่ Spoke** | `auth_provider = "local"`<br>`launch_origin = "direct"` | ล้าง Session Spoke ➔ **`/login` ของ Spoke เท่านั้น** (ห้ามเรียก CIAM) | ล้าง Session Spoke ➔ **`/login?reason=idle_timeout` ของ Spoke เท่านั้น** (ห้ามเรียก CIAM) |
| **2. เข้า Spoke ตรงๆ แล้วกดปุ่ม SSO** *(ไม่ได้เปิดจาก `/portal`)* | `auth_provider = "sso"`<br>`launch_origin = "direct"` | ล้าง Session Spoke ➔ เรียก CIAM `/api/v1/oauth/logout?full_logout=1&post_logout_redirect_uri=<encoded_spoke_login_url>` (ล้าง CIAM Session แล้ว**กลับมาหยุดที่ `/login` ของ Spoke**) | ล้าง Session Spoke ➔ เรียก CIAM `/api/v1/oauth/logout?full_logout=1&reason=idle_timeout&post_logout_redirect_uri=<encoded_spoke_login_url?reason=idle_timeout>` |
| **3. เปิดแอปจาก CIAM SSO Portal (`/portal`)** *(CIAM แนบ `?launch=portal` ให้)* | `auth_provider = "sso"`<br>`launch_origin = "portal"` | ล้าง Session Spoke ➔ เรียก CIAM `/api/v1/oauth/logout?return_to_portal=1&post_logout_redirect_uri=<encoded_spoke_login_url>` *(กลับ `/portal` เฉพาะเมื่อ CIAM Session ยัง Active; ถ้าไม่มี CIAM Session จะกลับไป `/login` ของ Spoke)* | ล้าง Session Spoke ➔ เรียก CIAM `/api/v1/oauth/logout?full_logout=1&reason=idle_timeout&post_logout_redirect_uri=<encoded_spoke_login_url?reason=idle_timeout>` |

> [!CAUTION]
> **ข้อห้ามเด็ดขาดฝั่ง Spoke App (Anti-Patterns):**
> 1. **ห้ามใช้ `else { window.location.href = ciamPortalUrl }`:** ค่า Default Fallback เมื่อไม่ทราบที่มาหรือไม่มี Session ต้องกลับไปยัง `/login` ของ Spoke App เสมอ (Positive-Check Only: จะไป `/portal` ได้เฉพาะเมื่อ `auth_provider === "sso"` และ `launch_origin === "portal"` เท่านั้น)
> 2. **ห้ามเช็คจาก `ciam_enabled`, `user.ciam_sub` หรือ `is_ad_user`:** พนักงานคนเดียวกันอาจมี `ciam_sub` ผูกอยู่ใน DB แต่รอบนี้เข้ามาล็อกอินด้วย Local Password ตรงที่ Spoke App การตัดสินใจต้องอิง **Session ปัจจุบัน** เท่านั้น
> 3. **ห้าม Redirect ไป `/portal` ตรงๆ ในกรณีเข้า Spoke ตรงๆ:** ผู้ใช้ที่เปิด URL ของ Spoke ตรงๆ แล้วกดปุ่ม SSO เมื่อกด Logout ควรกลับมาที่หน้า `/login` ของ Spoke โดยล้าง Session ทั้ง Spoke และ CIAM (`full_logout=1`) อย่างสมบูรณ์

---

## 6. ลำดับขั้นตอนการพัฒนาสำหรับทีม Dev (Step-by-Step Implementation Checklist)

1. [ ] **สร้างตารางและ Seed ข้อมูล:** ตรวจสอบตาราง `system_settings` และใส่ Seed Keys สำหรับหมวด `central_iam`
2. [ ] **ปรับปรุง Service Config:** เปลี่ยน `get_sso_client()` ให้อ่านค่าจากตาราง `system_settings` (ไม่ใช่จากไฟล์ `.env`)
3. [ ] **สร้าง API Channel หมวด A (Settings):** พัฒนา Endpoint `GET`, `PUT`, และ `POST /test-connection` สำหรับ System Settings
4. [ ] **เชื่อมโยงการบันทึก Audit Logs:** ติดตั้งคำสั่ง `record_transaction_log` ตาม Event Code ทั้ง 7 เคส ในตารางข้อ 4
5. [ ] **ทดสอบบน VPS:** 
   * เข้าหน้า System Settings บนแอปพลิเคชัน
   * ระบุ `ciam_base_url` และกดปุ่มทดสอบการเชื่อมต่อ
   * ตรวจสอบว่าหน้า Login แสดงปุ่ม *"เข้าสู่ระบบด้วย Central IAM (SSO)"*
   * ทดสอบคลิกเข้าใช้งานจริง และตรวจสอบตาราง `transaction_logs` ว่ามีข้อมูลครบถ้วน

---

## 7. มาตรฐานการซิงก์ข้อมูลอัตโนมัติประจำวัน (Daily Scheduled Sync & Manual Trigger)

เพื่อให้ข้อมูลสถานะบัญชีพนักงานและเวลาใช้งานล่าสุดข้ามระบบ (Cross-System Activity) มีความแม่นยำสูงสุด Central IAM ได้กำหนดมาตรฐานรอบการซิงก์ข้อมูลดังนี้:

1. **รอบการซิงก์อัตโนมัติ (Automated Daily Schedule):**
   * ระบบ Central IAM จะเริ่มกระบวนการซิงก์ข้อมูลรอบประจำวันทุกวันเวลา **04:00 AM (เวลาไทย Asia/Bangkok, GMT+7)**
   * เป็นช่วงเวลาที่มีปริมาณการใช้งานระบบต่ำ (Off-Peak Hours) ป้องกันผลกระทบต่อภาระการทำงานของเซิร์ฟเวอร์ (Server Load)
   * ข้อมูลสรุปสถานะการเข้าใช้งานและบัญชีคงค้างจะพร้อมแสดงผลบน Dashboard ให้ฝ่ายบุคคล (HR) และผู้บริหารก่อนเวลาเริ่มงาน 08:00 น.
2. **การสั่งซิงก์ด้วยตนเอง (On-Demand Manual Sync):**
   * **ปุ่มซิงก์แยกตามระบบ (Per-App Sync):** อยู่ที่การ์ดของแต่ละระบบ สามารถกดเพื่อตรวจสอบสถานะของระบบใดระบบหนึ่งได้ทันที
   * **ปุ่มซิงก์ทุกระบบพร้อมกัน (Sync All):** ปุ่ม `[ ⚡ ซิงก์ทุกระบบทันที ]` ที่ส่วนหัวของหน้า Applications สำหรับผู้ดูแลระบบที่ต้องการให้ทุก Spoke อัปเดตข้อมูลพร้อมกันในทันที
3. **การตั้งค่ากำหนดเวลา (Customizable Schedule):**
   * ผู้ดูแลระบบสามารถปรับเปลี่ยนเวลาซิงก์ หรือเปิด/ปิดระบบ Auto-Sync ได้ผ่านหน้าต่าง **"กำหนดเวลาซิงก์อัตโนมัติ"** บนหน้าเว็บ Central IAM

---

## 8. นโยบายการตรวจสอบ Active Directory (AD Read-Only Audit Policy)

เพื่อให้เป็นไปตามมาตรฐานความปลอดภัยข้อมูลสารสนเทศ (ISO 27001 / Zero Trust Architecture) และหลักการจำกัดสิทธิ์ขั้นต่ำ (Principle of Least Privilege):

1. **บทบาทการทำงานแบบ Read-Only Audit:**
   * การเชื่อมต่อของ Central IAM ไปยัง Active Directory Domain Services (AD DS) กำหนดให้ใช้สิทธิ์ระดับ **อ่านอย่างเดียว (Read-Only)**
   * Central IAM จะดึงเฉพาะรายชื่อพนักงาน (`sAMAccountName`, `displayName`, `mail`, `department`, `employeeID`) และตรวจสอบสถานะ Flag `userAccountControl` (512 = Enabled, 514 = Disabled)
2. **การไม่แตะต้อง Domain Controller (Zero-Risk Operations):**
   * Central IAM **ไม่มีความจำเป็นและไม่ได้รับอนุญาตให้ส่งคำสั่งแก้ไขหรือ Disable บัญชีบน AD Domain Controller โดยตรง**
   * ขั้นตอนการระงับหรือปิดบัญชีบน AD ยังคงเป็นหน้าที่ตามขั้นตอนทางการของ IT Helpdesk / ฝ่ายบุคคล (HR)
3. **การตัดสิทธิ์เฉพาะระบบลูก (Targeted Spoke Deprovisioning):**
   * หน้าที่สำคัญของ Central IAM คือการเป็น **Governance & Reconciliation Hub**
   * เมื่อตรวจพบว่าบัญชีบน AD ถูกปิดใช้งาน (`userAccountControl` = 514) แต่ในระบบลูก (เช่น IRM, QOL, SAP B1) ยังเปิดค้างอยู่ ระบบจะระบุเป็น **"บัญชีผี (Discrepancy)"** และส่งคำสั่งระงับสิทธิ์ (Deprovision) ไปยังระบบลูกเป้าหมายเพื่อปิดความเสี่ยงทันที โดยไม่รบกวน AD DC

---

## 9. สรุปความสัมพันธ์ด้านการยืนยันตัวตนกับ Active Directory (AD Authentication Clarification)

> [!NOTE]
> **คำถามพบบ่อย: ทำไมนักพัฒนาระบบลูกถึงไม่ต้องเชื่อมต่อกับ Active Directory / LDAP โดยตรง?**
> 
> ในสถาปัตยกรรม Central IAM บริษัท วินโดว์ เอเชีย จำกัด (มหาชน):
> 1. **Central IAM ทำหน้าที่เป็น Identity Provider (IdP) กลางเพียงจุดเดียว:**
>    * เมื่อผู้ใช้คลิก *"เข้าสู่ระบบด้วย Central IAM (SSO)"* ระบบลูกจะ Redirect ผู้ใช้มายังหน้าล็อกอินของ Central IAM
>    * Central IAM จะทำการตรวจสอบชื่อผู้ใช้และรหัสผ่านกับ Domain Controller (ผ่าน AD Proxy Service ภายใน) โดยตรง
> 2. **ความปลอดภัยระดับสูงสุด (Zero Domain Exposure):**
>    * ระบบลูก **ไม่ต้องเปิด Port 389/636 (LDAP) ข้ามเครือข่าย**
>    * ระบบลูก **ไม่ต้องเก็บ Service Account หรือรหัสผ่านของ Domain Controller ไว้ในซอร์สโค้ด**
>    * ระบบลูกเพียงแค่รอรับ JWT Token (RS256) ที่ผ่านการพิสูจน์ตัวตนจาก AD แล้วเท่านั้น
> 3. **โหมดสำรองฉุกเฉิน (Break-Glass Mode):**
>    * เฉพาะในกรณีที่ระบบคลาวด์หรือเน็ตเวิร์กของ Central IAM ขัดข้อง ระบบลูกสามารถเปิดใช้งาน `ciam_break_glass_active = true` เพื่อสลับไปยืนยันตัวตนตรงกับ Local AD Gateway (`http://172.18.0.1:3100`) ผ่าน API ได้ทันที

---

## 10. โค้ดตัวอย่างพร้อมใช้งานสำหรับทีม Developer (Implementation Boilerplate)

### 10.1 ตัวอย่าง Python (FastAPI): Group C Inbound Directory & Governance Channel (ตามมาตรฐาน IRM)

```python
from datetime import datetime
from typing import Optional, List
from fastapi import APIRouter, Header, HTTPException, Depends, Request, status
from pydantic import BaseModel

router = APIRouter(prefix="/api/v1/directory", tags=["Central Management"])

# ดึงค่า M2M Key จากตาราง system_settings (key: ciam_m2m_key) หรือค่าคงที่
EXPECTED_M2M_KEY = "sec_your_app_mgmt_key_here"
ALLOWED_CIAM_IP = "157.173.219.153" # IP ของเซิร์ฟเวอร์ Central IAM

def verify_ciam_management_access(
    request: Request,
    x_management_api_key: Optional[str] = Header(None, alias="X-Management-API-Key"),
):
    # 1. ตรวจสอบ M2M API Key
    if not x_management_api_key or x_management_api_key != EXPECTED_M2M_KEY:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or missing X-Management-API-Key header.",
        )
    # 2. ตรวจสอบ IP Whitelist (อ่าน X-CIAM-Origin-IP ก่อน X-Forwarded-For เพื่อไม่ให้ Reverse Proxy เขียนทับ)
    raw_ip = (
        request.headers.get("x-ciam-origin-ip")
        or request.headers.get("x-origin-ip")
        or request.headers.get("x-forwarded-for")
        or (request.client.host if request.client else "unknown")
    )
    client_ip = raw_ip.split(",")[0].strip() if raw_ip else "unknown"
    if client_ip not in [ALLOWED_CIAM_IP, "127.0.0.1", "localhost", "::1", "172.18.0.1"]:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=f"IP {client_ip} not allowed")
    return {"client_ip": client_ip}

class CreateAccountRequest(BaseModel):
    username: str
    full_name: str
    email: Optional[str] = None
    department: Optional[str] = None
    group_name: Optional[str] = None
    use_ad_auth: bool = True
    password: Optional[str] = None
    must_change_password: Optional[bool] = True
    created_by: Optional[str] = "Central-IAM-Service"

class UpdateStatusRequest(BaseModel):
    is_active: bool
    reason: Optional[str] = "Status updated via Central Management API"
    updated_by: Optional[str] = "Central-IAM-Service"

@router.get("/accounts", dependencies=[Depends(verify_ciam_management_access)])
def list_accounts_for_ciam(status: str = "all", department: Optional[str] = None, search: Optional[str] = None):
    """ใช้ทั้ง Ping/Health Check และ Reconciliation ประจำวันเวลา 04:00 น."""
    # TODO: Query จากตาราง users ในฐานข้อมูลของระบบลูก
    return {
        "application_name": "My Spoke Application",
        "framework_version": "2.13.0",
        "total_accounts": 1,
        "active_accounts": 1,
        "inactive_accounts": 0,
        "accounts": [
            {
                "id": 1,
                "username": "somchai.p",
                "full_name": "นายสมชาย พร้อมพงษ์",
                "email": "somchai.p@windowasia.com",
                "department": "Purchasing",
                "group_name": "PU User",
                "use_ad_auth": True,
                "is_active": True,
                "last_login_at": "2026-09-30T08:30:00Z",
                "created_at": "2026-09-20T10:00:00Z",
                "updated_at": "2026-09-30T08:30:00Z"
            }
        ]
    }

@router.post("/accounts", status_code=status.HTTP_201_CREATED, dependencies=[Depends(verify_ciam_management_access)])
def create_account_from_ciam(payload: CreateAccountRequest, db = Depends(get_db)):
    """
    สร้างหรือ Provision บัญชีผู้ใช้ใหม่จาก Central IAM ลงฐานข้อมูลจริง
    - หาก use_ad_auth=True: สร้างบัญชีที่ยืนยันตัวตนผ่าน AD/SSO
    - หาก use_ad_auth=False และมี payload.password: Hash ด้วย bcrypt เพื่อให้ Login ตรงได้ด้วย
    """
    import bcrypt, secrets
    from sqlalchemy import func

    existing = db.query(User).filter(func.lower(User.username) == payload.username.strip().lower()).first()
    if existing:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=f"User '{payload.username}' already exists")

    raw_pwd = payload.password if (not payload.use_ad_auth and payload.password) else secrets.token_urlsafe(24)
    hashed_pwd = bcrypt.hashpw(raw_pwd.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")

    new_user = User(
        username=payload.username.strip(),
        full_name=payload.full_name.strip(),
        email=payload.email,
        department=payload.department,
        role=payload.group_name or "Standard User",
        use_ad_auth=bool(payload.use_ad_auth),
        hashed_password=hashed_pwd,
        must_change_password=bool(payload.must_change_password) if not payload.use_ad_auth else False,
        password_changed_at=datetime.now(),
        is_active=True,
    )
    db.add(new_user)
    db.commit()
    db.refresh(new_user)

    return {
        "success": True,
        "id": new_user.id,
        "username": new_user.username,
        "message": f"Account '{new_user.username}' created successfully.",
        "group_name": new_user.role,
        "use_ad_auth": new_user.use_ad_auth,
        "is_active": True,
        "created_at": datetime.now()
    }

@router.patch("/accounts/{username}/status", dependencies=[Depends(verify_ciam_management_access)])
def update_account_status_from_ciam(username: str, payload: UpdateStatusRequest):
    """1-Click Offboarding (ระงับสิทธิ์ทันที) หรือ คืนสิทธิ์การใช้งาน"""
    # TODO: อัปเดต user.is_active = payload.is_active
    # TODO: ถ้า payload.is_active == False ให้เตะ Session และ Revoke Refresh Tokens ทั้งหมดทันที
    return {
        "username": username,
        "is_active": payload.is_active,
        "message": f"Status for '{username}' updated successfully.",
        "updated_at": datetime.now()
    }
```

### 10.2 ตัวอย่าง Node.js (Express.js): Group C Inbound Directory Channel

```javascript
const express = require('express');
const router = express.Router();

const EXPECTED_M2M_KEY = process.env.CIAM_M2M_KEY || "sec_your_app_mgmt_key_here";
const ALLOWED_CIAM_IP = "157.173.219.153";

// Middleware ตรวจสอบความปลอดภัย (API Key + X-CIAM-Origin-IP)
function extractCiamOriginIp(req) {
  return (
    (req.headers['x-ciam-origin-ip'] || '').split(',')[0].trim() ||
    (req.headers['x-origin-ip'] || '').split(',')[0].trim() ||
    (req.headers['x-forwarded-for'] || '').split(',')[0].trim() ||
    (req.socket?.remoteAddress || '').replace(/^::ffff:/, '') ||
    'unknown'
  );
}

function verifyCiamManagementAccess(req, res, next) {
  const apiKey = req.headers['x-management-api-key'];
  if (!apiKey || apiKey !== EXPECTED_M2M_KEY) {
    return res.status(401).json({ status: "FAILED", message: "Invalid or missing X-Management-API-Key" });
  }
  const clientIp = extractCiamOriginIp(req);
  const whitelist = new Set([ALLOWED_CIAM_IP, "127.0.0.1", "localhost", "::1", "172.18.0.1"]);
  if (!whitelist.has(clientIp)) {
    return res.status(403).json({ status: "FAILED", message: `IP ${clientIp} not allowed` });
  }
  req.ciamOriginIp = clientIp;
  next();
}

// 1. Directory Inventory & Health Check
router.get('/api/v1/directory/accounts', verifyCiamManagementAccess, async (req, res) => {
  // TODO: Query users จากฐานข้อมูล
  res.json({
    application_name: "Node Spoke App",
    framework_version: "2.13.0",
    total_accounts: 1,
    active_accounts: 1,
    inactive_accounts: 0,
    accounts: [
      {
        id: 1,
        username: "somchai.p",
        full_name: "นายสมชาย พร้อมพงษ์",
        email: "somchai.p@windowasia.com",
        department: "Purchasing",
        group_name: "Standard User",
        use_ad_auth: true,
        is_active: true,
        created_at: new Date()
      }
    ]
  });
});

// 2. Remote User Provisioning (ต้องบันทึกลง DB จริงก่อนตอบ 201 Created)
router.post('/api/v1/directory/accounts', verifyCiamManagementAccess, async (req, res) => {
  const { username, full_name, email, department, group_name, use_ad_auth = true, password, must_change_password = true } = req.body || {};
  const cleanUsername = String(username || '').trim();
  if (!cleanUsername) {
    return res.status(400).json({ error: 'username_required' });
  }

  // ตรวจสอบบัญชีซ้ำใน DB (Case-insensitive) -> หากมีอยู่แล้วให้ตอบ 409 Conflict
  const existing = await db.findUserByUsername(cleanUsername);
  if (existing) {
    return res.status(409).json({ error: 'account_exists', username: existing.username });
  }

  // หากเป็น Local Account และมีรหัสผ่านเริ่มต้นส่งมาจาก CIAM ให้ Hash ด้วย bcrypt
  const rawPwd = (!use_ad_auth && password) ? String(password) : crypto.randomBytes(24).toString('hex');
  const passwordHash = await bcrypt.hash(rawPwd, 10);

  const created = await db.insertUser({
    username: cleanUsername,
    full_name: full_name || cleanUsername,
    email: email || null,
    department: department || null,
    role: group_name || 'Standard User',
    use_ad_auth: Boolean(use_ad_auth),
    password_hash: passwordHash,
    must_change_password: !use_ad_auth ? Boolean(must_change_password) : false,
    password_changed_at: new Date(),
    is_active: true
  });

  res.status(201).json({
    success: true,
    id: created.id,
    username: created.username,
    message: `Account '${created.username}' provisioned successfully`,
    use_ad_auth: created.use_ad_auth,
    is_active: true,
    created_at: new Date()
  });
});

// 3. 1-Click Offboarding & Reactivate
router.patch('/api/v1/directory/accounts/:username/status', verifyCiamManagementAccess, async (req, res) => {
  const { username } = req.params;
  const { is_active, reason } = req.body;
  // TODO: อัปเดต is_active และถ้า false ให้เตะ Session ออกจากระบบทันที
  res.json({
    username,
    is_active,
    message: `Account status updated to ${is_active}`,
    updated_at: new Date()
  });
});

module.exports = router;
```

---

### 10.3 ตัวอย่างการทำ SSO Client ฝั่งระบบลูก (Python FastAPI / Backend)

ตัวอย่างโค้ดที่ระบบลูกนำไปใช้สำหรับ:
1. สร้าง PKCE และส่ง User ไปหน้า Login ของ Central IAM
2. รับ Callback แลก Token และตรวจสอบสิทธิ์พนักงานจาก Active Directory

```python
import hashlib
import base64
import secrets
import httpx
import jwt # pip install pyjwt cryptography
from fastapi import APIRouter, Request, HTTPException
from fastapi.responses import RedirectResponse
from pydantic import BaseModel

router = APIRouter(prefix="/api/auth/sso", tags=["SSO Client"])

CIAM_BASE_URL = "https://ciam.windowasia.com"
CLIENT_ID = "irm-spoke-client"                  # ดึงจาก system_settings
CLIENT_SECRET = "sec_irm_oauth_secret_2026"     # ดึงจาก system_settings
REDIRECT_URI = "https://irm.windowasia.com/auth/callback"

# เก็บ code_verifier ชั่วคราว (ใน Production ควรเก็บใน Redis หรือ Encrypted Session Cookie)
pkce_sessions = {}

def base64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode('utf-8').replace('=', '')

@router.get("/login")
def sso_login():
    """Step 1: สร้าง PKCE S256 Challenge และ Redirect ผู้ใช้ไปที่ Central IAM"""
    # 1. สร้าง Code Verifier & Challenge
    verifier = base64url_encode(secrets.token_bytes(32))
    challenge = base64url_encode(hashlib.sha256(verifier.encode('utf-8')).digest())
    state = secrets.token_hex(16)

    pkce_sessions[state] = verifier

    # 2. สร้าง Authorize URL
    auth_url = (
        f"{CIAM_BASE_URL}/oauth/authorize?"
        f"response_type=code&"
        f"client_id={CLIENT_ID}&"
        f"redirect_uri={REDIRECT_URI}&"
        f"scope=openid+profile+email&"
        f"state={state}&"
        f"code_challenge={challenge}&"
        f"code_challenge_method=S256"
    )
    return RedirectResponse(url=auth_url)

class CallbackPayload(BaseModel):
    code: str
    state: Optional[str] = None
    code_verifier: Optional[str] = None
    redirect_uri: Optional[str] = None

@router.post("/callback")
async def sso_callback(payload: CallbackPayload, db: Session = Depends(get_db)):
    """Step 2: รับ Code จาก Central IAM แลกเปลี่ยน Token และดึง Claims จาก AD (รองรับทั้ง Spoke-Initiated และ Portal Launch)"""
    # 0. ตรวจสอบว่าระบบลูกเปิดใช้งาน SSO อยู่หรือไม่ (Break-Glass Active Guard)
    sso_cfg = get_spoke_sso_settings(db)
    if not sso_cfg.get("sso_enabled", True) or sso_cfg.get("break_glass_active", False):
        raise HTTPException(
            status_code=503,
            detail="Single Sign-On is currently disabled on this application (Break-Glass Mode Active)."
        )

    # ดึง code_verifier: ใช้จาก payload ก่อน ถ้าไม่มีจึงลองดึงจาก pkce_sessions (ถ้ามาจาก Portal verifier จะเป็น None ซึ่งอนุญาตให้ผ่านได้)
    verifier = payload.code_verifier or (pkce_sessions.pop(payload.state, None) if payload.state else None)

    # 1. แลก Authorization Code เป็น Tokens กับ Central IAM (Backend-to-Backend)
    token_request_data = {
        "grant_type": "authorization_code",
        "client_id": CLIENT_ID,
        "client_secret": CLIENT_SECRET,
        "code": payload.code,
        "redirect_uri": payload.redirect_uri or REDIRECT_URI,
    }
    # แนบ code_verifier เฉพาะเมื่อมีค่า (กรณี Spoke-Initiated PKCE)
    if verifier:
        token_request_data["code_verifier"] = verifier

    async with httpx.AsyncClient(timeout=10.0) as client:
        token_res = await client.post(
            f"{CIAM_BASE_URL}/api/v1/oauth/token",
            data=token_request_data
        )

        if token_res.status_code != 200:
            raise HTTPException(status_code=401, detail=f"Token exchange failed: {token_res.text}")

        token_data = token_res.json()
        id_token = token_data.get("id_token")

        # 2. ดึง JWKS Public Keys เพื่อตรวจสอบ Asymmetric Signature (RS256)
        jwks_res = await client.get(f"{CIAM_BASE_URL}/.well-known/jwks.json")
        jwks = jwks_res.json()

    # 3. ตรวจสอบ Signature และอ่าน Claims จาก AD
    jwks_client = jwt.PyJWKClient(f"{CIAM_BASE_URL}/.well-known/jwks.json")
    signing_key = jwks_client.get_signing_key_from_jwt(id_token)

    claims = jwt.decode(
        id_token,
        signing_key.key,
        algorithms=["RS256"],
        audience=CLIENT_ID,
        issuer=CIAM_BASE_URL
    )

    # 4. ข้อมูลพนักงานที่ผ่านการตรวจสอบจาก Active Directory เรียบร้อยแล้ว:
    username = claims.get("preferred_username") # sAMAccountName เช่น somchai.p
    full_name = claims.get("name")              # ชื่อ-นามสกุล เช่น นายสมชาย พร้อมพงษ์
    email = claims.get("email")                 # อีเมลบริษัท
    department = claims.get("department")       # แผนก เช่น Purchasing
    employee_id = claims.get("employee_id")     # รหัสพนักงาน เช่น WA-1029
    groups = claims.get("groups", [])           # AD Security Groups

    # 5. ออก Session หรือ JWT ของระบบลูก และอนุญาตให้เข้าใช้งาน Dashboard ได้ทันที
    return {
        "status": "success",
        "message": f"เข้าสู่ระบบสำเร็จ ยินดีต้อนรับ {full_name}",
        "user": {
            "username": username,
            "full_name": full_name,
            "email": email,
            "department": department,
            "employee_id": employee_id,
            "groups": groups
        },
        "spoke_token": "your_app_session_jwt_token_here"
    }
```

---

### 10.4 ตัวอย่างการทำ SSO Client ฝั่งระบบลูก (Node.js / Express / Next.js)

```javascript
const express = require('express');
const axios = require('axios');
const crypto = require('crypto');
const jwt = require('jsonwebtoken');
const jwksClient = require('jwks-rsa');

const router = express.Router();

const CIAM_BASE_URL = "https://ciam.windowasia.com";
const CLIENT_ID = "irm-spoke-client";
const CLIENT_SECRET = "sec_irm_oauth_secret_2026";
const REDIRECT_URI = "https://irm.windowasia.com/auth/callback";

// JWKS Client สำหรับดึง Public Key ของ CIAM
const jwks = jwksClient({
  jwksUri: `${CIAM_BASE_URL}/.well-known/jwks.json`,
  cache: true,
  rateLimit: true
});

function getKey(header, callback) {
  jwks.getSigningKey(header.kid, function (err, key) {
    const signingKey = key?.publicKey || key?.rsaPublicKey;
    callback(null, signingKey);
  });
}

function base64url(buffer) {
  return buffer.toString('base64')
    .replace(/\+/g, '-')
    .replace(/\//g, '_')
    .replace(/=+$/, '');
}

// 1. Endpoint ส่ง User ไปล็อกอินที่ Central IAM
router.get('/login', (req, res) => {
  const verifier = base64url(crypto.randomBytes(32));
  const challenge = base64url(crypto.createHash('sha256').update(verifier).digest());
  const state = crypto.randomBytes(16).toString('hex');

  // บันทึก verifier ใน Session หรือ Cookie
  res.cookie('sso_verifier', verifier, { httpOnly: true, secure: true, maxAge: 300000 });

  const authUrl = `${CIAM_BASE_URL}/oauth/authorize?response_type=code` +
    `&client_id=${encodeURIComponent(CLIENT_ID)}` +
    `&redirect_uri=${encodeURIComponent(REDIRECT_URI)}` +
    `&scope=openid+profile+email` +
    `&state=${state}` +
    `&code_challenge=${challenge}` +
    `&code_challenge_method=S256`;

  res.redirect(authUrl);
});

// 2. Endpoint รับ Callback และดึงข้อมูลพนักงานจาก AD (รองรับทั้ง Spoke-Initiated และ Portal Launch)
router.post('/callback', async (req, res) => {
  const { code, code_verifier } = req.body;
  const verifier = code_verifier || req.cookies['sso_verifier'];

  try {
    // 2.1 แลก Authorization Code เป็น Tokens
    const tokenPayload = {
      grant_type: 'authorization_code',
      client_id: CLIENT_ID,
      client_secret: CLIENT_SECRET,
      code: code,
      redirect_uri: REDIRECT_URI,
    };
    if (verifier) {
      tokenPayload.code_verifier = verifier;
    }

    const tokenRes = await axios.post(
      `${CIAM_BASE_URL}/api/v1/oauth/token`,
      new URLSearchParams(tokenPayload).toString(),
      { headers: { 'Content-Type': 'application/x-www-form-urlencoded' } }
    );

    const { id_token } = tokenRes.data;

    // 2.2 ตรวจสอบ Signature ของ ID Token ด้วย JWKS
    jwt.verify(id_token, getKey, {
      algorithms: ['RS256'],
      audience: CLIENT_ID,
      issuer: CIAM_BASE_URL
    }, (err, claims) => {
      if (err) {
        return res.status(401).json({ status: "FAILED", message: "Invalid ID Token Signature" });
      }

      // 2.3 อ่านข้อมูลพนักงานจาก AD
      const { preferred_username, name, email, department, employee_id, groups } = claims;

      // TODO: ออก Session Token ของระบบลูก และส่งกลับให้ Frontend
      res.json({
        status: "SUCCESS",
        user: { username: preferred_username, name, email, department, employee_id, groups }
      });
    });
  } catch (error) {
    res.status(500).json({ status: "FAILED", message: error.response?.data || error.message });
  }
});

module.exports = router;
```

---

### 10.5 ตัวอย่างหน้า Frontend Callback มาตรฐาน (Next.js 14 / React App Router)
ทีมพัฒนา Frontend สามารถนำโค้ดนี้ไปวางที่ `src/app/auth/callback/page.tsx` ได้ทันที ซึ่งถูกออกแบบให้รองรับทั้งการกด SSO จากหน้า Login ของระบบลูกเอง และการกดเปิดผ่าน Central IAM Employee Portal โดยไม่เกิดปัญหา *"SSO session ไม่ถูกต้องหรือหมดอายุ"*:

```tsx
'use client';

import React, { useEffect, useState, useRef } from 'react';
import { useSearchParams, useRouter } from 'next/navigation';

export default function SsoCallbackPage() {
  const searchParams = useSearchParams();
  const router = useRouter();
  const [statusText, setStatusText] = useState('กำลังยืนยันตัวตนกับ Central IAM...');
  const [error, setError] = useState<string | null>(null);
  const executedRef = useRef(false);

  useEffect(() => {
    const code = searchParams.get('code');
    const state = searchParams.get('state');

    if (!code) {
      setError('ไม่พบ Authorization Code ใน URL Redirect จาก Central IAM');
      return;
    }

    // ป้องกันการยิง API ซ้ำ 2 รอบใน React StrictMode
    if (executedRef.current) return;
    executedRef.current = true;

    const exchangeToken = async () => {
      try {
        // ดึง code_verifier และ state จาก sessionStorage (ถ้าเปิดมาจาก Portal ค่านี้จะว่าง)
        const codeVerifier = sessionStorage.getItem('sso_code_verifier') || '';
        const savedState = sessionStorage.getItem('sso_state');

        // หาก state ไม่ตรงกับที่เซฟไว้ ให้เตือนใน Console พอ ห้ามบล็อกการเข้าสู่ระบบ
        if (savedState && state && savedState !== state) {
          console.warn('SSO state mismatch warning (Continuing for Portal Launch compatibility)');
        }

        setStatusText('กำลังแลกเปลี่ยนรหัสและยืนยัน Asymmetric RS256 Signature...');

        const redirectUri = window.location.origin + '/auth/callback';
        const res = await fetch('/api/auth/sso/callback', {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            code,
            code_verifier: codeVerifier,
            redirect_uri: redirectUri,
            state: state || undefined,
          }),
        });

        if (!res.ok) {
          const errData = await res.json().catch(() => ({}));
          throw new Error(errData.detail || 'การยืนยันตัวตนกับระบบลูกล้มเหลว');
        }

        const data = await res.json();

        // ล้าง sessionStorage
        sessionStorage.removeItem('sso_code_verifier');
        sessionStorage.removeItem('sso_state');

        setStatusText('ยืนยันตัวตนสำเร็จ! กำลังนำเข้าสู่ระบบ...');

        // บันทึก Session Token ของระบบลูก และพาเข้าหน้าหลัก
        localStorage.setItem('access_token', data.access_token);
        router.push('/');
      } catch (err: any) {
        console.error('SSO Callback error:', err);
        setError(err.message || 'เกิดข้อผิดพลาดในการยืนยันตัวตน');
      }
    };

    exchangeToken();
  }, [searchParams, router]);

  if (error) {
    return (
      <div className="min-h-screen flex items-center justify-center p-4 bg-slate-900 text-white">
        <div className="max-w-md w-full bg-slate-800 p-6 rounded-2xl border border-rose-500/30 text-center space-y-4">
          <div className="text-rose-400 font-bold text-lg">เข้าสู่ระบบไม่สำเร็จ</div>
          <p className="text-xs text-slate-300">{error}</p>
          <button
            onClick={() => router.push('/login')}
            className="w-full py-2.5 bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold rounded-lg cursor-pointer transition"
          >
            กลับสู่หน้าเข้าสู่ระบบ
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="min-h-screen flex items-center justify-center p-4 bg-slate-900 text-white">
      <div className="text-center space-y-3">
        <div className="w-10 h-10 border-4 border-blue-500 border-t-transparent rounded-full animate-spin mx-auto" />
        <p className="text-xs text-slate-400">{statusText}</p>
      </div>
    </div>
  );
}
```

---

### 10.6 ตัวอย่างการจัดการ Logout และ 401 Session Expired บน Frontend (Entry-Origin-Aware v2.19.0)

ตัวอย่างโค้ดฝั่ง Client ของระบบลูกที่รองรับการแยกต้นทาง (`local` vs `sso/direct` vs `sso/portal`) อย่างเคร่งครัด:

```typescript
// 0. ในหน้า /auth/start ของระบบลูก: บันทึกต้นทางก่อน Bounce ไป CIAM
// const launch = new URLSearchParams(window.location.search).get('launch');
// sessionStorage.setItem('app_pending_launch_origin', launch === 'portal' ? 'portal' : 'direct');
// และใน /auth/callback หลังแลก Token สำเร็จ:
// const origin = sessionStorage.getItem('app_pending_launch_origin') === 'portal' ||
//   new URLSearchParams(window.location.search).get('launch') === 'portal' ||
//   (state && state.startsWith('ciam_launch_')) ? 'portal' : 'direct';
// localStorage.setItem('app_auth_provider', 'sso');
// localStorage.setItem('app_launch_origin', origin);
// ส่วนหน้า Local Login ให้บันทึก app_auth_provider = 'local' และ app_launch_origin = 'direct'

// 1. ฟังก์ชัน Logout ในระบบลูก (Positive-Check Only: ค่าเริ่มต้นคือ /login เสมอ)
export const handleLogout = (reason?: 'idle_timeout') => {
  const authProvider = typeof window !== 'undefined' ? localStorage.getItem('app_auth_provider') : null;
  const launchOrigin = typeof window !== 'undefined' ? localStorage.getItem('app_launch_origin') : null;
  const ciamBaseUrl =
    (typeof window !== 'undefined' && localStorage.getItem('app_ciam_base_url')) || '';

  // ล้าง Token และสถานะของระบบลูก
  if (typeof window !== 'undefined') {
    localStorage.removeItem('app_access_token');
    localStorage.removeItem('app_refresh_token');
    localStorage.removeItem('app_auth_provider');
    localStorage.removeItem('app_launch_origin');
  }

  const isIdle = reason === 'idle_timeout';
  const spokeLoginUrl = isIdle
    ? `${window.location.origin}/login?reason=idle_timeout`
    : `${window.location.origin}/login`;

  // เฉพาะเซสชัน SSO เท่านั้นที่ต้องผ่าน CIAM End-Session
  if (authProvider === 'sso' && ciamBaseUrl) {
    const cleanBase = ciamBaseUrl.replace(/\/+$/, '');
    if (!isIdle && launchOrigin === 'portal') {
      // เปิดจาก CIAM Portal: กลับ /portal ได้ต่อเมื่อยังมี CIAM session (ไม่งั้นเด้งกลับ spokeLoginUrl)
      window.location.href = `${cleanBase}/api/v1/oauth/logout?return_to_portal=1&post_logout_redirect_uri=${encodeURIComponent(spokeLoginUrl)}`;
      return;
    }
    // เข้า Spoke ตรงๆ แล้วกด SSO หรือโดน Idle Timeout -> ล้าง CIAM session แล้วกลับหน้า /login ของ Spoke
    const reasonQs = isIdle ? '&reason=idle_timeout' : '';
    window.location.href = `${cleanBase}/api/v1/oauth/logout?full_logout=1${reasonQs}&post_logout_redirect_uri=${encodeURIComponent(spokeLoginUrl)}`;
    return;
  }

  // Local Login หรือไม่มี CIAM Session -> กลับหน้า /login ของระบบลูกเท่านั้น
  window.location.href = isIdle ? '/login?reason=idle_timeout' : '/login';
};

// 2. การดักจับ HTTP 401 (Session Expired Interceptor ใน Axios หรือ Fetch)
api.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error.response?.status === 401 && typeof window !== 'undefined') {
      const isLoginPage = window.location.pathname === '/login';
      const isAuthCallback = window.location.pathname === '/auth/callback';
      if (!isLoginPage && !isAuthCallback) {
        const expiredReason = error.response?.headers?.['x-session-expired'];
        handleLogout(expiredReason === 'idle_timeout' ? 'idle_timeout' : undefined);
      }
    }
    return Promise.reject(error);
  }
);
```

---

## 11. หมวด E: ข้อกำหนดมาตรฐานการพัฒนา In-App AI Copilot & MCP Tools ประจำระบบลูก (Spoke In-App AI Assistant & Dynamic Settings Standard)

เอกสารหมวดนี้กำหนดข้อกำหนดสถาปัตยกรรมและขอบเขตธรรมาภิบาล (Governance Framework) สำหรับ Central IAM และระบบลูก (Spoke Applications เช่น MTPulse, IRM, QMS, SAP B1 Service) ที่ประสงค์จะมี**หน้าต่างแชท AI ผู้ช่วยอัจฉริยะส่วนตัว (Private In-App AI Copilot)** ประจำระบบของตนเอง เพื่อช่วยให้ผู้ใช้งานสามารถสอบถามข้อมูลงาน ค้นหา ตรวจสอบ และคำนวณสรุปสถิติผ่านภาษาธรรมชาติได้อย่างปลอดภัยตามมาตรฐาน ISO/IEC 27001

---

### 11.1 ขอบเขตอำนาจหน้าที่และกฎเหล็กด้านธรรมาภิบาลของ AI Copilot (AI Copilot Functional Scope, RBAC, Strict Read-Only & Zero-Training Data Governance)

> 🛡️ **กฎเหล็กขอบเขตการทำงานของ AI Copilot (Mandatory Enterprise AI Governance Scope):**
>
> 1. **ทำงานได้ครบทุกฟังก์ชันการแสดงผลและการคำนวณของแอปพลิเคชัน 100% (Full Read & Analytical Parity):**
>    - ข้อมูลใดๆ ที่หน้าจอของแอปพลิเคชันนั้นมีการแสดงผล (Dashboard, ตารางรายการ, ข้อมูลเชิงลึก, สถานะระบบ) หรือมีการคำนวณ (KPI, ยอดรวม, สัดส่วนแยกตามแผนก/หมวดหมู่, การจำลองผลกระทบ Preview) **AI Copilot ต้องมี Read-Only Tools ที่สามารถดึงข้อมูล คำนวณ และสรุปแสดงผลตอบผู้ใช้ได้ครบทุกฟังก์ชัน**
> 2. **ทำงานภายใต้ขอบเขตสิทธิ์ของผู้ใช้งานจริงอย่างเคร่งครัด (Strict Role-Based Access Control - RBAC):**
>    - ทุกคำขอที่เรียกใช้ AI Copilot (`/api/ai/chat`) ต้องแนบบริบทสิทธิ์ของผู้ใช้ที่ล็อกอินอยู่จริง (`current_user.role`, `current_user.username`, `current_user.department`) เข้าไปกรองข้อมูลในระดับ Tool Execution เสมอ
>    - ผู้ใช้งานมีสิทธิ์มองเห็นหรือเข้าถึงฟังก์ชันใดในแอปพลิเคชัน AI Copilot จะสามารถดึงและคำนวณข้อมูลได้**เฉพาะตามสิทธิ์ของผู้ใช้นั้นเท่านั้น** ห้ามแสดงข้อมูลข้ามสิทธิ์หรือข้อมูลระดับผู้ดูแลระบบแก่ผู้ใช้ทั่วไปโดยเด็ดขาด (Zero Privilege Escalation)
> 3. **ห้ามทำการ Update, Create, Modify, หรือ Delete ข้อมูลใดๆ บนแอปพลิเคชันโดยเด็ดขาด (Strict Read-Only / Zero-Mutation Policy):**
>    - คำว่า *"ทำงานได้ทุกอย่างตามสิทธิ์"* **จำกัดเฉพาะการอ่าน ค้นหา คำนวณ วิเคราะห์ และจำลองผลกระทบ (Read-Only & Analytical Operations) เท่านั้น**
>    - **ห้ามมิให้ AI Copilot ทำการเพิ่มข้อมูล (INSERT/Create), แก้ไขหรืออัปเดตข้อมูล (UPDATE/Modify), ลบข้อมูล (DELETE), อนุมัติเอกสาร, เปลี่ยนสถานะรายการ, หรือสั่งระงับสิทธิ์ใดๆ ลงในฐานข้อมูลของแอปพลิเคชันโดยเด็ดขาด**
>    - ทั้งในระดับโค้ด (`Tool Executor Guard`) และ `System Prompt` ต้องบล็อกคำสั่งประเภทแก้ไขข้อมูล (Mutation Tools) ทั้งหมด
>    - หากผู้ใช้งานพิมพ์สั่งให้ AI ทำการแก้ไข อัปเดต หรือลบข้อมูล AI Copilot ต้อง **ปฏิเสธการแก้ไขข้อมูลอย่างสุภาพ** โดยชี้แจงว่าเป็นนโยบายความปลอดภัย Read-Only ของระบบ จากนั้นให้แสดงข้อมูลปัจจุบันหรือจำลองผลกระทบ (Preview) ให้ดู และ**แนะนำเมนูหรือปุ่มบนหน้าจอเว็บ UI เพื่อให้ผู้ใช้ไปกดดำเนินการด้วยตนเอง**
> 4. **ห้ามนำข้อมูลทั้งหมดบน App หรือ System ที่ AI เข้าถึงได้ไป Train โมเดล หรือนำไปใช้นอกองค์กรโดยเด็ดขาด (Strict Zero-Training & Enterprise Data Sovereignty Policy — กฎเหล็กสำคัญสูงสุด):**
>    - ข้อมูลทั้งหมดบนแอปพลิเคชันและระบบที่ AI Copilot เข้าถึงได้ ถือเป็น**ทรัพย์สินความลับภายในของบริษัท วินโดว์ เอเชีย จำกัด (มหาชน) (Window Asia Public Company Limited)** เท่านั้น
>    - **ห้ามนำข้อมูลใดๆ ไปใช้ในการฝึกสอนโมเดล AI (Zero Model Training), ห้ามผู้ให้บริการภายนอกจัดเก็บข้อมูลสะสม (Zero Data Retention), และห้ามนำข้อมูลไปใช้นอกองค์กรไม่ว่ากรณีใดๆ ทั้งสิ้น**
>    - **มาตรการบังคับทางเทคนิค (Mandatory Technical DLP & Zero-Training Controls):**
>      1. **Enterprise Paid API Tier / On-Premise Local LLM Only:** ต้องใช้เฉพาะ Enterprise Commercial API Tier (ที่ไม่นำข้อมูลลูกค้าไป Train โมเดลตามข้อตกลงทางกฎหมาย) หรือ Local Self-Hosted LLM (`Ollama`) ภายในเครือข่ายองค์กรเท่านั้น ห้ามใช้ Free Consumer Web Chat สาธารณะ
>      2. **Zero-Training & Zero-Retention HTTP Headers & Flags:** ทุกคำขอที่ส่งออกจาก Backend ไปยัง LLM API ต้องแนบ Header บังคับไม่ให้เก็บและไม่ให้นำข้อมูลไปเทรน (`X-No-Model-Training: true`, `X-Data-Retention: none`, `X-OpenAI-Data-Usage-Opt-Out: true`, `Cache-Control: no-store, no-cache, private`) และตั้งค่า `"store": false` ใน Payload เสมอ
>      3. **DLP Credential & Secret Scrubber (`sanitize_context_for_privacy`):** ก่อนส่งข้อมูล Context ใดๆ เข้าสู่ LLM ต้องผ่านฟังก์ชันคัดกรองความปลอดภัย (DLP Scrubber) เพื่อตัดรหัสผ่าน (`hashed_password`), `api_key`, `client_secret`, `private_key` หรือ Token ออกทั้งหมด 100%
>      4. **Ephemeral In-Memory Processing Only:** ข้อมูลที่ดึงจากฐานข้อมูลผ่าน MCP Tool ต้องใช้ประมวลผลชั่วคราวในหน่วยความจำ (RAM) เฉพาะคำถามนั้นๆ แล้วทำลายทิ้งทันที ห้ามส่งออกไปเก็บในระบบ Logging หรือ Analytics ภายนอกองค์กรโดยเด็ดขาด
> 5. **ความถูกต้องแม่นยำจากฐานข้อมูลจริง (Zero-Hallucination & Anti-Sycophancy Policy):**
>    - AI Copilot ต้องอ้างอิงตัวเลขและสถานะจากผลลัพธ์ของ Tool ที่ดึงจากฐานข้อมูลจริงเท่านั้น ห้ามคาดเดา แต่งข้อมูล หรือเออออตามตัวเลขที่ผิดพลาดที่ผู้ใช้ถามนำ

| มิติการกำกับดูแล (Governance Dimension) | สิ่งที่ AI Copilot ต้องทำได้ (Allowed - 100%) | สิ่งที่ห้าม AI Copilot ทำเด็ดขาด (Forbidden - 0%) |
| :--- | :--- | :--- |
| **1. ขอบเขตฟังก์ชัน (Functional Coverage)** | ดึงข้อมูล แสดงผล คำนวณสถิติ สรุป KPI และจำลองผลกระทบ (Preview) ได้ครบทุกหน้าจอที่มีในแอป | ห้ามมีฟังก์ชันที่ไปเปลี่ยนแปลงสถานะของข้อมูลจริงในฐานข้อมูล |
| **2. การควบคุมสิทธิ์ (RBAC Enforcement)** | แสดงและคำนวณข้อมูลตาม Role และขอบเขตสิทธิ์ของ Token ผู้ใช้ที่กำลังสนทนาอยู่ | ห้ามดึงข้อมูลข้ามแผนก/ข้ามสิทธิ์ หรือใช้สิทธิ์ Admin แทนผู้ใช้ทั่วไป |
| **3. การกระทำต่อข้อมูล (Data Operations)** | `SELECT`, `COUNT`, `SUM`, `AVG`, `GROUP BY`, และการคำนวณวิเคราะห์ (Read-Only) | **ห้าม** `INSERT`, `UPDATE`, `DELETE`, `PATCH`, การอนุมัติ, หรือการเปลี่ยนการตั้งค่า |
| **4. เมื่อผู้ใช้สั่งให้แก้ไขข้อมูล (User Mutation Request)** | ปฏิเสธการแก้ไขอย่างสุภาพ + แสดงข้อมูล Preview ปัจจุบัน + แนะนำเมนูบนหน้าเว็บให้ผู้ใช้กดทำเอง | ห้ามรันคำสั่งแก้ไขข้อมูลให้โดยอัตโนมัติจากแชท |
| **5. ความลับข้อมูลและการห้ามนำไป Train (Data Privacy & Zero-Training)** | ประมวลผลแบบ Ephemeral เฉพาะในเซสชัน + คัดกรองความลับด้วย DLP + ส่ง Header `X-No-Model-Training: true` / `store: false` | **ห้ามนำข้อมูลของระบบไป Train AI ต่อ หรือนำข้อมูลออกไปใช้นอกองค์กรโดยเด็ดขาด** |

---

### 11.2 กฎเหล็กการเปิด/ปิดหน้าต่างแชทและการตั้งค่า (Dynamic On/Off & Zero Hardcoded Keys)

> ⚠️ **ข้อบังคับด้านการตั้งค่าระบบ:**
> 1. **ห้ามเปิดหน้าต่างแชทหรือแสดง Floating Chat Widget หาก `ai_copilot_enabled == false` หรือยังไม่มี API Key:**  
>    ระบบลูกต้องตรวจเช็คการตั้งค่าก่อนเรนเดอร์ UI เสมอ เพื่อป้องกันข้อผิดพลาดในการเรียกใช้ API และป้องกันพนักงานสับสน
> 2. **ห้าม Hardcode AI API Key ลงในซอร์สโค้ด หรือไฟล์ `.env`:**  
>    API Key ต้องจัดเก็บลงในตาราง `system_settings` (Key: `ai_api_key`) และต้องผ่านการ Masking (เช่น `AIzaSy...XYZ`) ทุกครั้งที่ส่งคืนมายังหน้าจอ System Settings ฝั่ง Frontend เพื่อป้องกันกุญแจรั่วไหล
> 3. **ต้องมีปุ่ม [ ⚡ ทดสอบเชื่อมต่อ API Key ] (Test Connection Button):**  
>    เพื่อให้ Admin สามารถตรวจสอบความถูกต้องของ API Key และ Latency (ms) ก่อนเปิดใช้งานระบบจริง
> 4. **ต้องรองรับ Zero-Cost Fallback (Internal Logic):**  
>    ในกรณีที่องค์กรยังไม่ได้ซื้อ Subscription API Key จากภายนอก AI Router ของระบบลูกควรมีโหมด Rule-based / Function Lookup ที่สามารถตอบคำถามพื้นฐานประจำระบบได้โดยไม่ต้องพึ่งพาบริการภายนอก

---

### 11.3 โครงสร้าง API Endpoints มาตรฐานสำหรับระบบลูก

ระบบลูกที่รองรับ AI Copilot ต้องเปิด Endpoint 4 เส้นนี้ (หรือเทียบเท่า) ภายใต้สิทธิ์ Administrator:

| Endpoint | Method | คำอธิบาย | สิทธิ์การเข้าถึง |
| :--- | :---: | :--- | :--- |
| `/api/settings/ai` | `GET` | ดึงค่าคอนฟิก AI ปัจจุบัน (API Key ต้องถูก Masking) | Admin เท่านั้น |
| `/api/settings/ai` | `PUT` | บันทึกการตั้งค่า AI (เปิด/ปิด, เปลี่ยน Provider, อัปเดต API Key) | Admin เท่านั้น |
| `/api/settings/ai/test` | `POST` | ทดสอบความถูกต้องของ API Key กับ Provider ที่เลือก | Admin เท่านั้น |
| `/api/ai/chat` | `POST` | ส่งข้อความสนทนาไปยัง AI Engine พร้อมรับการประมวลผล Read-Only Tool Calling ตามสิทธิ์ RBAC ของผู้ใช้ | Authenticated Users (RBAC Scoped) |

---

### 11.4 การเชื่อมต่อ Central IAM Core MCP Server ผ่าน Remote Transport (SSE over HTTPS - Read-Only Tools)

ระบบลูกหรือเครื่องมือของ Admin สามารถเชื่อมต่อกับ Central IAM เพื่อตรวจสอบความปลอดภัยของบัญชีผู้ใช้ หรือดึงข้อมูลวิเคราะห์ข้ามระบบผ่าน Remote Model Context Protocol (MCP) ด้วย Bearer Token:

```json
{
  "mcpServers": {
    "central-iam-cloud": {
      "url": "https://ciam.windowasia.com/api/v1/mcp/sse",
      "headers": {
        "Authorization": "Bearer <CENTRAL_IAM_ADMIN_OR_M2M_SECRET>"
      }
    }
  }
}
```

เมื่อเชื่อมต่อแล้ว AI Copilot สามารถเรียกใช้ Read-Only & Analytical Tools กลางได้ครบทุกมิติของระบบ:
* `ciam_get_dashboard_summary`: ดึงตัวเลข KPI ภาพรวม, คำนวณสถิติแยกตามแผนก, สถิติบัญชีรายแอป และตารางเวลาซิงก์
* `ciam_health_check`: ตรวจสอบสถานะ Online และ Latency ของระบบเครือข่ายกลางและระบบลูกทั้งหมด
* `ciam_list_users`: ค้นหาและกรองรายชื่อพนักงาน, แผนก, สถานะ AD และสิทธิ์ในระบบลูก
* `ciam_get_ghost_accounts`: ตรวจสอบบัญชีผี (Discrepancies) และข้อยกเว้นที่อนุมัติแล้ว
* `ciam_get_spoke_data`: ตรวจสอบบัญชีและคิวคำสั่งของแต่ละระบบลูก (MTPulse, IRM, SAP B1, pfSense)
* `ciam_preview_offboarding_impact`: จำลองผลกระทบก่อนการระงับสิทธิ์แบบ Read-Only (ไม่แก้ไขข้อมูลจริง)
* `ciam_get_audit_logs`: ตรวจสอบและค้นหาประวัติการใช้งาน (Audit Trail)
* `ciam_get_portal_my_access`: ตรวจสอบสิทธิ์การเข้าใช้งาน SSO Portal เฉพาะตัวตนของผู้ใช้ที่ล็อกอินอยู่ (สำหรับสิทธิ์ `PORTAL_USER`)

---

### 11.5 ตัวอย่างโค้ด Backend API ประจำระบบลูก (Python FastAPI Reference พร้อม DLP & Zero-Training Guard)

```python
# spoke_backend/app/routers/ai_copilot.py
import re
import time
import httpx
from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from typing import List, Optional, Dict

router = APIRouter(prefix="/api", tags=["AI Copilot"])

# Mandatory Headers ห้ามนำข้อมูลไป Train โมเดลและห้ามจัดเก็บสะสม (Zero Data Retention)
ZERO_TRAINING_PRIVACY_HEADERS: Dict[str, str] = {
    "Cache-Control": "no-store, no-cache, must-revalidate, private",
    "Pragma": "no-cache",
    "X-Data-Retention": "none",
    "X-No-Model-Training": "true",
    "X-OpenAI-Data-Usage-Opt-Out": "true",
    "X-Enterprise-Data-Sovereignty": "Window-Asia-Internal-Only-No-Training",
}

def sanitize_context_for_privacy(text: str) -> str:
    """DLP Scrubber: ป้องกันไม่ให้รหัสผ่านหรือคีย์ความลับถูกส่งออกนอกระบบ"""
    if not text:
        return ""
    sanitized = re.sub(r"sec_[A-Za-z0-9_]{6,}", "[REDACTED_SECRET_KEY]", text)
    sanitized = re.sub(
        r'("(?:hashed_password|password|client_secret|api_key|private_key)"\s*:\s*)"[^"]*"',
        r'\1"[REDACTED_BY_DLP]"',
        sanitized,
        flags=re.IGNORECASE,
    )
    return sanitized

class AIChatMessage(BaseModel):
    role: str # user, assistant, system
    content: str

class AIChatRequest(BaseModel):
    messages: List[AIChatMessage]

@router.get("/settings/ai")
def get_ai_settings(db = Depends(get_db), current_user = Depends(get_admin_user)):
    # ดึงค่าจากตาราง system_settings
    settings = db.query(SystemSetting).filter(SystemSetting.category == "ai_copilot").all()
    config = {s.key: s.value for s in settings}
    raw_key = config.get("ai_api_key", "")
    masked_key = f"{raw_key[:6]}...{raw_key[-4:]}" if len(raw_key) > 10 else None
    
    return {
        "enabled": config.get("ai_copilot_enabled", "false").lower() == "true",
        "provider": config.get("ai_provider", "google"),
        "model": config.get("ai_model", "gemini-2.5-flash"),
        "has_api_key": bool(raw_key),
        "api_key_masked": masked_key,
        "system_prompt": config.get("ai_system_prompt", ""),
    }

@router.post("/ai/chat")
async def chat_with_copilot(req: AIChatRequest, db = Depends(get_db), current_user = Depends(get_current_user)):
    # 1. ตรวจสอบสวิตช์เปิด/ปิด
    enabled_setting = db.query(SystemSetting).filter_by(key="ai_copilot_enabled").first()
    if not enabled_setting or enabled_setting.value.lower() != "true":
        return {
            "message": {
                "role": "assistant",
                "content": "⚠️ ระบบ AI Copilot ถูกปิดใช้งานอยู่ กรุณาติดต่อผู้ดูแลระบบเพื่อเปิดใช้งานในหน้า System Settings"
            }
        }

    api_key_setting = db.query(SystemSetting).filter_by(key="ai_api_key").first()
    api_key = api_key_setting.value if api_key_setting else None
    user_query = sanitize_context_for_privacy(req.messages[-1].content)

    # 2. กรณีมี API Key: เรียก External LLM พร้อมแนบ ZERO_TRAINING_PRIVACY_HEADERS เสมอ
    if api_key:
        url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.5-flash:generateContent?key={api_key}"
        payload = {
            "contents": [{"parts": [{"text": user_query}]}]
        }
        headers = {"Content-Type": "application/json", **ZERO_TRAINING_PRIVACY_HEADERS}
        async with httpx.AsyncClient(timeout=20.0) as client:
            res = await client.post(url, headers=headers, json=payload)
            if res.status_code == 200:
                answer = res.json()["candidates"][0]["content"]["parts"][0]["text"]
                return {"message": {"role": "assistant", "content": answer}}

    # 3. Fallback: Local Rule-Based Data Lookup (กรณีไม่มี API Key - ข้อมูลประมวลผลภายใน 100%)
    return {
        "message": {
            "role": "assistant",
            "content": f"🤖 (Local Read-Only Assistant): ได้รับข้อความ '{user_query}' เรียบร้อยแล้ว ขณะนี้ระบบเชื่อมต่อฐานข้อมูลภายในพร้อมใช้งานแบบ Read-Only และ Zero-Training 100%"
        }
    }
```

---

### 11.5 ตัวอย่างโค้ด Frontend Floating Chat Widget สำหรับระบบลูก (React / Next.js)

```tsx
// spoke_frontend/components/SpokeCopilotWidget.tsx
"use client";

import React, { useState, useEffect } from "react";
import { Sparkles, X, Send, Bot } from "lucide-react";

export default function SpokeCopilotWidget() {
  const [enabled, setEnabled] = useState(false);
  const [isOpen, setIsOpen] = useState(false);
  const [messages, setMessages] = useState<{ role: string; content: string }[]>([]);
  const [input, setInput] = useState("");
  const [loading, setLoading] = useState(false);

  // ตรวจสอบสถานะ On/Off จาก Backend ก่อนเรนเดอร์
  useEffect(() => {
    fetch("/api/settings/ai")
      .then((res) => res.json())
      .then((data) => {
        if (data.enabled) setEnabled(true);
      })
      .catch(() => setEnabled(false));
  }, []);

  // หากปิดอยู่ ห้ามแสดงผล Widget โดยเด็ดขาด
  if (!enabled) return null;

  const handleSend = async () => {
    if (!input.trim() || loading) return;
    const newMsg = { role: "user", content: input };
    setMessages((prev) => [...prev, newMsg]);
    setInput("");
    setLoading(true);

    try {
      const res = await fetch("/api/ai/chat", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ messages: [...messages, newMsg] }),
      });
      const data = await res.json();
      setMessages((prev) => [...prev, data.message]);
    } catch (err) {
      setMessages((prev) => [
        ...prev,
        { role: "assistant", content: "เกิดข้อผิดพลาดในการเชื่อมต่อกับผู้ช่วย AI" },
      ]);
    } finally {
      setLoading(false);
    }
  };

  return (
    <>
      {!isOpen && (
        <button
          onClick={() => setIsOpen(true)}
          className="fixed bottom-6 right-6 z-50 p-3.5 bg-blue-600 hover:bg-blue-700 text-white rounded-full shadow-2xl transition flex items-center space-x-2"
        >
          <Sparkles className="w-5 h-5 text-amber-300" />
          <span className="text-xs font-bold">AI Assistant</span>
        </button>
      )}

      {isOpen && (
        <div className="fixed bottom-6 right-6 w-96 h-[500px] z-50 bg-slate-900 text-white rounded-2xl shadow-2xl border border-slate-700 flex flex-col overflow-hidden">
          <div className="p-3 bg-slate-800 border-b border-slate-700 flex justify-between items-center">
            <div className="flex items-center space-x-2">
              <Bot className="w-5 h-5 text-blue-400" />
              <span className="text-sm font-bold">Spoke AI Copilot</span>
            </div>
            <button onClick={() => setIsOpen(false)} className="text-slate-400 hover:text-white">
              <X className="w-4 h-4" />
            </button>
          </div>

          <div className="flex-1 p-3 overflow-y-auto space-y-2 text-xs">
            {messages.map((m, i) => (
              <div key={i} className={`p-2 rounded-lg ${m.role === "user" ? "bg-blue-600 ml-auto max-w-[80%]" : "bg-slate-800 max-w-[80%]"}`}>
                {m.content}
              </div>
            ))}
            {loading && <div className="text-slate-400 text-xs italic">กำลังคิด...</div>}
          </div>

          <div className="p-2 bg-slate-950 border-t border-slate-800 flex space-x-2">
            <input
              type="text"
              value={input}
              onChange={(e) => setInput(e.target.value)}
              onKeyDown={(e) => e.key === "Enter" && handleSend()}
              placeholder="พิมพ์คำถามที่ต้องการ..."
              className="flex-1 bg-slate-900 border border-slate-700 px-3 py-1.5 rounded-lg text-xs text-white focus:outline-none"
            />
            <button onClick={handleSend} className="p-2 bg-blue-600 rounded-lg">
              <Send className="w-3.5 h-3.5 text-white" />
            </button>
          </div>
        </div>
      )}
    </>
  );
}
```

---

## 12. หมวด F: ข้อกำหนดมาตรฐานการป้องกันบอทและการโจมตีแบบ Brute-Force ภายในแอปพลิเคชัน (Enterprise In-App Bot Defense & Anti-Brute-Force Framework Standard)

> [!IMPORTANT]
> **วัตถุประสงค์และข้อบังคับ (Mandatory Compliance):**  
> เพื่อให้ทุกระบบงานในเครือบริษัท วินโดว์ เอเชีย จำกัด (มหาชน) มีความมั่นคงปลอดภัยตามมาตรฐาน **ISO 27001 (Control A.9.4.2 Secure Log-on Procedures & A.12.4.1 Event Logging)** โดยไม่ต้องพึ่งพาบริการภายนอก (Third-Party CDN/WAF) หรือไม่ต้องย้าย DNS ผู้พัฒนาระบบลูกทุกระบบ (Spoke Applications เช่น IRM, QMS, MTPulse, WMS, PettyCash) **ต้องปฏิบัติตามมาตรฐานการป้องกัน 3 ชั้น (3-Layer In-App Bot Defense)** ดังนี้:

### F.1 สถาปัตยกรรมการป้องกัน 3 ชั้น (3-Layer Defense Architecture)

```
                    [ Inbound Client Request (Browser / Bot) ]
                                      │
                                      ▼
    ┌─────────────────────────────────────────────────────────────────┐
    │ Layer 1: Sliding-Window IP Rate Limiter                        │
    │ • จำกัด 10 requests / 60 วินาที ต่อ Client IP                    │
    │ • เช็ค IP Whitelist (Internal LAN, Docker Bridge, CIAM Server)   │
    │ • เกินกำหนด: ส่ง HTTP 429 Too Many Requests + Retry-After Header │
    └────────────────────────────────┬────────────────────────────────┘
                                     │ (ผ่าน)
                                     ▼
    ┌─────────────────────────────────────────────────────────────────┐
    │ Layer 2: Decoy Honeypot Trap Evaluation                        │
    │ • ฟิลด์ดักบอทซ่อนสายตา: `corporate_fax` และ `security_honey`    │
    │ • มนุษย์จะไม่เห็นและไม่กรอกเด็ดขาด (hidden via CSS + aria-hidden) │
    │ • หากมีค่า: สั่ง Reject ทันทีด้วย HTTP 401 + บันทึก Audit Log    │
    └────────────────────────────────┬────────────────────────────────┘
                                     │ (ผ่าน)
                                     ▼
    ┌─────────────────────────────────────────────────────────────────┐
    │ Layer 3: Submission Velocity & Timing Guard                     │
    │ • ตรวจสอบระยะเวลากรอกฟอร์ม: `now_ms - form_render_ts`           │
    │ • หากส่งเร็วกว่า 400ms (< 0.4 วินาที): ถือเป็น Automated Script  │
    │ • หากผิดปกติ: ปฏิเสธด้วย HTTP 400 Bad Request + บันทึก Audit Log │
    └────────────────────────────────┬────────────────────────────────┘
                                     │ (ผ่าน)
                                     ▼
                      [ ดำเนินการ Authenticate ตามปกติ ]
```

---

### F.2 ข้อกำหนดมาตรฐาน Layer 1: IP Rate Limiting

1. **ขอบเขตการใช้งาน (Enforcement Scope):**
   - บังคับใช้กับทุก Endpoint ที่รับข้อมูลยืนยันตัวตน เช่น `/login`, `/auth/token`, `/api/v1/auth/login`, `/auth/callback`
2. **ขีดจำกัดความถี่ (Rate Limit Threshold):**
   - อัตรามาตรฐาน: **ไม่เกิน 10 requests ต่อ 60 วินาที ต่อ 1 Client IP Address**
3. **การอ่าน IP ปลายทาง (Client IP Resolution):**
   - ต้องตรวจสอบ Headers ตามลำดับ: `CF-Connecting-IP` → `X-Forwarded-For` (สกัด IP แรกสุดก่อนเครื่องหมายจุลภาค) → `X-Real-IP` → `Remote Address`
4. **Corporate IP Whitelist:**
   - ต้องยกเว้น Rate Limiting ให้กับ IP ภายในองค์กรและเซิร์ฟเวอร์หลัก ได้แก่:
     - `127.0.0.1`, `localhost`, `::1`
     - `172.18.0.1` (Docker Bridge Host)
     - `157.173.219.153` (Central IAM Production VPS)
     - `49.231.185.245` (Window Asia HQ Gateway WAN)
     - `58.8.190.63` (สำนักงานสาขา)
5. **การตอบสนองเมื่อเกินขีดจำกัด (Rate Limit Exceeded Response):**
   - **HTTP Status:** `429 Too Many Requests`
   - **Header บังคับ:** `Retry-After: {จำนวนวินาทีที่ต้องรอ}`
   - **JSON Body:**
     ```json
     {
       "detail": "คำขอเข้าสู่ระบบถี่เกินกำหนด กรุณารอ {retry_after} วินาที แล้วลองใหม่อีกครั้ง"
     }
     ```
   - **Audit Log:** ต้องบันทึก Action Type `IP_RATE_LIMITED` ลงตาราง Log ของระบบตนเองเสมอ

---

### F.3 ข้อกำหนดมาตรฐาน Layer 2: Decoy Honeypot Trap

1. **ชื่อฟิลด์มาตรฐานกลาง (Standard Decoy Field Names):**
   - ฟิลด์ที่ 1: `corporate_fax`
   - ฟิลด์ที่ 2: `security_honey`
2. **เทคนิคการซ่อนบนหน้าเว็บ (CSS & Accessibility Guidelines):**
   - **ต้องใช้:** `position: absolute; left: -9999px; opacity: 0; height: 0; width: 0; overflow: hidden; pointer-events: none;`
   - **ต้องระบุ:** `tabIndex={-1}`, `aria-hidden="true"`, และ `autoComplete="off"` เพื่อไม่ให้ Screen Reader หรือระบบช่วยเหลือผู้พิการอ่านฟิลด์นี้
   - **ห้ามใช้:** `display: none;` หรือ `visibility: hidden;` แบบตรงๆ เพราะบอทรุ่นใหม่อาจตรวจพบ CSS เหล่านี้และข้ามฟิลด์
3. **การปฏิเสธคำขอ (Silent Rejection):**
   - หากมีค่าใดค่าหนึ่งในฟิลด์ Honeypot: ให้ปฏิเสธด้วย `HTTP 401 Unauthorized` พร้อมข้อความทั่วไป เช่น *"ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง"* ห้ามบอกว่าติด Honeypot เพื่อไม่ให้ผู้โจมตีปรับปรุงสคริปต์
   - บันทึก Action Type `BOT_HONEYPOT_DETECTED` ลงใน Audit Log

---

### F.4 ข้อกำหนดมาตรฐาน Layer 3: Submission Velocity & Timing Guard (Server-Signed HMAC Challenge — v2.16.0)

> [!IMPORTANT]
> **ห้ามนำ `Date.now()` จากเครื่อง Client มาลบกับเวลาบน Server โดยตรง:** หากนาฬิกาเครื่องผู้ใช้เดินเร็วกว่า Server เพียงไม่กี่วินาที จะทำให้ `server_now - client_ts < 400ms` และเกิด False Positive บล็อกผู้ใช้จริงแม้พิมพ์มือหรือใช้ Google Password Manager ทุกระบบต้องเปลี่ยนมาใช้ **Server-Signed HMAC Challenge**

1. **หลักการตรวจจับความเร็วแบบ Clock-Skew-Proof (Server-Clock Delta):**
   - เมื่อหน้า Login โหลดสำเร็จ ให้เรียก `GET /api/v1/auth/login-challenge` (หรือ Endpoint ประจำระบบลูก) เพื่อรับ `challenge_token = "{server_ts_ms}.{nonce}.{hmac_sha256}"` (ตั้ง `Cache-Control: no-store`)
   - เมื่อผู้ใช้กด Submit (ไม่ว่าจะพิมพ์มือหรือใช้ Password Manager Autofill) ให้ส่ง `login_challenge` กลับมาพร้อม Payload
   - Backend ตรวจสอบลายเซ็น HMAC-SHA256 ด้วย Secret Key ของ Server แล้วคำนวณเฉพาะส่วนต่างของนาฬิกาฝั่ง Server: `delta_ms = server_now_ms - signed_server_ts_ms`
   - หาก `delta_ms < 350` (น้อยกว่า 350 มิลลิวินาที): ปฏิเสธด้วย `HTTP 400` และบันทึก Audit Log `BOT_TIMING_VIOLATION`
   - หาก `delta_ms > 24 ชั่วโมง`: ตอบ `HTTP 400` พร้อม Header `X-Challenge-Expired: 1` และให้ Frontend รีเฟรช Challenge ใหม่อัตโนมัติ
   - กรณี Fallback (เมื่อเรียก Challenge ไม่ได้): ให้ Frontend วัดด้วย Monotonic Timer (`performance.now() - mountPerf`) ส่งเป็น `client_elapsed_ms` แทน Epoch Timestamp
2. **ความเข้ากันได้กับ Google / Browser Password Manager:**
   - ช่องกรอก Username จริงต้องระบุ `id="username"`, `name="username"`, `autoComplete="username"`
   - ช่องกรอก Password จริงต้องระบุ `id="password"`, `name="password"`, `autoComplete="current-password"`
   - เพื่อป้องกันไม่ให้ Password Manager ไปกรอกลงในฟิลด์หลอก Honeypot

---

### F.5 โค้ดตัวอย่างมาตรฐานสำหรับทีมพัฒนา (Reference Implementations)

#### 1. ตัวอย่างโค้ดสำหรับ Python / FastAPI (เช่น IRM, QMS Backend):
```python
import hashlib
import hmac
import secrets
import time
import threading
from typing import Dict, List, Tuple, Optional
from fastapi import Request, Response, HTTPException, status

class SpokeRateLimiter:
    def __init__(self, limit: int = 10, window: int = 60):
        self.limit = limit
        self.window = window
        self.records: Dict[str, List[float]] = {}
        self.lock = threading.Lock()
        self.whitelist = {"127.0.0.1", "localhost", "172.18.0.1", "157.173.219.153", "49.231.185.245"}

    def is_allowed(self, ip: str) -> Tuple[bool, int]:
        if ip in self.whitelist:
            return True, 0
        now = time.time()
        with self.lock:
            timestamps = [t for t in self.records.get(ip, []) if t > (now - self.window)]
            if len(timestamps) >= self.limit:
                retry_after = max(1, int(timestamps[0] + self.window - now))
                self.records[ip] = timestamps
                return False, retry_after
            timestamps.append(now)
            self.records[ip] = timestamps
            return True, 0

spoke_rate_limiter = SpokeRateLimiter(limit=10, window=60)

def create_login_challenge(secret_key: str) -> dict:
    ts_ms = int(time.time() * 1000)
    nonce = secrets.token_hex(8)
    sig = hmac.new(secret_key.encode("utf-8"), f"{ts_ms}.{nonce}".encode("utf-8"), hashlib.sha256).hexdigest()
    return {"challenge_token": f"{ts_ms}.{nonce}.{sig}", "server_ts_ms": ts_ms, "min_elapsed_ms": 350}

def verify_login_challenge(token: str, secret_key: str, min_elapsed_ms: int = 350) -> Tuple[bool, Optional[int], str]:
    parts = (token or "").split(".")
    if len(parts) != 3:
        return False, None, "INVALID_SIGNATURE"
    ts_str, nonce, sig = parts
    expected = hmac.new(secret_key.encode("utf-8"), f"{ts_str}.{nonce}".encode("utf-8"), hashlib.sha256).hexdigest()
    if not hmac.compare_digest(sig, expected):
        return False, None, "INVALID_SIGNATURE"
    delta_ms = int(time.time() * 1000) - int(ts_str)
    if delta_ms < min_elapsed_ms:
        return False, delta_ms, "TOO_FAST"
    if delta_ms > 24 * 3600 * 1000:
        return False, delta_ms, "EXPIRED_CHALLENGE"
    return True, delta_ms, "OK"

def extract_ip(request: Request) -> str:
    xff = request.headers.get("x-forwarded-for")
    if xff:
        return xff.split(",")[0].strip()
    return request.client.host if request.client else "127.0.0.1"

@app.get("/api/v1/auth/login-challenge")
def get_login_challenge(response: Response):
    response.headers["Cache-Control"] = "no-store"
    return create_login_challenge(SECRET_KEY)

# การใช้งานใน Login Route
@app.post("/auth/login")
def login(req: LoginRequest, request: Request):
    client_ip = extract_ip(request)

    # 1. Rate Limiting Guard
    allowed, retry_after = spoke_rate_limiter.is_allowed(client_ip)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"คำขอเข้าสู่ระบบถี่เกินกำหนด กรุณารอ {retry_after} วินาที",
            headers={"Retry-After": str(retry_after)}
        )

    # 2. Honeypot Guard
    if getattr(req, "corporate_fax", None) or getattr(req, "security_honey", None):
        # บันทึก Audit Log: BOT_HONEYPOT_DETECTED
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง")

    # 3. Timing Velocity Guard (Server-Signed Challenge -> Monotonic Fallback)
    if getattr(req, "login_challenge", None):
        ok, delta_ms, reason = verify_login_challenge(req.login_challenge, SECRET_KEY)
        if not ok:
            # บันทึก Audit Log: BOT_TIMING_VIOLATION
            headers = {"X-Challenge-Expired": "1"} if reason in ("EXPIRED_CHALLENGE", "INVALID_SIGNATURE") else None
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ตรวจพบความผิดปกติของการส่งฟอร์ม กรุณาลองใหม่", headers=headers)
    elif getattr(req, "client_elapsed_ms", None) is not None and req.client_elapsed_ms < 350:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="ตรวจพบความเร็วการส่งข้อมูลผิดปกติ")

    # ดำเนินการตรวจสอบรหัสผ่าน...
```

#### 2. ตัวอย่างโค้ดสำหรับ Node.js / Express / Next.js API Routes:
```javascript
import crypto from "crypto";

const records = new Map();
const WHITELIST = new Set(["127.0.0.1", "localhost", "172.18.0.1", "157.173.219.153", "49.231.185.245"]);

export function issueLoginChallenge(secretKey) {
  const ts = Date.now();
  const nonce = crypto.randomBytes(8).toString("hex");
  const sig = crypto.createHmac("sha256", secretKey).update(`${ts}.${nonce}`).digest("hex");
  return { challenge_token: `${ts}.${nonce}.${sig}`, server_ts_ms: ts, min_elapsed_ms: 350 };
}

export function checkBotDefense(req, secretKey) {
  const ip = (req.headers["x-forwarded-for"] || req.socket.remoteAddress || "127.0.0.1").split(",")[0].trim();
  const now = Date.now();

  // 1. Rate Limit (10 req / 60s)
  if (!WHITELIST.has(ip)) {
    const timestamps = (records.get(ip) || []).filter(t => t > now - 60000);
    if (timestamps.length >= 10) {
      const retryAfter = Math.ceil((timestamps[0] + 60000 - now) / 1000);
      records.set(ip, timestamps);
      return { status: 429, error: `คำขอถี่เกินกำหนด กรุณารอ ${retryAfter} วินาที`, retryAfter };
    }
    timestamps.push(now);
    records.set(ip, timestamps);
  }

  // 2. Honeypot Trap
  const body = req.body || {};
  if (body.corporate_fax || body.security_honey) {
    return { status: 401, error: "ชื่อผู้ใช้หรือรหัสผ่านไม่ถูกต้อง" };
  }

  // 3. Server-Signed Timing Challenge Guard (Clock-Skew-Proof)
  if (body.login_challenge) {
    const parts = String(body.login_challenge).split(".");
    if (parts.length !== 3) return { status: 400, error: "Challenge ไม่ถูกต้อง", expired: true };
    const [tsStr, nonce, sig] = parts;
    const expected = crypto.createHmac("sha256", secretKey).update(`${tsStr}.${nonce}`).digest("hex");
    if (sig !== expected) return { status: 400, error: "Challenge ไม่ถูกต้อง", expired: true };
    const elapsed = now - Number(tsStr);
    if (elapsed < 350) return { status: 400, error: "ตรวจพบความเร็วการส่งข้อมูลผิดปกติของมนุษย์" };
    if (elapsed > 24 * 3600 * 1000) return { status: 400, error: "หน้าเข้าสู่ระบบหมดอายุ กรุณาลองใหม่", expired: true };
  } else if (body.client_elapsed_ms !== undefined && Number(body.client_elapsed_ms) < 350) {
    return { status: 400, error: "ตรวจพบความเร็วการส่งข้อมูลผิดปกติของมนุษย์" };
  }

  return { status: 200 };
}
```

#### 3. ตัวอย่างโค้ดฝั่ง Frontend Form (React / Next.js / HTML):
```tsx
import React, { useState, useEffect, useRef } from "react";

export function LoginForm() {
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [corporateFax, setCorporateFax] = useState("");
  const [securityHoney, setSecurityHoney] = useState("");
  const [loginChallenge, setLoginChallenge] = useState<string | null>(null);
  const mountPerfRef = useRef<number>(0);

  const loadChallenge = async () => {
    try {
      const res = await fetch("/api/v1/auth/login-challenge", { cache: "no-store" });
      if (res.ok) {
        const data = await res.json();
        setLoginChallenge(data.challenge_token || null);
      }
    } catch {}
  };

  useEffect(() => {
    mountPerfRef.current = typeof performance !== "undefined" ? performance.now() : 0;
    loadChallenge();
  }, []);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    const elapsedMs = mountPerfRef.current ? Math.max(0, Math.round(performance.now() - mountPerfRef.current)) : undefined;
    const res = await fetch("/api/auth/login", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        username,
        password,
        corporate_fax: corporateFax || undefined,
        security_honey: securityHoney || undefined,
        login_challenge: loginChallenge || undefined,
        client_elapsed_ms: loginChallenge ? undefined : elapsedMs,
      }),
    });
    if (!res.ok && res.headers.get("X-Challenge-Expired") === "1") {
      await loadChallenge();
    }
  };

  return (
    <form onSubmit={handleSubmit} className="relative space-y-4">
      {/* Invisible Anti-Bot Honeypot Decoy Fields */}
      <div
        className="absolute -left-[9999px] top-0 opacity-0 h-0 w-0 overflow-hidden pointer-events-none select-none"
        aria-hidden="true"
        tabIndex={-1}
      >
        <label htmlFor="corporate_fax">Corporate Fax</label>
        <input
          id="corporate_fax"
          type="text"
          name="corporate_fax"
          value={corporateFax}
          onChange={(e) => setCorporateFax(e.target.value)}
          tabIndex={-1}
          autoComplete="off"
        />
        <label htmlFor="security_honey">Security Code</label>
        <input
          id="security_honey"
          type="text"
          name="security_honey"
          value={securityHoney}
          onChange={(e) => setSecurityHoney(e.target.value)}
          tabIndex={-1}
          autoComplete="off"
        />
      </div>

      <div>
        <label htmlFor="username">ชื่อผู้ใช้งาน</label>
        <input
          id="username"
          name="username"
          type="text"
          autoComplete="username"
          value={username}
          onChange={(e) => setUsername(e.target.value)}
          required
        />
      </div>

      <div>
        <label htmlFor="password">รหัสผ่าน</label>
        <input
          id="password"
          name="password"
          type="password"
          autoComplete="current-password"
          value={password}
          onChange={(e) => setPassword(e.target.value)}
          required
        />
      </div>

      <button type="submit">เข้าสู่ระบบ</button>
    </form>
  );
}
```


---

## 13. หมวด G: ข้อกำหนดมาตรฐานความปลอดภัยรหัสผ่านบัญชีท้องถิ่น และการบังคับเปลี่ยนรหัสผ่านทุก 90 วัน (Enterprise Local Password Policy & 90-Day Rotation Framework Standard)

> [!IMPORTANT]
> **วัตถุประสงค์และขอบเขตการบังคับใช้ตามมาตรฐาน ISO 27001 (A.9.4.3 Password Management System):**
> * **บัญชี SSO (Active Directory / Central IAM):** สำหรับพนักงานที่ล็อกอินผ่าน Central IAM SSO วงจรชีวิตรหัสผ่านจะถูกบริหารจัดการและคุ้มครองโดย Active Directory Domain Controller และ Central IAM Portal โดยตรง
> * **บัญชีท้องถิ่นในระบบลูก (Local Spoke Accounts & Emergency Break-Glass Accounts):** สำหรับบัญชีเฉพาะระบบที่ไม่ได้ผูกกับ AD เช่น บัญชีผู้ดูแลระบบฉุกเฉิน (Break-Glass Local Admin), บัญชีผู้รับเหมาภายนอก, หรือบัญชีบริการในระบบลูก (Local DB Users) **ระบบลูกทุกระบบต้องปฏิบัติตามมาตรฐานการหมุนเวียนรหัสผ่านทุก 90 วันและความซับซ้อนของรหัสผ่านในหมวดนี้อย่างเคร่งครัด 100%** เพื่อป้องกันภัยคุกคามจากการเดารหัสผ่านและรหัสผ่านค้างเก่า

### 13.1 กฎเกณฑ์ความซับซ้อนของรหัสผ่านระดับองค์กร (Enterprise Password Complexity Rules)
รหัสผ่านของบัญชีท้องถิ่นทุกบัญชีต้องผ่านการตรวจสอบตามเกณฑ์ 6 ประการต่อไปนี้ ทั้งในฝั่ง Client-side (Real-time Feedback) และ Server-side (Strict Validation Guard):
1. **ความยาว (Length):** ความยาวขั้นต่ำ **8 ตัวอักษร** และสูงสุดไม่เกิน **16 ตัวอักษร** (Strict 8 - 16 characters)
2. **ตัวอักษรพิมพ์ใหญ่ (Uppercase):** มีตัวอักษรภาษาอังกฤษพิมพ์ใหญ่ `A-Z` อย่างน้อย 1 ตัว
3. **ตัวอักษรพิมพ์เล็ก (Lowercase):** มีตัวอักษรภาษาอังกฤษพิมพ์เล็ก `a-z` อย่างน้อย 1 ตัว
4. **ตัวเลข (Digits):** มีตัวเลข `0-9` อย่างน้อย 1 ตัว
5. **อักขระพิเศษ (Special Characters):** มีอักขระพิเศษอย่างน้อย 1 ตัวจากชุด `!@#$%^&*()_+-=[]{}|;:,.<>?/~`
6. **ห้ามมีชื่อผู้ใช้ (No Username in Password):** รหัสผ่านต้องไม่มีชื่อผู้ใช้ (`username`) ปะปนอยู่ (Case-insensitive check สำหรับชื่อที่มีความยาวตั้งแต่ 3 ตัวอักษรขึ้นไป)

---

### 13.2 การขยายโครงสร้างฐานข้อมูลของระบบลูก (Database Schema Requirements)
ระบบลูกต้องเพิ่มคอลัมน์ในตารางผู้ใช้ท้องถิ่น (เช่น `users` หรือ `accounts`) ดังนี้:

```sql
-- สำหรับ PostgreSQL
ALTER TABLE users ADD COLUMN IF NOT EXISTS password_changed_at TIMESTAMP WITH TIME ZONE DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE users ADD COLUMN IF NOT EXISTS must_change_password BOOLEAN DEFAULT TRUE;

-- สำหรับ MySQL / MariaDB
ALTER TABLE users ADD COLUMN password_changed_at DATETIME DEFAULT CURRENT_TIMESTAMP;
ALTER TABLE users ADD COLUMN must_change_password TINYINT(1) DEFAULT 1;

-- สำหรับ SQLite
ALTER TABLE users ADD COLUMN password_changed_at TIMESTAMP;
ALTER TABLE users ADD COLUMN must_change_password BOOLEAN DEFAULT 1;
```

---

### 13.3 วงจรการบังคับเปลี่ยนรหัสผ่านทุก 90 วัน (90-Day Forced Password Rotation Lifecycle)

```
┌────────────────────────────────────────────────────────────────────────┐
│                   90-DAY PASSWORD ROTATION LIFECYCLE                   │
└───────────────────────────────────┬────────────────────────────────────┘
                                    │
                                    ▼
                     [ ผู้ใช้ล็อกอินเข้าสู่ระบบลูก ]
                                    │
                                    ▼
       ┌─────────────────────────────────────────────────────────┐
       │ คำนวณ: (now - password_changed_at).days >= 90 วัน ?       │
       │ หรือ must_change_password == true ?                     │
       └────────────────────────────┬────────────────────────────┘
                                    │
                    ┌───────────────┴───────────────┐
                    │ ใช่ (ครบ 90 วัน / บังคับเปลี่ยน)│ ไม่ใช่ (ยังไม่ครบ)
                    ▼                               ▼
       ┌─────────────────────────┐      ┌─────────────────────────┐
       │ บล็อกการเข้าหน้าระบบงาน   │      │ อนุญาตให้เข้าใช้งานระบบ   │
       │ บังคับเปิด Modal เปลี่ยน │      │ ตามสิทธิ์ปกติ           │
       │ รหัสผ่านทันที (ห้ามข้าม) │      └─────────────────────────┘
       └────────────┬────────────┘
                    │
                    ▼
       ┌─────────────────────────┐
       │ ตรวจสอบ Complexity 8-16 │
       │ บันทึก hashed_password  │
       │ password_changed_at=now │
       │ must_change_password=F  │
       └─────────────────────────┘
```

1. **เมื่อล็อกอินสำเร็จ:**
   - ระบบลูกตรวจสอบ: หาก `(now - password_changed_at) >= 90 วัน` ให้ตั้งค่า `must_change_password = true`
2. **การกักกันสิทธิ์ (Access Interception):**
   - หาก `must_change_password == true`: ระบบลูกต้องแสดง Modal บังคับเปลี่ยนรหัสผ่านทันที โดยผู้ใช้ไม่สามารถกดปิด ปฏิเสธ หรือคลิกเข้าเมนูอื่นได้จนกว่าจะเปลี่ยนรหัสผ่านสำเร็จ
3. **เมื่อเปลี่ยนรหัสผ่านสำเร็จ:**
   - ตรวจสอบความซับซ้อนตามข้อ 13.1
   - บันทึก `hashed_password` ด้วยอัลกอริทึมที่ปลอดภัย (`bcrypt` หรือ `argon2`)
   - อัปเดต `password_changed_at = CURRENT_TIMESTAMP`
   - ปรับสถานะ `must_change_password = false`
   - บันทึกประวัติลง `transaction_logs` หมวดความปลอดภัย

---

### 13.4 โค้ดตัวอย่างมาตรฐานสำหรับ Spoke Applications (Ready-to-Use Implementations)

#### A. โค้ดภาษา Python (FastAPI / SQLAlchemy)

```python
import re
from datetime import datetime, timezone, timedelta
from typing import Optional
import bcrypt

LOCAL_PASSWORD_EXPIRY_DAYS = 90

def validate_password_complexity(password: str, username: Optional[str] = None) -> Optional[str]:
    """
    Enterprise Password Complexity Standard:
    - 8 to 16 characters
    - Uppercase (A-Z), Lowercase (a-z), Digit (0-9), Special Char
    - No username in password
    """
    if not password:
        return "กรุณาระบุรหัสผ่าน"
    pwd = password.strip()
    if len(pwd) < 8 or len(pwd) > 16:
        return f"รหัสผ่านต้องมีความยาวระหว่าง 8 ถึง 16 ตัวอักษร (ปัจจุบัน {len(pwd)} ตัวอักษร)"
    if not re.search(r"[A-Z]", pwd):
        return "รหัสผ่านต้องมีตัวอักษรพิมพ์ใหญ่ (A-Z) อย่างน้อย 1 ตัว"
    if not re.search(r"[a-z]", pwd):
        return "รหัสผ่านต้องมีตัวอักษรพิมพ์เล็ก (a-z) อย่างน้อย 1 ตัว"
    if not re.search(r"[0-9]", pwd):
        return "รหัสผ่านต้องมีตัวเลข (0-9) อย่างน้อย 1 ตัว"
    if not re.search(r"[!@#$%^&*()_+\-=\[\]{}|;:,.<>?/~`]", pwd):
        return "รหัสผ่านต้องมีอักขระพิเศษ (!@#$%^&*...) อย่างน้อย 1 ตัว"
    if username and len(username.strip()) >= 3 and username.strip().lower() in pwd.lower():
        return "รหัสผ่านต้องไม่มีชื่อผู้ใช้ (Username) ปะปนอยู่"
    return None

def is_password_expired(password_changed_at: Optional[datetime], created_at: Optional[datetime] = None) -> tuple[bool, int]:
    """Return (is_expired: bool, days_left: int) based on 90-day rotation policy."""
    now = datetime.now(timezone.utc)
    base_dt = password_changed_at or created_at or now
    if base_dt.tzinfo is None:
        base_dt = base_dt.replace(tzinfo=timezone.utc)
    days_elapsed = (now - base_dt).days
    days_left = max(0, LOCAL_PASSWORD_EXPIRY_DAYS - days_elapsed)
    return (days_elapsed >= LOCAL_PASSWORD_EXPIRY_DAYS, days_left)

# Route Handler Example
from fastapi import APIRouter, HTTPException, Depends
from pydantic import BaseModel

class ChangePasswordRequest(BaseModel):
    old_password: str
    new_password: str

@router.post("/api/auth/local/change-password")
def change_local_password(req: ChangePasswordRequest, current_user = Depends(get_current_user), db = Depends(get_db)):
    # 1. Verify old password
    if not bcrypt.checkpw(req.old_password.encode(), current_user.hashed_password.encode()):
        raise HTTPException(status_code=400, detail="รหัสผ่านเดิมไม่ถูกต้อง")

    # 2. Validate complexity
    err = validate_password_complexity(req.new_password, username=current_user.username)
    if err:
        raise HTTPException(status_code=400, detail=err)

    # 3. Hash and save new password
    salt = bcrypt.gensalt()
    current_user.hashed_password = bcrypt.hashpw(req.new_password.encode(), salt).decode()
    current_user.password_changed_at = datetime.now(timezone.utc)
    current_user.must_change_password = False
    db.commit()

    return {"status": "SUCCESS", "message": "เปลี่ยนรหัสผ่านเรียบร้อยแล้ว (มีอายุ 90 วัน)"}
```

#### B. โค้ดภาษา Node.js (Express / TypeScript)

```typescript
import bcrypt from "bcrypt";

const LOCAL_PASSWORD_EXPIRY_DAYS = 90;

export function validatePasswordComplexity(password: string, username?: string): string | null {
  const pwd = password.trim();
  if (pwd.length < 8 || pwd.length > 16) {
    return `รหัสผ่านต้องมีความยาวระหว่าง 8 ถึง 16 ตัวอักษร (ปัจจุบัน ${pwd.length} ตัวอักษร)`;
  }
  if (!/[A-Z]/.test(pwd)) return "รหัสผ่านต้องมีตัวอักษรพิมพ์ใหญ่ (A-Z) อย่างน้อย 1 ตัว";
  if (!/[a-z]/.test(pwd)) return "รหัสผ่านต้องมีตัวอักษรพิมพ์เล็ก (a-z) อย่างน้อย 1 ตัว";
  if (!/[0-9]/.test(pwd)) return "รหัสผ่านต้องมีตัวเลข (0-9) อย่างน้อย 1 ตัว";
  if (!/[!@#$%^&*()_+\-=\[\]{}|;:,.<>?/~`]/.test(pwd)) {
    return "รหัสผ่านต้องมีอักขระพิเศษ (!@#$%^&*...) อย่างน้อย 1 ตัว";
  }
  if (username && username.trim().length >= 3 && pwd.toLowerCase().includes(username.trim().toLowerCase())) {
    return "รหัสผ่านต้องไม่มีชื่อผู้ใช้ (Username) ปะปนอยู่";
  }
  return null;
}

export function isPasswordExpired(passwordChangedAt: Date | null): { expired: boolean; daysLeft: number } {
  const now = new Date();
  const base = passwordChangedAt ? new Date(passwordChangedAt) : now;
  const elapsedDays = Math.floor((now.getTime() - base.getTime()) / (1000 * 60 * 60 * 24));
  const daysLeft = Math.max(0, LOCAL_PASSWORD_EXPIRY_DAYS - elapsedDays);
  return { expired: elapsedDays >= LOCAL_PASSWORD_EXPIRY_DAYS, daysLeft };
}
```

#### C. โค้ดภาษา PHP (PDO / Native PHP)

```php
<?php
define('LOCAL_PASSWORD_EXPIRY_DAYS', 90);

function validatePasswordComplexity(string $password, ?string $username = null): ?string {
    $pwd = trim($password);
    $len = strlen($pwd);
    if ($len < 8 || $len > 16) {
        return "รหัสผ่านต้องมีความยาวระหว่าง 8 ถึง 16 ตัวอักษร (ปัจจุบัน {$len} ตัวอักษร)";
    }
    if (!preg_match('/[A-Z]/', $pwd)) {
        return "รหัสผ่านต้องมีตัวอักษรพิมพ์ใหญ่ (A-Z) อย่างน้อย 1 ตัว";
    }
    if (!preg_match('/[a-z]/', $pwd)) {
        return "รหัสผ่านต้องมีตัวอักษรพิมพ์เล็ก (a-z) อย่างน้อย 1 ตัว";
    }
    if (!preg_match('/[0-9]/', $pwd)) {
        return "รหัสผ่านต้องมีตัวเลข (0-9) อย่างน้อย 1 ตัว";
    }
    if (!preg_match('/[!@#$%^&*()_+\-=\[\]{}|;:,.<>?\/~`]/', $pwd)) {
        return "รหัสผ่านต้องมีอักขระพิเศษ (!@#$%^&*...) อย่างน้อย 1 ตัว";
    }
    if ($username && strlen(trim($username)) >= 3 && stripos($pwd, trim($username)) !== false) {
        return "รหัสผ่านต้องไม่มีชื่อผู้ใช้ (Username) ปะปนอยู่";
    }
    return null;
}

function checkPasswordExpiry90Days(?string $passwordChangedAt): array {
    $now = new DateTime('now', new DateTimeZone('UTC'));
    $base = $passwordChangedAt ? new DateTime($passwordChangedAt, new DateTimeZone('UTC')) : $now;
    $diff = $now->diff($base);
    $daysElapsed = (int)$diff->format('%a');
    $daysLeft = max(0, LOCAL_PASSWORD_EXPIRY_DAYS - $daysElapsed);
    return [
        'is_expired' => ($daysElapsed >= LOCAL_PASSWORD_EXPIRY_DAYS),
        'days_left'  => $daysLeft
    ];
}
```

#### D. โค้ดฝั่ง Frontend React Form พร้อม Real-time Checklist

```tsx
import React, { useState } from 'react';

interface PasswordFormProps {
  username: string;
  isExpired: boolean;
  onSuccess: () => void;
}

export function ForcedPasswordChangeModal({ username, isExpired, onSuccess }: PasswordFormProps) {
  const [newPassword, setNewPassword] = useState('');
  const [confirmPassword, setConfirmPassword] = useState('');
  const [error, setError] = useState<string | null>(null);

  const isLenValid = newPassword.length >= 8 && newPassword.length <= 16;
  const isUpperValid = /[A-Z]/.test(newPassword);
  const isLowerValid = /[a-z]/.test(newPassword);
  const isDigitValid = /[0-9]/.test(newPassword);
  const isSpecialValid = /[!@#$%^&*()_+\-=\[\]{}|;:,.<>?/~`]/.test(newPassword);
  const isNoUserValid = !username || username.length < 3 || !newPassword.toLowerCase().includes(username.toLowerCase());
  const isAllValid = isLenValid && isUpperValid && isLowerValid && isDigitValid && isSpecialValid && isNoUserValid;

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!isAllValid) {
      setError('กรุณาตั้งรหัสผ่านให้ตรงตามเกณฑ์ความปลอดภัยทั้งหมด');
      return;
    }
    if (newPassword !== confirmPassword) {
      setError('รหัสผ่านยืนยันไม่ตรงกัน');
      return;
    }
    // Call Spoke Backend API...
    onSuccess();
  };

  return (
    <div className="fixed inset-0 bg-slate-900/80 backdrop-blur-sm z-50 flex items-center justify-center p-4">
      <div className="bg-white rounded-2xl max-w-md w-full p-6 shadow-2xl border border-slate-200">
        <h3 className="text-base font-black text-slate-900 mb-1">
          {isExpired ? '⚠️ รหัสผ่านหมดอายุตามรอบความปลอดภัย 90 วัน' : '🔒 จำเป็นต้องเปลี่ยนรหัสผ่าน'}
        </h3>
        <p className="text-xs text-slate-500 mb-4">
          กรุณาตั้งรหัสผ่านใหม่ (8-16 ตัวอักษร) เพื่อดำเนินการเข้าใช้งานระบบ
        </p>

        {error && <div className="p-2.5 rounded-lg bg-rose-50 text-rose-800 text-xs font-bold mb-3">{error}</div>}

        <div className="p-3 bg-slate-50 rounded-xl border border-slate-200 text-[11px] mb-4 space-y-1">
          <div className="font-bold text-slate-700">ข้อกำหนดความปลอดภัยของรหัสผ่าน:</div>
          <div className={isLenValid ? 'text-emerald-700 font-bold' : 'text-slate-500'}>• ความยาว 8 - 16 ตัวอักษร</div>
          <div className={isUpperValid ? 'text-emerald-700 font-bold' : 'text-slate-500'}>• ตัวพิมพ์ใหญ่ (A-Z) อย่างน้อย 1 ตัว</div>
          <div className={isLowerValid ? 'text-emerald-700 font-bold' : 'text-slate-500'}>• ตัวพิมพ์เล็ก (a-z) อย่างน้อย 1 ตัว</div>
          <div className={isDigitValid ? 'text-emerald-700 font-bold' : 'text-slate-500'}>• ตัวเลข (0-9) อย่างน้อย 1 ตัว</div>
          <div className={isSpecialValid ? 'text-emerald-700 font-bold' : 'text-slate-500'}>• อักขระพิเศษ (!@#$%^&*...) อย่างน้อย 1 ตัว</div>
          <div className={isNoUserValid ? 'text-emerald-700 font-bold' : 'text-slate-500'}>• ห้ามมี Username ในรหัสผ่าน</div>
        </div>

        <form onSubmit={handleSubmit} className="space-y-3">
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">รหัสผ่านใหม่ *</label>
            <input
              type="password"
              required
              maxLength={16}
              value={newPassword}
              onChange={(e) => setNewPassword(e.target.value)}
              className="w-full px-3 py-2 border rounded-lg text-xs"
              placeholder="กรอกรหัสผ่านใหม่ (8-16 ตัวอักษร)"
            />
          </div>
          <div>
            <label className="block text-xs font-bold text-slate-700 mb-1">ยืนยันรหัสผ่านใหม่ *</label>
            <input
              type="password"
              required
              maxLength={16}
              value={confirmPassword}
              onChange={(e) => setConfirmPassword(e.target.value)}
              className="w-full px-3 py-2 border rounded-lg text-xs"
              placeholder="กรอกรหัสผ่านใหม่อีกครั้งให้ตรงกัน"
            />
          </div>
          <button
            type="submit"
            disabled={!isAllValid || newPassword !== confirmPassword}
            className="w-full py-2.5 rounded-lg bg-blue-600 hover:bg-blue-700 text-white font-bold text-xs disabled:opacity-50 mt-2"
          >
            บันทึกรหัสผ่านใหม่ (อายุ 90 วัน)
          </button>
        </form>
      </div>
    </div>
  );
}

---

## 14. หมวด H: ข้อกำหนดมาตรฐานการจัดการเซสชันและการตัดเซสชันเมื่อไม่มีการใช้งาน กำหนดค่าได้อิสระรายแอปพลิเคชัน (Configurable Per-Application Idle Session Timeout Framework Standard)

ตามมาตรฐานความปลอดภัยสารสนเทศ **ISO 27001 (Control A.9.4.2 User Authentication / Session Management)**, **NIST SP 800-63B (Section 7.2 Inactivity / Idle Timeout)** และข้อกำหนด **OWASP Session Management Cheat Sheet**:

> [!IMPORTANT]
> **กฎเหล็กด้านความปลอดภัย (Configurable Per-App Inactivity Policy):**  
> ทุกระบบลูก (Spoke Applications) ภายในเครือบริษัท วินโดว์ เอเชีย จำกัด (มหาชน) **ต้องมีกลไกตรวจจับการไม่มีการใช้งาน (Inactivity / Idle Timeout)** โดยสามารถกำหนดระยะเวลาแยกตามรายแอปพลิเคชันได้อย่างอิสระตามความเหมาะสมและระดับความเสี่ยงของระบบงาน (Risk Profile):  
> * **หน่วยเวลา:** ต้องระบุเป็น **"นาที" (Minutes)** เสมอ เช่น `30`, `60`, `120` นาที  
> * **ค่าแนะนำมาตรฐานความปลอดภัย:** `30` นาที สำหรับระบบความมั่นคงสูง เช่น ระบบการเงิน บัญชี ทะเบียน หรือระบบที่มีข้อมูลส่วนบุคคล (PDPA/Sensitive Data)  
> * **ช่องทางการตั้งค่า:**  
>   1. **หน้า Settings ของระบบลูก (Spoke Portal):** เก็บค่าในตาราง `system_settings` คีย์ `ciam_idle_timeout_minutes`  
>   2. **หน้า Application Settings บน Central IAM:** สามารถระบุ `idle_timeout_minutes` รายแอปได้ เพื่อให้ระบบลูกดึงไปปรับใช้  
> * หากผู้ใช้งานเปิดหน้าจอทิ้งไว้โดยไม่มีการเคลื่อนไหวหรือโต้ตอบเกินระยะเวลาที่ตั้งไว้ ระบบต้องทำการ **Invalidate Session (ตัดเซสชัน), ล้าง Token/Cookie และบังคับให้ออกจากระบบ (Auto-Logout) ไปยังหน้า Login ทันที** เพื่อป้องกันความเสี่ยงจากการถูกสวมรอยหรือเข้าถึงข้อมูลโดยไม่ได้รับอนุญาต (Session Hijacking / Unattended Workstation Exposure)

---

### 14.1 สถาปัตยกรรมตัวจับเวลาเซสชันแบบคู่ (Dual-Timer Session Architecture)

ระบบลูกต้องจัดการเวลาเซสชันโดยแบ่งออกเป็น **2 ระดับที่ทำงานควบคู่กัน (Dual-Timer)**:

```
┌────────────────────────────────────────────────────────────────────────────────────────┐
│                        DUAL-TIMER SESSION MANAGEMENT ARCHITECTURE                      │
├───────────────────────────────────────────┬────────────────────────────────────────────┤
│ 1. Absolute Maximum Lifetime (Hard Limit) │ 2. Inactivity / Idle Timeout (Sliding Limit)│
├───────────────────────────────────────────┼────────────────────────────────────────────┤
│ • กำหนดโดย: `ciam_session_ttl_minutes`    │ • กำหนดโดย: `ciam_idle_timeout_minutes`    │
│ • ค่ามาตรฐาน: 480 นาที (8 ชั่วโมง)         │ • ตั้งค่าได้อิสระในหน่วยนาที เช่น 30, 60,  │
│ • ไม่ว่าผู้ใช้จะคลิกใช้งานตลอดเวลาหรือไม่   │   120 นาที (ค่าแนะนำความปลอดภัย: 30 นาที)  │
│   เซสชันจะหมดอายุแน่นอนเมื่อครบ 8 ชม.     │ • จับเวลา Inactivity ตั้งแต่คำขอ/อีเวนต์    │
│ • ป้องกันการเปิดเซสชันทิ้งไว้ข้ามวัน       │   สุดท้ายของผู้ใช้ หากไม่มีการใช้งานเกิน   │
│ • ต้อง Login ใหม่ทุกรอบวันทำงาน            │   เวลาที่ตั้งไว้ ระบบจะตัดเซสชันทันที      │
│                                           │ • หากผู้ใช้ขยับ/โต้ตอบ เวลานี้จะ Reset     │
└───────────────────────────────────────────┴────────────────────────────────────────────┘
```

---

### 14.2 การกำหนดค่าแบบไดนามิกในฐานข้อมูล (`system_settings`)

ตามหลักการ **Zero `.env` Dependency** ระบบลูกต้องเก็บค่าการตั้งเวลา Idle Timeout ลงในตาราง `system_settings` หมวด `central_iam`:

| Key | Data Type | Default Value | คำอธิบาย |
| :--- | :---: | :---: | :--- |
| `ciam_idle_timeout_minutes` | integer | `30` | ระยะเวลาที่อนุญาตให้ผู้ใช้ไม่มีการใช้งาน (Idle Timeout) ก่อนระบบจะตัดเซสชันและบังคับออกจากระบบอัตโนมัติ (หน่วย: นาที, ตั้งค่าได้ตามความเหมาะสม เช่น 30, 60, 120 นาที) |
| `ciam_idle_warning_seconds` | integer | `60` | ระยะเวลานับถอยหลังแจ้งเตือนผู้ใช้งานบนหน้าจอก่อนตัดเซสชัน (หน่วย: วินาที, ค่าแนะนำ: 60 วินาที แสดงกล่องเตือนล่วงหน้า 1 นาทีก่อนครบกำหนด) |
| `ciam_session_ttl_minutes`  | integer | `480` | อายุสูงสุดของเซสชันหรือ Access Token (Hard Limit 8 ชั่วโมง) |

---

### 14.3 มาตรฐานการทำงานฝั่ง Client (Frontend Inactivity Detection & Countdown Modal)

1. **การดักจับ User Activity Events:**
   - Frontend ต้องดักจับกิจกรรมของผู้ใช้งานผ่าน Event Listener ระดับ `window`:
     - `mousemove`, `mousedown`, `keydown`, `touchstart`, `scroll`, `click`
   - ต้องทำ **Throttling / Debouncing (1 - 2 วินาที)** เพื่อประหยัด CPU ของเบราว์เซอร์
   - เมื่อมี Event ให้บันทึก `last_activity_timestamp = Date.now()`
2. **การแจ้งเตือนล่วงหน้า (Warning Countdown Modal):**
   - เมื่อเวลาผ่านไปจนเหลือ 60 วินาทีก่อนครบกำหนดเวลา Idle Timeout (เช่น ที่นาทีที่ 29 หากตั้ง 30 นาที, หรือนาทีที่ 59 หากตั้ง 60 นาที):
   - แสดง Modal ป๊อปอัปแจ้งเตือนพร้อมเวลานับถอยหลัง:
     *"⚠️ คุณไม่มีการใช้งานระบบมาระยะหนึ่ง ระบบจะออกจากระบบอัตโนมัติเพื่อความปลอดภัยในอีก {seconds} วินาที [ขยายเวลาใช้งาน]"*
   - หากผู้ใช้คลิกปุ่ม **"ขยายเวลาใช้งาน"** ให้ส่งคำขอ Heartbeat/Ping ไปยัง Backend เพื่อรีเซ็ตตัวนับทั้งฝั่ง Frontend และ Backend
3. **การตัดเซสชันเมื่อครบกำหนด (Auto-Logout Execution — Coordinated SSO Termination v2.17.0):**
   - หากนับถอยหลังจนครบกำหนดเวลาโดยไม่มีการโต้ตอบ:
   - ลบ Access Token / In-Memory Session / SessionStorage / LocalStorage และ Cookie เซสชันของ Spoke App
   - เรียก Backend API `/api/auth/logout` ของระบบลูกเพื่อทำลาย Server-Side Session และบันทึก Log `session_idle_timeout`
   - **Coordinated SSO Logout (เฉพาะเซสชัน SSO — ข้อบังคับ v2.17.0 / v2.19.0):**
     - **หากเป็นเซสชัน SSO (`auth_provider === "sso"`):** นำทางผ่าน Central IAM End-Session Endpoint พร้อมแนบ `full_logout=1&reason=idle_timeout`:
       ```ts
       const spokeLoginUrl = `${window.location.origin}/login?reason=idle_timeout&redirect_uri=${encodeURIComponent(window.location.pathname)}`;
       window.location.href = `${ciamBaseUrl}/api/v1/oauth/logout?full_logout=1&reason=idle_timeout&post_logout_redirect_uri=${encodeURIComponent(spokeLoginUrl)}`;
       ```
     - **หากเป็นเซสชัน Local (`auth_provider === "local"`):** **ห้าม**ส่งผ่าน `/api/v1/oauth/logout` เด็ดขาด ให้ตรงไปยัง `/login?reason=idle_timeout&redirect_uri=...` ของ Spoke App เท่านั้น
   - *(หมายเหตุ: หากอ่าน `ciam_base_url` ยังไม่ได้ ให้ fallback ไปยัง `/login?reason=idle_timeout&redirect_uri=...` ของ Spoke App)*
   - หน้า Login แสดงแบนเนอร์สีเหลืองแจ้งเตือน: *"เซสชันของคุณหมดอายุเนื่องจากไม่มีการใช้งานระบบเกินระยะเวลาที่กำหนด (Idle Timeout) กรุณาเข้าสู่ระบบใหม่อีกครั้ง"* และเมื่อผู้ใช้กดปุ่ม **เข้าสู่ระบบด้วย Window Asia SSO** ต้องส่ง `&prompt=login&reason=idle_timeout` เพื่อบังคับยืนยันตัวตนใหม่ที่ CIAM (ดูรายละเอียดข้อ 14.7)

---

### 14.4 มาตรฐานการตรวจสอบฝั่ง Server (Backend Inactivity Verification & Middleware Guard)

ห้ามพึ่งพาเฉพาะ JavaScript Frontend เพียงอย่างเดียว เนื่องจากผู้ใช้อาจปิดฝาโน้ตบุ๊ก ปิดแท็บ หรือมีสคริปต์หลุด Backend ของระบบลูกต้องมีกลไกตรวจสอบเวลา Inactivity ของแต่ละ Request เสมอ:

1. **Session-based / Cookie-based Applications:**
   - ทุก Request ที่มี Cookie เซสชันแนบมา ให้ตรวจสอบ:
     ```
     idle_limit_ms = ciam_idle_timeout_minutes * 60 * 1000;
     if (current_time - session.last_active_at > idle_limit_ms) {
         session.destroy();
         log_idle_timeout(session.user, client_ip, ciam_idle_timeout_minutes);
         return HTTP 401 Unauthorized ("Session expired due to inactivity");
     }
     session.last_active_at = current_time; // Sliding reset
     ```
2. **JWT-based Applications (Stateless with Cache / Refresh):**
   - บันทึก `last_seen_at` ของ User ลงใน In-memory Cache / Redis / DB
   - หากคำขอ API ถัดไปมีช่องว่างเวลาเกิน `ciam_idle_timeout_minutes` นาที ให้ปฏิเสธการ Refresh หรือ Reject ด้วย HTTP 401
   - ส่ง Response Header: `X-Session-Expired: idle_timeout`

---

### 14.5 การบันทึก Audit Log (Transaction Logs ISO 27001)

เมื่อระบบตัดเซสชันผู้ใช้จาก Idle Timeout ระบบลูกต้องบันทึก `transaction_logs` ดังนี้:

| Category | Action | Status | Client IP (Mandatory) | Message (ภาษาไทย) | Triggered By | Details (JSON) |
| :--- | :--- | :---: | :---: | :--- | :--- | :--- |
| `ciam_sso` | `session_idle_timeout` | `info` | Client IP จริง | ระบบตัดเซสชันและออกจากระบบอัตโนมัติเนื่องจากไม่มีการใช้งานเกิน {minutes} นาที (Idle Timeout) | `system:idle_timeout` | `{"idle_minutes": 30, "user": "{username}"}` |

---

### 14.6 โค้ดตัวอย่างพร้อมใช้งานสำหรับทีม Developer (Ready-to-Use Implementation)

#### 14.6.1 โค้ดตัวอย่าง React / Next.js / TypeScript (Frontend Inactivity Hook)

```tsx
import { useEffect, useState, useRef, useCallback } from 'react';

interface IdleTimeoutOptions {
  idleTimeoutMinutes?: number; // ค่าเริ่มต้น 30 นาที
  warningSeconds?: number;     // ค่าเริ่มต้น 60 วินาที
  ciamBaseUrl?: string;        // เช่น https://ciam.windowasia.com (จาก system_settings)
  onTimeout?: () => void;
  onExtend?: () => void;
}

export function useIdleTimeout({
  idleTimeoutMinutes = 30,
  warningSeconds = 60,
  ciamBaseUrl,
  onTimeout,
  onExtend
}: IdleTimeoutOptions = {}) {
  const [isWarning, setIsWarning] = useState(false);
  const [secondsRemaining, setSecondsRemaining] = useState(warningSeconds);
  const lastActivityRef = useRef<number>(Date.now());
  const timerRef = useRef<NodeJS.Timeout | null>(null);

  const resetActivity = useCallback(() => {
    lastActivityRef.current = Date.now();
    if (isWarning) {
      setIsWarning(false);
      setSecondsRemaining(warningSeconds);
      if (onExtend) onExtend();
    }
  }, [isWarning, warningSeconds, onExtend]);

  // Throttled activity listener
  useEffect(() => {
    let lastRecorded = 0;
    const handleUserActivity = () => {
      const now = Date.now();
      if (now - lastRecorded > 1500) { // Throttle 1.5s
        lastRecorded = now;
        if (!isWarning) {
          lastActivityRef.current = now;
        }
      }
    };

    const events = ['mousemove', 'mousedown', 'keydown', 'touchstart', 'scroll', 'click'];
    events.forEach((evt) => window.addEventListener(evt, handleUserActivity, { passive: true }));

    return () => {
      events.forEach((evt) => window.removeEventListener(evt, handleUserActivity));
    };
  }, [isWarning]);

  // Periodic interval check every 1 second
  useEffect(() => {
    const idleTimeoutMs = idleTimeoutMinutes * 60 * 1000;
    const warningThresholdMs = idleTimeoutMs - warningSeconds * 1000;

    timerRef.current = setInterval(() => {
      const elapsed = Date.now() - lastActivityRef.current;

      if (elapsed >= idleTimeoutMs) {
        // 30 Minutes Inactivity reached: Trigger Auto-Logout
        if (timerRef.current) clearInterval(timerRef.current);
        if (onTimeout) {
          onTimeout();
        } else {
          // Clear local session; route through CIAM Coordinated Logout ONLY for active SSO sessions (v2.19.0)
          const isSsoSession = localStorage.getItem('app_auth_provider') === 'sso';
          localStorage.removeItem('access_token');
          localStorage.removeItem('app_auth_provider');
          localStorage.removeItem('app_launch_origin');
          sessionStorage.clear();
          const spokeLoginUrl = `${window.location.origin}/login?reason=idle_timeout&redirect_uri=${encodeURIComponent(window.location.pathname)}`;
          if (isSsoSession && ciamBaseUrl) {
            window.location.href = `${ciamBaseUrl.replace(/\/+$/, '')}/api/v1/oauth/logout?full_logout=1&reason=idle_timeout&post_logout_redirect_uri=${encodeURIComponent(spokeLoginUrl)}`;
          } else {
            window.location.href = `/login?reason=idle_timeout&redirect_uri=${encodeURIComponent(window.location.pathname)}`;
          }
        }
      } else if (elapsed >= warningThresholdMs) {
        // Within warning countdown window (e.g. last 60 seconds)
        setIsWarning(true);
        const rem = Math.max(0, Math.ceil((idleTimeoutMs - elapsed) / 1000));
        setSecondsRemaining(rem);
      } else {
        if (isWarning) setIsWarning(false);
      }
    }, 1000);

    return () => {
      if (timerRef.current) clearInterval(timerRef.current);
    };
  }, [idleTimeoutMinutes, warningSeconds, onTimeout, isWarning]);

  return {
    isWarning,
    secondsRemaining,
    resetActivity
  };
}
```

#### 14.6.2 โค้ดตัวอย่าง Python / FastAPI (Backend Idle Session Inactivity Middleware)

```python
import time
from fastapi import Request, HTTPException, status
from starlette.middleware.base import BaseHTTPMiddleware
from sqlalchemy.orm import Session
from app.core.database import SessionLocal
from app.models.setting import SystemSetting

class IdleTimeoutMiddleware(BaseHTTPMiddleware):
    """
    ISO 27001 Compliance: Invalidate server-side session if idle exceeds 30 minutes.
    """
    def __init__(self, app, default_idle_minutes: int = 30):
        super().__init__(app)
        self.default_idle_minutes = default_idle_minutes
        self._cache_idle_sec = default_idle_minutes * 60
        self._last_setting_fetch = 0

    def _get_idle_limit_seconds(self) -> int:
        now = time.time()
        if now - self._last_setting_fetch > 300: # Cache setting for 5 mins
            try:
                with SessionLocal() as db:
                    st = db.query(SystemSetting).filter_by(setting_key="ciam_idle_timeout_minutes").first()
                    if st and st.value:
                        self._cache_idle_sec = int(st.value) * 60
            except Exception:
                pass
            self._last_setting_fetch = now
        return self._cache_idle_sec

    async def dispatch(self, request: Request, call_next):
        # Exclude static assets and login endpoints
        path = request.url.path
        if path.startswith(("/static", "/favicon", "/api/auth/login", "/api/auth/sso")):
            return await call_next(request)

        session = request.scope.get("session")
        if session and "user" in session:
            now = int(time.time())
            last_activity = session.get("last_activity_at", now)
            idle_limit = self._get_idle_limit_seconds()

            if now - last_activity > idle_limit:
                # 30-minute idle limit exceeded: Invalidate session
                session.clear()
                raise HTTPException(
                    status_code=status.HTTP_401_UNAUTHORIZED,
                    detail="เซสชันหมดอายุเนื่องจากไม่มีการใช้งานเกิน 30 นาที (Idle Timeout กรุณาเข้าสู่ระบบใหม่)",
                    headers={"X-Session-Expired": "idle_timeout"}
                )

            # Sliding reset: Update last activity timestamp
            session["last_activity_at"] = now

        response = await call_next(request)
        return response
```

#### 14.6.3 โค้ดตัวอย่าง Node.js / Express (Session Inactivity Guard)

```javascript
// Express Middleware for 30-minute Inactivity Timeout
function idleTimeoutGuard(req, res, next) {
  // Skip public assets and login routes
  if (req.path.startsWith('/public') || req.path.startsWith('/auth/login') || req.path.startsWith('/api/auth/sso')) {
    return next();
  }

  if (req.session && req.session.user) {
    const now = Date.now();
    const idleLimitMs = (req.app.locals.idleTimeoutMinutes || 30) * 60 * 1000;
    const lastActivity = req.session.lastActivityAt || now;

    if (now - lastActivity > idleLimitMs) {
      // Invalidate session
      req.session.destroy((err) => {
        if (req.xhr || req.headers.accept?.includes('json')) {
          res.setHeader('X-Session-Expired', 'idle_timeout');
          return res.status(401).json({ error: 'Session expired due to 30-minute idle timeout' });
        }
        res.redirect('/login?reason=idle_timeout&redirect_uri=' + encodeURIComponent(req.originalUrl));
      });
      return;
    }

    // Sliding reset
    req.session.lastActivityAt = now;
  }
  next();
}
```

---

### 14.7 มาตรฐาน Coordinated SSO Idle Timeout และการบังคับ Re-Authentication (`v2.17.0`)

เพื่อปิดช่องโหว่กรณีผู้ใช้งานเปิด Spoke App ทิ้งไว้จนเกิด Idle Timeout แล้วมีผู้อื่นมากดปุ่ม **"เข้าสู่ระบบด้วย Window Asia SSO"** หรือย้อนกลับหน้า Central IAM Portal (`/portal`) เพื่อเข้าต่อโดยไม่ต้องกรอกรหัสผ่านใหม่ ระบบลูกทุกระบบต้องปฏิบัติตามกฎ 4 ข้อต่อไปนี้:

1. **Coordinated SSO Logout เมื่อ Spoke เกิด Idle Timeout (เฉพาะเซสชัน SSO):**
   - เมื่อ Spoke App ตัดเซสชันเนื่องจาก Idle Timeout (ทั้งจาก Frontend Countdown หรือ Backend `401 X-Session-Expired: idle_timeout`) ห้ามทำแค่ลบ Token ฝั่ง Spoke แล้วหยุดอยู่ที่หน้า Login ของตนเอง **สำหรับผู้ใช้ที่ล็อกอินผ่าน SSO** (ส่วนผู้ใช้ที่ล็อกอินด้วย Local Account ต้องกลับไปที่หน้า `/login?reason=idle_timeout` ของ Spoke โดยตรง ไม่ส่งผ่าน CIAM)
   - สำหรับเซสชัน SSO ให้ล้าง Session ภายใน Spoke แล้วส่งเบราว์เซอร์ผ่าน Central IAM End-Session Endpoint:
     ```text
     GET {ciam_base_url}/api/v1/oauth/logout?full_logout=1&reason=idle_timeout&post_logout_redirect_uri=<encoded_spoke_login_url>
     ```
   - Central IAM จะเพิกถอน JWT Session บนเซิร์ฟเวอร์ (`POST /api/v1/auth/logout`), ล้าง `localStorage` ของ CIAM แล้ว Redirect กลับมายังหน้า Login ของ Spoke อย่างสมบูรณ์
2. **บังคับแนบ `prompt=login&reason=idle_timeout` เมื่อกดปุ่ม SSO หลัง Idle Timeout:**
   - ในหน้า Login / `/auth/start` ของ Spoke App หากตรวจพบ Query `?reason=idle_timeout` (หรือบันทึก flag ชั่วคราวใน `sessionStorage`) เมื่อผู้ใช้กดปุ่ม **เข้าสู่ระบบด้วย Window Asia SSO** ให้แนบพารามิเตอร์ OIDC:
     ```text
     &prompt=login&reason=idle_timeout
     ```
     ไปยัง `/oauth/authorize` ของ Central IAM
   - เมื่อ Central IAM ได้รับ `prompt=login`, `reason=idle_timeout`, หรือ `max_age=0` จะปฏิเสธ Seamless SSO (`HTTP 401 X-Session-Expired: reauth_required`) และบังคับแสดงฟอร์มกรอกชื่อผู้ใช้ + รหัสผ่านใหม่เสมอ
3. **CIAM Strict 30-Minute Idle & Server-Side Token Revocation:**
   - Central IAM บังคับนับเวลา Idle Timeout (30 นาที) ต่อเนื่องทั้งฝั่ง Client และ Server (`last_activity_at` + `session_revoked_before`) โดยไม่ Pause เมื่อออกไปใช้งานระบบลูก และรองรับการเพิกถอน Token ผ่าน `POST /api/v1/auth/logout`
4. **Framework Compliance Handshake (`v2.17.0`):**
   - เมื่อ Spoke App อัปเดตกลไกข้อ 1–2 เรียบร้อยแล้ว ให้ปรับค่า `"framework_version": "2.17.0"` ใน Endpoint Ping / Directory / Heartbeat ของตนเองเพื่อให้ CIAM แสดงสถานะ Compliance สีเขียวบนหน้า `/applications`

---

## 15. หมวด I: ข้อกำหนดมาตรฐานเอกสารพิมพ์เขียวระบบภายในหน้าตั้งค่า (Mandatory In-App System Blueprint & AI Docs-as-Code Standard)

> [!IMPORTANT]
> **วัตถุประสงค์และขอบเขตการบังคับใช้ (Multi-Team & AI-Assisted Governance):**
> เพื่อป้องกันปัญหาโค้ดกลายเป็น Black Box เมื่อพัฒนาร่วมกันหลายทีมและใช้ AI Coding Assistant ทุกระบบในเครือ บริษัท วินโดว์ เอเชีย จำกัด (มหาชน) ต้องจัดทำเอกสารพิมพ์เขียวระบบแบบ **Docs-as-Code (`docs/blueprint/*.md`)** และเปิดหน้า **System Blueprint** ให้ **ผู้ดูแลระบบ (Admin / Auditor)** ตรวจสอบได้โดยตรงจากหน้า **System Settings** ของแต่ละแอปพลิเคชัน

### 15.1 โครงสร้างมาตรฐาน `docs/blueprint/` (5 ไฟล์หลัก)

ทุก Repository ต้องมีโฟลเดอร์ `docs/blueprint/` (และ Mount เข้า Container/Production Build) ประกอบด้วย 5 ไฟล์มาตรฐาน:

| ไฟล์ | เนื้อหาบังคับ | รูปแบบแนะนำ |
| :--- | :--- | :--- |
| `01-architecture.md` | Tech Stack, Ports, Network Topology, External Dependencies (CIAM, AD, ERP, DB) | Mermaid `flowchart TD` + ตาราง |
| `02-business-flows.md` | Sequence / Flowchart ของ Flow หลักทั้งหมด (Login/SSO, Approval, Sync, Webhook, Error Handling) | Mermaid `sequenceDiagram` |
| `03-functions-catalog.md` | สารบัญ API Routers, Controllers, Services, Functions (หน้าที่, Input/Output, Business Rule, ไฟล์อ้างอิง) | ตาราง Markdown |
| `04-data-and-api.md` | โครงสร้างฐานข้อมูลหลัก (ER Diagram), ตารางสำคัญ, API Matrix และ RBAC Permission Matrix | Mermaid `erDiagram` + ตาราง |
| `05-decisions-and-gotchas.md` | Architecture Decision Records (ADRs), ข้อควรระวัง/ข้อจำกัดระบบ และ Pre-Commit Checklist | Markdown |

> **ข้อห้ามเด็ดขาด (ISO 27001 Zero-Secrets Rule):** ห้ามใส่รหัสผ่าน, Secret Key, API Key, Token หรือ Connection String จริงลงในไฟล์ `docs/blueprint/*.md` โดยเด็ดขาด ให้ระบุเฉพาะชื่อตัวแปร Environment หรือชื่อคีย์ใน `system_settings`

### 15.2 API มาตรฐานสำหรับ System Blueprint (Admin-Only RBAC)

1. **`GET /api/v1/system/blueprint` (หรือ `/api/system/blueprint`):**
   - **RBAC Guard:** อนุญาตเฉพาะผู้ดูแลระบบ/ผู้ตรวจสอบ (`SUPER_ADMIN`, `ADMIN`, `AUDITOR`) เท่านั้น ผู้ใช้ทั่วไปต้องถูกปฏิเสธด้วย `HTTP 403 Forbidden`
   - **Response:** คืนรายการหมวดเอกสาร (`sections`) ที่อ่านตรงจาก `docs/blueprint/*.md` พร้อม `updated_at`, `has_mermaid`, `line_count` และ `last_updated_at` รวม
   - **Audit Log:** บันทึก `VIEW_SYSTEM_BLUEPRINT` พร้อม Client IP จริงลง `transaction_logs` / Audit Trail
2. **`GET /api/v1/system/blueprint/export`:**
   - รวมทุกหมวดเป็นไฟล์ Markdown เดียว (`{APP_CODE}_SYSTEM_BLUEPRINT_YYYYMMDD.md`) พร้อมบันทึก `EXPORT_SYSTEM_BLUEPRINT` และ Client IP

### 15.3 หน้าจอ System Blueprint ใน System Settings

- ในหน้า **System Settings** ของระบบลูก ต้องมีปุ่มหรือแท็บ **`System Blueprint (Admin)`** (ซ่อนจาก User ทั่วไป และเช็ก Role ทั้งฝั่ง UI และ API)
- หน้าแสดงผลต้องรองรับ: สารบัญหมวดเอกสาร, ช่องค้นหาข้อความ, การแสดงผล Markdown + **Mermaid Diagram**, ปุ่ม **Export `.md`** และ **พิมพ์ / Save PDF** เพื่อใช้ส่งตรวจ ISO 27001

### 15.4 กฎบังคับ AI ของทีม Dev ทุกระบบ (`AGENTS.md` / `.cursorrules` + Generator Prompt)

ทุกทีมต้องวางไฟล์ `AGENTS.md` (หรือ `.cursorrules` / `CLAUDE.md`) ไว้ที่ Root ของ Repo โดยระบุกฎ **"No Doc, No Done"**:

```markdown
## 1. Session Startup Protocol (บังคับทุกครั้ง)
ก่อนตอบคำถามหรือแก้ไขโค้ด AI Agent ต้องอ่านไฟล์ใน `docs/blueprint/*.md` ก่อนเสมอ

## 2. Post-Modification Rule (No Doc, No Done)
ทุกครั้งที่มีการเพิ่ม/แก้ไข API Route, Database Model, Service, Function หรือ Business Flow:
- ต้องอัปเดตไฟล์ที่เกี่ยวข้องใน `docs/blueprint/*.md` ให้ตรงกับโค้ดจริง 100% ก่อน `git commit`
- ห้ามใส่ Secret Key, Password หรือ Token จริงลงใน `docs/blueprint/` เด็ดขาด
```

---

## 16. หมวด J: ข้อกำหนดมาตรฐานความมั่นคงปลอดภัยระบบ API ตาม OWASP API Security Top 10 (2023) และประกาศแจ้งเตือน ThaiCERT (`v2.18.0`)

> [!IMPORTANT]
> **วัตถุประสงค์และขอบเขตการบังคับใช้ (ThaiCERT / สกมช. & OWASP API Security Top 10 - 2023):**
> ตามประกาศแจ้งเตือนของ **ศูนย์ประสานการรักษาความมั่นคงปลอดภัยระบบคอมพิวเตอร์แห่งชาติ (ThaiCERT / สกมช.)** ระบบลูก (Spoke Applications) ทุกระบบในเครือ บริษัท วินโดว์ เอเชีย จำกัด (มหาชน) รวมถึงระบบงานใหม่ (เช่น FleetSys) และระบบงานเดิม (IRM, QMS, QOL, PettyCash, APEX, MTPulse) ต้องยกระดับความมั่นคงปลอดภัยของ API ให้ครบทั้ง 10 ข้อดังนี้

### 16.1 การควบคุมสิทธิ์ทุกระดับ: BOLA / BOPLA / BFLA (API1, API3, API5)
1. **API1:2023 — Broken Object Level Authorization (BOLA):**
   - ทุก Endpoint ที่รับ ID ของ Record (เช่น `/orders/{id}`, `/notifications/{id}/read`, `/trips/{id}`) **ต้องตรวจสอบ Ownership หรือ Scope แผนก/สิทธิ์เทียบกับ `current_user` ที่ฝั่ง Server ทุกครั้ง** ห้ามเชื่อ `user_id` หรือ `owner_id` ที่ส่งมาจาก Client Body
   - หากผู้ใช้ไม่มีสิทธิ์เข้าถึง Record นั้น ให้ตอบ `HTTP 403` หรือ `HTTP 404` ทันที (ห้าม Filter หลังส่งข้อมูลหรือปล่อยให้อัปเดตข้ามบัญชี)
2. **API3:2023 — Broken Object Property Level Authorization (BOPLA):**
   - **ขาเข้า (Anti-Mass Assignment):** ใช้ Explicit Allowlist Schema (Pydantic / Zod / DTO) แยกระหว่าง Request ของผู้ใช้ทั่วไปกับ Request ของ Admin ห้ามให้ผู้ใช้ทั่วไปส่งฟิลด์อ่อนไหว เช่น `role`, `is_admin`, `use_ad_auth`, `is_active`, `password_changed_at` มาเขียนทับใน DB
   - **ขาออก (No Excessive Data Exposure):** Response Schema ต้องส่งออกเฉพาะฟิลด์ที่จำเป็น ห้ามส่ง `hashed_password`, `pin_hash`, `client_secret`, `api_key`, หรือข้อมูลส่วนตัวเกินจำเป็นกลับไปใน List API; Endpoint ที่เปิดดู Secret/Credentials ต้องจำกัดสิทธิ์เฉพาะ `SUPER_ADMIN`/`ADMIN` และบันทึก Audit Log ทุกครั้ง
3. **API5:2023 — Broken Function Level Authorization (BFLA):**
   - แยก Dependency / Middleware ตรวจสิทธิ์ตามหน้าที่ให้ชัดเจน (เช่น `require_super_admin`, `require_admin_write`, `require_ops_write`, `require_read_only_auditor`)
   - บัญชี `AUDITOR` ต้องถูกจำกัดสิทธิ์เป็น **Read-Only** เท่านั้น ห้ามเรียกฟังก์ชันแก้ไข/ลบ/ปิดบัญชี/แก้ตั้งค่า

### 16.2 ความปลอดภัยการยืนยันตัวตน, Token Hygiene และข้อยกเว้น PIN หน้างาน (API2)
1. **ห้ามมี Dev Auth Bypass / Mock User Fallback บน Production:** Middleware ยืนยันตัวตนต้องตอบ `HTTP 401 Unauthorized` ทันทีเมื่อไม่มี Token หรือ Token ไม่ถูกต้อง/หมดอายุ/ถูกเพิกถอน ห้ามใส่โค้ด Fallback ไปยัง User คนแรกของฐานข้อมูล
2. **ห้ามส่ง Token/API Key ใน URL Query String:** ห้ามรับ `?token=` หรือ `?api_key=` ใน Query Parameter เพื่อป้องกันข้อมูลลับติดใน Access Log, Proxy Log และ Browser History — ต้องรับผ่าน HTTP Header (`Authorization: Bearer ...`, `X-Management-API-Key`, `X-MCP-API-Key`) เท่านั้น
3. **Constant-Time Secret Comparison:** การเทียบ M2M API Key / Webhook Secret ต้องใช้ `hmac.compare_digest` (หรือ `crypto.timingSafeEqual`) เสมอ
4. **ข้อยกเว้นบัญชีใช้ PIN สำหรับพนักงานหน้างาน/คนขับรถ (เช่น FleetSys):**
   - ใช้ได้เฉพาะบัญชี Role หน้างานที่ได้รับอนุมัติข้อยกเว้น (Least Privilege — **ห้ามใช้ PIN กับบัญชี Admin/Manager เด็ดขาด**)
   - ต้องเก็บ PIN แบบ Hash (`bcrypt`/`argon2`), บังคับ Account Lockout เมื่อกรอกผิดติดต่อกัน (เช่น 5 ครั้ง ล็อก 15 นาที), ใช้ Rate Limit คุม, และบันทึก `ip_address` ลง `transaction_logs` ทุกครั้ง พร้อมบันทึกเหตุผล Risk Acceptance ใน `docs/blueprint/05-decisions-and-gotchas.md`

### 16.3 การจำกัดทรัพยากรและการป้องกันบอทเชิงธุรกิจ (API4, API6)
1. **ขยาย Rate Limiting ออกนอกหน้า Login:**
   - นอกจาก Login (หมวด F: `10 req/min`) ต้องติด Rate Limit บน Endpoint ที่ใช้ทรัพยากร/ค่าใช้จ่ายสูงหรือเสี่ยงถูกปั่น ได้แก่ OAuth Token/Authorize, **AI Copilot `/chat`**, Endpoint ส่ง Email/SMS/Telegram/Web Push, และ Export รายงานขนาดใหญ่
2. **จำกัดขนาด Payload และ Pagination:**
   - กำหนดขีดจำกัดขนาด Request Body (เช่น `2 MB` สำหรับ JSON API ทั่วไป และ `10 MB` สำหรับไฟล์อัปโหลด) หากเกินต้องตอบ `HTTP 413 Payload Too Large`
   - ทุก List Endpoint ต้องบังคับ `limit` / `page_size` สูงสุด (เช่น `<= 100`) ห้ามคืนทั้งตารางแบบไม่จำกัด

### 16.4 การป้องกัน SSRF และการรับข้อมูลจาก Third-Party API อย่างปลอดภัย (API7, API10)
1. **URL Validation & Cloud Metadata Block (API7):**
   - ทุก Endpoint ที่รับ URL จากผู้ใช้หรือ Admin (เช่น Push Endpoint, Webhook URL, AI `base_url`) ต้อง Validate Scheme (`https://` สำหรับอินเทอร์เน็ตสาธารณะ), ปฏิเสธ Embedded Credentials (`user:pass@host`), และ **บล็อก Cloud Metadata / Link-Local (`169.254.0.0/16`, `metadata.google.internal`, `fd00:ec2::254`)** เสมอ
   - สำหรับ Browser Web Push Subscription ต้องตรวจสอบ Domain Allowlist (`fcm.googleapis.com`, `web.push.apple.com`, `updates.push.services.mozilla.com`, `*.notify.windows.com`) ห้ามอนุญาต Arbitrary IP หรือ Host ภายใน
2. **Unsafe Consumption Guard (API10):**
   - การเรียก Third-Party/Spoke API ด้วย HTTP Client (`httpx`, `fetch`, `axios`) ต้องปิด `follow_redirects=False`, กำหนด Timeout ชัดเจน, ตรวจ Schema/Sanitize ข้อมูลขาเข้าเสมือน Untrusted Input, และ Escape HTML ก่อนนำไปสร้าง Email/Report

### 16.5 การปิดช่องโหว่การตั้งค่า Production และการจัดทำคลัง API (API8, API9)
1. **ปิดเอกสาร API สาธารณะบน Production:** ตั้งค่า `docs_url=None`, `redoc_url=None`, `openapi_url=None` เมื่อ `ENVIRONMENT=production` (และตัด Route `/docs`, `/openapi.json` ออกจาก Traefik/Nginx)
2. **CORS Allowlist ที่รัดกุม:** ห้ามตั้ง `allow_origins=["*"]` คู่กับ `allow_credentials=True` เด็ดขาด ต้องระบุ Domain จริงของแอปเท่านั้น
3. **Security Headers & Safe Errors:** เพิ่ม `X-Content-Type-Options: nosniff`, `X-Frame-Options: DENY`, `Referrer-Policy: strict-origin-when-cross-origin`, `Cache-Control: no-store` บนเส้นทาง Auth/Credentials และปิด Stack Trace ใน Error 500
4. **API Inventory ใน `docs/blueprint/04-data-and-api.md` (API9):** ทุก Spoke ต้องบันทึกทะเบียน Endpoint ทั้งหมดพร้อม Role ขั้นต่ำและสถานะ (`ACTIVE` / `DEPRECATED`) และถอด Legacy/Debug Endpoint ที่เลิกใช้แล้วออกอย่างเป็นระบบ
5. **Framework Compliance Handshake (`v2.19.0`):** เมื่อระบบลูกอัปเดตมาตรฐาน OWASP API Security Top 10 (2023) และ Entry-Origin-Aware Logout ครบถ้วนแล้ว ให้ส่ง `"framework_version": "2.19.0"` กลับมายัง CIAM

### 16.6 ตัวอย่างการตั้งค่า Traefik / Reverse Proxy ด่านหน้า (Quick-Win Mitigation)
```yaml
# ตัวอย่าง Traefik Labels บน Docker Compose สำหรับ Production (ไม่เปิด /docs และ /openapi.json)
- "traefik.http.routers.spoke-api.rule=Host(`app.windowasia.com`) && PathPrefix(`/api`)"
- "traefik.http.middlewares.spoke-sec-headers.headers.contentTypeNosniff=true"
- "traefik.http.middlewares.spoke-sec-headers.headers.frameDeny=true"
- "traefik.http.middlewares.spoke-ratelimit.ratelimit.average=100"
- "traefik.http.middlewares.spoke-ratelimit.ratelimit.burst=200"
- "traefik.http.middlewares.spoke-bodylimit.buffering.maxRequestBodyBytes=2097152"
```

---

## หมวด K (ข้อ 17): Admin-Only Settings Visibility, Standard Event ID Taxonomy, Centralized Spoke Log Ingestion & External SIEM Interoperability (`v2.20.0`)

### 17.1 การจำกัดการมองเห็นเมนูและ API ตั้งค่าระบบเฉพาะ Admin (Strict Admin-Only Settings)
- เมนู **ตั้งค่าระบบ (System Settings)** และหน้าคอนฟิกทั้งหมด (เช่น การแจ้งเตือน Bot, SMTP, AI API Key, AD Cluster, Web Push Config, SIEM Forwarding, Central IAM Integration) **ต้องซ่อนจาก UI และบล็อกด้วย `HTTP 403 Forbidden` ฝั่ง Backend** สำหรับผู้ใช้งานทุกบทบาทที่ไม่ใช่ **`SUPER_ADMIN` หรือ `ADMIN`** (`IT_HELPDESK`, `AUDITOR`, `USER`, `PORTAL_USER` ห้ามเห็นและห้ามเรียกอ่าน Secret/Config)
- Route Guard ฝั่ง Frontend ต้อง Redirect ผู้ใช้ที่ไม่มีสิทธิ์ออกจากหน้า `/settings` ทันที และห้ามยิง API อ่านค่า Settings เมื่อ Role ไม่ใช่ Admin
- หากมี Health Pill/Monitor ที่ผู้ใช้ Console ทั่วไปจำเป็นต้องเห็น ให้คืนเฉพาะสถานะ `ONLINE/OFFLINE` และ Latency โดย **ตัด/ซ่อนฟิลด์ `config` (`bot_token`, `chat_id`, schedule, secrets) ออกเป็น `null`**

### 17.2 ตารางรหัสเหตุการณ์มาตรฐาน (Windows-Aligned Numeric Event ID Taxonomy)
ทุกระบบใช้รหัสเหตุการณ์ตัวเลขเดียวกันโดยอิงมาตรฐาน **Microsoft Windows Security Event IDs (`46xx`/`47xx`)** และขยายช่วง **`51xx`–`59xx`** สำหรับเหตุการณ์เฉพาะองค์กร:

| Event ID | มาตรฐานอ้างอิง | หมวดหมู่ | ความหมายเหตุการณ์ | Severity เริ่มต้น |
| :---: | :--- | :--- | :--- | :---: |
| **`4624`** | MS Event ID 4624 | `AUTH` | เข้าสู่ระบบสำเร็จ (Local / AD / SSO / Passkey) | `INFO` |
| **`4625`** | MS Event ID 4625 | `AUTH` | เข้าสู่ระบบล้มเหลว / ถูกปฏิเสธ | `MEDIUM` |
| **`4634`** | MS Event ID 4634 | `AUTH` | ออกจากระบบ (Manual Logout) | `INFO` |
| **`4647`** | MS Event ID 4647 | `AUTH` | ตัดเซสชันอัตโนมัติ (Idle Timeout) | `LOW` |
| **`4648`** | MS Event ID 4648 | `AUTH` | ยืนยันตัวตนข้ามระบบ (OIDC / Seamless SSO) | `INFO` |
| **`4719`** | MS Event ID 4719 | `POLICY` | แก้ไขการตั้งค่าระบบ / นโยบายความปลอดภัย / SIEM | `MEDIUM` |
| **`4720`** | MS Event ID 4720 | `IDENTITY` | สร้างบัญชีผู้ใช้ / ค้นพบบัญชีใหม่ | `LOW` |
| **`4722`** | MS Event ID 4722 | `IDENTITY` | เปิดใช้งานบัญชีผู้ใช้ | `LOW` |
| **`4723`** | MS Event ID 4723 | `IDENTITY` | ผู้ใช้เปลี่ยนรหัสผ่านเอง | `LOW` |
| **`4724`** | MS Event ID 4724 | `IDENTITY` | ผู้ดูแลระบบรีเซ็ตรหัสผ่าน | `MEDIUM` |
| **`4725`** | MS Event ID 4725 | `IDENTITY` | ปิดใช้งาน / ระงับสิทธิ์บัญชีผู้ใช้ | `HIGH` |
| **`4726`** | MS Event ID 4726 | `IDENTITY` | ลบบัญชีผู้ใช้ | `HIGH` |
| **`4728`** | MS Event ID 4728 | `IDENTITY` | เปลี่ยนแปลงบทบาท / สิทธิ์ผู้ดูแล | `HIGH` |
| **`4738`** | MS Event ID 4738 | `IDENTITY` | แก้ไขโปรไฟล์ / ผูกตัวตน / ข้อยกเว้น | `LOW` |
| **`4740`** | MS Event ID 4740 | `AUTH` | บัญชีถูกล็อก / บล็อกบอทและ Rate Limit | `HIGH` |
| **`5101`–`5105`** | `CIAM-51xx` | `POLICY` | ลงทะเบียน/แก้ไข/ลบแอป, เปิดดู Secret (`5104`), ดู Blueprint (`5105`) | `INFO`–`HIGH` |
| **`5201`–`5203`** | `CIAM-52xx` | `WEBAUTHN` | ลงทะเบียน/เพิกถอน/ตรวจพบความผิดปกติ Passkey (`5203`) | `LOW`–`CRITICAL` |
| **`5301`–`5303`** | `CIAM-53xx` | `SYNC` | ซิงก์ AD/Spoke, ปฏิเสธ Override, Mass-Disable Guard (`5303`) | `INFO`–`CRITICAL` |
| **`5401`–`5404`** | `CIAM-54xx` | `HR_GOVERNANCE` | HR ลาออก Auto-Block, ตั้งคิว, Mass-Block Guard (`5403`) | `LOW`–`CRITICAL` |
| **`5501`–`5504`** | `CIAM-55xx` | `SYSTEM_ALERT` | Daily Digest, Telegram Alert, Web Push Broadcast, SIEM Test/Forward (`5504`) | `INFO`–`MEDIUM` |
| **`5601`** | `CIAM-5601` | `SPOKE_APP` | เปิด/ปิดโหมดฉุกเฉิน Break-Glass บนระบบลูก | `CRITICAL` |
| **`5602`** | `CIAM-5602` | `SPOKE_APP` | ส่งออกข้อมูล/รายงานสำคัญจากระบบลูก | `LOW` |
| **`5603`** | `CIAM-5603` | `SPOKE_APP` | เหตุการณ์ธุรกิจ/ทั่วไปจากระบบลูก | `INFO` |

> ⚠️ **หมายเหตุ:** รหัส `4862` ใน Windows Security Log เป็น Event ของการสร้าง/จัดการ DNS/Audit Policy เฉพาะทาง สำหรับ **Login สำเร็จ** ใช้ **`4624`** และ **Login ล้มเหลว** ใช้ **`4625`** ตามมาตรฐาน Microsoft

### 17.3 มาตรฐานการส่ง Log จากระบบลูกมายัง Central IAM (Centralized Spoke Log Ingestion)
ระบบลูกทุกโหมด (Mode A / Mode B / Mode C) ต้องส่ง Security & Audit Events สำคัญขึ้นมายัง Central IAM แบบ **Non-blocking Best-Effort** (ห้ามทำให้การ Login หรือใช้งานของระบบลูกพังหาก CIAM ช้าหรือติดต่อไม่ได้):

1. **ช่องทางที่ 1 — REST Push (`POST https://ciam.windowasia.com/api/v1/logs/ingest`):**
   - **Headers บังคับ:**
     - `Content-Type: application/json`
     - `X-Spoke-App-Code: <app_code>` (เช่น `irm`, `qms`, `apex`, `pettycash`)
     - `X-Management-API-Key: <api_key>` (หรือ `X-Spoke-API-Key` — ตรวจสอบด้วย `hmac.compare_digest`)
   - **ข้อจำกัด:** สูงสุด `100` รายการต่อคำขอ, Rate Limit `120 req/min` ต่อระบบลูก
   - **Idempotency:** แนบ `external_event_id` (Unique ID จาก `transaction_logs` ของระบบลูก) เพื่อให้ CIAM ป้องกันการบันทึกซ้ำ
   - **Secret Redaction:** CIAM ทำการ Mask คีย์ที่เป็นความลับ (`password`, `token`, `secret`, `api_key`, `authorization`, `cookie`) ใน `details` เป็น `***REDACTED***` อัตโนมัติ
   - **ตัวอย่าง Payload:**
     ```json
     {
       "app_code": "irm",
       "events": [
         {
           "event_id": 4624,
           "action_type": "SPOKE_LOGIN_SUCCESS",
           "severity": "INFO",
           "actor_username": "chaiwat.n",
           "target_username": "chaiwat.n",
           "status": "SUCCESS",
           "reason": "เข้าสู่ระบบ IRM ผ่าน Window Asia SSO",
           "ip_address": "10.8.0.14",
           "external_event_id": "irm-tx-982341",
           "occurred_at": "2026-12-23T08:15:00Z",
           "details": { "auth_provider": "sso", "launch_origin": "portal" }
         }
       ]
     }
     ```
2. **ช่องทางที่ 2 — Mode C Outbound Agent (`POST /api/v1/agent/heartbeat`):**
   - สามารถแนบฟิลด์ `"logs": [ ... ]` (สูงสุด `100` รายการ) ไปพร้อมรอบ Heartbeat ได้ทันทีโดยไม่ต้องเปิด API เพิ่ม

### 17.4 ตัวอย่างโค้ดอ้างอิงฝั่ง Spoke (Python FastAPI & Node.js Express)
```python
# Python (httpx, Non-blocking best-effort)
import httpx

async def ship_log_to_ciam(ciam_base_url: str, app_code: str, api_key: str, event: dict):
    try:
        async with httpx.AsyncClient(timeout=2.5, follow_redirects=False) as client:
            await client.post(
                f"{ciam_base_url.rstrip('/')}/api/v1/logs/ingest",
                headers={
                    "X-Spoke-App-Code": app_code,
                    "X-Management-API-Key": api_key,
                },
                json={"app_code": app_code, "events": [event]},
            )
    except Exception:
        pass  # ห้ามทำให้ Flow หลักของระบบลูกหยุดทำงาน
```

```javascript
// Node.js (fetch, Non-blocking best-effort)
async function shipLogToCiam({ ciamBaseUrl, appCode, apiKey, event }) {
  try {
    await fetch(`${ciamBaseUrl.replace(/\/$/, "")}/api/v1/logs/ingest`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-Spoke-App-Code": appCode,
        "X-Management-API-Key": apiKey,
      },
      body: JSON.stringify({ app_code: appCode, events: [event] }),
      signal: AbortSignal.timeout(2500),
      redirect: "manual",
    });
  } catch {
    // Best-effort shipping: keep local transaction_logs intact
  }
}
```

### 17.5 การส่งต่อ Log ไปยัง External SIEM (Standard Formats)
Central IAM รองรับการส่งต่อ Audit Logs ทั้งของ CIAM และ Spoke Apps ไปยังระบบ Log ภายนอก (เช่น Wazuh, Splunk, QRadar, Elastic/Graylog, Microsoft Sentinel):
- **Protocols:** `SYSLOG_UDP`, `SYSLOG_TCP`, `SYSLOG_TLS` (RFC 5424), และ `HTTP_WEBHOOK`
- **Formats:** `CEF` (ArcSight/QRadar/Wazuh), `RFC5424_JSON`, `JSON` (Elastic Common Schema 8.11), และ `SPLUNK_HEC`
- **Manual Export:** `GET /api/v1/audit-logs/export?format=csv|json|cef` พร้อมรองรับ Filter ตาม `source_app`, `event_id`, `category`, `severity`, `status`, `date_from`, `date_to`
- **Framework Compliance Handshake (`v2.20.0`):** เมื่อระบบลูกอัปเดตครบทุกข้อในหมวด K แล้ว ให้ส่ง `"framework_version": "2.20.0"` กลับมายัง Central IAM




