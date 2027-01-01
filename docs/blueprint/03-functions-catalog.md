# 03. สารบัญโมดูลและฟังก์ชันสำคัญ (Functions & Modules Catalog)

เอกสารนี้สรุปหน้าที่ Input/Output และไฟล์อ้างอิงของ Router, Service และ Connector หลักใน Backend (`backend/app/`) และ Frontend (`frontend/src/`)

---

## 1. Backend API Routers (`backend/app/api/v1/`)

| Router Module | Prefix | ฟังก์ชัน / Endpoint หลัก | สิทธิ์ขั้นต่ำ | หน้าที่หลัก |
| :--- | :--- | :--- | :--- | :--- |
| `auth.py` | `/auth` | `GET /login-challenge`, `POST /login`, `POST /logout`, `GET /me`, `PUT /profile`, `PUT /portal-preferences`, `GET /admins`, `PATCH /admins/{u}/role` | Public (Login) / Authenticated / Admin | ยืนยันตัวตน (DB + `authenticate_via_ad_gateway_cluster` Smart Failover พร้อม Audit Log `ACTIVE_DIRECTORY_FAILOVER`), ออก HMAC Challenge, เพิกถอนเซสชัน, จัดการโปรไฟล์และ Role |
| `webauthn.py` | `/auth/webauthn` | `POST /register/options`, `POST /register/verify`, `GET /credentials`, `PATCH /credentials/{id}`, `DELETE /credentials/{id}`, `POST /login/options`, `POST /login/verify` | Authenticated (BOLA for CRUD) / Public + Rate Limit (Login) | ลงทะเบียน/จัดการ/ล็อกอินด้วย **Face ID / Touch ID / Passkey (WebAuthn ES256 & RS256)** แบบ Zero-Dependency |
| `oauth.py` | `/oauth` | `GET/POST /authorize`, `POST /authorize/passkey`, `POST /authorize/seamless` (`prompt`/`max_age`/`reason`), `POST /token`, `GET /userinfo`, `GET /portal/apps`, `POST /portal/launch` (แนบ `?launch=portal`), `POST /portal/exchange`, `GET/POST /logout` (`full_logout`/`return_to_portal`/`reason` + Redirect URI Allowlist), `GET /portal/rdp/{file}` | Authenticated (`get_current_user` สำหรับ Portal/RDP) / OIDC Client + Rate Limit | ดำเนินการ OIDC PKCE Flow (รองรับ Passkey/Face ID), บังคับ Re-Auth เมื่อ Idle Timeout, Portal App Launcher, Entry-Origin-Aware Logout, Dynamic `.rdp` |
| `well_known.py` | `/.well-known` | `GET /.well-known/jwks.json`, `GET /.well-known/openid-configuration` | Public | เผยแพร่ RS256 Public JWKS และ OIDC Metadata |
| `directory.py` | `/directory` | `GET /users`, `GET /users/{id}`, `POST /users`, `POST /users/{id}/assign-app`, `POST /users/{id}/local-account`, `PATCH /accounts/{id}/status`, `PATCH /accounts/{id}/lock`, `POST /users/{id}/link-to/{t}`, `POST /sync-ad` | Read: Admin/Auditor (`get_current_admin`) / Write: `require_ops_write` | ทะเบียนตัวตนรวมศูนย์, สร้าง AD/Local Mapping, ล็อคสิทธิ์, รวมตัวตน, จัดการข้อยกเว้น |
| `applications.py` | `/applications` | `GET/POST /`, `PATCH/DELETE /{id}`, `GET /{id}/credentials`, `POST /{id}/ping`, `GET /{id}/inventory`, `POST /{id}/sync`, `POST /sync-all`, `GET/PUT /sync-schedule`, `GET/PUT/POST /ad-cluster/*`, `GET /spec/download` | Read & Spec: `get_current_admin` / Ops: `require_ops_write` / Config & Creds: `require_admin_write` | ทะเบียน Spoke Apps, หมุนเวียน/ดู Keys (Audit Logged), ทดสอบ Ping/Sync, ดาวน์โหลดสเปกกลาง `v2.19.0` |
| `offboarding.py` | `/offboarding` | `POST /preview`, `POST /execute` | Preview: `get_current_admin` / Execute: `require_ops_write` | ตรวจสอบผลกระทบก่อนปิดสิทธิ์ และสั่งระงับสิทธิ์ 1-Click ข้ามระบบ |
| `hr_offboarding.py` | `/hr-offboarding` | `POST /upload-preview`, `POST /batches/{id}/commit`, `POST /records/{id}/link`, `POST /master-seed`, `GET /watch-list`, `POST /identities/{id}/enforce`, `POST /identities/{id}/clear-block`, `GET/PUT /config` | Admin (`get_current_admin` / Write Roles) | HR Watchtower นำเข้าไฟล์ลาออก Humansoft, Auto-Block SSO + Force Spoke, Master Seed, Watchlist |
| `dashboard.py` | `/dashboard` | `GET /summary` (`kpi`, `discrepancies`, `recent_activities`, `framework_compliance`), `GET /health-monitor*`, `GET /daily-digest*`, `PUT /health-monitor*`, `PUT /daily-digest`, `POST /*/test-*`, `POST /*/check-*` | Read: `get_current_admin` / Write & Alert Tests: `require_admin_write` + Rate Limit | KPI Dashboard, สรุป Compliance เวอร์ชัน Spoke Framework, ตั้งค่า Monitor AD/SAP, Daily Email Digest, ทดสอบแจ้งเตือน |
| `audit_logs.py` | `/audit-logs` | `GET /`, `GET /export-csv` | Admin (`get_current_admin`) | ค้นหา กรอง และ Export รายงาน Audit Trail (ISO 27001) |
| `agent.py` | `/agent` | `POST /heartbeat` | Spoke API Key (`X-Spoke-API-Key`) | รับ Inventory & Status จาก Mode C Agent และจ่ายคำสั่ง Pending Queue + `assigned_accounts` |
| `ai.py` | `/ai` | `GET /settings`, `PUT /settings`, `POST /test`, `POST /chat` | Read/Chat: `get_current_admin` (+ Chat Rate Limit) / Config & Test: `require_admin_write` | AI Security Copilot พร้อม Privacy Sanitizer, SSRF Guard และ MCP Tool Execution |
| `web_push.py` | `/notifications` | `GET /vapid-public-key`, `POST/GET/DELETE /subscriptions*`, `POST /test-self`, `GET /inbox`, `POST /inbox/*/read*`, `GET /config`, `PUT /config`, `POST /broadcast` | User: `get_current_user` (BOLA + Push Allowlist + Rate Limit) / Config & Broadcast: `require_admin_write` | จัดการ PWA Push Subscription, Notification Inbox และการ Broadcast |
| `blueprint.py` | `/system/blueprint` | `GET /`, `GET /export`, `GET /starter-kit`, `GET /starter-kit/download` | Admin / Auditor (`SUPER_ADMIN`, `ADMIN`, `AUDITOR`) | อ่านและส่งออกพิมพ์เขียวระบบ พร้อมแจก Dev Starter Kit (.zip) และบันทึก Audit Log |

