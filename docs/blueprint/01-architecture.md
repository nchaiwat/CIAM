# 01. สถาปัตยกรรมระบบ (System Architecture & Topology)

> **ระบบ:** Window Asia Central IAM (Centralized Identity & Access Governance System)  
> **องค์กร:** บริษัท วินโดว์ เอเชีย จำกัด (มหาชน) (Window Asia Public Company Limited)  
> **มาตรฐาน:** ISO 27001 (A.9.4.2, A.12.4.1) • OIDC / OAuth 2.0 + PKCE (RFC 7636) • OAuth 2.0 Security BCP (RFC 9700) • RFC 8291/8292 Web Push • MCP

---

## 1. ภาพรวมบทบาทของระบบ (System Purpose)

Central IAM ทำหน้าที่เป็น **ศูนย์กลางพิสูจน์ตัวตนและกำกับดูแลสิทธิ์การเข้าถึง (Identity Provider & Access Governance Engine)** ขององค์กร เพื่อรวมศูนย์:
1. **Single Unified Front Door & SSO IdP:** พนักงานและผู้ดูแลระบบเข้าสู่ระบบผ่าน `/login` จุดเดียว แลก Token มาตรฐาน OIDC RS256 + PKCE เพื่อเข้าแอปพลิเคชันลูก (Spoke Applications) จาก `/portal`
2. **Active Directory One-Way Identity Source:** ดึงรายชื่อพนักงานและสถานะบัญชีจาก Windows Active Directory (`AD Sync Agent`) แบบทางเดียว (AD เป็น Source of Truth สำหรับพนักงานองค์กร)
3. **Two-Way Reconciliation & Ghost Account Governance:** ตรวจจับบัญชีผี (บัญชีที่ปิดใน AD แต่ยัง Active ในระบบลูก), ระบบข้อยกเว้น (Approved Exceptions), และสิทธิ์ล็อคจากศูนย์กลาง (`CIAM Authority Lock`)
4. **1-Click Instant Offboarding:** ระงับสิทธิ์ผู้ใช้ข้ามระบบในคลิกเดียว พร้อมออกรหัสรับรอง `CERT-YYYYMMDD-XXXXXX` และบันทึก Audit Trail + Client IP
5. **Hybrid Operations Monitoring & Alerting:** แจ้งเตือนสถานะ AD Gateway, SAP B1 Service Layer, Ghost Account Daily Digest ผ่าน Telegram, Email (SMTP), In-App Inbox และ PWA Web Push (VAPID)

---

## 2. แผนภาพสถาปัตยกรรมระบบ (System Topology Diagram)

```mermaid
flowchart TD
    USER["พนักงาน / ผู้ดูแลระบบ (Browser / PWA)"] -->|"HTTPS 443"| TRAEFIK["Traefik Reverse Proxy"]

    subgraph CIAM_STACK["Central IAM Docker Stack"]
        TRAEFIK -->|"Web UI Routes"| WEB["Frontend Next.js 16 (Port 3000)"]
        TRAEFIK -->|"/api /oauth /.well-known /mcp"| API["Backend FastAPI (Port 8001)"]
        WEB -->|"Internal Proxy /api/v1"| API
        API -->|"SQLAlchemy + psycopg"| PG[("PostgreSQL 16 (Port 5432/5435)")]
        API -->|"Background Loop"| SCHED["Async Scheduler (AD / SAP / Sync / Digest)"]
    end

    subgraph INTERNAL_NET["Corporate Network / VPN / Gateway"]
        API -->|"HTTP REST / Failover Cluster"| ADGW["AD Sync Agent Gateway (Port 3100)"]
        ADGW -->|"LDAPS / AD Auth"| DC[("Windows Active Directory")]
        API -->|"Proxy API"| PFS["pfSense HO & FAC"]
        API -->|"Dynamic .rdp"| RDP["WA-RDT2 Remote Desktop"]
    end

    subgraph SPOKES["Connected Spoke & Cloud Systems"]
        API -->|"Mode A: REST M2M + OIDC"| MODEA["Cloud Spoke Apps (IRM, QMS, QOL, PettyCash, APEX)"]
        MODEC["On-Prem Spoke (MTPulse / WMS)"] -->|"Mode C: Outbound Heartbeat + Command Pull"| API
        API -->|"OData Service Layer"| SAP["SAP Business One (/b1s/v2)"]
        API -->|"Microsoft Graph API"| M365["Microsoft 365 / Entra ID"]
    end

    subgraph ALERTS["Alerting & AI Channels"]
        SCHED -->|"Bot API"| TG["Telegram Alerts"]
        SCHED -->|"SMTP"| MAIL["Daily Email Digest"]
        SCHED -->|"RFC 8291/8292"| PUSH["Web Push Service Worker"]
        API -->|"LLM + MCP Tools"| AI["AI Copilot & Remote MCP"]
    end
```

