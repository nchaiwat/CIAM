# 02. แผนผังการทำงานหลักของระบบ (Core Business & Security Flows)

เอกสารนี้สรุปลำดับการทำงาน (Flow) ของฟังก์ชันสำคัญใน Central IAM เพื่อให้นักพัฒนาและผู้ตรวจสอบระบบเข้าใจเส้นทางข้อมูลระหว่าง Frontend, Backend, Active Directory และ Spoke Applications

---

## 1. Unified Front Door Login & 3-Layer Bot Defense Flow

```mermaid
sequenceDiagram
    autonumber
    actor U as ผู้ใช้ / Browser (Password Manager)
    participant FE as Next.js /login
    participant BE as FastAPI /api/v1/auth
    participant AD as AD Gateway Cluster

    FE->>BE: GET /api/v1/auth/login-challenge
    BE-->>FE: challenge_token (HMAC-SHA256 + server_ts_ms)
    Note over U,FE: ผู้ใช้กรอกหรือ Autofill ด้วย Google Password Manager
    FE->>BE: POST /api/v1/auth/login (username, password, challenge_token, decoys)
    BE->>BE: Layer 1: Sliding-Window IP Rate Limit (10 req/60s)
    BE->>BE: Layer 2: Honeypot Check (corporate_fax / security_honey)
    BE->>BE: Layer 3: verify_login_challenge (Server Clock Delta >= 350ms, <= 24h)
    alt บัญชี Local Admin / PORTAL_USER ใน DB
        BE->>BE: verify_password (bcrypt) + Check Lockout / 90-day Expiry
    else บัญชีพนักงานองค์กร (AD)
        BE->>AD: authenticate_via_ad_gateway_cluster (POST /api/v2/login + Smart Failover AD1 -> AD2...)
        AD-->>BE: Authenticated User Profile (หรือหยุดทันทีเมื่อรหัสผิด 401/403 User Lockout)
    end
    BE-->>FE: JWT Access Token + User Metadata (is_ad_user, role, must_change_password)
    Note over FE: PORTAL_USER -> /portal | Admin -> /portal (พร้อมปุ่ม Admin Console)
```

### 1.1 WebAuthn / Passkey (Face ID / Touch ID / Biometrics) Login Flow

```mermaid
sequenceDiagram
    autonumber
    actor U as ผู้ใช้ (iOS PWA / Android / PC)
    participant FE as Next.js (/login, /oauth/authorize, /portal)
    participant BE as FastAPI (/auth/webauthn/* & /oauth/authorize/passkey)
    participant DB as PostgreSQL (user_passkeys, webauthn_challenges)

    Note over U,DB: Enrollment (หลังล็อกอินด้วย AD/Local แล้ว)
    FE->>BE: POST /auth/webauthn/register/options (Bearer JWT)
    BE->>DB: บันทึก single-use registration challenge (TTL 180s)
    FE->>U: navigator.credentials.create() -> Face ID / Touch ID
    FE->>BE: POST /auth/webauthn/register/verify (attestationObject)
    BE->>BE: ตรวจ origin, rpIdHash, UP/UV/AT flags, แปลง COSE -> PEM (ES256/RS256)
    BE->>DB: บันทึก user_passkeys + Audit PASSKEY_REGISTERED

    Note over U,DB: Passwordless Login (Face ID)
    FE->>BE: POST /auth/webauthn/login/options
    BE->>DB: บันทึก single-use authentication challenge
    FE->>U: navigator.credentials.get() -> แตะปุ่มและสแกน Face ID
    FE->>BE: POST /auth/webauthn/login/verify (หรือ /oauth/authorize/passkey)
    BE->>BE: ตรวจ origin, rpIdHash, UP/UV, ลายเซ็นดิจิทัล, sign_count (รองรับ iCloud 0->0)
    BE->>DB: ตรวจ Zero-Trust: is_active, hr_status != RESIGNED, AD Active (Offboard = Auto-Revoke)
    BE-->>FE: ออก JWT Access Token (หรือ OIDC auth code) + Audit PASSKEY_LOGIN_SUCCESS
```

---

## 2. OIDC PKCE + RFC 9700 Seamless SSO Bounce Flow

