# 05. การตัดสินใจทางสถาปัตยกรรมและข้อควรระวัง (ADRs & Gotchas)

---

## 1. Architecture Decision Records (ADRs)

| ADR | หัวข้อการตัดสินใจ | เหตุผลและผลลัพธ์ |
| :--- | :--- | :--- |
| **ADR-01** | **One-Way Active Directory Authority** | CIAM ไม่สร้างบัญชีขึ้น AD โดยตรง (AD เป็นต้นทางแบบทางเดียว) ป้องกัน Schema/Policy ชนกับ Domain Controller และแยก Local Account ออกชัดเจนด้วย `exception_type = "LOCAL_ACCOUNT"` |
| **ADR-02** | **Single Source of Truth บน UI ระบบลูก** | ค่าสถานะ เวอร์ชัน Framework และ Config ของ Spoke บน `/applications` ต้องมาจากค่าจริงที่ Spoke รายงานผ่าน Ping/Sync/Heartbeat เท่านั้น ห้ามแสดงค่า Default หลอก |
| **ADR-03** | **Zero `.env` Dependency สำหรับ Spoke** | ระบบลูกต้องเก็บคอนฟิกในตาราง `system_settings` เพื่อสลับ Break-Glass, หมุนเวียน Secret หรือปรับ Timeout ได้ทันทีโดยไม่ต้อง Rebuild Container |
| **ADR-04** | **Server-Signed HMAC Login Challenge (v2.16.0)** | ย้ายการคำนวณระยะเวลากรอกฟอร์มจาก `now - client_Date.now()` มาใช้ `server_now - signed_server_ts` เพื่อตัดปัญหา Clock Skew ระหว่างเครื่องผู้ใช้กับ VPS และรองรับ Password Manager Autofill |
| **ADR-05** | **Push-Only Service Worker (`sw.js`)** | ใช้ Service Worker เฉพาะ Web Push เท่านั้น ห้ามแคช `/api/*`, `/oauth/*`, `/login` เพื่อไม่ให้ OIDC Authorization Code หรือ Session Cookie ค้างใน Cache |
| **ADR-06** | **Direct Infrastructure Isolation** | แยก Connector กลุ่มโครงสร้างพื้นฐาน (`ad`, `sap_b1`, `m365`, `pfsense_*`, `wa_rdt2`) ออกจาก Provisionable SSO Apps และห้ามค้างสถานะ `PENDING_PROVISION` (`WAIT`) |
| **ADR-07** | **Docs-as-Code + Admin-Only Blueprint Viewer** | เก็บพิมพ์เขียวระบบเป็น Markdown + Mermaid ใน `docs/blueprint/` ภายใต้ Git แล้วเสิร์ฟตรงใน `/settings/blueprint` (Admin/Auditor Only) เพื่อให้เอกสารตรงกับโค้ดจริงเสมอ |
| **ADR-08** | **Zero-Trust Cross-App Idle Timeout & Coordinated SSO Logout (v2.17.0)** | ยกเลิกการ Pause Idle Timeout เมื่อออกจาก Portal ไปยัง Spoke App บังคับตรวจ `last_activity_at` + `session_revoked_before` ฝั่ง Server และรองรับ `prompt=login` / `max_age` / `full_logout=1&reason=idle_timeout` |
| **ADR-09** | **OWASP API Security Top 10 (2023) Baseline & Zero Dev Auth Fallback (v2.18.0)** | ถอด Dev Auth Fallback ออกจาก `get_current_user` (ไม่มี Token = `401` เสมอ), บังคับ Auth บน Portal/RDP, แยก RBAC (`require_admin_write`, `require_ops_write`, `AUDITOR` Read-Only), เพิ่ม SSRF Guard + Web Push BOLA Filter + Rate Limit + Body Cap (2MB/10MB), ปิด `/docs` & `/openapi.json` บน Production, ล็อค CORS Allowlist และถอด `?token=` ออกจาก MCP |
| **ADR-10** | **Entry-Origin-Aware Logout & Strict Local Logout Isolation (v2.19.0)** | บันทึกต้นทางการเข้าใช้งาน (`?launch=portal` ➔ `launch_origin="portal"`, เข้า Spoke ตรงๆ ➔ `direct`) และวิธี Login (`auth_provider`) ต่อเซสชัน: Local Login กลับ `/login` ของ Spoke เท่านั้น, Direct SSO เรียก `/api/v1/oauth/logout?full_logout=1` กลับ `/login` ของ Spoke, และ Portal SSO เรียก `return_to_portal=1` กลับ `/portal` เฉพาะเมื่อยังมี CIAM Session พร้อม Allowlist ตรวจ `post_logout_redirect_uri` |