---

## 3. เทคโนโลยีและพอร์ตมาตรฐาน (Tech Stack & Service Ports)

| Component | Technology | Container / Service | Port (Dev / Docker) | หมายเหตุ |
| :--- | :--- | :--- | :---: | :--- |
| **Frontend Web App** | Next.js 16 + React 19 + Tailwind CSS v4 | `web` (`ciam-web`) | `3000` | Single Front Door (`/login`), Portal (`/portal`), Admin Console |
| **Backend API Core** | Python 3.12 + FastAPI + Uvicorn | `api` (`ciam-api`) | `8001` | ใช้ Port `8001` (หลีกเลี่ยง Port `8000` ที่ระบบอื่นใช้อยู่) |
| **Primary Database** | PostgreSQL 16 Alpine | `postgres` (`ciam-postgres`) | `5435` (Local) / `5432` (Docker) | เก็บ Identities, Apps, Mappings, Audit Logs, Settings |
| **AD Sync Gateway** | Internal Windows Service | External Gateway | `3100` | รองรับ Multi-Channel Failover Cluster |
| **OIDC Keys Storage** | RSA-2048 Private/Public PEM | Volume `/app/keys` | — | ใช้เซ็น RS256 `id_token` / `access_token` และเปิด `jwks.json` |

---

## 4. โหมดการเชื่อมต่อระบบลูกและ Direct Infrastructure

| ประเภทระบบ | รูปแบบการเชื่อมต่อ | ตัวอย่างระบบ | กฎการซิงก์และสถานะ |
| :--- | :--- | :--- | :--- |
| **Mode A (Cloud Two-Way)** | OIDC PKCE + Inbound REST M2M (`Group A, B, C`) | IRM, QMS, QOL, PettyCash, APEX | รองรับ `PENDING_PROVISION`, Live Ping, Full Sync, 1-Click Offboard |
| **Mode B (On-Prem SSO-Only)** | OIDC PKCE (`Group A, B`) | ระบบภายในที่ไม่เปิด Inbound | ใช้ JIT Provisioning เมื่อผู้ใช้ล็อกอินครั้งแรกผ่าน Portal |
| **Mode C (Outbound Agent)** | OIDC PKCE + Outbound Heartbeat (`Group A, B, D`) | MTPulse (โรงงาน/On-Prem) | ยิง Outbound `/api/v1/agent/heartbeat` ทุก 120 วินาที ดึงคำสั่งจาก Queue |
| **Direct Infra Connectors** | Direct Sync (ไม่ใช่ SSO Provisionable) | `ad`, `sap_b1`, `m365`, `pfsense_ho`, `pfsense_fac`, `wa_rdt2` | อ่าน/ซิงก์ Inventory ตรง **ห้ามแสดงสถานะ `PENDING_PROVISION` (`WAIT`)** |

---

## 5. ความมั่นคงปลอดภัยระดับโครงสร้าง (Security Controls)

