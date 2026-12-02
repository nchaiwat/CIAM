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
        BE->>AD: POST /api/v2/login (Failover across cluster)
        AD-->>BE: Authenticated User Profile
    end
    BE-->>FE: JWT Access Token + User Metadata (is_ad_user, role, must_change_password)
    Note over FE: PORTAL_USER -> /portal | Admin -> /portal (พร้อมปุ่ม Admin Console)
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
    CIAM-->>PORTAL: คืน launch_url (/auth/start ของ Spoke)
    PORTAL->>SPOKE: Redirect ไป Spoke /auth/start
    SPOKE->>SPOKE: สร้าง PKCE (code_verifier, code_challenge S256) + state
    SPOKE->>CIAM: Redirect ไป /oauth/authorize?client_id=...&code_challenge=...
    CIAM->>CIAM: ตรวจ Active CIAM Session -> Auto-Approve (< 400ms)
    CIAM-->>SPOKE: Redirect กลับ Spoke Callback พร้อม ?code=...&state=...
    Note over SPOKE: Step 0 Guard: หาก Spoke ปิด SSO/Break-Glass ต้อง Reject HTTP 503
    SPOKE->>CIAM: POST /api/v1/oauth/token (code + code_verifier + client_secret)
    CIAM-->>SPOKE: RS256 id_token + access_token (พร้อม claim ciam_origin_ip)
    SPOKE->>CIAM: GET /api/v1/oauth/userinfo (Bearer access_token)
    CIAM-->>SPOKE: sub, preferred_username, email, department, group
```

---

## 3. Two-Way Directory Sync, Ghost Account & CIAM Authority Lock

```mermaid
flowchart TD
    START["เริ่ม Sync (Scheduled 04:00 / Manual / Mode C Heartbeat)"] --> FETCH["ดึง Inventory จาก AD + Spoke / Infra"]
    FETCH --> PERSIST["ตรวจ Mapping เดิมใน AppAccountMapping\n(Respect Admin Merges + Phonetic Aliases)"]
    PERSIST --> CHECK_LOCK{"is_status_locked == True?"}
    CHECK_LOCK -->|"ใช่"| REJECT_OVR["คงสถานะจาก CIAM ห้าม Spoke ทับ\nบันทึก SPOKE_OVERRIDE_REJECTED"]
    CHECK_LOCK -->|"ไม่ใช่"| TS_CMP["เทียบ status_updated_at vs spoke_status_updated_at\n(Latest Timestamp Wins)"]
    TS_CMP --> INFRA_TYPE{"เป็น Direct Infra หรือไม่?"}
    INFRA_TYPE -->|"ใช่ (AD/M365/SAP/pfSense)"| PRUNE_INFRA["ลบบัญชีที่ไม่อยู่ในต้นทางทันที (ไม่มีสถานะ WAIT)"]
    INFRA_TYPE -->|"ไม่ใช่ (SSO Spoke)"| PENDING_CHECK["หากสร้างจาก CIAM แต่ Spoke ยังไม่มี -> คง PENDING_PROVISION\nและคิว/Push สร้างบัญชีลง Spoke"]
    PRUNE_INFRA --> RECON["Reconciliation: ตรวจ AD Inactive + Spoke Active"]
    PENDING_CHECK --> RECON
    RECON -->|"ไม่ตรง & ไม่มี Approved Exception"| GHOST["ติดสถานะ DISCREPANCY (บัญชีผี)\nอัปเดต KPI + Daily Digest + Web Push"]
    RECON -->|"ตรงกัน / ได้รับอนุมัติข้อยกเว้น"| INSYNC["สถานะ IN_SYNC"]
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

## 5. Hybrid Operations Alerting (AD / SAP / Daily Digest / Web Push)

- **AD & SAP Real-Time Monitor (`scheduler.py` + `telegram_service.py`):** ตรวจสอบ AD Gateway ตาม Interval (ค่าเริ่มต้น 60s) และ SAP B1 Service Layer (ค่าเริ่มต้น 300s) พร้อม Anti-Flapping Retry (2.5s) เมื่อล่มแจ้งทันที (`OFFLINE_IMMEDIATE`) → แจ้งเตือนซ้ำรายชั่วโมง (`OFFLINE_REMINDER`) → แจ้งกู้คืนพร้อม Downtime (`ONLINE_RECOVERED`)
- **Daily Email Digest (`daily_digest_service.py`):** ส่งสรุปรายวันเวลา 07:00 น. กรองผู้ส่ง/ผู้รับที่ Disabled และบล็อกโดเมนที่ส่งออกไม่ได้ (`.local`, `.internal` ฯลฯ)
- **Web Push & Notification Inbox (`web_push_service.py`):** เข้ารหัส Payload มาตรฐาน RFC 8291 (`aes128gcm`) + VAPID ES256 (RFC 8292) ส่งแจ้งเตือนเข้าเบราว์เซอร์/มือถือพร้อมบันทึก Notification Inbox และตัด Subscription ที่ตอบกลับ `404`/`410` อัตโนมัติ
