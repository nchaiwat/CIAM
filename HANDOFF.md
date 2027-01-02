# Central-IAM — Project Handoff & Development Context

> **Date Updated:** 2 มกราคม 2027 (Local Time: 14:23 ICT)  
> **Repository (CIAM):** [https://github.com/nchaiwat/CIAM](https://github.com/nchaiwat/CIAM)  
> **Repository (IRM):** [https://github.com/nchaiwat/IRM](https://github.com/nchaiwat/IRM)  
> **Repository (APEX):** [https://github.com/ITWA-PCL/apex](https://github.com/ITWA-PCL/apex)  
> **Workspace Local:** `D:\Python\Central-IAM` และ `D:\Python\IRM` และ `D:\Python\APEX`  
> **Production VPS (CIAM):** `/var/www/Ciam` (Linux Ubuntu, IP: `157.173.219.153`)  
> **Production VPS (IRM):** `/var/www/Irm` (Hostinger VPS)  
> **Production VPS (APEX):** `/var/www/Apex` (Hostinger VPS)  
> **Test Integrity:** Backend Pytest: **188/188 passed (100%)**, Frontend TypeScript: **0 errors** (`cd frontend; npx tsc --noEmit`), Production Build: **Passed (18/18 routes)**  
> **Git Status:** Production Ready — Sprint 95 (`v2.26.0`: Per-Spoke SSO Portal Color, Icon & Custom Logo Picker with Soft Duplicate Warnings)

---

## 0. ภาพรวมสรุปสำหรับทีมงานและ AI Agent ในการกลับมาพัฒนาต่อ (Executive Resume & Handover Protocol)

### 0.1 สถานะโครงการและความคืบหน้าล่าสุด (Current State & Recent Sprints)
ระบบ **Central IAM** ได้รับการพัฒนา ตรวจสอบ และทดสอบคุณภาพอย่างเข้มข้นจนอยู่ในสถานะ **Production-Ready 100%**:
0am. **Per-Spoke SSO Portal Color, Icon & Custom Logo Picker with Soft Warnings (Sprint 95 / v2.26.0):**
   - **Backend Core, Model & API (`core/portal_branding.py`, `models/application.py`, `schemas/application.py`, `schemas/oauth.py`, `api/v1/applications.py`, `api/v1/oauth.py`, `initial_data.py`):**
     - เพิ่ม 3 คอลัมน์บน `connected_applications` (`portal_color`, `portal_icon`, `portal_logo_url`) พร้อม Safe Auto-Migration และ Idempotent Backfill สี/ไอคอนเริ่มต้นที่ไม่ซ้ำกันสำหรับระบบที่รู้จัก (`irm`, `qms`, `qol`, `sap_b1`, `mtpulse`, `wa_rdt2`, `worksync`, `apex`, `proregis`, `pettycash`, `epcs`, `quad`, `fleetsys`) โดยไม่ทับค่าที่ Admin ตั้งไว้
     - สร้าง Allowlist 18 สี + 30 ไอคอน Lucide และ Strict Logo Validator (รองรับ `http/https` ผ่าน `validate_outbound_service_url` หรือ Base64 PNG/JPEG/WebP/GIF/ICO ไม่เกิน 200 KB; ปฏิเสธ `data:image/svg+xml`, `javascript:`, และ cloud metadata เพื่อป้องกัน XSS/SSRF)
     - ใช้ `model_fields_set` ใน `PATCH /api/v1/applications/{id}` เพื่อให้ส่ง `portal_logo_url: ""` ล้างโลโก้กลับเป็น `NULL` ได้ และไม่บล็อกการเลือกสี/ไอคอนซ้ำฝั่ง Backend (**Soft Warning**)
   - **Frontend Registry, Picker & UI (`lib/portalBranding.tsx`, `components/applications/PortalAppearancePicker.tsx`, `lib/api.ts`, `app/portal/page.tsx`, `app/applications/page.tsx`):**
     - ยกเลิก Hardcoded `switch-case` ใน `/portal` ใช้ `resolvePortalTheme()` และ `<PortalAppIcon />` (รองรับโลโก้เฉพาะ + fallback อัตโนมัติ, แสดงสี/โลโก้เฉพาะของแต่ละระบบแม้สถานะ `VPN พร้อม`)
     - เพิ่มแท็บ **`ไอคอน & สี Portal`** ใน Edit Modal และ Picker แบบกระชับใน Add Modal (Auto-pick สี/ไอคอนที่ยังว่าง) พร้อม Live Card Preview (Light/Dark), จุดเตือนสี/ไอคอนที่ถูกใช้แล้ว, แถบ **Soft Warning** + ปุ่มสลับไปสี/ไอคอนว่าง และอัปโหลดโลโก้ที่แปลง/ย่อเป็น `128×128` PNG ด้วย `<canvas>` (หรือวาง URL)
     - อัปเดตการ์ด SSO Spoke บนหน้า `/applications` ให้แสดง `<PortalAppIcon />` ตามสี/ไอคอน/โลโก้จริง
   - **การตรวจสอบ & เอกสาร:** เพิ่ม `backend/tests/test_portal_branding.py` (8 tests), อัปเดต `docs/blueprint/04-data-and-api.md` (+ mirror ใน `backend/`), Full Backend Pytest **188/188 passed**, Frontend `npx tsc --noEmit` **0 errors**, `npm run build` **18/18 routes**
0al. **Automated Encrypted Database Backup, Web Download & On-Premise Pull (Sprint 94 / v2.25.0):**
   - **Infrastructure (`docker-compose.yml`, `backend/Dockerfile`, `core/config.py`, `.gitignore`):** เพิ่ม `postgresql-client` (`pg_dump`), `BACKUP_DIR=/app/backups`, Docker Volume `ciam_backups`, และ ignore `backups/` / `*.ciambak*`
   - **Backend Model, Service & API (`models/backup.py`, `schemas/backup.py`, `services/backup_service.py`, `api/v1/backups.py`, `core/audit_events.py`, `services/scheduler.py`, `main.py`):**
     - เพิ่มตาราง `backup_runs`, Event ID `5305` (`BACKUP_EXECUTED`) + mapping `5602` (`BACKUP_DOWNLOADED`/`BACKUP_PULL_DOWNLOADED`) & `4719` (`BACKUP_CONFIG_UPDATED`/`KEY_ROTATED`/`PASSPHRASE_UPDATED`/`DELETED`), เพิ่ม secret markers ใน `SENSITIVE_KEY_MARKERS`
     - เข้ารหัสไฟล์ด้วย **AES-256-GCM + PBKDF2-HMAC-SHA256 (600,000 iterations, magic header `CIAMBK01`)**, รวม OIDC RS256 keys (`*.pem`), SHA-256 integrity, atomic write, retention pruning, path-traversal guard, Telegram/Web Push alert, และ Scheduler Block #9 (`02:30` ICT, 15-min catch-up window)
     - เปิด API Admin-only (`/overview`, `/config`, `/run-now`, `/{id}/download`, `DELETE /{id}`, `/config/rotate-key`, `/config/rotate-passphrase`, `/scripts/{windows|linux|decrypt}`) และ M2M Pull API (`/pull/latest`, `/pull/latest/download`, `/pull/{backup_code}/download` ใช้ `X-Backup-API-Key`, Rate Limit `30/min`)
   - **Zero-Secret Reference Scripts (`scripts/backup-agent/`):** `Invoke-CiamBackupPull.ps1`, `pull-ciam-backup.sh`, `decrypt_ciam_backup.py` (ตรวจ SHA-256 อัตโนมัติ, ไม่ฝัง Secret จริง)
   - **Frontend Admin-Only UI (`DatabaseBackupCard.tsx`, `settings/page.tsx`, `lib/api.ts`):** การ์ดสำรองข้อมูลครบวงจรใน `/settings#database-backup` พร้อมปุ่ม Backup Now, ตั้งเวลา/retention/encryption, หมุนเวียน Key/Passphrase (แสดงครั้งเดียว), ดาวน์โหลดสคริปต์ทั้ง 3 ตัว, ตัวอย่าง Task Scheduler/Cronjob และตารางประวัติ + ดาวน์โหลด/ลบ
   - **การตรวจสอบ:** `test_backup_service.py` + `test_blueprint.py` + `test_owasp_api_security.py` **12/12 passed**, Frontend `npx tsc --noEmit` **0 errors**, `npm run build` **18/18 routes**
0ak. **False-Positive Elimination & Sync Reliability Hardening (Sprint 93.1):**
   - **Scheduler & SAP B1 (`services/scheduler.py`, `connectors/sap_b1.py`):** เพิ่ม `_is_within_schedule_window(..., grace_minutes=15)` กันรอบ `04:00` / `07:00` / HumanSoft ถูกข้ามเมื่อ probe ช้า, เพิ่ม Retry 1 ครั้งใน `execute_sync_all()` สำหรับ transient error (ยกเว้น `AdMassDisableBlockedError`), เพิ่ม `_resolve_odata_next_link()` กันต่อ `/b1s/v2` ซ้ำ และแจ้ง Error เมื่อ SAP pagination คืน HTTP non-200
   - **File Share Inherited L2 Noise & Risk Deduplication (`services/file_share_service.py`):** ประมวลผล L1 ก่อน L2, ไม่ยิง `GRANTED`/`REVOKED` ปลอมเมื่อสร้าง/ลบโฟลเดอร์ย่อย L2 ที่ Inherit สิทธิ์จาก L1, deduplicate `stale_risk_count` / `orphan_sid_count` เฉพาะ L1 + L2 custom ACL (แก้ตัวเลขบวม `3,385`), เพิ่ม `filter_inherited_folder_burst_changes()` กรอง Noise ย้อนหลังทันทีใน Summary/Changes/Digest/Daily Report, และเพิ่ม `AC`/`HO`/`System` ใน `_folder_matches_department()`
   - **Daily Report Polish (`account_change_report_service.py`, `DailyChangesWidget.tsx`, `daily-report/page.tsx`):** กรอง inherited L2 burst noise ย้อนหลัง และแสดง `โครงสร้างโฟลเดอร์ File Share` แทน `SYSTEM` พร้อมสรุปภาษาไทยชัดเจน
   - **การตรวจสอบ:** Targeted Pytest **31/31 passed** (`test_account_change_report.py`, `test_file_share_governance.py`, `test_ad_sync_safety.py`, `test_daily_email_digest.py`), Frontend `npx tsc --noEmit` **0 errors**, `npm run build` **18/18 routes**
0aj. **Daily Account & File Share Change Report (`/` Widget + `/daily-report` — Sprint 93):**
   - **ขอบเขต:** รายงานความเคลื่อนไหวบัญชี (AD + Spoke Accounts) และสิทธิ์ File Share (`\\wa-files`) ตั้งแต่เมื่อวานถึงตอนนี้ โดย **ไม่รวมสถานะ On/Off ของ Spoke Server**
   - **Backend Shared Service & APIs (`services/account_change_report_service.py`, `api/v1/dashboard.py`, `schemas/dashboard.py`, `core/audit_events.py`, `services/daily_digest_service.py`):**
     - แยก action sets (`CREATED`/`DISABLED`/`ENABLED`/`GOVERNANCE`) เป็น Single Source of Truth ใช้ร่วมกับ `daily_digest_service.py`
     - รองรับ 5 ช่วงเวลาไทย (`since_yesterday`, `last_24h`, `today`, `yesterday_only`, `last_7d`), จัดกลุ่มรายบุคคล (`grouped_by_account`) + ไทม์ไลน์ (`timeline`), KPI 5 หมวด, Per-System impact pills, Action Required (Ghost / HumanSoft Pending Disable / File Share Stale Risk / Failed), และ `text_summary` สำหรับคัดลอกวางแชท
     - เปิด `GET /api/v1/dashboard/account-changes` และ `GET /api/v1/dashboard/account-changes/export` (`xlsx` 2 ชีต + UTF-8 BOM `csv`, Audit Log Event ID `5602` `ACCOUNT_CHANGE_REPORT_EXPORT`) สำหรับ Console Roles (`PORTAL_USER` = `403`)
   - **Frontend UI (`DailyChangesWidget.tsx`, `app/page.tsx`, `app/daily-report/page.tsx`, `Sidebar.tsx`, `lib/api.ts`):**
     - เพิ่มการ์ดสรุปแบบ Compact บนหน้า Dashboard (`/`) ใต้แถบ KPI (สลับช่วงเวลา, 5 การ์ดคลิกกรอง, Action Required strip, 5 บัญชีล่าสุด, คัดลอกสรุปแชท และลิงก์ไปรายงานเต็ม)
     - เพิ่มหน้ารายงานฉบับเต็ม `/daily-report` (เมนู `รายงานประจำวัน` ใต้ `ภาพรวม` ใน Sidebar, ครอบ `<Suspense>` รองรับ `useSearchParams` prerender) พร้อมมุมมองรวมรายบุคคล (Default) / ไทม์ไลน์ตามวัน (`วันนี้`/`เมื่อวาน`), Per-System pills, Filter & Search, คัดลอกสรุปแชท และ Export Excel/CSV
   - **การตรวจสอบ & เอกสาร:** เพิ่ม `backend/tests/test_account_change_report.py` (Backend Pytest **176/176 passed**), Frontend `npx tsc --noEmit` **0 errors**, `npm run build` **18/18 routes**, อัปเดต `docs/blueprint/03`–`04` (+ mirror ใน `backend/`)
0ai. **Read-Only File Share Access Governance (`\\wa-files` — Sprint 92):**
   - **ขอบเขต (Strictly Read-Only, No Phase 2 Auto-Revoke):** ตรวจสอบสิทธิ์การเข้าถึงโฟลเดอร์บน On-Premise File Server `\\wa-files` ความลึก **2 ระดับ (Level 1 / Level 2)** ทั้ง **Direct ACE** และ **AD Security Groups** โดยไม่แก้ไข NTFS ACL / AD Group อัตโนมัติ แสดงเฉพาะการเพิ่ม เปลี่ยนระดับ และถอดถอน/ยกเลิกสิทธิ์
   - **Backend Models, Engine & API (`models/file_share.py`, `schemas/file_share.py`, `services/file_share_service.py`, `api/v1/file_shares.py`, `initial_data.py`, `main.py`):**
     - เพิ่ม 4 ตาราง (`file_share_sync_runs`, `file_share_folders`, `file_share_permissions`, `file_share_change_logs`)
     - API Key เข้ารหัสด้วย Fernet + `hmac.compare_digest` (`X-FileShare-API-Key`), Rate Limit `30/min`, 5-tier access normalization (`DENY` > `FULL_ACCESS` > `MODIFY` > `READ_ONLY` > `LIST_ONLY`), SMB Share permission intersection cap, Merge `DIRECT`/`GROUP`/`BOTH`, Matching `MasterIdentity` + Risk Flags (`RESIGNED_HR`, `AD_DISABLED`, `ORPHAN_SID`, `DIRECT_USER_ACE`, `EVERYONE_WRITE`, `NON_ADMIN_FULL_ACCESS`, `CROSS_DEPARTMENT`)
     - Fail-Closed Empty Wipe Guard (`409 Conflict` + Event `5303` เมื่อส่งมา 0 โฟลเดอร์ขณะ DB มี ≥ 5 โฟลเดอร์), Baseline vs Diff (`GRANTED`, `REVOKED`, `LEVEL_CHANGED`, `FOLDER_ADDED`, `FOLDER_REMOVED`)
     - เปิด Endpoint `/api/v1/file-shares/*` (Read/Export = `get_current_admin`, Config/Rotate Key/Script Download = `require_system_admin`) พร้อม Export Excel `.xlsx` (2 ชีต `User Permissions` + `Recent Changes`) และ UTF-8 BOM `.csv` บันทึก Audit Log `5602` + Client IP
     - เพิ่ม Audit Event IDs `4670` (`FILE_SHARE_PERMISSION_CHANGED`) และ `5304` (`FILE_SHARE_SYNC`) ใน `core/audit_events.py`
   - **On-Premise Read-Only PowerShell Agent (`scripts/file-share-agent/Invoke-CiamFileShareSync.ps1`):** ใช้เฉพาะ `Get-SmbShare`, `Get-Acl`, `Get-ADGroupMember` ส่ง Snapshot ผ่าน HTTPS 443 และรับ Key ผ่านพารามิเตอร์ `-ApiKey` (ไม่ฝัง Secret Key จริงในไฟล์สคริปต์)
   - **Integrations (`services/daily_digest_service.py`, `api/v1/offboarding.py`, `schemas/offboarding.py`):**
     - เพิ่มส่วนสรุปการเปลี่ยนแปลงสิทธิ์ File Share 24 ชม. ในอีเมล Daily Digest 07:00 น. (ทั้ง HTML และ Plain-Text Fallback; แก้ Python 3.11 f-string backslash compatibility แล้ว)
     - เพิ่ม `file_share_folders` แบบ Read-Only ใน `POST /api/v1/offboarding/preview`
   - **Frontend UI (`lib/api.ts`, `Sidebar.tsx`, `app/file-shares/page.tsx`, `app/directory/page.tsx`):**
     - เพิ่มเมนู Sidebar `สิทธิ์ File Share` (`/file-shares`) พร้อม 4 KPI Cards และ 4 แท็บ (`โครงสร้างโฟลเดอร์ (2 Level)`, `รายชื่อผู้ใช้ทั้งหมด (Per-User)`, `การเปลี่ยนแปลง & ถอดถอนสิทธิ์`, `ตั้งค่า Agent & สคริปต์` เฉพาะ Admin)
     - รองรับ Export Excel/CSV รายโฟลเดอร์หลักและรายคน รวมถึงเพิ่มส่วน Read-Only `สิทธิ์ File Share (\\wa-files)` และปุ่มดาวน์โหลด Excel รายคนภายใน User Detail Modal หน้า `/directory`
   - **การตรวจสอบ & เอกสาร:** เพิ่ม `backend/tests/test_file_share_governance.py` (Backend Pytest **174/174 passed**, `npx tsc --noEmit` **0 errors**, `npm run build` **17/17 routes**) และอัปเดต `docs/blueprint/01`, `03`, `04`, `05` (+ mirror ไป `backend/docs/blueprint/`)
   - **Sprint 92.1 (PowerShell 5.1 Fix & Folder-First L1/L2 UX Refinement):**
     - แก้ PowerShell 5.1 `@($GenericList)` (`Argument types do not match`), local `Get-SmbShare` (ไม่ต้องใช้ WinRM), และ single-quote `'$RECYCLE.BIN'` ใน `render_powershell_agent_script()` + regenerate `Invoke-CiamFileShareSync.ps1` (`672da0c`)
     - ปรับ UI/Excel ให้แสดงเฉพาะชื่อโฟลเดอร์ที่แชร์ (`Depart IT` / `Depart IT\00_PDPA` ไม่มี prefix `\\wa-files\`), เปลี่ยนป้าย `MODIFY` เป็น **`Read / Write`**, ซ่อนโฟลเดอร์ย่อย L2 เป็นค่าเริ่มต้น (คลิก L1 เห็นเฉพาะคนใน L1 ไม่ซ้ำกับ L2), เลือกโฟลเดอร์ L1 แรกให้อัตโนมัติ, เพิ่ม flag `has_custom_acl` แสดงป้ายสีเหลือง **`สิทธิ์เฉพาะ`** บน L2 ที่มีสิทธิ์ต่างจาก L1 และแสดง **`กำหนดเฉพาะโฟลเดอร์นี้` / `สืบทอดจากโฟลเดอร์หลัก`** เมื่อดูทีละโฟลเดอร์ (`bc47c35`)
     - แก้บั๊ก PowerShell 5.1 `Split-Path -Leaf "\\wa-files\Depart AC"` คืนค่าว่าง (`""`) จนรวมทุก Share เป็นโฟลเดอร์เดียว + เพิ่ม Auto-Heal แถว DB เก่าที่ชื่อว่างใน `get_file_share_folder_tree()`, เพิ่ม **.NET `System.DirectoryServices.AccountManagement` fallback** กระจายสมาชิก AD Group แบบ Recursive โดยไม่ต้องติดตั้ง RSAT ActiveDirectory Module และกัน False Positive `NON_ADMIN_FULL_ACCESS` ของบัญชี `Administrator`
0ah. **Executive Presentation Deck (`WindowAsia_CIAM_Executive_Presentation_v2.20.pptx`) & Architecture Diagrams:**
   - สร้างสไลด์นำเสนอผู้บริหารฉบับ Non-Tech Friendly จำนวน **14 สไลด์ (16:9 Widescreen, กราฟิก Native Vector แก้ไขต่อได้ + Speaker Notes ภาษาไทยครบทุกหน้า)** ที่ [WindowAsia_CIAM_Executive_Presentation_v2.20.pptx](file:///d:/Python/Central-IAM/docs/WindowAsia_CIAM_Executive_Presentation_v2.20.pptx) (126 KB)
   - ครอบคลุมตั้งแต่ **5 Pain Points เดิม → ทำไมต้องมี CIAM → ประสบการณ์พนักงาน (SSO/Face ID/VPN) → Governance & HumanSoft Watchtower → Security Framework `v2.20.0` → Before/After & ROI → Roadmap & Executive Ask**
   - มี **2 แผนภาพสถาปัตยกรรมละเอียด**: (1) **On-Premise AD Sync Agent** (Cloud VPS `157.173.219.153` → Multi-VPN `AD1 :3100`/`AD2 :3101` → Guardrails → LAN LDAP `389/636` → DC `wa.net` ไม่เปิดพอร์ต AD ออกเน็ต) และ (2) **SAP Business One** (Track A: Service Layer v2 REST `/b1s/v2` Sync/Monitor/Offboard `Locked: tYES` และ Track B: Portal Zero-Trust 3 ด่าน → `wa_rdt2.rdp` → `WA-RDT2 192.168.12.18` → SAP B1 Client + Roadmap Web Client/Guacamole)
   - ผ่านการตรวจโครงสร้าง `python-pptx` (0 bounds issues) และ Render PNG ตรวจด้วยตาจริงผ่าน Microsoft PowerPoint (Slides 1, 2, 3, 6, 7, 10, 12, 13, 14)
0ag. **Audit Logs `dd/mm/yyyy` Date Inputs, Clickable KPI Filters & Related Events Correlation (Sprint 91.1):**
   - **1. ช่องวันที่มาตรฐาน `dd/mm/yyyy` (`frontend/src/components/ui/DateInputDMY.tsx`, `audit_logs.py`, `audit-logs/page.tsx`):**
     - สร้างคอมโพเนนต์ `DateInputDMY` แสดงและรับค่าแบบ **`dd/mm/yyyy`** คงที่ทุก OS/Browser locale พร้อม auto-format ตัวเลข, ปุ่มปฏิทิน Native (`showPicker`), และปุ่มล้างวันที่ แทน `<input type="date">` เดิมทั้งช่อง `ตั้งแต่:` และ `ถึง:`
     - ขยาย `_parse_date_bound` ใน `audit_logs.py` ให้รองรับทั้ง **`DD/MM/YYYY`** และ `YYYY-MM-DD` (Timezone `Asia/Bangkok`)
   - **2. Clickable KPI Cards + Multi-Value Filter (`audit_logs.py`, `audit-logs/page.tsx`):**
     - เปลี่ยนการ์ด KPI ทั้ง 4 ใบ (`รายการที่ตรงเงื่อนไข`, `ความเสี่ยงสูง / วิกฤต`, `สถานะล้มเหลว (FAILED)`, `Log จากระบบลูก (Spoke)`) เป็นปุ่ม Interactive กดกรองได้ทันที (และกดซ้ำเพื่อยกเลิก) พร้อมซิงก์ Dropdown (`HIGH,CRITICAL`, `FAILED,ERROR,PARTIAL_FAILED`, `SPOKES_ONLY`)
   - **3. Correlated Related Events Engine (`schemas/audit.py`, `api/v1/audit_logs.py`, `lib/api.ts`, `audit-logs/page.tsx`):**
     - เพิ่ม `include_related`, `related_window_minutes`, `related_limit` ใน `GET /api/v1/audit-logs` และเปิด Endpoint ใหม่ `GET /api/v1/audit-logs/{log_id}/related` เชื่อมโยงเหตุการณ์ก่อน/หลังด้วย IP จริง, Actor/Target ที่ไม่ซ้ำกับบัญชีระบบ, หรือระบบเดียวกันสำหรับเหตุการณ์ Infra
     - เมื่อคลิก **`ความเสี่ยงสูง / วิกฤต`** หรือ **`สถานะล้มเหลว`** ระบบเปิด `include_related=true` อัตโนมัติ (ถ้าผลลัพธ์ <= 10 แถวจะกาง Inline Timeline ทันที) พร้อมแถบเลือกช่วงเวลา (`±15 นาที` / `±30 นาที` / `±2 ชม.` / `±24 ชม.`) และ Quick Pivot (`ค้นหา IP นี้` / `ค้นหาผู้ใช้นี้`) ในแถวที่ขยาย
   - **4. การตรวจสอบ & เอกสาร:** เพิ่ม `test_v220_audit_kpi_filters_dmy_dates_and_related_events` ใน `test_security_framework_v220.py` (Full Backend Pytest **173/173 passed**), Frontend `npx tsc --noEmit` **0 errors**, และอัปเดต `docs/blueprint/03`–`04` (+ mirror ใน `backend/`)
0af. **HumanSoft Open API Shadow Read-Only HR Sync & Pending Disable / New Hire Watchtower (Sprint 91):**
   - **สถาปัตยกรรม Zero-Risk Decoupled Shadow Mode (Phase 1):** ไม่เพิ่มเมนูใหม่บน Sidebar แยกตั้งค่า Admin-Only ใน `/settings#humansoft-sync` (`require_system_admin`) และส่วนตรวจสอบปฏิบัติการใน `/offboarding?tab=hr` (คงอัปโหลด Excel/CSV เดิมไว้เป็น Fallback)
   - **Connector & Fail-Closed Guards (`backend/app/connectors/humansoft.py`):** รองรับเฉพาะ 2 Read-Only GET APIs (`employee:read:basic`: `get-employee-list`, `get-employee-info`) ภายใต้ Domain Allowlist (`PROD`/`UAT`, `follow_redirects=False`, timeout 15s), แปลง `company_id` เป็น Base64 สำหรับ `get-employee-list` และส่ง `employee_code` แบบ Raw สำหรับ `get-employee-info`, ไม่ใช้ `employee_status`, รองรับ HTTP `429` + `Retry-After`, และ Abort แบบ Fail-Closed ทันทีเมื่อข้อมูลไม่ครบตาม `_TOTAL_RECORDS` หรือพบหน้าซ้ำ
   - **Data Model, Service & Encryption (`models/hr_offboarding.py`, `models/identity.py`, `initial_data.py`, `services/humansoft_sync_service.py`, `core/audit_events.py`):**
     - เพิ่ม `hr_employee_snapshots` (`UNIQUE(provider, company_id, hr_external_id, employee_code)`), `hr_api_sync_runs`, และคอลัมน์ `hr_company_id`, `hr_external_id`, `hr_hire_date` บน `master_identities`
     - เข้ารหัส `Ocp-Apim-Subscription-Key` ด้วย Fernet (derive จาก `settings.SECRET_KEY`, แสดงเฉพาะ Masked), เพิ่ม `subscription_key` / `ocp-apim-subscription-key` ใน `SENSITIVE_KEY_MARKERS`, Map Event ID `4719`/`5404`
     - ค่าเริ่มต้น `enabled=False`, `schedule_enabled=False` (Kill Switch), ล็อก `sync_mode = "SHADOW_NOTIFY_ONLY"` (**ไม่ Auto-Disable AD/Spoke และไม่สร้างบัญชีพนักงานใหม่อัตโนมัติ**), จับคู่ Strict 3-Key เท่านั้น, ตรวจจับ `REHIRE_CONFLICT` / `EXCEPTION_EXEMPT` / `PENDING_DISABLE` / `NEW_HIRE`, Cache `get-employee-info` 24 ชม., แจ้งเตือน Telegram + Web Push แบบ Dedupe และสรุปใน Daily Digest 07:00 น. (เฉพาะเมื่อเปิดใช้งาน)
   - **APIs, Scheduler & UI (`api/v1/hr_offboarding.py`, `schemas/hr_offboarding.py`, `services/scheduler.py`, `HumanSoftSyncCard.tsx`, `HrResignationPanel.tsx`):**
     - เปิด `/api/v1/hr-offboarding/humansoft/*`, เพิ่ม Scheduler block #8 (`08:00` / `16:00` ICT), การ์ดตั้งค่า Admin-Only ใน `/settings` (พร้อม Company ID Discovery & Kill Switch), และแท็บ `api_pending` + `api_new_hires` + ประวัติ `hr_api_sync_runs` ใน `/offboarding?tab=hr`
0ae. **Daily Digest Missing `CREATE_APP` & `ASSIGN_SPOKE_ACCESS` Fix (Sprint 90.1):**
   - **สาเหตุ:** `collect_daily_digest_metrics` ใน [daily_digest_service.py](file:///d:/Python/Central-IAM/backend/app/services/daily_digest_service.py) กรอง `action_type` ด้วย allowlist ที่ขาด `CREATE_APP` (ลงทะเบียน Spoke ใหม่ เช่น `EPCS`) และ `ASSIGN_SPOKE_ACCESS` / `CREATE_USER` (สร้าง/มอบสิทธิ์บัญชีบน Spoke จาก CIAM) รวมถึง `DELETE_APP`, `USER_ROLE_UPDATED`, `LINK_APP_ACCOUNT`, `MERGE_IDENTITY`, `ADMIN_LOCK_STATUS`, `ADMIN_UNLOCK_STATUS`
   - **การแก้ไข:** เพิ่ม action types ดังกล่าวเข้า allowlist ของ Daily Digest และ map `ADMIN_LOCK_STATUS`/`ADMIN_UNLOCK_STATUS` เป็น `Event ID 4738` ใน [audit_events.py](file:///d:/Python/Central-IAM/backend/app/core/audit_events.py), เพิ่ม `test_daily_digest_includes_create_app_and_assign_spoke_access` — Targeted Pytest **22/22 passed**
0ad. **Suspicious Log / Threat Pattern Detection ➔ Real-Time Telegram Group + Web Push & Daily Digest 07:00 AM (Sprint 90):**
   - **1. Event ID `5505` & Threat Detection Engine (`core/audit_events.py`, `services/threat_detection_service.py`, `models/audit.py`):**
     - เพิ่ม Event ID **`5505`** (`THREAT_PATTERN_DETECTED`) และ **`THREAT_CONFIG_UPDATED`** (`4719`)
     - สร้าง Threat Detection Engine แบบ Non-blocking Queue (post-commit) ตรวจจับ 6 Pattern ข้าม CIAM + Spoke Apps: **`BRUTE_FORCE_IP`** (`HIGH`), **`PASSWORD_SPRAY_IP`** (`CRITICAL`), **`BRUTE_FORCE_THEN_SUCCESS`** (`CRITICAL`), **`CRITICAL_SECURITY_EVENT`** (`5601`, `5203`, `5303`, `5403`, `4740`), **`RESIGNED_ACCOUNT_PROBING`** (`HIGH`), และ **`SENSITIVE_ADMIN_OR_OFF_HOURS`** (`5104`, `4728`, `4719`, Admin Login นอกเวลาทำการ)
     - มี Cooldown Dedupe (ค่าเริ่มต้น 15 นาที/IP-Rule) กันแจ้งเตือนรัว บันทึก `Event ID 5505` ลง `iam_audit_logs` และส่งแจ้งเตือนเข้า **Telegram Group** + **Admin Web Push** ทันที
   - **2. Daily Morning Digest Email 07:00 น. (`services/daily_digest_service.py`):**
     - เพิ่มหมวด **"🛡️ เหตุการณ์ความมั่นคงปลอดภัย & พฤติกรรมต้องสงสัย (CIAM + Spokes)"** พร้อม KPI (`CRITICAL`, `HIGH`, `4625`, `4740`), Top Suspicious IPs, ตาราง Detected Patterns, plain-text fallback และยกระดับ Risk Level อัตโนมัติเมื่อพบ `CRITICAL`/`HIGH`
   - **3. Admin-Only APIs & UI (`api/v1/audit_logs.py`, `schemas/audit.py`, `ThreatDetectionCard.tsx`, `settings/page.tsx`, `audit-logs/page.tsx`):**
     - เปิด `GET/PUT /api/v1/audit-logs/threat-config`, `POST /api/v1/audit-logs/threat-config/test-alert` (`require_system_admin`), และ `GET /api/v1/audit-logs/threat-summary` (Console read-only) พร้อมการ์ดตั้งค่า + ปุ่มทดสอบส่ง Telegram ใน `/settings` และ Quick Pill `5505 ภัยคุกคาม` ใน `/audit-logs`
   - **4. การตรวจสอบ:** เพิ่ม [test_threat_detection.py](file:///d:/Python/Central-IAM/backend/tests/test_threat_detection.py) — Targeted Pytest **29/29 passed**, Frontend `npx tsc --noEmit` **0 errors**
0ac. **Telegram Group Chat ID Discovery & Fully Responsive Audit Logs (Sprint 89.2):**
   - **1. Telegram Group Discovery (`telegram_service.py`, `dashboard.py`, `api.ts`, `settings/page.tsx`):**
     - เพิ่ม `discover_telegram_chats` และ Admin-only endpoint `POST /api/v1/dashboard/health-monitor/discover-chats` เรียก Telegram `getMe` + `getUpdates` แสดง `@bot_username` และรายการกลุ่ม/Supergroup/Topic/Chat ID จริงที่ Bot เข้าร่วมแล้ว พร้อมปุ่ม **`🔍 ค้นหา Group Chat ID จาก Bot`** และ **`เลือกใช้ ID นี้`** บนหน้า `/settings`
   - **2. Fully Responsive `/audit-logs` & Telegram Delivery Card (`AppShell.tsx`, `audit-logs/page.tsx`):**
     - เพิ่ม `min-w-0 overflow-x-hidden` ใน `AppShell.tsx`, แยกมุมมอง Card แบบ Expandable บนมือถือ/แท็บเล็ต (`lg:hidden`) กับ Table `table-fixed` กระชับบน Desktop (`lg+`) ไม่ล้นขอบขวา, Wrap บรรทัด `SIEM CEF:`, ปรับ Filter grid เป็น `sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-6`, และเพิ่มการ์ด **ผลการจัดส่ง Telegram รายช่องทาง**
   - **3. การตรวจสอบ:** เพิ่ม `test_discover_telegram_chats_and_admin_only_rbac` ใน [test_ad_monitor_alerts.py](file:///d:/Python/Central-IAM/backend/tests/test_ad_monitor_alerts.py) — Targeted Pytest **9/9 passed**, Frontend `npx tsc --noEmit` **0 errors**
0ab. **Telegram Group Delivery Hardening, Supergroup Auto-Migration & Per-Channel Diagnostics (Sprint 89.1):**
   - **ปัญหา:** แจ้งเตือน Telegram แสดง `ส่งแจ้งเตือนสำเร็จ 1/2 ช่องทาง` พร้อมสถานะ `SUCCESS` โดยไม่บันทึกว่าช่องทางใด (Group Chat ID vs Admin DM) ล้มเหลวหรือ Error อะไรจาก Telegram API
   - **การแก้ไข:**
     - [telegram_service.py](file:///d:/Python/Central-IAM/backend/app/services/telegram_service.py): เพิ่ม `_parse_chat_target` รองรับ Forum Topic (`-100...:topic_id` / `/topic_id`), `_split_chat_ids` รองรับหลาย Chat ID คั่นด้วยจุลภาค, Auto-retry + persist `migrate_to_chat_id` เมื่อกลุ่มอัปเกรดเป็น Supergroup (`-100...`), แยกสถานะ `PARTIAL_FAILED` เมื่อส่งผ่านบางช่องทาง, และบันทึก `details.deliveries[]`/`errors[]` รายช่องทางใน `IamAuditLog` (`TELEGRAM_HEALTH_ALERT`, `TELEGRAM_AD_*`, `TELEGRAM_SAP_*`)
     - [settings/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/settings/page.tsx): แสดง Error รายช่องทางเมื่อส่งทดสอบแบบบางส่วนไม่สำเร็จ (`errors.length > 0`) และเพิ่มคำแนะนำรูปแบบ Group/Supergroup/Topic ใต้ช่อง `Chat ID`
     - เพิ่ม `test_telegram_group_topic_migration_and_partial_failure_diagnostics` ใน [test_ad_monitor_alerts.py](file:///d:/Python/Central-IAM/backend/tests/test_ad_monitor_alerts.py) — Targeted Pytest **14/14 passed**, Frontend `npx tsc --noEmit` **0 errors**
0aa. **Security Framework `v2.20.0` — Admin-Only Settings, Windows-Aligned Event IDs, Expandable Audit Log Explorer, Centralized Spoke Log Ingestion & External SIEM Forwarding (Sprint 89):**
   - **1. Admin-Only Settings Visibility & RBAC (`deps.py`, `ai.py`, `applications.py`, `dashboard.py`, `web_push.py`, `AppShell.tsx`, `Sidebar.tsx`, `AdminProfileModal.tsx`, `settings/page.tsx`):**
     - เพิ่ม `ADMIN_ONLY_ROLES` / `require_system_admin` ล็อก Settings GET endpoints ทั้งหมดให้เข้าได้เฉพาะ `SUPER_ADMIN` และ `ADMIN` (`403` สำหรับ `IT_HELPDESK`/`AUDITOR`/`PORTAL_USER`); `GET /dashboard/health-monitor` คืน `config: null` สำหรับ non-Admin เพื่อคง Header `AD1`/`AD2`/`SAP` Pills โดยไม่รั่ว Telegram token/schedule
     - ซ่อนเมนู `/settings` บน `Sidebar.tsx`, Redirect ออกจาก `/settings` บน `AppShell.tsx`, ป้องกันการเรียก API ใน `settings/page.tsx`, และซ่อนลิงก์ `/settings` + ฟอร์ม Telegram ใน `AdminProfileModal.tsx` เมื่อไม่ใช่ Admin
   - **2. Windows-Aligned Numeric Event ID Taxonomy & Auto-Enrichment (`core/audit_events.py`, `models/audit.py`, `initial_data.py`, `daily_digest_service.py`):**
     - ใช้รหัสอิง Microsoft Windows Security Event IDs (`4624` Login Success, `4625` Login Failed, `4634` Logoff, `4647` Idle Timeout, `4648` SSO/OIDC, `4719` Policy/Settings Changed, `4720`–`4740` Identity & Lockout) และช่วง CIAM `5101`–`5603`/`5999` (*หมายเหตุ: ใน Windows Login สำเร็จคือ `4624` ไม่ใช่ `4862`*)
     - เพิ่ม 7 คอลัมน์ใน `iam_audit_logs` (`event_id`, `event_category`, `severity`, `source_app_code`, `source_app_name`, `external_event_id`, `user_agent`) พร้อม Auto-Migration, Indexes, Historical Backfill และ SQLAlchemy hooks (`before_insert` + post-commit `after_flush`/`after_commit`) และกัน Spoke logs ออกจากสรุป `daily_digest_service.py`
   - **3. Centralized Spoke Log Ingestion (`api/v1/audit_logs.py`, `api/v1/agent.py`, `main.py`, `core/bot_defense.py`):**
     - เปิด `POST /api/v1/logs/ingest` (Auth ด้วย `X-Spoke-App-Code` + `X-Management-API-Key` ผ่าน `hmac.compare_digest`, Rate limit `120/min`, Batch `<= 100`, Dedupe ด้วย `external_event_id`, Secret Redaction อัตโนมัติ) และรองรับ `logs[]` ใน `POST /api/v1/agent/heartbeat` (Mode C)
   - **4. Standard External SIEM Forwarding & Multi-Format Export (`services/siem_forwarder.py`, `SiemForwardingCard.tsx`, `audit-logs/page.tsx`):**
     - รองรับ `SYSLOG_UDP`, `SYSLOG_TCP`, `SYSLOG_TLS`, `HTTP_WEBHOOK` ในรูปแบบ `CEF`, `RFC5424_JSON`, `JSON` (ECS 8.11), และ `SPLUNK_HEC` แบบ Non-blocking Bounded Queue พร้อม SSRF Guard, Masked `auth_token`, Telemetry และ `POST /api/v1/audit-logs/siem-config/test`
     - อัปเกรด `/audit-logs` เป็น Expandable Explorer (KPI strip, Source/Event ID/Category/Severity/Status/Date filters, Quick Event ID pills, inline drawer พร้อม Copy JSON/CEF & Fullscreen Modal, Authenticated Export `CSV`/`JSON`/`CEF`, Pagination)
   - **5. Framework `v2.20.0`, Docs & Tests:**
     - ปรับ `CURRENT_SPOKE_FRAMEWORK_VERSION = "2.20.0"`, อัปเดต `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` (หมวด K ข้อ 17 + mirror ใน `backend/`), `starter-kit/*.md`, `applications/page.tsx`, และ `docs/blueprint/01`–`05` (+ mirror ใน `backend/`)
     - เพิ่ม [test_security_framework_v220.py](file:///d:/Python/Central-IAM/backend/tests/test_security_framework_v220.py) (รวม Live Local UDP Socket round-trip) — Backend Pytest **162/162 passed**, Frontend `npx tsc --noEmit` **0 errors**
0z. **Multi-Account Spoke Mapping Preservation Across Restart, Canonical Merge & Manual Link (Sprint 88):**
   - **สาเหตุ (False-Positive `SPOKE_ACCOUNT_DISCOVERED` บน `SAP_B1`):** แม้ `persist_spoke_inventory` จะรองรับหลาย `app_username` ภายใต้ `(identity_id, application_id)` เดียวกันแล้ว แต่ยังมีจุดยุบ/ลบเก่า 5 จุดที่กรองแค่ `(identity_id, application_id)` โดยไม่เทียบ `func.lower(app_username)` ทำให้เมื่อ `api` Restart หรือ Merge ตัวตน บัญชีรอง (เช่น `Duanghathai.P` และ `Nattcha.S` ใน `SAP_B1`) ถูกลบและถูกค้นพบใหม่เป็น `🟢 สร้างบัญชีใหม่` ในรอบซิงก์ 04:00 น.
   - **การแก้ไข:**
     - [initial_data.py](file:///d:/Python/Central-IAM/backend/app/initial_data.py): เปลี่ยน Startup Deduplication ใน `init_db()` ให้ group by `(application_id, func.lower(app_username))` (กรอง `app_username IS NOT NULL`) และเพิ่มเงื่อนไข `func.lower(app_username)` ใน Phonetic Auto-Heal (`wachirawoot.b`/`wachirawut.b`, `duanghathai.p`/`duanghatai.p`, `natcha.s`/`nattcha.s`) และ `julaluk.b` ➔ `Julaluck.B`
     - [scheduler.py](file:///d:/Python/Central-IAM/backend/app/services/scheduler.py): เพิ่มเงื่อนไข `func.lower(app_username)` ใน `_reconcile_canonical_ad_identities()`
     - [directory.py](file:///d:/Python/Central-IAM/backend/app/api/v1/directory.py): เพิ่มเงื่อนไข `func.lower(app_username)` ใน `link_account_to_identity()` และ `merge_and_link_identity()`
   - **การตรวจสอบ & เอกสาร:** เพิ่ม `test_startup_init_db_and_canonical_reconcile_preserve_multi_account_mappings` ใน [test_ad_sync_safety.py](file:///d:/Python/Central-IAM/backend/tests/test_ad_sync_safety.py), อัปเดต [05-decisions-and-gotchas.md](file:///d:/Python/Central-IAM/docs/blueprint/05-decisions-and-gotchas.md) (+ mirror ใน `backend/`) — Backend Pytest **158/158 passed**
0y. **WebAuthn / Passkeys — Face ID, Touch ID & Biometric Login (Sprint 87):**
   - **1. Zero-Dependency Backend FIDO2/WebAuthn Engine (`models/webauthn.py`, `services/webauthn_service.py`, `api/v1/webauthn.py`, `oauth.py`, `main.py`):**
     - เพิ่มตาราง `user_passkeys` และ `webauthn_challenges` (Auto-created via `initial_data.py`) รองรับทั้ง **ES256 (ECDSA P-256)** และ **RS256 (RSA)** ด้วย `cryptography` ที่มีอยู่แล้ว + ตัวถอดรหัส RFC 8949 CBOR ในตัว (**ไม่เพิ่ม Python/npm dependencies ใหม่**)
     - เปิด API `/api/v1/auth/webauthn/*` (`POST /register/options`, `/register/verify`, `GET /credentials`, `PATCH/DELETE /credentials/{id}` พร้อม BOLA Check, `POST /login/options`, `/login/verify` + Rate Limit) และ `POST /api/v1/oauth/authorize/passkey` สำหรับ OIDC SSO
     - **Zero-Trust Security Guardrails:** บังคับตรวจ `origin` Allowlist, `rpIdHash`, `UP`+`UV` (บังคับ Face ID/Biometrics), Single-use Challenge (Anti-Replay), Clone Detection (`sign_count` โดยอนุญาต `0->0` สำหรับ iCloud Keychain Synced Passkey), ตรวจ `hr_status != "RESIGNED"` และ `is_active_in_ad == True`, พร้อมเพิกถอน Passkey อัตโนมัติใน One-Click Offboarding ([deprovisioning.py](file:///d:/Python/Central-IAM/backend/app/services/deprovisioning.py)) และ HR Resignation ([hr_offboarding_service.py](file:///d:/Python/Central-IAM/backend/app/services/hr_offboarding_service.py))
   - **2. Frontend PWA Biometric Experience (`lib/webauthn.ts`, `lib/api.ts`, `PasskeyManagerModal.tsx`, `login/page.tsx`, `oauth/authorize/page.tsx`, `portal/page.tsx`, `AdminProfileModal.tsx`):**
     - เพิ่มปุ่ม **"เข้าสู่ระบบด้วย Face ID / Touch ID"** (ปรับข้อความอัตโนมัติตาม iOS / Android / Mac / Windows) ในหน้า `/login` และ `/oauth/authorize`
     - เพิ่มหน้าต่าง `PasskeyManagerModal` (ปุ่มบน Header ของ `/portal`, Banner แนะนำครั้งเดียวเมื่อยังไม่ได้ผูกอุปกรณ์, และปุ่มลัดใน `AdminProfileModal`) แสดงป้าย `iCloud / Synced`, วันที่ใช้งานล่าสุด, และปุ่มยกเลิกอุปกรณ์
   - **3. การตรวจสอบ & เอกสาร:** เพิ่ม `backend/tests/test_webauthn_passkeys.py` (3 cryptographic suites: ES256 + iCloud `0->0` + BOLA + anti-replay/tamper/origin/rpId/UV, RS256 clone detection + HR revocation, OIDC passkey entitlement), อัปเดต `docs/blueprint/02`–`04` (+ mirror ใน `backend/`) — Backend Pytest **157/157 passed**, Frontend `npx tsc --noEmit` **0 errors**
0x. **Multi-VPN AD Gateway Monitoring, Header AD1/AD2/SAP Status Pills & Verified End-to-End Failover (Sprint 86):**
   - **1. Unified AD Smart Failover Engine & Bug Fixes (`backend/app/connectors/ad_proxy.py`, `auth.py`, `oidc_service.py`, `deprovisioning.py`, `factory.py`, `pfsense.py`):**
     - เพิ่ม `build_ad_proxy_connector`, `probe_ad_gateway_cluster`, และ `authenticate_via_ad_gateway_cluster` เป็น Single Source of Truth สำหรับทั้ง Login (`/api/v1/auth/login`) และ OIDC (`verify_employee_credentials`) พร้อมบันทึก `ACTIVE_DIRECTORY_FAILOVER`, `ad_gateway_used`, `ad_failover_used` ใน `IamAuditLog`
     - **Smart Failover:** Failover ข้ามโหนดทันทีเมื่อ `ConnectError`, Timeout, HTTP `404/408/429/5xx`, หรือ Proxy/Gateway Auth Error แต่ **หยุดทันที** เมื่อรหัสผิด (`401` credential rejection) หรือบัญชีผู้ใช้ถูกปิด/ล็อก (`403` account status) และป้องกัน Direct LDAP fallback ยิงซ้ำเมื่อรหัสผิด (รวมถึงปิด dev password simulation fallback บน Production)
     - **แก้บั๊ก Failover สำคัญที่ตรวจพบ:** แก้ `NameError` ของ `headers`/`payload` ใน `AdProxyConnector.set_account_status` (เมื่อเปิด `allow_status_patch=True`), เพิ่ม Failover ใน `AdProxyConnector.provision_account`, ปรับ `health_check` และ `sync_inventory` ให้กระโดดข้ามโหนดที่ `ConnectError`/`ConnectTimeout` ทันที, ปรับ `deprovisioning.py` ให้ใช้ `build_ad_proxy_connector(db)`, และเพิ่ม `fallback_base_urls` ใน `PfSenseConnector` + `factory.py` (`:3100` ➔ `:3101`)
   - **2. Multi-VPN Per-Node Monitoring, Alerts & Daily Digest (`telegram_service.py`, `daily_digest_service.py`):**
     - `check_full_system_health` ตรวจทุกโหนดใน AD Gateway Cluster (`AD1`, `AD2`, ...) + SAP B1 พร้อมกันแบบ Concurrent คืน `cluster_status` (`ONLINE`/`DEGRADED`/`OFFLINE`), `online_count`, `total_count`, `servers[]`
     - `check_and_notify_ad_status` แยก State Machine รายโหนดอิสระ (กฎแจ้งเตือนทันที / เตือนซ้ำทุก 1 ชม. / แจ้งกู้คืน พร้อมระบุชื่อโหนดและสถานะ Failover ว่ายังล็อกอินผ่านช่องทางสำรองได้หรือไม่)
     - อัปเกรดรายงาน Telegram 4 ชม. และ Daily Email Digest 07:00 น. ให้แสดงสถานะ Latency และ URL ของทุกโหนด `AD1`, `AD2`, ... (`DEGRADED` ยกระดับความเสี่ยงเป็น `MEDIUM`, `OFFLINE` ทั้งหมดเป็น `HIGH`)
   - **3. Frontend Live Status Pills & Cluster Views (`api.ts`, `Header.tsx`, `AdminProfileModal.tsx`, `settings/page.tsx`, `page.tsx`):**
     - แถบด้านบน (`Header.tsx`) แสดงป้ายสถานะสดแยกทุกช่องทาง **`AD1`**, **`AD2`**, ... และ **`SAP`** (ออนไลน์สีเขียว / ออฟไลน์สีแดง พร้อม Latency และ Tooltip รายละเอียด URL/Role คลิกเปิดแท็บ Live Health ใน Modal ได้ทันที; ยกเลิกค่าเริ่มต้นจำลอง `ONLINE 2ms`)
     - อัปเดต `AdminProfileModal.tsx`, ตารางสถานะรายโหนดในหน้า `/settings`, และการ์ด `AD Sync Agent Gateway` บน Dashboard (`/`) ให้แสดงทุกโหนดจากข้อมูลสดจริง
   - **4. การตรวจสอบ & เอกสาร:** เพิ่ม `backend/tests/test_ad_cluster_failover_and_monitoring.py` (6 tests), อัปเดต `docs/blueprint/02-business-flows.md` และ `03-functions-catalog.md` (+ mirror ใน `backend/`) — Backend Pytest **154/154 passed**, Frontend `npx tsc --noEmit` **0 errors**
0w. **Dashboard SSO Spoke Framework Compliance Panel (Sprint 85):**
   - **1. Backend Summary API (`schemas/dashboard.py`, `api/v1/dashboard.py`):**
     - เพิ่ม `SpokeFrameworkItem` และ `FrameworkComplianceSummary` (`framework_compliance`) ใน `GET /api/v1/dashboard/summary`
     - คัดแยกเฉพาะ Active SSO Spoke Apps (ไม่รวม Direct Infrastructure `AD_PROXY`, `SAP_B1`, `M365`, `PFSENSE`, `RDP`) เทียบกับ `CURRENT_SPOKE_FRAMEWORK_VERSION` (`v2.19.0`) ตามหลัก Single Source of Truth แยกเป็น `LATEST`, `OUTDATED`, และ `UNKNOWN` (ไม่สร้างเวอร์ชันจำลองเมื่อ Spoke ยังไม่รายงาน) พร้อมสรุปจำนวนและเปอร์เซ็นต์ที่ตรงมาตรฐานล่าสุด
   - **2. Frontend Dashboard (`lib/api.ts`, `app/page.tsx`):**
     - เพิ่มแผง **"ความสอดคล้องของ Spoke Framework (SSO Apps)"** ใต้ KPI Strip แสดงจำนวน `X/Y ระบบ` (`% ตรงมาตรฐานล่าสุด`), แถบสัดส่วนสถานะ, ปุ่มกรอง (`ทั้งหมด`, `✓ ล่าสุด`, `⚠️ ล้าสมัย`, `ยังไม่ระบุ`), และการ์ดรายระบบพร้อมป้ายเวอร์ชันจริงของแต่ละ Spoke รวมถึงเพิ่มคอลัมน์ `Framework` ในแท็บ `📋 ตาราง Matrix`
   - **3. การตรวจสอบ & เอกสาร:** เพิ่ม `test_dashboard_summary_sso_framework_compliance` ใน [test_api_flow.py](file:///d:/Python/Central-IAM/backend/tests/test_api_flow.py), อัปเดต [03-functions-catalog.md](file:///d:/Python/Central-IAM/docs/blueprint/03-functions-catalog.md) (+ mirror ใน `backend/`), รัน Backend Pytest **148/148 passed** และ Frontend `npx tsc --noEmit` **0 errors**
0v. **Entry-Origin-Aware Logout, Strict Local Logout Isolation & Spoke Spec `v2.19.0` (Sprint 84):**
   - **1. แก้ปัญหา Spoke App Logout เด้งกลับ SSO Portal แม้ Login Local หรือไม่ได้เปิดจาก Portal:**
     - **Central IAM (`oauth.py`, `oauth/logout/page.tsx`):** `POST /api/v1/oauth/portal/launch` แนบ `?launch=portal` เข้าไปใน `portal_launch_url` (และ legacy callback URL) เพื่อระบุตัวตนว่าเปิดจาก Portal จริง; `GET/POST /api/v1/oauth/logout` รองรับ `return_to_portal=1` และตรวจสอบ `post_logout_redirect_uri` กับ Origin ของ Spoke ที่ลงทะเบียนไว้ (Open Redirect Guard); หน้า `/oauth/logout` จะส่งกลับ `/portal` เฉพาะเมื่อยังมี CIAM Session **และ** ได้รับ `return_to_portal=1` เท่านั้น (กรณีอื่นส่งกลับ `post_logout_redirect_uri` หรือ `/login`)
     - **มาตรฐานกลาง & เอกสาร (`SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` `v2.19.0`, `application.py`, `applications.py`, `applications/page.tsx`, `starter-kit/`, `docs/blueprint/`):** ยกระดับ `CURRENT_SPOKE_FRAMEWORK_VERSION = "2.19.0"`, ปรับข้อ 5.3 / 10.6 / 14.3 / 14.6.1 / 14.7 กำหนด 3 กรณีชัดเจน (`local` ➔ `/login` ของ Spoke เท่านั้น, `sso/direct` ➔ `full_logout=1` กลับ `/login` ของ Spoke, `sso/portal` ➔ `return_to_portal=1`), และห้าม `else -> ciamPortalUrl` หรือเช็กจาก `ciam_enabled`/`ciam_sub`/`is_ad_user`
   - **2. แก้ไข Spoke Apps ทั้ง 4 ระบบ (`IRM`, `APEX`, `QMS`, `PettyCash`):**
     - **IRM (`v2.19.0`):** อัปเดต `ciam_config_service.py`, `idle-logout.ts`, `auth/start`, `login`, `auth/callback`, `auth-context.tsx`, `api.ts`, `Header.tsx`, และ `docs/blueprint/`
     - **APEX:** แก้ `ciam.js` (`handleSsoLogout` เลิกเช็ก `s.ciam_enabled === 'true' || isAdUser`, แยก `launchOrigin` ใน session) และ `ciam-admin-panel.js` (ถอด `portalFallback` และส่ง `reason: 'idle_timeout'` เมื่อ Idle)
     - **QMS:** เพิ่ม `auth_method` และ `launch_origin` ใน JWT (`authService.js`, `ciamSsoService.js`, `routes/ciamSso.js`, `routes/auth.js`) และอัปเดต Frontend (`SsoStart.jsx`, `Login.jsx`, `SsoCallback.jsx`, `AuthContext.jsx`, `utils/api.js`)
     - **PettyCash (`v2.19.0`):** เพิ่ม `build_ciam_manual_logout_url` และ `sso_launch_origin` ใน `ciam_sso.py` + `views.py` + `ciam_agent.py` + `docs/blueprint/`
0u. **Daily Digest Email Spoke Framework Version Reporting (Sprint 83):**
   - **1. Backend Metrics & Email Rendering (`daily_digest_service.py`):**
     - เพิ่มการรายงานเวอร์ชัน Spoke Framework ของแต่ละระบบลูกในส่วน **"🏢 ความพร้อมระบบลูกข่าย & สรุปการซิงก์รอบ 04:00 น."** (ทั้ง `collect_daily_digest_metrics`, `render_daily_digest_html`, และ `text_fallback` ใน `send_daily_digest_email`)
     - ยึดหลัก **Single Source of Truth**: ดึงค่าจริงจาก `ConnectedApplication.spoke_framework_version` เทียบกับ `CURRENT_SPOKE_FRAMEWORK_VERSION` (`v2.18.0`) แยกสถานะ `LATEST` (`✓ v...`), `OUTDATED` (`⚠️ v...`), `UNKNOWN` (`ยังไม่ระบุ` โดยไม่สร้างค่าสมมติ), และ `DIRECT_INFRA` (`🛠️ Native Infra` สำหรับ `AD_PROXY`, `SAP_B1`, `M365`, `PFSENSE`, `RDP`) พร้อมสรุปจำนวน `อัปเดตล่าสุด X/Y ระบบ • ล้าสมัย ... • ยังไม่ระบุ ...` ในกล่องสรุปด้านบนตาราง
   - **2. การตรวจสอบ & Blueprint:** เพิ่ม `test_daily_digest_reports_spoke_framework_versions` ใน [test_daily_email_digest.py](file:///d:/Python/Central-IAM/backend/tests/test_daily_email_digest.py) — Backend Pytest **146/146 passed**, Frontend `npx tsc --noEmit` **0 errors**, และอัปเดต `docs/blueprint/02`–`03` (+ mirror ใน `backend/`)
0t. **Mobile Native-Like PWA Web Push Hardening & Device Diagnostics (Sprint 82):**
   - **1. Backend High Urgency, Non-Collapsing Tags, Unread Badge & Diagnostics (`web_push_service.py`, `web_push.py`, `daily_digest_service.py`, `telegram_service.py`):**
     - ปรับค่าเริ่มต้น `Urgency: high` ใน `send_web_push_to_subscription`, `dispatch_admin_web_push`, `dispatch_user_web_push`, `dispatch_broadcast_web_push`, Daily Digest และ Health Report เพื่อปลุกมือถือ Android จาก Doze Mode ทันทีขณะล็อกหน้าจอ
     - เพิ่ม Timestamp ต่อท้าย `tag` (`ciam-{category}-{ts_ms}`) ไม่ให้แจ้งเตือนใหม่เขียนทับของเดิม, แนบ `unread_count` ใน Payload เพื่ออัปเดต App Icon Badge บนมือถือ, แนบ `device_label` + `provider_host` ใน Error Diagnostics, และเพิ่ม `provider_host` + `failure_count` ใน `GET /api/v1/notifications/subscriptions/me`
   - **2. Service Worker & iOS/Android Client Subscription (`sw.js`, `webPush.ts`, `api.ts`):**
     - เพิ่ม `vibrate: [200, 100, 200]`, `silent: false`, `requireInteraction` (สำหรับ `critical`), `self.navigator.setAppBadge(unread_count)` และ `pushsubscriptionchange` listener ใน [sw.js](file:///d:/Python/Central-IAM/frontend/public/sw.js)
     - ปรับ [webPush.ts](file:///d:/Python/Central-IAM/frontend/src/lib/webPush.ts): Pre-register `/sw.js` + Prefetch VAPID Key, เรียก `Notification.requestPermission()` ทันทีใน Click Handler ก่อนทำ Async Network Call (แก้ปัญหา User Gesture หมดอายุบน iOS Safari PWA), ตรวจเทียบ VAPID Key เพื่อ Re-subscribe อัตโนมัติหากไม่ตรง, เพิ่ม `verifyAndSyncDeviceSubscription` เทียบกับ Server, `updateAppBadge`, และ `getPushEnvironmentDiagnostics` (ตรวจ In-App Browser / iOS Non-Safari / Standalone / Permission)
   - **3. UI Device Diagnostics & Error Visibility (`NotificationBell.tsx`, `settings/page.tsx`):**
     - แสดงรายการอุปกรณ์ที่ลงทะเบียนแล้ว (`Apple` / `FCM` / `Mozilla` / `WNS` + ป้าย `เครื่องนี้` + ปุ่มลบอุปกรณ์ค้าง), แสดงคำแนะนำเฉพาะกรณี (In-App Browser, iOS Chrome/Edge, Safari Add to Home Screen, ถูกบล็อกสิทธิ์), ซิงก์ App Badge เมื่ออ่าน/โหลด Inbox, และแสดง Error จริงจาก Apple/Google เมื่อกด **ทดสอบ**
   - **4. การตรวจสอบ & Blueprint:** เพิ่ม `test_mobile_web_push_high_urgency_badge_and_diagnostics` ใน [test_web_push.py](file:///d:/Python/Central-IAM/backend/tests/test_web_push.py) — Backend Pytest **145/145 passed**, Frontend `npx tsc --noEmit` **0 errors**, `npm run build` **passed**, และอัปเดต `docs/blueprint/02`–`03` (+ mirror ใน `backend/`)
0s. **OWASP API Security Top 10 (2023) P0+P1 Hardening & Spoke Spec v2.18.0 (Sprint 81):**
   - **1. ปิดช่องโหว่ Authentication & Portal/RDP Access (API2 — P0):**
     - ถอด Dev Auth Fallback (`if not token: return db.query(AdminUser).first()`) ออกจาก `get_current_user` ใน [deps.py](file:///d:/Python/Central-IAM/backend/app/api/deps.py) ให้คืน `401 Unauthorized` เสมอเมื่อไม่มี Token
     - บังคับ `Depends(get_current_user)` ใน `GET /oauth/portal/apps`, `POST /oauth/portal/launch` และ `GET /oauth/portal/rdp/{filename}` ([oauth.py](file:///d:/Python/Central-IAM/backend/app/api/v1/oauth.py)) โดยตรวจ HR Resignation & App Entitlement ก่อนตรวจ Network/VPN (คง Split-Tunnel VPN probe ไว้ครบถ้วน) และปรับ `frontend/src/app/portal/page.tsx` ให้ดาวน์โหลด `.rdp` ผ่าน `fetch()` แนบ Bearer Token + Blob Download
   - **2. Production Hardening — CORS, Swagger/OpenAPI, Security Headers, Body Caps & Safe Errors (API4, API8, API9 — P0):**
     - [config.py](file:///d:/Python/Central-IAM/backend/app/core/config.py), [main.py](file:///d:/Python/Central-IAM/backend/app/main.py), [docker-compose.yml](file:///d:/Python/Central-IAM/docker-compose.yml): ปิด `/docs`, `/redoc`, `/openapi.json` เมื่อ `ENVIRONMENT=production` (และตัดออกจาก Traefik rule), ล็อค CORS Allowlist (ห้าม `"*"` คู่ `allow_credentials=True`), เพิ่ม `api_security_guard_middleware` (จำกัดขนาด Body 2MB / Upload 10MB ตอบ `413` + Security Headers `nosniff`, `DENY`, `Referrer-Policy`, `Permissions-Policy`, `no-store` บน Auth/Credentials), เพิ่ม Global 500 Handler ไม่ให้หลุด Stack Trace, และล็อค Auth บน `/applications/spec/download` (รวมทั้ง double-prefix route)
   - **3. Granular RBAC, Web Push BOLA, SSRF Guards, Rate Limits, BOPLA & MCP Hardening (API1, API3–API7, API9–API10 — P1):**
     - เพิ่ม `require_roles`, `require_super_admin`, `require_admin_write`, `require_ops_write` ใน [deps.py](file:///d:/Python/Central-IAM/backend/app/api/deps.py) บังคับแยกสิทธิ์ `AUDITOR` เป็น Read-Only ทุก Router (`applications.py`, `directory.py`, `offboarding.py`, `dashboard.py`, `ai.py`, `web_push.py`, `auth.py`) พร้อมป้องกันการแก้ Role `SUPER_ADMIN` โดยที่ไม่ใช่ `SUPER_ADMIN`, บันทึก Audit Log `VIEW_APP_CREDENTIALS` เมื่อดู Credentials, และล็อค `PUT /auth/profile` ไม่ให้ `PORTAL_USER` แก้ทับ `MasterIdentity.email`/`full_name`
     - สร้าง [url_security.py](file:///d:/Python/Central-IAM/backend/app/core/url_security.py) (`validate_web_push_endpoint` ด้วย Vendor Domain Allowlist + `validate_outbound_service_url` บล็อก Cloud Metadata `169.254.0.0/16` โดยยังรองรับ Spoke ภายใน LAN/VPN), แก้ BOLA บน `POST /notifications/inbox/{id}/read` และตั้ง `follow_redirects=False` ใน `web_push_service.py`
     - เพิ่ม `oauth_rate_limiter`, `ai_chat_rate_limiter`, `notification_rate_limiter` ใน [bot_defense.py](file:///d:/Python/Central-IAM/backend/app/core/bot_defense.py) คุม `/oauth/authorize`, `/oauth/token`, `/ai/chat`, `/notifications/test-self`, `/notifications/broadcast`, `/dashboard/*test*`, และคุม Upload 10MB ใน `hr_offboarding.py`
     - อัปเกรด [remote.py](file:///d:/Python/Central-IAM/backend/app/mcp/remote.py): ถอดการรับ `?token=` ผ่าน Query String (รับเฉพาะ Header), ใช้ `hmac.compare_digest` และตรวจ `validate_session_freshness` สำหรับ Admin JWT
   - **4. ยกระดับ Spoke Integration Standard เป็น `v2.18.0` & ตรวจสอบคุณภาพ:**
     - เพิ่ม **หมวด J (ข้อ 16): OWASP API Security Top 10 (2023) & ThaiCERT Advisory Baseline** ใน `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`, ปรับ `CURRENT_SPOKE_FRAMEWORK_VERSION = "2.18.0"`, อัปเดต `starter-kit/`, UI `/applications` & `/settings/blueprint`, `docs/blueprint/02`–`05` (+ mirror ใน `backend/`)
     - เพิ่ม `backend/tests/test_owasp_api_security.py` (6 tests): Backend Pytest **144/144 passed**, Frontend `npx tsc --noEmit` **0 errors**, Frontend `npm run build` **passed**
0r. **Zero-Trust SSO Idle Timeout Hardening, SAP B1 Digest/Directory Fix & Spoke Spec v2.17.0 (Sprint 80):**
   - **1. แก้ไขรายงาน Daily Digest 07:00 น. และหน้าทะเบียนผู้ใช้ SAP B1 (`scheduler.py`, `daily_digest_service.py`, `directory.py`, `directory/page.tsx`):**
     - **ไม่บันทึก/ไม่รายงานบัญชีเก่าที่ปิดใช้งานอยู่แล้วเป็น "สร้างบัญชีใหม่":** ใน `persist_spoke_inventory` บันทึก `SPOKE_ACCOUNT_DISCOVERED` / `AD_ACCOUNT_DISCOVERED` เฉพาะบัญชีที่ค้นพบในสถานะ `is_active == True` เท่านั้น และใน `collect_daily_digest_metrics` คัดกรอง Audit Log `SPOKE_ACCOUNT_DISCOVERED` / `AD_ACCOUNT_DISCOVERED` ที่ `new_status == "DISABLED"` ออกจากกลุ่ม `🟢 สร้างบัญชีใหม่`
     - **แยกป้ายบัญชีที่ปิดจาก Spoke ออกจากบัญชี Active/Ghost และแสดงครบทุกบัญชีรองใน Detail Modal:** ปรับ Badge `isSpokeDisabled` บน `/directory` เป็นสีเทาขีดฆ่า (`line-through`) พร้อมจุดสีแดงและป้าย `ปิดแล้ว` แทนสีส้ม, เพิ่ม parameter `deduplicate=False` ใน `_build_app_summaries` สำหรับ `GET /api/v1/directory/users/{id}`, และให้หน้า `/directory` เรียก `getUserDetail` เมื่อกดจัดการผู้ใช้เพื่อแสดงทุกบัญชีรองใน SAP B1 (เช่น `Oi.S` และ `Oi.Sa`)
   - **2. ปิดช่องโหว่ SSO Idle Timeout ข้ามระบบทั้ง Backend และ Frontend:**
     - **Backend Server-Side Idle & Token Revocation (`security.py`, `user.py`, `initial_data.py`, `deps.py`, `auth.py`):** เพิ่ม Claim `iat` และ `auth_ts_ms` ใน JWT, เพิ่มคอลัมน์ `last_activity_at` และ `session_revoked_before` ใน `AdminUser` (พร้อม Safe Auto-Migration), บังคับตรวจ Server-Side 30-Minute Idle Timeout และ Token Revocation ใน `deps.py`, และเพิ่ม `POST /api/v1/auth/logout` สำหรับเพิกถอน JWT Token พร้อม Audit Log (`SESSION_IDLE_TIMEOUT_LOGOUT` / `USER_LOGOUT`)
     - **OIDC `prompt=login`, `max_age`, `reason` & Coordinated Logout (`schemas/oauth.py`, `oauth.py`):** รองรับ `prompt=login`, `max_age`, `reason=idle_timeout` ใน `GET /authorize` และ `POST /authorize/seamless` (ปฏิเสธ Seamless SSO ด้วย `401 X-Session-Expired: reauth_required`) และส่งต่อ `full_logout` + `reason` ใน `GET/POST /api/v1/oauth/logout`
     - **Frontend Strict Idle Enforcement (`session.ts`, `api.ts`, `AppShell.tsx`, `portal/page.tsx`, `oauth/authorize/page.tsx`, `oauth/logout/page.tsx`):** ยกเลิก `ciam_in_spoke_app` bypass ที่เคยหยุดนับเวลา Idle 30 นาทีเมื่อเปิด Spoke App, บังคับตรวจ `checkSessionExpiration()` บน `/portal`, `/oauth/authorize`, `/oauth/logout` และ `visibilitychange`/`focus`, เรียก `revokeServerSessionBestEffort` เมื่อ Logout/Idle Timeout, และบังคับแสดงฟอร์มกรอกรหัสผ่านใหม่เมื่อได้รับ `prompt=login` หรือ `reason=idle_timeout`
   - **3. ยกระดับ Security Framework Spoke Specification เป็น `v2.17.0` (`SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`, `starter-kit/`, `applications/page.tsx`, `docs/blueprint/`):**
     - เพิ่ม **Section 14.7** กำหนดมาตรฐาน Coordinated SSO Logout เมื่อ Spoke เกิด Idle Timeout (`GET {ciam_base_url}/api/v1/oauth/logout?full_logout=1&reason=idle_timeout`) และบังคับแนบ `&prompt=login&reason=idle_timeout` เมื่อกดปุ่ม SSO หลัง Idle Timeout เพื่อส่งให้ทีม Dev ระบบลูกอัปเดตภายหลัง
     - อัปเดต `CURRENT_SPOKE_FRAMEWORK_VERSION = "2.17.0"`, Starter Kit, UI `/applications` (ป้าย + Changelog `v2.17.0`), และเอกสารพิมพ์เขียว `docs/blueprint/02`–`05` (+ mirror ใน `backend/`)
   - **4. การตรวจสอบ (Verification):** Backend Pytest **138/138 passed** (รวม `test_sso_idle_timeout_security.py` + `test_ad_sync_safety.py` + `test_daily_email_digest.py`), Frontend TypeScript `npx tsc --noEmit` **0 errors**, `npm run build` ผ่านเรียบร้อย
0q. **Allow Approved Local Accounts in Seamless SSO Authorize (Sprint 79):**
   - **แก้ไขบั๊ก `authorize_seamless` บล็อกบัญชี Local Account (`backend/app/api/v1/oauth.py`):**
     - เดิม `POST /api/v1/oauth/authorize/seamless` ตรวจสอบ `if ident and not ident.is_active_in_ad:` โดยไม่ได้ยกเว้นบัญชี `LOCAL_ACCOUNT` ทำให้ผู้ใช้ที่ไม่ใช่ AD (`is_active_in_ad = False`, `exception_type = "LOCAL_ACCOUNT"`) ถูกล็อกด้วย HTTP 403 เมื่อกดเปิดแอปแบบ Seamless SSO จาก `/portal`
     - แก้ไขให้ยกเว้น `LOCAL_ACCOUNT` / approved non-AD accounts (`SERVICE_ACCOUNT`, `EXTERNAL_VENDOR`, `SYSTEM_ACCOUNT`) โดยยังคงบังคับ `hr_status == "RESIGNED"` Guard (403) และ `AppAccountMapping.is_active_in_app == True` Guard (403) อย่างเคร่งครัด
   - **การทดสอบ:** เพิ่ม `test_local_account_seamless_sso_authorize_allowed_while_disabled_ad_blocked` ใน `backend/tests/test_local_portal_account.py` — Backend Pytest **132/132 passed**
0p. **Multi-Account Spoke Sync Flapping Fix & 04:00 Scheduler Duplicate Guard (Sprint 78):**
   - **1. แก้บั๊ก 2 บัญชีภายใต้คนเดียวกันใน Spoke เดียวกันเขียนทับสถานะสลับไปมา (`scheduler.py`, `agent.py`):**
     - **สาเหตุ:** เช่นกรณี SAP B1 มีทั้ง `Tanasit.C` (Disabled) และ `Tanasit.Ch` (Active) ซึ่งแชร์ Email/Full Name ของ `MasterIdentity` เดียวกัน โค้ดเดิมใน `persist_spoke_inventory` และ `handle_agent_heartbeat` ค้นหา `AppAccountMapping` ด้วย `or_(app_username, identity_id)` และยุบเหลือแถวเดียว ทำให้ในรอบซิงก์เดียว `Tanasit.C` ทับเป็น `DISABLED` แล้ว `Tanasit.Ch` ทับกลับเป็น `ACTIVE` เกิด Log `SPOKE_STATUS_CHANGED` สลับกันทุกวัน
     - **การแก้ไข:** จับคู่ `AppAccountMapping` ด้วย `(application_id, lower(app_username))` ก่อนเสมอ และอนุญาตให้ตกมาหา `identity_id` เฉพาะกรณี Mapping เดิมไม่อยู่ใน `live_usernames` ของรอบซิงก์เดียวกัน (รวมถึงไม่ลบ Mapping อื่นของคนเดียวกันที่ยังมีตัวตนอยู่ใน `live_usernames`) พร้อมเรียก `db.flush()` ทันทีเมื่อสร้าง Mapping ใหม่
   - **2. แก้บั๊กรอบซิงก์ 04:00 น. รันซ้ำ 2 ครั้งภายในนาทีเดียวกัน (`scheduler.py`):**
     - **สาเหตุ:** `execute_sync_all` ไม่ได้สร้าง `sync_schedule` หากยังไม่มีใน `system_settings` และไม่ได้เรียก `flag_modified(setting, "setting_value")` หลังอัปเดต `last_run_date` ทำให้ Worker loop (15s) ตรวจไม่พบ `last_run_date == today_str` และรันซ้ำ
     - **การแก้ไข:** สร้าง/อัปเดต `sync_schedule` พร้อม `flag_modified` และเพิ่ม `last_sync_run_date` Guard ใน `run_scheduler_worker`
   - **3. การทดสอบ & เอกสาร:** เพิ่ม `test_multi_account_same_identity_in_same_spoke_does_not_flap` และ `test_execute_sync_all_creates_and_persists_last_run_date` ใน `backend/tests/test_ad_sync_safety.py`, อัปเดต `docs/blueprint/05-decisions-and-gotchas.md` (พร้อม mirror) — Backend Pytest **131/131 passed**
0o. **HR Resignation Watchtower (Humansoft Excel / Auto SSO+Spoke Block) & Daily Morning Digest 24h Changes Upgrade (Sprint 77):**
   - **1. HR Resignation Watchtower (`hr_offboarding.py`, `hr_offboarding_service.py`, `identity.py`, `initial_data.py`):**
     - ขยายตาราง `master_identities` เพิ่ม `full_name_th`, `hr_status` (`ACTIVE`/`RESIGNED_PENDING`/`RESIGNED`), `resignation_date`, `hr_blocked_at`, `hr_source`, `hr_notes` และสร้างตาราง `hr_resignation_batches` กับ `hr_resignation_records` พร้อม Safe Auto-Migration
     - สร้างตัวอ่านไฟล์ `.xlsx`/`.csv` จาก **Humansoft** (`openpyxl`) แบบ **ไม่สนลำดับคอลัมน์ (Order-Independent)** พร้อม Auto-Detect หัวตาราง, จำ Template คอลัมน์, ตัดคำนำหน้าไทย (`นาย`/`นาง`/`นางสาว`/`น.ส.`/`ว่าที่ ร.ต.`), และแปลงวันที่ พ.ศ.↔ค.ศ. อัตโนมัติ
     - **4-Tier Confidence Matcher:** จับคู่ 100% จาก `employee_id` หรือ `full_name_th` (เท่านั้นจึงจะ Auto-Block), แนะนำ Top 3 ผู้ต้องสงสัยเมื่อ `<100%` (`NEEDS_REVIEW` + จำชื่อไทยถาวรเมื่อ Admin ผูกบัญชี), รองรับ Master Seed เติมชื่อไทย/รหัสพนักงานโดยไม่ปิดบัญชีใดๆ
     - **Auto-Block SSO + Force Spoke + Safety Circuit Breaker:** เมื่อ Match 100% และถึง/เลยวันลาออก ระบบปิด `AdminUser.is_active`, เพิกถอน Web Push, ตั้ง `hr_status="RESIGNED"`, Force `deprovision()` ทุก Spoke ที่เกี่ยวข้อง (Mode A + Mode C `DISABLE_USER` Queue + CIAM Authority Lock `HR_OFFBOARDING`), ส่ง Telegram + Web Push Alert, และคิววันลาออกอนาคตให้ Scheduler ตรวจทุก 5 นาที พร้อม Mass-Block Circuit Breaker (≥ 10 คน และ ≥ 10%)
     - **Hard Guards ข้ามจุดเข้าใช้งาน:** ปิดช่องโหว่ใน `auth.py`, `oidc_service.py`, `oauth.py` (ทั้ง session/launch/rdp พร้อมป้องกัน Bearer token ของผู้ลาออกตกเป็น anonymous), `deps.py`, และ `scheduler.py` (`_sync_admin_user_status_from_ad` ห้ามกู้คืนสิทธิ์ผู้ที่ `hr_status == "RESIGNED"` แม้ AD ยังเปิด), พร้อมตรวจจับ **`HR_GHOST`** ใน `reconciliation.py` และ `directory.py`
   - **2. อัปเกรด Daily Morning Digest Email & Sync Audit Trail (`scheduler.py`, `daily_digest_service.py`):**
     - เพิ่มการบันทึก Audit Log รายบัญชีระหว่างการซิงก์ AD และ Spoke (`AD_ACCOUNT_DISCOVERED`, `AD_ACCOUNT_ENABLED`, `AD_ACCOUNT_DISABLED`, `SPOKE_ACCOUNT_DISCOVERED`)
     - อัปเกรด `collect_daily_digest_metrics` และ `render_daily_digest_html` ให้สรุปทุกการเปลี่ยนแปลงบัญชีในรอบ 24 ชม. (ตั้งแต่เมื่อวานจนถึงรอบซิงก์ 04:00 น.) แยก 4 กลุ่ม (`สร้างบัญชีใหม่`, `ปิดใช้งาน/ลาออก`, `เปิดใช้งานคืน`, `ควบคุมสิทธิ์`) พร้อมตารางรายละเอียดและแยก **`HR_GHOST` vs `AD_GHOST`**
   - **3. Frontend HR Watchtower UI (`HrResignationPanel.tsx`, `offboarding/page.tsx`, `directory/page.tsx`, `lib/api.ts`):**
     - เพิ่มแท็บ **"ตรวจสอบพนักงานลาออก (HR / Humansoft Excel)"** บน `/offboarding` (รองรับ Deep-Link `?tab=hr`) ครบทั้ง Preview + Override คอลัมน์, Inline Linker, Watchlist (`HR-Ghost`), Master Seed, ประวัติ Batch & ตั้งค่า Guardrail และแสดงชื่อไทย + ป้าย `🚨 HR ลาออก` / `⏳ รอลาออก` ใน `/directory`
   - **4. การตรวจสอบ (Verification):** Backend Pytest **129/129 passed** (`test_hr_offboarding.py` + `test_daily_email_digest.py`), Frontend TypeScript `npx tsc --noEmit` **0 errors**, `npm run build` ผ่านเรียบร้อย
0n. **Mobile Responsive Login, OIDC Authorize/Logout & SSO App Portal (Sprint 76):**
   - **1. Global Viewport & Mobile Scrollbar (`layout.tsx`, `globals.css`):**
     - กำหนด `viewport` export (`width: "device-width"`, `initialScale: 1`, `viewportFit: "cover"`) รองรับหน้าจอมือถือและ Safe Area (iPhone Notch / Home Indicator) พร้อมคลาส `.scrollbar-none` สำหรับแถบกรองหมวดหมู่แนวนอนบน `/portal`
   - **2. หน้าเข้าสู่ระบบ `/login` (`frontend/src/app/login/page.tsx`):**
     - ปรับความสูง `min-h-[100dvh]`, เพิ่มป้ายแบรนด์บนมือถือ (`Window Asia Single Sign-On`), กรอบการ์ดบนจอเล็ก, ตั้งขนาดฟอนต์ Input เป็น `text-base sm:text-sm` (16px บนมือถือเพื่อป้องกัน iOS Safari Auto-Zoom), เพิ่ม Touch Target 44–48px ให้ปุ่ม Eye Toggle และ Submit, ปิด Auto-Focus บนมือถือไม่ให้คีย์บอร์ดเด้งบังหน้าจอ, และปรับ Modals (`showHelpModal`, `showQrModal`) + ปุ่มลอยติดต่อ IT Support ให้รองรับ Safe Area
   - **3. หน้า OIDC SSO Authorize & Logout (`/oauth/authorize`, `/oauth/logout`):**
     - ปรับ Layout เป็น `min-h-[100dvh]` + Safe Area Padding, จัด Label + Hint ให้ Wrap ได้บนจอแคบ (360px), เพิ่ม `text-base sm:text-sm` + `autoCapitalize="none"` + Touch Target 44–48px, และปรับ Error Card/Client ID/Redirect URI (`break-all`) + ปุ่มย้อนกลับ/สลับบัญชีให้วางซ้อนลงตัวบนมือถือ
   - **4. หน้า SSO App Portal (`/portal`, `/portal/callback`, `NotificationBell.tsx`):**
     - **Portal Header:** ปรับ Header บนมือถือให้กระชับ (`h-14 sm:h-16`) ไม่ล้นจอโดยซ่อนข้อความยาวใน User Chip บนจอมือถือ (เพราะแสดงชื่อใน Greeting Bar ด้านล่างแล้ว) และย้าย Session Timer + แผนก มาแสดงในแถบ Badge ใต้คำทักทายบนมือถือ (`md:hidden`) พร้อมขยายกล่อง Search (`text-base sm:text-xs`), ซ่อนไอคอน Drag Handle บนมือถือ, และทำปุ่มเปิดระบบ/Modal เปลี่ยนรหัสผ่านให้มีขนาดกดง่ายอย่างน้อย 44px
     - **NotificationBell & Callback:** ปรับ Dropdown `NotificationBell` บนมือถือให้จำกัดความสูง `max-h-[calc(100dvh-5rem)]` และปรับหน้า `/portal/callback` ให้ Break URL/Claims ได้ถูกต้องและวางปุ่มเรียงแนวตั้งบนมือถือ
   - **5. การตรวจสอบ (Verification):** Frontend TypeScript `npx tsc --noEmit` **0 errors**, `npm run build` ผ่านเรียบร้อย, Backend Pytest **125/125 passed**
0m. **AD Null-Status Fix, Mass-Disable Circuit Breaker & Unified 04:00/Manual Sync Pipeline (Sprint 75):**
   - **1. แก้บั๊ก AD Gateway ตีความ `Enabled: null` เป็น `false` (สาเหตุที่ 193/210 บัญชีขึ้นปิดใช้งานและบัญชีผีพุ่งเป็น 177):**
     - `ciam-extension.js`: เพิ่ม `userAccountControl` ในคำสั่ง PowerShell `Get-ADUser` และเพิ่ม `resolveAdActive(u)` (ตรวจสอบ boolean/string → Bit 2 `ACCOUNTDISABLE` ของ `userAccountControl` → คืน `null` เมื่ออ่านค่าไม่ได้ แทน `!!null === false`)
     - `backend/app/connectors/ad_proxy.py`: เพิ่ม `_parse_ad_active_status(u)` ไม่แปลง `None`/ค่าว่าง เป็น `False`, รองรับ `userAccountControl` Fallback และติดธง `status_unknown` เพื่อรักษาสถานะเดิมใน DB หาก AD Agent อ่าน Attribute ไม่ได้
   - **2. AD Mass-Disable Circuit Breaker & `AdminUser` Auto-Recovery (`backend/app/services/scheduler.py`):**
     - เพิ่ม `AdMassDisableBlockedError` ตรวจจับหากรอบซิงก์ AD พบการเปลี่ยน Active → Inactive พร้อมกัน >= 15 บัญชี และ >= 30% ของบัญชี AD ที่ Active อยู่: **ระงับการเขียนทับ DB ทันที**, บันทึก Audit Log `AD_SYNC_MASS_DISABLE_BLOCKED`, และส่ง Admin Web Push แจ้งเตือน
     - อัปเกรด `_sync_admin_user_status_from_ad`: ปิด `AdminUser` เมื่อ AD ปิด และ **กู้คืน `AdminUser.is_active = True` อัตโนมัติ** เมื่อ AD กลับมา Active, พร้อม `recalculate_all_mapping_discrepancies` และ `_reconcile_canonical_ad_identities` หลังซิงก์ AD ทุกครั้ง
   - **3. รวม Pipeline การ Sync 04:00 น. และ Manual Sync ให้เป็นหนึ่งเดียว (100% Parity):**
     - เพิ่ม `sync_single_application(app, db, actor_username, client_ip)` และปรับ `execute_sync_all` ให้เรียงลำดับ **AD (1st) → M365 (2nd) → Spokes** รวมถึงส่ง Mode C (`SSO_ONLY`) ผ่าน `sync_single_application` เช่นเดียวกัน
     - ปรับ Manual Sync Endpoints ทั้งหมด (`POST /applications/sync-all`, `POST /applications/{id}/sync`, `POST /directory/sync-ad`) ให้เรียกใช้ `sync_single_application` / `execute_sync_all` เดียวกันกับรอบ 04:00 น. 100% (HTTP `409 Conflict` เมื่อ Circuit Breaker ทำงาน)
   - **4. เอกสารและการทดสอบ:**
     - อัปเดต `docs/blueprint/02-business-flows.md` และ `03-functions-catalog.md` (พร้อมสำเนาใน `backend/docs/blueprint/`), เพิ่ม `backend/tests/test_ad_sync_safety.py` — Backend Pytest ผ่านครบ **125/125 tests (100%)**
   - **5. สรุปสาเหตุฝั่ง Windows Domain Controller ที่ยืนยันแล้ว (03/12/2026 Incident RCA & Fix):**
     - Task Scheduler `NodeJS_Applicaiton` (`C:\ADSyncAgent\`) ติ๊กช่อง **`Do not store password. The task will only have access to local computer resources.`** ไว้ ทำให้เมื่อ `node.exe` รีสตาร์ท (`02/12/2026 13:23:02`) Windows ใช้ **S4U Token** (ไม่มี Kerberos/Domain credential) ส่งผลให้ `Get-ADUser` ผ่าน ADWS คืน `Enabled = $null` / `userAccountControl = $null` สำหรับทุก OU นอกเหนือจาก `OU=IT` (193 บัญชี) และโค้ดเดิม `Boolean(u.Enabled)` แปลง `null` เป็น `false`
     - วิธีแก้ถาวรบน DC: เอาติ๊ก `Do not store password` ออก (หรือเปลี่ยน User เป็น `SYSTEM`), รีสตาร์ท `node.exe` ผ่าน Task Scheduler, และแก้ `C:\ADSyncAgent\ciam-extension.js` เป็น `is_active: typeof u.Enabled === 'boolean' ? u.Enabled : null,`
0l. **Window Asia Enterprise Dev Starter Kit & One-Click ZIP Distribution (Sprint 74):**
   - **1. ชุดมาตรฐานองค์กรสำหรับทุกทีม Dev (`starter-kit/` + Mirror `backend/starter-kit/` + Mount `./starter-kit:/app/starter-kit:ro`):**
     - `README.md` (คู่มือเริ่มต้น 5 นาทีสำหรับ Greenfield & Brownfield), `AGENTS_TEMPLATE.md` (กฎเหล็ก AI ประจำ Repo), `GREENFIELD_PROMPT.md` (Prompt เริ่มโปรเจกต์ใหม่), `BROWNFIELD_AUDIT_PROMPT.md` (Prompt สแกนสร้าง Blueprint + Gap Analysis โปรเจกต์เดิม), `GO_LIVE_CHECKLIST.md`, `.github/PULL_REQUEST_TEMPLATE.md`, และเทมเพลต `docs/blueprint/01`–`05` (Zero Secrets)
   - **2. Backend API & ZIP Distribution (`backend/app/api/v1/blueprint.py`):**
     - เพิ่ม `GET /api/v1/system/blueprint/starter-kit` (Manifest JSON) และ `GET /api/v1/system/blueprint/starter-kit/download` (แพ็ก ZIP `WindowAsia_Enterprise_Dev_Starter_Kit_v2.16.0.zip` รวม `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`) บังคับสิทธิ์ Admin/Auditor พร้อมบันทึก Audit Log `EXPORT_STARTER_KIT` + Client IP
   - **3. Frontend UI (`frontend/src/lib/api.ts`, `settings/blueprint/page.tsx`, `applications/page.tsx`):**
     - เพิ่มปุ่ม **`📦 Dev Starter Kit (.zip)`** บนหน้า `/applications` และ `/settings/blueprint` พร้อมอัปเกรด Modal ใน `/settings/blueprint` ให้สลับแท็บอ่าน/คัดลอกทุกไฟล์ใน Starter Kit ได้ทันที
   - **4. การทดสอบ (Tests & Verification):**
     - อัปเดต `docs/blueprint/03-functions-catalog.md` และ `backend/tests/test_blueprint.py` (`test_starter_kit_manifest_and_zip_download_admin`, ตรวจ Zero Secrets ใน `starter-kit/`) — Backend Pytest ผ่านครบ **121/121 tests (100%)** และ Frontend TypeScript `npx tsc --noEmit` **0 errors**
0k. **Clock-Skew-Proof Bot Timing Guard & Admin-Only System Blueprint Standard (Sprint 73):**
   - **1. แก้บั๊ก Login Layer 3 Timing Guard (Clock Skew & Google Password Manager):**
     - `backend/app/core/bot_defense.py`, `backend/app/schemas/auth.py`, `backend/app/api/v1/auth.py`: เพิ่ม `create_login_challenge`, `verify_login_challenge`, และ Endpoint `GET /api/v1/auth/login-challenge` (`Cache-Control: no-store`) ออก Token HMAC-SHA256 ประทับเวลาฝั่ง Server เพื่อให้ `POST /api/v1/auth/login` คำนวณเฉพาะส่วนต่างเวลาฝั่ง Server (`>= 350ms`, `<= 24h`) พร้อม Fallback `client_elapsed_ms` (Monotonic timer) และ Header `X-Challenge-Expired: 1` (แก้ปัญหา `UnboundLocalError` ของ `settings` ใน `login()` เรียบร้อย)
     - `frontend/src/lib/api.ts` & `frontend/src/app/login/page.tsx`: ดึง `login_challenge` เมื่อเปิดหน้า `/login`, ใช้ `performance.now()` Fallback, รีเฟรช Challenge อัตโนมัติเมื่อหมดอายุ, และเพิ่ม `id`/`name`/`autoComplete="username"` / `"current-password"` ในช่องจริงเพื่อรองรับ Google Password Manager
   - **2. Admin-Only Application Blueprint Docs-as-Code & System Settings Page:**
     - `docs/blueprint/*.md` (และ mirror ใน `backend/docs/blueprint/*.md` + Mount `./docs:/app/docs:ro` ใน `docker-compose.yml`): จัดทำเอกสารพิมพ์เขียวมาตรฐาน 5 หมวด (`01-architecture.md` ถึง `05-decisions-and-gotchas.md`) พร้อม Mermaid Diagrams และกฎ Zero Secrets
     - `backend/app/api/v1/blueprint.py` & `main.py`: เปิด API `GET /api/v1/system/blueprint` และ `/export` บังคับสิทธิ์เฉพาะ `SUPER_ADMIN`, `ADMIN`, `AUDITOR` (Role อื่นตอบ `403`) พร้อมบันทึก Audit Log + Client IP (`VIEW_SYSTEM_BLUEPRINT`, `EXPORT_SYSTEM_BLUEPRINT`)
     - `frontend/src/components/blueprint/BlueprintMarkdownViewer.tsx`, `frontend/src/app/settings/blueprint/page.tsx`, `frontend/src/app/settings/page.tsx`: สร้างหน้า System Blueprint ใน System Settings แสดง Markdown + Mermaid v11, ค้นหา, Export `.md`, พิมพ์/PDF, ปุ่มทางเข้าเฉพาะ Admin/Auditor และ Modal แจกกฎ `AGENTS.md` + Prompt ให้ AI ของทีม Dev ระบบลูก
   - **3. อัปเกรดสเปกกลาง Spoke Specification เป็น `v2.16.0` และกฎ `AGENTS.md`:**
     - ปรับหมวด F (F.4/F.5) ให้ใช้ Server-Signed HMAC Challenge, เพิ่ม **หมวด I (ข้อ 15)** มาตรฐาน In-App System Blueprint, อัปเดต `CURRENT_SPOKE_FRAMEWORK_VERSION = "2.16.0"`, ปรับ UI `/applications`, และเพิ่มกฎ "No Doc, No Done" ใน `AGENTS.md`
   - **4. การทดสอบ (Tests & Verification):**
     - อัปเดต `backend/tests/test_bot_defense.py`, `backend/tests/test_local_portal_account.py` และเพิ่ม `backend/tests/test_blueprint.py` — Backend Pytest ผ่านครบ **120/120 tests (100%)** และ Frontend TypeScript `npx tsc --noEmit` **0 errors**
0j. **Enterprise PWA + Web Push Notification Prototype (Sprint 72):**
   - **1. สถาปัตยกรรม Web Push มาตรฐาน RFC 8291 (`aes128gcm`) & RFC 8292 (VAPID ES256) แบบ Zero Extra Dependencies:**
     - `backend/app/models/web_push.py` & `initial_data.py`: เพิ่มตาราง `web_push_subscriptions` (รองรับหลายอุปกรณ์ต่อ 1 ผู้ใช้) และ `in_app_notifications` (กล่อง Notification Inbox) พร้อม Auto-generate กุญแจ VAPID ECDSA P-256 เก็บใน `system_settings` (`web_push_config`) โดยไม่ต้องแก้ `.env`
     - `backend/app/services/web_push_service.py`: เข้ารหัส Payload ด้วย ECDH P-256 + HKDF-SHA256 + AES-128-GCM และเซ็น VAPID JWT ด้วย ES256 โดยใช้ `cryptography` และ `httpx` ที่มีอยู่แล้ว, Auto-prune subscription ที่ตอบ HTTP `404`/`410`, คัดกรองบัญชีที่ถูกปิดใช้งาน (`is_active == False`), และเพิกถอน Push Subscription อัตโนมัติเมื่อกด Offboard (`deprovisioning.py`)
     - `backend/app/api/v1/web_push.py` & `main.py`: เปิด API `/api/v1/notifications/*` (`GET /vapid-public-key`, `POST/GET/DELETE /subscriptions`, `POST /test-self`, `GET /inbox`, `POST /inbox/{id}/read`, `POST /inbox/read-all`, `GET/PUT /config`, `POST /broadcast`)
   - **2. เชื่อมต่อระบบแจ้งเตือนแบบ Hybrid ร่วมกับ Telegram และ Daily Digest (`telegram_service.py`, `daily_digest_service.py`):**
     - ส่ง Web Push + บันทึก Notification Inbox อัตโนมัติสำหรับเหตุการณ์ AD Gateway ล่ม/กู้คืน, SAP B1 (ERP) ล่ม/กู้คืน, สรุปบัญชีผี Daily Digest (พร้อม Deep-Link ไป `/directory?ghostOnly=true`), และรายงาน Health 4 ชม. (เลือกเปิด/ปิดรายเหตุการณ์ได้จาก `/settings`)
   - **3. Frontend PWA, Push-Only Service Worker & UI (`manifest.webmanifest`, `sw.js`, `layout.tsx`, `next.config.ts`, `webPush.ts`, `NotificationBell.tsx`):**
     - เพิ่ม `manifest.webmanifest`, `frontend/public/icons/` (ไอคอนแอป CIAM โล่ + สายฟ้า SSO + คำว่า `CIAM` ขนาดมาตรฐาน `apple-touch-icon.png` 180×180, `192x192`, `512x512`, `maskable`, และ `favicon-32x32`), และ `sw.js` แบบ **Push-Only (ไม่แคช `/api/*`, `/oauth/*`, `/login`)** พร้อม Header `Cache-Control: no-cache` และ `Service-Worker-Allowed: /` เพื่อความปลอดภัยกับ OIDC PKCE
     - สร้างไลบรารี `frontend/src/lib/webPush.ts` และ Component `NotificationBell.tsx` (กระดิ่งแจ้งเตือน + กล่อง Inbox + ปุ่มเปิดรับ/ทดสอบบนอุปกรณ์นี้ + คำแนะนำ iOS Safari Add to Home Screen) ติดตั้งในทั้ง `Header.tsx` และ `portal/page.tsx` (รองรับ Light & Dark mode) และเพิ่มแผงควบคุม PWA Web Push & Broadcast ใน `settings/page.tsx`
   - **4. การทดสอบ (Tests & Verification):**
     - เพิ่ม `backend/tests/test_web_push.py` ทดสอบ Cryptographic Round-trip RFC 8291, VAPID ES256 Signature Verification RFC 8292, Subscription/Inbox/Broadcast API, Disabled & HTTP 410 Pruning, และ Audit Log IP — Backend Pytest ผ่านครบ **115/115 tests (100%)** และ Frontend TypeScript `npx tsc --noEmit` **0 errors**
0i. **Connected Applications Category Tabs, Distinct Card Frames & Dashboard-to-Directory Ghost Account Drill-Down (Sprint 71):**
   - **1. เพิ่ม Tab Menu และแยกกรอบสีการ์ดบนหน้าระบบเชื่อมต่อ (`frontend/src/app/applications/page.tsx`):**
     - เพิ่มฟังก์ชัน `isDirectInfraApp(app)` แยกระบบ **SSO Spoke Apps** (เช่น IRM, QMS, QOL, MTPulse, PettyCash) ออกจาก **Native Infra Connector** (`AD_PROXY`, `SAP_B1`, `M365`, `PFSENSE`, `RDP`)
     - เพิ่มแถบ Tab Menu ด้านบน Grid: **`ทั้งหมด`** (`all`), **`ระบบ SSO (Spoke Apps)`** (`sso`), และ **`Native Infra Connector`** (`infra`) พร้อมตัวนับจำนวนระบบในแต่ละหมวด และ Legend แสดงความหมายสีกรอบ
     - ปรับสีกรอบและไอคอนการ์ดให้แยกชัดเจน: **SSO Spoke** ใช้กรอบสีน้ำเงิน (`border-blue-400` / ไอคอน `<Zap>` สีฟ้า-น้ำเงิน) และ **Native Infra Connector** ใช้กรอบสีส้มอำพัน (`border-amber-400` พื้นหลัง `bg-amber-50/30` / ไอคอน `<Server>` และป้าย Connector สีส้มอำพัน)
   - **2. แก้ไขการกดดู Account ผีจากหน้า Dashboard ไปหน้าทะเบียนผู้ใช้ (`frontend/src/app/page.tsx`, `frontend/src/app/directory/page.tsx`):**
     - **หน้า Dashboard (`page.tsx`):** ทำให้การ์ด KPI 4 (`บัญชีผี / Local Account เสี่ยง`) คลิกได้ทั้งใบไปที่ `/directory?ghostOnly=true`
     - **หน้าทะเบียนผู้ใช้ (`directory/page.tsx`):** เพิ่มการอ่าน `useSearchParams()` ภายใต้ `<Suspense>` (`ghostOnly` / `has_ghost`, `app_code`, `status`, `search`) โดยให้ Query Parameter จาก URL มีลำดับความสำคัญเหนือค่าฟิลเตอร์ที่ค้างอยู่ใน `localStorage` (เช่น `ciam_dir_app="pettycash"`, `ciam_dir_status="active"`) และตั้งค่า `statusFilter="all"`, `appFilter=""`, `ghostOnly=true` อัตโนมัติเมื่อเปิดจากลิงก์บัญชีผีของ Dashboard
   - **3. ปรับเกณฑ์ Ghost Account ระหว่าง Dashboard และ Directory ให้ตรงกัน 100% (`backend/app/api/v1/directory.py`, `backend/app/services/reconciliation.py`):**
     - `directory.py` (`list_users`): ยกเว้นตัวกรอง `status` เมื่อ `has_ghost=true` เพื่อไม่ให้สถานะค้างตัดบัญชีที่ AD Inactive ออก, เพิ่ม `"sale"` ใน `corporate_keywords`, และคำนวณ `has_discrepancy` โดยตรวจระดับ Mapping (`has_unapproved_active_spoke`) แทนการถูกข้อยกเว้นของระบบอื่นมากลบ
     - `reconciliation.py` (`find_account_discrepancies`): ยกเว้นบัญชีร้านสาขา (`is_shop_acc`) และบัญชี `LOCAL_ACCOUNT` ให้สอดคล้องกับ `directory.py`
     - เพิ่ม Unit Test `test_ghost_account_parity_between_reconciliation_and_directory` ใน `backend/tests/test_identity_linking_exception.py` — Backend Pytest ผ่านครบ **111/111 tests (100%)** และ Frontend TypeScript `npx tsc --noEmit` **0 errors**
0h. **Disabled Account Email/Telegram Exclusion, Non-Routable `@ciam.local` Block & SAP B1 Periodic Telegram Health Report (Sprint 70):**
   - **1. ตรวจสอบและป้องกันการส่งเมลจาก/ถึงบัญชีที่ถูก Disable (`daily_digest_service.py`, `deprovisioning.py`, `directory.py`, `scheduler.py`):**
     - `notify_admins_enabled` จำกัดเฉพาะบทบาทผู้ดูแลระบบ (`ADMIN_NOTIFICATION_ROLES = {"SUPER_ADMIN", "ADMIN", "IT_HELPDESK", "AUDITOR"}`) ไม่ส่งอัตโนมัติไปยังบัญชี `PORTAL_USER`
     - เพิ่ม `is_identity_effectively_active` และ `is_email_account_disabled` ตรวจสอบทั้ง **ผู้ส่ง (`from_email`, `smtp_user`)** และ **ผู้รับ (`recipients`, `custom_recipients`, `admins`)** โดยเช็กสถานะ `AdminUser.is_active`, `MasterIdentity.is_active_in_ad`, และ M365 `AppAccountMapping.is_active_in_app` (ยังคงอนุญาตอีเมลกลุ่มกลางที่ไม่ได้ผูกกับบัญชีรายบุคคล) พร้อมบันทึกรายการที่ถูกคัดออกใน `skipped_recipients` ใน Audit Log
     - ซิงก์ `AdminUser.is_active = False` อัตโนมัติเมื่อกด Offboard (`deprovisioning.py`), Toggle สถานะบัญชี AD (`directory.py`), หรือ AD Sync พบว่าบัญชีถูกปิด/ถอดออกจาก AD (`scheduler.py`)
     - ปรับ `telegram_service.py` (`_get_active_admin_telegram_ids`) ให้ส่งแจ้งเตือน Telegram เฉพาะ Admin ที่ยัง Active ทั้งใน CIAM และ Identity หลักเท่านั้น
   - **2. วิเคราะห์และแก้ไขปัญหาส่งอีเมล `test.1@ciam.local` (`provisioning.py`, `directory.py`, `daily_digest_service.py`, `initial_data.py`):**
     - **สาเหตุ:** เมื่อสร้าง Local Account (เช่น `Test.1`) โดยไม่ระบุอีเมล เดิม `provisioning.py` (บรรทัด 69) และ `directory.py` (บรรทัด 1289) สร้างอีเมลปลอม `f"{username.lower()}@ciam.local"` ลงใน `AdminUser.email` (`role="PORTAL_USER"`) และ `daily_digest_service.py` ดึง `AdminUser` ทุกคนที่ `is_active == True` โดยไม่กรอง Role หรือโดเมนท้องถิ่น ทำให้ `test.1@ciam.local` ถูกส่งออกไป
     - **การแก้ไข:** หยุดสร้างอีเมล `@ciam.local` (ตั้งเป็น `None` หากไม่มีอีเมลจริงที่ส่งได้), เพิ่ม `is_deliverable_email_domain` ป้องกันทั้งใน `_clean_recipient_list`, `filter_deliverable_active_recipients`, `send_daily_digest_email` และระดับ `_send_smtp_sync` (บล็อก `.local`, `.localhost`, `.internal`, `.invalid`, `.test`, `.example`, `.localdomain`, `.lan`, `.home`, `.corp`, `ciam.local`, `wa.local`), และเพิ่ม Auto-heal ใน `initial_data.py` ล้างอีเมล `@ciam.local`/โดเมนท้องถิ่นออกจาก `AdminUser`, `MasterIdentity`, และ `daily_email_digest_schedule.recipients` ตอน Startup
   - **3. เพิ่มสถานะ SAP Business One ในการแจ้งเตือน Telegram ตามรอบ 4 ชั่วโมง และ Live Health UI (`telegram_service.py`, `api.ts`, `settings/page.tsx`, `AdminProfileModal.tsx`):**
     - `check_full_system_health` ตรวจสอบสถานะ `SapB1Connector.health_check()` (ผ่าน `_build_sap_b1_connector`) คืนค่า `sap_b1` และนำมารวมคำนวณ `all_healthy` (เมื่อ `sap_status_monitor.enabled` เปิดใช้งาน)
     - `send_health_report` เพิ่มหัวข้อ **3. SAP Business One (ERP Service Layer)** แสดงสถานะ `ONLINE`/`OFFLINE`, URL, Latency (`ms`), และรายละเอียดแบบ HTML-escaped และอัปเดตหน้า `/settings` กับ `AdminProfileModal.tsx` ให้แสดงสถานะ SAP B1 แบบ Real-Time
   - **4. การทดสอบ (Tests & Verification):**
     - เพิ่มการ Mock `SapB1Connector.health_check` ใน `backend/tests/conftest.py` และเพิ่ม 5 Unit Tests ใหม่ใน `test_daily_email_digest.py` และ `test_sap_b1_monitor.py` — Backend Pytest ผ่านครบ **110/110 tests (100%)** และ Frontend TypeScript `npx tsc --noEmit` **0 errors**
0g. **Spoke UI Cleanup & Native Infra Classification (Sprint 69):**
   - **1. ปรับปรุงการแสดงผล Framework Version บน Spoke Cards:**
     - แก้ไข Backend `agent.py`: ตัด Fallback `payload.app_version` ออก ให้รับเฉพาะ `framework_version` หรือ `spec_version` ป้องกัน MTPulse ส่ง app version 2.15 มาทับ Spoke Framework Version
     - ปรับ `CURRENT_SPOKE_FRAMEWORK_VERSION = "2.15.0"` ใน `schemas/application.py` และ `tests/test_local_portal_account.py`
     - ปรับ Frontend Badge: หากตรงกับ Final Framework (`2.15` หรือ `2.15.0`) แสดงเลข `v{version}` สีเขียว, หากต่ำกว่าหรือแตกต่างแสดงเลขสีแดง, หากไม่มีแสดง `ยังไม่ระบุ` สีเทา, และหากเป็น Native Infra แสดง `🛠️ Native Infra Connector` ตัดข้อความแนะนำยาวทั้งหมด
   - **2. ลบแถว Idle Timeout ออกจากการ์ด Spoke:**
     - ลบแถวแสดง `Idle Timeout: 30 นาที` ออกจากการ์ดหน้า `/applications` ไม่ให้แสดงข้อมูลสับสนกับระบบที่ไม่รองรับหรือยังไม่ได้พัฒนา
   - **3. จำแนก Native Infra Connector อย่างชัดเจน:**
     - แยกแยะระบบ Direct Infra (SAP B1, AD, M365, pfSense HO/FAC, RDP):
       - แถว Single Sign-On: แสดง `🛠️ Direct Inventory Sync` แทน `✕ Disabled (ปิด SSO)`
       - แถวนโยบายเครือข่าย: แสดง `🛠️ เฉพาะระบบ (Backend Sync)` แทน `เข้าได้ทุกที่ (Anywhere)`
   - **4. คุณภาพและการทดสอบ:**
     - Backend Pytest: 105/105 passed (100%), Frontend TypeScript: 0 errors
   - **5. กฎ Single Source of Truth และงานค้างต่อรอบหน้า (Pending):**
     - **กฎเหล็ก Single Source of Truth:** ข้อมูลสถานะ/ค่าคอนฟิกของระบบลูกที่แสดงใน CIAM ต้องมาจากค่าจริงที่ Spoke รายงานผ่าน API/Agent/Sync เท่านั้น ห้ามนำค่า Default ใน DB ของ CIAM มาแสดงเป็นค่าของ Spoke และห้ามสร้างช่องตั้งค่าใน CIAM หากยังไม่มีกลไกสั่ง Push/Enforce ลง Spoke จริง
     - **จุดค้าง (Pending Edit Modal Cleanup):** หน้าต่าง **ตั้งค่าเชื่อมต่อ (Edit Modal)** ใน `frontend/src/app/applications/page.tsx` (บรรทัด 1161–1180) ยังมีช่องกรอก `Idle Timeout (นาที)` ค้างอยู่ ซึ่งปัจจุบันบันทึกแค่ใน DB ของ CIAM ยังไม่ได้สั่ง Push ลง Spoke จริง — รอบหน้ารอดำเนินการถอดช่องนี้ออก (หรือทำ Policy Push/Pull ลง Spoke จริง)
0f. **Configurable Per-App Idle Timeout, Honeypot Verification & Mandatory Audit Transaction IP Logging (Sprint 68):**
   - **1. ปรับปรุงข้อกำหนด Idle Timeout ให้ตั้งค่าราย Application ได้ในหน่วยนาที (Configurable Per-App Idle Timeout in Minutes):**
     - ปรับ Security Framework (Spoke Enterprise Integration Specification v2.15.0) หมวด H (ข้อกำหนดที่ 14) ให้แต่ละ Application สามารถกำหนดระยะเวลา Inactivity / Idle Timeout ได้อย่างอิสระตามความเหมาะสมของระดับความเสี่ยง (Risk Profile) เช่น 30, 60, 120 นาที โดยต้องระบุเวลาเป็น "นาที" เสมอ
     - รองรับการตั้งค่าได้ 2 ช่องทาง: ผ่านหน้า Settings บน Spoke App เอง (ตาราง `system_settings` คีย์ `ciam_idle_timeout_minutes`) หรือกำหนดจากศูนย์กลางผ่าน Central IAM Portal
     - ฐานข้อมูล CIAM: เพิ่มคอลัมน์ `idle_timeout_minutes = Column(Integer, default=30, nullable=False)` ในโมเดล `ConnectedApplication` พร้อม Auto-Migration ใน `initial_data.py`
     - Backend API & Schemas: เพิ่ม `idle_timeout_minutes` ใน `AppCreate`, `AppUpdate`, `AppOut`, `AppCredentialOut`
     - Frontend UI: เพิ่มฟิลด์แก้ไข Idle Timeout (หน่วยนาที พร้อม validation min 1, max 1440) ใน Edit Application Modal และเพิ่ม Badge แสดง `Idle Timeout: ⏱️ {minutes} นาที` บนการ์ดระบบลูกใน `/applications`
   - **2. ตรวจสอบการใช้งาน Honeypot Defense ใน Security Framework และ Central IAM:**
     - ตรวจสอบใน Security Framework: มีกำหนดไว้อย่างสมบูรณ์ใน **หมวด F (F.3 Layer 2 Decoy Honeypot Trap)** กำหนดฟิลด์คู่หลอกบอท `corporate_fax` และ `security_honey` ซ่อนนอกจอด้วย CSS หากกรอกเข้ามาจะ Reject ด้วย HTTP 401 และบันทึก Audit Log `BOT_HONEYPOT_DETECTED`
     - ตรวจสอบใน Central IAM: มีการใช้งานจริงครบวงจร 100% ทั้ง Backend (`app/core/bot_defense.py`, `app/schemas/auth.py`, `app/api/v1/auth.py`), Frontend (`login/page.tsx`, `admin/login/page.tsx`) และมี Unit Tests ใน `tests/test_bot_defense.py` ผ่าน 100%
   - **3. บังคับเก็บ IP Address ใน Audit Trail / Transaction Logs ทุก Action:**
     - ใน Spoke Specification: ปรับปรุง Section 2.2 ตาราง `transaction_logs` เพิ่มคอลัมน์ `ip_address VARCHAR(50) NOT NULL` พร้อม Index `idx_trans_logs_ip` และใน Section 4 Log Matrix ระบุข้อบังคับ ISO 27001 ให้สกัด Client IP จริงจาก `X-Forwarded-For` หรือ `X-Real-IP` เสมอ สำหรับระบบภายในให้ใช้ `127.0.0.1 (SYSTEM)`
     - ใน Central IAM: สำรวจและปรับปรุง Backend ทุก Endpoint ที่สร้าง `IamAuditLog` ให้บันทึก IP จริงของ Client จาก Request หรือใส่ `127.0.0.1 (SYSTEM)` ปิดโอกาสเกิดค่า NULL โดยเด็ดขาด ครอบคลุมทั้ง `applications.py`, `directory.py`, `auth.py`, `agent.py`, `scheduler.py`, `daily_digest_service.py`, `telegram_service.py`
   - **4. คุณภาพและสเปก:**
     - อัปเกรด Specification กลางเป็น **`v2.15.0`** ทั้งใน `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`, `backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`, และหน้า UI `/applications`
     - Backend Pytest: 105/105 passed (100%), Frontend TypeScript: 0 errors

0e. **Enterprise 30-Minute Idle Session Timeout & Spoke Framework v2.14.0 (Sprint 67):**
   - **ตรวจสอบและบรรจุข้อกำหนด Security Framework เรื่อง Idle Timeout 30 นาที สำหรับแต่ละ Account:**
     - ผลการตรวจสอบ: เดิมในระบบ Spoke Integration Specification มีเฉพาะ `ciam_session_ttl_minutes: 480` (Absolute Session Limit 8 ชั่วโมง) และหน้าเว็บ Central IAM มี Idle Timeout 30 นาที แต่ใน Spoke Framework ยังไม่มีข้อกำหนดบังคับเรื่อง Inactivity Timeout 30 นาที สำหรับระบบลูก (Spoke Applications)
     - ยกระดับมาตรฐานความปลอดภัยและอัปเกรดสเปกกลางเป็น **`v2.14.0`** (Effective Date: 19 พฤศจิกายน 2026):
       1) บรรจุข้อกำหนดมาตรฐาน **## 14. หมวด H: ข้อกำหนดมาตรฐานการจัดการเซสชันและการตัดเซสชันเมื่อไม่มีการใช้งาน 30 นาที (Enterprise 30-Minute Idle Session Timeout & Automatic Invalidation Framework Standard)** ตามมาตรฐาน ISO 27001 (Control A.9.4.2), NIST SP 800-63B (Section 7.2), และ OWASP Session Management
       2) เพิ่มคีย์คอนฟิกกลางใน `system_settings` (Section 2.1): `ciam_idle_timeout_minutes: 30` และ `ciam_idle_warning_seconds: 60`
       3) กำหนด 5 หลักการภาคบังคับ: 30-Minute Inactivity Timeout, Dual-Timer Warning & Grace Period (แจ้งเตือนนับถอยหลัง 60s), Server-side Session & Token Guard (ตรวจสอบ `last_activity_at` ทุก API call เกิน 30 นาทีตอบ 401 `SESSION_IDLE_TIMEOUT`), Automatic Invalidation & State Clearing (ล้าง Session/Tokens ทั้งสองฝั่ง), และ Audit Logging (`USER_SESSION_IDLE_TIMEOUT`)
       4) เพิ่ม Reference Implementation โค้ดตัวอย่างพร้อมใช้สำหรับนักพัฒนาระบบลูก: React Hook (`useIdleTimeout`), Python FastAPI Middleware (`IdleSessionMiddleware`), และ Node.js Express Middleware (`idleTimeoutGuard`)
       5) ซิงก์ `backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`, อัปเดต `CURRENT_SPOKE_FRAMEWORK_VERSION = "2.14.0"` ใน `backend/app/schemas/application.py`, `backend/app/api/v1/applications.py`, และหน้าจัดการระบบลูก `frontend/src/app/applications/page.tsx` (ปุ่มดาวน์โหลด .md v2.14.0 และการ์ดประวัติ Revision Changelog)
       6) อัปเดต Test Suite ใน `backend/tests/test_api_flow.py` และ `backend/tests/test_local_portal_account.py` ผ่าน 105/105 tests (100%) และ Frontend TypeScript 0 errors

0d. **Former AD Corporate Ghost Accounts Auto-Heal Rollback & Accurate Classification (Sprint 66):**
   - **วิเคราะห์และแก้ไขปัญหาบัญชีผีเดิม ~12 บัญชี (เช่น `siriporn.r`) ถูกตั้งเป็นข้อยกเว้นอัตโนมัติและหายไปจาก Dashboard:**
     - สาเหตุ: ใน Sprint 64 สคริปต์ `initial_data.py` เพิ่มบล็อก Auto-Heal สำหรับบัญชีที่ไม่มีใน AD โดยใช้เงื่อนไข `all_ciam_created = all(m.status_origin == "CIAM_ADMIN" for m in ident_maps)`. เนื่องจากคอลัมน์ `status_origin` มีค่า default เป็น `'CIAM_ADMIN'` ทำให้บัญชีพนักงานเก่าที่ไม่มีใน AD แต่ค้างอยู่ใน M365 (เช่น `siriporn.r@windowasia.com`) ถูกมองเป็น Local Account ที่สร้างจาก CIAM ทั้งหมด และถูก System-AutoHeal ตั้งเป็น `is_approved_exception = True`, `exception_type = "LOCAL_ACCOUNT"`
     - นอกจากนี้ ใน `directory.py` เงื่อนไข `has_ad_attributes` กำหนดให้ต้องมี `has_direct_ad or identity.employee_id or identity.is_active_in_ad` ส่งผลให้พนักงานเก่าที่ถูกถอดจาก AD ทั้งหมดเสียสถานะ `is_ad = True` และกลายเป็น `Local Acc`
     - การแก้ไข:
       1) เพิ่ม Auto-heal Rollback ใน `backend/app/initial_data.py` ถอนข้อยกเว้นที่เกิดจาก `System-AutoHeal` คืนให้บัญชีพนักงานองค์กร (มีอีเมล `@windowasia.com`, ฟอร์แมตชื่อพนักงาน, หรือไม่มี AdminUser portal role) กลับมาเป็น `is_approved_exception = False` และ `mapping.last_sync_status = "DISCREPANCY"`
       2) จำกัด Auto-heal สำหรับ `LOCAL_ACCOUNT` เฉพาะบัญชีทดสอบ `Test.1` อย่างชัดเจน
       3) ปรับปรุง `is_ad` ใน `backend/app/api/v1/directory.py` (`list_users`, `get_user_detail`) ให้จำแนกพนักงานองค์กรจากอีเมล `@windowasia.com` และฟอร์แมต `Firstname.L` อย่างแม่นยำ ทำให้บัญชีผีอย่าง `siriporn.r` กลับมาแสดงป้าย `[บัญชีผี]` บน Directory และยอด KPI บน Dashboard กลับมาถูกต้องครบถ้วน
       4) เพิ่ม Unit Test `test_auto_heal_reverts_false_exceptions_for_former_ad_corporate_accounts` ใน `backend/tests/test_local_portal_account.py` ผ่าน 100%

0c. **Mode C Agent Inactive Deleted Account Pruning & Real-Time Sync Parity (Sprint 65):**
   - **แก้ไขปัญหาบัญชีที่ถูกลบใน Spoke ไม่หายไปจาก CIAM เมื่อซิงก์ผ่าน Mode C Agent:**
     - สาเหตุเดิม: ใน `backend/app/api/v1/agent.py` (`handle_agent_heartbeat`) มีเพียงโค้ดวนลูป Update/Insert สำหรับบัญชีที่ส่งมาใน `payload.accounts` แต่ไม่มีบล็อกโค้ดสำหรับตรวจจับและลบ Stale Account Mapping ที่หายไปจาก Payload ส่งผลให้เกิดพฤติกรรมสองมาตรฐาน (Inconsistent Behavior) ระหว่างการกดซิงก์จากหน้า Spoke กับการกดซิงก์จากหน้าเว็บ CIAM
     - การแก้ไข: เพิ่มบล็อก Prune Stale Mappings for Mode C Full Sync ใน `backend/app/api/v1/agent.py` หลังจบลูป `for acc in payload.accounts` โดยตรวจหาบัญชีที่ไม่อยู่ใน `live_usernames`
     - หากเป็นบัญชีที่ถูกปิดใช้งาน (Inactive) ในระบบลูกแล้ว (`is_active_in_app == False` และ `status_origin != "CIAM_ADMIN"`) ให้สั่ง `db.delete(stale)` ออกจาก CIAM ทันที พร้อมเรียก `cleanup_orphan_identities(db)` เพื่อกวาดตัวตนที่ไม่มีระบบใดใช้งานแล้วออกจากหน้า Directory
     - หากเป็นบัญชีที่สั่งสร้างจาก CIAM (`status_origin == "CIAM_ADMIN"`) หรือยังมีสถานะ Active อยู่ ให้คงไว้เป็น `PENDING_PROVISION` ตามสเปก D.6.3
     - เพิ่ม Unit Test `test_mode_c_agent_full_sync_prunes_deleted_inactive_accounts` ใน `backend/tests/test_agent_deduplication.py` ครอบคลุมทั้งกรณีลบ Inactive stale, เก็บ Active/CIAM_ADMIN เป็น PENDING_PROVISION, และการกวาด Orphan MasterIdentity ผ่านการทดสอบ 104/104 tests (100%)

0b. **One-Way AD Enforcement, Local Account Initial Password & Spoke Mode A/C Provisioning Sync Fix (Sprint 64):**
   - **บังคับใช้ AD แบบ One-Way 100% (No AD Creation from CIAM):**
     - ถอดการเรียก `AdProxyConnector.provision_account` ออกจาก [`backend/app/services/provisioning.py`](file:///d:/Python/Central-IAM/backend/app/services/provisioning.py) เพื่อไม่ให้ CIAM สร้างบัญชีขึ้น Active Directory โดยตรงอีกต่อไป รองรับการดึงบัญชี AD ที่มีอยู่แล้วมาเพิ่มสิทธิ์ใน Spoke App ควบคู่กับการสร้างบัญชี Local Account ใหม่
     - ปรับปรุงหน้าต่าง Modal บน [`frontend/src/app/directory/page.tsx`](file:///d:/Python/Central-IAM/frontend/src/app/directory/page.tsx) และ [`frontend/src/lib/api.ts`](file:///d:/Python/Central-IAM/frontend/src/lib/api.ts) แยกเป็น 2 แท็บชัดเจน: **1) เพิ่มผู้ใช้ AD เข้า Spoke App** (ค้นหาพนักงานที่มีบัญชีใน AD แล้วส่งสิทธิ์เข้า Spoke) และ **2) สร้าง Local Account ใหม่** (กำหนดรหัสผ่านเริ่มต้น 8–16 ตัวอักษรหรือให้ระบบสุ่ม + ตัวเลือกบังคับเปลี่ยนรหัสผ่านเมื่อล็อกอินครั้งแรก + แสดงรหัสผ่านพร้อมปุ่มคัดลอกและผลลัพธ์การสร้างราย Spoke App ทันที)
   - **Local Account Initial Password & Anti-Ghost Classification:**
     - ปรับ [`backend/app/schemas/directory.py`](file:///d:/Python/Central-IAM/backend/app/schemas/directory.py) และ [`backend/app/services/provisioning.py`](file:///d:/Python/Central-IAM/backend/app/services/provisioning.py) ให้สร้าง `AdminUser` (`role="PORTAL_USER"`) และติด `is_approved_exception=True`, `exception_type="LOCAL_ACCOUNT"` ตั้งแต่ตอนสร้าง Local Account รวมถึงส่งฟิลด์ `password` และ `must_change_password` ไปยัง Spoke App ด้วย
     - ปรับ [`backend/app/api/v1/directory.py`](file:///d:/Python/Central-IAM/backend/app/api/v1/directory.py) (`list_users`, `get_user_detail`) ไม่ให้ตีความบัญชี Local Account ที่ไม่มี `ad_guid`/`employee_id`/`ad` mapping ว่าเป็น `บัญชีผี` เพียงเพราะมีแผนกองค์กร (เช่น `IT`) และเพิ่ม Auto-heal ใน [`backend/app/initial_data.py`](file:///d:/Python/Central-IAM/backend/app/initial_data.py) แก้ไขบัญชี `Test.1` ให้เป็น `LOCAL_ACCOUNT` พร้อมเข้าคิว Provision
   - **แก้ไขปัญหาสร้างบัญชีแล้วไม่ลง Spoke App (Mode A / Mode C / PettyCash `Test.1`):**
     - [`backend/app/connectors/rest_api.py`](file:///d:/Python/Central-IAM/backend/app/connectors/rest_api.py): ยกเลิกการปลอมผลลัพธ์ `Simulated 201 Created` เมื่อเป้าหมาย `http(s)://` ตอบกลับ HTTP 403/404/405 และเพิ่ม Fallback ไปยัง `/api/directory/accounts` รวมถึงส่ง `password`/`must_change_password` ใน `provision_account`
     - [`backend/app/connectors/base.py`](file:///d:/Python/Central-IAM/backend/app/connectors/base.py) & [`backend/app/api/v1/directory.py`](file:///d:/Python/Central-IAM/backend/app/api/v1/directory.py): แก้บั๊ก `assign_spoke_app_to_user` ที่เรียก `connector.provision(...)` เป็น `provision_account({...})` พร้อมตั้ง `PENDING_PROVISION` และคิว `PROVISION_USER` เมื่อส่งไม่สำเร็จทันที
     - [`backend/app/api/v1/agent.py`](file:///d:/Python/Central-IAM/backend/app/api/v1/agent.py): ปลดล็อกให้ `/api/v1/agent/heartbeat` ส่ง `assigned_accounts` (พร้อม `use_ad_auth`) และ `PROVISION_USER` สำหรับ Local Account / `CIAM_ADMIN` ด้วย ไม่จำกัดเฉพาะ `is_active_in_ad == True`
     - [`backend/app/services/scheduler.py`](file:///d:/Python/Central-IAM/backend/app/services/scheduler.py) & [`backend/app/api/v1/applications.py`](file:///d:/Python/Central-IAM/backend/app/api/v1/applications.py): เพิ่ม `push_pending_provisions_to_spoke` และ `retry_pending_provisions` ใน Loop ทุก 2 นาที รวมถึงระหว่าง Sync เพื่อให้ Mode A ผลักบัญชีที่ค้าง `PENDING_PROVISION` ลง Spoke App อัตโนมัติ
   - **อัปเกรดสเปกและ Framework กลางสำหรับทีม Dev ระบบลูกเป็น `v2.13.0` (`SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` & `frontend/src/app/applications/page.tsx`):**
     - เพิ่มฟิลด์ `password` และ `must_change_password` ใน Group C.2 (`POST /api/v1/directory/accounts`) พร้อมข้อบังคับให้ทำการ `INSERT`/`UPSERT` ลง DB จริงก่อนตอบ `201 Created` (เปลี่ยนโค้ดตัวอย่าง Python 10.1 และ Node.js 10.2 จาก `# TODO` Stub เป็นโค้ดบันทึกลง DB จริง + `bcrypt`)
     - อัปเดตตารางความสัมพันธ์และการ Login ทั้ง 4 กรณี (AD vs Local Account, สร้างจาก CIAM vs สร้างจาก Spoke App) ในหมวด C.4 และอัปเดต `ciam_agent.py` (Mode C) ให้รองรับ `PROVISION_USER` และ `assigned_accounts` (พร้อม `use_ad_auth`)
     - ปรับ Version ลิงก์ดาวน์โหลดและ Revision Changelog Modal เป็น **`v2.13.0`**
   - **Spoke Framework Version Handshake & Compliance Tracking (`spoke_framework_version`):**
     - เพิ่มคอลัมน์ `spoke_framework_version` บน `ConnectedApplication` (`models/application.py`, `initial_data.py`), ให้ `RestApiConnector` สกัดเวอร์ชันจาก `GET /api/v1/directory/accounts`, `/api/auth/sso/config`, หรือ Header `X-CIAM-Framework-Version`, ให้ `/api/v1/agent/heartbeat` รับ `framework_version` จาก Mode C Agent และตอบกลับ `latest_framework_version`
     - แสดงป้ายสถานะเวอร์ชัน Framework บนการ์ดแอปหน้า `/applications` (`✓ v2.13.0 (ตรงสเปกล่าสุด)`, `⚠️ v2.x.x (ควรอัปเดต)`, `❔ ยังไม่ระบุเวอร์ชัน`, และ `🛠️ Native Infra Connector`)

0a. **APEX CIAM SSO Identity Resolution (`Chaiwat.N`), Portal Direct Launch & Logout Redirect Fix (Sprint 63):**
   - **สาเหตุปัญหาฝั่ง APEX (`D:\Python\APEX`):**
     1) **ไม่ได้ล็อกอินเป็น `Chaiwat.N` (ค้างบัญชี `U01` / `u01@windowasia.co.th`):** `ciam.js` เรียก endpoint `/oauth2/authorize`, `/oauth2/token`, `/oauth2/userinfo` แทน `/oauth/authorize`, `/api/v1/oauth/token`, `/api/v1/oauth/userinfo`, ไม่ได้ล้างคุกกี้ `apex_session` เก่าของ `U01`, `app/index.js` (`express.static`) ดักเสิร์ฟ `index.html` ทันทีเมื่อถูก Redirect กลับมาที่ `/?code=...&state=...` จึงไม่เข้า Callback, และ `ciam.js` ยังปฏิเสธ Direct Launch (`state=ciam_launch_*`) จาก CIAM Portal รวมถึงยังไม่มี JIT Auto-Provisioning สำหรับผู้ใช้ CIAM/AD ใหม่
     2) **กด Logout แล้วกลับมาหน้า Login ของ APEX แทน CIAM Portal:** `#btnTopLogout` ใน `app/public/js/ciam-admin-panel.js` เรียก `window.location.reload()` โดยไม่นำทางไปยัง `redirect_uri` (`https://ciam.windowasia.com/portal`)
   - **การแก้ไข (`D:\Python\APEX` branch `Sec1`):**
     - `app/src/security/ciam.js`: เพิ่ม `clearApexSessionCookie`, แก้ Endpoint เป็น `/oauth/authorize` และ `/api/v1/oauth/token` / `/api/v1/oauth/userinfo` (รองรับ `/api/auth/sso/callback` และ `/auth/callback`), รองรับ `ciam_launch_*`, ทำ JIT Provisioning (`DIR-PROVISION`) ผู้ใช้ที่ผ่านการยืนยันจาก CIAM (ห้าม Fallback กลับไป `U01`), และเชื่อม `handleSsoLogout` บน `POST/GET /api/auth/sso/logout` กลับ `https://ciam.windowasia.com/portal`
     - `app/index.js`: เพิ่ม `forwardOAuthParamsToCallback` ก่อน `express.static` และใน `app.get('*')` เพื่อส่งต่อ `?code=...&state=...` เข้า `/api/auth/sso/callback`
     - `app/public/js/ciam-admin-panel.js` & `app/public/sw.js`: เปลี่ยน `#btnTopLogout` ให้ Redirect ไป `out.redirect_uri` (CIAM Portal), กันตกค้าง `?code=&state=` ใน `DOMContentLoaded`, และ Bump Service Worker เป็น `apex-pwa-v2` (ไม่แคช `?code=`)
   - **ความเข้ากันได้ย้อนหลังฝั่ง CIAM (`d:\Python\Central-IAM`):**
     - `frontend/next.config.ts`: เพิ่ม Next.js Rewrites `/oauth2/authorize` -> `/oauth/authorize`, `/oauth2/logout` -> `/oauth/logout`, `/oauth2/token` -> `${backendUrl}/api/v1/oauth/token`, `/oauth2/userinfo` -> `${backendUrl}/api/v1/oauth/userinfo`

0. **CIAM Origin IP (`157.173.219.153`) End-to-End Enforcement & Pytest Network Isolation (Sprint 62):**
   - **Test Isolation (อุดรอยรั่ว `58.8.185.18` จากเครื่อง Dev ระหว่างรัน `pytest`):**
     - เพิ่ม `autouse` fixture `_block_external_spoke_network_calls` ใน [`backend/tests/conftest.py`](file:///d:/Python/Central-IAM/backend/tests/conftest.py) เพื่อดักจับเมธอดของ `RestApiConnector` (`set_account_status`, `provision_account`, `sync_inventory`, `health_check`) เมื่อ `base_url` เป็น `http://` หรือ `https://` และ Mock `set_account_status` ใน [`backend/tests/test_api_flow.py`](file:///d:/Python/Central-IAM/backend/tests/test_api_flow.py) (`test_granular_spoke_status_toggle_and_alphabetical_sorting`) เพื่อไม่ให้ `pytest` ยิงจริงไปยัง Production Spoke (`irm.windowasia.com` ฯลฯ) จนเกิด `ip_forbidden`
   - **M2M Connector Headers & IP Validation (`RestApiConnector` & `factory.py`):**
     - เพิ่ม Header `X-CIAM-Origin-IP: 157.173.219.153` และ `X-Origin-IP: 157.173.219.153` ควบคู่กับ `X-Forwarded-For` ใน [`backend/app/connectors/rest_api.py`](file:///d:/Python/Central-IAM/backend/app/connectors/rest_api.py) (`_get_headers`) และส่ง `headers=self._get_headers()` ใน `_probe_spoke_sso` ด้วย
     - เพิ่มตัวช่วย `_resolve_origin_ip` ใน [`backend/app/connectors/factory.py`](file:///d:/Python/Central-IAM/backend/app/connectors/factory.py) เพื่อกันไม่ให้ค่าที่ไม่ใช่ IP ใน `sap_company_db` ทับ `157.173.219.153`
   - **OIDC Claim & HTTP Header Propagation:**
     - เพิ่มฟิลด์ `ciam_origin_ip` (`"157.173.219.153"`) ใน `id_token`, `access_token`, `OIDCTokenResponse` และ `OIDCUserInfo` (`backend/app/schemas/oauth.py`, `backend/app/services/oidc_service.py`) พร้อม Response Header `X-CIAM-Origin-IP` บน `/oauth/token` และ `/oauth/userinfo` (`backend/app/api/v1/oauth.py`) และเพิ่ม Unit Test ยืนยันใน `backend/tests/test_spoke_sso_integration.py`
   - **Spoke Audit Trail & Whitelist Alignment (IRM, APEX, Specification v2.12.0):**
     - **IRM (`D:\Python\IRM`):** ปรับ `central_management.py`, `sso.py`, `init_db.py` ให้อ่าน `x-ciam-origin-ip` -> `x-origin-ip` -> `x-forwarded-for` (`.split(",")[0].strip()`), อนุญาต `157.173.219.153` เสมอ, และบันทึก `ip: ciam_origin_ip` ใน Log SSO พร้อมเก็บ `browser_ip` ไว้ใน `details`
     - **APEX (`D:\Python\APEX`):** ปรับ `app/src/security/ciam.js` เพิ่ม `getCiamOriginIp(req)`, อนุญาต `157.173.219.153` และ `172.18.0.1` เสมอ, และบันทึก `ipAddress: '157.173.219.153'` พร้อมเก็บ `client_ip` ไว้ใน `details` สำหรับธุรกรรม SSO และ Group C M2M
     - **Spec Integration (`SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` & `backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`):** อัปเดตข้อกำหนด `X-CIAM-Origin-IP`, `ciam_origin_ip`, และกฎ `.split(',')[0].trim()` (แก้ปัญหา Header ซ้อนเช่น `"58.8.185.18, 172.18.0.2"` ในระบบลูกอย่าง QOL)

1. **Redundant AD Gateway Cluster, Portal Personalization, Zero-System Orphan Cleanup & APEX SSO Probe Fix (Sprint 61):**
   - **Zero-System Orphan Identity Prevention & Cleanup (`Thanasit.C` Fix):**
     - ปรับ `directory.py` (`list_users`) ให้ไม่แสดงบัญชีที่ไม่มีระบบใดเชื่อมโยง (`not effective_ad_active`, `len(app_summaries) == 0`, `not is_approved_exception`) เพื่อรับประกันว่าบัญชีใน Directory ต้องสังกัดอย่างน้อย 1 ระบบ (แม้ถูก Disable แล้วก็ตาม)
     - เพิ่ม `cleanup_orphan_identities(db)` ใน `scheduler.py` + เรียกตอน Startup (`initial_data.py`), ล้าง Orphan ทันทีเมื่อ Direct Infra ลบ Stale Mapping และบันทึก `ad_guid` ใน `ad_proxy.py` / `scheduler.py`
   - **Redundant Multi-Server / Multi-VPN AD Gateway Cluster & Editable `/settings` UI:**
     - เก็บคลัสเตอร์หลายช่องทาง (`ad_gateway_cluster`) ใน `SystemSetting` ซิงก์กับ `ConnectedApplication(app_code="ad")`, เพิ่ม Smart Failover ใน `auth.py`, `oidc_service.py`, `ad_proxy.py`, `factory.py`, `telegram_service.py` (Failover เฉพาะ Network/Timeout/5xx และหยุดทันทีเมื่อพบ 400/401/403/404/422 หรือรหัสผิดเพื่อไม่นับ Bad Password ซ้ำ)
     - เพิ่ม API `GET/PUT /api/v1/applications/ad-cluster/config`, `POST /api/v1/applications/ad-cluster/ping` ใน `applications.py` และเปลี่ยนการ์ด AD Specs ใน `frontend/src/app/settings/page.tsx` เป็นแผงจัดการคลัสเตอร์ที่เพิ่ม/ลบ/จัดลำดับและกดทดสอบ Latency ทีละ Server ได้จริง
   - **SSO App Portal Personalization (`/portal`):**
     - เพิ่มคอลัมน์ `portal_preferences` บน `AdminUser` (`models/user.py`, `schemas/auth.py`) พร้อม Endpoint `PUT /api/v1/auth/portal-preferences`
     - รองรับการลากวาง (Drag-and-Drop) เรียงลำดับการ์ดแอปพลิเคชันรายบุคคล ปุ่มรีเซ็ตลำดับ และปุ่มสลับ Light / Dark Mode ใน `frontend/src/app/portal/page.tsx`
   - **Apex Break-Glass / Spoke SSO Probe Fix & Whitelist IP (`157.173.219.153`):**
     - แทนที่ IP เก่าที่ Hardcode `58.8.188.214` ด้วย `157.173.219.153` ใน `frontend/src/app/applications/page.tsx`
     - ปรับ `RestApiConnector._probe_spoke_sso` ใน `connectors/rest_api.py` ให้ตรวจ `/api/auth/sso/config` แล้ว Fallback ไป `/api/auth/session` อัตโนมัติ, ไม่ตีความ M2M Ping ล้มเหลวเป็น Break-Glass (`DISABLED`) ใน `applications.py` (`ping_application`), และ Auto-heal สถานะ `DISABLED` ที่ค้างบนแอปที่เปิด SSO ใน `initial_data.py`

1. **Identity Disambiguation & Persistent Mapping Preservation for Julaluck.B / julaluk.b (Sprint 60):**
   - **วิเคราะห์สาเหตุที่การรวมตัวตนหลุดกลับมาเป็นบัญชีผีอีกในตอนเช้า:**
     - สาเหตุ: บน Active Directory พนักงานใช้ Username `Julaluck.B` (สะกดด้วย `ck`) แต่บน Microsoft 365 (Entra ID & Exchange) บัญชีเมลใช้ `julaluk.b@windowasia.com` (สะกดด้วย `k` ตัวเดียว)
     - เมื่อแอดมินกดรวมตัวตนในหน้าเว็บ ระบบผูก `AppAccountMapping` เข้ากับ `Julaluck.B` และลบ Identity `julaluk.b` ตัวชั่วคราวทิ้ง
     - แต่ในรอบ **Auto-Sync ประจำวันเวลา 04:00 น.** ฟังก์ชัน `persist_spoke_inventory` ดึงบัญชีจาก M365 เข้ามาพบ `julaluk.b` โดย:
       1) ค้นหาใน `MasterIdentity` ด้วยชื่อ `julaluk.b` ไม่พบ (เนื่องจากใน AD ชื่อ `Julaluck.B` มีตัว `c`)
       2) ระบบยังไม่มีการแปลงเสียงคำสะกด `ck` <-> `k` (มีเพียง `tt` <-> `t`, `thai` <-> `tai`, `wut` <-> `woot`)
       3) ระบบเดิม **ไม่ได้ตรวจสอบว่าบัญชีนี้เคยถูก Admin ผูกสิทธิ์ไว้ใน `AppAccountMapping` ของตัวตนหลักใดอยู่แล้วหรือไม่**
       4) ส่งผลให้ระบบสร้าง `MasterIdentity` ใหม่ชื่อ `julaluk.b` (`is_active_in_ad: False`) และดึงเอา Mapping ของ M365 กลับไปผูกกับบัญชีใหม่ กลายเป็นบัญชีผี (Ghost Account) อีกครั้ง และถูกส่งรายงานสรุปทางอีเมลรอบ 07:00 น.
   - **การแก้ไขและป้องกันถาวร (Permanent Fix):**
     1) **Persistent Mapping Awareness:** ใน `scheduler.py` หากไม่พบบัญชีใน `MasterIdentity` ให้ตรวจสอบจากตาราง `AppAccountMapping` ว่าเคยถูก Admin มอบหมายหรือรวมเข้ากับ `MasterIdentity` ตัวใดไว้แล้วหรือไม่ หากมี ให้ใช้ Identity นั้นทันที เพื่อเคารพและคงผลการรวมตัวตนของ Admin ไว้อย่างถาวร
     2) **Phonetic Transliteration (`ck` <-> `k`):** เพิ่มกฎการแปลงเสียง `ck` <-> `k` (เช่น `julaluk` <-> `julaluck`) ใน `scheduler.py`, `directory.py` และ `mcp/server.py` เพื่อให้ระบบค้นหาและผูกบัญชีเข้าด้วยกันโดยอัตโนมัติ
     3) **Automatic Email Inheritance:** ใน `merge_and_link_identity` (`directory.py`) ให้ทำการสืบทอดอีเมล M365 (`julaluk.b@windowasia.com`) ไปยัง `target_identity.email` ทันทีที่กดรวม
     4) **Auto-Heal on Startup:** ใน `initial_data.py` เพิ่มบล็อกประสานสิทธิ์ `julaluk.b` เข้าสู่ `Julaluck.B` อัตโนมัติเมื่อ Start Container
     5) **Unit Test Suite:** เพิ่ม `test_julaluk_m365_sync_preserves_merge_and_aliases` ใน `test_identity_linking_exception.py` ผ่าน 100%

2. **Enterprise 90-Day Local Password Rotation, Complexity & Spoke Framework v2.12.0 (Sprint 59):**
   - **90-Day Forced Password Expiration / Rotation Policy:**
     - บังคับใช้นโยบายความปลอดภัยหมุนเวียนรหัสผ่านท้องถิ่นทุกๆ 90 วัน (`LOCAL_PASSWORD_EXPIRY_DAYS = 90`) ตามมาตรฐาน ISO 27001 และ NIST SP 800-63B
     - เพิ่มคอลัมน์ `password_changed_at` ในโมเดล `AdminUser` พร้อม auto-migration และ backfill จาก `created_at`
     - เพิ่มฟังก์ชัน `check_password_expiry()` คำนวณวันหมดอายุ วันคงเหลือ และสถานะ `is_password_expired` ส่งต่อไปยัง API (`/login`, `/me`, `PUT /profile`)
   - **Enterprise Password Complexity Requirements (8 - 16 ตัวอักษร):**
     - ยกระดับจาก 8-10 ตัวอักษรเดิมเป็น **8 - 16 ตัวอักษร**
     - กฎเกณฑ์เข้มงวด: ตัวพิมพ์ใหญ่ (A-Z) >= 1, ตัวพิมพ์เล็ก (a-z) >= 1, ตัวเลข (0-9) >= 1, อักขระพิเศษ (!@#$%^&*...) >= 1, และห้ามมี Username ปะปน
     - ตรวจสอบความถูกต้องทั้งระดับ Backend (`validate_password_complexity`) และ Client-side ฟอร์มกรอกรหัสผ่าน
   - **Frontend App Portal & Directory UX:**
     - Header Key button บน Employee Portal (`/portal`): แสดง Badge สีส้มแจ้งเตือนเมื่อรหัสผ่านใกล้หมดอายุ (<= 14 วัน) และ Badge สีแดงเมื่อหมดอายุ
     - Quarantine Modal: หากรหัสผ่านหมดอายุครบ 90 วัน หรือถูกตั้งค่า `must_change_password = true` ระบบจะบล็อกการเปิดใช้งานระบบลูกและบังคับเปลี่ยนรหัสผ่านทันที
     - อัปเดตหน้า `/directory` แจ้งกฎเกณฑ์ 8 - 16 ตัวอักษร และรอบหมดอายุ 90 วัน
   - **Spoke Enterprise Integration Specification v2.12.0 (หมวด G ข้อ 13):**
     - บรรจุข้อกำหนดมาตรฐานความปลอดภัยรหัสผ่านสำหรับระบบลูกทุกระบบ พร้อมโค้ด Framework ตัวอย่างสำเร็จรูปทั้ง Python (FastAPI/SQLAlchemy), Node.js (TypeScript), PHP (PDO) และ React Form
     - อัปเดตลิงก์ดาวน์โหลดสเปกบนหน้า `/applications` และ Modal Changelog เป็น `v2.12.0`
   - **Test Suite Integrity 100%:** เพิ่ม `backend/tests/test_password_policy.py` และปรับปรุง `test_api_flow.py` รวมชุดทดสอบผ่าน 92/92 passed (100%) และ Frontend TypeScript `npx tsc --noEmit` 0 errors (100%)

3. **MTPulse Sync & Auto-Recovery Loop Resolution (Sprint 58):**
   - **วิเคราะห์สาเหตุของประวัติ `AGENT:MTPULSE` ซิงก์คำสั่ง `AGENT_CMD_ENABLE_USER` ตลอดเวลา:**
     - สาเหตุ: โค้ด Auto-Heal ใน `backend/app/initial_data.py` เคยมีบล็อกโค้ดสั่งสร้างคำสั่ง `ENABLE_USER` ให้กับ `Ronnakorn.P` และ `Wimonpan.P` ทุกครั้งที่ Backend Container (`api`) เริ่มทำงาน (`init_db()`) โดยตรวจสอบเฉพาะสถานะ `PENDING` และ `SENT`
     - เมื่อ MTPulse ดึงคำสั่งไปรันบน DB ตนเองสำเร็จและตอบกลับมาว่า `COMPLETED` ทำให้คำสั่งไม่ค้างในสถานะ `PENDING`/`SENT` อีกต่อไป
     - เมื่อผู้ดูแลระบบทำการ Deploy โค้ดหรือ Restart Container (เช่น ในรอบ 09:26 น., 09:46 น., 09:56 น.) โค้ดมองว่าไม่มีคำสั่งค้างอยู่ จึงสร้างคำสั่งใหม่ใส่คิวซ้ำ ส่งผลให้ MTPulse ได้รับคำสั่งและรายงาน Audit Log ซ้ำทุกครั้งที่มีการ Restart Container
   - **การแก้ไข:**
     - ถอดคำสั่ง Auto-queue `ENABLE_USER` ใน `initial_data.py` ออก เนื่องจากผู้ใช้ทั้งสองท่านมีสิทธิ์ Active ใน MTPulse สมบูรณ์แล้ว
     - เพิ่มการ Purge คำสั่งกู้คืนเก่า (`cmd_recov_%`) ออกจากตาราง `spoke_pending_commands`
     - คอนเฟิร์มพฤติกรรมการ Sync ของ MTPulse ตามมาตรฐาน Mode C (Outbound Reverse Heartbeat ทุก 120s): Heartbeat ตามปกติจะไม่มีการบันทึก Audit Log พร่ำเพรื่อ จะบันทึกเฉพาะเมื่อมีคำสั่งจาก Admin หรือผลลัพธ์จริงเท่านั้น

4. **Default Sorting by Name (A-Z) with Employee Priority (Sprint 57):**
   - **กำหนดให้หน้าทะเบียนผู้ใช้ (`/directory`) จัดเรียงตามชื่อเป็นค่าเริ่มต้นทุกครั้งที่เข้ามา:**
     - กำหนด `sortField: "name"` และ `sortOrder: "asc"` เป็นค่าเริ่มต้นเสมอ
     - Backend API เพิ่ม `order_by(MasterIdentity.full_name.asc(), MasterIdentity.username.asc())`
   - **จัดลำดับให้บัญชีพนักงานจริงขึ้นก่อนบัญชีสาขา:**
     - บัญชีพนักงานขององค์กร (Corporate Employees) จะถูกจัดเรียงตามชื่อภาษาไทย/อังกฤษ ก-ฮ / A-Z ขึ้นมาแสดงในหน้าแรกทันที
     - บัญชีเราเตอร์ VPN สาขาที่ขึ้นต้นด้วยตัวเลขและรหัสช็อป (เช่น `03 WA Shop...`, `05-WS...`) จะถูกส่งไปอยู่ท้ายตาราง ทำให้เปิดหน้าจอมาจะเห็นรายชื่อพนักงานทันที ไม่ถูกบัญชีช็อปแย่งพื้นที่

5. **Identity Disambiguation & Unification for Natcha.S / Nattcha.S / Natcha.R (Sprint 56):**
   - **แก้ไขนามสกุลผิดพลาดของ `Natcha.S`:**
     - สาเหตุ: ใน Active Directory มีผู้ใช้ชื่อ Natcha 2 ท่านในแผนก PD คือ `Natcha.R` (Natcha Ratsameeruengdet) และ `Natcha.S` (Natcha Samrongsap) แต่ใน AD เดิมตั้ง Display Name ของ `Natcha.S` เป็น Ratsameeruengdet ซ้ำกับ `Natcha.R`
     - การแก้ไข: CIAM ล็อคและแก้ไข `full_name` ของ `Natcha.S` ให้เป็น **"Natcha Samrongsap"** อย่างถูกต้อง และคง `Natcha.R` เป็น **"Natcha Ratsameeruengdet"**
   - **รวมตัวตน `Nattcha.S` (จาก SAP B1) เข้ากับ `Natcha.S` (ใน AD):**
     - บัญชี `Nattcha.S` ที่มาจาก SAP B1 มีการสะกดตัวอักษรเบิ้ล `tt` ทำให้ระบบเดิมมองเป็นคนละคนและแยกเป็น `[Local Acc]`
     - เพิ่มกลไก Auto-heal และ Phonetic Transliteration (`tt` <-> `t`) ใน `initial_data.py`, `scheduler.py`, และ `directory.py` เพื่อผสานสิทธิ์ SAP_B1 เข้าสู่ `Natcha.S` โดยอัตโนมัติ และลบแถวซ้ำซ้อนทิ้ง

6. **Real-Time Debounced Search & Smart Ghost Filter Unblock (Sprint 55):**
   - **ระบบค้นหาแบบ Real-time Debounce (300ms):**
     - ผู้ใช้เพียงพิมพ์คำค้นหา (เช่น `wat`) ระบบจะค้นหาและแสดงผลให้อัตโนมัติทันที ไม่ต้องคลิกปุ่ม "ค้นหา" หรือกด Enter อีกต่อไป
     - เพิ่มปุ่ม `✕` (Clear Search) บนช่องค้นหาเพื่อล้างคำค้นหาได้อย่างรวดเร็วใน 1 คลิก
   - **แก้ไขปัญหาปุ่ม "เฉพาะบัญชีตกค้าง" บล็อกการแสดงผลพนักงานปกติ:**
     - สาเหตุเดิม: `ghostOnly` เคยถูกบันทึกลง `localStorage` ทำให้เมื่อเปิดหน้าเว็บใหม่ ตัวกรองบัญชีตกค้างจะยังคงค้างอยู่ (`has_ghost=true`) ส่งผลให้เมื่อค้นหาชื่อพนักงานปกติที่ Active ใน AD เช่น `wat` (`Chaiwat.N`) จะถูกตัดออกจากผลลัพธ์เพราะไม่ใช่บัญชีผี
     - การแก้ไข: ยกเลิกการจำค่า `ghostOnly` ข้ามเซสชันใน `localStorage`, สั่งปิด `ghostOnly` อัตโนมัติเมื่อเลือกดรอปดาวน์ "แสดงทั้งหมด (All Accounts)", และเปลี่ยนป้ายปุ่มให้ชัดเจน `✓ กรองบัญชีตกค้าง (คลิกเพื่อยกเลิก)`
     - เพิ่ม Smart Fallback ในตาราง: หากค้นหาคำใดแล้วไม่พบในโหมดบัญชีตกค้าง จะมีปุ่ม `[ 🔍 ค้นหา "{search}" จากบัญชีพนักงานทั้งหมด ]` เพื่อปลดตัวกรองและแสดงผลทันที
   - **ขยายความยืดหยุ่นของ Keyword Matching ใน Backend:**
     - รองรับการสลับเครื่องหมายจุดและเว้นวรรค (เช่น `Chaiwat N` <-> `Chaiwat.N`), การแปลงเสียง `wat` <-> `vat`, และค้นหาด้วย `func.lower(col).like()` ควบคู่กับ `.ilike()` เพื่อความแม่นยำ 100% บนทุกฐานข้อมูล

7. **Direct Infrastructure Isolation, Timestamp Reconciliation & CIAM Authority Lock Standard v2.11.0 (Sprint 54):**
   - **แยกความแตกต่างระหว่าง Direct Infrastructure Systems กับ SSO Spoke Systems:**
     - ระบบโครงสร้างพื้นฐานตรง (`pfSense FAC`, `pfSense HO`, `M365`, `SAP B1`, `AD`, `WA-RDT2`) เป็นเพียง Inventory Source สำหรับอ่านข้อมูลและตรวจสอบบัญชีผี (Safe Audit) ไม่สามารถรับคำสั่ง Auto-Provisioning ได้
     - **กฎเหล็ก No WAIT for Direct Infra:** ระบบกลุ่มนี้จะ **ไม่มีสถานะ WAIT (`PENDING_PROVISION`) ค้างโดยเด็ดขาด 100%** หากในรอบซิงก์ 04:00 น. ไม่พบบัญชีในระบบจริง ระบบ CIAM จะตัด Mapping ออกจากตารางแสดงผลทันที เพื่อไม่ให้เกิดความสับสน
     - ระบบลูก SSO แท้จริง (`IRM`, `QMS`, `MTPulse`, `QOL`, ฯลฯ) จะคงสถานะ `WAIT` (`PENDING_PROVISION`) เฉพาะเมื่อแอดมินมอบหมายสิทธิ์จาก CIAM และรอ Spoke สร้างหรือรอผู้ใช้ล็อกอิน SSO ครั้งแรก (Just-In-Time)
   - **มาตรฐาน Least Privilege Auto-Provisioning:**
     - บัญชีที่ถูกสร้างใหม่จากหน้าจอ CIAM หรือดึงไปสร้างที่ Spoke จะได้รับบทบาทเริ่มต้นเป็นสิทธิ์ต่ำสุดเสมอ (`Standard User` / `Viewer`) ตาม `ciam_auto_provision_group` ห้ามมอบหมายสิทธิ์ระดับสูงโดยพลการ
   - **Timestamp Reconciliation (เปรียบเทียบเวลาล่าสุด):**
     - ตรวจสอบ `status_updated_at` (CIAM) เทียบกับ `spoke_status_updated_at` / `updated_at` (Spoke) ฝั่งที่มีการแก้ไขล่าสุด (Latest Timestamp Wins) จะเป็นฝ่ายชนะ เพื่อให้สถานะสอดคล้องกับการใช้งานจริง
   - **CIAM Authority Lock (`[ 🔒 ล็อคสิทธิ์ ]` / `is_status_locked`):**
     - แอดมิน CIAM สามารถกดล็อคสิทธิ์บัญชีใดๆ ในระบบลูกได้ทันทีจาก Drawer รายละเอียดผู้ใช้ (`/directory`)
     - เมื่อล็อคสิทธิ์แล้ว ระบบลูกจะไม่สามารถส่งสถานะมาทับหรือเปิดใช้งานคืนในรอบ Auto-Sync / Heartbeat ได้อีกต่อไป หากพยายามทับ ระบบ CIAM จะ Reject พร้อมบันทึก Audit Log `SPOKE_OVERRIDE_REJECTED`
   - **Spoke Enterprise Integration Specification v2.11.0:**
     - เพิ่มหมวด **D.7** ใน `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` และ `backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`
     - อัปเดตลิงก์ดาวน์โหลดบนหน้าเว็บและ Revision Changelog Modal เป็น `v2.11.0`
   - **Test Suite Integrity 100%:** เพิ่ม `backend/tests/test_spoke_authority_lock.py` รวมชุดทดสอบ 94/94 passed (100%) และ Frontend `npx tsc --noEmit` 0 errors (100%)

8. **Enterprise In-App 3-Layer Bot Defense & Spoke Framework Specification v2.10.0 (Sprint 53):**
   - **สถาปัตยกรรมป้องกันบอทในแอปพลิเคชัน 3 ชั้น (Zero External Dependency / Zero DNS Migration):**
     - **Layer 1 (Sliding-Window IP Rate Limiter):** ดักจับและจำกัดความถี่ 10 คำขอ / 60 วินาที ต่อ Client IP Address สำหรับ Endpoint ยืนยันตัวตน (`/api/v1/auth/login`) พร้อม Header `Retry-After: {seconds}` ตามมาตรฐาน RFC 6585 และยกเว้น IP ภายในองค์กร (Whitelist: Localhost, Docker Bridge `172.18.0.1`, VPS `157.173.219.153`, HQ WAN `49.231.185.245`)
     - **Layer 2 (Decoy Honeypot Trap):** วางกับดักฟิลด์หลอก `corporate_fax` และ `security_honey` ซ่อนอยู่นอกจอ (`position: absolute; left: -9999px; opacity: 0; pointer-events: none;` พร้อม `tabIndex={-1}`, `aria-hidden="true"`, `autoComplete="off"`) หากบอทหรือสคริปต์กรอกค่าเข้ามา ระบบจะบันทึก Audit Log `BOT_HONEYPOT_DETECTED` และ Reject ทันทีด้วย HTTP 401
     - **Layer 3 (Submission Velocity & Timing Guard):** ตรวจจับความเร็วการส่งฟอร์มผ่าน `form_render_ts` หากส่งเร็วกว่า 400 มิลลิวินาที (< 0.4s) หรือเวลามาจากอนาคต ถือเป็น Script Automation จะถูก Reject ด้วย HTTP 400 และบันทึก Audit Log `BOT_TIMING_VIOLATION`
   - **ประกาศมาตรฐานกลางระบบลูก Spoke Integration Specification v2.10.0 (หมวด F):**
     - เพิ่ม **หมวด 12 (หมวด F): ข้อกำหนดมาตรฐานการป้องกันบอทและการโจมตีแบบ Brute-Force ภายในแอปพลิเคชัน** ใน `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` พร้อมโค้ดตัวอย่างพร้อมใช้สำหรับ Python (FastAPI), Node.js (Express / Next.js) และ React / HTML Frontend Form
     - อัปเดตลิงก์ดาวน์โหลดสเปกบนหน้า `/applications` เป็น `v2.10.0` พร้อมเพิ่มประวัติใน Modal Changelog
   - **ชุดทดสอบความปลอดภัย 100%:** เพิ่ม `backend/tests/test_bot_defense.py` ครอบคลุม Rate Limiting, Honeypot, Timing Guard และ Whitelist รวม 5/5 tests (ทั้งระบบ 92/92 tests ผ่าน 100%) และ Frontend TypeScript `npx tsc --noEmit` 0 errors

9. **SAP B1 Real-Time Monitor & Configurable Interval Alerts (Sprint 52):**
   - **จำกัดผู้รับในโหมดส่งทดสอบเฉพาะคนที่ระบุ & Auto-Heal อีเมล Admin ในฐานข้อมูล (Sprint 51.3):**
     - **สาเหตุที่มีอีเมลคนอื่นติดไปด้วย:** บนหน้าจอมีตัวเลือกเปิดใช้งาน `[✓] ส่งสำเนาให้อีเมลของ Admin ทุกคนที่มีในระบบอัตโนมัติ (Notify All Active Admins)` ซึ่งระบบจะไปดึงอีเมลของ Admin ทุกคนในตาราง `central_iam_admins` มาต่อท้ายรายชื่อผู้รับเสมอ
     - **การแก้ไข:**
       1. ปรับปรุงโหมดทดสอบส่งทันที (`POST /daily-digest/test-send`): กำหนด `include_admins=False` อย่างเคร่งครัด เพื่อให้การกด "ส่งทดสอบ" จะส่งเฉพาะรายชื่อผู้รับที่ระบุไว้ในกล่องข้อความเท่านั้น (เช่น 2 คนที่ระบุ) ไม่รบกวน Admin คนอื่นๆ ในองค์กร
       2. สำหรับรอบอัตโนมัติ 07:00 น.: ยังคงเคารพการตั้งค่า Checkbox หาก Admin ติ๊กเลือกไว้จึงจะรวมอีเมล Admin ทุกคน
       3. เพิ่มกลไก Auto-Heal ใน `initial_data.py`: ทำการสแกนและล้างตัวอักษรหรือวรรณยุกต์แปลกปลอมในคอลัมน์ `AdminUser.email` บนฐานข้อมูล Production อัตโนมัติเมื่อสตาร์ท Service
   - **แก้ไขปัญหา Stray Thai Karant (\u0e4c) ใน Email และปรับปรุงการส่ง Binary Bytes ให้ SMTP Engine (Sprint 51.2):**
     - **สาเหตุข้อผิดพลาดล่าสุด:** ในรายชื่อผู้รับมีตัวอักษรภาษาไทยหรือการันต์ `์` (`\u0e4c`) ติดอยู่ข้างหน้าอีเมล `์nittaya.s@windowasia.com` ซึ่งเมื่อคำสั่ง SMTP รัน `rcpt to:<์nittaya.s...>` ตำแหน่งที่ 9 คือตัวอักษร `\u0e4c` และคำสั่ง `smtplib.sendmail()` พยายาม encode ข้อความด้วย `ascii` ทำให้เกิด Error `'ascii' codec can't encode character '\u0e4c' in position 9`
     - **การแก้ไข:** 
       1. สร้างตัวกรอง `sanitize_email_address` และ `_clean_recipient_list` ด้วย Regex สกัดเฉพาะอีเมลที่เป็น ASCII มาตรฐาน ตัดตัวอักษรแปลกปลอมหรือวรรณยุกต์ภาษาไทยที่อาจพิมพ์พลาดทิ้ง 100% ทั้งใน Backend และ Frontend
       2. เข้ารหัสหัวข้ออีเมลด้วย `email.header.Header(subject, "utf-8")` ตามมาตรฐาน RFC 2047
       3. ส่งข้อมูลอีเมลแบบไบนารี `msg.as_bytes()` เข้า `server.sendmail()` แทน `msg.as_string()` เพื่อป้องกันไม่ให้ Python smtplib นำไปแปลงด้วย ASCII อีกต่อไป
   - **แก้ไขปัญหา API Error [500] ในการทดสอบส่งเมล์ และบันทึกประวัติการส่งลง Audit Logs 100% (Sprint 51.1):**
     - **สาเหตุข้อที่ 1 (PostgreSQL StringDataRightTruncation):** คอลัมน์ `target_username` ในตาราง `iam_audit_logs` ถูกจำกัดไว้ที่ `VARCHAR(100)` เมื่อมีการเปิดตัวเลือก "ส่งสำเนาให้อีเมลของ Admin ทุกคนที่มีในระบบอัตโนมัติ" ทำให้รายชื่ออีเมลผู้รับที่นำมาต่อกันยาวเกิน 100 ตัวอักษร ส่งผลให้ PostgreSQL บน VPS ตัดทรานแซกชันทิ้งและเกิด HTTP 500
     - **การแก้ไข:** ปรับการจัดรูปแบบ `target_username` ให้จำกัดความยาวปลอดภัยไม่เกิน 95 ตัวอักษร เช่น `chaiwat.n@windowasia.com (+3 recipients)` และตัดข้อความส่วนเกินทิ้งอย่างปลอดภัย
     - **สาเหตุข้อที่ 2 (SMTP Sender Syntax):** การส่ง `from_email` แบบมี Display Name เช่น `"Window Asia Central IAM <ciam-alert@windowasia.com>"` เข้าไปยัง `server.sendmail()` โดยตรงทำให้ Mail Server (เช่น Gmail/Office365) ปฏิเสธด้วยข้อผิดพลาด 501 Syntax Error
     - **การแก้ไข:** ใช้ `email.utils.parseaddr` สกัด Envelope Address ที่สะอาดบริสุทธิ์ (`ciam-alert@windowasia.com`) ส่งเข้า `server.sendmail()` พร้อมรองรับการตัดช่องว่างใน 16-character App Password ของ Google Workspace
     - **รองรับพอร์ต 465 (SSL) คู่กับ 587 (STARTTLS):** เพิ่มการสลับไปใช้ `smtplib.SMTP_SSL` อัตโนมัติเมื่อกำหนดพอร์ต 465
     - **สถาปัตยกรรม Error Handling & Rollback Resilience:** ครอบฟังก์ชัน `send_daily_digest_email` ด้วย `try...except` ชั้นนอกสุด หากการส่งล้มเหลวหรือเกิด Exception ใดๆ จะทำ `db.rollback()` และบันทึกประวัติ `IamAuditLog` ด้วยสถานะ `FAILED` เสมอ ไม่มีวันเกิด Unhandled 500 Error หลุดไปยังหน้าเว็บอีกต่อไป
     - **Unit Tests Coverage:** เพิ่มการทดสอบความยาวผู้รับ, การจำลอง SMTP ล้มเหลว, และการสกัด Envelope รวม 7/7 tests ผ่าน 100% (ชุดทดสอบทั้งระบบ 81/81 passed 100%)

10. **Daily Security & Identity Email Digest (07:00 AM) & SMTP Engine (Sprint 51):**
   - **ระบบรายงานสรุปความเสี่ยงและสถานะประจำวันทางอีเมล (Executive Morning Digest):**
     - กำหนดเวลาส่งอัตโนมัติรอบเช้า **07:00 น.** (Asia/Bangkok) หลังรอบ Auto-Sync 04:00 น. เพื่อให้ผู้บริหาร IT และ Admin ได้รับรายงานสรุปก่อนเริ่มงาน
     - สร้าง Backend Engine `backend/app/services/daily_digest_service.py`:
       - ใช้มาตรฐาน `smtplib` ของ Python ผ่าน `asyncio.to_thread` รวดเร็ว ไม่บล็อก Event Loop รองรับ STARTTLS และการตั้งค่าพอร์ต 587/465
       - ระบบ Masking รหัสผ่าน SMTP ไม่เปิดเผยรหัสผ่าน และเก็บข้อมูลใน `system_settings` (`daily_email_digest_schedule`)
       - บันทึกประวัติการส่งลงใน `IamAuditLog` (`action_type: "DAILY_EMAIL_DIGEST"`, status: `SUCCESS`/`FAILED`) ตรวจสอบย้อนกลับได้เสมอ
     - **Executive HTML Email Template สไตล์ Window Asia (Deep Navy `#0b1329` & Clean Slate):**
       - แถบสถานะความเสี่ยงภาพรวม (Risk Posture Banner): 🟢 LOW / 🟡 MEDIUM / 🔴 HIGH
       - การ์ดสรุป KPI 4 มิติ: ตัวตนทั้งหมด, ใช้งานใน AD, บัญชีผีตกค้าง (Ghost Accounts), ระบบลูกออนไลน์
       - ตารางบัญชีผีตกค้าง (Ghost Accounts / Discrepancies) ระบุชื่อ Username แผนก และระบบที่ยังค้างสิทธิ์
       - ตารางความพร้อมระบบลูก (Spoke Apps Online/Offline) และผลการซิงก์รอบ 04:00 น.
       - สรุปการตัดสิทธิ์พนักงาน (Offboardings) และการแก้ไขสิทธิ์ Admin ในรอบ 24 ชั่วโมง
       - ปุ่ม Call to Action (CTA) ลิงก์ตรงสู่ Central IAM Console
     - **Background Scheduler Integration (`backend/app/services/scheduler.py`):**
       - ตรวจสอบเวลาส่งประจำวัน (Default `07:00`) และส่งอีเมลอัตโนมัติพร้อมป้องกันการส่งซ้ำในวันเดียวกัน (`last_run_date`)
     - **REST API Endpoints (`backend/app/api/v1/dashboard.py`):**
       - `GET /api/v1/dashboard/daily-digest`: ดึงค่าคอนฟิกและพรีวิวตัวเลข KPI
       - `PUT /api/v1/dashboard/daily-digest`: อัปเดตการตั้งค่ากำหนดเวลา SMTP และผู้รับ
       - `POST /api/v1/dashboard/daily-digest/test-send`: ส่งอีเมลทดสอบทันที
       - `GET /api/v1/dashboard/daily-digest/preview-html`: แสดงผล HTML Email Preview ในเบราว์เซอร์
     - **Admin UI Settings & Dynamic Preview Modal (`frontend/src/app/settings/page.tsx`):**
       - เพิ่มการ์ดตั้งค่า Daily Morning Digest พร้อมตัวเลือกเปิด/ปิด, ตั้งเวลา, จัดการ SMTP Server, ช่องกรอกอีเมลผู้รับ
       - ตัวเลือก "ส่งสำเนาให้อีเมลของ Admin ทุกคนที่มีในระบบอัตโนมัติ"
       - ปุ่ม **[ 👁️ ดูตัวอย่างอีเมล (Preview) ]** เปิด Modal แสดงเทมเพลตอีเมลจริงผ่าน iframe
       - ปุ่ม **[ ⚡ ส่งทดสอบทันที ]** พร้อมแสดงผลลัพธ์การส่งและประเมินระดับความเสี่ยง
     - **Unit Tests Coverage:** เพิ่ม `backend/tests/test_daily_email_digest.py` ครอบคลุมการตั้งค่า, การคำนวณ KPI, การเรนเดอร์ HTML, API endpoints และการส่งเมลแบบ Mock (ผ่าน 4/4 tests 100%)

11. **Hermes.N Local Account AD Isolation & Auto-Heal Fix (Sprint 50):**
   - **แก้ปัญหาบัญชี Hermes.N แสดงสถานะอยู่ใน AD และ Active ผิดพลาด:**
     - สาเหตุเดิม: ใน `backend/app/initial_data.py` เดิมมี seed data ที่ระบุ `Hermes.N` มี `is_active_in_ad: True` และมี mapping กับ `ad` role `Domain Users` ทำให้ทุกครั้งที่ container start จะ overwrite ค่าเป็น Active ใน AD เสมอ
     - แก้ไข: ปรับ seed data ของ `Hermes.N` ให้ `is_active_in_ad: False` และถอด `app: ad` ออก พร้อมใส่ auto-heal ใน `initial_data.py` ให้ลบ `AppAccountMapping` ของ AD ทิ้ง, ตั้ง `is_approved_exception = True` และ `exception_type = "LOCAL_ACCOUNT"`
     - ใน `backend/app/api/v1/directory.py`: เพิ่มการตรวจสอบ `is_local_acc` หากเป็น `LOCAL_ACCOUNT` หรือชื่อ `hermes.n`, `pinyada.s`, `winmonpan.p` จะตัด mapping `ad` และกำหนด `effective_ad_active = False` ทันที ป้องกันไม่ให้ขึ้นจุดเขียว AD และไม่แสดงป้าย `• AD`
   - **ชี้แจงสถาปัตยกรรม M2M Sync ระหว่าง IRM กับ CIAM:**
     - CIAM ดึงข้อมูล (Pull) จาก IRM ผ่าน M2M API ทุก 04:00 น. หรือเมื่อกดปุ่ม "ซิงก์ข้อมูล" บนหน้า `/applications`
     - เพื่อให้การ Disable จากฝั่ง IRM ส่งผลมายัง CIAM แบบทันที (Instant Realtime) จำเป็นต้องมี Outbound Webhook ยิงจากฝั่ง IRM กลับมาแจ้ง CIAM เมื่อมีการ toggle status ผู้ใช้

12. **True 2-Way Bi-directional Status Sync, Origin Tracking & Spoke Spec v2.9.0 (Sprint 49):**
   - **แก้ปัญหาสิทธิ์เด้งกลับและบัญชีหายแบบถาวร (Two-Way Synchronization with Origin Tracking):**
     - กำหนดหลักการ "ใครเริ่มก่อน ส่งผลให้อีกฝั่งด้วย พร้อมป้ายระบุที่มาชัดเจน (First-Action Wins with Origin Tracking)":
       - **ถ้า Spoke เริ่มก่อน (Spoke-Initiated):** หากแอดมินระบบลูกปิดสิทธิ์ (Disable) หรือเปิดสิทธิ์ในระบบตนเอง เมื่อส่งข้อมูลผ่าน Heartbeat หรือ Sync ระบบ CIAM จะยอมรับสถานะตามทันที ปรับ `is_active_in_app = false/true`, แปะป้าย `status_origin = 'SPOKE_APP'`, และ **ไม่ส่งคำสั่ง `PROVISION_USER` หรือ `ENABLE_USER` ไปบังคับเปิดคืนให้ Spoke เด็ดขาด**
       - **ถ้า CIAM เริ่มก่อน (CIAM-Initiated):** เมื่อแอดมินปิด/เปิดสิทธิ์จาก CIAM Console จะส่งคำสั่งไปยัง Spoke ตามปกติ และบันทึก `status_origin = 'CIAM_ADMIN'`
       - **ป้องกันบัญชีหาย (No Blind Deletion):** ปรับแก้ `scheduler.py` ยกเลิกการลบ `AppAccountMapping` ทิ้งแบบเงียบๆ หากเป็นสิทธิ์ที่มอบหมายจาก CIAM แต่ Spoke ยังไม่ได้สร้าง จะคงสถานะไว้เป็น `PENDING_PROVISION` เพื่อรอให้ระบบลูกสร้างหรือผู้ใช้ล็อกอินครั้งแรก
   - **Database Model & Auto-Migration:**
     - เพิ่มฟิลด์ `status_origin`, `status_updated_at`, `status_reason` ใน `app_account_mappings` พร้อม Auto-migration ใน `initial_data.py`
   - **Frontend UI & Visualization:**
     - ใน `/directory` หน้าตารางหลักและหน้าต่างรายละเอียดพนักงาน: แสดง Badge ระบุแหล่งที่มาของการเปลี่ยนสถานะ เช่น `🟡 ปิดจาก MTPulse`, `⚪ ปิดโดย CIAM Admin`, `⏳ รอสร้างในระบบลูก (Pending Provision)` พร้อม Tooltip บอกวันเวลาและเหตุผล
     - ใน `/applications`: อัปเดตปุ่มดาวน์โหลดสเปกเป็น `v2.9.0` และเพิ่มบันทึก Revision Changelog ในคู่มือ Dev
   - **Framework Specification v2.9.0:**
     - อัปเดต [SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md) และ `backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` เป็นเวอร์ชัน **2.9.0** เพิ่มหมวด D.6 กำหนดมาตรฐาน 2-Way และข้อบังคับ SSO Callback Inactive Guard สำหรับทีมผู้พัฒนาระบบลูกทุกระบบ
   - **Test Suite 100%:** Pytest ผ่าน 74/74 tests (100%), Frontend TypeScript `npx tsc --noEmit` 0 errors (100%)

13. **Remote Desktop Spoke Application (WA-RDT2) with SAP B1 RBAC & Dynamic RDP Generation (Sprint 48):**
   - **เพิ่ม Spoke App สำหรับ Windows Terminal / RDS Server `WA-RDT2`:**
     - เพิ่ม `wa_rdt2` ใน `backend/app/initial_data.py` (`connector_type: "RDP"`, `network_policy: "VPN_ONLY"`, `vpn_restriction_mode: "LOCK_WITH_BANNER"`, `portal_launch_url: "/api/v1/oauth/portal/rdp/wa_rdt2.rdp"`, `category: "การเงินและ ERP"`) พร้อมระบบ Auto-Heal อัตโนมัติเมื่อ Start Service
   - **ระบบคัดกรองสิทธิ์และ RBAC เฉพาะผู้ที่มีบัญชี SAP B1 (Strict SAP B1 Account Entitlement):**
     - ใน [`backend/app/api/v1/oauth.py`](file:///d:/Python/Central-IAM/backend/app/api/v1/oauth.py):
       - `get_portal_apps()`: ผู้ใช้งานทั่วไปจะมองเห็นการ์ด `WA-RDT2` บน SSO Portal **เฉพาะเมื่อมีบัญชีที่ Active ในระบบ SAP B1 (`sap_b1`) เท่านั้น** หากไม่มีสิทธิ์ SAP B1 การ์ดนี้จะไม่ปรากฏบน Portal ของผู้ใช้โดยเด็ดขาด
       - `launch_portal_app()`: ตรวจสอบสิทธิ์ย้ำอีกชั้นก่อนออก Ticket หากไม่มี Mapping กับ SAP B1 จะปฏิเสธด้วย HTTP 403 Forbidden ทันที
   - **Dynamic RDP Configuration Generator (`GET /api/v1/oauth/portal/rdp/{filename}`):**
     - สร้าง Endpoint ให้บริการไฟล์ `.rdp` (MIME `application/x-rdp`) ไดนามิก โดยกำหนด Host ปลายทางคือ `WA-RDT2`, บังคับต่อ VPN/เครือข่ายภายใน (HO, FAC), พร้อมกรอกโดเมน `WINDOWASIA\{sap_username}` และเปิดโหมด Multimonitor, Clipboard redirection และ CredSSP support ให้โดยอัตโนมัติ
   - **Frontend SSO Portal Integration (`frontend/src/app/portal/page.tsx`):**
     - เพิ่ม Theme การ์ดสำหรับ `wa_rdt2`: ไอคอน `Monitor` โทนสีน้ำเงินเข้ม-สเลท (Slate & Deep Navy), แสดงปุ่ม `เปิด Remote Desktop (.rdp)` พร้อมไอคอน `Download`
     - ใน `handleLaunch()`: เมื่อคลิกการ์ดที่เป็นประเภท RDP ระบบจะทำการดาวน์โหลดไฟล์ `wa-rdt2.rdp` โดยตรงบนแท็บเดิมทันที เพื่อให้ระบบปฏิบัติการ Windows เปิด Remote Desktop Connection โดยไม่ต้องเปลี่ยนหน้าจอหรือรบกวนเซสชัน SSO Portal
   - **Unit Tests Coverage:**
     - เพิ่ม `test_wa_rdt2_portal_entitlement_and_rdp_download` ใน [`backend/tests/test_oauth_oidc_flow.py`](file:///d:/Python/Central-IAM/backend/tests/test_oauth_oidc_flow.py) ครอบคลุมการบล็อก User ที่ไม่มี SAP B1, การอนุญาต User ที่มี SAP B1, และตรวจสอบโครงสร้างเนื้อหาไฟล์ `.rdp` ไดนามิก (ผ่าน 100%)

14. **AI Copilot Full Analytical Parity, RBAC Enforcement, Strict Read-Only & Zero-Training Data Sovereignty Governance (Sprint 47 — Commits `a4688ff`, `5027f34`):**
   - **100% Read & Analytical Parity (แสดงผลและคำนวณได้ครบทุกหน้าจอที่มีใน CIAM):**
     - เพิ่ม MCP Tool `ciam_get_dashboard_summary()` ใน [`backend/app/mcp/server.py`](file:///d:/Python/Central-IAM/backend/app/mcp/server.py) เพื่อให้ AI Copilot คำนวณและแสดง KPI ทั้งหมดของหน้าแดชบอร์ด (`/`) ได้แก่ จำนวนตัวตนรวม, Active/Inactive ใน AD, **ตารางสรุปผู้ใช้งานแยกตามแผนก (`department_breakdown`)**, สรุปจำนวนบัญชีรายระบบลูก (`spoke_account_breakdown`), จำนวน Ghost Accounts, จำนวน Approved Exceptions และตารางเวลา Auto-Sync (04:00 น.)
     - เพิ่ม MCP Tool `ciam_preview_offboarding_impact(username)` สำหรับจำลองการตรวจสอบผลกระทบก่อนตัดสิทธิ์ (`/offboarding` Impact Preview) แบบ Read-Only 100%
     - เพิ่ม MCP Tool `ciam_get_portal_my_access(username)` สำหรับตรวจสอบสิทธิ์ SSO Portal ของตนเอง (`/portal`) และเพิ่มตัวกรอง `search` ใน `ciam_get_audit_logs()`
   - **Strict Role-Based Access Control (ทำงานตามสิทธิ์ของผู้ใช้ที่ล็อกอิน):**
     - ใน [`backend/app/services/ai_service.py`](file:///d:/Python/Central-IAM/backend/app/services/ai_service.py) บังคับตรวจ `current_user.role`:
       - `SUPER_ADMIN` / `ADMIN` / `AUDITOR`: เข้าถึงข้อมูลวิเคราะห์และแสดงผลได้ทุกฟังก์ชันของ CIAM
       - `PORTAL_USER`: ถูกจำกัดสิทธิ์ให้เรียกได้เฉพาะ `ciam_get_portal_my_access` ของ `current_user.username` เองเท่านั้น ไม่สามารถดูข้อมูลพนักงานคนอื่น, Ghost Accounts หรือ Audit Logs ขององค์กรได้
   - **Strict Read-Only / Zero-Mutation Policy (ห้ามแก้ไข/อัปเดต/ตัดสิทธิ์ใดๆ บนแอปเด็ดขาด):**
     - กำหนด `READ_ONLY_ALLOWED_TOOLS` และ `FORBIDDEN_MUTATION_TOOLS` (`ciam_deprovision_user`, `ciam_reactivate_user`, `ciam_dispatch_spoke_command`) บล็อกในระดับโค้ด `execute_internal_mcp_tool()`
     - เพิ่ม `is_mutation_command_intent()` เมื่อผู้ใช้สั่งให้ AI Copilot ตัดสิทธิ์/ปลดล็อก/ลบ/แก้ไขข้อมูล ระบบจะปฏิเสธการแก้ไขอย่างสุภาพ พร้อมรัน `ciam_preview_offboarding_impact` เพื่อแสดงข้อมูลผลกระทบแบบ Read-Only และแนะนำเมนูหน้าเว็บที่ถูกต้องให้ผู้ดูแลระบบไปกดดำเนินการเอง
   - **Strict Zero-Training & Enterprise Data Sovereignty Policy (ห้ามนำข้อมูลทั้งหมดบน App หรือ System ไป Train AI หรือใช้นอกองค์กรโดยเด็ดขาด):**
     - สร้าง `ZERO_TRAINING_PRIVACY_HEADERS` (`X-No-Model-Training: true`, `X-Data-Retention: none`, `X-OpenAI-Data-Usage-Opt-Out: true`, `Cache-Control: no-store, no-cache, private`) และตั้งค่า `"store": False` ในทุกคำขอที่ส่งไปยัง LLM API
     - สร้าง `sanitize_context_for_privacy()` (DLP Scrubber) เพื่อคัดกรองและปิดบังรหัสผ่าน (`hashed_password`), `api_key`, `client_secret`, `private_key` ออกจาก Context 100% ก่อนประมวลผล
     - แสดงป้ายรับรอง `Read-Only • Zero-Training (ไม่นำข้อมูลไป Train/ใช้นอกองค์กร)` บนหน้าต่างแชท [`CiamCopilotWidget.tsx`](file:///d:/Python/Central-IAM/frontend/src/components/ai/CiamCopilotWidget.tsx) และหน้า [`settings/page.tsx`](file:///d:/Python/Central-IAM/frontend/src/app/settings/page.tsx)
   - **บันทึกขอบเขต AI Copilot ลงใน Spoke Framework ([`SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md) หมวด E ข้อ 11.1–11.5):** กำหนดเป็นกฎเหล็กมาตรฐานกลางสำหรับ CIAM และทุกระบบลูก (Spoke Apps) พร้อมซิงก์ไฟล์เข้า `backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`

15. **Proactive Zero-Action Session Auto-Logoff Watchdog & App Client Logout Return to SSO Portal (Sprint 46 — Commits `a0d9fb1`, `b9a5ec0`, `db5b8c3`, `b23c3e9`):**
   - **สาเหตุปัญหาเดิม:** หน้า SSO Portal (`/portal`) และ Admin Console เดิมตรวจสอบเซสชันหมดอายุเฉพาะเมื่อผู้ใช้คลิกปุ่มที่ยิง API แล้วได้ HTTP 401 เท่านั้น (อายุ Token `ACCESS_TOKEN_EXPIRE_MINUTES = 480` นาที / 8 ชม.) หากเปิดหน้าจอทิ้งไว้เฉยๆ จะไม่ตัดออกจากระบบเอง
   - **สร้าง Proactive Session Watchdog ([`frontend/src/lib/session.ts`](file:///d:/Python/Central-IAM/frontend/src/lib/session.ts)):** ติดตั้งระบบจับเวลาถอยหลังแบบ Real-Time (`useSessionWatchdog`) ตรวจสอบ **Portal Idle Timeout (30 นาที)** และ **JWT Absolute Expiration (8 ชั่วโมง)** พร้อม Server Heartbeat (`/api/v1/auth/me` ทุก 60 วินาที) และ Cross-Tab Sync เมื่อเปิดหน้า SSO Portal ทิ้งไว้ครบ 30 นาทีโดยไม่ไปที่ระบบลูก ระบบจะสั่ง **Logoff ทันทีโดยไม่ต้องรอให้ User คลิกหรือกระทำการใดๆ** พร้อมแสดงป้ายนับเวลา `เซสชัน MM:SS` บนหัวเว็บ `/portal`
   - **ไม่คิด Idle Time ของ SSO Portal ขณะผู้ใช้อยู่ใน App Client (Spoke App) & กด Logout จาก App Client แล้วกลับมาหน้า `/portal` ทันที:**
     1. **เมื่อกดเปิด App Client จาก `/portal` หรือผ่าน `/oauth/authorize`:** ระบบเรียก `markNavigatingToSpokeApp()` (`ciam_in_spoke_app = "1"`) เพื่อ **หยุดนับ Idle Time 30 นาทีของ SSO Portal** ตลอดเวลาที่ผู้ใช้กำลังทำงานอยู่ในระบบลูก (เช่น IRM, MTPulse, QMS)
     2. **เมื่อผู้ใช้กด Logout จากหน้า App Client (เช่น กดออกจากระบบใน IRM หรือวิ่งมาที่ `/oauth/logout` / `/portal`):** ระบบตรวจสอบเฉพาะอายุ JWT Token หลัก (`checkTokenValidOnReturn()`) โดยไม่นำเวลาที่อยู่ใน App Client มาคิดเป็น Idle Time แล้วพาผู้ใช้ **กลับมาที่หน้า SSO Portal (`https://ciam.windowasia.com/portal`) ของ CIAM ทันที** พร้อมรีเซ็ตตัวนับ Idle Time ของหน้า SSO Portal เริ่มต้นใหม่ที่ `30:00` นาที!
     3. **กรณีผู้ใช้กด Logout เอง (`performManualLogout`):** เมื่อกดปุ่ม `ออกจากระบบ` บนหน้า SSO Portal หรือ Admin Console ระบบจะตั้งแฟล็ก `ciam_manual_logout` เพื่อไม่ให้ Watchdog แทรกแซง และพาไปหน้า `/login` ที่สะอาด **โดยไม่แสดงกล่องข้อความเตือนเรื่องเซสชันหมดอายุ (แสดงเฉพาะกรณีเซสชันหมดเวลา Idle 30 นาที หรือ JWT 8 ชม. หมดอายุจริงเท่านั้น)**
   - **แก้ไข Remote MCP Routing (`/mcp/sse` และ `/api/v1/mcp/sse`):** เพิ่ม `PathPrefix(/mcp)` ใน Traefik rule ของ `docker-compose.yml`, เพิ่ม `BACKEND_INTERNAL_URL=http://api:8001` ตอน Build ใน `frontend/Dockerfile`, และ Mount MCP App ทั้งที่ `/api/v1/mcp` และ `/mcp` ใน `backend/app/main.py` เพื่อให้เรียก `/mcp/sse` หรือ `/api/v1/mcp/sse` ได้โดยไม่ติด HTTP 500 จาก Next.js rewrite (ตอบ `401 UNAUTHORIZED_MCP_ACCESS` เมื่อไม่ใส่ Key และเชื่อมต่อ SSE ได้ทันทีเมื่อใส่ Bearer Key)

13. **AI Copilot Specific Username Search Extraction & Active AD Priority Ranking (Sprint 45):**
   - **สาเหตุปัญหาที่พบ:** เมื่อผู้ใช้ถาม AI Copilot ถึงบัญชีเฉพาะเจาะจง เช่น `"Chaiwat.N ตรวจดูดีๆ"` ระบบ `detect_tool_intent` เดิมไม่ได้สกัดชื่อบัญชีไปใส่ในพารามิเตอร์ `search` ของ `ciam_list_users` (หรือกรณีไม่มีคีย์เวิร์ดคำว่า `"ผู้ใช้"` ก็จะไม่เรียก Tool เลย) และเมื่อเรียก `ciam_list_users(limit=30)` โดยไม่มี `search` ระบบเรียงลำดับตาม ASCII (`username.asc()`) ทำให้ 30 รายการแรกเป็นบัญชีสาขาที่ขึ้นต้นด้วยตัวเลข (`01-WS_...`, `03-WS_...`) ส่งผลให้ AI มองไม่เห็น `Chaiwat.N` และเข้าใจผิดว่าไม่มีในระบบ
   - **เพิ่มฟังก์ชัน `extract_user_search_term` ใน `ai_service.py`:** สกัดชื่อบัญชีรูปแบบ `Firstname.L` (เช่น `Chaiwat.N`), อีเมล, หรือคำค้นชื่อคนจากข้อความปัจจุบันและประวัติการสนทนา แล้วส่งเข้า `ciam_list_users(search=..., limit=50)` โดยตรง แม้ผู้ใช้พิมพ์แค่ `"Chaiwat.N ตรวจดูดีๆ"` ก็จะเรียกค้นหาทันที
   - **จัดเรียง Active AD Users ขึ้นก่อนใน `ciam_list_users` (`mcp/server.py`):** เปลี่ยนการเรียงลำดับเป็น `MasterIdentity.is_active_in_ad.desc(), MasterIdentity.username.asc()` เพื่อให้พนักงานจริงใน AD แสดงก่อนรหัสสาขา `01-WS_...` เสมอ พร้อมรองรับ Fallback ค้นหาด้วยชื่อต้น (Prefix) และแก้ไขการคำนวณ `is_ad_account` ให้ตรวจเช็คจาก `is_active_in_ad` และ `has_ad_spoke` อย่างถูกต้อง

14. **Identity Unification (`Duanghathai.P` <-> `Duanghatai.P`) & Phonetic Directory Search + Facebook Technical Article (Sprint 44):**
   - **รวมตัวตนบน Production สำเร็จทันที:** ผสานบัญชี `Duanghatai.P` (ID 427 จาก SAP B1) เข้ากับตัวตนหลักใน Active Directory `Duanghathai.P` (`Duanghathai Phasuk` แผนก `AC`, ID 164) ทำให้แสดงสถานะ 🟢 Active ใน AD พร้อมผูกสิทธิ์ `AD` และ `SAP_B1` ครบในแถวเดียว
   - **เพิ่ม Phonetic Transliteration Matching (`thai` <-> `tai`):** อัปเดต `scheduler.py` (`persist_spoke_inventory`), `initial_data.py`, และ `directory.py` (`sync_active_directory_users`) ให้จับคู่ตัวสะกด `thai` <-> `tai` อัตโนมัติ ป้องกันไม่ให้การซิงก์ SAP B1 รอบถัดไปสร้างแถวซ้ำขึ้นมาอีก
   - **ขยายระบบค้นหาใน User Directory & MCP Tool (`list_users` & `ciam_list_users`):** รองรับการค้นหาด้วย `app_username` ของระบบลูก และคำค้นหาแบบเทียบเสียง (`Duanghatai.P` หรือ `Duanghathai.P`) ให้แสดงผลตัวตนหลักได้ตรงกัน 100%
   - **จัดทำบทความเชิงวิชาการและภาพประกอบสถาปัตยกรรมสำหรับโพสต์ Facebook (`docs/facebook_article/`):** สร้างบทความฉบับเต็มพร้อมภาพ Infographic 3 ภาพ (`01_ciam_cover_architecture.jpg`, `02_ciam_pain_vs_solution.jpg`, `03_ciam_hybrid_3_modes.jpg`) ใน `docs/facebook_article/FACEBOOK_POST_CIAM.md`

15. **Spoke Spec v2.8.0 Synchronized across Backend & Frontend (Sprint 43):**
   - **ซิงก์ไฟล์สเปกสู่โฟลเดอร์ Backend:** ทำการคัดลอก `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` v2.8.0 (ที่มีหมวด E: In-App AI Copilot & MCP Tools) เข้าสู่โฟลเดอร์ `backend/` ซึ่งเป็น Build Context ของ Docker Container `/app` ทำให้ Backend ให้บริการไฟล์ v2.8.0 จริง
   - **ปรับปรุง API Endpoint `/applications/spec/download`:** อัปเดตการดึงเวอร์ชันไดนามิกและ fallback เป็น `v2.8.0` ใน `backend/app/api/v1/applications.py` และอัปเดต `tests/test_api_flow.py` ให้ตรวจเช็ค `v2.8.0` (ผ่าน 100%)
   - **ปรับปรุงปุ่มดาวน์โหลดและ Modal บน Frontend:** ปรับปุ่มดาวน์โหลด `📥 สเปกเชื่อมต่อ (.md v2.8.0)` ใน `frontend/src/app/applications/page.tsx` และเปลี่ยนการตั้งชื่อไฟล์ดาวน์โหลดให้อ่านจาก `Content-Disposition` แบบไดนามิก พร้อมเพิ่มรายละเอียดสเปก v2.8.0 ลงในแท็บประวัติการปรับปรุง (Revision Changelog) ในป๊อปอัปคู่มือ Dev

16. **SSO Portal Muted Gray UI for Unavailable & VPN-Locked Apps (Sprint 42):**
   - **ปรับโทนสีการ์ดระบบที่ยังไม่พร้อมใช้งาน (MTPulse VPN Locked / Offline / Disabled):** เปลี่ยนจากการ์ดสีขาวขอบส้มสดใส เป็นโทนสีเทาหม่น (`bg-slate-100/70`, `border-slate-300`, `opacity-80`)
   - **ไอคอน 3D Grayscale:** แปลงสีไอคอนระบบลูกที่ล็อกหรือไม่พร้อมใช้งาน (เช่น ไอคอนชีพจรสีส้มของ MTPulse) ให้เป็นสีเทา Muted Grayscale (`bg-slate-200 text-slate-400 grayscale`) ตัดความสดใสออกทั้งหมด
   - **ป้ายสถานะและปุ่มกดสีเทาชัดเจน:** เปลี่ยนป้าย `ต้องต่อ VPN` และปุ่ม `ต่อ VPN แล้วตรวจใหม่` ให้เป็นโทนสีเทา Slate เพื่อให้ผู้ใช้งานมองเห็นความแตกต่างได้ทันทีว่าระบบยังไม่พร้อมใช้งาน ต้องต่อ VPN เสียก่อน จึงจะไม่สับสนกับการ์ดระบบงานที่พร้อมใช้งาน (สีขาว ขอบสดใส ปุ่มไล่เฉดสีฟ้า-ส้ม-ม่วง)
   - **ปรับข้อความส่วนหัว Greeting Bar:** ปรับข้อความ `{apps.length} ระบบพร้อมใช้งาน` เป็น `{apps.length} ระบบงานที่ได้รับสิทธิ์` เพื่อความถูกต้องชัดเจนตามสถานะสิทธิ์ของผู้ใช้

17. **AI Factual Grounding, Zero-Hallucination Policy & MCP Parameter Alignment (Sprint 41):**
   - **แก้ไข Tool Signature Mismatch 100%:** แก้ไข `execute_internal_mcp_tool` ใน `backend/app/services/ai_service.py` ให้ส่งอาร์กิวเมนต์ตรงกับฟังก์ชันจริงใน `server.py` (`ciam_list_users`, `ciam_get_spoke_data`, `ciam_get_audit_logs`) ไม่เกิด Exception จากพารามิเตอร์ผิดพลาดอีกต่อไป
   - **เพิ่มตัวกรองระบบลูกใน `ciam_list_users`:** เพิ่มพารามิเตอร์ `app_code` ใน `ciam_list_users` เพื่อให้สามารถค้นหาและนับจำนวนบัญชีที่ผูกกับระบบลูกแต่ละระบบ (MTPulse, IRM, SAP, pfSense) ได้ตรงเป๊ะกับหน้าทะเบียนผู้ใช้ (`/directory`)
   - **สร้าง Context-Aware Intent Detection:** ปรับปรุง `detect_tool_intent` ให้ตรวจจับบริบทจากประวัติการสนทนา 4 ข้อความย้อนหลัง ทำให้เมื่อผู้ใช้ถามคำถามต่อเนื่อง (เช่น "แล้วแสดงในหน้าทะเบียนกี่บัญชี", "ยืนยันใช่ไหม") ระบบยังคงระบุระบบลูก (เช่น MTPulse) ได้อย่างแม่นยำ
   - **บรรจุ Zero-Hallucination & Anti-Sycophancy Policy:** เพิ่มกฎเหล็กใน System Prompt และ Context Injection ให้ AI ยึดตัวเลขจริงจาก Tool Context 100% ห้ามเออออหรือตอบรับ "ยืนยันตามนี้ครับ" กับตัวเลขที่ผู้ใช้ถามนำเด็ดขาด หากตัวเลขไม่ตรง (เช่น ผู้ใช้ถาม 120 บัญชี แต่ข้อมูลจริงมี 6 บัญชี) AI จะปฏิเสธและแก้ไขตัวเลขจริงจากฐานข้อมูลทันที
   - **Explicit Factual Summaries ใน MCP Return:** เพิ่มฟิลด์ `summary`, `total_users_in_directory`, `total_accounts_in_directory` ในผลลัพธ์ของ Tool เพื่อให้ LLM อ่านและเข้าใจตัวเลขได้ทันที

18. **Central IAM In-House AI Copilot, Remote MCP Server & Spoke Framework (Sprint 40):**
   - **Phase 1: Central IAM Core MCP Server (Remote Cloud Transport):**
     - พัฒนา MCP Server ด้วย SDK `mcp` (v2.3) ติดตั้ง Enterprise Tools รองรับการเชื่อมต่อข้าม Cloud ผ่าน Remote SSE Transport (`https://ciam.windowasia.com/mcp/sse` และ `/api/v1/mcp/sse`) ป้องกันด้วย `RemoteMcpAuthMiddleware` รองรับ Bearer token (Admin JWT, `MCP_API_KEY`)
     - มีไฟล์คอนฟิก `mcp_config.json` สำหรับเชื่อมต่อ Cursor, Antigravity IDE, Claude Desktop
   - **Phase 2: In-House AI Copilot & Settings UI บนหน้าเว็บ Central IAM:**
     - สร้าง Backend AI Engine: `schemas/ai.py`, `services/ai_service.py`, `api/v1/ai.py` รองรับ Provider ยอดนิยม (Google Gemini, OpenAI, Anthropic, Local Ollama, Custom API) พร้อม Zero-Cost Fallback ทำงานร่วมกับ MCP Tools อัตโนมัติแม้ไม่มี External API Key
     - สร้างหน้าจอตั้งค่าใน `settings/page.tsx`: Section **AI Copilot & Intelligence Engine** มีปุ่ม On/Off Toggle, ช่องกรอกและ Masking API Key, และปุ่ม **[ ⚡ ทดสอบเชื่อมต่อ (Test Connection) ]**
     - สร้าง Floating Chat Widget `components/ai/CiamCopilotWidget.tsx` ฝังลงใน `AppShell.tsx` แสดงผลเมื่อเปิดใช้งาน AI Copilot เท่านั้น
   - **Phase 3: Spoke Enterprise Integration Specification (v2.8.0):**
     - อัปเดต [SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md) เป็นเวอร์ชัน **2.8.0**
     - เพิ่ม **หมวด E: ข้อกำหนดมาตรฐานการพัฒนา In-App AI Copilot & MCP Tools ประจำระบบลูก** ให้คำแนะนำในการสร้างตาราง `system_settings` (`ai_copilot_enabled`, `ai_api_key`), กฎการปิดหน้า Chat เมื่อไม่มี Key, และโค้ดตัวอย่าง Backend/Frontend สำหรับทีมผู้พัฒนาระบบลูก (MTPulse, IRM, QMS, SAP B1 Service)
   - **Test Suite 100%:** Pytest ผ่าน 72/72 tests (100%), Frontend TypeScript `npx tsc --noEmit` 0 errors (100%)

19. **Spoke UI Consolidation & AD Sync 500 Fix (Sprint 39):**
   - **ลบสวิตช์ซ้ำซ้อนใน Modal:** นำสวิตช์เปิด/ปิด Spoke ออกจากป๊อปอัปตั้งค่าระบบ (`applications/page.tsx`) เนื่องจากหน้าการ์ดหลักมีสวิตช์เปิด/ปิดอยู่แล้ว และปรับฟอร์มส่วนหัวเป็น 3 คอลัมน์กว้างสบายตา
   - **รวมปุ่มตั้งค่าระบบลูกเป็นการตั้งค่าเดียว (Unified Settings Modal):** รวมปุ่มแยกตามประเภทระบบ (`SAP B1`, `AD Settings`, `M365`) เข้าเป็นปุ่มเดียว `[ ⚙️ ตั้งค่าเชื่อมต่อ ]` โดยเมื่อกดปุ่ม ระบบจะสลับไปแท็บที่ถูกต้องของระบบนั้นๆ โดยอัตโนมัติ (AD_PROXY, SAP_B1, M365, SSO, M2M)
   - **แสดง Base URL เต็มไม่ถูกตัดทอน:** ปรับการแสดงผล URL ปลายทางบนการ์ดระบบลูกให้แสดง URL เต็ม ไม่ตัดคำด้วย `...` (ใช้ `break-all`)
   - **แก้ไขบั๊ก 500 NameError ในการซิงก์จาก AD:** แก้ไข `backend/app/api/v1/directory.py` ที่เรียกใช้ `func.lower()` แต่ไม่ได้ import `func` จาก `sqlalchemy` ทำให้เกิด HTTP 500 เมื่อกดปุ่ม "ซิงก์จาก AD" ในหน้าทะเบียนผู้ใช้

20. **Shop Accounts Sanitization from AD Filter & Spokes Matrix (Sprint 38 - บัญชี WA-Shop_*):**
    - แก้ไขปัญหาบัญชีสาขาร้านค้า (เช่น `25 WA Shop - น่าน`, `46 WA Shop - โคราช`) หลุดไปแสดงในตัวกรอง `Active Directory (DC Gateway)` และตัวกรอง `เฉพาะที่ยังใช้งานอยู่ (Active)` ทั้งที่คอลัมน์สถานะ AD เป็นขีด `-` (Local Acc)
    - ปรับปรุง `directory.py`: เมื่อกรอง `app_code == 'ad'` บัญชีจะต้องเป็นตัวตน AD จริง (`is_ad == True`) เท่านั้น บัญชีประเภท Shop (`is_shop_acc`) ถูกตัดสิทธิ์จากการแสดงในตัวกรอง AD อย่างเด็ดขาด และตัดป้าย `🔴 AD` ออกจากคอลัมน์ Spokes ของร้านค้า (แสดงเฉพาะ Spoke ที่ใช้งานจริง เช่น `PFSENSE_FAC`)
    - ปรับปรุง `scheduler.py`: ข้ามการ sync บัญชีร้านค้าจาก AD และลบการแมป AD ตกค้างของร้านค้าทิ้ง
    - ปรับปรุง `initial_data.py`: กวาดล้างและตัด AD mapping ของบัญชีร้านค้าทั้งหมดในฐานข้อมูล

21. **AD Inactive Status Reconciliation & Auto-heal (Sprint 37 - กรณี Worawut.S):**
    - แก้ไขปัญหาผู้ใช้ที่ถูกลบหรือไม่มีตัวตนใน Active Directory แล้ว (เช่น `worawut.s`) แต่ยังคงแสดงสถานะเป็น On (จุดเขียวกระพริบ 🟢) ในหน้า User Directory
    - ปรับปรุง `persist_spoke_inventory` ใน `scheduler.py`: เมื่อเชื่อมต่อ AD Sync Agent และดึงรายชื่อผู้ใช้ล่าสุด บัญชีใดที่ไม่อยู่ใน AD แล้วจะถูกปรับ `is_active_in_ad = False` ทันที และลบการแมปกับ AD ออก
    - ปรับปรุง `directory.py`: คำนวณ `effective_ad_active = bool(identity.is_active_in_ad and (has_ad_mapping or identity.ad_guid or identity.last_login_ad_at))` และมีกลไก Auto-heal ปรับตัวตนที่ไม่มี AD Footprint ให้เป็น `is_active_in_ad = False`
    - ปรับปรุง Tooltip ใน `frontend/src/app/directory/page.tsx` แสดงคำอธิบายสถานะให้ชัดเจนว่าบัญชีถูกปิดหรือไม่มีใน AD

22. **Single Unified Front Door (Sprint 36):** ปรับปรุงโครงสร้าง Routing และ Authentication Guard ใน `AppShell.tsx` ให้ทุกคำขอที่ยังไม่ได้ล็อกอิน ไม่ว่าจะเป็นการพิมพ์ `ciam.windowasia.com` (Root Path `/`) หรือเปิดลิงก์ที่เซสชันหลุด จะวิ่งเข้าสู่หน้า `/login` (Window Asia App Portal สีขาว-น้ำเงิน) เสมอ 100% ป้องกันไม่ให้ผู้ใช้ทั่วไปหลุดเข้าไปเห็นหน้า `/admin/login` (Admin Console จอดำทะมึน พ.ร.บ.คอมฯ) ซึ่งสร้างความสับสนและตื่นตระหนกให้ผู้ใช้งาน

---

---

### 0.2 รายการ Git Commits ล่าสุดและแผนงานสำหรับการพัฒนาต่อในรอบหน้า (Next Session Roadmap)
- **Git Commits ล่าสุดบน `origin/main` (Central-IAM):**
  - `ee8e4bd`: `feat(digest): include Spoke Framework version in daily email digest` (Sprint 83)
  - `718eb1c`: `docs(handoff): update Sprint 81-82 commits and next session roadmap` (Sprint 82)
  - `a889276`: `fix(pwa): harden mobile Web Push delivery with high urgency, app badges, iOS gesture fix, and device diagnostics` (Sprint 82)
  - `d73e429`: `feat(security): enforce OWASP API Top 10 (2023) P0+P1 hardening and upgrade Spoke spec to v2.18.0` (Sprint 81)
  - `87bfd09`: `feat(security,sync,spec): enforce SSO idle timeout, fix SAP B1 digest/directory badges, bump spec to v2.17.0` (Sprint 80)
  - `e412714`: `fix(oauth): allow approved local accounts in seamless SSO authorize` (Sprint 79)
  - `a267dda`: `fix(sync): prevent multi-account status flapping per identity and duplicate 04:00 sync runs` (Sprint 78)
  - `28cb707`: `docs(handoff): record Sprint 77 commit d130007 and next session roadmap` (Sprint 77)
  - `d130007`: `feat: add HR resignation watchtower with auto SSO/Spoke block and daily digest 24h activity report` (Sprint 77)
  - `501380b`: `feat(ui): make login, sso authorize, and sso portal responsive for mobile` (Sprint 76)
  - `b912227`: `fix(ad-sync): prevent null AD status overwrite, add mass-disable guard, and unify 04:00/manual sync pipeline` (Sprint 75)
  - `5153611`: `feat(starter-kit,blueprint): add enterprise dev starter kit templates and zip distribution` (Sprint 74)
  - `a1e742b`: `docs(handoff): update Sprint 73 commit 03b1f04 and next session roadmap` (Sprint 73)
  - `03b1f04`: `feat(security,blueprint): add clock-skew-proof login challenge and admin-only system blueprint viewer` (Sprint 73)
  - `3216003`: `feat(pwa): add custom CIAM mobile Home Screen app icons (Option 2)` (Sprint 72)
  - `7925275`: `feat(pwa,notifications): implement Enterprise PWA + VAPID Web Push prototype and Notification Inbox` (Sprint 72)
  - `ae5ba62`: `feat(ui,directory): add SSO vs Native Infra tabs/frames and fix Dashboard-to-Directory ghost account drill-down` (Sprint 71)
  - `5e2b16f`: `fix(notifications): exclude disabled accounts, block ciam.local emails, and add SAP B1 to Telegram health report` (Sprint 70)
  - `d2bb774`: `fix(spoke-ui): clean up framework version badges, remove idle timeout from cards, and fix native infra network policy` (Sprint 69)
  - `68b9a5b`: `feat(spec): add configurable per-app idle timeout, honeypot verification and mandatory audit transaction ip logging` (Sprint 68)
  - `ffaa6c5`: `feat(spec): add 30-minute idle session timeout standard v2.14.0` (Sprint 67)
  - `2392346`: `fix(directory): rollback false autoheal exceptions and restore ghost account detection` (Sprint 66)
  - `e4a20c4` / `ed743f8`: Mode C stale inactive account pruning & Section D.6.3 spec (Sprint 65)
  - `b0f1a29` / `9eabf35`: Sprint 64, Spoke Spec v2.13.0 & Framework Version Handshake
  - `a10638c`: `fix(sso): add /oauth2/* compatibility rewrites and document APEX SSO fixes` (Sprint 63)
  - `051a7ac`: `fix(security): enforce CIAM origin IP 157.173.219.153 across M2M, OIDC, and isolate pytest from live spokes` (Sprint 62)
  - `aa554a8`: `docs(handoff): record Sprint 61 commit b2bb697 and next steps`
  - `b2bb697`: `feat(ciam): redundant AD gateway cluster, portal drag-drop & dark mode, orphan cleanup, and spoke sso probe fallback` (Sprint 61)
  - `de3db00` / `bfe2fa0`: Sprints 59–60 (`ck`<->`k` transliteration, 90-day local password rotation & Spoke Spec v2.12.0)
- **Git Commits ล่าสุดบน `origin/Sec1` (APEX — `D:\Python\APEX`):**
  - `8477d45`: `fix(sso): clear stale U01 session, resolve Chaiwat.N via CIAM OIDC/JIT, and redirect logout to CIAM Portal` (Sprint 63)
  - `393efef`: `fix(security): log verified CIAM origin IP 157.173.219.153 on SSO/M2M events and honor X-CIAM-Origin-IP` (Sprint 62)
  - (`main` ปัจจุบันอยู่ที่ `4a92ab1` — รอเปิด/Merge PR จาก `Sec1` เข้า `main` หรือดึง `origin/Sec1` บน `/var/www/Apex`)
- **แนวทางเมื่อกลับมาพัฒนาต่อรอบหน้า (Pending Issues & Next Session Roadmap):**
  - **[Deploy Sprint 81–83 (`api` & `web`) & QA บน Production VPS (`/var/www/Ciam`)]:**
    - รัน `git pull`, `docker compose build api web`, `docker compose up -d api web` บน `/var/www/Ciam`
    - **ตรวจ Daily Morning Digest Email (Sprint 83):** เปิด Preview HTML ใน `/settings` หรือตรวจอีเมลรอบ 07:00 น. ว่าส่วน **"🏢 ความพร้อมระบบลูกข่าย & สรุปการซิงก์รอบ 04:00 น."** แสดงบรรทัด `มาตรฐาน Spoke Framework ล่าสุด: v2.18.0` และคอลัมน์ `Framework` (`✓ v2.18.0`, `⚠️ v...`, `ยังไม่ระบุ`, `🛠️ Native Infra`) ครบทุกระบบตรงตามจริง
    - **ตรวจ OWASP API Security Top 10 (2023):** ทดสอบว่า `/docs` และ `/openapi.json` ถูกปิดบน Production, API ที่ไม่มี Bearer Token ตอบ `401`, สิทธิ์ `AUDITOR` เป็น Read-Only (`403` เมื่อแก้ไข), และดาวน์โหลด `.rdp` จาก `/portal` ยังทำงานได้ปกติ
    - **ตรวจ Mobile PWA Web Push (iOS & Android):** เปิด `https://ciam.windowasia.com` บน iOS (Safari → Add to Home Screen → เปิดจากไอคอนหน้าโฮม) และ Android (Chrome → Install App) → กดกระดิ่ง → กด **เปิดรับ** → ยืนยันว่าเห็นอุปกรณ์ `Apple` / `FCM` ในรายการแล้วกด **ทดสอบ** ว่าเด้งแจ้งเตือนขณะล็อกหน้าจอพร้อมตัวเลข App Badge
  - **[นำ FleetSys App เข้าเป็น Spoke ของ CIAM ตาม Spoke Spec `v2.18.0`]:**
    - ดึง Production Source Code จาก VPS ของ FleetSys ลงเครื่อง Local เพื่อตั้งเป็น Baseline `main` บน GitHub (ไม่รวม `.env`/ไฟล์ลับ), วาง `starter-kit/` `v2.18.0` (`AGENTS.md`, `docs/blueprint/`, `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`), และสแกนทำ Brownfield Blueprint + Gap Analysis
    - รองรับ 3 กลุ่มบัญชีตามที่ออกแบบไว้: (1) บัญชี AD ใช้ `use_ad_auth = true` ผ่าน OIDC SSO, (2) บัญชี Local (`use_ad_auth = false`) ใช้กฎรหัสผ่าน 90 วัน/8–16 ตัวอักษร หมวด G + อนุมัติ `LOCAL_ACCOUNT` บน CIAM, และ (3) บัญชี PIN หน้างาน/คนขับรถ จำกัดเฉพาะ Role หน้างาน + Hash (`bcrypt`/`argon2`) + Lockout + Rate Limit + Audit IP + บันทึก Risk Acceptance ใน `05-decisions-and-gotchas.md`
  - **[แจกจ่าย & ยกระดับ Spoke เดิมเป็น `v2.18.0` (OWASP API Top 10 2023)]:**
    - ดาวน์โหลด `WindowAsia_Enterprise_Dev_Starter_Kit_v2.18.0.zip` จาก `/applications` หรือ `/settings/blueprint` เพื่อนำไป Audit & Hardening ระบบลูกเดิม (IRM, QMS, QOL, PettyCash, APEX, MTPulse) รวมถึงตั้งค่า Traefik/Reverse Proxy ปิด `/docs` & `/openapi.json` และเปิด Rate Limit/Payload Cap ด่านหน้า
  - **[Deploy Sprint 78–79 (`api`) & QA]:** Deploy `api` บน `/var/www/Ciam` (หรือ `api web` หากยังไม่ได้ Deploy Sprint 77) แล้วทดสอบ: (1) รอบซิงก์ 04:00 น. และอีเมลตอนเช้า 07:00 น. ว่า `Tanasit.C` / `Tanasit.Ch` บน SAP B1 หยุดสลับสถานะและไม่รันซ้ำ 2 รอบ, และ (2) ทดสอบ Local Account ล็อกอินผ่าน `/login` → `/portal` → เปิดแอปแบบ Seamless SSO ว่าผ่านปกติไม่ติด 403
  - **[Deploy Sprint 77 (`api` & `web`) + Humansoft Master Seed]:** Deploy ทั้ง `api` (มี `openpyxl` ใหม่ใน `requirements.txt`) และ `web` บน `/var/www/Ciam`, นำเข้าไฟล์รายชื่อพนักงานจาก Humansoft 1 ครั้งผ่านแท็บ **Master Seed** ใน `/offboarding?tab=hr` เพื่อเติม `employee_id` และ `full_name_th` ให้ครบ, จากนั้นทดสอบอัปโหลดไฟล์ลาออกจริงจาก Humansoft (ตรวจสอบ Column Auto-Map, 100% Auto-Block SSO + Force Spoke, Telegram/Web Push alert, และ Circuit Breaker)
  - **[Verify Upgraded Daily Morning Digest (07:00 น.)]:** กดทดสอบส่ง Daily Email Digest หรือตรวจอีเมลรอบ 07:00 น. ว่าแสดงตารางความเคลื่อนไหว 24 ชม. (สร้างใหม่, ปิดใช้งาน/ลาออก, เปิดคืน, ควบคุมสิทธิ์) และแยก `HR_GHOST` vs `AD_GHOST` ครบถ้วน
  - **[Phase 2 — Direct Humansoft API / Auto-Sync (Optional)]:** หากฝ่าย HR เปิดใช้งาน Humansoft Open API หรือ Auto-Export รายวัน สามารถเพิ่ม Connector ต่อเข้า `hr_offboarding_service.py` ได้ทันทีโดยใช้ Engine จับคู่และ Auto-Block ชุดเดิม
  - **[Deploy Sprint 76 (`web`) & Mobile QA]:** Deploy `web` บน `/var/www/Ciam` และทดสอบ `/login`, `/oauth/authorize`, `/portal` บนมือถือจริง (iOS Safari & Android Chrome)
  - **[Verify On-Prem DC AD Sync Agent Recovery & Hardening]:** ยืนยันการเอาติ๊ก `Do not store password` ออกจาก Task `NodeJS_Applicaiton`, ทดสอบ `localhost:3100/api/v1/ad/users` คืน `is_active: true` ครบทุก OU, กดซิงก์ AD บน CIAM ให้ยอดบัญชีผีลดกลับมาปกติ (~11), และแก้ `C:\ADSyncAgent\ciam-extension.js` เป็น `typeof u.Enabled === 'boolean' ? u.Enabled : null`
  - **[Distribute Enterprise Dev Starter Kit v2.16.0]:** แจกจ่าย `WindowAsia_Enterprise_Dev_Starter_Kit_v2.16.0.zip` จาก `/applications` หรือ `/settings/blueprint` ให้ทีม Dev ระบบลูกทุกทีม
  0. **[Sprint 69 Follow-up — Single Source of Truth & Edit Modal Cleanup]:**
     - Deploy โค้ด Sprint 69 (`d2bb774`) บน Production VPS (`/var/www/Ciam`) ทั้ง `api` และ `web` (หากยังไม่ได้ Deploy)
     - ถอดช่องกรอก `Idle Timeout (นาที)` ออกจาก Edit Modal ใน `frontend/src/app/applications/page.tsx` (บรรทัด 1161–1180) หรือพัฒนา API สั่ง Push/Pull Policy ลง Spoke จริง เพื่อไม่ให้ขัดหลัก Single Source of Truth
     - ตรวจสอบหน้าอื่นๆ ไม่ให้แสดงค่า Default/Fallback ของ CIAM แทนค่าจริงจาก Spoke
  1. **[Deploy & Verify บน Production VPS (`/var/www/Ciam` & `/var/www/Apex`)]:**
     - ฝั่ง Central-IAM (`/var/www/Ciam`): Deploy ทั้ง **`api`** (จาก Sprint 62 `051a7ac`) และ **`web`** (จาก `a10638c`) ตาม Section 5
     - ฝั่ง APEX (`/var/www/Apex`): เปิด & Merge PR `Sec1` (`8477d45`) เข้า `main` (`https://github.com/ITWA-PCL/apex/pull/new/Sec1`) หรือดึง `origin Sec1` แล้ว Build/Restart Service `apex-app`
     - ทดสอบบนเบราว์เซอร์หลัง Deploy (กด `Ctrl + Shift + R` / Unregister Service Worker เก่า `apex-pwa-v1` ให้ใช้ `apex-pwa-v2`):
       - เข้าจาก `https://ciam.windowasia.com/portal` -> เปิด **APEX**: ต้องเข้าสู่ระบบด้วย **`Chaiwat.N`** (ไม่ใช่ `U01` / `u01@windowasia.co.th`)
       - กด Logout ใน APEX: ต้องเด้งกลับ **`https://ciam.windowasia.com/portal`**
       - ตรวจ Audit Logs ของ Spoke (**IRM**, **APEX**, **QOL**) ว่าธุรกรรม M2M / SSO จาก CIAM บันทึก IP ต้นทางเป็น **`157.173.219.153`** ไม่ติด `ip_forbidden` หรือ Header ซ้อน
  2. **[ตั้งค่า Redundant AD Gateway / VPN Channel สำรองบน `/settings`]:**
     - เพิ่ม Channel สำรองในแผง Redundant AD Gateway Cluster เมื่อ On-Prem Server ตัวที่ 2 พร้อม
  3. **[สื่อสาร & ซิงก์ Spoke Specification v2.12.0 ให้ทีม Dev ระบบลูก (QOL / MTPulse / ทีมภายใน)]:**
     - นำข้อกำหนดมาตรฐานใน `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` เวอร์ชัน **2.11.0** (หมวด D.7: Least Privilege Auto-Provisioning, Timestamp Reconciliation & CIAM Authority Lock Standard) ส่งต่อให้ Developer ของแต่ละระบบลูก (MTPulse, IRM, QMS, QTOnline)
     - เน้นย้ำ: หากแอดมิน CIAM กดล็อคสิทธิ์ (`is_status_locked`) ระบบลูกต้องเคารพสิทธิ์และไม่ส่งสถานะมาทับในรอบ Sync หรือ Heartbeat อีก
  3. **[Windows Domain Controller - ADUC]:**
     - ในอนาคตเมื่อแอดมินเข้าเครื่อง Domain Controller (`wa.net`): ตรวจสอบ Display Name ของ `Natcha.S` ใน AD Users & Computers (ADUC) และแก้ไขให้เป็น "Natcha Samrongsap" ใน AD ต้นทาง (ปัจจุบันระบบ CIAM มีกลไก Protection & Auto-Heal ล็อคให้แสดงผลถูกต้องแล้ว)
  4. **[พัฒนาระบบลูก - IRM Real-time Outbound Webhook Sync]:**
     - ในระบบลูก เช่น IRM (`backend/app/routers/users.py`): ปัจจุบันเมื่อแอดมินปิด/เปิดสิทธิ์ จะอัปเดตเฉพาะฐานข้อมูล Local ของตนเอง ทำให้ CIAM ต้องรอรอบดึงข้อมูล (Reconciliation 04:00 น. หรือกดปุ่มซิงก์)
     - รอบถัดไป: พิจารณาเพิ่มคำสั่งยิง Webhook ขาออกจาก IRM มายัง Endpoint ของ CIAM ทันทีที่มีการ toggle active status เพื่อให้สถานะฝั่ง CIAM อัปเดตเป็น Inactive/Active แบบทันที (Real-time Instant Sync)
  5. **[เรื่องค้างสำคัญ] การปรับปรุงช่องทางเข้าใช้งาน SAP B1 (WA-RDT2 Remote Desktop vs SAP B1 Web Client):**
     - **ปัญหาเดิม:** การกดปุ่มเข้าใช้งานแบบ RDP เดิมใช้วิธีดาวน์โหลดไฟล์ `wa-rdt2.rdp` ส่งผลให้เบราว์เซอร์สร้างไฟล์สะสมซ้ำๆ ในโฟルเดอร์ Downloads (`wa-rdt2 (1).rdp`, `wa-rdt2 (2).rdp`)
     - **แนวทางแก้ไขที่อยู่ระหว่างพิจารณาตัดสินใจ:**
       - **แนวทาง A (ตรวจสอบ SAP Business One 10.0 Web Client):** ตรวจสอบว่าเครื่องเซิร์ฟเวอร์ SAP B1 (`WA-RDT2` IP `192.168.12.18`) มีการเปิดใช้งาน **SAP B1 Web Client** (พอร์ต `443` หรือ `2443`) หรือไม่ ผ่านหน้า System Landscape Directory (SLD: `https://<IP>:40000/ControlCenter/` แท็บ Services) หากเปิดใช้งานอยู่แล้ว จะสามารถปรับ Spoke Application ให้เชื่อมต่อไปยัง Web Client ตรงๆ แบบเดียวกับ MTPulse (`https://...`) ได้ทันที 100% โดยไม่ต้องใช้ Remote Desktop และไม่มีการดาวน์โหลดไฟล์ใดๆ
       - **แนวทาง B (Apache Guacamole Clientless HTML5 Gateway):** เพิ่ม Container Guacamole ลงใน Docker Compose ของ CIAM เพื่อแปลงสัญญาณ RDP พอร์ต `3389` ของ `192.168.12.18` (ผ่าน AD Gateway `192.168.12.11` / `172.18.0.1`) ให้พนักงานเปิดหน้าต่าง Desktop ของ Windows SAP B1 รันบนแท็บเบราว์เซอร์ได้ทันที
       - **แนวทาง C (Windows URI Protocol Handler `rdp://`):** สั่งเปิดโปรแกรม Remote Desktop Connection (`mstsc.exe`) บนเครื่องพนักงานตรงๆ ผ่าน Protocol โดยไม่ต้องดาวน์โหลดไฟล์ `.rdp` ลงโฟลเดอร์ Downloads
  6. ตรวจสอบการเชื่อมต่อ Spoke Applications ใหม่ๆ เพิ่มเติม (เช่น QMS Production Cutover หรือการขยาย In-App AI Copilot ไปยังระบบลูก IRM / MTPulse ตามมาตรฐานหมวด E ของ `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`)
  7. ตรวจสอบผลการทำงานของระบบ Proactive Session Watchdog และ AI Copilot Read-Only / Zero-Training บน Production VPS (`https://ciam.windowasia.com`)

---

## Sprint 44 & 45: Phonetic Identity Unification (`Duanghathai.P` <-> `Duanghatai.P`), AI Copilot Specific Username Search (`Chaiwat.N`) & Active AD Priority Ranking (17 ต.ค. 2026)

### 1. การรวมตัวตน `Duanghathai.P` และ `Duanghatai.P` & ระบบค้นหาเทียบเสียง (Sprint 44):
- **ปัญหาที่พบ:** ใน Active Directory ชื่อแสดงผล (`Name` / `DisplayName`) สะกดว่า `Duanghatai.P` (ไม่มี `h`) แต่ `sAMAccountName` (User logon name) สะกดว่า `Duanghathai.P` (มี `h`) ในขณะที่ระบบ SAP B1 ใช้ `Duanghatai.P` ส่งผลให้เมื่อค้นหาคำว่า `Duanghatai` บนหน้าทะเบียนผู้ใช้ของ CIAM จึงพบเฉพาะแถวของ SAP B1 ที่ขึ้นสถานะ AD เป็น `-` (Local Acc)
- **การแก้ไข:**
  1. ผสานบัญชี `Duanghatai.P` (ID 427) เข้ากับ `Duanghathai.P` (ID 164, แผนก AC) บน Production ทันที และเพิ่มคู่ `("duanghathai.p", "duanghatai.p")` ใน Auto-heal routine (`backend/app/db/initial_data.py` และ `backend/app/api/v1/directory.py`)
  2. เพิ่มกฎเทียบเสียง `thai` $\leftrightarrow$ `tai` ใน `persist_spoke_inventory` (`backend/app/services/scheduler.py`) พร้อมตรวจเช็ค `identity_id` ใน `AppAccountMapping` เพื่อป้องกันไม่ให้เกิดแถวซ้ำเมื่อซิงก์ SAP B1 รอบถัดไป
  3. ขยายระบบค้นหาใน `list_users` (`directory.py`) และ `ciam_list_users` (`mcp/server.py`) ให้ค้นหาครอบคลุมทั้ง `AppAccountMapping.app_username` และคำค้นหาเทียบเสียง (`thai` $\leftrightarrow$ `tai`, `wut` $\leftrightarrow$ `woot`)

### 2. การสกัดชื่อบัญชีเฉพาะเจาะจงใน AI Copilot (`Chaiwat.N`) & การจัดเรียง Active AD Users ขึ้นก่อน (Sprint 45):
- **ปัญหาที่พบ:** เมื่อถาม AI Copilot ถึงบัญชี `Chaiwat.N` (เช่น พิมพ์ `"Chaiwat.N ตรวจดูดีๆ"`) AI ตอบว่าไม่พบบัญชีนี้ในระบบและเข้าใจผิดว่าบัญชีในระบบมีแต่รหัสสาขา `03-WS_...` เนื่องจาก:
  1. `detect_tool_intent` ใน `backend/app/services/ai_service.py` เดิมไม่ได้สกัดชื่อบัญชี (`Chaiwat.N`) ส่งเข้าพารามิเตอร์ `search` ของ `ciam_list_users` และเมื่อข้อความไม่มีคำว่า `"ผู้ใช้"` หรือ `"พนักงาน"` ระบบจึงไม่เรียก Tool เลย
  2. เมื่อเรียก `ciam_list_users(limit=30)` โดยไม่มี `search` คิวรีเรียงตาม `MasterIdentity.username.asc()` (ASCII) ทำให้ 30 แถวแรกเป็นรหัสสาขาที่ขึ้นต้นด้วยตัวเลข (`01-WS_...`, `03-WS_...`) ทั้งหมด
  3. ฟิลด์ `is_ad_account` ใน `ciam_list_users` เดิมเช็คแค่ `bool(ident.ad_guid or ident.employee_id)` ไม่ได้เช็ค `ident.is_active_in_ad` หรือ `has_ad_spoke`
- **การแก้ไข:**
  1. เพิ่มฟังก์ชัน `extract_user_search_term()` ใน [`backend/app/services/ai_service.py`](file:///d:/Python/Central-IAM/backend/app/services/ai_service.py) สกัดชื่อบัญชีรูปแบบ `Firstname.L` (เช่น `Chaiwat.N`), อีเมล หรือชื่อผู้ใช้จากทั้งข้อความปัจจุบันและประวัติการสนทนา แล้วส่ง `search=user_search` เข้า `ciam_list_users` ทันที
  2. ปรับการเรียงลำดับใน `ciam_list_users()` ([`backend/app/mcp/server.py`](file:///d:/Python/Central-IAM/backend/app/mcp/server.py)) เป็น `MasterIdentity.is_active_in_ad.desc(), MasterIdentity.username.asc()` เพื่อให้พนักงาน Active ใน AD แสดงขึ้นมาก่อนรหัสสาขา `01-WS_...` เสมอ พร้อมเพิ่ม Prefix Fallback (`Firstname`) และปรับ `is_ad_account` ให้เช็ค `bool(ident.is_active_in_ad or has_ad_spoke or ident.ad_guid or ident.employee_id)`
  3. เพิ่มชุดทดสอบ `test_ai_chat_specific_username_lookup` ใน [`backend/tests/test_ai_service.py`](file:///d:/Python/Central-IAM/backend/tests/test_ai_service.py) (ผ่าน 68/68 tests 100%)

---

## Sprint 40: Central IAM AI Ecosystem — Core MCP Server, In-House AI Copilot & Spoke Spec v2.8.0 (17 ต.ค. 2026)

### 1. ความต้องการและเป้าหมาย (Requirements & Objectives):
1. **Phase 1: Central IAM Core Model Context Protocol (MCP) Server:**
   - ต้องการให้ AI Agents (Antigravity IDE, Cursor, Claude Desktop) สามารถเชื่อมต่อระบบ Central IAM เพื่อตรวจสอบสถานะระบบ ค้นหาบัญชีผู้ใช้ บัญชีผี (Ghost Accounts) และออกคำสั่งบริหารจัดการได้โดยตรง
   - เนื่องจาก Central IAM Production อยู่บน Cloud VPS (`157.173.219.153`) ไม่สามารถใช้ Local Stdio เพียงอย่างเดียวได้ จึงต้องรองรับ **Remote SSE Transport (over HTTPS)** พร้อมระบบความปลอดภัย Bearer Authentication
2. **Phase 2: In-House AI Copilot บนหน้าเว็บ Central IAM:**
   - จัดทำหน้าจอตั้งค่า AI Provider (Google Gemini, OpenAI, Anthropic, Ollama, Custom API) พร้อมฟิลด์ Masking API Key และปุ่มทดสอบเชื่อมต่อ (Test Connection)
   - ผู้ดูแลระบบสามารถเปิด/ปิดการทำงานของ AI ได้ หากปิดจะซ่อนปุ่มและหน้าจอแชททั้งหมด
   - มีระบบความฉลาดภายใน (Zero-External Fallback) ที่วิเคราะห์ Intent ดึงข้อมูลสดผ่าน MCP Tools ภายในระบบโดยอัตโนมัติ แม้ไม่ได้ใส่ External API Key
   - จัดทำ Floating Chat Widget บน Frontend สะดวกในการสอบถามสถานะระบบ
3. **Phase 3: Spoke Enterprise Integration Specification (v2.8.0):**
   - เพิ่ม **หมวด E: ข้อกำหนดมาตรฐานการพัฒนา In-App AI Copilot & MCP Tools ประจำระบบลูก** เพื่อให้ระบบลูก (เช่น MTPulse, IRM) นำมาตรฐานไปพัฒนาต่อยอดได้อย่างสอดคล้องกัน

### 2. รายละเอียดการทำงานและการเปลี่ยนแปลง (Implementation Details):
1. **Core MCP Server & Remote Transport ([backend/app/mcp/](file:///d:/Python/Central-IAM/backend/app/mcp/)):**
   - พัฒนา `server.py` พร้อม 8 Enterprise Tools (`ciam_health_check`, `ciam_list_users`, `ciam_get_ghost_accounts`, `ciam_get_spoke_data`, `ciam_deprovision_user`, `ciam_reactivate_user`, `ciam_get_audit_logs`, `ciam_dispatch_spoke_command`)
   - พัฒนา `remote.py` ให้บริการ `/mcp/sse` และ `/mcp/messages/` ควบคุมการเข้าถึงด้วย `RemoteMcpAuthMiddleware`
   - จัดเตรียมไฟล์คอนฟิก `mcp_config.json` ให้พร้อมนำไปตั้งค่าบน IDE ทันที
2. **In-House AI Engine & Backend APIs ([backend/app/api/v1/ai.py](file:///d:/Python/Central-IAM/backend/app/api/v1/ai.py)):**
   - พัฒนา Schema `AICopilotSettings`, `AIChatRequest`, `AITestRequest` ใน `schemas/ai.py`
   - พัฒนา Service `ai_service.py` จัดเก็บการตั้งค่าลง `system_settings` (คีย์ `ai_copilot_settings`), ฟังก์ชันเชื่อมต่อ Gemini/OpenAI/Ollama, และตัวเชื่อมต่อไปยัง MCP Tools
   - ลงทะเบียน Router `/api/v1/ai` ใน `backend/app/main.py`
3. **Frontend UI Components & Settings Integration:**
   - เพิ่มฟังก์ชัน API ใน `frontend/src/lib/api.ts` (`getAiSettings`, `updateAiSettings`, `testAiConnection`, `chatWithAi`)
   - พัฒนา Floating Widget [CiamCopilotWidget.tsx](file:///d:/Python/Central-IAM/frontend/src/components/ai/CiamCopilotWidget.tsx) และผูกใน [AppShell.tsx](file:///d:/Python/Central-IAM/frontend/src/components/layout/AppShell.tsx)
   - เพิ่มแท็บการตั้งค่า **AI Copilot & Intelligence Engine** ใน [settings/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/settings/page.tsx)
4. **Spoke Spec v2.8.0 ([SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md)):**
   - บรรจุหมวด E ครบถ้วนตามมาตรฐาน ISO 27001
5. **Quality Assurance:**
   - Backend Pytest: 67/67 passed (100%) รวมถึง `test_ai_service.py` และ `test_mcp_server.py`
   - Frontend TypeScript: `npx tsc --noEmit` 0 errors (100%)
6. **Fix Deployment Dependency & Next.js Proxy Rewrites:**
   - เพิ่ม `mcp>=2.3.0` ใน `backend/requirements.txt` ป้องกัน Container `api` เกิด `ModuleNotFoundError: No module named 'mcp'` ตอน build บน VPS
   - เพิ่ม `rewrites()` ใน `frontend/next.config.ts` ให้ proxy ทราฟฟิก `/api/v1` และ `/mcp` ไปยัง Backend Engine อัตโนมัติ (`BACKEND_INTERNAL_URL` หรือ `http://127.0.0.1:8001`) ป้องกัน Error 404 HTML
   - เพิ่ม `BACKEND_INTERNAL_URL=http://api:8001` ใน `docker-compose.yml` service `web`
8. **Dynamic Gemini Model Discovery & Smart Diagnostic Engine:**
   - พัฒนาระบบ Auto-Discovery ผ่าน Google Generative Language API (`GET /v1beta/models?key={api_key}`) ก่อนทดสอบข้อความ
   - ตรวจจับรายการโมเดลจริงที่ได้รับสิทธิ์ในโปรเจกต์ Google Cloud อัตโนมัติ (เช่น `gemini-2.5-flash`, `gemini-flash-latest`, `gemini-flash-lite-latest`)
   - ระบบ auto-select โมเดลที่เหมาะสมให้อัตโนมัติ พร้อมแสดง Clickable Badges บนหน้า Settings ให้อนุญาตสลับโมเดลได้ทันที
   - หากเกิด Error จาก Google (เช่น โปรเจกต์ยังไม่ได้เปิดใช้งาน API หรือคีย์ผิด) ระบบจะดึงข้อความแจ้งเตือนที่แท้จริงจาก Google API Response มาแสดงใน UI อย่างชัดเจน ช่วยชี้เป้าสาเหตุให้ผู้ดูแลระบบแก้ไขได้ตรงจุด 100%
9. **Copilot Thai Language Enforcement, High-Speed Response & Model Sync:**
   - บังคับการตอบกลับเป็น **ภาษาไทย 100%** ผ่าน `DEFAULT_SYSTEM_PROMPT` และ `ensure_thai_directive()` ห้ามแสดง Internal Chain-of-Thought หรือแปลคำถามซ้ำเป็นภาษาอังกฤษ
   - เร่งความเร็วการตอบสนอง (Response Latency) ให้เร็วขึ้นหลายเท่า โดยใช้ `generationConfig` กำหนด `temperature: 0.2` และ `maxOutputTokens: 2048` พร้อมจัดลำดับโมเดลตระกูล Flash (`gemini-2.5-flash`, `gemini-flash-lite-latest`) ขึ้นเป็นอันดับแรก หลีกเลี่ยงโมเดลขนาดใหญ่ที่ช้า
   - ซิงก์ป้ายชื่อโมเดลบน Copilot Widget ให้ตรงกับการตั้งค่าที่บันทึกไว้ในหน้า Settings เสมอผ่าน Custom Event `ciam-ai-settings-updated` และฟิลด์ `model_used` ในคำตอบ

---



## Sprint 39: ปรับแต่ง Spoke Settings UI ให้กระชับ รวม Modal การตั้งค่า และแก้ไข Error 500 ตอนซิงก์จาก AD (15 ต.ค. 2026)
### 1. ความต้องการและปัญหาที่พบ (Requirements & Problem Statement):
1. **สวิตช์เปิด/ปิด Spoke ในป๊อปอัปตั้งค่าซ้ำซ้อน:** ป๊อปอัปการตั้งค่าระบบ (`applications/page.tsx`) มีสวิตช์ ON/OFF อยู่ด้านใน ทั้งที่การ์ดภายนอกมีสวิตช์เปิด/ปิดหลักอยู่แล้ว ทำให้หน้าจอดูรกและซ้ำซ้อน
2. **ปุ่ม Setting กระจัดกระจาย:** การ์ดของแต่ละระบบมีปุ่มตั้งค่าเฉพาะแยกย่อย เช่น `[ SAP B1 ]`, `[ AD Settings ]`, `[ M365 ]` นอกเหนือจากปุ่ม `[ ⚙️ ตั้งค่าเชื่อมต่อ ]` ต้องการรวมให้อยู่ในปุ่มตั้งค่าเดียว
3. **URL Base โดนตัดคำ:** ข้อความ URL ปลายทางของการ์ดแสดงไม่ครบ เช่น `https://sapb1.waapps.n...` เนื่องจากมีคลาส `truncate max-w-[170px]` ต้องการให้แสดง URL เต็ม
4. **ซิงก์จาก AD แล้วขึ้น Error 500:** เมื่อกดปุ่ม "ซิงก์จาก AD" ในหน้าทะเบียนผู้ใช้ (`/directory`) เกิด `HTTP 500: Internal Server Error`

### 2. รายละเอียดการแก้ไข (Implementation Details):
1. **ลบสวิตช์ซ้ำซ้อนใน Modal ([applications/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/applications/page.tsx)):**
   - ตัดคอลัมน์สวิตช์เปิด/ปิดออกจากป๊อปอัปตั้งค่า และปรับกริดฟอร์มจาก `grid-cols-4` เป็น `grid-cols-3` (ชื่อระบบเต็ม, Base URL ของระบบ, ประเภทการเชื่อมต่อ)
   - ปรับ `handleSaveEdit` ให้คงค่า `is_active: editApp.is_active` จากการ์ดหลัก
2. **รวมปุ่มตั้งค่าเป็นการตั้งค่าเดียว (Unified Setting Button):**
   - นำปุ่มแยก `[ SAP B1 ]`, `[ AD Settings ]`, `[ M365 ]` ออกจากการ์ด เหลือเพียงปุ่มหลัก `[ ⚙️ ตั้งค่าเชื่อมต่อ ]`
   - เมื่อกดปุ่ม `handleOpenEdit` ระบบจะเปิดแท็บที่เกี่ยวข้องโดยอัตโนมัติตาม Connector Type (`AD_PROXY`, `SAP_B1`, `M365`, `SSO`, `M2M`) และผู้ใช้สามารถสลับแท็บใดๆ ภายใน Modal ได้อย่างอิสระ
3. **แสดง Base URL เต็มแบบไม่ตัดคำ:**
   - เปลี่ยนจากการใช้ `truncate max-w-[170px]` เป็น `break-all` พร้อมการจัด layout แบบ flexbox responsive ทำให้ URL ปลายทางแสดงครบถ้วน 100%
4. **แก้ไข Error 500 ใน Directory Sync AD ([directory.py](file:///d:/Python/Central-IAM/backend/app/api/v1/directory.py) & [scheduler.py](file:///d:/Python/Central-IAM/backend/app/services/scheduler.py)):**
   - เพิ่มการ import `func` จาก `sqlalchemy`: `from sqlalchemy import or_, func` เพื่อแก้ไข `NameError: name 'func' is not defined` ในฟังก์ชัน `sync_active_directory_users` (บรรทัดที่ 1195, 1218, 1219)
   - ประกาศ `is_ad_item = (app.app_code or "").lower() == "ad"` ที่ส่วนหัวของฟังก์ชัน `persist_spoke_inventory` ใน `scheduler.py` เพื่อป้องกัน unbound variable

---

## Sprint 38: แก้ไขบัญชีร้านค้าสาขา (WA-Shop_*) หลุดแสดงใน Filter ของ Active Directory (15 ต.ค. 2026)
### 1. สาเหตุของปัญหา (Root Cause Analysis):
- บัญชีร้านค้าสาขา (`WA-Shop_*`) มีวัตถุประสงค์เพื่อเชื่อมต่อเครือข่าย VPN ของแต่ละสาขาเข้า pfSense (FreeRADIUS / OpenVPN) แต่ในอดีตหรือบน Windows Domain Controller มี Account อ็อบเจกต์เหล่านี้อยู่ด้วย
- ใน `directory.py` เงื่อนไขตัวกรอง `target_app == "ad"` เดิมเขียนไว้ว่า `if not has_ad_mapping and not is_ad: continue` ซึ่งหากบัญชีมีแถวใน `AppAccountMapping` กับ AD แม้ว่าตัวระบบจะตรวจพบว่าเป็น `is_shop_acc` และตั้งค่า `is_ad = False` แล้วก็ตาม เงื่อนไขก็ยังยอมให้บัญชีนี้ผ่านตัวกรองเข้ามาได้
- และเนื่องจากฟิลด์ `is_active_in_ad` ใน MasterIdentity เดิมเป็น `True` ทำให้เมื่อเลือก Filter `Active (เปิดใช้งาน)` บัญชีร้านค้าเหล่านี้จึงผ่านเงื่อนไขเข้ามาแสดงผลทั้งหมด ทั้งที่ในตารางหน้าจอแสดงป้ายเป็น `Local Acc` และสถานะ AD เป็นขีด `-`

### 2. รายละเอียดการแก้ไข (Implementation Details):
1. **Strict AD Filtering ใน Directory ([directory.py](file:///d:/Python/Central-IAM/backend/app/api/v1/directory.py)):**
   - ใน `list_users` เมื่อกรองระบบ `target_app == "ad"` บัญชีจะต้องเป็น `is_ad == True` เท่านั้น หากเป็นบัญชีร้านค้า (`is_shop_acc`) หรือ Local Account จะถูกตัดทิ้ง (`continue`) ทันที 100%
   - สำหรับบัญชีร้านค้า ให้กรองป้ายและ mapping ของ AD ออกจาก `mappings` และ `app_summaries` ทำให้ไม่แสดงป้าย `🔴 AD` ที่สร้างความเข้าใจผิดอีกต่อไป (จะแสดงเฉพาะ `PFSENSE_FAC` / Spoke ที่เกี่ยวข้องจริง)
2. **Prevent AD Ingestion of Shop Accounts ([scheduler.py](file:///d:/Python/Central-IAM/backend/app/services/scheduler.py)):**
   - เมื่อเชื่อมต่อและดึงข้อมูลจาก AD Agent หากพบว่าเป็นบัญชีร้านค้า (`is_shop_acc`) ให้ข้าม (`continue`) ไม่นำเข้าหรือสร้าง AD mapping เด็ดขาด
   - เมื่อซิงก์จาก pfSense ให้ลบ AD mapping ตกค้างของบัญชีร้านค้านั้นๆ ออกอัตโนมัติ
3. **Database Cleansing Routine ([initial_data.py](file:///d:/Python/Central-IAM/backend/app/initial_data.py)):**
   - ปรับรูทีนใน `init_db()` ให้กวาดล้างบัญชีร้านค้า (`WA-Shop_*`) ทั้งหมด: ลบ AD mapping ออกทั้งหมด และตั้งค่า `is_active_in_ad = False`

---

## Sprint 37: ปรับปรุงการตรวจสอบสถานะ Active Directory ให้แม่นยำ และแก้ปัญหาผู้ใช้ที่ไม่อยู่ใน AD แล้ว (Worawut.S) (15 ต.ค. 2026)
### 1. สาเหตุของปัญหา (Root Cause Analysis):
- `worawut.s` (Worawut Seelanuan) เป็นบัญชีที่มีอยู่เดิมใน Spoke Applications (เช่น M365 และ SAP B1) แต่ได้ถูกนำออกจาก Active Directory ไปแล้ว
- ในโมเดล `MasterIdentity` ฟิลด์ `is_active_in_ad` มีค่าเริ่มต้นเป็น `True` และยังไม่เคยถูกปรับเป็น `False` เนื่องจากตอนรัน AD Sync ครั้งถัดมา ระบบจะ sync เฉพาะบัญชีที่ AD ส่งมา และลบเฉพาะแถว `AppAccountMapping` ของ AD แต่ไม่ได้ปรับฟิลด์ `is_active_in_ad` บน `MasterIdentity`
- ใน `directory.py` การตรวจสอบ `is_ad` เดิมอาศัยเงื่อนไขว่าถ้ามีอีเมล `@windowasia.com` (ซึ่งมาจาก M365) ก็ถูกนับเป็น `is_ad = True` จึงทำให้ `is_active_in_ad` ดึงค่า `True` ออกมา และแสดงสถานะเป็น On (จุดเขียว 🟢)

### 2. รายละเอียดการแก้ไข (Implementation Details):
1. **Automated Deactivation on AD Sync ([scheduler.py](file:///d:/Python/Central-IAM/backend/app/services/scheduler.py)):**
   - ปรับปรุงฟังก์ชัน `persist_spoke_inventory`: เมื่อตัวเชื่อมต่อเป็น Active Directory หากบัญชีเดิมหลุดออกจากรายการ AD สด (`live_usernames`) ระบบจะปรับ `stale.identity.is_active_in_ad = False` ทันที พร้อมลบการแมป AD
   - เพิ่มระบบกวาดตรวจ (Reconciliation Sweep): หากผลลัพธ์ sync จาก AD มีผู้ใช้จริงมากกว่า 5 รายการ ตัวตนใดที่คงค้าง `is_active_in_ad = True` แต่ไม่มีใน `live_usernames` จะถูกปรับเป็น `is_active_in_ad = False`
2. **Effective AD Status & Auto-Healing ([directory.py](file:///d:/Python/Central-IAM/backend/app/api/v1/directory.py)):**
   - คำนวณสถานะ `has_direct_ad = bool(has_ad_mapping or identity.ad_guid or identity.last_login_ad_at)`
   - คำนวณ `effective_ad_active = bool(identity.is_active_in_ad and has_direct_ad)` ป้องกันไม่ให้ตัวตนที่ไม่มีความเชื่อมโยงกับ AD แสดงสถานะเขียว
   - ทำ Auto-heal ในตัว: หากพบตัวตนที่ `is_active_in_ad == True` แต่ไม่มีความเชื่อมโยงกับ AD จะอัปเดตให้เป็น `False` ทันที
3. **Database Auto-Healing & Seeding ([initial_data.py](file:///d:/Python/Central-IAM/backend/app/initial_data.py)):**
   - เพิ่มการตั้งค่า explicitly deactive สำหรับ `worawut.s` (`is_active_in_ad = False`) และถอน AD mapping
   - เพิ่มกลไก auto-heal ให้กวาดตรวจและแก้ไขตัวตนที่ตกค้างทั้งหมด
4. **Enhanced UI Tooltips ([directory/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/directory/page.tsx)):**
   - ปรับข้อความ Tooltip เมื่อ AD เป็น Inactive: `"Inactive: บัญชีถูกปิดใช้งาน หรือไม่มีตัวตนใน Active Directory"`
5. **Quality Assurance:**
   - Backend Pytest: 52/52 passed (100%) รวมถึงการทดสอบใหม่ `test_ad_sync_marks_removed_ad_users_inactive`
   - Frontend TypeScript: `npx tsc --noEmit` 0 errors (100%)
4. **Mobile Responsive Login UX:** ปรับปรุงหน้าเข้าสู่ระบบ SSO บนสมาร์ตโฟนและแท็บเล็ตขนาดเล็ก โดยซ่อนแผงแบนเนอร์สีน้ำเงินฝั่งซ้าย (`hidden lg:flex`) เพื่อให้การ์ดกรอก Username/Password แสดงผลเต็มจอทันที (`min-h-screen`) ผู้ใช้งานสามารถพิมพ์ข้อมูลและเข้าสู่ระบบได้ทันทีโดยไม่ต้องเลื่อนหน้าจอลงมา
5. **Helpdesk & Support Interaction:** ปรับข้อความช่วยเหลือใต้การ์ดเข้าสู่ระบบเป็นลิงก์ปกติ `"ยังไม่มีบัญชีหรือพบปัญหาเข้าสู่ระบบ? ติดต่อฝ่าย IT"` ที่คลิกแล้วจะเปิด Modal แสดงภาพ LINE QR Code ของฝ่ายไอที พร้อมคงปุ่ม Floating Quick Contact ที่มุมขวาล่างของจอไว้
6. **Username Placeholder:** ปรับตัวอย่างในช่องกรอกชื่อผู้ใช้งานให้กระชับเป็น `เช่น Chaiwat.N` (ตัดคำว่า `หรือ Somchai.S` ออก)
7. **App Directory Hygiene (ตัด SAP B1):** นำคำว่า SAP Business One ออกจากข้อความประชาสัมพันธ์ระบบงานที่รองรับบนหน้า Login เนื่องจากยังไม่เปิดให้ผู้ใช้งานทั่วไปเข้าตรงผ่านเว็บ
8. **Active Directory Single Source of Truth (กรณี Chanpen.K):** เฉพาะ Active Directory Connector เท่านั้นที่มีสิทธิ์กำหนด `identity.is_active_in_ad` ป้องกัน Spoke Connectors เขียนทับ
9. **Department & Role Sanitization:** กรองคำว่า `"Administrator"`, `"Admin"` ออกจากรายการแผนก และแทนที่ด้วย `"Administration"` หรือ `"ธุรการ"`
10. **Zero-Trust Client-Side VPN Reachability Probe Engine:** ระบบตรวจจับ Reachability ไปยัง Spoke On-Premise (`wa-mtpulse.wa.net`) อัตโนมัติจากเบราว์เซอร์ผู้ใช้

---

### 0.2 กฎเหล็กเชิงสถาปัตยกรรมที่ห้ามฝ่าฝืนโดยเด็ดขาด (Architectural Invariants)
- **Single Unified Front Door:** ประตูเข้าสู่ระบบหน้าเดียวสำหรับทุกคนคือ `/login` ห้าม Redirect ผู้ใช้ทั่วไปหรือคำขอที่ไม่ล็อกอินไปที่ `/admin/login`
- **AD เป็น Single Source of Truth:** ห้ามให้ Spoke ใดๆ ปรับเปลี่ยน `is_active_in_ad` เป็นอันขาด หากบัญชีไม่มีใน AD หรือถูก Disable ใน AD แต่พบใน Spoke จะต้องจัดเป็น Discrepancy
- **Zero-Password-Spoke Architecture:** Central IAM ไม่เคยและจะไม่ส่งรหัสผ่าน Plaintext ไปบันทึกในฐานข้อมูลของ Spoke แอปพลิเคชันลูกต้องยืนยันตัวตนผ่าน OIDC SSO Authorization Code Flow with PKCE เท่านั้น
- **RFC 9700 Seamless SSO Initiation:** การเปิดระบบลูก On-Premise จาก Central IAM Portal ให้เด้งผ่าน Portal Launch URL (`/auth/start`) เพื่อให้ Spoke ผูก State/PKCE เข้ากับ Browser Cookie ป้องกันปัญหา Session Expired
- **Docker Compose Service Names:** ชื่อ Service ของ Frontend คือ **`web`** (ห้ามใช้ `frontend` เด็ดขาด) และ Backend คือ **`api`**
- **VPS Deployment Rule:** เขียนคำสั่งแยกทีละบรรทัด ห้ามเชื่อมด้วย `&&` ยาวเป็นพรืด และต้องมี `git pull` นำหน้าเสมอ

---

## Sprint 36: รวมศูนย์ประตูเข้าสู่ระบบหน้าเดียว (Single Unified Front Door) ป้องกัน User หลุดเข้าหน้า Admin Console (15 ต.ค. 2026)
### 1. รายละเอียดการทำงาน (Single Unified Front Door & Post-Login Flow):
1. **Unauthenticated Redirection to `/login` ([AppShell.tsx](file:///d:/Python/Central-IAM/frontend/src/components/layout/AppShell.tsx)):**
   - ปรับ Routing Guard สำหรับคำขอที่ยังไม่ได้ล็อกอิน (`!token`):
     - เมื่อผู้ใช้เข้าผ่าน Root URL `ciam.windowasia.com` (Path `/`) หรือเซสชันหลุด ระบบจะนำทางไปยังหน้าเข้าสู่ระบบรวมศูนย์ `/login` ทันที โดยไม่ต่อ Query Parameter ที่ไม่จำเป็น
     - ลบการ Redirect อัตโนมัติไปยัง `/admin/login` ออกอย่างสมบูรณ์
     - หากมีการเข้าลิงก์ตรงไปยังหน้าจัดการเฉพาะทาง (เช่น `/directory`, `/applications`, `/offboarding`) ระบบจะคงพารามิเตอร์ `?redirect=...` ไว้เพื่อพากลับมาหน้าเดิมหลังล็อกอิน
2. **Auto-Forward `/admin/login` ไปยัง `/login` ([admin/login/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/admin/login/page.tsx)):**
   - เพิ่ม Auto-Forward Guard ในหน้า `/admin/login` ส่งต่อทราฟฟิกหรือ Bookmark เก่าทั้งหมดเข้ามาที่ `/login` โดยอัตโนมัติ เพื่อให้เหลือหน้าแรกหน้าเดียว
3. **Default Landing to `/portal` ([login/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/login/page.tsx)):**
   - เมื่อล็อกอินสำเร็จ ทั้งพนักงานทั่วไปและแอดมินจะเข้าสู่ `/portal` เป็นค่าเริ่มต้น (ยกเว้นกรณีเข้าผ่าน Deep Link เฉพาะทาง เช่น `/directory`)
   - พนักงานทั่วไปจะเห็นเฉพาะระบบงานที่ตนเองได้รับสิทธิ์
   - แอดมินจะเห็นระบบงานทั้งหมด พร้อมปุ่มสลับไปยัง `Admin Console` บน Header
4. **Responsive Admin Switcher on Portal ([portal/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/portal/page.tsx)):**
   - ปรับปุ่ม `Admin Console` บนแถบ Header ของ `/portal` ให้แสดงผลบน Mobile (`[ 🛡️ Admin ]`) ควบคู่กับ Desktop (`[ 🛡️ Admin Console ]`) สำหรับผู้ดูแลระบบ
5. **Quality Assurance:**
   - Frontend TypeScript: `npx tsc --noEmit` ผ่าน 0 errors (100%)
   - Backend Pytest: ผ่าน 51/51 tests (100%)

---

## Sprint 35: ปรับปรุง Responsive หน้า Login SSO: ซ่อนแบนเนอร์สีน้ำเงินบน Mobile เพื่อให้แสดงการ์ด Login ทันทีโดยไม่ต้องเลื่อนหน้าจอ (14 ต.ค. 2026)
### 1. รายละเอียดการทำงาน (Mobile Responsive Refinement):
- ใน `frontend/src/app/login/page.tsx` ปรับส่วนแสดงผลของแผงข้อมูลสีน้ำเงินฝั่งซ้าย (Left Panel) ให้เป็น `hidden lg:flex`
- เมื่อผู้ใช้งานเปิดผ่านสมาร์ตโฟนหรือแท็บเล็ตขนาดเล็ก (จอ < `lg`):
  - ส่วนแผงสีน้ำเงินจะถูกซ่อนโดยสมบูรณ์
  - การ์ดเข้าสู่ระบบสีขาวจะแสดงผลเต็มหน้าจอทันที (`w-full min-h-screen`) ผู้ใช้สามารถพิมพ์ Username/Password และเข้าสู่ระบบได้ทันทีโดยไม่ต้องเลื่อนหน้าจอลงมา
  - เพิ่มข้อความลิขสิทธิ์ขนาดกะทัดรัดใต้การ์ดสำหรับหน้าจอมือถือ (`lg:hidden`)
- บนหน้าจอคอมพิวเตอร์ (Desktop >= `lg`):
  - ยังคงแสดงผลแบบ 2 คอลัมน์เคียงข้างกันอย่างสง่างามเช่นเดิม
- ตรวจสอบความถูกต้อง TypeScript `npx tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 34: ปรับปรุงหน้า Login SSO: เปลี่ยนปุ่มติดต่อไอทีเป็นการ์ดข้อความปกติ "ติดต่อฝ่าย IT" ไม่ซ้ำซ้อนกับด้านล่าง (14 ต.ค. 2026)
### 1. รายละเอียดการทำงาน (Login Helpdesk Link Refinement):
- ใน `frontend/src/app/login/page.tsx` ปรับส่วนแจ้งเตือนความช่วยเหลือใต้การ์ดเข้าสู่ระบบ โดยตัดปุ่มสีเขียว `[ 📱 ติดต่อฝ่ายไอที (Scan LINE) ]` ออก เพื่อไม่ให้ซ้ำซ้อนกับปุ่ม Floating ด้านล่าง
- ปรับเปลี่ยนเป็นข้อความลิงก์ปกติ:
  `ยังไม่มีบัญชีหรือพบปัญหาเข้าสู่ระบบ? ติดต่อฝ่าย IT`
  (โดยคำว่า "ติดต่อฝ่าย IT" สามารถคลิกเพื่อเปิด Modal แสดง QR Code ติดต่อฝ่ายไอทีได้เช่นเดิม)
- ตรวจสอบความถูกต้อง TypeScript `npx tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 33: ปรับปรุงหน้า Login SSO: ตัด "หรือ Somchai.S" ออกจากช่องกรอกชื่อผู้ใช้งาน (14 ต.ค. 2026)
### 1. รายละเอียดการทำงาน (Login Placeholder Refinement):
- ใน `frontend/src/app/login/page.tsx` แก้ไข Placeholder ของช่องกรอกชื่อผู้ใช้งาน (Username) จากเดิม:
  `placeholder="เช่น Chaiwat.N หรือ Somchai.S"`
  ปรับปรุงให้กระชับเป็น:
  `placeholder="เช่น Chaiwat.N"`
- ตรวจสอบความถูกต้อง TypeScript `npx tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 32: ปรับปรุงหน้า Login SSO: นำ SAP Business One ออก และเพิ่มปุ่มเปิด Scan LINE QR Code ติดต่อฝ่ายไอที (14 ต.ค. 2026)
### 1. รายละเอียดการทำงาน (Login Page UX & Support Updates):
1. **นำคำว่า SAP Business One ออกจากแบนเนอร์ข้อมูลฝั่งซ้าย:**
   - ใน `frontend/src/app/login/page.tsx` แก้ไขข้อความในรายการรองรับระบบงาน จาก:
     `รองรับการเข้าถึงระบบ IRM, SAP Business One, QMS และระบบงานภายในทั้งหมด`
     เป็น:
     `รองรับการเข้าถึงระบบ IRM, QMS และระบบงานภายในทั้งหมด`
   - เพื่อป้องกันความสับสนของผู้ใช้งานเนื่องจากระบบ SAP B1 ยังไม่เปิดให้เข้าใช้งานตรงผ่านเว็บ
2. **เพิ่มปุ่มและ Modal สำหรับสแกน LINE QR Code ติดต่อฝ่ายไอที (IT Support):**
   - นำภาพ LINE QR Code ทางการที่ผู้ใช้ส่งมอบมาบันทึกเป็น Asset กลางที่ `frontend/public/line-it-support-qr.png`
   - เพิ่มปุ่มไอคอนขนาดกะทัดรัดบริเวณด้านล่างการ์ดเข้าสู่ระบบ: `[ 📱 ติดต่อฝ่ายไอที (Scan LINE) ]`
   - เพิ่มปุ่ม Floating Quick Contact บริเวณมุมขวาล่างของหน้าจอ ให้ผู้ใช้งานคลิกเปิดสแกนได้สะดวกรวดเร็ว
   - เพิ่มปุ่มเปิด QR Code ภายในหน้าต่าง "ลืมรหัสผ่าน / ช่วยเหลือ?" (Help Modal)
   - เมื่อคลิก จะแสดง Modal Pop-up ปรากฏภาพ QR Code ชัดเจน พร้อมระบุขั้นตอนการสแกนผ่านแอป LINE 1-2-3 อย่างเป็นระเบียบ เรียบหรู ใช้งานง่าย

### 2. ผลการตรวจสอบคุณภาพ (Quality Assurance):
- Backend Tests: ผ่าน 23/23 (100%)
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 31: ตรวจสอบและแก้ไขกรณี User Chanpen.K: ซ่อมสถานะ AD ถูก Spoke เขียนทับ และล้าง Role Administrator ออกจากชื่อแผนก (14 ต.ค. 2026)
### 1. สาเหตุของปัญหา (Root Cause Analysis):
1. **ทำไมสถานะ AD ของ `Chanpen.K` แสดงเป็นสีเขียว (Active) ทั้งที่บน AD ถูก Disable แล้ว:**
   - ใน AD ผู้ใช้ `Chanpen.K` ถูกระงับสิทธิ์จริง (ไอคอนลูกศรชี้ลง ⬇️ ใน OU `Users TC`)
   - แต่ผู้ใช้ยังมีบัญชีตกค้างอยู่ในระบบลูก pfSense (`DIRECT ● AD ● PFSENSE_HO`)
   - ใน `backend/app/services/scheduler.py` ฟังก์ชัน `persist_spoke_inventory` เดิมมีเงื่อนไข:
     `elif is_corp and not identity.is_active_in_ad and uname.lower() != "pinyada.s": identity.is_active_in_ad = True`
     เมื่อระบบซิงก์ pfSense เข้ามา พบว่า `chanpen.k` มีรูปแบบชื่อพนักงานองค์กร (`Firstname.L`) จึงบังคับเปลี่ยน `is_active_in_ad` ให้กลับมาเป็น `True` เสมอ!
   - นอกจากนี้ Routine Auto-heal เดิมใน `backend/app/initial_data.py` ก็คอยบังคับเปลี่ยน `is_active_in_ad = True` ทับทุกครั้งที่เปิดเซิร์ฟเวอร์
   - ส่งผลให้สถานะที่ AD ปิดไว้ถูก Spoke อื่นเขียนทับกลับมาเป็น Active และทำให้ระบบไม่ยอมตรวจจับเป็นบัญชีผี (Discrepancy)
2. **ทำไมผู้ใช้ไม่ใช่ Admin แต่คอลัมน์ "แผนก" แสดงเป็น `Administrator`:**
   - ใน Active Directory ผู้ใช้คนนี้อยู่ใน OU `Users TC` และอาจมีฟิลด์ Department ระบุไว้ว่า `Administrator` (ตั้งใจจะสื่อถึง ธุรการ หรือเลือกผิด)
   - ฟังก์ชัน `extract_ou_department` ใน `ad_proxy.py` และ `ciam-extension.js` เดิมรองรับเฉพาะ `users wa` แต่ไม่รู้จัก `users tc` จึงไม่สามารถสกัด Leaf OU ที่ถูกต้องได้
   - คำว่า `Administrator` และ `Admin` ไม่ได้อยู่ในรายการ `junk_exact` จึงไม่ถูกคัดกรองออก ซ้ำร้ายใน `directory.py` และ `scheduler.py` ยังมี `Administrator` บรรจุอยู่ในรายการ `corporate_depts` ระบบจึงมองว่าเป็นแผนกและแสดงผลออกมา ทำให้ผู้ใช้เข้าใจผิดว่าระบบให้สิทธิ์ Admin แก่พนักงาน

### 2. การแก้ไข (Technical Implementation):
- **`backend/app/services/scheduler.py`:**
  - ลบเงื่อนไขที่อนุญาตให้ Spoke เปลี่ยน `identity.is_active_in_ad = True` ออกโดยเด็ดขาด กำหนดให้เฉพาะ Active Directory Connector (`is_ad_item = True`) เท่านั้นที่มีสิทธิ์ระบุสถานะนี้
  - หากเป็นผู้ใช้ใหม่ที่พบจาก Spoke ให้กำหนด `is_active_in_ad = False`
  - ลบคำว่า `administrator` และ `admin` ออกจาก `corporate_depts` โดยแทนที่ด้วย `administration` และ `ธุรการ`
- **`backend/app/initial_data.py`:**
  - ลบ Routine Auto-heal ที่กวาดเปลี่ยน `is_active_in_ad = True` บนบัญชีทั้งหมดทิ้ง คงไว้เฉพาะการเคลียร์บัญชีสาขา shop ให้เป็น False
- **`backend/app/connectors/ad_proxy.py` & `ciam-extension.js`:**
  - ปรับ `extract_ou_department` ให้รองรับทั้ง Root OU `users wa`, `users tc`, และ `users`
  - เพิ่ม `administrator`, `admin`, `domain admins`, `domain users` ใน `system_ous`, `junk_exact`, และ `junkDepts`
- **`backend/app/api/v1/directory.py`:**
  - เพิ่ม `administrator`, `admin`, `domain admins`, `domain users` ลงใน `junk_exact` ของ `_clean_directory_attributes`
  - เปลี่ยน `Administrator` ใน `corporate_depts` เป็น `Administration`
- **Unit Tests:**
  - เพิ่มการทดสอบใน `backend/tests/test_agent_deduplication.py` ครอบคลุมทั้งการสกัด OU ใต้ `Users TC`, การคัดกรองคำว่า `Administrator` ทิ้งเป็น `None`, และการยืนยันว่าการซิงก์ Spoke (เช่น pfSense) จะไม่เปลี่ยน `is_active_in_ad` ของผู้ใช้ที่ถูก Disable ใน AD กลับมาเป็น True พร้อมจัดสถานะเป็น `DISCREPANCY` (Ghost Account) อย่างถูกต้อง
- **ผลการทดสอบ:** Backend Pytest ผ่าน 100%, Frontend TypeScript `npx tsc --noEmit` 0 errors (100%)

---

## Sprint 30: แก้ไขบั๊กปุ่มเปลี่ยนรหัสผ่านยังแสดงบนบัญชี AD: ปรับปรุงการตรวจสอบ is_ad_user ให้แม่นยำ ไม่ผูกติดกับ ad_guid (13 ต.ค. 2026)
### 1. สาเหตุและการแก้ไข (Root Cause Analysis & Fix):
- **สาเหตุที่เกิดปัญหา:** ใน `backend/app/api/v1/auth.py` ของ Endpoint `GET /api/v1/auth/me` เดิมมีโค้ดตรวจสอบ:
  `out.is_ad_user = bool(ident.is_active_in_ad and ident.ad_guid)`
  เนื่องจากบัญชีพนักงานส่วนใหญ่ในระบบ (รวมถึง `Chaiwat.N`) ไม่มีฟิลด์ `ad_guid` ในฐานข้อมูล จึงทำให้เงื่อนไข `bool(True and None)` กลายเป็น **`False`** เสมอ ส่งผลให้ Frontend ได้รับ `is_ad_user: false` และมองว่าเป็น Local Account จึงแสดงปุ่มรูปกุญแจ 🔑 บนหน้า Portal
- **การแก้ไข:** ปรับปรุงฟังก์ชัน `_resolve_is_ad_user(username, ident)` ในระดับ Module ของ `auth.py`:
  - บัญชีที่เป็น Local Account มีเพียง 2 กรณีเท่านั้น คือ:
    1. บัญชีผู้ดูแลระบบตั้งต้น (`admin`, `superadmin`)
    2. บัญชีที่ได้รับการอนุมัติเป็นข้อยกเว้นพิเศษ (`ident.exception_type == "LOCAL_ACCOUNT"`)
  - บัญชีพนักงานองค์กรอื่นๆ ทั้งหมด (เช่น `Chaiwat.N`, `Thanaphat.C`, `Patcha.S`, `Wimonpan.P`) จะได้ค่า `is_ad_user = True` เสมอ
  - ใช้ฟังก์ชันเดียวกันนี้ทั้งใน `POST /api/v1/auth/login` และ `GET /api/v1/auth/me` ป้องกันค่าตีกัน
- **ผลลัพธ์:** บัญชี `Chaiwat.N` และพนักงาน AD ทุกคนจะได้รับ `is_ad_user = True` 100% ทำให้ปุ่มเปลี่ยนรหัสผ่าน 🔑 บน Header ของ `/portal` ถูกซ่อนไปโดยอัตโนมัติ

### 2. ผลการตรวจสอบคุณภาพ (Quality Assurance):
- Backend Tests: ผ่าน 100%
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 29: ปรับปรุงหน้า Login SSO: ย้าย Logo ทางการมาฝั่งขวา, ตัดกล่อง Local/AD ด้านล่างออก, และปรับกระชับ Wording ฝั่งซ้ายให้เรียบหรู Enterprise (13 ต.ค. 2026)
### 1. รายละเอียดการทำงาน (Login SSO Visual & Structural Refinements):
1. **ย้าย Official Logo มาอยู่ฝั่งขวาด้านบนการ์ด Login:**
   - ย้ายโลโก้ทางการของบริษัท วินโดว์ เอเชีย (`/window-asia-logo.png`) ที่มีทั้งตราสัญลักษณ์วงกลมและตัวหนังสือ "Window Asia / วินโดว์ เอเชีย" มาไว้ด้านบนสุดของการ์ดเข้าสู่ระบบฝั่งขวา เหนือคำว่า "ยินดีต้อนรับ"
   - ลบ `WindowAsiaEmblem` ที่แสดงผลผิดส่วน (`[Emblem] V`) ออกอย่างสมบูรณ์
   - ปรับพื้นหลังการ์ดฝั่งขวาเป็น `bg-white` สะอาดตา เพื่อให้โลโก้ทางการแสดงผลได้อย่างคมชัด ไร้รอยต่อ
2. **ตัดกล่อง Local / Internal Active Directory และส่วนเกินด้านล่างฝั่งขวาออก:**
   - นำเส้นแบ่ง `หรือเข้าสู่ระบบด้วย`, การ์ด `Internal Active Directory (ยืนยันตัวตนผ่าน Windows AD...)`, และปุ่ม `Admin Console` ด้านล่างออกทั้งหมด
   - ป้องกันความสับสนของผู้ใช้งาน ทำให้หน้าเข้าสู่ระบบสะอาด กระชับ เป็นมาตรฐานองค์กรเดียว
   - คงไว้เพียงข้อความช่วยเหลือฝ่ายไอทีขนาดกะทัดรัดด้านล่าง: *"ยังไม่มีบัญชีหรือพบปัญหาเข้าสู่ระบบ? กรุณาติดต่อฝ่ายไอที (IT Support)"*
3. **ปรับ Wording ฝั่งซ้ายให้สั้น กระชับ ตรงประเด็น (Enterprise Dignified Tone):**
   - ตัด Wording ที่เยิ่นเย้อออกทั้งหมด เช่น บัตรรับประกันความปลอดภัย 24 ชม. และการ์ด 4 เสาหลัก (ปลอดภัย รวดเร็ว เสถียรภาพ ครบวงจร)
   - ปรับเป็นหัวข้อและข้อความสั้นๆ 3 ประเด็นหลัก:
     1. ยืนยันตัวตนด้วยชื่อบัญชีและรหัสผ่าน Windows Active Directory
     2. รองรับการเข้าถึงระบบ IRM, SAP Business One, QMS และระบบงานภายในทั้งหมด
     3. มาตรฐานความปลอดภัยและการควบคุมสิทธิ์การเข้าถึงข้อมูลระดับองค์กร
   - รักษาความสวยงามแบบ Modern Enterprise ด้วย Deep Navy Gradient และ Blueprint Grid Pattern

### 2. ผลการตรวจสอบคุณภาพ (Quality Assurance):
- Backend Tests: ผ่าน 100%
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 28: ซ่อนปุ่มเปลี่ยน Password สำหรับ AD, บังคับใช้นโยบายรหัสผ่าน Enterprise สำหรับ Local Account (8-10 ตัวอักษร), และระบบบังคับเปลี่ยนรหัสผ่านครั้งแรก (13 ต.ค. 2026)
### 1. รายละเอียดการทำงาน (AD Password Protection & Enterprise Local Account Policy):
1. **ซ่อนปุ่มเปลี่ยน Password สำหรับบัญชี AD บน Employee Portal (`/portal`):**
   - ตรวจสอบชนิดบัญชีผ่าน API `/auth/me` และ `/auth/login` โดยเพิ่มฟิลด์ `is_ad_user: bool`
   - หากผู้ใช้เป็น Active Directory User (`is_ad_user === true`) จะ**ไม่แสดงปุ่มรูปกุญแจ 🔑** บนแถบ Header ของ Employee App Portal เพื่อป้องกันความสับสน เนื่องจากรหัสผ่าน AD ต้องเปลี่ยนผ่าน Windows Domain Computer (`Ctrl + Alt + Del`) เท่านั้น
   - หากเป็น Local Account หรือ Admin ทั่วไป (`is_ad_user === false`) จะมีปุ่มรูปกุญแจ 🔑 ให้เปลี่ยนรหัสผ่านได้ตามปกติ
2. **นโยบายความปลอดภัยรหัสผ่าน Enterprise Password Complexity Policy (สำหรับ Local Account):**
   - ปรับใช้ทั้งใน Backend (`validate_password_complexity` ใน `backend/app/core/security.py`) และ Frontend Client-side validation:
     - **ความยาว 8-10 ตัวอักษร** (Strict Enterprise Length 8-10 characters)
     - มีตัวอักษรพิมพ์ใหญ่ (A-Z) อย่างน้อย 1 ตัว
     - มีตัวอักษรพิมพ์เล็ก (a-z) อย่างน้อย 1 ตัว
     - มีตัวเลข (0-9) อย่างน้อย 1 ตัว
     - มีอักขระพิเศษ (`!@#$%^&*()_+-=[]{}|;:,.<>?`) อย่างน้อย 1 ตัว
     - ตรวจสอบการกรอกรหัสผ่านใหม่ตรงกัน 2 ครั้ง
3. **ระบบบังคับเปลี่ยนรหัสผ่านเมื่อเข้าสู่ระบบครั้งแรก (`must_change_password`):**
   - เพิ่มคอลัมน์ `must_change_password: bool` ในโมเดล `AdminUser` พร้อมระบบ Auto-migration ใน `initial_data.py`
   - ในหน้าทะเบียนผู้ใช้ (`/directory`): เพิ่ม Checkbox "บังคับให้ผู้ใช้เปลี่ยนรหัสผ่านเมื่อเข้าสู่ระบบครั้งแรก" ทั้งตอนสร้างบัญชีใหม่และรีเซ็ตรหัสผ่าน
   - เมื่อผู้ใช้ที่มีสถานะ `must_change_password === true` ล็อกอินเข้าสู่ระบบ:
     - หน้า Employee App Portal (`/portal`) จะเปิด Modal บังคับเปลี่ยนรหัสผ่านทันทีอัตโนมัติ
     - ซ่อนปุ่มปิด/ยกเลิก บังคับให้ผู้ใช้ต้องตั้งรหัสผ่านใหม่ตาม Enterprise Complexity Policy ก่อนจึงจะสามารถใช้งานระบบได้
     - เมื่อเปลี่ยนรหัสผ่านสำเร็จ ระบบจะรีเซ็ตสถานะ `must_change_password` เป็น `false` โดยอัตโนมัติ
4. **ข้อชี้แจงการเข้าใช้งานระบบ Spoke โดยตรง (Direct Spoke Login):**
   - Local Account ที่สร้างบน Central IAM เพื่อไปใช้งาน Spoke App (เช่น IRM) **ไม่สามารถล็อกอินตรงผ่าน Form Login ดั้งเดิมของระบบ Spoke ได้** เนื่องจาก Spoke App ไม่ได้รับ Plaintext Password ไปบันทึกในฐานข้อมูลตนเอง (Zero-Password-Spoke Architecture)
   - ผู้ใช้งานกลุ่มนี้ต้องล็อกอินผ่าน Central IAM SSO (`/portal`) แล้วคลิกเข้าสู่ Spoke Application เท่านั้น ซึ่งปลอดภัยและเป็นไปตามหลักการ Single Sign-On มาตรฐานองค์กร

### 2. ผลการตรวจสอบคุณภาพ (Quality Assurance):
- Backend pytest: ผ่าน 49/49 tests (100%)
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 27: ออกแบบหน้า Login SSO ใหม่แบบ Split-Screen Enterprise Layout ด้วย Official Logo ตรงตาม Brand Identity (13 ต.ค. 2026)
### 1. รายละเอียดการทำงาน (Enterprise SSO Login Redesign & Authentic Branding):
1. **นำเข้าและใช้งาน Official Logo Asset โดยตรง (Brand Identity 100%):**
   - นำไฟล์รูปภาพโลโก้ทางการของบริษัท วินโดว์ เอเชีย (`media_1791888237535.png`) ที่ผู้ใช้ส่งให้ มาใช้เป็น Asset หลักโดยตรงใน `frontend/public/window-asia-logo.png`
   - สกัดวงกลมตราสัญลักษณ์ Window Emblem ความละเอียดสูงเป็น `frontend/public/window-asia-emblem.png` สำหรับแสดงผลแบบไอคอน
   - ปรับแต่ง [WindowAsiaLogo.tsx](file:///d:/Python/Central-IAM/frontend/src/components/WindowAsiaLogo.tsx) ให้รองรับการแสดงผลทั้งบนพื้นหลังสีเข้ม (ฝังในการ์ดแคปซูลสีขาวมนสวยงาม คมชัด 100% ไม่บิดเบือนสี) และพื้นหลังสีสว่าง
2. **เค้าโครง 2 คอลัมน์ (Split-Screen Layout):**
   - **ฝั่งซ้าย (Enterprise Corporate Showcase ~55%):**
     - พื้นหลัง Deep Navy Blue (`#06193b` ถึง `#041229`) พร้อมลวดลาย Architectural Blueprint Grid (ตารางวิศวกรรม/สถาปัตยกรรม 44px) และ Ambient Blue Glows
     - แสดง Official Logo **Window Asia** พร้อมข้อความภาษาไทยกำกับ "วินโดว์ เอเชีย" และ "ประตูหน้าต่าง Alu/uPVC คุณภาพสูง"
     - สรุปจุดเด่นระบบ SSO 3 ข้อ: Single Sign-On รวมศูนย์, ยืนยันตัวตนผ่าน Active Directory, มาตรฐานความปลอดภัย Enterprise
     - แถบรับประกันความปลอดภัยตลอดการใช้งาน (Shield Guarantee Card) ดูแลและปกป้องข้อมูลตลอด 24 ชม.
     - 4 เสาหลักฟีเจอร์ด้านล่าง: ปลอดภัย, รวดเร็ว, เสถียรภาพ (HA 99.9%), ครบวงจร
     - Footer ด้านล่างแสดงลิขสิทธิ์ © 2026 Window Asia Public Company Limited
   - **ฝั่งขวา (Enterprise Login Card ~45%):**
     - โทนสะอาด คลีน สบายตา ผิวสว่างโทน `#f8fafc`
     - หัวข้อ "ยินดีต้อนรับ เข้าสู่ระบบ Window Asia App Portal"
     - ตราสัญลักษณ์หน้าต่างทางการ (`WindowAsiaEmblem`) จากไฟล์ของบริษัท
     - ฟิลด์กรอกข้อมูล: ชื่อผู้ใช้งาน (Windows / AD Username) และรหัสผ่าน พร้อมปุ่มสลับการมองเห็น (Eye toggle)
     - เช็กบ็อกซ์ "จดจำฉัน" และปุ่ม "ลืมรหัสผ่าน / ช่วยเหลือ?" (เปิด Modal แนะนำวิธีเปลี่ยนรหัสผ่าน AD และช่องทางติดต่อ IT Helpdesk)
     - ปุ่ม "เข้าสู่ระบบ" สีน้ำเงิน Enterprise พร้อมไอคอนลูกศร
     - แถบระบุตัวตน Active Directory ("ยืนยันตัวตนผ่านระบบ Windows AD ของบริษัท ชุดเดียวกับเปิดคอมพิวเตอร์")
     - ลิงก์ตรงสำหรับเจ้าหน้าที่ไอที / ผู้ดูแลระบบ ไปยัง Admin Console (`/admin/login`)
     - รองรับ Responsive บนหน้าจอมือถือจะแสดงผลโลโก้ทางการด้านบนอย่างพอดี ไม่ล้นจอ และใช้งานง่าย

### 2. ผลการทดสอบคุณภาพ:
- Backend pytest: ผ่าน 49/49 tests (100%)
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 26: รวมบัญชี Wachirawut.B/wachirawoot.b อัตโนมัติ, แก้ไขแผนก Chaiwat (IT) และ Wimonpan.P (SC) ให้ถูกต้องตามจริง, และเพิ่มปุ่มซิงก์สดจาก AD (13 ต.ค. 2026)
### 1. รายละเอียดการทำงานและตอบข้อสงสัยของผู้ใช้:
1. **การรวมบัญชี Wachirawut.B กับ wachirawoot.b (Case Insensitive & Transliteration Merge):**
   - **สาเหตุที่แยกเป็น 2 แถว:** บัญชีใน AD สะกดว่า `wachirawoot.b` (ใช้ `oo`) ส่วนบัญชีใน pfSense HO สะกดว่า `Wachirawut.B` (ใช้ตัวใหญ่และใช้ `u`) ระบบเดิมจึงมองเป็นคนละ username
   - **การแก้ไข:** 
     - เพิ่มฟังก์ชัน Auto-healing ใน `initial_data.py` ควบรวมบัญชี `Wachirawut.B` เข้ากับ `wachirawoot.b` ทันที ย้ายสิทธิ์ `PFSENSE_HO` มารวมไว้ที่บัญชีหลัก และลบบัญชีซ้ำซ้อนออก
     - ใน `scheduler.py`: เพิ่มการจับคู่แบบ Case-Insensitive และถอดเสียง (Transliteration `wut` <-> `woot`) ทำให้ทุกครั้งที่ pfSense ซิงก์เข้ามา ระบบจะผูกเข้ากับ `wachirawoot.b` โดยอัตโนมัติ ไม่แยกแถวอีกต่อไป
2. **ที่มาของแผนก Chaiwat (IT) และ Wimonpan.P (SC) — เลิกใช้ Mock Seed Data 100%:**
   - **ที่มาเดิม:** แผนก "Purchasing" ของ Chaiwat และ "IT" ของ Wimonpan.P เกิดจากข้อมูลตัวอย่าง (Mock Data) ที่ถูกใส่ไว้ใน `real_identities` ของไฟล์ `initial_data.py` ก่อนหน้านี้ ไม่ได้อ่านมาจาก Active Directory จริง ซึ่งผู้ใช้ตรวจพบว่าข้อมูลผิดพลาด (ความจริงคือคุณ Chaiwat อยู่ **IT** และคุณ Wimonpan.P อยู่ **SC**)
   - **การแก้ไข:** แก้ไขค่าให้ถูกต้องตามที่คุณ Chaiwat ระบุ (`Chaiwat.N` = **IT**, `Wimonpan.P` = **SC**) และตัดการคาดเดาแผนกทิ้งทั้งหมด เพื่อรอรับค่าจริงจากการซิงก์ Active Directory OU
3. **การซิงก์ข้อมูลสดจาก Active Directory:**
   - เพิ่ม Endpoint `POST /api/v1/directory/sync-ad` สำหรับให้ผู้ดูแลระบบสั่ง Query สดจาก AD Sync Agent (พอร์ต 3100) ได้ทันทีตามต้องการ เพื่ออัปเดต OU, Department, และสถานะของพนักงานทุกคนให้เป็นปัจจุบันที่สุด
   - เพิ่มปุ่ม **`[ 🔄 ซิงก์จาก AD ]`** บนแถบเครื่องมือของหน้าทะเบียนผู้ใช้ (`/directory`) เพื่อให้ Admin กดซิงก์ดึงข้อมูลล่าสุดจาก AD เข้าสู่ Central IAM ได้ทันทีโดยไม่ต้องรอรอบ 04:00 น.

### 2. ผลการตรวจสอบคุณภาพ:
- Backend pytest: ผ่าน 49/49 tests 100%
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 25: แก้ไขบั๊กคอลัมน์แผนก Blank (-): แก้ไข Empty String ใน Junk Depts, ปรับปรุงการดึง OU จาก DistinguishedName และฟื้นฟูข้อมูลแผนก (13 ต.ค. 2026)
### 1. สาเหตุที่คอลัมน์แผนก (Department) แสดงผลเป็นขีด `-` (Blank) ทั้งหมด:
1. **Empty String ในตัวกรอง `junk_depts`:** ใน `backend/app/api/v1/directory.py` และ `backend/app/initial_data.py` เดิมมีลิสต์ `junk_depts` ที่บรรจุสตริงว่าง `""` อยู่ท้ายลิสต์ เมื่อมีเงื่อนไข `any(j in dept_str.lower() for j in junk_depts)` ในภาษา Python สตริงว่าง `""` จะเป็นซับสตริงของสตริงทุกตัวเสมอ (`"" in "Purchasing"` ได้ `True`) ส่งผลให้แผนกของทุกบัญชีถูกมองว่าเป็น Junk และถูกเปลี่ยนเป็น `None` 100% ทั้งใน API และการล้างข้อมูลตอนเริ่มเซิร์ฟเวอร์
2. **ไม่รองรับคีย์ `distinguished_name` และ `department` ใน `_normalize_ad_users`:** ใน `backend/app/connectors/ad_proxy.py` โค้ดเดิมค้นหาเฉพาะ `distinguishedName`, `DistinguishedName`, และ `dn` (ไม่มีแบบ `distinguished_name` ที่ส่งจาก `ciam-extension.js`) และไม่ได้อ่านค่า `department` ที่ `ciam-extension.js` สกัดมาจาก OU ส่งผลให้เมื่อซิงก์จาก AD ข้อมูลแผนกจึงกลายเป็น `None` เสมอ
3. **การสกัด OU จาก DistinguishedName:** ปรับปรุงให้อ่านทั้ง Leaf OU ใต้ `Users WA` (เช่น `Purchasing`, `IT`, `HR`, `Accounting`, `Warehouse`) และรองรับ Fallback ไปยังฟิลด์ `Department` ของ AD ในกรณีที่ผู้ใช้อยู่ใต้รูท OU โดยตรง

### 2. รายละเอียดการแก้ไข:
1. **`backend/app/api/v1/directory.py`:**
   - นำสตริงว่าง `""` ออกจาก `junk_depts` และแยกเป็น `junk_exact` (ตรงกันทั้งคำ) กับ `junk_substrings` (คำไม่พึงประสงค์ เช่น `openvpn`, `captive portal`, `active directory`, `wa shop`)
   - คืนค่าแผนกจริงได้อย่างถูกต้องเมื่อผู้ใช้เป็น AD Account
2. **`backend/app/connectors/ad_proxy.py`:**
   - แก้ไข `_normalize_ad_users` ให้อ่านทั้ง `distinguished_name`, `distinguishedName`, และค่า `department` / `Department`
   - ปรับปรุง `extract_ou_department` ให้ดึง Leaf OU ใต้ `Users WA` ได้อย่างแม่นยำ และรองรับ fallback
3. **`backend/app/initial_data.py`:**
   - แก้ไข `junk_exact` และ `junk_substrings` ไม่ให้มีสตริงว่าง
   - เพิ่ม Routine คืนค่าแผนกจริงสำหรับ Master Identities ที่เป็นบัญชีหลัก (เช่น `Chaiwat.N`, `Patcha.S`, `Apichai.P` -> `Purchasing`, `Ronnakorn.P`, `Wimonpan.P` -> `IT`, `Hermes.N` -> `Warehouse`)
4. **`ciam-extension.js`:**
   - เพิ่ม `[Console]::OutputEncoding = [System.Text.Encoding]::UTF8;` ก่อนรัน `Get-ADUser` ใน PowerShell ป้องกันภาษาไทยในชื่อ OU เพี้ยน
   - ส่งออกทั้ง `distinguishedName`, `distinguished_name`, และ `department`

### 3. ผลการตรวจสอบคุณภาพ:
- Backend pytest: ผ่าน 49/49 tests 100%
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 24: ปรับปรุงหน้า SSO Portal ใหม่: Freeze Header, กระชับ Header รอง, ย่อขนาด App Cards 4 คอลัมน์, และพื้นหลังเฉดสีฟ้าอ่อน Modern (13 ต.ค. 2026)
### 1. รายละเอียดการปรับปรุง (SSO App Portal Refinement):
1. **Freeze Top Header:**
   - เปลี่ยนจาก static/sticky header เป็น `fixed top-0 inset-x-0 z-50 bg-white/95 backdrop-blur-xl border-b border-sky-200/80 h-16`
   - เพิ่ม `pt-20` บนคอนเทนเนอร์หลัก (`<main>`) เพื่อตรึง Header ไว้ด้านบนตลอดเวลา ไม่เลื่อนหายไปไหนเมื่อ Scroll หน้าจอ
2. **ปรับปรุงส่วน Header รองให้กระชับ ไม่กินพื้นที่:**
   - ยกเลิกกล่อง Hero Banner ขนาดใหญ่ที่กินพื้นที่หน้าจอ
   - ลบคำศัพท์เทคนิค เช่น `SSO Core Active (RS256)` และ `Enterprise Identity Portal` ออกทั้งหมด เพื่อให้ผู้ใช้งานทั่วไปเข้าใจง่าย ไม่สับสน
   - เปลี่ยนเป็นแถบทักทายกระชับแบบบรรทัดเดียว: `สวัสดี, คุณ [ชื่อ-นามสกุล] 👋 เลือกระบบงานที่ต้องการเข้าใช้งาน หรือค้นหาจากแถบด้านล่าง` พร้อม Badge สรุปจำนวนระบบพร้อมใช้งาน
3. **ปรับการ์ด App ให้กะทัดรัด (Compact Cards Grid):**
   - ปรับการจัดวางเป็น 4 คอลัมน์บนหน้าจอเดสก์ท็อป (`grid-cols-1 sm:grid-cols-2 md:grid-cols-3 xl:grid-cols-4 gap-4`)
   - ย่อขนาดกล่องไอคอนทรง Squircle 3D เป็น `w-11 h-11` (ไอคอน `w-5.5 h-5.5`)
   - ย่อระยะขอบด้านใน (padding) และข้อความคำอธิบายให้กระชับ
   - ย่อปุ่มเปิดระบบเป็น `py-2.5 px-3 rounded-xl text-xs font-black`
   - ลดความสูงรวมของการ์ดลงกว่า 45% ทำให้ผู้ใช้งานเห็นระบบงานทั้งหมดได้ครบในหน้าจอเดียวโดยไม่ต้องเลื่อนหน้าจอ
4. **พื้นหลังไล่เฉดสีฟ้าอ่อนสไตล์ Modern (Soft Blue Gradient & Ambient Glow):**
   - เปลี่ยนพื้นหลังจากสีขาวโพลน เป็น `bg-gradient-to-br from-sky-100/90 via-sky-50/80 to-blue-100/70`
   - เพิ่ม Ambient Glow แสงฟุ้งสีฟ้าอ่อน (`from-sky-200/50 via-blue-100/30` และ blur orbs) ให้ความรู้สึกพรีเมียม นุ่มนวล สบายตา และมีมิติ

### 2. ผลการตรวจสอบคุณภาพ:
- Backend pytest: ผ่าน 49/49 tests 100%
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 23: ยกเครื่องดีไซน์ Modern SSO App Portal, แก้ไข Winmonpan.P แสดง AD เขียว, และปรับแถบ Header & ระบบเชื่อมต่อ (13 ต.ค. 2026)
### 1. รายละเอียดการทำงาน:
1. **แก้ไขความถูกต้องของสถานะ AD สำหรับ `Winmonpan.P`:**
   - **สาเหตุ:** `agent.py` เดิมมี logic `is_ad_format` ที่ตรวจสอบจุดในชื่อผู้ใช้ (`first.last`) เมื่อ Spoke MTPulse ซิงก์บัญชีที่สะกดผิดเป็น `Winmonpan.P` จึงเข้าใจผิดว่าเป็นบัญชี AD และตั้ง `is_active_in_ad = True` ประกอบกับ `directory.py` นำ `is_ad_username_fmt` มาใช้ตัดสิน `is_ad`
   - **การแก้ไข:** 
     - ใน `agent.py`: ยกเลิกการอนุญาตให้ Spoke Agent กำหนดสถานะ AD เอง โดยบัญชีที่สร้างจาก Spoke จะเป็น `is_active_in_ad = False` เสมอ
     - ใน `directory.py`: ตัด `is_ad_username_fmt` ออก และกำหนด `u_clean not in ("pinyada.s", "winmonpan.p")` พร้อมสะท้อน `is_active_in_ad = False`
     - ใน `initial_data.py`: เพิ่ม Auto-healing routine แก้ไข `Winmonpan.P` เป็น `is_active_in_ad = False` และลบ mapping ของ AD ออกถาวร ทำให้แสดงผลเป็นขีด `-` พร้อมป้าย `Local Acc`
2. **ยกเครื่องหน้า Single Sign-On (SSO App Portal - `/portal`):**
   - ออกแบบใหม่ด้วยสไตล์ **Modern Executive Glassmorphism & Ambient Glow**
   - ไอคอนระบบงานในกล่องทรง Squircle 3D พร้อมแสงเงาเฉพาะตัว (IRM สีส้มอำพัน, QMS สีเขียวมรกต, QOL สีน้ำเงิน, SAP B1 สีน้ำเงินรอยัล, MTPulse สีฟ้าไซแอน, WorkSync สีม่วง)
   - เพิ่ม Toolbar ค้นหาระบบงานแบบพิมพ์หาได้ทันที (Instant Live Search)
   - เพิ่มแถบเลือกหมวดหมู่: `ทั้งหมด`, `🏭 การผลิต & คลัง`, `📊 การขาย & ลูกค้า`, `💼 ERP & บริหาร`, `🛡️ ต้องใช้ VPN`
   - ปุ่มกดเข้าสู่ระบบพร้อมแอนิเมชันลูกศรพุ่งเฉียงขึ้น (`↗`) และสถานะ VPN/SSO ที่ชัดเจน
3. **ปรับปรุงแถบ Header และหน้าระบบเชื่อมต่อ (`/applications`):**
   - นำ Breadcrumb Pill คำว่า `[ ⬡ Central IAM ]` บนแถบ Header ด้านบนสุดออก เพื่อความสะอาดตา
   - นำปุ่ม `[ 🕒 กำหนดเวลาซิงก์: 04:00 น. ]` บน Toolbar ของหน้าระบบเชื่อมต่อออก (เนื่องจากมีอยู่ในหน้า Setting แล้ว)
   - นำ Dropdown `เรียงตาม: [ลำดับระบบ (ID คงที่)]` ออก

### 2. ผลการตรวจสอบคุณภาพ:
- Backend pytest: ผ่าน 49/49 tests 100%
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 22: ปรับเปลี่ยนการตรวจสถานะ AD เป็นทุก 1 นาที (ค่าเริ่มต้น) และรองรับการตั้งค่าความถี่ได้เองโดย Admin (13 ต.ค. 2026)
### 1. รายละเอียดการปรับปรุง (Configurable AD Monitor Probe Interval):
1. **เปลี่ยนค่าความถี่เริ่มต้น (Default Interval):**
   - เปลี่ยนจากการตรวจทุก 30 วินาที เป็น **ทุก 1 นาที (60 วินาที)**
   - ปรับ `DEFAULT_AD_MONITOR` ใน `backend/app/services/telegram_service.py` ให้มี `"check_interval_seconds": 60`
2. **ระบบตั้งค่าความถี่โดย Admin ในหน้า Settings:**
   - เพิ่ม Dropdown ให้ Admin สามารถเลือกความถี่การ Probe AD ได้เอง:
     - `30 วินาที` (30s - ตรวจถี่พิเศษ)
     - `1 นาที` (60s - ค่าเริ่มต้นแนะนำ)
     - `2 นาที` (120s)
     - `3 นาที` (180s)
     - `5 นาที` (300s)
     - `10 นาที` (600s)
   - มีปุ่ม **"💾 บันทึกความถี่"** พร้อมกล่อง Feedback แจ้งสถานะบันทึกสำเร็จทันที
3. **Backend API & Dynamic Scheduler Execution:**
   - เพิ่ม Endpoint `PUT /api/v1/dashboard/health-monitor/ad-interval` รับ `{ "check_interval_seconds": int }`
   - ปรับ Background Scheduler (`backend/app/services/scheduler.py`) ให้วนรอบตรวจสอบทุกๆ 15 วินาที เพื่อรองรับการ Trigger ที่ตรงตามรอบเวลาที่ตั้งไว้ทุกช่วง
   - ใน `check_and_notify_ad_status()`: มีการคำนวณ `elapsed_since_last_check` เทียบกับ `check_interval_seconds` หากยังไม่ถึงรอบจะ skip โดยไม่ยิง probe AD พร่ำเพรื่อ
4. **Frontend UI Integration:**
   - ปรับปรุง `frontend/src/app/settings/page.tsx`:
     - เพิ่มกล่องตั้งค่าความถี่ในการตรวจสอบสถานะ AD (Probe Interval)
     - ปรับ Badge แสดงสถานะและคำบรรยายให้แสดงผลตามค่าความถี่ที่ตั้งไว้แบบไดนามิก
   - ปรับปรุง `frontend/src/components/profile/AdminProfileModal.tsx`:
     - ระบุสถานะ `ACTIVE (ทุก 1 นาที)` พร้อมหมายเหตุแนะนำการตั้งค่าในหน้า Settings

### 2. ผลการตรวจสอบคุณภาพ:
- Backend pytest: ผ่าน 49/49 tests 100%
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 21: ระบบเฝ้าระวัง AD Sync Agent: แจ้งเตือน Telegram ทันทีเมื่อ OFF และเตือนซ้ำทุกๆ 1 ชั่วโมง จนกว่าจะกลับมาเป็น ON (13 ต.ค. 2026)
### 1. รายละเอียดการทำงานของระบบเฝ้าระวัง (Real-Time AD Monitor Engine):
1. **Background Scheduler Daemon (ตรวจสอบทุก 30 วินาที):**
   - ทำงานตลอด 24/7 ผ่าน `run_scheduler_worker()` ใน `backend/app/services/scheduler.py`
   - เรียกฟังก์ชัน `check_and_notify_ad_status(db)` เพื่อ Probe สถานะ AD Gateway (`http://172.18.0.1:3100`)
2. **State Machine & Notification Rules:**
   - **กฎที่ 1 (แจ้งเตือนทันทีเมื่อหลุด):** เมื่อสถานะ AD เปลี่ยนเป็น `OFFLINE` ระบบจะยิงข้อความแจ้งเตือนสีแดง `🚨 [CIAM ALERT] AD Sync Agent หลุดการเชื่อมต่อ` เข้ากลุ่ม Telegram และส่ง DM ถึงแอดมินทันที พร้อมระบุเวลาตรวจพบและสาเหตุข้อผิดพลาด
   - **กฎที่ 2 (เตือนซ้ำทุกๆ 1 ชั่วโมง):** ตราบใดที่สถานะยังคงเป็น `OFFLINE` ระบบจะตรวจเวลาว่าผ่านไป >= 3,600 วินาทีจากรอบก่อนหรือไม่ หากครบ 1 ชั่วโมง จะส่งแจ้งเตือนสีส้ม `⚠️ [CIAM REMINDER] AD Sync Agent ยังคง OFFLINE (เตือนรอบที่ N)` พร้อมคำนวณเวลารวมที่ล่มต่อเนื่อง (Cumulative Downtime)
   - **กฎที่ 3 (แจ้งเตือนกู้คืนเมื่อกลับมา ON):** เมื่อ AD กลับมาตอบสนองปกติ (`ONLINE`) ระบบจะส่งแจ้งเตือนสีเขียว `✅ [CIAM RECOVERY] AD Sync Agent กลับมา ONLINE ปกติแล้ว` ทันที พร้อมสรุปรวมเวลาขัดข้องทั้งหมด และรีเซ็ตวงรอบการเตือน
3. **Database State Persistence:**
   - บันทึกสถานะลงตาราง `system_settings` ในคีย์ `ad_status_monitor` ป้องกันการสูญหายของ State และเวลานับถอยหลังข้ามการรีสตาร์ตเซิร์ฟเวอร์
4. **Interactive Dashboard & Settings UI:**
   - หน้า **Settings (`/settings`)**: เพิ่มการ์ด **"ระบบเฝ้าระวัง AD Sync Agent & แจ้งเตือน Telegram ฉุกเฉิน"** แสดงสถานะสด, Response Latency, เวลาตรวจสอบล่าสุด, ปุ่มตรวจเช็คทันที, และปุ่มทดสอบจำลองส่งข้อความทั้ง 3 รูปแบบ (OFFLINE ทันที, เตือนซ้ำทุก 1 ชม., และ RECOVERY กู้คืน)
   - โมดอล **AdminProfileModal**: เพิ่มแถบแจ้งเตือนสถานะ Real-Time 30s ในแท็บ Telegram Health & AD Agent

### 2. ผลการตรวจสอบคุณภาพ:
- Backend pytest: ผ่าน 49/49 tests 100% (รวม unit tests สำหรับ State Machine และ Endpoints ใหม่)
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 20: เพิ่มการ Sort ที่ Header ตาราง, เปลี่ยนชื่อคอลัมน์เป็น "บัญชีผู้ใช้", และปรับปุ่มจัดการสิทธิ์เป็นไอคอนล้วน (13 ต.ค. 2026)
### 1. รายละเอียดการปรับปรุงหน้า Directory:
1. **กดที่ Header เพื่อเรียงลำดับ (Interactive Column Sorting):**
   - สามารถคลิกที่หัวตารางเพื่อสลับการเรียงลำดับ (Ascending ⬆️ / Descending ⬇️ / Default)
   - รองรับทุกคอลัมน์สำคัญ: `บัญชีผู้ใช้` (ตามชื่อภาษาไทย/อังกฤษ), `แผนก`, `สถานะ AD`, `สิทธิ์ระบบลูก (Spokes)`, และ `การเข้าใช้งาน`
   - แสดงไอคอน `ArrowUpDown`, `ArrowUp`, และ `ArrowDown` พร้อมเอฟเฟกต์ Hover และ Tooltip
   - การส่งออก Excel รองรับการเรียงลำดับตามที่ผู้ใช้จัดเรียงไว้ทันที
2. **เปลี่ยนชื่อหัวตาราง:**
   - เปลี่ยนจาก `พนักงาน / บัญชีผู้ใช้` เป็น **`บัญชีผู้ใช้`** กระชับและชัดเจน
3. **ปรับปุ่มจัดการสิทธิ์ในแต่ละบรรทัดเป็นไอคอนล้วน:**
   - นำข้อความ "จัดการสิทธิ์" ออก เหลือเฉพาะไอคอนรูปเฟือง `[⚙️ Settings]` ขนาดพอดี สไตล์โมเดิร์นพร้อม Tooltip ช่วยให้ตารางสะอาดตา ไม่กินพื้นที่แนวนอน

### 2. ผลการตรวจสอบคุณภาพ:
- Frontend TypeScript `npx tsc --noEmit`: ผ่าน 0 errors (100%)

---

## Sprint 19: ปรับปรุงความถูกต้องข้อมูล: แสดงอีเมลเฉพาะผู้ใช้ M365 เท่านั้น และแสดงแผนกเฉพาะที่ดึงได้จาก AD OU เท่านั้น ห้ามใส่ค่าทดแทน (13 ต.ค. 2026)
### 1. นโยบายการแสดงผลข้อมูลที่ถูกต้องตามคำสั่งผู้ใช้:
- **อีเมล (Email):** ผู้ใช้ที่มีอีเมลคือผู้ที่ใช้งาน **Microsoft 365** เท่านั้น หากผู้ใช้ไม่ได้เชื่อมต่อหรือไม่มีสิทธิ์ใน M365 จะไม่แสดงอีเมลโดยเด็ดขาด (`email = null`) ห้ามสังเคราะห์อีเมลสมมติหรือนำอีเมลจาก Spoke อื่นมาใส่
- **แผนก (Department):** ผู้ใช้ที่จะมีแผนกจะต้องเป็นผู้ใช้ใน **Active Directory (AD)** และต้องสามารถดึง **Organizational Unit (OU)** ออกมาได้จริงเท่านั้น หากดึง OU ไม่ได้ หรือเป็นบัญชีเฉพาะระบบ/Spoke ให้แสดงผลเป็นขีด `-` ห้ามใส่ชื่อกลุ่ม pfSense (เช่น OpenVPN Client, Captive Portal), ห้ามใส่ "M365 User", "Firewall Local", "Active Directory", หรือ "ทั่วไป" โดยเด็ดขาด เพราะการใส่ค่าทดแทนทำให้เข้าใจผิด

### 2. รายละเอียดการปรับปรุงโค้ด:
- **`backend/app/api/v1/directory.py`:** เพิ่มฟังก์ชัน `_clean_directory_attributes` ตรวจสอบสิทธิ์ M365 ก่อนคืนค่าอีเมล และกรองค่าแผนกที่ไม่ใช่ AD OU ทิ้ง (คืนค่าเป็น `None`)
- **`backend/app/services/scheduler.py`:** แยกเงื่อนไขการบันทึก `MasterIdentity` ชัดเจน: ฟิลด์ `email` จะรับค่าเฉพาะเมื่อซิงก์จาก M365 เท่านั้น และฟิลด์ `department` จะรับค่าเฉพาะเมื่อซิงก์จาก AD เท่านั้น (ไม่รับค่ากลุ่มจาก pfSense/Spoke อื่น)
- **`backend/app/connectors/pfsense.py`:** กำหนด `email: None` และ `department: None` สำหรับบัญชี pfSense ทั้งหมด
- **`backend/app/connectors/m365_graph.py`:** ตัด fallback `dept = "M365 User"` ออก กำหนด `department: None` เพื่อให้แผนกมาจาก AD OU เท่านั้น
- **`backend/app/connectors/ad_proxy.py`:** กำหนด `email: None` (ให้อีเมลมาจาก M365) และดึง `department` จาก `extract_ou_department` โดยหากไม่พบ OU ให้คืนค่า `None` (ตัด fallback "Active Directory" ออก)
- **`backend/app/initial_data.py`:** เพิ่มกระบวนการ Auto-Cleanup เมื่อเซิร์ฟเวอร์เริ่มทำงาน ล้างอีเมลของผู้ใช้ที่ไม่มีบัญชี M365 และล้างแผนกที่ไม่ได้มาจาก AD OU อัตโนมัติในฐานข้อมูล
- **`ciam-extension.js`:** ปรับโค้ดบน AD Sync Agent ให้ดึง OU จาก `DistinguishedName` และไม่สังเคราะห์อีเมล
- **`frontend/src/app/directory/page.tsx`:** ปรับการแสดงผลคอลัมน์แผนกให้แสดงเฉพาะเมื่อมีค่า OU จริง หากไม่มีให้แสดงขีด `-` สีจาง (นำ Badge "ทั่วไป" ออก)

### 3. ผลการตรวจสอบคุณภาพ:
- Frontend TypeScript `npx tsc --noEmit`: 0 errors (100%)
- Backend pytest: 46/46 passed (100%)

---

## Sprint 18: ตัดปุ่มทางลัดที่ซ้ำซ้อนบน Header และ Dashboard ให้ UI สะอาดตา (12 ต.ค. 2026)
### 1. ลบปุ่มทางลัดที่ไม่จำเป็นตามคำขอผู้ใช้:
- ผู้ใช้ระบุว่าปุ่มทางลัดต่างๆ บนหน้าจอรกเกินไป และสามารถคลิกเข้าสู่เมนูหลักผ่าน Sidebar ด้านซ้ายได้โดยตรง
- **จุดที่นำออก:**
  1. ปุ่ม `[⚙️ ตั้งค่าระบบ]` ใน Header ด้านขวาบน (คงเหลือไว้เฉพาะปุ่ม App Portal, กล่องโปรไฟล์ผู้ใช้ และปุ่ม Sign out)
  2. ปุ่ม `[🔔 Telegram & AD Agent]` บนแถบควบคุมของ Dashboard (สามารถคลิกดูผ่านโปรไฟล์ผู้ใช้ใน Header หรือเข้าเมนูตั้งค่าระบบได้)
  3. ปุ่ม `[👥 ทะเบียนผู้ใช้]` บนแถบควบคุมของ Dashboard (สามารถคลิกเข้าเมนู "สารบบผู้ใช้ (Directory)" บน Sidebar ได้)
- คงเหลือไว้เฉพาะปุ่ม **`[🔄 รีเฟรช]`** สำหรับอัปเดตข้อมูลสรุปของ Dashboard

### 2. ผลการตรวจสอบคุณภาพ:
- Backend pytest: 46/46 passed (100%)
- Frontend TypeScript `npx tsc --noEmit`: 0 errors (100%)

---

## Sprint 17: อัปเดตล่าสุด: ปุ่ม Excel ไอคอนล้วน, ยกเลิกสร้างอีเมลสมมติ (@windowasia.com), จำจำนวนแถวต่อหน้าใน LocalStorage, ปรับสวิตช์ Spoke เป็น On/Off และยุบปุ่มตั้งค่าเชื่อมต่อ (12 ต.ค. 2026)
### 1. ปุ่มดาวน์โหลด Excel เป็น Icon ล้วน (Directory Page):
- นำข้อความ `ดาวน์โหลด Excel` ออก เหลือเฉพาะไอคอนเอกสาร Excel สีเขียว พร้อม Tooltip สวยงามและ Micro-animation ขณะคลิก

### 2. ตรวจสอบที่มาของ Email และยกเลิกการสร้างอีเมลสมมติอัตโนมัติ:
- **สาเหตุที่เคยแสดงอีเมลทั้งที่ไม่มีใน M365:** ในโค้ดเดิม (`ad_proxy.py`, `scheduler.py`, `agent.py`, `initial_data.py`) มี Fallback อัตโนมัติว่าหากบัญชีไม่มีอีเมลแต่เป็นบัญชีองค์กร จะสังเคราะห์อีเมลปลอมขึ้นมาเป็น `{username}@windowasia.com` (เช่น `vip2@windowasia.com`)
- **การแก้ไข:** ลบตรรกะการสังเคราะห์อีเมลสมมติออกทั้งหมด หากผู้ใช้ไม่มีบัญชีใน M365 และไม่มี Attribute `mail` ใน Active Directory ฟิลด์ Email จะมีค่าเป็น `null` และหน้าเว็บจะไม่แสดงอีเมลหลอกตา

### 3. จำค่า Dropdown จำนวนแถวต่อหน้า (Pagination Limit) ตลอดการใช้งาน:
- บันทึกค่าที่เลือก (10, 25, 50, 100) ลง `localStorage` (`ciam_directory_page_size`)
- เมื่อเปิดหน้า Directory ครั้งถัดไประบบจะโหลดค่าเดิมกลับมาแสดงผลทันทีโดยไม่ต้องเลือกใหม่

### 4. ที่มาของแผนก "Engineering" และบัญชี Lifecycle Test:
- บัญชี `Lifecycle Test efa45e` (`test.user.efa45e`) ที่มีแผนก `Engineering` เกิดขึ้นจากการรัน Automated API Tests (`test_api_flow.py`) ทดสอบวงจร Provisioning & Deprovisioning บัญชี
- ได้เพิ่มการทำ Cleanup ล้างบัญชีทดสอบ `test.user.%` อัตโนมัติหลังรัน Test เสร็จสิ้นทุกครั้ง

### 5. ปรับปุ่ม Spoke เป็นสวิตช์เปิด/ปิด (ON / OFF):
- เปลี่ยนจากปุ่ม Badge ข้อความ Active/Disabled มาเป็น **Toggle Switch On/Off สไตล์โมเดิร์น**:
  - เมื่อเปิดใช้งาน (ON): พื้นหลังสีเขียว `bg-emerald-600` สวิตช์เลื่อนไปทางขวา แสดงข้อความ `ON`
  - เมื่อปิดใช้งาน (OFF): พื้นหลังสีเทา `bg-slate-300` สวิตช์เลื่อนไปทางซ้าย แสดงข้อความ `OFF`
- ปรับสวิตช์ใน Edit Modal ให้เป็น On/Off ในรูปแบบเดียวกัน

### 6. ยุบปุ่ม SSO และ M2M Key รวมเป็นปุ่มเดียว:
- ยุบปุ่ม `[🔒 SSO]` และ `[🔑 M2M Key]` ที่เปิดหน้าต่างเดียวกัน รวมเป็นปุ่มเดียวชื่อ **`[⚙️ ตั้งค่าเชื่อมต่อ]`**

### 7. การตรวจสอบคุณภาพ:
- Backend pytest: 46/46 passed (100%)
- Frontend TypeScript `npx tsc --noEmit`: 0 errors (100%)

---

## Sprint 16: อัปเดตก่อนหน้า: แก้ไขปัญหาบันทึกความถี่แจ้งเตือน Telegram (interval_hours) เด้งกลับเป็น 4 ชั่วโมง (12 ต.ค. 2026)
### ปัญหาที่พบและสาเหตุ (Root Cause):
- เมื่อผู้ใช้เลือกความถี่ในการตรวจเช็คเป็น **"ทุกๆ 1 ชั่วโมง"** แล้วกด **"บันทึกการตั้งค่า Telegram"** ค่าจะเด้งกลับมาเป็น **4 ชั่วโมง** เสมอ
- **สาเหตุ:** คอลัมน์ `setting_value` ในโมเดล `SystemSetting` (`setting.py`) ถูกประกาศเป็น `Column(JSON)` แบบพื้นฐาน ซึ่ง SQLAlchemy ไม่ตรวจจับการแก้ไขค่าใน Dictionary ภายใน (In-place mutation) ทำให้เมื่อรันคำสั่ง `setting.setting_value = current_val` โดยที่เป็นออบเจกต์เดิม SQLAlchemy ถือว่าไม่มีฟิลด์ใดเปลี่ยนแปลง (No-op) และไม่ส่งคำสั่ง `UPDATE system_settings` ไปยัง PostgreSQL เลย เมื่อตอบกลับหรือรีโหลด Session ใหม่ ค่าจึงดึงของเดิม (4 ชั่วโมง) กลับมาแสดง
- **การแก้ไข:**
  1. ใน `backend/app/models/setting.py`: ปรับ `setting_value` เป็น `Column(MutableDict.as_mutable(JSON))` เพื่อให้ SQLAlchemy ตรวจจับการเปลี่ยนแปลงของ Dictionary ใน JSON โดยอัตโนมัติ
  2. ใน `telegram_service.py` และ `scheduler.py`: คัดลอก Dict ด้วย `dict(...)` พร้อมเรียกใช้ `flag_modified(setting, "setting_value")` และ `db.refresh(setting)` เพื่อรับประกันว่าการ `UPDATE` จะถูกบันทึกลงฐานข้อมูล 100%
  3. ใน `frontend/src/app/settings/page.tsx`: ปรับการผูกค่าเป็น `telegramConfig.interval_hours ?? 4` และเพิ่มตัวเลือกความถี่ `ทุกๆ 8 ชั่วโมง` ให้ครบถ้วน
- **การตรวจสอบคุณภาพ:**
  - เพิ่ม Unit Test ใน `test_api_flow.py` ยืนยันการอัปเดต `interval_hours = 1` และตรวจสอบการเรียก `GET` ซ้ำ ผ่าน 100%
  - Frontend TypeScript `npx tsc --noEmit`: 0 errors

---

## Sprint 15: อัปเดตก่อนหน้า: แก้ไข Modal เลื่อนหลุดขอบบน, เพิ่มเมนู System Settings ใน Sidebar & Header, แก้ไข Error ซิงก์ทุกระบบทันที (now_utc), และเพิ่มปุ่ม Enable/Disable Spoke (12 ต.ค. 2026)
### 1. แก้ไขปัญหากดชื่อผู้ดูแลระบบแล้วหน้าจอหลุดหายไปด้านบน (Admin Profile Modal Cutoff):
- **สาเหตุ:** การใช้ CSS Flexbox `items-center` ร่วมกับ `overflow-y-auto` บน Container modal ที่มีความสูงมากกว่า Viewport ทำให้หัว Modal ถูกดันขึ้นไปในพื้นที่พิกัดติดลบ ไม่สามารถเลื่อนกลับลงมาได้
- **การแก้ไข:** ใน `AdminProfileModal.tsx` ปรับโครงสร้าง Wrapper เป็น `items-start sm:items-center py-6 sm:py-10 max-h-[90vh] flex flex-col my-auto` พร้อมยึด Header แบบ `shrink-0` ทำให้หัวข้อและปุ่ม `[X]` ปิดหน้าต่างแสดงผลอยู่บนหน้าจอตลอดเวลา เลื่อนเนื้อหาภายในได้อย่างราบรื่น
- เพิ่มแบนเนอร์ในแท็บ 2 สำหรับเข้าถึงหน้า **"ตั้งค่าระบบส่วนกลาง (System Settings)"** ได้โดยตรง

### 2. เพิ่มลิงก์และเมนูเข้าสู่หน้า System Settings (/settings):
- เพิ่มเมนู `ตั้งค่าระบบ (System Settings)` ใน `Sidebar.tsx` ของแผงควบคุมหลัก
- เพิ่มปุ่มลัด `ตั้งค่าระบบ` บน Header มุมขวาบนติดกับชื่อผู้ดูแลระบบ
- หน้านี้เป็นศูนย์กลางกำหนดค่าระดับ System-Wide ได้แก่: Telegram Bot Token, Group Chat ID, เวลา Scheduled Sync ประจำวัน, และ Live Health Status

### 3. แก้ไขข้อผิดพลาด "การซิงก์ทุกระบบล้มเหลว [500 Internal Server Error]":
- **สาเหตุ:** ใน `backend/app/services/scheduler.py` ฟังก์ชัน `execute_sync_all` มีการเรียกใช้ตัวแปร `now_utc` แต่ไม่ได้ประกาศไว้ในบรรทัดเริ่มต้น ส่งผลให้เกิด `NameError: name 'now_utc' is not defined`
- **การแก้ไข:** ประกาศ `now_utc = datetime.now(timezone.utc)` ตั้งแต่บรรทัดแรกของ `execute_sync_all`

### 4. เพิ่มปุ่ม Enable / Disable Spoke และตัดการใช้งาน Spoke ที่ถูกปิดออกจากทุกส่วนของ CIAM:
- **บนหน้า Applications (`/applications`):**
  - เพิ่มปุ่มสลับสถานะ `Active / Disabled` บนการ์ดระบบแต่ละตัว พร้อมมีไฟบอกสถานะ
  - แสดงการ์ดระบบที่ปิดใช้งานในลักษณะจางลง (Dimmed & Opacity 75%)
  - เพิ่มสวิตช์สถานะ Spoke ในหน้าต่างแก้ไขระบบ (Edit Modal)
- **การคัดกรอง Spoke ที่ถูกปิด (Disabled) ออกจากระบบ:**
  - **Directory (`/directory`):** ใน `list_users` และ `get_user_detail` กรองเฉพาะ `ConnectedApplication.is_active == True` ทำให้ระบบที่ปิดใช้งานไม่ปรากฏใน Badge สถานะหรือรายละเอียดบัญชี
  - **Dashboard & KPIs (`/dashboard`):** กรองนับเฉพาะระบบที่ `is_active == True` ไม่นำ Spoke ที่ปิดมานับรวม
  - **Ghost Account Reconciliation:** กรองไม่นำ Spoke ที่ปิดมาตรวจสอบ Ghost Accounts
  - **Offboarding Preview & Execution (`/offboarding`):** กรองไม่นำ Spoke ที่ปิดมาระงับบัญชี
  - **Automated Sync (`execute_sync_all`):** ข้ามการซิงก์ Spoke ที่ปิดโดยอัตโนมัติ

### 5. การตรวจสอบคุณภาพ:
- Backend pytest: 46/46 passed (100%)
- Frontend TypeScript: `npx tsc --noEmit` 0 errors (100%)

---

## Sprint 14: อัปเดตก่อนหน้า: สกัดแผนกจาก AD OU (Users WA), ดึง Telegram ID จาก AD Pager พร้อมปุ่มทดสอบ DM และหน้าตั้งค่าระบบ (/settings) (12 ต.ค. 2026)
### 1. สกัดแผนกอิงตามโครงสร้าง OU (Users WA) ใน Active Directory:
- **เหตุผล:** ผู้ใช้ทั้งหมดอยู่ภายใต้ `OU=Users WA,DC=wa,DC=net` ซึ่งแบ่งแผนกเป็น OU ย่อย (เช่น `Purchasing`, `IT`, `HR`, `Account`, `Sales`, `Production`)
- **การแก้ไข:** ใน `ad_proxy.py` เพิ่มฟังก์ชัน `extract_ou_department(dn)` สกัดชื่อแผนกจาก DistinguishedName โดยอัตโนมัติ ทั้งในโหมดผ่าน AD Sync Agent (`_normalize_ad_users`) และ LDAP Direct Connection (`_query_ldap_users`) พร้อมอัปเดตลงตาราง `MasterIdentity.department` ใน `scheduler.py`

### 2. นำฟิลด์ Telegram ID จาก AD Pager มาใช้งานแทน `• N/A` พร้อมปุ่มทดสอบ DM:
- **ฟิลด์ Pager ใน AD Properties:** ผู้ใช้บน Active Directory มีหมายเลข Telegram ID บันทึกอยู่ที่ `Telephones > Pager` (เช่น `7656347433`)
- **การเชื่อมโยงระบบ:** ดึง `pager` แมปเข้าสู่ `telegram_id` ใน `MasterIdentity` และแสดงในหน้า `/directory` ด้วยไอคอน Telegram (เครื่องบินกระดาษ)
- **ปุ่มทดสอบ DM:** ปรับแต่ง UI ให้สะอาดตา โดยเปลี่ยนจากปุ่มข้อความเหลี่ยม `ทดสอบ DM` มาเป็นปุ่มลูกศรไอคอน Telegram ด้านหน้าหมายเลข Telegram ID โดยตรง (กดที่ลูกศรเพื่อยิง DM ทดสอบได้ทันที) พร้อมมี Loading Spinner และ Tooltip บอกวิธีใช้งานชัดเจน

### 3. หน้าตั้งค่าระบบแบบรวมศูนย์ (/settings) และเมนูใหม่บน Navbar:
- **หน้าเว็บใหม่:** `frontend/src/app/settings/page.tsx` รวบรวมการตั้งค่าสำคัญทั้งหมด:
  - **Telegram Bot & Group Alerts:** ตั้งค่า Bot Token (แสดง/ซ่อนได้), Group Chat ID, เวลาเริ่มแจ้งเตือน, ความถี่ (Interval 1-24 ชม.), และปุ่ม "ทดสอบส่ง Alert เข้ากลุ่ม Telegram"
  - **Automated Directory Sync Schedule:** ตั้งเวลาซิงก์ประจำวัน (เช่น 04:00 น.), สวิตช์เปิด/ปิด, ข้อมูล Next Run, และปุ่ม "ซิงก์ระบบทั้งหมดทันที"
  - **Active Directory Integration Specs:** อธิบายการสกัดแผนกจาก OU และ Telegram ID จาก Pager
  - **Live System Health Snapshot:** มอนิเตอร์สถานะฐานข้อมูล PostgreSQL, AD Gateway Port 3100, และระบบลูกที่ออนไลน์
- **การตรวจสอบคุณภาพ:**
  - Backend pytest: 46/46 passed (100%)
  - Frontend TypeScript: `npx tsc --noEmit` 0 errors (100%)

---

## Sprint 13: อัปเดตก่อนหน้า: แก้ไข 500 Internal Server Error จาก Duplicate Username และปฏิบัติตามกฎ Sandbox อย่างเคร่งครัด (12 ต.ค. 2026)
### 1. ปัญหาและสาเหตุที่พบ (Root Cause of 500 Error):
- Terminal ฝั่ง AD Sync Agent ดึงบัญชี HO สำเร็จสมบูรณ์: `Total 41 accounts (1 FreeRADIUS + 40 Local)` และส่ง `SUCCESS 200` กลับมายัง Central IAM
- แต่หน้าเว็บขึ้นแจ้งเตือน `ไม่สามารถดึงข้อมูลบัญชีจาก PFSENSE_HO: API Error [500]: Internal Server Error`
- **สาเหตุ:** ในฟังก์ชัน `persist_spoke_inventory` (`scheduler.py`) หากมีชื่อผู้ใช้ซ้ำกันระหว่างกลุ่ม FreeRADIUS VPN และ Local Users (หรือมีรายการชื่อผู้ใช้ซ้ำกันในชุดข้อมูลที่ดึงมา) ระบบจะพยายามสร้างแถวใน `app_account_mappings` ซ้ำซ้อน ซึ่งละเมิด Unique Constraint (`uq_app_username_per_app`) ในฐานข้อมูล ส่งผลให้เกิดข้อผิดพลาด 500
- **การแก้ไข:** เพิ่มการ Deduplicate รายชื่อบัญชีตาม `username.lower()` ก่อนนำเข้าลูปประมวลผลใน `persist_spoke_inventory` เพื่อป้องกันการเกิด Unique Violation อย่างเด็ดขาด

### 2. กฎเหล็กการไม่แตะต้องไฟล์นอก Sandbox (Strict Sandbox Boundary Protocol):
- **ห้ามแก้ไขไฟล์ใดๆ นอกโฟลเดอร์ Workspace (`D:\Python\Central-IAM`) โดยเด็ดขาด** (เช่น `D:\Python\ADSyncAgent` หรือที่อื่นๆ) เว้นแต่ผู้ใช้จะอนุญาตก่อน
- ทุกครั้งที่ต้องมีการอัปเดตโค้ดสำหรับรันบน Server / Spoke Agent ภายนอก **ต้องแสดงโค้ดออกมาในบทสนทนาให้ผู้ใช้ตรวจสอบและ Copy ไปวางเองเท่านั้น**

---

## Sprint 12: อัปเดตก่อนหน้า: แก้ปัญหาดูข้อมูลสด pfSense HO ไม่แสดง (AD Sync Agent Gateway Routing & Endpoints) (12 ต.ค. 2026)
### ปัญหาที่พบและการวิเคราะห์รากเหง้า (Root Cause):
- เมื่อกดดูข้อมูลสดของ pfSense FAC ดึงได้ปกติ 168 บัญชี (77 FreeRADIUS + 91 Local) แต่ pfSense HO ขึ้นแจ้งเตือน:
  `ระบบปลายทางออฟไลน์ (Offline) - pfSense ไม่ตอบรับ (http://172.18.0.1:3100/api/v1/pfsense/ho)`
- Log ฝั่ง AD Sync Agent Terminal (Port 3100): บันทึก `ERROR 404 | User: N/A | App: WA_PROD | IP: WA_PROD` 3 ครั้งติดกัน
- **สาเหตุ:**
  1. เนื่องจาก Central IAM อยู่บน Cloud VPS (`157.173.219.153`) ไม่สามารถคุยตรงกับ LAN IP ภายใน (`192.168.10.1`) ได้ ต้องวิ่งผ่าน SSH Tunnel Gateway Port 3100 (`http://172.18.0.1:3100/api/v1/pfsense/ho`)
  2. ตัว Agent บน Windows Server ยังไม่มี Endpoint `/api/v1/pfsense/ho/users` และ `/api/v1/pfsense/ho` หรือยังไม่ได้เพิ่ม Route ให้ชี้ไปยัง `192.168.10.1` (Port 8088/443) จึงส่งผลให้ Express ตอบกลับ 404
  3. ใน `pfsense.py` ฟังก์ชัน `health_check()` และ `sync_inventory()` เดิมยังไม่ได้ probe รวม endpoint `/users` สำหรับทดสอบผ่าน Gateway Proxy

### รายละเอียดการแก้ไข:
1. **Connector Layer (`pfsense.py` & `factory.py`):**
   - กำหนด default Base URL ของ `pfsense_ho` ให้วิ่งผ่าน Gateway `http://172.18.0.1:3100/api/v1/pfsense/ho` ให้ตรงกับสถาปัตยกรรมเดียวกับ FAC
   - ปรับปรุง `health_check()` และ `sync_inventory()` ให้ probe Candidate Endpoints ครอบคลุมทั้ง `/users`, `/health`, และ Native pfSense Endpoints
2. **AD Sync Agent Gateway Extension (`pfsense-extension.js`):**
   - ปรับปรุง Extension สำหรับรันบน AD Sync Agent Server ให้รองรับทั้งไซต์ `FAC` (`https://192.168.12.1:8088`) และ `HO` (`https://192.168.10.1:8088`)
   - รองรับ Auto-Fallback Port (8088 <-> 443) อัตโนมัติในกรณีที่ pfSense แต่ละไซต์ตั้งพอร์ต WebConfigurator ต่างกัน
   - เพิ่ม Route `/api/v1/pfsense/ho/users` และ `/api/v1/pfsense/ho` พร้อมทั้ง Endpoint Health และ 1-Click Offboarding
3. **ผลการทดสอบความถูกต้อง:**
   - Backend Pytest: 46/46 passed (100%)
   - Frontend TypeScript: `npx tsc --noEmit` 0 errors (100%)

---

## Sprint 11: อัปเดตก่อนหน้า: เพิ่ม Spoke Connector สำหรับ pfSense HO (Head Office: 192.168.10.1) (12 ต.ค. 2026)
### รายละเอียดฟีเจอร์การเชื่อมต่อ pfSense HO:
1. **Spoke Registration & Seed Data (`initial_data.py`):**
   - เพิ่มระบบเชื่อมต่อ `pfsense_ho` (pfSense Firewall & VPN - Head Office) เข้าสู่ตาราง `connected_applications`
   - รหัสแอป: `pfsense_ho`, ชื่อ: `pfSense Firewall & VPN (Head Office)`
   - ประเภท Connector: `PFSENSE`, Network Policy: `VPN_ONLY`
   - Base URL: `https://192.168.10.1` (REST API สำนักงานใหญ่)
   - ปรับการ Auto-heal ให้เจาะจงเฉพาะ IP เก่า `192.168.12.11` ไม่ให้กระทบ `192.168.10.1` ของ pfSense HO
2. **Connector Layer & Multi-Endpoint Resilience (`pfsense.py` & `factory.py`):**
   - รองรับการเชื่อมต่อตรงผ่าน HTTPS ด้วย `verify=False` (สำหรับ Self-signed certs บน pfSense WebGUI)
   - ปรับ `health_check()` ให้รองรับทั้ง Endpoint Proxy (`/health`) และ Native pfSense-pkg-RESTAPI (`/api/v1/system/status`, `/api/v1/status`, `/api/v1/user`)
   - ปรับ `sync_inventory()` ให้นำข้อมูลรายชื่อทั้งรูปแบบ CIAM (`accounts`) และ Native pfSense (`data`) มา Normalize เป็นโครงสร้างเดียวกัน
   - ปรับ `set_account_status()` ให้รองรับทั้ง Endpoint `/users/{username}/status` และ `PATCH /api/v1/user` (`{"username": username, "disabled": bool}`)
   - เพิ่ม Fast-fail เมื่อตรวจพบ `ConnectError` หรือ `ConnectTimeout` เพื่อไม่ให้วนซ้ำรอ Timeout เสียเวลา
3. **ผลการทดสอบความถูกต้อง (Type Integrity & Test Suite):**
   - Backend Pytest: ผ่าน 46/46 (100% รวม unit tests `tests/test_pfsense_connector.py`)
   - Frontend TypeScript: ผ่าน `tsc --noEmit` ได้ 0 errors (100%)

---

## Sprint 10: สรุปแผนงานและแนวทางการพัฒนา: นำ Spoke Integration Framework ไปใช้กับระบบ On-Premise PHP + MySQL (12 ต.ค. 2026)
### บริบทและโจทย์งาน:
- เตรียมให้ทีม Dev ภายในนำ Framework การซิงก์และเชื่อมต่อกับ Central IAM ([SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md) v2.7.0) ไปใช้กับแอปพลิเคชันภายใน
- สภาพแวดล้อมระบบของทีม Dev: พัฒนาแบบ **Manual (Native/Custom PHP)** ติดตั้งบนเซิร์ฟเวอร์ **On-Premise** ภายในองค์กร และเชื่อมต่อกับ **MySQL**

### ข้อสรุปและการวิเคราะห์ทางเทคนิค:
1. **ความเข้ากันได้ของ Framework (100% Compatible):**
   - สเปกกลางของ CIAM เป็น Technology-Agnostic อิงตามมาตรฐานสากล (REST API, JSON, OIDC/OAuth 2.0 with PKCE) PHP ดั้งเดิมรองรับครบถ้วนผ่าน `cURL`, `json_encode()` / `json_decode()`, และ `PDO`/`mysqli`
   - **โหมดการเชื่อมต่อที่แนะนำสำหรับ On-Premise:**
     - **Mode C (Outbound Agent Mode):** เหมาะที่สุดสำหรับระบบ On-Premise ที่ไม่มี Public Inbound IP โดยให้เขียนสคริปต์ PHP เล็กๆ (เช่น `ciam_agent.php`) ตั้งรันผ่าน Windows Task Scheduler หรือ Linux Cronjob ทุก 1–2 นาที ยิง Outbound HTTPS 443 ไปที่ `POST /api/v1/agent/heartbeat` เพื่อส่งรายชื่อและดึงคำสั่งระงับสิทธิ์ (1-Click Offboard)
     - **Mode B (SSO-Only Client Mode):** หากระบบต้องการแค่ฟังก์ชันล็อกอินผ่าน CIAM (ไม่ต้องการ Offboard อัตโนมัติ) สามารถทำแค่หน้า OIDC PKCE Login & Callback
2. **การนำ Git มาใช้ในกระบวนการพัฒนา (Git Workflow สำหรับ On-Premise):**
   - ช่วยเปลี่ยนผ่านจากการแก้โค้ดสดบนเซิร์ฟเวอร์ (Direct FTP/Live Edit) สู่ Version Control ตามมาตรฐาน ISO 27001
   - Dev พัฒนาบนเครื่องตนเอง `git commit` / `git push` และบน On-Premise Server ใช้คำสั่ง `git pull` เพื่ออัปเดตโค้ดอย่างปลอดภัย
   - **กฎเหล็กด้านความปลอดภัย:** รหัสผ่าน MySQL, CIAM Client Secret, และ API Key ต้องแยกเก็บใน `.env` หรือ `config.php` และใส่ใน `.gitignore` เสมอ ห้าม commit ขึ้น Git
3. **การปรับแต่งฐานข้อมูล MySQL เดิม:**
   - ตาราง `users` เดิมเพิ่มเพียง 3 คอลัมน์: `ciam_sub` VARCHAR(100), `auth_provider` VARCHAR(20) DEFAULT 'local', `is_active` TINYINT(1) DEFAULT 1
   - เพิ่มตาราง `system_settings` เก็บค่า Config (Client ID, Client Secret, CIAM Base URL)
4. **ความต่อเนื่องของระบบงาน (Break-Glass Fallback):**
   - ต้องมีทางเลือกให้ Admin สามารถล็อกอินผ่านรหัสผ่าน Local Admin เดิมของ MySQL ได้ เผื่อกรณีเครือข่ายอินเทอร์เน็ตโรงงานขัดข้อง

---

## Sprint 9: อัปเดตก่อนหน้า: ถอดปุ่มซิงก์ซ้ำซ้อนออกจากหน้าทะเบียนผู้ใช้ (Single Responsibility) (11 ต.ค. 2026)
### รายละเอียดการปรับปรุง:
1. **หน้าทะเบียนผู้ใช้ (`frontend/src/app/directory/page.tsx`):**
   - ถอดปุ่ม `🔄 ซิงก์ข้อมูล` ใน Toolbar ออกตามหลักสถาปัตยกรรม Single Responsibility
   - หน้าทะเบียนผู้ใช้ทำหน้าที่ดูและจัดการสิทธิ์ ส่วนการจัดการซิงก์ Spoke เป็นหน้าที่ของหน้าระบบลูก (`/applications`) และตัวตั้งเวลาอัตโนมัติประจำวัน (04:00 AM) ไม่ปะปนกัน
2. **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend TypeScript `tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 8: อัปเดตก่อนหน้า: บันทึกบัญชีสดเข้าฐานข้อมูลอัตโนมัติ (Auto-persist) (11 ต.ค. 2026)
### สาเหตุที่หน้าทะเบียนผู้ใช้ยังขึ้น 90 คน:
- Modal "รายชื่อผู้ใช้สด" ดึงข้อมูลจาก M2M Endpoint สด (`168 บัญชี`) แต่เดิมไม่ได้บันทึกลงฐานข้อมูล `app_account_mappings` โดยอัตโนมัติ
- หน้าทะเบียนผู้ใช้ (`/directory`) อ่านข้อมูลจากฐานข้อมูลของ Central IAM ซึ่งเดิมค้างอยู่ที่รอบการซิงก์ครั้งแรก (90 บัญชี Local)
### รายละเอียดการแก้ไข:
1. **บันทึกบัญชีสดลงฐานข้อมูลอัตโนมัติ (`backend/app/api/v1/applications.py`):**
   - เมื่อเปิดดู Modal บัญชีสด (`get_application_inventory`) ระบบจะเรียก `_persist_inventory()` เพื่อบันทึกบัญชีสดทั้ง 168 บัญชีเข้า `app_account_mappings` และ `MasterIdentity` ทันที
   - กักกันบัญชี Shop (`is_shop_acc`) ให้ `is_active_in_ad = False` และ `is_corp = False` เพื่อไม่ให้ถูกเข้าใจผิดว่าเป็นบัญชีองค์กรใน AD
2. **ความสอดคล้องของ Scheduler ตี 4 (`backend/app/services/scheduler.py`):**
   - รวมศูนย์การบันทึกบัญชีของรอบอัตโนมัติประจำวัน (04:00 AM) ให้ใช้ฟังก์ชัน `persist_spoke_inventory()` ตัวเดียวกัน เพื่อรับประกันว่าบัญชีจากทุก Spoke จะถูกอัปเดตลงทะเบียนผู้ใช้ครบถ้วนโดยไม่มีข้อผิดพลาด
3. **ปรับ Modal ให้สะอาดตา (`frontend/src/app/applications/page.tsx`):**
   - ถอดปุ่มซิงก์แมนนวลใน Modal ออก เพื่อไม่ให้สับสนว่าผู้ใช้จำเป็นต้องคอยกดทุกครั้ง (ระบบซิงก์อัตโนมัติอยู่แล้วทั้งรอบตี 4 และรอบที่กดเปิดดูรายชื่อสด)
4. **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend TypeScript `tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 7: อัปเดตก่อนหน้า: ปรับปรุงการแยกแยะบัญชี pfSense Local / FreeRADIUS และตัดปุ่ม Excel ซ้ำซ้อน (11 ต.ค. 2026)
### รายละเอียดการปรับปรุง:
1. **หน้าทะเบียนผู้ใช้ (`frontend/src/app/directory/page.tsx`):**
   - ตัดปุ่ม "ดาวน์โหลด Excel" ใน Header ด้านบนออก เหลือเฉพาะปุ่มไอคอน Excel ถัดจากปุ่มค้นหาใน Toolbar
   - ปรับการคำนวณ `ACTIVE ใน AD` และการแสดงผลคอลัมน์ "สถานะ AD" สำหรับบัญชีสาขา (WA Shop) ให้แสดงเป็น `-` (ไม่ใช่จุดเขียว Active ใน AD)
2. **ระบบการจำแนกประเภทบัญชี (`backend/app/api/v1/directory.py` & `initial_data.py`):**
   - แยกบัญชีสาขา pfSense Local / FreeRADIUS (`wa-shop...`, `ws-...`) ออกจากบัญชี AD องค์กรอย่างเด็ดขาด
   - ป้องกันการสร้างสิทธิ์ `DIRECT • AD` ให้กับบัญชี Shop โดยไม่ตั้งใจ
3. **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend TypeScript `tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 6: อัปเดตก่อนหน้า: เพิ่ม Spoke Connector สำหรับ pfSense FAC (Firewall, FreeRADIUS VPN & Captive Portal) (11 ต.ค. 2026)
### รายละเอียดฟีเจอร์การเชื่อมต่อ pfSense FAC:
1. **PfSenseConnector Class (`backend/app/connectors/pfsense.py`):**
   - พัฒนา Connector เฉพาะทางสำหรับ pfSense สื่อสารผ่าน AD Sync Agent Security Proxy (`http://172.18.0.1:3100/api/v1/pfsense/fac`)
   - รองรับ `health_check()` ตรวจสอบสถานะ Online และ Latency ของ pfSense
   - รองรับ `sync_inventory()` กวาดบัญชี FreeRADIUS VPN และ Local Users ขึ้นมาแสดงบน CIAM
   - รองรับ `set_account_status()` และ `deprovision()` ส่งคำสั่ง 1-Click Offboarding สั่งระงับสิทธิ์ VPN และตัดเซสชัน Captive Portal ทันที
2. **Connector Factory & Initial Data (`factory.py` & `initial_data.py`):**
   - ลงทะเบียนประเภท `PFSENSE` ใน Connector Factory
   - เพิ่ม `pfsense_fac` ในรายการ Spoke เริ่มต้น:
     - `app_code`: `pfsense_fac`
     - `app_name`: `pfSense Firewall & VPN (Factory)`
     - `connector_type`: `PFSENSE`
     - `base_url`: `http://172.18.0.1:3100/api/v1/pfsense/fac`
     - `network_policy`: `VPN_ONLY`
- **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend TypeScript `tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 5: อัปเดตก่อนหน้า: เพิ่มปุ่มและฟังก์ชันดาวน์โหลดทะเบียนผู้ใช้เป็น Excel (.xlsx) พร้อมไอคอน Excel (/directory) (10 ต.ค. 2026)
### รายละเอียดฟีเจอร์การส่งออก Excel:
1. **ไอคอน Microsoft Excel เฉพาะตัว (Custom Green Spreadsheet Icon):**
   - ออกแบบไอคอน SVG คมชัดสีเขียวเข้มสไตล์ Microsoft Excel พร้อมตัวอักษร X และตารางสเปรดชีต
   - วางปุ่มดาวน์โหลดใน 2 จุดยุทธศาสตร์ที่เข้าถึงง่าย:
     1. **Header Action Bar:** วางเคียงข้างปุ่ม `+ เพิ่มผู้ใช้` และ `ศูนย์ระงับสิทธิ์`
     2. **Search & Filter Toolbar:** วางถัดจากปุ่ม `ค้นหา` สะดวกต่อการค้นหา/กรองแล้วกดดาวน์โหลดทันที
2. **การรวบรวมข้อมูลครบถ้วน 17 คอลัมน์ (Comprehensive Columns):**
   - ลำดับ, รหัสพนักงาน, Username, ชื่อ-นามสกุล, อีเมล, แผนก, เบอร์โทรศัพท์, Telegram ID
   - สถานะใน Active Directory (`Active` / `Inactive`)
   - บทบาทใน CIAM (`Super Admin`, `Power User`, `IT Helpdesk`, `Auditor`, `Portal User`)
   - จำนวนระบบลูก และรายชื่อระบบลูกที่ผูกสิทธิ์ (Spokes)
   - รายละเอียดสิทธิ์รายระบบ (แสดงทั้งสถานะ Active/Inactive และประเภท SSO/Direct)
   - สถานะความผิดปกติ (Discrepancy / บัญชีตกค้าง)
   - สถานะการได้รับข้อยกเว้น (Exception Type)
   - ประวัติการเข้าสู่ระบบ AD ล่าสุด, ประวัติเข้าใช้งานระบบลูกล่าสุด, และวันที่บันทึก
3. **การจัดฟอร์แมตเอกสาร Excel:**
   - ปรับความกว้างคอลัมน์อัตโนมัติ (`!cols` auto-width) เพื่อให้อ่านง่ายเมื่อเปิดใน Microsoft Excel หรือ Google Sheets
   - ตั้งชื่อไฟล์อัตโนมัติระบุระบบที่กรองและวันที่ปัจจุบัน: `CIAM_User_Directory_[APP]_[YYYY-MM-DD].xlsx`
- **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend TypeScript `tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 4: อัปเดตก่อนหน้า: Data Analytics & Spoke Accounts Breakdown & IAM Operational KPIs (/page.tsx, /applications) (10 ต.ค. 2026)
### รายละเอียดฟีเจอร์และการวิเคราะห์ข้อมูล (KPI & Roadmap):
1. **การแจกแจงสัดส่วนบัญชีแต่ละระบบลูก (Spoke Account Breakdown):**
   - **Backend API (`GET /api/v1/applications`):** เชื่อมโยง `AppAccountMapping` เข้ากับ `MasterIdentity` เพื่อประมวลผลตัวเลขจริงแบบเรียลไทม์:
     - `active_accounts_count`: บัญชีที่มีสิทธิ์ใช้งานจริงในแอป
     - `inactive_accounts_count`: บัญชีที่ถูกระงับสิทธิ์ (Disabled/Suspended)
     - `synced_ad_accounts_count`: บัญชีที่ผูกกับตัวตน AD องค์กรและสถานะ In-Sync
     - `unsynced_ad_accounts_count`: บัญชีที่สถานะไม่สอดคล้องกับ AD (รอ Reconcile)
     - `local_accounts_count`: บัญชี Local/Service Account เฉพาะระบบ ที่ไม่มีตัวตน AD
   - **Frontend UI (`/page.tsx`):** เพิ่มโหมดสลับมุมมอง 3 มิติ:
     - 🔵 **มิติ AD Sync & Local:** แสดงสัดส่วนแถบ 3 สี (น้ำเงิน = AD Synced, ส้ม = Pending Sync, เทาเข้ม = Local Account)
     - 🟢 **มิติ Active / Inactive:** แสดงสัดส่วนแถบ 2 สี (เขียว = Active, เทา = Inactive/Suspended)
     - 📋 **ตาราง Matrix:** ตารางเปรียบเทียบทุกมิติพร้อมป้ายสถานะ Badge และ Action Link เข้าสู่การจัดการ
2. **IAM Data Analytics & Operational KPIs:**
   - **AD Coverage Ratio (อัตราการผูก AD):** วัดการกำจัด Silo บัญชีแบบดั้งเดิม
   - **Deprovision Backlog (สัดส่วนบัญชี Inactive ค้าง):** ตรวจจับบัญชีที่พ้นสภาพแต่ยังไม่ถูก Revoke ออกจากระบบลูก
   - **SSO Adoption Rate:** สัดส่วนระบบลูกที่รองรับ Centralized SSO
3. **IAM Strategic Improvement Roadmap (จุดที่จะนำไปพัฒนา ปรับปรุงต่อ):**
   - 🛡️ **Shadow Account Elimination:** แผนลดบัญชี Local บน SAP B1 และ Spoke ต่างๆ
   - ⚡ **Inactive Deprovision Backlog:** แผนล้างบัญชี Inactive ค้างท่อเพื่อลดค่าใช้จ่าย License
   - 🚀 **SSO Modernization Roadmap:** ยกระดับ QMS และระบบ Direct Connector สู่ OIDC SSO Standard
- **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend TypeScript `tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 3: อัปเดตก่อนหน้า: ปรับปรุงหน้าแสดงทะเบียนผู้ใช้ (/directory), Header กะทัดรัด Sticky Freeze, และแดชบอร์ดกราฟวิเคราะห์ (/page.tsx) (10 ต.ค. 2026)
### รายการปรับปรุงตามความต้องการของผู้ใช้ (9 ข้อ):
1. **ช่องสถานะ AD (`/directory`):** เปลี่ยนจากป้ายตัวหนังสือ `Active`/`Inactive` เป็นจุดกลมคลีน:
   - 🟢 **กลมสีเขียว (พัลส์เรืองแสง):** เมื่อเปิดใช้งานใน AD (`is_active_in_ad == true`)
   - ⚪ **กลมสีเทา:** เมื่อปิดใช้งานใน AD หรือไม่มีบัญชีใน AD
2. **สิทธิ์ระบบลูก (`/directory`):** แยกการแสดงผลชัดเจนระหว่างระบบที่ **รองรับ SSO (ป้ายฟ้า `SSO`)** กับระบบที่ **Non-SSO / Direct (ป้ายเทา `Direct`)**
3. **คอลัมน์การจัดการ (`/directory`):** รวมทุกปุ่มกระจัดกระจาย (`ผูกกับ AD`, `อนุมัติยกเว้น`, `คืนสิทธิ์`, `ดูสิทธิ์`, `ระงับสิทธิ์`) ให้เหลือ **ปุ่มเดียว `[ จัดการสิทธิ์ ⚙️ ]`** โดยเมื่อกดจะเปิด Popup ที่มีเครื่องมือจัดการครบถ้วนทุกฟังก์ชัน
4. **คำอธิบายเรื่องแผนก:** 
   - Central IAM ยึดแผนกจาก Active Directory (`wa.net`) หรือตอนสร้างผู้ใช้ในระบบ CIAM (`MasterIdentity.department`) เป็น Single Source of Truth
   - ระบบลูกที่ซิงก์กลับมาจะไม่สามารถเขียนทับแผนกของ Master Identity ได้หากมีอยู่แล้ว จึง **ไม่เกิด Conflict ข้ามระบบ**
5. **ย่อ Header เล็กลง 50% และ Freeze ส่วนหัว:**
   - ย่อแถบ Header หลักจาก `h-16` (64px) เหลือ `h-11` (44px)
   - ตัดช่องว่างด้านบนและระหว่าง Header/KPI Cards/Toolbar ออก (เปลี่ยน `space-y-6` เป็น `space-y-2`, ลด padding ใน `AppShell.tsx`, และปรับการ์ด KPI เป็น single-row pills ~30px) คืนพื้นที่แสดงผลตารางได้เพิ่มขึ้นอีกเกือบเท่าตัว
   - ตรึง Search/Filter Toolbar (`sticky top-11 z-20`) และหัวตาราง `<thead>` (`sticky top-0 z-10`) ให้อยู่กับที่เมื่อเลื่อน Scroll ข้อมูลลงมาด้านล่าง
6. **คงค่าสถานะตัวกรอง (Sticky Filter Persistence):** จดจำค่าที่เลือก (`statusFilter`, `appFilter`, `ghostOnly`) ลงใน `localStorage` เข้ามาใหม่ค่าเดิมยังอยู่ครบ
7. **ปุ่มออกจากระบบ:** ปรับเป็นไอคอนรูปประตู (`LogOut`) เพียงอย่างเดียว ไม่มีข้อความตัวหนังสือ
8. **สถานะ AD Sync Agent บน Header:** แสดงปุ่มสถานะสีเขียว 🟢 `AD Sync Agent: ONLINE (2ms)` พร้อมตรวจจับ Latency อัตโนมัติทุก 30 วินาที
9. **เปลี่ยนหน้าแรกเป็น Graphs & Analytics Dashboard (`/`):**
   - **Donut Graph (SVG):** สัดส่วนระบบลูก SSO vs Non-SSO และเปอร์เซ็นต์ Adoption
   - **Horizontal Bar Graph:** จำนวนและสัดส่วนบัญชีในแต่ละระบบลูก (Accounts per Spoke)
   - **Security Architecture Matrix:** ข้อมูล Gateway 3100, OIDC PKCE และ Audit Trail
   - ถอด Recent Activity Feed ด้านล่างออกเพื่อความสะอาดตาตามคำสั่ง
- **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend TypeScript `tsc --noEmit` ผ่าน 0 errors (100%)

---

## Sprint 2: อัปเดตก่อนหน้า (10 ต.ค. 2026): แก้ไขปัญหา QOL Account ขึ้น AD Disable, Wimonpan.P/Ronnakorn.P ถูก Auto-Disable และถอด Rogue Autonomous Loop ออกถาวร
### ปัญหาที่พบและสาเหตุรากเหง้า (Root Cause Analysis):
1. **บัญชีบน QOL (เช่น `Patcharakorn.T`, `Thidarat.S`, `Patsara.P`, `Worakit.K`, `Natthaset.S`, `Sompon.P`, `Punyanut.T`, `Supitchaya.P`) ที่เป็นบัญชีใน AD แต่แสดงสถานะ AD เป็น Inactive และติดป้าย "บัญชีผี" (Ghost Account):**
   - **สาเหตุ 1 (Sync Stale Absence Bug เดิม):** บัญชีเหล่านี้เคยถูกโค้ดซิงก์รอบ 04:00 น. เดิมตั้ง `is_active_in_ad = False` ค้างในฐานข้อมูล เมื่อ AD Sync ส่งข้อมูลมาไม่ครบ
   - **สาเหตุ 2 (Auto-Heal บังคับ Email):** ใน `initial_data.py` ฟังก์ชัน Auto-Heal เดิมมีเงื่อนไข `(has_corp_dept and has_corp_email)` ซึ่งบังคับว่าต้องมี email `@windowasia.com` แต่ผู้ใช้จาก QOL ที่ซิงก์เข้ามานั้นมี email เป็น `None` (แสดงผล `N/A`) ทำให้ระบบ Auto-Heal ข้ามพนักงานกลุ่ม Sale/Sale Admin ไปทั้งหมด
2. **บัญชี `Wimonpan.P` และ `Ronnakorn.P` อยู่ดีๆ CIAM สั่ง Disable ทั้ง AD และ MTPulse ไปเอง:**
   - **สาเหตุ (Rogue Auto-Disable Feedback Loop ใน `agent.py`):** ใน `agent.py` (Mode C Reverse Heartbeat) มีบล็อกโค้ดที่ตรวจสอบว่า หาก `ident and not ident.is_active_in_ad` ให้ CIAM **สร้างคำสั่ง `DISABLE_USER` ส่งกลับไปให้ MTPulse อัตโนมัติทันที** โดยที่ไม่มี Admin สั่งการใดๆ! เมื่อ MTPulse ได้รับคำสั่งจึงสั่งระงับสิทธิ์ในเครื่องตนเอง แล้วรายงานกลับมาเป็น Inactive เกิดลูกโซ่ทำลายล้างอัตโนมัติ

### การแก้ไขและปรับปรุงถาวร:
1. **ถอด Rogue Auto-Disable Loop ใน `agent.py` ออก 100%:**
   - การส่งคำสั่ง `DISABLE_USER` ไปยังระบบลูกจะเกิดขึ้นได้ **เฉพาะเมื่อ Admin สั่ง 1-Click Offboard หรือสั่งระงับสิทธิ์เฉพาะระบบผ่านหน้าจอเท่านั้น** (ผ่านคิว `spoke_pending_commands`) ยกเลิกการแอบสร้างคำสั่ง Disable อัตโนมัติใน Heartbeat
   - เมื่อ Agent ส่งบัญชีใหม่เข้ามา ให้ตรวจจับความเป็น Corporate Identity จากทั้ง Email, Format พนักงาน (`Firstname.L`) และแผนกองค์กร โดยตั้ง `is_active_in_ad = True` อัตโนมัติ
2. **ปรับปรุง Auto-Heal ใน `initial_data.py` ครอบคลุม 100%:**
   - คลายเงื่อนไข Auto-Heal: หากมีแผนกองค์กร (Sale, Sale Admin, IT, PU, ฯลฯ) หรือ Username format `Firstname.L` หรือมีบัญชีในระบบงานลูก (QOL, IRM, M365, SAP B1) ระบบจะกู้คืนเป็น `is_active_in_ad = True` ทันทีโดยไม่ต้องมี Email
   - เติม Email อัตโนมัติ `username@windowasia.com` ให้กับตัวตนที่ Email ว่าง เพื่อตัดปัญหา `N/A`
   - เพิ่มการแมป AD ให้กับ `Wimonpan.P` และ `Ronnakorn.P` พร้อมส่งคำสั่ง `ENABLE_USER` ไปยัง MTPulse เพื่อปลดล็อกคืนสิทธิ์ทันที
3. **ปรับปรุง `applications.py`, `scheduler.py`, และ `reconciliation.py`:**
   - ตัวกรอง Discrepancy (บัญชีผี) ตรวจสอบเฉพาะบัญชี AD องค์กรจริง และไม่สร้าง Discrepancy มั่วซั่วกับบัญชีที่ไม่มี Email
   - เมื่อ QOL หรือ Spoke ซิงก์รายชื่อเข้ามา จะสร้าง MasterIdentity เริ่มต้นด้วย `is_active_in_ad = True` เสมอ
4. **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend tsc 0 errors (100%)

---

## Sprint 1: อัปเดตก่อนหน้า (9 ต.ค. 2026): แก้ไขปัญหา AD Inactive, Ghost Account False Positives และ Pinyada.S
### ปัญหาที่พบและสาเหตุ:
1. **บัญชี `Patcha.S`, `Apichai.P`, `Praewwalee.K`, `pinyada.r`, `Ronnakorn.P`, `Wimonpan.P` ขึ้น AD Inactive / บัญชีผี (Ghost Account):**
   - สาเหตุ 1: ใน `agent.py` เมื่อ MTPulse ยิง heartbeat ส่งรายชื่อผู้ใช้ โค้ดสร้าง MasterIdentity โดยตั้งค่า `is_active_in_ad = False` ส่งผลให้กลายเป็น Inactive ใน AD ทันที
   - สาเหตุ 2: ใน `initial_data.py` auto-heal ข้ามผู้ใช้ที่แผนกไม่ได้อยู่ในกลุ่มเดิม หรือสะกดผิด เช่น `pinyada.r` มีแผนกเป็น `M365 User`
   - สาเหตุ 3: เมื่อ `is_active_in_ad == False` แต่ใน Spoke (IRM, MTPulse) มีสถานะ Active ระบบจึงตัดสินว่าเป็นบัญชีผี (Discrepancy)
2. **กรณี `Pinyada.S` สับสนกับ `Pinyada.R` และกลับมา On เสมอ:**
   - ใน IRM มี 2 บัญชี: `pinyada.r` (AD, Active) และ `Pinyada.S` (Local Pass, Inactive)
   - แต่ใน `initial_data.py` มีการ hardcode seed ข้อมูลว่า `Pinyada.S` คือ `Pinyada Rungrattanaporn` และตั้ง `is_active_in_ad = True` ทับข้อมูลทุกครั้งที่ start
   - ใน `directory.py` ตัวกรอง `status="active"` ตรวจเพียง overall active และตัวกรอง `app_code="irm"` ไม่ได้ตรวจว่าใน IRM เป็น Active หรือไม่ ทำให้ `Pinyada.S` ยังคงแสดงผลในตัวกรอง Active

### การแก้ไขและปรับปรุง:
- **`initial_data.py`:** 
  - ลบการ hardcode AD Active ของ `Pinyada.S` และตั้งให้ `Pinyada.S` เป็น Local Spoke Account โดยลบ AD mapping ออก
  - ใส่บัญชี AD ที่ถูกต้อง: `pinyada.r` (Pinyada Rungrattanaporn), `Praewwalee.K`, `Ronnakorn.P`, `Wimonpan.P` ใน `real_identities`
  - ปรับ auto-heal ให้ครอบคลุมทุกแผนกองค์กรรวมถึง M365 และ format พนักงานบริษัท (`Firstname.L`)
- **`agent.py`:** ตรวจสอบอีเมลองค์กร `@windowasia.com` หากเป็นพนักงานองค์กรจะตั้ง `is_active_in_ad = True` ส่วน Local Account จะไม่ถูกดึงเข้า AD
- **`directory.py` & `reconciliation.py`:**
  - ปรับตัวกรองร่วมระหว่าง `app_code` และ `status`: หากเลือกระบบงานเฉพาะ เช่น `app_code="irm"` และ `status="active"` จะคัดกรองเฉพาะบัญชีที่ Active ภายในระบบ IRM เท่านั้น (ผู้ใช้ที่ Inactive ใน IRM อย่าง `Pinyada.S` จะไม่แสดงผล)
  - ปรับเงื่อนไข Ghost Account / Discrepancy: ตรวจจับเฉพาะบัญชีที่เป็น AD Corporate Account จริงๆ เท่านั้น บัญชี Local Spoke จะไม่ถูกตีเป็นบัญชีผี
- **Frontend SSO Portal (`portal/page.tsx`):**
  - นำข้อความ `(VPN พร้อม)` ออกจากปุ่มกดเข้าใช้งานระบบ เหลือเพียง `เข้าใช้งานระบบ ↗` เพื่อลดความซ้ำซ้อนกับ Badge สถานะ `🛡️ VPN พร้อม` ที่มีอยู่แล้วบริเวณมุมขวาบนของการ์ด
- **ผลการทดสอบ:** Backend Pytest ผ่าน 43/43 (100%), Frontend tsc 0 errors (100%)

---

## 1. ภาพรวมระบบ (System Overview)
**Central-IAM** คือระบบบริหารจัดการตัวตนผู้ใช้งานศูนย์กลาง (Centralized Identity and Access Management) และ Single Sign-On (SSO) Portal ขององค์กร Window Asia ทำหน้าที่เป็นศูนย์กลางในการ:
1. **Master Identity Directory:** จัดเก็บและซิงค์ฐานข้อมูลตัวตนพนักงานศูนย์กลางจาก Active Directory (DC)
2. **Spoke Enterprise Connectors:** เชื่อมต่อกับระบบย่อยในองค์กร ได้แก่:
   - **Active Directory (AD DC Gateway):** ผ่าน REST Agent Gateway Port 3100 (`http://172.18.0.1:3100`) และ LDAP Direct Fallback
   - **SAP Business One (ERP):** เชื่อมต่อผ่าน SAP B1 Service Layer REST API (`https://sapb1.waapps.net/b1s/v2`)
   - **IRM System:** ระบบจัดซื้อ/ทรัพยากรภายใน เชื่อมต่อผ่าน REST API M2M และ Single Sign-On (OIDC / PKCE)
   - **QMS System:** ระบบควบคุมคุณภาพ เชื่อมต่อผ่าน REST API M2M
   - **Microsoft 365 (Entra ID / Exchange):** เชื่อมต่อผ่าน Microsoft Graph API
3. **Enterprise SSO Portal (`/portal`):** ระบบ Launchpad สำหรับให้พนักงาน Login ด้วยรหัสผ่าน AD และเปิดใช้งานระบบ Spoke ต่างๆ ผ่าน OIDC/OAuth2
4. **Automated Deprovisioning & Offboarding:** ปิดการใช้งานบัญชีทุกระบบพร้อมกันทันทีเมื่อพนักงานลาออก
5. **Reconciliation & Audit Logging:** ตรวจจับบัญชีแปลกปลอม (Ghost accounts) และเก็บประวัติความปลอดภัย

---

## 2. โครงสร้างและการ Deploy (Deployment & Architecture)

### บริการ Central-IAM (`docker-compose.yml`)
| Service Name | บทบาท | Port ภายใน | Port ภายนอก | เทคโนโลยี | Volume Mounts |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **`postgres`** | PostgreSQL Database (v16 Alpine) | 5432 | 5438 | PostgreSQL | `ciam_pgdata:/var/lib/postgresql/data` |
| **`api`** | Backend Core API | 8001 | 8001 (Traefik) | FastAPI (Python 3.12), SQLAlchemy 2 | `./backend:/app`, `ciam_keys:/app/keys` |
| **`web`** | Frontend Web Dashboard & Portal | 3000 | 3000 (Traefik) | Next.js 14 (TypeScript, TailwindCSS) | - |

> ⚠️ **ข้อควรระวังสำคัญอย่างยิ่ง (Critical Deployment Rules):**  
> 1. ชื่อ Service ของ Frontend ใน `docker-compose.yml` คือ **`web`** (ห้ามใช้คำว่า `frontend` เด็ดขาด)
> 2. Backend Service **`api`** มีการ mount `./backend:/app` แล้วใน Commit `ba03928` ทำให้การแก้ไข Python Code ใน `./backend` บน VPS จะถูกโหลดทันทีเมื่อสั่ง `docker compose restart api` โดยไม่ต้องเสียเวลา rebuild ทั้ง container ทุกครั้ง

---

## 3. สรุปความคืบหน้าและการแก้ไขล่าสุด (Recent Progress & Key Commits)

### 1) การแก้ปัญหา SAP Business One Service Layer (Complete & Verified)
- ทำความสะอาด URL Service Layer ไม่ให้ติด `/Login` ซ้ำ (Commit `89da958`)
- เพิ่ม Pagination `@odata.nextLink` ดึงข้อมูลครบ 308 รายการ (Commit `fc1f084`)
- ปรับ Priority ดึงข้อมูลจาก `/b1s/v2/Users` ก่อน `/b1s/v2/EmployeesInfo` (Commit `b513510`)

---

### 2) ปัญหาตัวเลขนับบัญชี Active Directory (Complete & Verified)
- Stale mapping pruning ลบบัญชี service เก่า 54 บัญชี
- แก้ Duplicate case-sensitive rows ซ้ำ 30 แถวด้วย immediate `db.delete()` + `db.flush()` ป้องกัน SQLAlchemy UniqueViolation 500 (Commit `8fd9a5d`)

---

### 3) การปรับปรุงระบบ Login & Employee Portal v1.9.3 (Complete & Verified)
- แยก `/login` สำหรับพนักงาน (Clean/Modern Window Asia SSO ➔ เข้า `/portal`)
- แยก `/admin/login` สำหรับ Admin IT (Cyber Dark Theme, Honeypot, Lockout)
- กรองแอปตามสิทธิ์ `AppAccountMapping.is_active_in_app == True`

---

### 4) การปรับปรุง Audit Log แจกแจงระบบที่ล้มเหลว และการตรวจสอบ VPN IP บน Portal (Complete & Verified)
- **เจาะลึกระบบที่ล้มเหลวใน Sync All Apps (`SYNC_ALL_APPS`):**
  - ปรับ `scheduler.py` ให้ระบุชื่อและ Error ของระบบที่ล้มเหลวไว้ที่ข้อความสรุปทันที เช่น `"ซิงก์สำเร็จ 7 ระบบ, ล้มเหลว 1 ระบบ [พบปัญหา: Quality Management System (QMS): Connection refused / Offline]"`
  - บันทึก JSON รายละเอียดรายระบบ (Status, Accounts, Error reason) ลง `IamAuditLog.details` ครบถ้วน
  - ปรับ Frontend `/audit-logs` ใน Modal "เจาะลึก Audit Trail" ให้มีกล่องสีแดงเด่นชัด **"ระบบที่ซิงก์ล้มเหลว (FAILED SPOKES)"** พร้อมชื่อระบบ รหัสแอป และสาเหตุความผิดพลาด
- **ความโปร่งใสเรื่อง VPN Restriction บน Portal (`/portal`):**
  - เพิ่มฟิลด์ `detected_client_ip` ลงใน `PortalAppItem` (`oauth.py`, `schemas/oauth.py`)
  - อัปเดตหน้า `/portal` ให้ปุ่มที่ติดล็อก VPN แสดง IP จริงที่ Server ตรวจพบ เช่น `กรุณาเชื่อมต่อ VPN ก่อนเข้าใช้งาน (IP ตรวจพบ: 49.231.185.245)` ทำให้ผู้ใช้งานและแอดมินเข้าใจทันทีว่าทำไมถึงถูกล็อก

---

### 5) การแสดงรายชื่อบัญชีปัจจุบันสำหรับแอป Outbound Agent (Complete & Verified)
- **ปัญหาเดิม:** สำหรับแอปพลิเคชันประเภท Mode C / Outbound Agent (`SSO_ONLY`) เช่น MTPulse เดิมปุ่มกดมีข้อความว่า "ดูบัญชีสด" และเรียก API ไปยัง Connector ซึ่งไม่มี Inbound Port จึงคืนค่า 0 บัญชี แม้ว่าในฐานข้อมูล CIAM จะมีบัญชีที่บันทึกไว้จากการ Push ของ Agent แล้วก็ตาม
- **การแก้ไข:**
  - **ปรับปุ่มบนการ์ดระบบเชื่อมต่อ:** สำหรับแอปที่เป็น `SSO_ONLY` ปุ่มจะแสดงข้อความว่า **`ดูบัญชีปัจจุบัน`** (แทนคำว่า "ดูบัญชีสด") เพื่อสื่อความหมายที่ถูกต้องว่ากำลังดูข้อมูลบัญชีล่าสุดที่ได้รับจากการซิงก์
  - **Backend Inventory Endpoint (`/applications/{app_id}/inventory`):** ปรับให้ดึงข้อมูลจาก `AppAccountMapping` ร่วมกับ `MasterIdentity` มาแสดงรายชื่อผู้ใช้ที่แมปไว้ในระบบทันที พร้อมบอกเวลา `last_sync_at`
  - **Backend Manual Sync (`/applications/{app_id}/sync`):** สำหรับแอป `SSO_ONLY` ปรับให้ตรวจสอบและยืนยันจำนวนบัญชีปัจจุบันที่บันทึกไว้ แทนที่จะคืน 0 บัญชี
  - **Modal ปรับปรุงใหม่:** หัวข้อแสดงเป็น "รายชื่อผู้ใช้ปัจจุบันในระบบ {ชื่อระบบ}" พร้อม Subtitle ระบุเวลาที่ซิงก์ล่าสุด และแถบ Notice สีฟ้าแจ้งว่าข้อมูลนี้มาจาก Outbound Agent Push รอบล่าสุด

### 7) การมอบสิทธิ์ระบบลูกให้กับผู้ใช้เดิมในระบบ (Assign Spoke App to Existing Users) (Complete & Verified)
- **ปัญหา & ความต้องการ:** เมื่อมีผู้ใช้เดิมใน Active Directory หรือ Master Identity (เช่น `Ronnakorn.P`) แต่ยังไม่มีสิทธิ์ในระบบลูกใหม่ (เช่น MTPulse) เดิมไม่มีปุ่มให้ Admin มอบสิทธิ์ระบบลูกใหม่แก่ผู้ใช้ที่มีอยู่แล้วในระบบโดยตรง
- **การแก้ไข:**
  - **Backend Endpoint:** เพิ่ม `POST /api/v1/directory/users/{identity_id}/assign-app` (`directory.py`, `schemas/directory.py`) รับ `application_id`, `app_username`, `app_group_name` พร้อมสร้าง `AppAccountMapping` แบบเปิดใช้งานทันที และบันทึก `IamAuditLog(action_type="ASSIGN_SPOKE_ACCESS")`
  - **Frontend UI:** ในหน้าต่าง Modal "ดูสิทธิ์ & ตั้งค่า" ของ `/directory` เพิ่มปุ่ม **`[ + มอบสิทธิ์ระบบลูกใหม่ ]`** และฟอร์ม Inline ให้เลือกแอปพลิเคชันที่ยังไม่เคยมีสิทธิ์ (เช่น MTPulse) กำหนด Username และสิทธิ์ แล้วกดบันทึกได้ทันที โดยจะสะท้อนผลลัพธ์ทั้งใน Badge ของหน้า Directory และการแสดงการ์ดบน Employee Portal ของผู้ใช้ทันที

---

### 8) การกรองสถานะ (Active/Inactive/All), ค้นหาด่วน และเรียงตามตัวอักษรใน Modal ผู้ใช้สด (Complete & Verified)
- **ปัญหา & ความต้องการ:** ในหน้าจอ Modal "รายชื่อผู้ใช้สดในระบบ" (เช่น SAP Business One ซึ่งมี 266 บัญชี) เดิมไม่มีตัวกรองสถานะ และไม่มีการเรียงตามตัวอักษร ทำให้ค้นหาชื่อผู้ใช้ได้ยาก
- **การแก้ไข:**
  - เพิ่ม **Status Filter Pills:** ปุ่มตัวกรอง `ทั้งหมด ({allCount})`, `🟢 เปิดใช้งาน ({activeCount})`, `🔴 ปิดใช้งาน ({inactiveCount})`
  - เพิ่ม **Alphabetical Sorting Button:** ปุ่มสลับการเรียงลำดับตามตัวอักษร `[ เรียง A ➔ Z / เรียง Z ➔ A ]`
  - เพิ่ม **Quick Search Input:** ช่องค้นหาด่วนแบบ Real-time ให้พิมพ์ค้นหาชื่อ, username, แผนก หรืออีเมลได้ทันที
  - ขยายความกว้าง Modal เป็น `max-w-2xl` เพิ่มพื้นที่แสดงผลและข้อความสรุปจำนวนที่กรองได้

---

### 9) รองรับ Portal Launch URL แยกจาก Callback สำหรับการเปิดระบบแบบ RFC 9700 Seamless SSO Bounce (Complete & Verified)
- **ปัญหา & ข้อเสนอแนะจากทีม MTPulse:** เมื่อคลิกการ์ด MTPulse จากหน้า Central IAM Portal (`/portal`) เกิดข้อความเตือน "SSO session ไม่ถูกต้องหรือหมดอายุ กรุณาเริ่มใหม่" เนื่องจากโค้ดเดิมของ CIAM ส่ง Code ตรงเข้า `/auth/callback` โดยที่ MTPulse ยังไม่มี `SsoAttempt` และ Cookie `__Host-mtpulse_sso` ในเบราว์เซอร์
- **ทีม MTPulse ยืนยันสถาปัตยกรรม:** MTPulse มี Endpoint `/auth/start` พร้อมใช้งานแล้วบน Production (commit `0e852d7`) สำหรับเริ่ม SSO อัตโนมัติ (Seamless SSO Initiation Bounce ตาม RFC 9700) โดยต้องแยก URL สำหรับเปิดการ์ด (`Portal Launch URL: https://wa-mtpulse.wa.net/auth/start`) ออกจาก URL รับผลหลังยืนยันตัวตน (`Redirect URIs / Callback: https://wa-mtpulse.wa.net/auth/callback`)
- **การแก้ไขใน Central IAM:**
  - **Database & Model (`application.py`):** เพิ่มคอลัมน์ `portal_launch_url VARCHAR(500)` ในตาราง `connected_applications` พร้อม Safe Auto-Migration
  - **Data Seeding & Auto-Upgrade (`initial_data.py`):** บันทึกค่าเริ่มต้นสำหรับ MTPulse: `portal_launch_url = "https://wa-mtpulse.wa.net/auth/start"` และคง `redirect_uris = "https://wa-mtpulse.wa.net/auth/callback,..."`
  - **Backend API (`oauth.py`, `applications.py`):**
    - ใน `POST /oauth/portal/launch`: หากแอปมี `portal_launch_url` ให้ตอบกลับ URL ดังกล่าวทันที เพื่อให้เบราว์เซอร์เปิดเข้าสู่จุดเริ่มต้นสร้าง State/PKCE/Cookie ของระบบลูกอย่างถูกต้อง
    - ใน `GET /oauth/portal/apps`: เพิ่มฟิลด์ `portal_launch_url` ใน `PortalAppItem`
    - ใน `GET/PATCH /applications`: รองรับการอ่านและแก้ไข `portal_launch_url` ผ่าน API
  - **Frontend UI (`applications/page.tsx`):** เพิ่มช่องกรอก **`Portal Launch URL`** ใน Modal แก้ไขแอปพลิเคชัน (แท็บ SSO / OIDC) แยกจาก Whitelisted Redirect URIs พร้อมคำอธิบายการทำงาน RFC 9700
  - **การทดสอบ:** `pytest` ผ่าน 41/41 (100%), `tsc` 0 errors

---


### 7) แก้ไขสถานะ AD ในสิทธิ์ระบบลูก (Spokes), การจัดเรียงตัวอักษร A-Z, และระบบระงับสิทธิ์รายระบบ (Granular Access Control) (Complete & Verified)
- **1. แก้ไขสถานะ AD Badge ไม่ให้แสดงแดง/Disabled:**
  - **สาเหตุ:** ข้อมูล `AppAccountMapping` สำหรับ `app_code == 'ad'` ในฐานข้อมูลมีค่า `is_active_in_app` เป็น False หรือไม่ซิงก์ตรงกับสถานะจริงของตัวตนหลัก (`is_active_in_ad`), และผู้ใช้กลุ่ม Sale/Sale Admin ถูกระบุเป็น `is_ad_account = False` เนื่องจากคีย์เวิร์ดตรวจสอบแผนกไม่ครอบคลุม
  - **การแก้ไข:**
    - ปรับ `_build_app_summaries` ใน `directory.py`: เมื่อ `app_code == 'ad'` ให้ค่า `is_active_in_app` ซิงก์ตรงกับ `MasterIdentity.is_active_in_ad` เสมอ และ Auto-heal ข้อมูลในฐานข้อมูลให้ถูกต้อง
    - ปรับการระบุตัวตน AD (`is_ad`): ตรวจจับจาก `has_ad_mapping` และครอบคลุมแผนก `"Sale"`, `"Sale Admin"`, `"Purchasing"` ป้องกันการตกหล่นเป็น "ระบบลูกเท่านั้น" โดยไม่ตั้งใจ
    - ฝั่ง Frontend (`directory/page.tsx`): Badge ของ AD จะยึดตาม `isEffectiveActive` ที่อ้างอิง `user.is_active_in_ad` เสมอ
- **2. จัดเรียงสิทธิ์ระบบลูก (Spokes) ตามตัวอักษร (Alphabetical Order A-Z):**
  - ใน `directory.py` (`_build_app_summaries`) และหน้า Frontend (`directory/page.tsx` ทั้งในตารางและ Modal ดูสิทธิ์) ทำการ Sort รายชื่อแอปตาม `app_code` (เช่น `AD` ➔ `IRM` ➔ `M365` ➔ `QMS` ➔ `QOL` ➔ `SAP_B1`) ทำให้พนักงานทุกคนมีลำดับ Badge ที่เป็นระเบียบและสม่ำเสมอเหมือนกัน 100%
- **3. ระบบระงับสิทธิ์ / เปิดสิทธิ์เฉพาะระบบ (Granular Per-System Access Control):**
  - **Backend Endpoint ใหม่:** `PATCH /api/v1/directory/accounts/{mapping_id}/status`
    - รองรับการเปิด/ปิดสิทธิ์เฉพาะระบบของพนักงานรายบุคคล (เช่น ย้ายแผนกหรือหมดความจำเป็นในบางแอป แต่ยังไม่ได้ลาออก)
    - ส่งคำสั่ง Deprovision/Activate ไปยัง Spoke Connector (Mode A REST API เช่น IRM, Mode C Outbound Agent เช่น MTPulse, และ AD Proxy)
    - บันทึกประวัติใน `IamAuditLog` (Action: `DISABLE_SPOKE_ACCESS` / `ENABLE_SPOKE_ACCESS`)
  - **Frontend UI:** เพิ่มปุ่ม `[ ระงับสิทธิ์ระบบนี้ ]` และ `[ เปิดใช้งานระบบนี้ ]` ใน Modal "ดูสิทธิ์ & ตั้งค่า" พร้อมอัปเดตสถานะแบบ Real-time ทันที




---

### 4) ระบบมาตรฐาน Spoke SSO Break-Glass & Guard Step 0 (1 ต.ค. 2026 — Commit `6a145b3`)
- **ปัญหาเดิม:** เมื่อ Spoke (เช่น IRM) ปิดสวิตช์ SSO ภายในตนเอง (`ciam_sso_enabled = false` หรือเปิด Break-Glass) หน้า Login ตรงของ IRM ซ่อนปุ่ม SSO ถูกต้อง แต่ถ้าพนักงานกด Launch จาก Central-IAM Portal ตัว endpoint `/api/auth/sso/callback` ของ IRM ยังคงยอมรับโค้ดและพา Login ผ่าน SSO ได้เนื่องจากไม่มีการตรวจเช็คสถานะ SSO ใน Callback
- **การแก้ไข:**
  - **IRM Backend (`sso.py`):** เพิ่ม **Step 0 Check** ใน `handle_sso_callback` ตรวจสอบ `ciam_sso_enabled` และ `ciam_break_glass_active` หากปิดอยู่ จะปฏิเสธคำขอด้วย `HTTP 503 Service Unavailable` และบันทึก `transaction_logs` หมวด `ciam_sso`
  - **Standard SDK & Reference Router (`spoke_sso_router.py`):** เพิ่ม Step 0 Check ใน reference template ของ CIAM
  - **Standard Specifications:** บันทึก Step 0 เข้าไปใน `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` และ `SPOKE_SSO_INTEGRATION_GUIDE.md` ให้ทุกระบบลูกถือปฏิบัติเหมือนกัน 100%

---

### 5) การตรวจจับสถานะ SSO ของ Spoke และระบบป้องกัน Offline ใน Portal (Commit `6a145b3`)
- **Spoke SSO Probing:** ปรับ `RestApiConnector.health_check()` ให้ probe ไปที่ `GET /api/auth/sso/config` ของ Spoke ด้วย เพื่อดึงสถานะ `sso_enabled` และ `break_glass_active` มาบันทึกลงในคอลัมน์ `spoke_sso_status` ของ `connected_applications`
- **Applications Page Badge (`/applications`):**
  - แสดง `✕ Disabled (ปิด SSO)` หาก CIAM ปิด SSO
  - แสดง `⚠️ Spoke ปิด SSO (Break-Glass)` หาก Spoke ปิด SSO หรือเข้าโหมดฉุกเฉิน
  - แสดง `✓ SSO Active` หากเปิดใช้งานปกติทั้งสองฝั่ง
- **Employee Portal Safety Guards (`/portal`):**
  - หากระบบปลายทางออฟไลน์ (เช่น QMS ที่ยังไม่เปิด Server): การ์ดแสดงป้าย `🔴 ออฟไลน์` และปุ่มถูก Disable: `ระบบปิดปรับปรุงชั่วคราว (Offline)`
  - หากระบบปิดรับ SSO: การ์ดแสดงป้าย `🔒 Break-Glass` และปุ่มถูก Disable: `ระบบปิดรับ SSO ชั่วคราว`
  - Backend Guard ใน `/api/v1/oauth/portal/launch` บล็อกการยิง API ด้วย HTTP 503 พร้อมข้อความภาษาไทยแจ้งเตือนที่ชัดเจน

---

### 6) แก้บั๊กการบันทึกข้อมูลใน IRM (Supplier Master & Item Master — Commits `704b646`, `754323e`)
- **ปัญหาเดิม:** 
  1. เมื่อแก้ไข Email ของ Supplier หรือข้อมูล Item Master แล้วกดบันทึก หน้าจอไม่ Refresh ค่าใหม่ทันที ต้องกด Hard Reload จึงจะเห็นผลลัพธ์
  2. เมื่อต้องการลบ Email ให้เป็นค่าว่าง (Blank) แต่ระบบยังคงจำและเซฟค่า Email เดิมไว้
- **Root Cause & การแก้ไข:**
  1. **Backend (`suppliers.py`):** โค้ดเดิมใช้ `if data.email is not None:` เมื่อผู้ใช้ส่ง `email: null` เข้ามา Python ข้ามการอัปเดตไปเลย แก้ไขโดยใช้ `data.model_dump(exclude_unset=True)` ตรวจจับฟิลด์ที่ส่งมาจริง หากเป็นค่าว่างจะบันทึกเป็น `NULL` ลงในฐานข้อมูลทันที (รวมถึงเบอร์โทรและชื่อผู้ติดต่อ)
  2. **Frontend (`suppliers/page.tsx` & `items/page.tsx`):**
     - เพิ่ม **Instant Optimistic State Update** นำผลลัพธ์ `res.data` จากเซิร์ฟเวอร์ไปอัปเดตลง State `suppliers` และ `items` ทันทีหลังกดบันทึก
     - เพิ่ม Anti-Cache Parameters `{ params: { _t: Date.now() }, headers: { 'Cache-Control': 'no-cache' } }` ใน `fetchSuppliers()` และ `fetchItems()` ป้องกัน Browser HTTP Cache 100%

---

### 7) ระบบ Zero-Trust Network Policy & VPN Restriction สำหรับ On-Premise Spoke Applications (1 ต.ค. 2026)
- **โจทย์และความท้าทาย:**
  - แอปพลิเคชัน On-Premise (เช่น SAP B1 Client, WMS ในโรงงาน, Internal Local Web Apps) ติดตั้งอยู่ภายใน Local Network ของ Window Asia และไม่มี Inbound Public Tunnel ให้คนภายนอกเข้าถึงโดยตรง
  - พนักงานที่อยู่นอกออฟฟิศและไม่ได้ต่อ OpenVPN หากกดเปิดใช้งานผ่าน Employee Portal (`/portal`) จะเจอ Browser Timeout หรือ Connection Refused ทำให้เกิดความสับสนและร้องเรียนปัญหาไปยังทีม IT
- **การออกแบบสถาปัตยกรรม (Hybrid Approach):**
  - **Dynamic Client IP Inspection:** เซิร์ฟเวอร์ CIAM บน Cloud จะตรวจสอบ Egress Public IP ของพนักงานขณะร้องขอหน้า Portal (`/oauth/portal/apps`) และจังหวะกดเปิดแอป (`/oauth/portal/launch`)
  - **Corporate VPN Networks:** ค่ากลางของบริษัทที่รองรับการเข้าถึง On-Prem ประกอบด้วย:
    - OpenVPN WAN Egress IP ของสำนักงานใหญ่ Window Asia: `49.231.185.245/32`, `58.8.190.63/32`
    - Subnet ภายใน: `10.8.0.0/24` (OpenVPN Client Subnet), `192.168.0.0/16` (Office LAN Subnet), `172.18.0.0/16` (Docker Network), `127.0.0.1/32`
  - **Per-Application Granular Control:**
    1. `network_policy`: เลือกระหว่าง `ANYWHERE` (เข้าได้จากทุกที่ สำหรับ Cloud / SaaS) กับ `VPN_ONLY` (จำกัดเฉพาะต่อ VPN / ในออฟฟิศ)
    2. `vpn_restriction_mode`: (เมื่อเป็น `VPN_ONLY`) เลือกระหว่าง:
       - `HIDE`: ซ่อนการ์ดแอปพลิเคชันออกจาก Employee Portal ทันทีหากไม่ได้ต่อ VPN
       - `LOCK_WITH_BANNER`: แสดงการ์ดใน Portal พร้อมไอคอน `🔒 ต้องต่อ VPN` และ Disable ปุ่มเปิดระบบเป็น `กรุณาเชื่อมต่อ VPN ก่อนเข้าใช้งาน`
    3. `allowed_network_cidrs`: สามารถระบุวง IP/CIDRs เฉพาะของระบบนั้นๆ เพิ่มเติมได้ (หากเว้นว่างจะใช้วง VPN กลางของบริษัทโดยอัตโนมัติ)
  - **Strict Backend Guard:** เอนด์พอยต์ `/api/v1/oauth/portal/launch` ตรวจสอบ IP แบบเข้มงวด หากอยู่นอกเครือข่ายจะส่งกลับ `HTTP 403 Forbidden` พร้อมข้อความแจ้งเตือนทันที ป้องกันการแอบขอ Authorization Code จากภายนอก
  - **Database Migration:** เพิ่มคอลัมน์ `network_policy`, `vpn_restriction_mode`, `allowed_network_cidrs` ในตาราง `connected_applications` แบบ Non-destructive พร้อม Auto-Migration ใน `initial_data.py`

---

### 8) ระบบ On-Premise SSO Client Mode (`SSO_ONLY` Connector) (2 ต.ค. 2026)
- **โจทย์และความท้าทาย:**
  - แอป On-Premise (เช่น MTPulse, WMS ภายใน) อยู่ในวงแลนออฟฟิศ ไม่มี Inbound Public Tunnel จากภายนอก
  - เมื่อลงทะเบียนเป็น `REST_API` (Two-Way) ระบบ CIAM Cloud ยิง Ping Inbound เข้าหา URL ภายในไม่ได้ ทำให้ขึ้น `🔴 ออฟไลน์` และ `⚠️ Spoke ปิด SSO (Break-Glass)` ส่งผลให้ปุ่มบน Employee Portal ถูกล็อกเป็น `ระบบปิดปรับปรุงชั่วคราว (Offline)`
- **การแก้ไข:**
  - เพิ่ม Connector ตัวใหม่ `SsoOnlyConnector` (`backend/app/connectors/sso_only.py`)
  - รองรับประเภท `connector_type = "SSO_ONLY"` ใน `factory.py`, `applications.py`, และ `oauth.py`
  - เมื่อเปิดเป็น `SSO_ONLY`:
    - สถานะจะกลายเป็น `🟢 ออนไลน์ (Client Mode)` และ `✓ SSO Active (Client Mode)` อัตโนมัติ
    - Backend ข้ามการบล็อก Launch สำหรับ SSO Client Mode
    - Employee Portal ปลดล็อกปุ่มเป็น `เข้าใช้งานระบบ ↗` ให้พนักงานล็อกอินผ่านเบราว์เซอร์ได้ทันที
    - เพิ่มตัวเลือก `SSO_ONLY` ใน Dropdown ของทั้งหน้าเพิ่มและแก้ไขระบบบน Admin Console

---

### 9) ระบบ Outbound Agent & Reverse Heartbeat สองทางสำหรับ On-Premise Spokes (Mode C) (2 ต.ค. 2026)
- **โจทย์และความต้องการ:**
  - ระบบ On-Premise (เช่น MTPulse, WMS, SAP B1 Local) อยู่ในวง LAN โรงงาน ไม่สามารถเปิด Inbound Port หรือ Public Domain จากอินเทอร์เน็ตได้
  - แต่ต้องการฟังก์ชันสองทาง: ให้ Spoke มี Schedule หรือ Daemon ส่งข้อมูลบัญชีขึ้นมาหา CIAM (Directory Inventory Sync) และคอยเช็คคำสั่งตัดสิทธิ์/คืนสิทธิ์ (`DISABLE_USER`, `ENABLE_USER`) จาก CIAM ไปจัดการบน DB ของตนเอง
  - หากระบบ On-Premise ขาดการติดต่อนานเกิน 5 นาที ให้ CIAM สลับสถานะเป็น Offline (Dead Man's Switch)
- **สิ่งที่พัฒนาและทดสอบแล้ว:**
  1. **Model & Database Table (`backend/app/models/application.py`):**
     - เพิ่มตาราง `spoke_pending_commands` สำหรับเก็บคิวคำสั่ง (`command_id`, `app_code`, `action`, `username`, `reason`, `status`, `issued_by`, `created_at`, `executed_at`, `result_message`)
     - ปรับ `backend/app/initial_data.py` ให้ Auto-migrate สร้างตารางและ Index อัตโนมัติเมื่อ Start
  2. **Reverse Heartbeat & Pull API (`backend/app/api/v1/agent.py`):**
     - Endpoint: `POST /api/v1/agent/heartbeat`
     - ตรวจสอบ `X-Spoke-Client-ID` และ `X-Spoke-API-Key`
     - อัปเดต `health_status="ONLINE"`, `spoke_sso_status="ACTIVE"`, `latency_ms=1`, และ `last_health_check_at=now()`
     - รับผลลัพธ์คำสั่งรอบก่อนหน้า (`command_results`) เพื่อ Mark `COMPLETED` / `FAILED` พร้อมบันทึก `IamAuditLog`
     - รองรับ `sync_type="FULL_SYNC"` อัปเดต `MasterIdentity` และ `AppAccountMapping` พร้อมนับ `total_linked_accounts`
     - คืนคำสั่งที่ค้างอยู่ (`commands_dispatched`) สูงสุด 10 คำสั่ง และ Mark เป็น `SENT`
  3. **Connector Integration (`backend/app/connectors/sso_only.py`):**
     - อัปเกรด `set_account_status()` ให้สร้าง `SpokePendingCommand` เข้าคิวเมื่อ Admin สั่งเปิด/ปิดผู้ใช้
  4. **Developer Specification & Production Guides:**
     - อัปเดต [SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md) เป็น v2.4.0
     - เพิ่มหมวด D: Reverse Heartbeat & Outbound Sync Channel
     - แนบสคริปต์ [ciam_agent.py](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md) พร้อมวิธีติดตั้ง Linux Systemd Service, Linux Crontab, และ Windows Task Scheduler
     - อัปเดต Modal คู่มือสำหรับ Dev บนหน้า [applications/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/applications/page.tsx)
  5. **การทดสอบ:**
     - เพิ่ม Test Cases `test_sso_only_connector_lifecycle` และ `test_agent_heartbeat_and_command_queue`
     - Pytest: **39 passed** ใน `test_api_flow.py` (0 failed)
     - TypeScript: **0 errors** (`npx tsc --noEmit`)

---

### 10) ปรับปรุง UX การเปิดระบบและลดการเปิดแท็บ Chrome ซ้ำซ้อน (3 ต.ค. 2026 — Commit `f55fa65` และ `9439921`)
- **ปัญหาเดิม:** เมื่อพนักงานกดเปิดระบบงานจาก Central-IAM Employee Portal (`/portal`) ระบบเดิมใช้ `window.open(..., "_blank")` ทำให้เกิดการเปิดแท็บ Chrome ใหม่สะสมทุกครั้ง หากพนักงานเปิดหลายครั้งหรือสลับไปมาระหว่างระบบ แท็บจะค้างหลายสิบแท็บ กิน RAM เครื่องและทำให้เครื่องช้าลง
- **การแก้ไข:**
  1. **Central-IAM Portal ([portal/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/portal/page.tsx)):**
     - ปรับฟังก์ชัน `handleLaunch` ให้เปลี่ยนหน้าโดยตรงในแท็บเดิมด้วย `window.location.href = res.launch_url`
     - คงสถานะปุ่มกดให้หมุนแสดง `กำลังนำทางเข้าสู่ระบบ...` อย่างราบรื่นขณะที่เบราว์เซอร์กำลังโหลดเข้าสู่ Spoke
     - เบราว์เซอร์จะไม่สร้างแท็บ Chrome ใหม่ ประหยัดทรัพยากรเครื่องของผู้ใช้งาน 100%
  2. **IRM Header Switcher ([Header.tsx](file:///d:/Python/IRM/frontend/src/components/layout/Header.tsx)):**
     - เพิ่มปุ่ม **`[🏢 สลับระบบ (Portal)]`** บนแถบ Header สำหรับผู้ใช้งานที่ล็อกอินผ่าน SSO
     - พนักงานสามารถคลิกกลับมายังหน้า Central-IAM Portal ในแท็บเดิมได้ทันทีตลอดเวลาโดยไม่ต้องพิมพ์ URL ใหม่ และไม่ต้องกดออกจากระบบ
     - หากกด "ออกจากระบบ" (Logout) ระบบเดิมจะ Redirect กลับมาหน้า Portal ให้โดยอัตโนมัติอยู่แล้ว

---

### 11) แก้ไข One-Click Offboarding ให้สร้างคำสั่ง Outbound Agent (Mode C) และระบุ Label ให้ชัดเจน (3 ต.ค. 2026)
- **ปัญหาเดิมที่พบจาก Codex (MTPulse):**
  1. เมื่อทำการ 1-Click Offboard บัญชีพนักงาน ปรากฏว่าบัญชีใน MTPulse ไม่ถูกตัดสิทธิ์ เนื่องจากใน `SsoOnlyConnector.deprovision()` ส่งคืนเฉพาะ static message แจ้งยกเลิก SSO โดยไม่ได้สร้างคิวคำสั่ง `DISABLE_USER` ลงในตาราง `spoke_pending_commands`
  2. ตัวเลือก Dropdown ประเภทการเชื่อมต่อบน Admin UI ใช้ชื่อ `SSO_ONLY (โหมดลูกข่าย On-Premise)` ทำให้สับสนว่ารองรับ Outbound Agent (Mode C) หรือไม่
- **การแก้ไข:**
  1. **Connector Layer ([sso_only.py](file:///d:/Python/Central-IAM/backend/app/connectors/sso_only.py)):**
     - ปรับปรุงเมธอด `deprovision()` ให้เรียก `set_account_status(username, is_active=False, reason)` เหมือนกับ Connectors อื่นๆ
     - คำสั่ง `DISABLE_USER` จะถูกสร้างลงใน `spoke_pending_commands` ด้วยสถานะ `PENDING` ทันทีเมื่อ Admin กด Offboard
     - เมื่อ Spoke Agent (เช่น MTPulse) ส่ง Heartbeat รอบถัดไป (`POST /api/v1/agent/heartbeat`) ระบบจะดึงคำสั่งที่รออยู่ส่งกลับไปในก้อน `pending_commands` ให้ Agent นำไปรันตัดสิทธิ์บนฐานข้อมูล On-Premise ทันที
  2. **Admin UI ([applications/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/applications/page.tsx)):**
     - ปรับข้อความตัวเลือก Dropdown ทั้งหน้าสร้างและแก้ไขระบบเป็น `SSO_ONLY (โหมดลูกข่าย On-Premise / Outbound Agent Mode C)` เพื่อความเข้าใจที่ชัดเจน
- **เงื่อนไขสำคัญที่ต้องมีเพื่อให้ Offboard ส่งคำสั่งไปยัง Spoke:**
  - บัญชีพนักงานรายนั้นจะต้องมี `AppAccountMapping` ผูกกับแอปพลิเคชันนั้นใน CIAM (สร้างผ่าน `sync_type: "FULL_SYNC"` ของ Agent หรือพนักงานเคย SSO เข้าใช้งานครั้งแรก)

### 12) มาตรฐานหน้าจอล็อกอิน Spoke แบบ Responsive: Mobile-Familiar 100% & Desktop-Flexible Compact SSO (7 ต.ค. 2026)
- **โจทย์และความต้องการ:**
  - พนักงานที่เข้าใช้งานระบบลูก (เช่น IRM, WMS) ผ่าน Mobile (หน้างาน คลังสินค้า ผลิต) มักใช้แค่แอปนั้นแอปเดียว หน้าจอเดิมที่ซ่อนฟอร์มแล้วแสดงเฉพาะปุ่ม SSO ขนาดยักษ์ทำให้ผู้ใช้สับสนและรู้สึกว่าระบบเปลี่ยนไป
  - บน Mobile ต้องการให้หน้าตา Login **แทบจะเหมือนเดิม 100%** (ฟอร์ม Username, Password, Remember Me, และปุ่ม Sign In สีเด่นชัดเป็นหลัก) โดยมีปุ่ม SSO เป็นตัวเลือกขนาดย่อมอยู่ด้านล่างสุด
  - บน Desktop พนักงานทำงานหลายระบบ ต้องการเปิดโอกาสให้เลือกเข้าใช้งานตามความต้องการ (Dual Freedom of Choice) จึงให้**ปุ่ม SSO มีขนาดเล็กลง (Compact)** จัดวางควบคู่ไปกับฟอร์มมาตรฐาน
- **การดำเนินการ:**
  1. **เอกสารสเปกกลาง ([SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md)):**
     - ปรับปรุงข้อ 5.2 เป็น *"มาตรฐานหน้าจอล็อกอินแบบ Responsive: คุ้นเคยเดิมบน Mobile 100% & เลือกได้ยืดหยุ่นบน Desktop"*
     - เพิ่มตารางเปรียบเทียบ UX ระหว่าง Mobile vs Desktop และมอบโค้ดตัวอย่าง JSX + Tailwind CSS (`hidden md:block` และ `block md:hidden`)
  2. **คู่มือ SSO สรุป ([SPOKE_SSO_INTEGRATION_GUIDE.md](file:///d:/Python/Central-IAM/SPOKE_SSO_INTEGRATION_GUIDE.md)):**
     - อัปเดตข้อ 4.2 ฝั่ง Frontend ให้ตรงกับ Responsive Design Standard ใหม่
  3. **Admin Console ([applications/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/applications/page.tsx)):**
     - อัปเดตคำอธิบายใน Modal คู่มือสำหรับ Dev (Dev Spec Modal) ให้เป็น Responsive Login Standard
  4. **ระบบนำร่อง IRM ([page.tsx](file:///d:/Python/IRM/frontend/src/app/login/page.tsx)):**
     - ปรับปรุงหน้าจอ Login ของ IRM ให้ตรงตามสเปกใหม่ 100%: ฟอร์มแสดงผลเด่นชัดเสมอ บน Desktop มีปุ่ม SSO กะทัดรัดด้านบน และบน Mobile มีปุ่ม SSO ขนาดเล็กด้านล่างต่อจากฟอร์ม
     - ผ่านการตรวจสอบ TypeScript `0 TS errors` ทั้งฝั่ง CIAM และ IRM

---

## 4. สถานะ Git ล่าสุด (Current Git State)

### Repository Central-IAM (`D:\Python\Central-IAM`)
- **Branch:** `main`
- **Head Commit:** [`85b2743`](https://github.com/nchaiwat/CIAM/commit/85b2743) - `fix(connectors): route sso_only deprovision to queue DISABLE_USER command for Mode C agent`
- **Prior Commit:** `8e69876` - `feat(applications): clarify SSO_ONLY label as Outbound Agent Mode C in create and edit modal dropdowns`
- **Features Completed:**
  - Route `SsoOnlyConnector.deprovision()` to `set_account_status(is_active=False)` เพื่อสร้างคำสั่ง `DISABLE_USER` ลงใน `spoke_pending_commands` สำหรับ Mode C Outbound Agent
  - Dropdown Label ชัดเจน: `SSO_ONLY (โหมดลูกข่าย On-Premise / Outbound Agent Mode C)`
  - Same-Tab Portal Launch UX (`window.location.href`)
  - IRM Header Portal Switcher button `[🏢 สลับระบบ (Portal)]`
  - Zero-Trust VPN Access Guard & Allowed CIDRs
  - Reverse Heartbeat & Outbound Agent API `/api/v1/agent/heartbeat` (Mode C)
  - ตารางฐานข้อมูล `spoke_pending_commands` พร้อม Auto-migration
- **Working Tree:** สะอาด (Test Suites `39 passed`, `0 TS errors`)
- **Remote Sync:** Synced กับ `origin/main` 100%

### Repository IRM (`D:\Python\IRM`)
- **Branch:** `main`
- **Head Commit:** [`9439921`](https://github.com/nchaiwat/IRM/commit/9439921) - `feat(header): add return to Central IAM portal switcher button for SSO users`
- **Prior Commit:** `754323e` - `fix(suppliers): allow clearing email and contact fields to null/blank in update_supplier`
- **Working Tree:** สะอาด (TypeScript `0 TS errors`)
- **Remote Sync:** Synced กับ `origin/main` 100%

---

## 5. คำสั่งมาตรฐานสำหรับ Deploy บน VPS (Production Runbook)

> ⚠️ **กฎเหล็กการ Deploy (Critical Rules):**  
> 1. ชื่อ Service ของ Frontend ใน `docker-compose.yml` คือ **`web`** (ห้ามใช้คำว่า `frontend` เด็ดขาด) และ Backend คือ **`api`**  
> 2. **ต้องเขียนคำสั่งแยกทีละบรรทัด ห้ามเชื่อมด้วย `&&` ยาวเป็นพรืด**  
> 3. ต้องมี `git pull` นำหน้าเสมอ  
> 4. หากมีการแก้ไขระบบลูก (เช่น IRM): ต้องแสดงคำสั่ง Deploy ของระบบลูกคู่กันไปด้วยเสมอ  

### ฝั่ง Central-IAM (VPS: `/var/www/Ciam` - IP: `157.173.219.153`):
- กรณีแก้ **Frontend** (`web`):
  ```bash
  cd /var/www/Ciam
  git pull
  docker compose build web
  docker compose up -d web
  ```
- กรณีแก้ **Backend** (`api`):
  ```bash
  cd /var/www/Ciam
  git pull
  docker compose build api
  docker compose up -d api
  ```
- กรณีแก้ทั้ง **Backend และ Frontend**:
  ```bash
  cd /var/www/Ciam
  git pull
  docker compose build api web
  docker compose up -d api web
  ```

### ฝั่ง IRM (VPS: `/var/www/Irm` - Hostinger):
- กรณีแก้ **Frontend**:
  ```bash
  cd /var/www/Irm
  git pull
  docker compose build frontend
  docker compose up -d frontend
  ```

---

## 6. สรุปความพร้อมของระบบสำหรับ Developer นำไปใช้งาน

1. **ตัวเลือกระบบเชื่อมต่อ 3 รูปแบบ (Architectural Modes):**
   - **Mode A (Cloud Two-Way):** สำหรับระบบที่มี Public Domain (เช่น IRM, QMS) — CIAM ยิง Inbound Webhook ไปตรวจสถานะและบริหารจัดการบัญชี
   - **Mode B (On-Premise SSO-Only):** สำหรับระบบ On-Premise ในโรงงานที่ต้องการเพียง OIDC SSO — ไม่ต้องเปิด Inbound Port และไม่ต้องรัน Agent
   - **Mode C (On-Premise Outbound Agent):** สำหรับระบบ On-Premise ที่ต้องการ Sync บัญชีสองทางและ 1-Click Offboarding — ไม่ต้องเปิด Inbound Port แต่ใช้สคริปต์ `ciam_agent.py` ยิง Reverse Heartbeat ขาออก (Port 443) มาหา CIAM
2. **เอกสารคู่มือสำหรับทีม Dev:**
   - ดาวน์โหลดเอกสารฉบับเต็มได้จากปุ่ม `📥 สเปกเชื่อมต่อ (.md)` บนหน้า Admin Console (`/applications`)
   - หรือเปิดดูสรุปภาพรวมจากปุ่ม `📋 คู่มือสำหรับ Dev` บนหน้าจอได้ทันที

---

## 7. แผนงานและจุดที่จะกลับมาพัฒนาต่อ (Roadmap & Next Steps to Resume)

เมื่อกลับมาทำงานต่อ ให้ดำเนินงานตามลำดับดังนี้:

### ลำดับที่ 1: Deploy การแก้ไขล่าสุดขึ้น Production VPS (`157.173.219.153`)
- นำคำสั่ง Runbook ในข้อ 5 ไปรันบน VPS เพื่อให้โค้ด `sso_only.py` (Commit `85b2743`) ที่แก้ให้ 1-Click Offboard บันทึกคำสั่ง `DISABLE_USER` ลงตาราง `spoke_pending_commands` มีผลบน Production
```bash
cd /var/www/Ciam
git pull
docker compose build api web
docker compose up -d api web
```

### ลำดับที่ 2: ทดสอบ SSO เข้า MTPulse ร่วมกับทีมพัฒนา MTPulse (Codex)
- **กรณีที่ 1 (Spoke-Initiated SSO):** ให้ทดลองคลิกปุ่ม **`[ เข้าสู่ระบบด้วย CIAM ]`** บนหน้า Login ของ MTPulse (`https://wa-mtpulse.wa.net`) โดยตรง
  - หากผ่านเข้าหน้า Dashboard ได้ แสดงว่า Credentials (Client ID, Secret, Redirect URI) ถูกต้อง 100%
- **กรณีที่ 2 (Portal / IdP-Initiated SSO):** หากกดเปิดจากหน้า CIAM Portal แล้วยังขึ้น *"SSO session ไม่ถูกต้องหรือหมดอายุ"*
  - ให้แจ้งทีม Codex (MTPulse) ตรวจสอบไฟล์ `/auth/callback` ของ MTPulse โดยปรับให้รองรับกรณีที่ไม่มีค่า `sessionStorage` (เหมือนที่ทำใน IRM [page.tsx](file:///D:/Python/IRM/frontend/src/app/auth/callback/page.tsx))

### ลำดับที่ 3: ทดสอบ Outbound Agent & 1-Click Offboard ระหว่าง CIAM กับ MTPulse (Mode C)
1. **Directory Push:** ให้ MTPulse Agent ยิง Heartbeat แบบ `sync_type: "FULL_SYNC"` พร้อมข้อมูลบัญชี (`accounts`) มายัง `POST /api/v1/agent/heartbeat` เพื่อสร้าง `AppAccountMapping` บน CIAM
2. **1-Click Offboard:** แอดมินทดลองกดตัดสิทธิ์ผู้ใช้จากหน้า CIAM Offboarding Hub ➔ ตรวจสอบว่ามีแถวคำสั่ง `DISABLE_USER` สถานะ `PENDING` ในตาราง `spoke_pending_commands`
3. **Command Execution:** เมื่อ MTPulse Agent ยิง Heartbeat รอบถัดไป ➔ ตรวจสอบว่าได้รับคำสั่ง `DISABLE_USER` ใน Response ก้อน `pending_commands` และสั่งระงับสิทธิ์ใน DB ของ MTPulse สำเร็จ พร้อมส่งผลลัพธ์ `COMPLETED` กลับมา

### ลำดับที่ 6: อัปเดตความเสถียรของ UI หน้าระบบเชื่อมต่อ (Deterministic Card Sorting)
- **ปัญหาเดิม:** เมื่อกด Trigger ซิงค์ข้อมูล, Ping หรือแก้ไขระบบลูก การ์ดบนหน้าจอจะกระโดดสลับตำแหน่งไปมา เกิดจาก PostgreSQL อัปเดตตำแหน่ง Heap Tuple ของแถวในตาราง `connected_applications` โดยที่ API ไม่ได้ระบุ `order_by`
- **การแก้ไข:**
  1. **Backend:** ใส่ `.order_by(ConnectedApplication.id.asc())` ใน `list_applications` (`applications.py`) และ `get_portal_apps` (`oauth.py`)
  2. **Frontend:** เพิ่ม `sortedApps` ที่คงตำแหน่งตาม ID เริ่มต้นเสมอ พร้อมเพิ่ม Dropdown เมนูให้ผู้ใช้เลือกเรียงตาม:
     - ลำดับระบบ (ID คงที่ - ค่าเริ่มต้น)
     - ชื่อระบบ (ก-ฮ / A-Z)
     - รหัสระบบ (App Code)

### ลำดับที่ 7: ปรับปรุงเอกสารสเปกกลางมาตรฐาน (`SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`)
- **การปรับปรุง:**
  1. **Dual SSO Launch Modes:** ระบุมาตรฐานการรองรับทั้ง Spoke-Initiated (มี PKCE ใน sessionStorage) และ IdP-Initiated / Portal Launch (ไม่มี sessionStorage) ไว้อย่างชัดเจนในหมวด B.3
  2. **กฎเหล็ก Frontend `/auth/callback`:** ห้ามบล็อกผู้ใช้หรือขึ้น Error "SSO session ไม่ถูกต้อง" เมื่อเปิดผ่าน Portal โดยให้ fallback ส่ง `code_verifier: ""` ไปยัง Backend ทันที
  3. **กฎเหล็ก Backend `/api/auth/sso/callback`:** กำหนด `code_verifier` และ `state` เป็น Optional ไม่บังคับตรวจ Session Memory และแนบ `code_verifier` เฉพาะเมื่อมีค่า
  4. **แจกโค้ดมาตรฐานพร้อมใช้:** เพิ่ม Section 10.5 ตัวอย่างโค้ด Frontend Callback (Next.js 14 / React App Router) และปรับโค้ดตัวอย่าง Backend (FastAPI, Express/Node.js) ในภาคผนวกให้เป็นมาตรฐานเดียวกับที่ IRM ใช้งานจริง
  5. **Document Revision History & UI Changelog:**
     - เพิ่มหมวด **0. ประวัติการแก้ไขเอกสาร (Document Revision History)** ในไฟล์ markdown แสดงประวัติตั้งแต่ v1.0.0 จนถึง v2.5.0 พร้อมสรุปสิ่งที่เปลี่ยนแปลง
     - เพิ่มแท็บ **"📜 ประวัติการปรับปรุงสเปก (Revision Changelog)"** ใน Modal คู่มือสำหรับ Dev บนหน้าจอ `/applications` ให้ผู้ดูแลระบบและ Dev เปิดดู Log ความแตกต่างย้อนหลังผ่านหน้าเว็บได้ทันที

### ลำดับที่ 8: ยกระดับสเปกกลางสู่ Version 2.6.0 ตามข้อเสนอแนะเชิงสถาปัตยกรรมของทีม MTPulse
- **การปรับปรุงครบ 4 ประเด็น:**
  1. **RFC 9700 Seamless SSO Initiation Bounce (หมวด B.3):**
     - กำหนดให้ Portal Card เปิดไปที่ SSO Start Endpoint ของระบบลูก (เช่น `/auth/start`)
     - Spoke สร้าง PKCE & State ผูกกับเบราว์เซอร์ 100% -> Redirect ไปยัง CIAM `/oauth/authorize`
     - CIAM อาศัย Active Portal Session ทำ Seamless Auto-Approval (<400ms) แล้วส่งกลับ Callback
     - คงประสบการณ์ Seamless 1-Click Launch โดยไม่เสียมาตรฐานความปลอดภัย RFC 9700 §4.7
  2. **Architecture Equivalence Principles (หมวด 1.4):**
     - ระบุชัดเจนว่าระบบลูกไม่จำเป็นต้องแก้โค้ดให้เหมือนตัวอย่างทุกบรรทัด หากมีผลลัพธ์ความปลอดภัยเทียบเท่า
     - ยอมรับการเก็บ PKCE ฝั่ง Backend, การใช้ HttpOnly Session Cookie แทน JS Tokens, การอ่าน DB ต่อ Request, และการผูกตัวตนด้วย `sub` หรือ `preferred_username`
  3. **Mode C Outbound Sync Protocol & REQUEST_FULL_SYNC (หมวด D.2 & Backend):**
     - ระบบ Mode C ไม่ต้องเปิด Inbound Port และไม่ต้องเปิด Group C API
     - การสั่ง Sync สดจากหน้าจอ CIAM หรือรอบ 04:00 น. จะสร้างคำสั่ง `REQUEST_FULL_SYNC` เข้า Command Queue
     - Agent ตรวจพบคำสั่งและส่ง Full Directory Push ในรอบ Heartbeat ถัดไป
  4. **Asynchronous Deprovisioning & Local Admin Protection (หมวด D.3):**
     - กำหนด Lifecycle คำสั่งอย่างเป็นทางการ (`PENDING` ➔ `SENT` ➔ `COMPLETED` / `FAILED`)
     - รับรองสิทธิ์ของ Spoke ในการปฏิเสธคำสั่ง `DISABLE_USER` สำหรับ Emergency Local Admin หรือ Admin คนสุดท้าย โดยส่งผลลัพธ์ `FAILED` พร้อมเหตุผล

### ลำดับที่ 9: ปรับปรุงชื่อไฟล์ Spec ติด Version, แก้ถาวร AD Sync Inactive Bug & เพิ่ม UI Loading Feedback
- **การปรับปรุง 3 จุดสำคัญ:**
  1. **Spec Filename Versioning:** ปรับชื่อไฟล์ที่ดาวน์โหลดออกมาให้มีเวอร์ชันติดที่ชื่อไฟล์เสมอ: `CIAM_SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION_v2.6.0.md` ทั้งใน Backend (`applications.py`) และ Frontend พร้อมแสดง Loading State บนปุ่ม
  2. **ถอนการตัดสิทธิ์ Stale AD Identity อัตโนมัติ (AD Inactive Root Cause Fix):**
     - ลบโค้ด `stale_identities` deactivation ใน `scheduler.py` (รอบ 04:00 น.) และ `applications.py` เพื่อไม่ให้ปิดสิทธิ์พนักงาน AD เพียงเพราะไม่มีชื่อใน Sync Batch ชั่วคราว
     - ปรับให้รอบ Sync AD อัปเดต `identity.is_active_in_ad = is_active` อย่างถูกต้อง
     - เพิ่มระบบ Auto-Healing ใน `init_db()` (`initial_data.py`) ฟื้นฟูสถานะ Active ให้พนักงานที่ถูกตั้งเป็น Inactive ผิดพลาดโดยอัตโนมัติเมื่อสตาร์ทเซิร์ฟเวอร์
### ลำดับที่ 10: แก้ปัญหา Redirect URI ไม่ได้รับอนุญาตสำหรับ MTPulse (wa-mtpulse.wa.net)
- **ปัญหา:** เมื่อเปิด App Portal ไปยัง MTPulse หรือคลิก SSO จาก MTPulse เกิด Error: `Redirect URI 'https://wa-mtpulse.wa.net/auth/callback' is not authorized for client 'mtpulse-spoke-client'`
- **สาเหตุ:**
  1. `mtpulse` ยังไม่ได้ถูก seed อยู่ใน `apps_data` ใน `initial_data.py` ทำให้ไม่มีการกำหนด `redirect_uris` เริ่มต้นที่ครบถ้วน
  2. ใน `oidc_service.py` การตรวจ `validate_client_and_redirect_uri` เทียบเฉพาะ exact match กับสตริงในฐานข้อมูล โดยยังไม่ได้รวม standard callbacks (`/auth/callback`, `/api/auth/callback`) บน `base_url` และยังไม่ได้รองรับ same-origin matching
- **การแก้ไข:**
  1. **Backend ([oidc_service.py](file:///d:/Python/Central-IAM/backend/app/services/oidc_service.py)):**
     - ขยาย `allowed_uris` ให้ครอบคลุม `${base_url}/auth/callback`, `${base_url}/api/auth/callback`, `${base_url}/portal/callback` โดยอัตโนมัติ
     - เพิ่ม Same-Origin Matcher สำหรับ Path มาตรฐาน (`/auth/callback`, `/api/auth/callback`) บน Origin เดียวกันกับที่ลงทะเบียนไว้
  2. **Database Auto-Upgrade ([initial_data.py](file:///d:/Python/Central-IAM/backend/app/initial_data.py)):**
     - บรรจุ `mtpulse` เข้า `apps_data`
     - เพิ่มบล็อก Auto-Upgrade ใน `init_db()` ตรวจสอบแอป `mtpulse-spoke-client` และเพิ่ม `https://wa-mtpulse.wa.net/auth/callback,https://wa-mtpulse.wa.net/api/auth/callback,http://localhost:3000/portal/callback` ให้อัตโนมัติเมื่อสตาร์ท container
### ลำดับที่ 11: เพิ่มฟิลด์ Portal Launch URL รองรับ RFC 9700 Seamless SSO Bounce ไปยัง /auth/start
- **ปัญหา:** เมื่อคลิกการ์ด MTPulse จาก Central IAM Portal เดิมที CIAM ยิงตรงเข้า `/auth/callback?code=...` ทำให้ MTPulse ไม่มี `SsoAttempt` และ Cookie ที่ผูกกับเบราว์เซอร์ จึงขึ้น Error สีแดง *"SSO session ไม่ถูกต้องหรือหมดอายุ"*
- **การแก้ไข:**
  1. เพิ่มฟิลด์ `portal_launch_url` ใน `ConnectedApplication` (Model, Schemas, DB Auto-Migration, UI)
  2. กำหนดให้ `mtpulse` ใช้ `portal_launch_url = "https://wa-mtpulse.wa.net/auth/start"` แยกต่างหากจาก `redirect_uris = "https://wa-mtpulse.wa.net/auth/callback"`
  3. เมื่อคลิกการ์ด CIAM Portal ระบบจะส่งผู้ใช้ไปที่ `portal_launch_url` เพื่อให้ Spoke สร้าง State/PKCE และ Cookie ผูกกับเบราว์เซอร์ แล้วเด้งมาแลก Token กับ CIAM ได้อย่างราบรื่น

### ลำดับที่ 12: ยกระดับสเปกกลางสู่ Version 2.7.0 — Two-Way Directory Reconciliation & Mandatory Immediate Sync Button
- **ปัญหา & ข้อกำหนดใหม่:** เมื่อผู้ดูแลระบบมอบหมายสิทธิ์ให้พนักงานบน CIAM (เช่น `Ronnakorn.P` ได้รับแท็ก `• MTPULSE`) ในระบบ Spoke Mode C (เช่น MTPulse) กลับยังไม่มี Account นี้จนกว่าจะล็อกอิน และไม่มีปุ่มให้สั่ง Sync แลกเปลี่ยนสถานะกันได้ทันทีแบบ Two-Way
- **การแก้ไขและกำหนดมาตรฐานกลาง:**
  1. **Two-Way Directory Reconciliation for Mode C:**
     - ใน `/api/v1/agent/heartbeat` เมื่อ Spoke ส่ง `FULL_SYNC` หรือรายชื่อบัญชีขึ้นมา CIAM จะตรวจสอบ Diff กับบัญชีที่ได้รับสิทธิ์ใน CIAM (`AppAccountMapping`)
     - หาก CIAM มีบัญชีที่ได้รับสิทธิ์เพิ่มขึ้นที่ Spoke ยังไม่มี CIAM จะส่ง `assigned_accounts` และออกคำสั่ง **`PROVISION_USER`** ให้ Spoke นำไปสร้างใน Local Database ทันที (Role เริ่มต้น `Viewer`, `is_active: true`)
     - หากพนักงานถูกปิดสิทธิ์บน CIAM แต่ใน Spoke ยังเปิดอยู่ CIAM จะส่งคำสั่ง **`DISABLE_USER`** ไปปิดทันที
  2. **Mandatory Immediate Sync Button on Spoke UI:**
     - กำหนดข้อบังคับในหมวด D.4 และ 5.1 ให้ Spoke ใน Mode C ทุกระบบ **ต้องมีปุ่ม `[ ⚡ ซิงก์บัญชีผู้ใช้กับ CIAM ทันที ]` (Immediate Account Sync)** บนหน้าจอ System Setting (User Management หรือ Central IAM)
     - เมื่อกดปุ่ม ระบบลูกจะรัน Outbound Full Sync ไปยัง CIAM ทันที นำบัญชีที่ขาดมาสร้าง และปรับสถานะ Active/Inactive ให้ตรงกัน 100% แบบเรียลไทม์ โดยไม่ต้องรอรอบ Background 120 วินาที
  3. **Backend CIAM ([agent.py](file:///d:/Python/Central-IAM/backend/app/api/v1/agent.py)):**
     - เพิ่ม `AssignedAccountItem` และ `assigned_accounts` ใน `AgentHeartbeatResponse`
     - เพิ่ม Logic คำนวณ Two-Way Reconciliation และสร้างคำสั่ง `PROVISION_USER` / `DISABLE_USER` ส่งกลับให้อัตโนมัติ

### ลำดับที่ 13: แก้ปัญหา Badge ซ้ำซ้อน (MTPulse Duplication), บัญชีสะกดผิดใน Spoke ถูกนับเป็น AD (Winmonpan.P), และปรับคำเรียกเป็น Local Acc
- **ปัญหา 3 ประเด็นที่ตรวจพบ:**
  1. **Badge สิทธิ์ระบบลูกเบิ้ล 2 อัน:** เช่น `Wimonpan.P` และ `Ronnakorn.P` แสดง `• MTPULSE` ซ้ำกันสองแถบ เนื่องจากการเปรียบเทียบใน Agent Heartbeat ใช้ exact match (`app_username == username_clean`) โดยไม่ได้เทียบ case-insensitive หรือ identity_id ทำให้สร้าง mapping ซ้ำ และ `_build_app_summaries` เดิมไม่ได้ทำการ deduplicate ตาม `app_code`
  2. **บัญชี `Winmonpan.P` ไม่มีใน AD แต่ถูกระบุเป็น Active ใน AD:** เกิดจากใน MTPulse สะกดชื่อพนักงานผิดเป็น `Winmonpan.P` (มีตัว `n`) เมื่อซิงก์มายัง CIAM โค้ดใน `agent.py` เดิมสร้าง MasterIdentity ใหม่โดยใส่ `is_active_in_ad = True` ประกอบกับฟังก์ชัน auto-heal เดิมตรวจพบจุด `.` ในชื่อผู้ใช้ (`is_dotted_username`) จึงสร้าง mapping ของ AD ให้โดยเข้าใจว่าเป็นบัญชี AD
  3. **คำแสดงผลสถานะ:** คำว่า "ระบบลูกเท่านั้น" / "ระบบลูก" สื่อสารยาก ผู้ใช้ต้องการให้แสดงเป็นคำว่า **"Local Acc"** ให้ชัดเจน
- **การแก้ไข:**
  1. **Deduplication ระบบลูก ([directory.py](file:///d:/Python/Central-IAM/backend/app/api/v1/directory.py) & [agent.py](file:///d:/Python/Central-IAM/backend/app/api/v1/agent.py)):**
     - ใน `_build_app_summaries`: รวม mapping และ deduplicate ตาม `app_code.upper()` ให้แสดงแอปละ 1 badge เสมอ โดยเลือกอันที่มีสถานะ Active หรือมีประวัติ Login ล่าสุด
     - ใน `agent.py`: ตรวจสอบ mapping ที่มีอยู่แล้วด้วย `(identity_id == ident.id | func.lower(app_username) == username_clean.lower())` และลบแถว mapping ที่ซ้ำซ้อนในฐานข้อมูล
  2. **สิทธิ์บัญชีจาก Spoke ([agent.py](file:///d:/Python/Central-IAM/backend/app/api/v1/agent.py) & [initial_data.py](file:///d:/Python/Central-IAM/backend/app/initial_data.py)):**
     - ใน `agent.py`: กำหนดให้บัญชีที่ถูกส่งขึ้นมาจาก Spoke Agent มี `is_active_in_ad = False` โดยเด็ดขาด
     - ใน `initial_data.py`: ตัดเงื่อนไข `is_dotted_username` ออกจากตัวตรวจจับ AD เพื่อไม่ให้บัญชีระบบลูกที่มีจุด `.` ถูกดึงเข้า AD อัตโนมัติ พร้อมทั้งปรับแก้ `Winmonpan.P` ให้มี `is_active_in_ad = False` และลบ mapping ของ AD ออก
     - เพิ่มตัวเก็บกวาด Mapping ซ้ำซ้อน (`AppAccountMapping` deduplication) อัตโนมัติเมื่อรัน `init_db()`
  3. **Frontend UI Terminology ([page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/directory/page.tsx)):**
     - ปรับข้อความ Badge จาก `"ระบบลูก"` ➔ **`"Local Acc"`**
     - ปรับข้อความสถานะ AD จาก `"ระบบลูกเท่านั้น"` ➔ **`"Local Acc"`**
### ลำดับที่ 14: พัฒนาระบบ Client-Side Reachability Probe Engine สำหรับตรวจสอบการเชื่อมต่อ VPN อัตโนมัติ (Modern Zero-Trust Access)
- **ปัญหา & ข้อกำหนดใหม่จากผู้ใช้:**
  1. การนำ Public IP (`147.50.223.20`) มาใส่ Whitelist ไม่ตอบโจทย์ความปลอดภัยระดับ Enterprise เนื่องจากพนักงานสามารถเชื่อมต่อทำงานได้จากหลากหลายสถานที่ทั่วโลก และ Public IP สามารถเปลี่ยนแปลงได้ตลอดเวลา
  2. การปล่อยให้ผู้ใช้กดเข้าไปแล้วเจอปัญหาหมุนค้าง (แนวทางที่ 2) ทำให้ผู้ใช้เข้าใจว่าระบบ Failed หรือไม่เสถียร
  3. ผู้ใช้เลือก **แนวทางที่ 1 (Client-Side Reachability Probe)** ซึ่งเป็นแนวทาง Modern Web Application ที่ Automate และตรวจสอบความพร้อมจริงจากเบราว์เซอร์ของผู้ใช้งาน หากพร้อมให้เปลี่ยนเป็น **สีฟ้า (Sky/Blue)** ทันที
- **การแก้ไขและพัฒนาระบบ:**
  1. **ถอด Whitelist Public IP ชั่วคราวออก:** นำ `147.50.223.20/32` ออกจาก `DEFAULT_CORPORATE_NETWORKS` ใน `network_service.py` และ `initial_data.py` คงไว้เฉพาะ Subnet ภายในองค์กรแท้จริง
  2. **Client-Side Browser Reachability Probe ([page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/portal/page.tsx)):**
     - สร้างฟังก์ชัน `probeAppVpn` ยิงตรวจสอบการเข้าถึง Spoke On-Premise Host (`https://wa-mtpulse.wa.net`) ผ่าน `fetch(..., { mode: 'no-cors', cache: 'no-store' })` พร้อม AbortController 2.5 วินาที
     - รันตรวจเช็กแบบอัตโนมัติทันทีที่โหลดหน้ารายการแอป
     - มีตัวดักจับ `window.addEventListener("focus")` เมื่อผู้ใช้สลับหน้าต่างไปเชื่อมต่อ OpenVPN แล้วคลิกกลับมาที่หน้าต่างเบราว์เซอร์ ระบบจะ Probe ซ้ำและปลดล็อกให้อัตโนมัติโดยไม่ต้องรีเฟรชหน้าจอ
  3. **สถานะแสดงผลบน UI (โทนสีฟ้าสดใสเมื่อพร้อมใช้งาน):**
     - **สถานะกำลังตรวจสอบ (`checking`):** การ์ดแสดงป้ายสีเทาอ่อน `ตรวจสอบ VPN...` พร้อม Spinner หมุน
     - **สถานะ VPN พร้อมใช้งาน (`connected`):** การ์ดและป้ายปรับเป็น **สีฟ้า (Sky/Blue)** `🛡️ VPN พร้อม` และปุ่มเปลี่ยนเป็นสีฟ้า Gradient `เข้าใช้งานระบบ (VPN พร้อม) ↗` อนุญาตให้คลิกเข้าใช้งานได้ทันที
     - **สถานะยังไม่ได้ต่อ VPN (`disconnected`):** ป้ายสีส้ม `🔒 ต้องต่อ VPN` พร้อมปุ่มสีส้ม `🔒 กรุณาต่อ VPN แล้วคลิกตรวจใหม่` ที่สามารถคลิกเพื่อ Re-probe ได้ทันที
  4. **Backend Portal Launch Authorization ([oauth.py](file:///d:/Python/Central-IAM/backend/app/api/v1/oauth.py)):**
     - เพิ่มฟิลด์ `client_vpn_verified: bool` ในสคีมา `PortalLaunchRequest`
     - ใน `/oauth/portal/launch`: อนุญาตให้ผู้ใช้ที่ผ่าน Client Reachability Probe ทำการ Launch และรับ SSO Authorization Code เพื่อนำทางต่อไปยัง `https://wa-mtpulse.wa.net/auth/start` ได้อย่างปลอดภัยและราบรื่น

### ลำดับที่ 15: บังคับใช้ AD แบบ One-Way, รหัสผ่านเริ่มต้น Local Account, แก้ไข Mode A/C Provisioning Sync, อัปเกรด Spoke Spec v2.13.0 และระบบตรวจสอบเวอร์ชัน Framework (Sprint 64)
- **สาเหตุปัญหาและข้อกำหนดจากผู้ใช้:**
  1. ต้องการให้ Active Directory (AD) เป็นแบบ **One-Way 100%** (CIAM ต้องไม่สร้างบัญชีใหม่ขึ้น AD; พนักงานต้องมีบัญชี AD อยู่ก่อนแล้วจึงซิงก์เข้ามาเพิ่มสิทธิ์ใน Spoke App ส่วนบัญชีที่สร้างบน Spoke App โดยตรงแล้ว Admin ติ๊กให้ Login ด้วย AD ได้จะเชื่อมกับ AD ตอน Sync)
  2. เมื่อสร้าง Local Account จาก CIAM ต้องมีรหัสผ่านเริ่มต้นที่ Admin กำหนด/สุ่มได้ และต้องชี้แจง Matrix การ Login ทั้ง 4 กรณี (AD vs Local Account, สร้างที่ CIAM vs สร้างที่ Spoke) ให้ชัดเจน
  3. พบเคสสร้างบัญชี Local Account (`Test.1` บน `PETTYCASH`, Mode A) แล้วบัญชีไม่ลงไปที่ Spoke App แม้ผ่านไปกว่า 30 นาที และยังติดป้าย `บัญชีผี` ผิดพลาด
  4. ต้องการอัปเกรดสเปกและโค้ดตัวอย่างสำหรับทีม Dev ระบบลูกให้ครบถ้วน พร้อมระบบตรวจสอบ **Framework Version Handshake** ตอน Sync/Ping/Heartbeat เพื่อให้ทราบว่าแต่ละ Spoke App อัปเดตโค้ดตรงกับสเปกล่าสุดของ CIAM แล้วจริงหรือไม่
- **การแก้ไขทั้ง 5 ส่วนหลัก (Commits `26882e2`, `97e2bc0`, `9eabf35`):**
  1. **One-Way AD Policy ([provisioning.py](file:///d:/Python/Central-IAM/backend/app/services/provisioning.py), [directory/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/directory/page.tsx), [api.ts](file:///d:/Python/Central-IAM/frontend/src/lib/api.ts)):**
     - ถอดการเรียก `AdProxyConnector.provision_account` ออกจาก `execute_user_creation` เพื่อไม่ให้ CIAM สร้างบัญชีขึ้น AD โดยตรงอีกต่อไป; บัญชี AD ต้องมีอยู่บน Domain Controller แล้วจึงนำมาจ่ายสิทธิ์เข้า Spoke App (ส่วนบัญชีที่สร้างบน Spoke App แล้วติ๊ก `use_ad_auth: true` จะถูกจับคู่กับ AD ตอน Sync)
     - ปรับ Modal สร้างผู้ใช้บน `/directory` แยกเป็น 2 แท็บชัดเจน: **`เพิ่มผู้ใช้ AD เข้า Spoke App`** vs **`สร้าง Local Account ใหม่`**
  2. **Local Account Initial Password & 4-Case Login Matrix ([schemas/directory.py](file:///d:/Python/Central-IAM/backend/app/schemas/directory.py), [provisioning.py](file:///d:/Python/Central-IAM/backend/app/services/provisioning.py)):**
     - Admin กำหนดหรือสุ่มรหัสผ่านเริ่มต้น (8–16 ตัวอักษร) พร้อมตัวเลือก `must_change_password` สำหรับ Local Account ใหม่; CIAM สร้าง `AdminUser` (`role="PORTAL_USER"`) เพื่อให้เข้าผ่าน CIAM SSO ได้ และส่งฟิลด์ `password` + `must_change_password` ไปใน `POST /api/v1/directory/accounts` เพื่อให้ Spoke App บันทึกแฮชรหัสผ่านสำหรับการเข้าสู่ระบบตรงบน Spoke
     - กำหนด **4-Case Login Matrix** (AD vs Local, สร้างจาก CIAM vs สร้างจาก Spoke):
       - **AD จาก CIAM:** เข้าด้วย AD SSO และรหัสผ่าน AD Domain บนทั้ง CIAM/Spoke
       - **AD จาก Spoke (ติ๊ก Login ด้วย AD):** เมื่อ Spoke ส่ง `use_ad_auth: true` มาใน Sync จะจับคู่กับบัญชี AD เพื่อทำ AD SSO ได้
       - **Local จาก CIAM:** เข้าได้ทั้ง CIAM SSO (ใช้ `AdminUser` / รหัสผ่านเริ่มต้น) และเข้าตรงบน Spoke (หาก Spoke รองรับการรับ `password` ใน `POST /api/v1/directory/accounts` ตาม Spec v2.13.0)
       - **Local จาก Spoke:** เข้าตรงบน Spoke ด้วยรหัสผ่านของแอปได้ และเข้าผ่าน CIAM SSO ได้เมื่อ Spoke ส่งข้อมูลขึ้น CIAM + ผูก SSO ตาม Spec
  3. **PettyCash (`Test.1`) Anti-Ghost & Mode A/C Provisioning Sync Fix ([rest_api.py](file:///d:/Python/Central-IAM/backend/app/connectors/rest_api.py), [base.py](file:///d:/Python/Central-IAM/backend/app/connectors/base.py), [directory.py](file:///d:/Python/Central-IAM/backend/app/api/v1/directory.py), [agent.py](file:///d:/Python/Central-IAM/backend/app/api/v1/agent.py), [scheduler.py](file:///d:/Python/Central-IAM/backend/app/services/scheduler.py), [initial_data.py](file:///d:/Python/Central-IAM/backend/app/initial_data.py)):**
     - ยกเลิกการปลอมผลลัพธ์ `Simulated 201 Created` เมื่อ HTTP ปลายทางตอบ 403/404/405 และรองรับ Fallback `/api/directory/accounts`
     - แก้บั๊ก `assign_spoke_app_to_user` จาก `connector.provision(...)` เป็น `provision_account({...})` พร้อมตั้ง `PENDING_PROVISION` และคิว `PROVISION_USER` เมื่อยิงไม่ผ่านทันที
     - เพิ่ม `push_pending_provisions_to_spoke` และ `retry_pending_provisions` ใน Background Loop ทุก 2 นาที รวมถึงระหว่าง Sync เพื่อผลักบัญชี `PENDING_PROVISION` ลง Mode A Spoke
     - ปลดล็อก Mode C `/api/v1/agent/heartbeat` ให้ส่ง `assigned_accounts` (พร้อม `use_ad_auth`) และ `PROVISION_USER` สำหรับ Local Account / `CIAM_ADMIN` ที่ไม่ใช่ AD
     - แก้ไข `list_users`/`get_user_detail` และ `init_db()` ไม่ให้บัญชี Local Account ที่ไม่มี `ad_guid`/`employee_id`/`ad` mapping ถูกตีความเป็น `บัญชีผี` รวมถึง Auto-heal บัญชี `Test.1` เป็น `LOCAL_ACCOUNT` พร้อมเข้าคิว Provision
  4. **Spoke Enterprise Integration Specification `v2.13.0` ([SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md](file:///d:/Python/Central-IAM/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md) & [backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md](file:///d:/Python/Central-IAM/backend/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md)):**
     - เพิ่มฟิลด์ `password` และ `must_change_password` ในหมวด **C.2** พร้อมข้อบังคับให้ทำการ `INSERT`/`UPSERT` ลง DB จริงก่อนตอบ `201 Created`
     - เพิ่ม **4-Case Login Matrix** ในหมวด **C.4**
     - อัปเดต `ciam_agent.py` ในหมวด **D.2 / D.5** ให้รองรับ `PROVISION_USER`, `assigned_accounts` (`use_ad_auth`) และส่ง `CIAM_FRAMEWORK_VERSION = "2.13.0"`
     - เปลี่ยนตัวอย่างโค้ดใน **Section 10.1 (Python FastAPI)** และ **Section 10.2 (Node.js Express)** จาก Stub ให้เป็นโค้ด `INSERT`/`bcrypt` ลง DB จริง พร้อมคืน `"framework_version": "2.13.0"`
  5. **Spoke Framework Version Handshake ([models/application.py](file:///d:/Python/Central-IAM/backend/app/models/application.py), [schemas/application.py](file:///d:/Python/Central-IAM/backend/app/schemas/application.py), [rest_api.py](file:///d:/Python/Central-IAM/backend/app/connectors/rest_api.py), [applications.py](file:///d:/Python/Central-IAM/backend/app/api/v1/applications.py), [agent.py](file:///d:/Python/Central-IAM/backend/app/api/v1/agent.py), [scheduler.py](file:///d:/Python/Central-IAM/backend/app/services/scheduler.py), [applications/page.tsx](file:///d:/Python/Central-IAM/frontend/src/app/applications/page.tsx)):**
     - เพิ่มคอลัมน์ `spoke_framework_version` (`VARCHAR(50)`) บน `ConnectedApplication` และสคริปต์ Migration ใน `initial_data.py` พร้อมกำหนด `CURRENT_SPOKE_FRAMEWORK_VERSION = "2.13.0"`
     - สกัด `framework_version` / `spec_version` อัตโนมัติ across **Mode A** (`GET /api/v1/directory/accounts`, `/api/auth/sso/config`, Header `X-CIAM-Framework-Version`), **Mode B** (`GET /api/auth/sso/config`), และ **Mode C** (`POST /api/v1/agent/heartbeat` พร้อมส่งกลับ `latest_framework_version`)
     - แสดงป้ายสถานะ Compliance บนการ์ดแอปหน้า `/applications`: `✓ v2.13.0 (ตรงสเปกล่าสุด)`, `⚠️ v2.x.x (ควรอัปเดตเป็น v2.13.0)`, `❔ ยังไม่ระบุเวอร์ชัน (< v2.13.0)` และ `🛠️ Native Infra Connector`
     - เพิ่มชุดทดสอบ `test_spoke_framework_version_handshake_across_sync_ping_and_heartbeat` ใน [test_local_portal_account.py](file:///d:/Python/Central-IAM/backend/tests/test_local_portal_account.py)

---

## 4. สถานะระบบปัจจุบัน และ แผนงานที่จะปรับปรุงต่อในรอบถัดไป (Current Status & Next Steps Roadmap)

> **ปรับปรุงล่าสุด:** 2 มกราคม 2027 (Local Time: 14:23 ICT)  
> **สถานะภาพรวม:** Production Ready 100% บน Git Branch `main` (Sprint 89–95 — Security Framework `v2.20.0`, Threat Detection `Event ID 5505`, HumanSoft Open API Shadow Read-Only Sync, Read-Only File Share Governance `\\wa-files`, Daily Account & File Share Change Report, Automated Encrypted DB Backup `v2.25.0` และ Per-Spoke SSO Portal Branding `v2.26.0`) พร้อม Deploy ขึ้น VPS (`/var/www/Ciam`)

### 4.1 สถานะระบบที่ตรวจสอบและส่งมอบแล้ว (Verified & Production Ready)
* **Git Commits ล่าสุดบน `origin/main` (Central-IAM):**
  - *(Sprint 95 / `v2.26.0`)* — `feat(portal): add configurable per-spoke color, icon, and custom logo picker with soft duplicate warnings`
  - `717209c` — `feat(backup): add automated encrypted DB backup, web download, and on-premise pull agent` (Sprint 94 / `v2.25.0`)
  - `922cfd3` — `fix(sync,file-shares): eliminate inherited L2 false positives and harden scheduler/SAP pagination` (Sprint 93.1 / `v2.24.1`)
  - `e020c78` — `feat(dashboard): add daily account and file share change report widget and page` (Sprint 93 / `v2.24.0`)
  - `fc97398` — `fix(file-share): fix UNC Split-Path blank L1 share name, add .NET AD group expansion without RSAT & auto-heal blank folders` (Sprint 92.1)
  - `bc47c35` — `feat(file-share): refine folder-first L1/L2 view, Read/Write labels & custom L2 ACL indicator` (Sprint 92.1)
  - `672da0c` — `fix(file-share): fix PowerShell 5.1 agent compatibility` (Sprint 92.1)
  - `305186f` — `feat(audit-logs): add dd/mm/yyyy date inputs, clickable KPI filters, and correlated related events` (Sprint 91.1)
  - `9bbfc13` — `feat(hr-sync): add HumanSoft Open API shadow read-only HR sync and pending disable/new hire watchtower` (Sprint 91)
  - `4675268` — `fix(digest): include CREATE_APP and ASSIGN_SPOKE_ACCESS in 24h daily email changes` (Sprint 90.1)
  - `4ab610e` — `feat(threat-detection): add suspicious log pattern engine (Event 5505) with Telegram alerts and daily digest summary` (Sprint 90)
  - `ff73978` — `feat(telegram,audit-ui): add group chat ID discovery helper and make audit logs fully responsive` (Sprint 89.2)
  - `c032a95` — `fix(telegram): support group supergroup migration, forum topics, and per-channel failure diagnostics` (Sprint 89.1)
  - `e051a22` — `feat(security,audit): upgrade to Security Framework v2.20.0 with admin-only settings, Event IDs, expandable logs, Spoke log ingestion & SIEM forwarding` (Sprint 89)
  - `dc1a24c` — `fix(sync): preserve multi-account spoke mappings across restart and canonical merge` (Sprint 88)
  - `62e17a2` — `feat(webauthn): add zero-dependency Face ID / Passkey login and device management` (Sprint 87)
  - `e980876` — `feat(ad-cluster): add multi-VPN monitoring, header AD1/AD2/SAP pills, and verified smart failover` (Sprint 86)
  - `d3ab72f` — `feat(dashboard): add SSO Spoke Framework compliance summary and version breakdown` (Sprint 85)
  - `604b868` — `feat(oauth,spec): enforce entry-origin-aware logout and strict local isolation (v2.19.0)` (Sprint 84)
  - `ee8e4bd` — `feat(digest): include Spoke Framework version in daily email digest` (Sprint 83)
* **Git Commit ล่าสุดบน `origin/main` (IRM):**
  - `1fb5f0d` — `fix(auth): enforce entry-origin-aware logout and strict local isolation (v2.19.0)` (Docker Compose services: `irm-backend`, `irm-frontend`)
* **การแก้ไขบน Local Feature Branches ของระบบลูกอื่น (ทดสอบผ่านแล้ว รอ Commit/Push ใน Repo ของระบบนั้นๆ):**
  - **APEX (`D:\Python\APEX`, branch `feat/sec-account-expiry-2fa`):** แก้ `app/src/security/ciam.js` และ `app/public/js/ciam-admin-panel.js` (`node --check` ผ่าน)
  - **QMS (`D:\Python\Qms\QMS`, branch `Sec1-new`):** เพิ่ม `auth_method` + `launch_origin` ใน JWT และ `sso_launch_origin` ฝั่ง Client (`node --test test/phase6V215Compliance.test.js` ผ่าน 8/8, `vite build` ผ่าน)
  - **PettyCash (`D:\Python\Pettycash`, branch `Sec1`):** อัปเกรด `v2.19.0` Entry-Origin-Aware Logout (`manage.py test` ผ่าน 70/70)

* **เอกสารนำเสนอผู้บริหาร (Executive Deliverable):**
  - [WindowAsia_CIAM_Executive_Presentation_v2.20.pptx](file:///d:/Python/Central-IAM/docs/WindowAsia_CIAM_Executive_Presentation_v2.20.pptx) — 14 สไลด์ 16:9 พร้อม Architecture Diagrams (AD Sync Agent & SAP B1) และ Speaker Notes ภาษาไทย
* **ผลการตรวจสอบคุณภาพและความถูกต้องล่าสุด (Verification Summary — 188 total backend tests):**
  - **Central-IAM Backend Test Suite:**
    - Full suite หลัง Sprint 95: **188/188 passed (100%)** (รวม `test_portal_branding.py` 8 tests)
    - Targeted suite หลัง Sprint 94 (`717209c`): **12/12 passed** (`test_backup_service.py`, `test_blueprint.py`, `test_owasp_api_security.py`)
    - Targeted suite หลัง Sprint 93.1 (`922cfd3`): **31/31 passed** (`test_account_change_report.py`, `test_file_share_governance.py`, `test_ad_sync_safety.py`, `test_daily_email_digest.py`)
    - Full suite หลัง Sprint 93 (`e020c78`): **176/176 passed (100%)**
    - Full suite หลัง Sprint 92 (`fc97398`): **174/174 passed (100%)**
    - Full suite หลัง Sprint 91.1 (`305186f`): **173/173 passed (100%)**
  - **Central-IAM Frontend Type Check & Production Build:** `cd frontend; npx tsc --noEmit` (**0 errors**), `npm run build` (**18/18 static routes**, รวม `/daily-report`, `/file-shares`, `/settings`)
  - **IRM Frontend Type Check (`cd D:\Python\IRM\frontend; npx tsc --noEmit`):** ผ่านสมบูรณ์ **0 TypeScript Errors**

### 4.2 แผนงานและข้อสังเกตสำหรับการปรับปรุงในรอบถัดไป (Next Iteration Roadmap)
เมื่อกลับมาทำงานต่อในรอบถัดไป ให้ดำเนินการตามลำดับความสำคัญดังต่อไปนี้:

1. **Deploy Central-IAM (`717209c` — `api` & `web`) บน VPS (`/var/www/Ciam`) & ตั้งค่า Backup Off-Site (3 ขั้นตอน):**
   - Rebuild และ Restart ทั้ง **`api`** และ **`web`** (รอบนี้เพิ่ม `postgresql-client` ใน `backend/Dockerfile` และ Docker Volume `ciam_backups` ใน `docker-compose.yml`)
   - เข้า `/settings#database-backup` → กด **`สร้างรหัสผ่านเข้ารหัส`** แล้วคัดลอก AES-256-GCM Passphrase เก็บ Off-site (เช่น Password Manager) **สำคัญมากสำหรับใช้ถอดรหัสตอนกู้คืน**
   - เปิด **`Auto Backup รายวัน`** (`02:30` ICT) → กด **`บันทึกการตั้งค่า Backup`** → ทดสอบกด **`สำรองข้อมูลทันที (Backup Now)`**
   - กด **`สร้าง Pull API Key`** แล้วดาวน์โหลด `Invoke-CiamBackupPull.ps1` หรือ `pull-ciam-backup.sh` (+ `decrypt_ciam_backup.py`) ไปตั้ง Task Scheduler / Cronjob รอบ **`03:00 น.`** บนเครื่อง On-Premise / NAS
   - *ยืนยันผล Sprint 93.1:* ตรวจ `/daily-report` และ `/file-shares` หลัง deploy ว่า noise `+22` ของ `Depart AC` หายไปแล้ว และ `stale_risk_count` ลดลงจาก `3,385` เหลือเฉพาะรายการ actionable จริง (L1 + L2 custom ACL) รวมถึงตรวจรอบ Auto Sync `04:00 น.` ของวันถัดไป

2. **ฟีเจอร์ต่อยอดที่มีความคุ้มค่าสูง (Prioritized Feature Backlog):**
   - **#1 Dormant Account & License Waste Monitor (ROI ทันที):** ตรวจบัญชีที่ยัง Active แต่ไม่ใช้งานเกิน 60–90 วัน (`last_login_ad_at` / `last_app_login_at`) คู่กับ **M365 Assigned License** (Graph API Read-Only) และ **SAP B1** เพื่อสรุปจำนวน License ที่ประหยัดได้ต่อปี
   - **#2 TOTP MFA (Google / Microsoft Authenticator):** บังคับ OTP 6 หลักสำหรับ `SUPER_ADMIN`, `ADMIN` และ Local / Break-Glass accounts กรณีล็อกอินจากเครื่องที่ไม่มี Biometrics/Passkey
   - **#3 Periodic Access Review / Recertification (ISO 27001 A.9.2.5):** รอบทบทวนสิทธิ์รายไตรมาส/รายปีให้หัวหน้าแผนกหรือ IT กด `คงสิทธิ์` / `ถอนสิทธิ์` (จับเคสย้ายแผนกแล้วสิทธิ์เดิมยังค้าง) พร้อม Export Sign-off Report ให้ Auditor
   - **#4 Self-Service Access Request & Approval (`/portal`):** พนักงานกดขอสิทธิ์แอป/โฟลเดอร์ผ่าน Portal → แจ้ง Telegram/Web Push → อนุมัติ → Auto-Provision เข้า Spoke พร้อม Audit Trail

3. **HumanSoft Open API Shadow Read-Only HR Sync (Phase 1 Setup):**
   - ประสาน HR / HumanSoft ออก API Key `WA-CIAM-EmployeeSync` (`employee:read:basic`, 2 GET endpoints, Raw `company_id`, Whitelist IP `157.173.219.153`) → ทดสอบเชื่อมต่อที่ `/settings#humansoft-sync` → รัน Manual Sync ตรวจแท็บ `api_pending`/`api_new_hires` ใน `/offboarding?tab=hr` → ค่อยเปิด Schedule `08:00, 16:00` (ยังคงโหมด `SHADOW_NOTIFY_ONLY`)

4. **Telegram Group, AD Failover & Ongoing Operational Checks:**
   - กด `🔍 ค้นหา Group Chat ID จาก Bot` ใน `/settings` เพื่อแก้เคส `-4761617458` (`chat not found`) และทดสอบส่งแจ้งเตือน `ThreatDetectionCard` + `DatabaseBackupCard` + `Daily Digest`
   - ยืนยัน `AD2` (`:3101`) Failover เมื่อปิด `AD1`, เปลี่ยนรหัสผ่าน AD บัญชีที่เคยติดภาพแคปทดสอบ, และตรวจเหตุการณ์ `AD_SYNC_MASS_DISABLE_BLOCKED` รอบก่อนหน้า
   - ทดสอบ **Face ID / Passkey** บน iPhone PWA บน Production VPS

5. **Rollout Spoke Security Framework `v2.20.0` (และ `v2.19.0`) + SAP B1 Browser Experience:**
   - อัปเกรดระบบลูก (**IRM**, **APEX**, **QMS**, **PettyCash**, **EPCS**, **MTPulse**, **QOL**, **FleetSys**) ให้ซ่อน Settings จาก non-Admin และส่ง Log รวมศูนย์มาที่ `POST /api/v1/logs/ingest` (หรือ Mode C `logs[]`)
   - Deploy **IRM** (`1fb5f0d`) และ Commit/Push/Deploy Branch ที่ค้างของ **APEX** (`feat/sec-account-expiry-2fa`), **QMS** (`Sec1-new`), **PettyCash** (`Sec1`)
   - พิจารณา **SAP B1 Web Client** หรือ **Apache Guacamole (HTML5 RDP)** สำหรับ `WA-RDT2` แทนการดาวน์โหลด `.rdp` ซ้ำ

---

## 5. คำสั่ง Deploy บน VPS ประจำรอบ (Deploy Instructions)

> ⚠️ **กฎเหล็กการ Deploy (Critical Deployment Protocols):**
> 1. ชื่อ Service ใน `docker-compose.yml` คือ **`web`** (ห้ามใช้คำว่า `frontend` เด็ดขาด) และ **`api`**
> 2. **ต้องเขียนคำสั่งแยกทีละบรรทัด ห้ามเชื่อมด้วย `&&` ยาวเป็นพรืด**
> 3. ต้องมี `git pull` นำหน้าเสมอ
> 4. หากมีการแก้ไขระบบลูก (เช่น IRM): ให้แสดงคำสั่ง Deploy ของระบบลูกคู่กันไปด้วยเสมอ

### กรณี Deploy ฝั่ง Central-IAM (VPS: `/var/www/Ciam` - IP: `157.173.219.153`):
- หากต้องการ Deploy การเปลี่ยนแปลงล่าสุด (Frontend & Backend):
  ```bash
  cd /var/www/Ciam
  git pull
  docker compose build api web
  docker compose up -d api web
  ```
- หาก Deploy เฉพาะ Frontend (`web`):
  ```bash
  cd /var/www/Ciam
  git pull
  docker compose build web
  docker compose up -d web
  ```
- หาก Deploy เฉพาะ Backend (`api`):
  ```bash
  cd /var/www/Ciam
  git pull
  docker compose build api
  docker compose up -d api
  ```

### กรณี Deploy ฝั่ง IRM (Hostinger VPS: `/var/www/Irm`):
- เมื่อมีการอัปเดต Backend ของระบบลูก IRM:
  ```bash
  cd /var/www/Irm
  git pull
  docker compose build irm-backend
  docker compose up -d irm-backend
  ```
- เมื่อมีการอัปเดต Frontend ของระบบลูก IRM:
  ```bash
  cd /var/www/Irm
  git pull
  docker compose build irm-frontend
  docker compose up -d irm-frontend
  ```

### กรณี Deploy ฝั่ง APEX (Hostinger VPS: `/var/www/Apex`):
- เมื่อมีการ Merge PR จาก `Sec1` เข้า `main` แล้ว ต้องการ Deploy ระบบลูก APEX:
  ```bash
  cd /var/www/Apex
  git pull
  docker compose -p apex build apex-app
  docker compose -p apex up -d apex-app
  ```
- หากต้องการดึง Branch `Sec1` (`8477d45`) ทดสอบบน VPS ทันทีก่อน Merge PR:
  ```bash
  cd /var/www/Apex
  git pull origin Sec1
  docker compose -p apex build apex-app
  docker compose -p apex up -d apex-app
  ```
