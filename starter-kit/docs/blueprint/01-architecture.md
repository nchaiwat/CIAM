# 01. สถาปัตยกรรมระบบ (System Architecture & Topology)

> **ชื่อระบบ:** `[ระบุชื่อระบบและ App Code]`  
> **โหมดเชื่อมต่อ Central IAM:** `[Mode A / Mode B / Mode C]`  
> **Framework Spec Version:** `2.17.0`

---

## 1. วัตถุประสงค์และขอบเขตของระบบ (System Purpose)
- `[อธิบายหน้าที่หลักของระบบ และผู้ใช้งานกลุ่มเป้าหมาย]`

## 2. แผนภาพสถาปัตยกรรม (System Topology Diagram)

```mermaid
flowchart TD
    USER["ผู้ใช้งาน (Browser)"] -->|"HTTPS"| PROXY["Reverse Proxy / Nginx / Traefik"]
    PROXY --> WEB["Frontend Web App (Port: XXXX)"]
    PROXY --> API["Backend API (Port: YYYY)"]
    API --> DB[("Primary Database")]
    API -->|"OIDC PKCE + M2M / Agent"| CIAM["Central IAM (ciam.windowasia.com)"]
```

## 3. เทคโนโลยีและพอร์ตมาตรฐาน (Tech Stack & Ports)

| Component | Technology | Container / Service | Port | หมายเหตุ |
| :--- | :--- | :--- | :---: | :--- |
| **Frontend** | `[เช่น Next.js / React]` | `[service_name]` | `[3000]` | `[หมายเหตุ]` |
| **Backend** | `[เช่น FastAPI / Express]` | `[service_name]` | `[8000]` | `[หมายเหตุ]` |
| **Database** | `[เช่น PostgreSQL 16]` | `[db_service]` | `[5432]` | `[หมายเหตุ]` |

## 4. มาตรการความมั่นคงปลอดภัย (Security Controls)
- **Dynamic Configuration:** อ่านค่าจากตาราง `system_settings` (Zero `.env` Dependency)
- **SSO & Break-Glass:** OIDC PKCE + RS256 JWKS + Step 0 Guard
- **Audit Trail:** บันทึก `transaction_logs` พร้อม `ip_address NOT NULL`
- **Zero Secrets Rule:** ห้ามใส่ Secret Key, Password หรือ Token จริงลงในไฟล์นี้