---

## 2. ข้อควรระวังสำคัญสำหรับนักพัฒนา (Developer Gotchas)

1. **Port Conflicts บนเครื่อง Dev:**
   - Port `8000` และ `5432` อาจถูกใช้งานโดยโปรเจกต์อื่น (`mtpulse-api-1` / `mtpulse-db-1`) — Backend CIAM ใช้ **Port `8001`** และ PostgreSQL Host ใช้ **Port `5435`** (หรือตาม `.env`)
2. **Pytest CWD & Network Isolation:**
   - ต้องรัน `pytest` จากโฟลเดอร์ `backend/` เพื่อให้ `pyproject.toml` (`pythonpath = ["."]`) ทำงาน และ `tests/conftest.py` มี `autouse` fixture บล็อกการยิง HTTP ออกไปยัง Production Spokes อัตโนมัติ
3. **Next.js Build Lock:**
   - หลีกเลี่ยงการรัน `npm run build` ซ้อนกับ `npm run dev` บนเครื่องเดียวกัน ให้ใช้ `npx tsc --noEmit` ตรวจ TypeScript ระหว่างพัฒนา
4. **Multi-Account per Identity in Same Spoke (`scheduler.py`, `agent.py`, `initial_data.py`, `directory.py`):**
   - ห้ามยุบหรือลบ `AppAccountMapping` ด้วย `(identity_id, application_id)` เพียงอย่างเดียวในทุกจุด (`init_db()`, `_reconcile_canonical_ad_identities()`, `persist_spoke_inventory()`, `agent.py`, และ `directory.py` link/merge flows) ต้องเทียบ `func.lower(app_username)` เสมอ เพื่อรักษาบัญชีรองที่ชื่อต่างกันภายใต้ตัวตนเดียวกัน (เช่น `Duanghatai.P` + `Duanghathai.P`, `Natcha.S` + `Nattcha.S`, `Tanasit.C` + `Tanasit.Ch` ใน SAP B1) ไม่ให้ถูกลบตอน Restart/Merge จนเกิดแจ้งเตือน False-Positive `SPOKE_ACCOUNT_DISCOVERED` ในรอบซิงก์ถัดไป
   - การอัปเดต JSON ใน `system_settings` (เช่น `sync_schedule.last_run_date`) ต้องเรียก `flag_modified(setting, "setting_value")` และสร้างแถวหากยังไม่มี เพื่อป้องกันรอบ 04:00 น. รันซ้ำในนาทีเดียวกัน
5. **Disabled-on-Discovery & Daily Digest (`scheduler.py`, `daily_digest_service.py`):**
   - ไม่บันทึก `SPOKE_ACCOUNT_DISCOVERED` / `AD_ACCOUNT_DISCOVERED` เมื่อพบบัญชีที่ `is_active = False` อยู่แล้ว และคัดกรอง `new_status == "DISABLED"` ออกจากกลุ่ม `🟢 สร้างบัญชีใหม่` ใน Daily Digest เพื่อไม่ให้รายงานสับสนกับบัญชีเก่าที่ปิดใช้งานอยู่ก่อนแล้ว