---

## 2. Core Services & Security Engines (`backend/app/services/`, `backend/app/core/`)

| Module | ฟังก์ชันหลัก | อินพุต / เอฟเฟกต์สำคัญ | หมายเหตุทางธุรกิจ |
| :--- | :--- | :--- | :--- |
| `core/bot_defense.py` | `SlidingWindowRateLimiter` (`auth_rate_limiter`, `oauth_rate_limiter`, `ai_chat_rate_limiter`, `notification_rate_limiter`), `create_login_challenge`, `verify_login_challenge`, `verify_submission_timing`, `extract_client_ip` | ตรวจสอบ Rate Limit (Login, OAuth, AI Chat, Notifications), HMAC Challenge delta (>= 350ms, <= 24h) และ Client IP จริง | ป้องกัน Brute-Force, API Abuse (API4/API6) และปัญหา Clock Skew |
| `core/url_security.py` | `validate_web_push_endpoint`, `validate_outbound_service_url` | ตรวจสอบ Domain Allowlist สำหรับ Web Push และบล็อก Cloud Metadata / Link-Local (`169.254.0.0/16`) สำหรับ URL ภายนอก | ป้องกัน SSRF (OWASP API7:2023) โดยยังรองรับ Spoke ภายใน LAN/VPN |
| `api/deps.py` | `get_current_user`, `get_current_admin`, `require_roles`, `require_super_admin`, `require_admin_write`, `require_ops_write` | ตรวจ JWT + Revocation + 30-Min Idle Timeout (ไม่มี Dev Fallback) และแยกสิทธิ์ตาม Role | ป้องกัน Broken Auth (API2) และ BFLA (API5) |
| `core/security.py` | `verify_password`, `hash_password`, `create_access_token` (`iat`/`auth_ts_ms`), `decode_access_token`, `validate_password_complexity`, `check_password_expiry`, `CIAM_SESSION_IDLE_TIMEOUT_MINUTES` | บังคับรหัสผ่าน 8-16 ตัวอักษรครบ 4 ประเภท, อายุรหัส Local 90 วัน, และประทับเวลาออก Token | ตามมาตรฐาน ISO 27001 / NIST SP 800-63B |
| `core/oidc_keys.py` | RSA Keypair Loader / JWKS Builder | อ่าน/สร้างคีย์ RS256 ใน `KEYS_DIR` | ใช้เซ็นและตรวจ Verify Token ข้ามระบบ |
| `services/oidc_service.py` | `validate_client_and_redirect_uri`, `verify_employee_credentials`, `create_authorization_code`, `exchange_code_for_tokens` | รองรับ PKCE S256, `ciam_origin_ip` claim, Single-use Auth Code (60s TTL), และ AD Cluster Smart Failover ผ่าน `authenticate_via_ad_gateway_cluster` (Dev simulation เฉพาะ Non-Production และไม่ถูก AD ปฏิเสธรหัส) | ตรวจสอบความถูกต้องของ OAuth2 Client และ Redirect URI |
| `services/provisioning.py` | `provision_user_across_spokes`, `retry_pending_provisions` | สร้าง `MasterIdentity` (One-Way AD ไม่สร้างขึ้น AD ตรง) และส่งคำสั่งสร้างบัญชีไป Spoke | แยกบัญชี Local Account พร้อมรหัสเริ่มต้นและ `must_change_password` |
| `services/deprovisioning.py` | `execute_one_click_offboard`, `execute_user_activation` | ปิด/เปิดสิทธิ์ใน AD + Spoke, ปิด `AdminUser.is_active`, เพิกถอน Push Subscription และ **Passkeys (`revoke_user_passkeys`)**, ออกรหัส `CERT-*` | คืนผลการดำเนินการรายแอปและบันทึก Audit Trail |
| `services/webauthn_service.py` | `create_registration_options`, `verify_and_store_registration`, `create_authentication_options`, `verify_authentication_assertion`, `revoke_user_passkeys` | ถอดรหัส RFC 8949 CBOR + COSE (`ES256`/`RS256`), ตรวจ Origin Allowlist, `rpIdHash`, UP/UV flags, single-use challenge, clone detection (`0->0` iCloud allowed), และ Zero-Trust AD/HR Guard | Zero extra dependencies (ใช้ `cryptography` ที่มีอยู่แล้ว) |
| `services/hr_offboarding_service.py` | `parse_hr_upload`, `match_hr_row`, `create_hr_resignation_preview`, `commit_hr_resignation_batch`, `enforce_hr_resignation_for_identity`, `process_due_hr_resignations`, `import_hr_master_seed` | อ่าน Excel/CSV แบบไม่สนลำดับคอลัมน์, จับคู่ 4 ระดับ, Block SSO + Force Spoke + Circuit Breaker + แจ้ง Telegram/Web Push | ปิดช่องโหว่พนักงานลาออกใน HRM แล้วแต่ AD ยังเปิด |
| `services/reconciliation.py` | `reconcile_application_inventory`, `find_account_discrepancies`, `cleanup_orphan_identities` | จับคู่ AD/Spoke ด้วย Persistent Mapping + Phonetic Aliases, เคารพ `is_status_locked`, ตัดบัญชีผี | แยก Direct Infra ออกจากการค้าง `PENDING_PROVISION` |
| `services/scheduler.py` | `sync_single_application`, `execute_sync_all`, `recalculate_all_mapping_discrepancies`, `AdMassDisableBlockedError`, `push_pending_provisions_to_spoke`, `run_scheduler_worker` | Unified Sync Pipeline (04:00 & Manual Parity, AD → M365 → Spokes), AD Mass-Disable Circuit Breaker (>=30%), และ Loop Monitor 1 นาที | ป้องกันการเขียนทับ AD ผิดพลาดยกบริษัทและกู้คืน `AdminUser` อัตโนมัติ |
| `services/telegram_service.py` | `check_full_system_health`, `send_health_report`, `check_and_notify_ad_status`, `check_and_notify_sap_status` | ตรวจสอบสุขภาพ **ทุกโหนด** ใน AD Gateway Cluster พร้อมกัน (`probe_ad_gateway_cluster`) + SAP B1 แบบ Concurrent, State Machine แยกรายโหนด (`AD1`, `AD2`, ...), ส่งรายงาน 4 ชม. และ Alert ล่ม/กู้คืนพร้อมสถานะ Failover | ส่งเฉพาะ Admin ที่ยัง Active และมี `telegram_id` |
| `services/daily_digest_service.py` | `is_email_account_disabled`, `is_deliverable_email_domain`, `collect_daily_digest_metrics`, `render_daily_digest_html`, `send_daily_digest_email` | คัดกรองบัญชีที่ปิดใช้งาน/โดเมนท้องถิ่น, รวมตัวเลข KPI บัญชีผี, สถานะรายโหนด AD Gateway Cluster (`AD1`, `AD2`, ...), ความเคลื่อนไหว 24 ชม. และสถานะ/เวอร์ชัน Spoke Framework จริงของแต่ละระบบลูก (`LATEST`/`OUTDATED`/`UNKNOWN`/`DIRECT_INFRA`) เทียบ `CURRENT_SPOKE_FRAMEWORK_VERSION` ทั้งใน HTML และ Plain-Text Fallback | ป้องกันเมลตีกลับและแจ้งเตือนความพร้อมของระบบลูกและ VPN Cluster ทุกเช้า |
| `services/web_push_service.py` | `generate_vapid_keypair`, `build_vapid_headers`, `encrypt_web_push_payload`, `dispatch_admin_web_push`, `dispatch_user_web_push`, `dispatch_broadcast_web_push`, `revoke_user_push_subscriptions` | เข้ารหัส RFC 8291 (`aes128gcm`) + เซ็น VAPID ES256 (`Urgency: high`, Non-collapsing `tag`, `unread_count` สำหรับ App Badge) + Auto-prune HTTP 404/410 | Zero extra dependencies (ใช้ `cryptography` + `httpx`), รองรับ Wake-up มือถือ Android/iOS |
| `services/network_service.py` | `get_client_ip`, `is_ip_in_network`, `is_client_authorized_for_app_network` | ตรวจ Client IP กับ Corporate VPN CIDRs | ใช้ควบคุมการเข้าถึงแอป `VPN_ONLY` |