- **Zero `.env` Secret Exposure in Blueprint:** เอกสารพิมพ์เขียวต้องอ้างอิงเฉพาะชื่อโครงสร้างหรือชื่อตัวแปรคอนฟิก ห้ามใส่รหัสผ่าน, Secret Key, Token หรือ API Key จริง
- **3-Layer In-App Bot Defense (`bot_defense.py`):** IP Sliding-Window Rate Limit (10 req/60s) + Decoy Honeypot (`corporate_fax`, `security_honey`) + Server-Signed HMAC Timing Challenge
- **Zero-Trust VPN Policy (`network_service.py`):** บังคับตรวจสอบ Client IP เทียบ Corporate CIDRs สำหรับแอปที่ตั้งค่า `VPN_ONLY` (`HIDE` / `LOCK_WITH_BANNER`)
- **Push-Only Service Worker (`sw.js`):** แยก PWA Push Notifications ออกจาก Caching ของ `/api/*`, `/oauth/*`, `/login` เพื่อความปลอดภัยของ OIDC PKCE
- **Admin-Only Settings & Centralized SIEM Logging (`v2.20.0`):** สงวนเมนู/API ตั้งค่าระบบทั้งหมดเฉพาะ `SUPER_ADMIN` และ `ADMIN` (`require_system_admin`), ใช้รหัสเหตุการณ์ตัวเลขอิง Microsoft Windows Security Event IDs (`audit_events.py`), รับ Log รวมศูนย์จากระบบลูกผ่าน `POST /api/v1/logs/ingest` และ Mode C Heartbeat `logs[]`, และส่งต่อ Log แบบ Non-blocking ไปยัง External SIEM ด้วย Syslog RFC 5424 (UDP/TCP/TLS), CEF, ECS 8.11 JSON และ Splunk HEC (`siem_forwarder.py`)
- **HumanSoft Open API Shadow Read-Only HR Sync (Sprint 91):** เชื่อมต่อสิทธิ์ `employee:read:basic` เฉพาะ 2 GET APIs (`PROD`/`UAT` domain allowlist) เข้ารหัส Subscription Key ด้วย Fernet ฝั่ง Server ตั้งค่าได้เฉพาะ `SUPER_ADMIN` / `ADMIN` ใน `/settings#humansoft-sync` เก็บแยกในตาราง `hr_employee_snapshots` และ **ไม่สั่ง Disable บัญชี AD/Spoke หรือสร้างบัญชีพนักงานใหม่อัตโนมัติ** (แจ้งเตือนและรอ IT กดยืนยันใน `/offboarding?tab=hr`)
- **Read-Only File Share Access Governance (Sprint 92):** ติดตามสิทธิ์การเข้าถึงโฟลเดอร์บน On-Premise File Server `\\wa-files` ความลึก 2 ระดับ (Level 1 / Level 2) ผ่าน PowerShell Agent (`scripts/file-share-agent/Invoke-CiamFileShareSync.ps1`) ที่ทำงานแบบ **Read-Only 100%** (ใช้ `Get-SmbShare`, `Get-Acl`, `Get-ADGroupMember` เท่านั้น ไม่มีสิทธิ์/ไม่มีคิวเขียนกลับหรือแก้ไข ACL อัตโนมัติ) ส่ง Snapshot ผ่าน HTTPS 443 พร้อม API Key (`X-FileShare-API-Key`, เข้ารหัส Fernet, `hmac.compare_digest`), ตรวจจับการเพิ่ม/เปลี่ยนระดับ/ถอดถอนสิทธิ์ (Direct ACE + AD Group), แสดงผลใน `/file-shares`, รายงานสรุป 24 ชม. ในอีเมล 07:00 น. และรองรับ Export Excel (`.xlsx`) / CSV รายบุคคลและรายโฟลเดอร์หลัก
- **Automated Encrypted Database Backup & On-Premise Off-Site Pull (Sprint 94):** สำรองข้อมูลฐานข้อมูล Central IAM (`pg_dump` / `logical_snapshot` / `sqlite_backup`) พร้อมตัวเลือกรวม OIDC RS256 keys (`*.pem`) และเข้ารหัส **AES-256-GCM + PBKDF2-HMAC-SHA256 (600,000 iterations)** จัดเก็บใน Docker Volume `ciam_backups` (`/app/backups`) รองรับดาวน์โหลดผ่านหน้า `/settings` (Admin-only) และดึงแบบ Pull-Only ผ่าน HTTPS 443 ลง On-Premise NAS/Server ด้วยสคริปต์ PowerShell (`Invoke-CiamBackupPull.ps1`) หรือ Linux Bash (`pull-ciam-backup.sh`) พร้อมตรวจ SHA-256, Retention Pruning, แจ้งเตือน Telegram/Web Push และสคริปต์ถอดรหัส Offline (`decrypt_ciam_backup.py`)