6. **Docker Compose Service Names (Production VPS):**
   - Frontend Service ใน `docker-compose.yml` ชื่อ **`web`** (ไม่ใช่ `frontend`) และ Backend ชื่อ **`api`**
   - ต้องอัปเดตและ Mount ทั้ง `docs/` และสำเนา `backend/docs/blueprint/` ให้ตรงกันเสมอ

---

## 3. เช็กลิสต์ก่อนปิดงานทุก Sprint (Pre-Commit Verification)

- [ ] Backend Tests: รัน `.venv\Scripts\pytest.exe` ใน `backend/` ผ่าน 100%
- [ ] Frontend Types: รัน `npx tsc --noEmit` ใน `frontend/` ได้ 0 errors
- [ ] Blueprint Sync: หากมีการเพิ่ม/แก้ API, Model, Service หรือ Flow หลัก อัปเดต `docs/blueprint/*.md` (และ mirror ไป `backend/docs/blueprint/`) เรียบร้อยแล้ว
- [ ] No Secrets: ตรวจสอบแล้วว่าไม่มี Secret Key, Password หรือ Token จริงหลุดอยู่ในไฟล์ `docs/blueprint/*.md`
- [ ] Handoff & Memory: อัปเดต `HANDOFF.md` และ `MEMORY.md` ก่อน `git commit` & `git push origin main`


---

## 4. ADR เพิ่มเติม — Security Framework `v2.20.0` (Sprint 89)

- **Windows-Aligned Event ID (`4624` vs `4862`):** เลือกใช้ `4624` (Login Success) และ `4625` (Login Failed) ตามมาตรฐาน Microsoft Windows Security Log แทน `4862` (ซึ่งใน Windows เป็นเหตุการณ์เฉพาะด้าน Policy/DNS) พร้อมกำหนดช่วง `5101`–`5603` สำหรับเหตุการณ์เฉพาะ CIAM/Spoke
- **Post-Commit Non-Blocking SIEM Queue:** ใช้ SQLAlchemy `after_flush` (snapshot dict) + `after_commit` (enqueue) แทนการยิง Network ภายใน DB Transaction เพื่อป้องกัน transaction rollback ส่งข้อมูลเท็จไปยัง SIEM และไม่ให้ SIEM latency กระทบ Login
- **Isolation of Daily Digest Metrics:** `collect_daily_digest_metrics` กรองเฉพาะ `source_app_code IS NULL OR source_app_code = 'CIAM'` เพื่อไม่ให้ Log จาก Spoke Apps ที่ถูก Ingest เข้ามาปะปนกับสรุปการซิงก์ 04:00 น.
- **Zero-Exposure Settings UI:** ซ่อนเมนู `/settings` ใน `Sidebar.tsx`, Redirect ใน `AppShell.tsx`, และไม่ยิง Settings APIs ใน `settings/page.tsx` หากไม่ใช่ `SUPER_ADMIN`/`ADMIN` ควบคู่กับการล็อก `require_system_admin` ที่ Backend

---

## 5. ADR-11 & Gotchas — HumanSoft Open API Shadow Read-Only Sync (Sprint 91)