---

## 3. Modular Spoke Connectors (`backend/app/connectors/`)

- `factory.py`: `get_connector(app)` เลือกตัวเชื่อมต่อตาม `connector_type` (`REST_API`, `SAP_B1`, `AD_PROXY`, `M365`, `PFSENSE`, `SSO_ONLY`, `RPA_WORKER`)
- `rest_api.py`: `RestApiConnector` — ยิง M2M Group C พร้อม Header `X-CIAM-Origin-IP`, ตรวจจับ `spoke_sso_status` และ `spoke_framework_version`
- `ad_proxy.py`: `AdProxyConnector`, `build_ad_proxy_connector`, `probe_ad_gateway_cluster`, `authenticate_via_ad_gateway_cluster` — เชื่อมต่อ AD Sync Agent Multi-VPN Cluster พร้อม Smart Failover ทั้ง Login, Health, Sync, Provision และ Status PATCH (แก้บั๊ก `set_account_status` NameError, `provision_account` single-URL และ Fast Failover บน ConnectError)
- `sap_b1.py`: `SapB1Connector` — เชื่อมต่อ SAP B1 Service Layer (`/b1s/v2/Users` และ Fallback `/EmployeesInfo`)
- `m365_graph.py`: `M365GraphConnector` — Microsoft Graph API (`SAFE_READ_ONLY` inventory sync)
- `pfsense.py`: `PfSenseConnector` — ดึงรายการบัญชีและสั่งปิด/เปิดสิทธิ์ VPN ผ่าน AD Proxy Cluster ไปยัง pfSense HO/FAC (รองรับ `fallback_base_urls` Failover อัตโนมัติ)
- `sso_only.py`: `SsoOnlyConnector` — สำหรับระบบ Mode B ที่ไม่มี Inbound API


