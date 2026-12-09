# Window Asia Enterprise Dev Starter Kit (Spoke Spec v2.17.0)

ชุดมาตรฐานกลางสำหรับทีมพัฒนา (Developer Teams) และ AI Coding Assistants ของ **บริษัท วินโดว์ เอเชีย จำกัด (มหาชน)** เพื่อให้ทุกระบบงานใหม่และระบบงานเดิมเชื่อมต่อกับ **Central IAM** และมีมาตรฐานความปลอดภัย + เอกสารพิมพ์เขียว (`docs/blueprint/`) เป็นไปในทิศทางเดียวกัน 100%

---

## 1. รายการไฟล์ในชุด Starter Kit

| ไฟล์ / โฟลเดอร์ | หน้าที่ | ใช้เมื่อไหร่ |
| :--- | :--- | :--- |
| `AGENTS_TEMPLATE.md` | กฎเหล็กบังคับ AI ประจำ Repo (Session Startup, No-Doc-No-Done, Zero Secrets, Zero `.env`) | วางเป็น `AGENTS.md` (หรือ `.cursorrules` / `CLAUDE.md`) ที่ Root ของ Repo **ทุกโปรเจกต์** |
| `GREENFIELD_PROMPT.md` | คำสั่งตั้งต้นให้ AI วางโครงระบบใหม่ตามมาตรฐานองค์กรตั้งแต่ Day 1 | ใช้กับ **โปรเจกต์ใหม่** ก่อนเริ่มเขียนโค้ด |
| `BROWNFIELD_AUDIT_PROMPT.md` | คำสั่งให้ AI สแกนโปรเจกต์เดิม สร้าง Blueprint และทำ Gap Analysis เทียบสเปก `v2.17.0` | ใช้กับ **โปรเจกต์ที่เริ่มทำไปแล้วบางส่วน / ทำเสร็จแล้ว** |
| `GO_LIVE_CHECKLIST.md` | เกณฑ์ตรวจรับมาตรฐานความปลอดภัยและเอกสารก่อนขึ้น Production | ใช้ตรวจก่อนขอเปิดสิทธิ์บน Central IAM Portal |
| `.github/PULL_REQUEST_TEMPLATE.md` | Checklist ประจำ Pull Request ป้องกันโค้ดและเอกสารไม่ตรงกัน | วางใน `.github/PULL_REQUEST_TEMPLATE.md` ของทุก Repo |
| `docs/blueprint/*.md` | โครงเอกสารพิมพ์เขียวระบบ 5 หมวด (Architecture, Flows, Functions, Data/API, ADRs) | คัดลอกโฟลเดอร์ `docs/` ไปวางที่ Root ของโปรเจกต์ |
| `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` | ข้อกำหนดมาตรฐานกลางฉบับเต็ม (`v2.17.0`) | ใช้อ้างอิง Contract API, Schema, Security และ Reference Code |

---

## 2. วิธีเริ่มต้นใช้งานภายใน 5 นาที

### กรณี A: โปรเจกต์ใหม่ (Greenfield Project)
1. คัดลอกไฟล์ในชุดนี้ไปวางที่ Root ของ Repository ใหม่:
   - เปลี่ยนชื่อ `AGENTS_TEMPLATE.md` → **`AGENTS.md`** (และสามารถลิงก์หรือคัดลอกเข้า `.cursorrules` / `CLAUDE.md` ได้)
   - คัดลอกโฟลเดอร์ `docs/blueprint/`, `.github/PULL_REQUEST_TEMPLATE.md` และ `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md`
2. เปิด AI Assistant ของทีม แล้วส่ง Prompt จาก **`GREENFIELD_PROMPT.md`** (ระบุ Tech Stack และ Mode การเชื่อมต่อ: Mode A / B / C)
3. ตรวจสอบให้ AI สร้างตาราง `system_settings`, `transaction_logs` (มี `ip_address`), OIDC SSO, Bot Defense (HMAC Challenge), Admin-Only Blueprint API/Page และเอกสาร `docs/blueprint/*.md` ตั้งแต่ Sprint แรก

### กรณี B: โปรเจกต์ที่ทำไปแล้วบางส่วน / ระบบเดิม (Brownfield Project)
1. คัดลอก `AGENTS_TEMPLATE.md` → **`AGENTS.md`**, โฟลเดอร์ `docs/blueprint/`, `.github/PULL_REQUEST_TEMPLATE.md` และ `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` ลงใน Repo เดิม
2. ส่ง Prompt จาก **`BROWNFIELD_AUDIT_PROMPT.md`** ให้ AI ทำงาน 2 เฟส:
   - **เฟส 1:** สแกนโค้ดที่มีอยู่จริง → สร้าง `docs/blueprint/*.md` + หน้า **System Blueprint (Admin Only)** ใน System Settings
   - **เฟส 2:** ออกรายงาน Gap Analysis เทียบกับสเปก `v2.17.0` (ยึดหลัก Architecture Equivalence หมวด 1.4 ไม่รื้อโครงสร้างเดิมเกินจำเป็น) แล้วทยอยอุดช่องโหว่ตามลำดับความสำคัญ

---

## 3. ข้อห้ามสำคัญด้านความปลอดภัย (ISO 27001)
- ❌ **ห้ามใส่ Secret Key, Client Secret, Password, API Key หรือ Token จริง** ลงใน `docs/blueprint/*.md`, `AGENTS.md`, หรือ Commit ลง Git เด็ดขาด
- ❌ **ห้าม Hardcode ค่าเชื่อมต่อ Central IAM ใน `.env` Production** — ต้องอ่านแบบ Dynamic จากตาราง `system_settings` เท่านั้น (Zero `.env` Dependency)
- ✅ **ทุก Transaction Log ต้องมี `ip_address`** (`X-Forwarded-For` IP แรกสุด หรือ `127.0.0.1 (SYSTEM)`)