- **ADR-11 (Decoupled Shadow Read-Only Phase 1):** เชื่อมต่อ HumanSoft ด้วยสิทธิ์ `employee:read:basic` (2 GET APIs เท่านั้น) แยกเก็บในตาราง `hr_employee_snapshots` และล็อก `sync_mode = "SHADOW_NOTIFY_ONLY"` พร้อม Kill Switch (`enabled=False`, `schedule_enabled=False` เป็นค่าเริ่มต้น) เพื่อป้องกันข้อมูล HRM ผิดพลาดหรือ API ล่มมากระทบการ Login/AD/Spoke โดยไม่ปิดบัญชีหรือสร้างบัญชีพนักงานใหม่อัตโนมัติ
- **Gotchas สำคัญของ HumanSoft API:**
  1. **`company_id` Raw vs Base64:** ค่าใน JSON Response เป็นค่า Raw ต้องนำไป **Base64-encode** ก่อนส่งเป็น query param `company_id` ใน `get-employee-list`
  2. **`employee_code` เป็น Raw:** ใน `get-employee-info` ต้องส่ง `employee_code` แบบ Raw (**ห้าม** Base64-encode)
  3. **ห้ามใช้ `employee_status` ตัดสินการลาออก:** ในเอกสาร HumanSoft ฟิลด์นี้หมายถึงสถานะสมรส (เช่น `"โสด"`) ต้องใช้ `sys_del_flag=Y` ร่วมกับ `signout_dt` จาก `get-employee-info` เท่านั้น
  4. **Fail-Closed Pagination & Duplicate-Page Guard:** แยกดึง `sys_del_flag=N` และ `Y` ครบทุกหน้า ตรวจเทียบ `_TOTAL_RECORDS` และตรวจจับหน้าซ้ำด้วย `(company_id, employee_id, employee_code)` เพื่อป้องกันเซิร์ฟเวอร์คืนหน้าเดิมซ้ำจนข้อมูลไม่ครบหรือวนลูปไม่จบ
  5. **Secret Encryption & Masking:** เข้ารหัส `Ocp-Apim-Subscription-Key` ด้วย Fernet (derive จาก `settings.SECRET_KEY`) ห้ามคืนค่า Plaintext ใน API หรือใส่ในเอกสาร และเพิ่ม `subscription_key` / `ocp-apim-subscription-key` เข้า `SENSITIVE_KEY_MARKERS`
  6. **JSON Update Persistence:** ทุกการอัปเดต `humansoft_api_config` ใน `system_settings` ต้องเรียก `flag_modified(setting, "setting_value")` เสมอ

---

## 6. ADR-12 & Gotchas — Read-Only File Share Access Governance (Sprint 92)

- **ADR-12 (Strictly Read-Only File Share Monitor — No Phase 2 Auto-Revoke):** การตรวจสอบสิทธิ์บน `\\wa-files` จำกัดเฉพาะ **2 ระดับ (Level 1 / Level 2)** และทำงานแบบ **Read-Only 100%** ไม่มีการเก็บ Domain Admin Credentials หรือสร้างคิวสั่งถอนสิทธิ์/แก้ไข NTFS ACL อัตโนมัติ ระบบทำหน้าที่ตรวจจับและรายงานทั้งการเพิ่มสิทธิ์ เปลี่ยนระดับสิทธิ์ และถอดถอน/ยกเลิกสิทธิ์ (รวมถึงการนำออกจาก AD Group) ในหน้า `/file-shares`, อีเมลสรุปเช้า 07:00 น. และ Offboarding Preview
- **Gotchas สำคัญ:**
  1. **Share Permission Intersection Cap:** สิทธิ์ใช้งานจริงผ่าน SMB ไม่สามารถสูงกว่า Share Permission ได้ (เช่น NTFS = `FULL_ACCESS` แต่ SMB Share = `READ_ONLY` → สิทธิ์สุทธิ = `READ_ONLY`) และ `DENY` ต้องชนะ `ALLOW` เสมอ
  2. **Fail-Closed Empty Wipe Guard:** หาก Agent ส่งมา 0 โฟลเดอร์ขณะที่ฐานข้อมูลมีโฟลเดอร์ Active ≥ 5 โฟลเดอร์ ระบบจะปฏิเสธด้วย HTTP `409 Conflict` (`5303`) เพื่อป้องกันปัญหา Network/Permission ชั่วคราวทำให้แจ้งเตือน `REVOKED` เทียมทั้งบริษัท
  3. **API Key Security:** ห้ามฝัง API Key จริงลงในไฟล์สคริปต์ `Invoke-CiamFileShareSync.ps1` ที่ดาวน์โหลดหรือ commit ใน Git สคริปต์ต้องรับ Key ผ่านพารามิเตอร์ `-ApiKey` ตอนรัน Task Scheduler บนเครื่อง `wa-files` เท่านั้น
  4. **Timezone Safety on SQLite Tests:** การเทียบ `datetime` จากฐานข้อมูล (SQLite คืน naive UTC) กับ `datetime.now(timezone.utc)` ต้องผ่าน `_to_utc_aware()` เพื่อป้องกัน `TypeError: can't compare offset-naive and offset-aware datetimes`
  5. **Inherited L2 Subfolder Burst & Actionable Risk Count (Sprint 93.1):** การสร้าง/ลบโฟลเดอร์ย่อย L2 ที่ Inherit สิทธิ์จาก L1 ต้องบันทึกเฉพาะ `FOLDER_ADDED` / `FOLDER_REMOVED` ห้ามสร้าง `GRANTED`/`REVOKED` ปลอม และ `stale_risk_count` ต้อง deduplicate ไม่คูณซ้ำตามจำนวน L2 ที่ Inherit เพื่อป้องกันตัวเลขบวมเป็นหลักพัน (`filter_inherited_folder_burst_changes()` ใช้กรอง Noise ย้อนหลังใน Summary, Changes, Daily Digest และ Daily Report)
  6. **Scheduler Catch-Up Window & SAP B1 Pagination (Sprint 93.1):** งานตั้งเวลา (`04:00` Sync, `07:00` Digest, HumanSoft slots) ต้องใช้ `_is_within_schedule_window(..., grace_minutes=15)` แทนการเทียบ `current_hm == target_time` ตรงเป๊ะ เพื่อไม่ให้ข้ามรอบทั้งวันเมื่อ probe ก่อนหน้าหน่วง และ SAP B1 `@odata.nextLink` ต้องผ่าน `_resolve_odata_next_link()` เพื่อป้องกัน prefix `/b1s/v2/b1s/v2/` ซ้ำ