---

## 4. Security Framework `v2.20.0` Modules (`audit_events.py`, `siem_forwarder.py`, `audit_logs.py`)

- `backend/app/core/audit_events.py`: แค็ตตาล็อกรหัสเหตุการณ์มาตรฐานอิง Microsoft Windows Security Event IDs (`4624`, `4625`, `4634`, `4647`, `4648`, `4719`, `4720`–`4740`) + ช่วง `5101`–`5603` พร้อม `resolve_event_metadata`, `get_event_definition`, `list_event_catalog`, และ `scrub_sensitive_data` (Redacts `password`, `token`, `secret`, `api_key`, `authorization`, `cookie`)
- `backend/app/services/siem_forwarder.py`: ระบบส่งต่อ Log ไปยัง External SIEM แบบ Non-blocking Bounded Queue (`2000` items) รองรับ `SYSLOG_UDP`, `SYSLOG_TCP`, `SYSLOG_TLS`, `HTTP_WEBHOOK` ในรูปแบบ `CEF`, `RFC5424_JSON`, `JSON` (ECS 8.11), `SPLUNK_HEC` พร้อม SSRF Guard และ Telemetry
- `backend/app/api/v1/audit_logs.py`:
  - `GET /api/v1/audit-logs/meta` (`get_current_admin`): คืนแค็ตตาล็อก Event ID, หมวดหมู่, ระดับความรุนแรง และแหล่งที่มา (`CIAM` + Spokes)
  - `GET /api/v1/audit-logs` (`get_current_admin`): รองรับ Filter `source_app` (รวม `SPOKES_ONLY`), `event_id`, `category`, `severity` (รองรับ comma-separated เช่น `HIGH,CRITICAL`), `status` (รองรับ comma-separated เช่น `FAILED,ERROR,PARTIAL_FAILED`), `date_from`/`date_to` (รองรับทั้ง **`DD/MM/YYYY`** และ `YYYY-MM-DD`), `search`, และ **`include_related=true`** (`related_window_minutes`, `related_limit`) เพื่อแนบเหตุการณ์ที่เกี่ยวเนื่องพร้อม `summary`
  - `GET /api/v1/audit-logs/{log_id}/related` (`get_current_admin`): ค้นหาเหตุการณ์ที่เกี่ยวเนื่องก่อน/หลังรายการอ้างอิง (เชื่อมโยงด้วย IP จริง, Actor/Target ที่ไม่ซ้ำกับ System Account, หรือระบบเดียวกันสำหรับเหตุการณ์โครงสร้างพื้นฐาน) พร้อม `correlation_criteria`, `relation_reasons` และ `time_delta_seconds`
  - `GET /api/v1/audit-logs/export?format=csv|json|cef` (`get_current_admin`): ส่งออก Log ตามเงื่อนไข
  - `GET/PUT /api/v1/audit-logs/siem-config` และ `POST /api/v1/audit-logs/siem-config/test` (`require_system_admin`): จัดการและทดสอบการส่งต่อ External SIEM (ซ่อน `auth_token` เสมอ)
  - `POST /api/v1/logs/ingest` (Spoke M2M API Key): รับ Log รวมศูนย์จาก Spoke Apps (สูงสุด `100` รายการ/คำขอ, Rate Limit `120/min`, Idempotency ด้วย `external_event_id`)