```mermaid
sequenceDiagram
    autonumber
    actor U as พนักงาน (Authenticated on /portal)
    participant PORTAL as CIAM Portal (/portal)
    participant SPOKE as Spoke App (/auth/start & /callback)
    participant CIAM as CIAM OAuth (/oauth/authorize, /token, /userinfo)

    U->>PORTAL: คลิกเปิดแอปพลิเคชัน Spoke
    PORTAL->>CIAM: POST /oauth/portal/launch (เช็ก Active, SSO, Network Policy)
    CIAM-->>PORTAL: คืน launch_url (/auth/start?launch=portal ของ Spoke)
    PORTAL->>SPOKE: Redirect ไป Spoke /auth/start?launch=portal
    SPOKE->>SPOKE: บันทึก launch_origin=portal + สร้าง PKCE (code_verifier, code_challenge S256) + state
    SPOKE->>CIAM: Redirect ไป /oauth/authorize?client_id=...&code_challenge=...
    CIAM->>CIAM: ตรวจ Active CIAM Session (ไม่หมดอายุ 8h, ไม่ Idle > 30m, ไม่ติด prompt=login/idle_timeout)
    alt Session ปกติภายใน 30 นาที
        CIAM-->>SPOKE: Auto-Approve (< 400ms) Redirect กลับ Callback พร้อม ?code=...&state=...
    else Idle Timeout > 30 นาที / ถูกล้าง Session / prompt=login
        CIAM-->>U: แสดงฟอร์มกรอกชื่อผู้ใช้ + รหัสผ่านใหม่เสมอ
    end
    Note over SPOKE: Step 0 Guard: หาก Spoke ปิด SSO/Break-Glass ต้อง Reject HTTP 503
    SPOKE->>CIAM: POST /api/v1/oauth/token (code + code_verifier + client_secret)
    CIAM-->>SPOKE: RS256 id_token + access_token (พร้อม claim ciam_origin_ip)
    SPOKE->>CIAM: GET /api/v1/oauth/userinfo (Bearer access_token)
    CIAM-->>SPOKE: sub, preferred_username, email, department, group
```

---

## 3. Unified Two-Way Directory Sync (04:00 & Manual Parity), Safety Guard & Authority Lock

> **Unified Sync Pipeline:** ทั้งรอบอัตโนมัติ **04:00 น.** (`execute_sync_all`), ปุ่มซิงก์ทุกแอป (`/applications/sync-all`), ปุ่มซิงก์รายระบบ (`/applications/{id}/sync`), และปุ่มซิงก์ AD หน้า Directory (`/directory/sync-ad`) ใช้ Pipeline เดียวกันทั้งหมด (`sync_single_application`) โดยเรียงลำดับคงที่ **AD → M365 → Spoke Apps**

```mermaid
flowchart TD
    START["เริ่ม Sync (Scheduled 04:00 / Manual AD & Spoke -> sync_single_application)"] --> ORDER["จัดลำดับ: AD (1st) -> M365 (2nd) -> Spokes"]
    ORDER --> FETCH["ดึง Inventory (รองรับ null/userAccountControl fallback ไม่ตีความ null เป็น False)"]
    FETCH --> GUARD{"AD Mass-Disable Guard:\nปิดพร้อมกัน >= 15 และ >= 30%?"}
    GUARD -->|"ใช่ (ผิดปกติ)"| BLOCK["ระงับการเขียนทับ DB\nบันทึก AD_SYNC_MASS_DISABLE_BLOCKED + แจ้งเตือน Admin"]
    GUARD -->|"ปกติ"| PERSIST["ตรวจ Mapping เดิมใน AppAccountMapping\n(Respect Admin Merges + Phonetic Aliases)"]
    PERSIST --> CHECK_LOCK{"is_status_locked == True?"}
    CHECK_LOCK -->|"ใช่"| REJECT_OVR["คงสถานะจาก CIAM ห้าม Spoke ทับ\nบันทึก SPOKE_OVERRIDE_REJECTED"]
    CHECK_LOCK -->|"ไม่ใช่"| TS_CMP["เทียบ status_updated_at vs spoke_status_updated_at\n(Latest Timestamp Wins)"]
    TS_CMP --> INFRA_TYPE{"เป็น Direct Infra หรือไม่?"}
    INFRA_TYPE -->|"ใช่ (AD/M365/SAP/pfSense)"| PRUNE_INFRA["ลบบัญชีที่ไม่อยู่ในต้นทางทันที (ไม่มีสถานะ WAIT)"]
    INFRA_TYPE -->|"ไม่ใช่ (SSO Spoke)"| PENDING_CHECK["หากสร้างจาก CIAM แต่ Spoke ยังไม่มี -> คง PENDING_PROVISION\nและคิว/Push สร้างบัญชีลง Spoke"]
    PRUNE_INFRA --> RECON["Reconciliation + Recalculate Discrepancies หลัง AD Sync"]
    PENDING_CHECK --> RECON
    RECON -->|"AD Inactive + Spoke Active & ไม่มี Exception"| GHOST["ติดสถานะ DISCREPANCY (บัญชีผี)\nอัปเดต KPI + Daily Digest + Web Push"]
    RECON -->|"ตรงกัน / ได้รับอนุมัติข้อยกเว้น"| INSYNC["สถานะ IN_SYNC (+ กู้คืน AdminUser อัตโนมัติถ้า AD Active)"]
```