---

## 7. ADR-13 & Gotchas — Automated Encrypted Database Backup & On-Premise Pull (Sprint 94)

- **ADR-13 (Pull-Only Encrypted Off-Site Backups):** VPS สร้างไฟล์ Backup ที่เข้ารหัสด้วย **AES-256-GCM + PBKDF2-HMAC-SHA256 (600,000 iterations, magic header `CIAMBK01`)** เก็บไว้ใน Docker Volume `ciam_backups` (`/app/backups`) และให้เครื่อง On-Premise / NAS เป็นฝ่าย **Pull ออกไปผ่าน HTTPS 443** ด้วย `X-Backup-API-Key` เพื่อไม่ต้องเปิดพอร์ต Firewall ขาเข้าฝั่งออฟฟิศ และไม่ต้องเก็บรหัส NAS/SMB บน VPS
- **Gotchas สำคัญ:**
  1. **Zero Embedded Secrets:** สคริปต์ `Invoke-CiamBackupPull.ps1`, `pull-ciam-backup.sh`, และ `decrypt_ciam_backup.py` ห้ามฝัง API Key หรือ Passphrase จริง — ต้องส่งผ่านพารามิเตอร์/Env Var ตอนรัน Task Scheduler / Cronjob เท่านั้น
  2. **pg_dump Version Guard & Logical Fallback:** ระบบตรวจเวอร์ชัน `pg_dump` เทียบกับ PostgreSQL Server (`SHOW server_version_num`) หากไม่พบหรือเก่ากว่าจะ fallback ไปสร้าง `database_logical.json` อัตโนมัติเพื่อให้ Backup ไม่พลาด
  3. **Passphrase Preservation:** หากเปลี่ยน Encryption Passphrase ใหม่ ไฟล์ Backup เก่ายังต้องใช้ Passphrase เดิมในการถอดรหัส โปรดเก็บรหัสผ่านไว้ Off-site เสมอ (เช่น Password Manager)