- `backend/app/api/v1/agent.py`: เพิ่มฟิลด์ `logs[]` (optional) ใน `POST /api/v1/agent/heartbeat` สำหรับ Mode C
- `frontend/src/components/ui/DateInputDMY.tsx`: ช่องกรอกวันที่มาตรฐาน **`dd/mm/yyyy`** พร้อมปุ่มปฏิทินแบบ Native และปุ่มล้างวันที่ (แสดง `dd/mm/yyyy` คงที่ทุก OS/Browser locale)
- `frontend/src/app/audit-logs/page.tsx`: Expandable Audit Log Explorer พร้อม **Clickable KPI Cards** (`รายการที่ตรงเงื่อนไข`, `ความเสี่ยงสูง / วิกฤต`, `สถานะล้มเหลว`, `Log จากระบบลูก`), **Inline Related Events Timeline** และ Deep-Dive Correlation ใน Drawer (`±15 นาที` / `±30 นาที` / `±2 ชม.` / `±24 ชม.` + Quick Pivot `ค้นหา IP นี้` / `ค้นหาผู้ใช้นี้`), `DateInputDMY`, Quick Event ID Pills, Copy JSON/CEF, Fullscreen Modal และ Pagination
- `frontend/src/components/settings/SiemForwardingCard.tsx`: การ์ดตั้งค่าและทดสอบ External SIEM Forwarding ใน `/settings`
- `backend/app/services/telegram_service.py`: รองรับ Group/Supergroup auto-migration (`migrate_to_chat_id` retry + persist `-100...`), Forum Topic (`<chat_id>:<thread_id>` / `<chat_id>/<thread_id>`), หลาย Chat ID คั่นด้วยจุลภาค, สถานะ `PARTIAL_FAILED`, บันทึก `details.deliveries[]`/`errors[]` รายช่องทางใน `IamAuditLog`, และฟังก์ชัน `discover_telegram_chats` (`POST /api/v1/dashboard/health-monitor/discover-chats`, `require_system_admin`) สำหรับค้นหา Group Chat ID จาก Bot Token จริง
- `frontend/src/app/audit-logs/page.tsx`: รองรับ Responsive เต็มรูปแบบ (Card view แบบ Expandable บนมือถือ/แท็บเล็ต, Table `table-fixed` กระชับบน Desktop, `min-w-0 overflow-x-hidden` บน `AppShell.tsx`, แสดงผลจัดส่ง Telegram รายช่องทาง และ Wrap บรรทัด `SIEM CEF`)
- `backend/app/services/threat_detection_service.py`: วิเคราะห์ Log ผิดปกติข้าม CIAM + Spokes แบบ Non-blocking Queue (`BRUTE_FORCE_IP`, `PASSWORD_SPRAY_IP`, `BRUTE_FORCE_THEN_SUCCESS`, `CRITICAL_BREAK_GLASS`/`5203`/`5303`/`5403`/`4740`, `RESIGNED_ACCOUNT_PROBING`, `SENSITIVE_CREDENTIAL_VIEW`/`4728`/`4719`/`OFF_HOURS_ADMIN_LOGIN`), บันทึก `Event ID 5505`, แจ้งเตือน Telegram Group + Web Push พร้อม Cooldown Dedupe, และสรุปรายงาน 24 ชม. เข้า `daily_digest_service.py` (ยกระดับ Risk Level อัตโนมัติ)
- `frontend/src/components/settings/ThreatDetectionCard.tsx`: การ์ดตั้งค่า Threshold/Rule/Routing และทดสอบส่ง Threat Alert ใน `/settings` (Admin-only)
- `backend/app/services/daily_digest_service.py`: อัปเดต Allowlist `created_action_types` (`ASSIGN_SPOKE_ACCESS`, `CREATE_USER`) และ `governance_action_types` (`CREATE_APP`, `DELETE_APP`, `USER_ROLE_UPDATED`, `LINK_APP_ACCOUNT`, `MERGE_IDENTITY`, `ADMIN_LOCK_STATUS`, `ADMIN_UNLOCK_STATUS`) เพื่อให้การเพิ่ม Spoke ใหม่และการสร้าง/มอบสิทธิ์บัญชีจาก CIAM ปรากฏในสรุป 24 ชม. ครบถ้วน