---

## 4. 1-Click Instant Offboarding Flow

```mermaid
flowchart LR
    REQ["Admin กด Offboard (/offboarding)"] --> PREVIEW["POST /offboarding/preview\nรวบรวม AD + ทุก Spoke App Mappings"]
    PREVIEW --> EXEC["POST /offboarding/execute\n(reason, effective_date)"]
    EXEC --> STEP1["1. ปิดบัญชีใน AD Gateway (หากเปิดสิทธิ์ patch)"]
    STEP1 --> STEP2["2. วนปิดทุกระบบลูก\n- Mode A: PATCH status\n- Mode C: คิว DISABLE_USER\n- SAP B1 / RPA"]
    STEP2 --> STEP3["3. ปิด AdminUser.is_active\nและเพิกถอน Web Push Subscriptions"]
    STEP3 --> STEP4["4. ออก Certificate CERT-YYYYMMDD-XXXXXX\n+ บันทึก IamAuditLog (พร้อม Client IP)"]
```

---

## 4.1 HR Resignation Watchtower Flow (Humansoft Excel & Auto SSO/Spoke Block)

```mermaid
flowchart TD
    UP["อัปโหลดไฟล์ลาออก Humansoft Excel/CSV\n(/api/v1/hr-offboarding/upload-preview)"] --> PARSE["Order-Independent Parser\n(จับคู่คอลัมน์อัตโนมัติ + ตัดคำนำหน้าไทย + แปลง พ.ศ.→ค.ศ.)"]
    PARSE --> MATCH{"4-Tier Identity Matcher"}
    MATCH -->|"100% รหัสพนักงาน / ชื่อไทยตรงเป๊ะ"| GUARD{"Mass-Block Circuit Breaker\n(>= 10 คน และ >= 10% Active?)"}
    MATCH -->|"< 100% (Suggested)"| REVIEW["แท็บ 'รอยืนยันจับคู่'\n(Admin ผูกบัญชี + จำชื่อไทยถาวร)"]
    MATCH -->|"0% ไม่พบบัญชี IT"| NOIT["แยกแท็บ 'ไม่มีบัญชี IT'"]
    GUARD -->|"เกินเกณฑ์"| STOP["ระงับ Auto-Block ชั่วคราว\nแจ้ง Telegram + Web Push ให้ Admin ตรวจ"]
    GUARD -->|"ปกติ (หรือ Override)"| DATE{"วันลาออก <= วันนี้?"}
    DATE -->|"ยังไม่ถึงวันมีผล"| SCHED["ตั้ง hr_status = RESIGNED_PENDING\nเข้าคิว Scheduler ตรวจทุก 5 นาที"]
    DATE -->|"ถึง/เลยวันลาออก"| ENFORCE["1. ตั้ง hr_status = RESIGNED + ปิด AdminUser + เพิกถอน Web Push\n2. Force ปิดทุก Spoke (Mode A + Mode C Queue) + Lock สิทธิ์\n3. ป้องกันการล็อกอินและป้องกัน AD Sync 04:00 กู้คืนสิทธิ์\n4. แจ้ง Telegram + Web Push + แสดง HR-Ghost หาก AD ยังเปิด"]
```

---

## 5. Hybrid Operations Alerting (AD / SAP / Daily Digest / Web Push)

- **AD Cluster Multi-VPN & SAP Real-Time Monitor (`scheduler.py` + `telegram_service.py` + `ad_proxy.py`):** ตรวจสอบ **ทุกช่องทาง** ใน AD Gateway Cluster พร้อมกันแบบ Concurrent (`probe_ad_gateway_cluster` แยก State Machine รายโหนด `AD1`, `AD2`, ... อิสระจากกัน) และ SAP B1 Service Layer (ค่าเริ่มต้น 300s พร้อม Anti-Flapping Retry 2.5s) สถานะคลัสเตอร์แบ่งเป็น `ONLINE` (ครบทุกช่องทาง), `DEGRADED` (บางช่องทางขัดข้องแต่ยังทำงานผ่าน Failover), และ `OFFLINE` (ขัดข้องทั้งหมด) เมื่อโหนดใดล่มแจ้งทันที (`OFFLINE_IMMEDIATE` พร้อมระบุชื่อโหนดและสถานะ Failover) → แจ้งเตือนซ้ำรายชั่วโมง (`OFFLINE_REMINDER`) → แจ้งกู้คืนพร้อม Downtime (`ONLINE_RECOVERED`) และแสดงป้ายสถานะสดรายโหนด (`AD1`, `AD2`, ..., `SAP`) บน Top Header Bar
- **Daily Email Digest (`daily_digest_service.py`):** ส่งสรุปรายวันเวลา 07:00 น. กรองผู้ส่ง/ผู้รับที่ Disabled และบล็อกโดเมนที่ส่งออกไม่ได้ (`.local`, `.internal` ฯลฯ) พร้อมรายงานสถานะรายโหนดของ AD Gateway Cluster (`AD1`, `AD2`, ...), บัญชีผี (`AD_GHOST` และ `HR_GHOST`), สถานะและเวอร์ชัน Spoke Framework จริงของแต่ละระบบลูก (`LATEST` / `OUTDATED` / `UNKNOWN` / `Native Infra` เทียบกับ `CURRENT_SPOKE_FRAMEWORK_VERSION`), และสรุปทุกความเคลื่อนไหวของบัญชีในรอบ 24 ชม. (สร้างใหม่, ปิดใช้งาน/ลาออก, เปิดใช้งานคืน, ควบคุมสิทธิ์)
- **Web Push & Notification Inbox (`web_push_service.py`, `sw.js`, `webPush.ts`):** เข้ารหัส Payload มาตรฐาน RFC 8291 (`aes128gcm`) + VAPID ES256 (RFC 8292) ส่งแจ้งเตือนด้วย `Urgency: high` และ Non-Collapsing `tag` พร้อมแนบ `unread_count` ไปยัง Service Worker (`sw.js`) เพื่อแสดง Banner + สั่นเตือน + อัปเดตตัวเลข App Icon Badge (`setAppBadge`), บันทึก Notification Inbox และตัด Subscription ที่ตอบกลับ `404`/`410` อัตโนมัติ (จำกัด Push Endpoint ด้วย Vendor Allowlist, ป้องกัน BOLA บน Inbox, และซิงก์สถานะอุปกรณ์จริงกับ `/subscriptions/me`)

---

## 6. OWASP API Security Top 10 (2023) Request Defense Pipeline (`main.py`, `deps.py`, `url_security.py`)

```mermaid
flowchart LR
    REQ["Incoming HTTP Request"] --> CORS["Strict CORS Allowlist\n(No '*' + Credentials)"]
    CORS --> SIZE{"Content-Length\n<= 2MB (Upload 10MB)?"}
    SIZE -->|เกิน| R413["HTTP 413 Payload Too Large"]
    SIZE -->|ผ่าน| AUTH["Strict Bearer JWT / API Key\n(No Dev Fallback, No ?token=)"]
    AUTH -->|ไม่มี/หมดอายุ| R401["HTTP 401 Unauthorized"]
    AUTH -->|ผ่าน| RBAC["Granular RBAC\n(SUPER_ADMIN / ADMIN / IT_HELPDESK / AUDITOR Read-Only / PORTAL_USER)"]
    RBAC -->|สิทธิ์ไม่พอ| R403["HTTP 403 Forbidden"]
    RBAC -->|ผ่าน| GUARD["BOLA + SSRF + Rate Limit Guards\n(url_security + SlidingWindowRateLimiter)"]
    GUARD --> RESP["Response + Security Headers\n(nosniff, DENY, no-store on Auth/Creds)"]
```