---

## 5. HumanSoft Open API Shadow Read-Only HR Sync Modules (Sprint 91)

- `backend/app/connectors/humansoft.py`: `HumanSoftConnector` รองรับ `get-employee-list` (Base64 `company_id`, `sort_by=employee_code`, `sort_order=ASC`), `fetch_all_employees` (Fail-Closed `_TOTAL_RECORDS` + duplicate-page progression guard), `get-employee-info` (Raw `employee_code`, ไม่ใช้ `employee_status`), `test_connection` (ค้นหา Raw Company ID), Domain Allowlist (`PROD`/`UAT`, `follow_redirects=False`), และ HTTP `429` + `Retry-After`
- `backend/app/services/humansoft_sync_service.py`: จัดการ Config + เข้ารหัส Subscription Key ด้วย Fernet (`humansoft_api_config`), `run_humansoft_sync` (`SHADOW_NOTIFY_ONLY`, Strict 3-key matching, Re-hire conflict, `EXCEPTION_EXEMPT`, 24h `get-employee-info` cache, deduped Telegram & Web Push), IT actions (`confirm_humansoft_snapshot_link`, `enforce_humansoft_pending_disable`, `dismiss_humansoft_snapshot`, `refresh_humansoft_snapshot_info`), และ `get_humansoft_digest_summary`
- `backend/app/api/v1/hr_offboarding.py`: เพิ่มกลุ่ม Endpoint `/api/v1/hr-offboarding/humansoft/*` (`config` GET/PUT & `test-connection` ล็อก `require_system_admin`; `sync-now` & snapshot actions ล็อก `require_ops_write`; `overview` & `snapshots` ล็อก `get_current_admin`)
- `backend/app/services/scheduler.py`: เพิ่ม Block #8 สำหรับรอบซิงก์ `08:00` / `16:00` ICT (ทำงานเฉพาะเมื่อเปิดทั้ง `enabled` และ `schedule_enabled`)
- `backend/app/services/daily_digest_service.py`: แสดงส่วนสรุป HumanSoft Shadow Sync ใน HTML และ Plain-Text Fallback เฉพาะเมื่อเปิดใช้งานและ `include_in_daily_digest=True`
- `frontend/src/components/settings/HumanSoftSyncCard.tsx`: การ์ดตั้งค่า Admin-Only ใน `/settings#humansoft-sync` พร้อม Kill Switch, Schedule Toggle, Masked Encrypted API Key, Company ID Discovery และปุ่มซิงก์ทันที
- `frontend/src/components/offboarding/HrResignationPanel.tsx`: เพิ่ม Status Strip, แท็บย่อย `api_pending` (รอตรวจปิดสิทธิ์ / Re-hire / รอยืนยันผูก), แท็บย่อย `api_new_hires` (พนักงานใหม่ แจ้งเตือนเท่านั้น), และตารางประวัติ `hr_api_sync_runs` ในแท็บ `history`

---

## 6. Read-Only File Share Access Governance Modules (`\\wa-files` — Sprint 92)

- `backend/app/models/file_share.py`: โมเดล SQLAlchemy 4 ตาราง (`FileShareSyncRun`, `FileShareFolder`, `FileSharePermission`, `FileShareChangeLog`)
- `backend/app/schemas/file_share.py`: Pydantic Schemas สำหรับการรับ Snapshot, Query Tree/Permissions/Changes, Config/Key Rotation และ Sync Runs
- `backend/app/services/file_share_service.py`:
  - `get_file_share_config`, `save_file_share_config`, `rotate_file_share_api_key`, `verify_file_share_api_key` (Fernet + `hmac.compare_digest` + `SystemSetting: file_share_agent_config`)
  - `ingest_file_share_snapshot`: 5-tier access normalization (`DENY` > `FULL_ACCESS` > `MODIFY` > `READ_ONLY` > `LIST_ONLY`), SMB Share permission intersection cap, merge Direct ACE + AD Group (`DIRECT`/`GROUP`/`BOTH`), match `MasterIdentity` & risk flags (`RESIGNED_HR`, `AD_DISABLED`, `ORPHAN_SID`, `DIRECT_USER_ACE`, `EVERYONE_WRITE`, `NON_ADMIN_FULL_ACCESS`, `CROSS_DEPARTMENT`), Fail-Closed empty wipe guard (`FileShareEmptySyncBlockedError`), Baseline vs Diff (`GRANTED`, `REVOKED`, `LEVEL_CHANGED`, `FOLDER_ADDED`, `FOLDER_REMOVED`)
  - `get_file_share_summary`, `get_file_share_folder_tree`, `query_file_share_permissions`, `get_user_file_share_access`, `query_file_share_changes`, `list_file_share_runs`, `get_file_share_digest_summary`
  - `build_file_share_export_xlsx` (2 ชีต `User Permissions` + `Recent Changes` ด้วย `openpyxl`), `build_file_share_export_csv` (UTF-8 BOM)
  - `render_powershell_agent_script`: สร้างสคริปต์ Read-Only PowerShell (`Invoke-CiamFileShareSync.ps1`) โดยไม่ฝัง API Key จริง
- `backend/app/api/v1/file_shares.py`: Router `/api/v1/file-shares` (Agent sync, Read/Export สำหรับ Console Roles, Config/Rotate Key/Script Download เฉพาะ `require_system_admin`)
- `backend/app/core/audit_events.py`: เพิ่ม Event ID `4670` (`FILE_SHARE_PERMISSION_CHANGED`) และ `5304` (`FILE_SHARE_SYNC`) พร้อม mapping สำหรับ grant/revoke/change/config/export
- `backend/app/services/daily_digest_service.py`: ผนวกส่วนสรุป `file_share_sync` (การเพิ่ม/เปลี่ยนระดับ/ถอดถอนสิทธิ์ในรอบ 24 ชม.) ทั้งใน HTML และ Plain-Text Fallback
- `backend/app/api/v1/offboarding.py` & `backend/app/schemas/offboarding.py`: แนบ `file_share_folders` แบบ Read-Only ใน `OffboardPreviewResponse`
- `scripts/file-share-agent/Invoke-CiamFileShareSync.ps1`: สคริปต์ PowerShell Agent แบบ Read-Only 100% สำหรับตั้ง Task Scheduler รายวันบนเครื่อง `wa-files`
- `frontend/src/app/file-shares/page.tsx`: หน้าจัดการหลัก 4 แท็บ (`โครงสร้างโฟลเดอร์ 2 Level`, `รายชื่อผู้ใช้ทั้งหมด Per-User`, `การเปลี่ยนแปลง & ถอดถอนสิทธิ์`, `ตั้งค่า Agent & สคริปต์ Admin-Only`) พร้อมปุ่มดาวน์โหลด Excel/CSV รายโฟลเดอร์หลักและรายบุคคล
- `frontend/src/app/directory/page.tsx`: เพิ่มส่วนแสดงสิทธิ์ File Share (`\\wa-files`) แบบ Read-Only และปุ่มดาวน์โหลด Excel รายคนภายใน User Detail Modal

---

## 7. Daily Account & File Share Change Report Modules (Sprint 93)