### 2.x Centralized Spoke Log Ingestion & External SIEM Forwarding (`v2.20.0`)

```mermaid
flowchart LR
    SPOKE["Spoke Apps\n(IRM / QMS / APEX / PettyCash / MTPulse)"] -->|"POST /api/v1/logs/ingest\n(or Heartbeat logs[])"| INGEST["Ingest Guard\n(API Key + Rate Limit 120/m\n+ Dedupe + Secret Redaction)"]
    CIAM["CIAM Core Actions\n(Auth / Identity / Policy / HR)"] --> HOOK["SQLAlchemy Hooks\n(before_insert Event ID\n+ after_commit Queue)"]
    INGEST --> DB[("iam_audit_logs\n(event_id, event_category,\nseverity, source_app_code)")]
    INGEST --> HOOK
    HOOK --> UI["/audit-logs\nExpandable Explorer\n+ CSV / ECS JSON / CEF Export"]
    HOOK -->|"Non-blocking Queue"| SIEM["SIEM Forwarder\n(Syslog RFC 5424 UDP/TCP/TLS\nCEF / ECS JSON / Splunk HEC)"]
    HOOK -->|"Non-blocking Queue"| THREAT["Threat Detection Engine\n(Brute-Force / Spray / Compromise\nBreak-Glass / Resigned Probing)"]
    THREAT -->|"Event ID 5505 + Cooldown"| TG["Telegram Group + Web Push"]
    THREAT -->|"24h Summary + Risk Escalation"| DIGEST["Daily Digest Email (07:00 น.)"]
    SIEM --> EXT["External SIEM / Log Server\n(Wazuh / Splunk / QRadar / Sentinel)"]
```

---

## 7. HumanSoft Open API Shadow Read-Only HR Sync Flow (Sprint 91)

```mermaid
flowchart TD
    TRIG["Manual Sync / Schedule 08:00 & 16:00 ICT\n(Kill Switch: enabled & schedule_enabled)"] --> FETCH["HumanSoftConnector (employee:read:basic)\nGET get-employee-list แยก sys_del_flag=N และ Y\n(company_id แปลง Base64, page_size=100, 429 Retry-After)"]
    FETCH --> COMPLETE{"ครบ _TOTAL_RECORDS\nและไม่มีหน้าซ้ำ/Error?"}
    COMPLETE -->|"ไม่ครบ / Error / 429"| ABORT["Fail-Closed Abort\nบันทึก hr_api_sync_runs (ABORTED_INCOMPLETE/FAILED)\nไม่แก้ไข Snapshot หรือบัญชีใดๆ + แจ้งเตือน Admin"]
    COMPLETE -->|"ครบถ้วน"| MATCH["แยกเก็บลง hr_employee_snapshots\nStrict 3-Key Match:\ncompany_id + hr_external_id + employee_code\n(ไม่เทียบชื่ออย่างเดียว)"]
    MATCH --> CONFLICT{"อยู่ทั้ง N และ Y?"}
    CONFLICT -->|"ใช่"| REHIRE["REHIRE_CONFLICT\n(ห้าม Disable อัตโนมัติ)"]
    CONFLICT -->|"ไม่ใช่"| BRANCH{"sys_del_flag?"}
    BRANCH -->|"Y (ลาออก)"| EXC{"บัญชีได้รับยกเว้น\n(Protected/Exception)?"}
    EXC -->|"ใช่"| EXEMPT["EXCEPTION_EXEMPT"]
    EXC -->|"ไม่ใช่ & บัญชี IT ยัง Active"| INFO["GET get-employee-info\n(employee_code Raw, Cache 24h)\nยืนยัน signout_dt (ไม่ใช้ employee_status)"]
    INFO --> PEND["PENDING_DISABLE\n(แจ้งเตือน Telegram/Web Push/Digest — ไม่ปิด AD/Spoke เอง)"]
    BRANCH -->|"N (Active) & ยังไม่ผูก"| NEWHIRE["NEW_HIRE\n(แจ้งเตือนเท่านั้น — ไม่สร้างบัญชี AD/Spoke อัตโนมัติ)"]
    PEND --> IT_ACTION["IT ตรวจสอบที่ /offboarding?tab=hr:\nconfirm-link / enforce-disable / dismiss"]
    NEWHIRE --> IT_ACTION
```