- `backend/app/services/account_change_report_service.py`: Single Source of Truth สำหรับ action sets (`CREATED_ACTION_TYPES`, `DISABLED_ACTION_TYPES`, `ENABLED_ACTION_TYPES`, `GOVERNANCE_ACTION_TYPES` — reuse โดย `daily_digest_service.py`), `resolve_report_window` (เวลาไทย `UTC+7`: `since_yesterday`, `last_24h`, `today`, `yesterday_only`, `last_7d`), `build_account_change_report` (รวม `IamAuditLog` + `FileShareChangeLog` แบบไม่รวมสถานะ On/Off ของ Spoke Server), `build_account_changes_export_xlsx` (2 ชีต `Summary by Account` + `All Change Events`), และ `build_account_changes_export_csv` (UTF-8 BOM)
- `backend/app/api/v1/dashboard.py`: เพิ่ม `GET /api/v1/dashboard/account-changes` และ `GET /api/v1/dashboard/account-changes/export` (บันทึก Audit Event ID `5602` `ACCOUNT_CHANGE_REPORT_EXPORT`)
- `frontend/src/components/dashboard/DailyChangesWidget.tsx`: การ์ดสรุปแบบ Compact บนหน้า Dashboard (`/`) พร้อมปุ่มสลับช่วงเวลาด่วน, 5 KPI Cards คลิกกรองได้, แถบ Action Required, รายการ 5 บัญชีล่าสุด และปุ่มคัดลอกสรุปแชท / เปิดรายงานเต็ม
- `frontend/src/app/daily-report/page.tsx`: หน้ารายงานฉบับเต็ม (`/daily-report` ใต้เมนู `ภาพรวม` ใน Sidebar) พร้อม 5 Range Pills, 5 Clickable KPI Cards, Per-System Impact Pills, มุมมองรวมรายบุคคล (Default) / ไทม์ไลน์ตามวัน (`วันนี้`/`เมื่อวาน`), แสดงป้าย `โครงสร้างโฟลเดอร์ File Share` แทน `SYSTEM`, คัดลอกสรุปแชท และ Export Excel/CSV
- **Sprint 93.1 False-Positive Elimination & Sync Reliability:**
  - `scheduler.py`: เพิ่ม `_is_within_schedule_window(now_bkk, target_hm, grace_minutes=15)` กันข้ามรอบ `04:00` / `07:00` / HumanSoft เมื่อ probe ช้า และเพิ่ม Retry 1 ครั้งใน `execute_sync_all()`
  - `connectors/sap_b1.py`: เพิ่ม `_resolve_odata_next_link()` แก้บั๊กต่อ prefix `/b1s/v2` ซ้ำ และแจ้ง Error เมื่อหน้า pagination คืน HTTP non-200
  - `services/file_share_service.py`: ประมวลผล L1 ก่อน L2, ไม่ยิง `GRANTED`/`REVOKED` ปลอมเมื่อสร้าง/ลบ L2 ที่ Inherit จาก L1, นับ `stale_risk_count` เฉพาะรายการที่แก้ไขได้จริง (L1 + L2 custom ACL), เพิ่ม `filter_inherited_folder_burst_changes()` กรอง Noise ย้อนหลัง และเพิ่ม alias `AC`/`HO`/`System` ใน `_folder_matches_department()`

---

## 8. Automated Encrypted Database Backup & On-Premise Pull Modules (Sprint 94)

- `backend/app/models/backup.py` & `backend/app/schemas/backup.py`: โมเดล `BackupRun` (`backup_runs`) และ Pydantic schemas
- `backend/app/services/backup_service.py`: Config/Key/Passphrase (เข้ารหัส Fernet), `encrypt_backup_bytes`/`decrypt_backup_bytes` (AES-256-GCM + PBKDF2-HMAC-SHA256 `CIAMBK01`), `create_backup` (`pg_dump` พร้อม fallback `logical_snapshot` และ `sqlite_backup`, รวม OIDC `*.pem`, atomic write, SHA-256, retention pruning), `notify_backup_result` (Telegram + Web Push), `render_windows_pull_script`, `render_linux_pull_script`, และ `render_decrypt_script` (ไม่ฝัง Secret จริง)
- `backend/app/api/v1/backups.py`: Router `/api/v1/backups` (Admin-only management/download/delete/scripts + M2M Pull API ด้วย `X-Backup-API-Key` พร้อม Rate Limit `30/min` และ Audit Logs `5305`/`5602`/`4719`)
- `backend/app/services/scheduler.py`: Block #9 รัน Auto Backup รายวันตาม `schedule_time` (ค่าเริ่มต้น `02:30` ICT, 15-min catch-up window)
- `scripts/backup-agent/`: สคริปต์อ้างอิงไร้ Secret (`Invoke-CiamBackupPull.ps1`, `pull-ciam-backup.sh`, `decrypt_ciam_backup.py`)
- `frontend/src/components/settings/DatabaseBackupCard.tsx`: การ์ดตั้งค่า Backup, Backup Now, หมุนเวียน Pull API Key / Passphrase, ดาวน์โหลดไฟล์/สคริปต์ และตารางประวัติใน `/settings#database-backup`
