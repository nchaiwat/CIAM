# Brownfield Audit & Alignment Prompt — ปรับโปรเจกต์ที่มีอยู่แล้วให้ตรงมาตรฐาน (v2.20.0)

> **วิธีใช้:** สำหรับโปรเจกต์ที่ **เริ่มพัฒนาไปแล้วบางส่วนหรือขึ้น Production แล้ว** ให้วาง `AGENTS.md`, `docs/blueprint/`, และ `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` ลงใน Repo แล้วส่ง Prompt ด้านล่างให้ AI ทำงานเป็น 2 เฟสโดย**ไม่รื้อสถาปัตยกรรมเดิมที่ทำงานดีอยู่แล้ว**

---

```text
คุณกำลังตรวจสอบและยกระดับโปรเจกต์ที่มีอยู่แล้วในเครือ บริษัท วินโดว์ เอเชีย จำกัด (มหาชน)
ชื่อระบบ: [ระบุชื่อระบบ]
โหมดเป้าหมายกับ Central IAM: [Mode A | Mode B | Mode C]

กรุณาอ่าน `AGENTS.md` และ `SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md` (v2.20.0 — รวมถึงหลัก Architecture Equivalence หมวด 1.4) แล้วดำเนินการเป็น 2 เฟสอย่างระมัดระวัง:

=== เฟส 1: Reverse-Engineer สร้าง System Blueprint จากโค้ดจริง (ห้ามเปลี่ยน Logic ธุรกิจเดิม) ===
1. สแกน Codebase จริงทั้งหมด (Routes/Controllers, Services, Models/Migrations, Auth/SSO/Session, Frontend Pages, Background Jobs)
2. เขียนเอกสารพิมพ์เขียวความจริงลงใน `docs/blueprint/` ครบ 5 ไฟล์:
   - `01-architecture.md` (Tech Stack, Ports, Network Topology Mermaid diagram)
   - `02-business-flows.md` (Sequence/Flowchart Mermaid diagrams ของทุก Flow ที่มีอยู่จริง)
   - `03-functions-catalog.md` (ตารางสรุป API, Service, Function, Business Rule และไฟล์อ้างอิงจริง)
   - `04-data-and-api.md` (ER Diagram Mermaid ของตารางจริง และ RBAC Permission Matrix)
   - `05-decisions-and-gotchas.md` (ADRs, ข้อจำกัดที่พบในโค้ด และ Pre-Commit Checklist)
   * ข้อบังคับ: อ้างอิงเฉพาะชื่อไฟล์/ฟังก์ชัน/ตารางที่มีอยู่จริงในโค้ด ห้ามคาดเดา และห้ามใส่ Secret/Password/Token จริงลงในเอกสารเด็ดขาด *
3. เพิ่ม Admin-Only Blueprint Endpoint (`GET /api/v1/system/blueprint` + `/export` เฉพาะ Admin/Auditor, Role อื่นตอบ 403, บันทึก Audit Log + IP) และเพิ่มหน้า `System Blueprint` ในหน้า System Settings ของระบบ

=== เฟส 2: Gap Analysis เทียบมาตรฐาน Central IAM v2.20.0 (ยังไม่ต้องแก้จนกว่าจะอนุมัติ) ===
4. ตรวจสอบโค้ดปัจจุบันเทียบกับสเปก `v2.20.0` แล้วสรุปเป็นตาราง Gap Report (สถานะ: ผ่าน / ขาดบางส่วน / ยังไม่มี) ในหัวข้อต่อไปนี้:
   - [ ] Zero `.env` Dependency (`system_settings` table & UI)
   - [ ] OIDC PKCE + RS256 JWKS + RFC 9700 `/auth/start` + Step 0 Guard (HTTP 503 เมื่อปิด SSO/Break-Glass)
   - [ ] Entry-Origin-Aware Logout (ข้อ 5.3 / 10.6): Local กลับ `/login` ของ Spoke เท่านั้น, Direct SSO ➔ `full_logout=1` กลับ `/login` ของ Spoke, Portal Launch (`?launch=portal`) ➔ `return_to_portal=1` (ห้ามใช้ `else -> ciamPortalUrl` หรือเช็กจาก `ciam_enabled`/`ciam_sub`)
   - [ ] Directory Sync (`framework_version: "2.20.0"`, Least Privilege, Respect `CIAM_ADMIN` / Status Lock)
- [ ] **Admin-Only Settings & Centralized Logging (v2.20.0 หมวด K ข้อ 17):** เมนู/API ตั้งค่าสงวนสิทธิ์เฉพาะ `SUPER_ADMIN`/`ADMIN`, ส่ง Log อิง Windows Event IDs (`4624`, `4625`, `4634`, `4647`, `4719`, `4725`, `4740`, `5601`–`5603`) ไปยัง `POST /api/v1/logs/ingest` หรือ `logs[]` ใน Heartbeat แบบ Non-blocking
   - [ ] Audit Trail `transaction_logs` เก็บ `ip_address NOT NULL` ครบทุก Action
   - [ ] 3-Layer Bot Defense (ถ้ามีหน้า Login: Rate Limit, Honeypot, และตรวจสอบว่า Layer 3 ใช้ Server-Signed HMAC Challenge ไม่ใช่ client `Date.now()`)
   - [ ] Idle Timeout ตาม `ciam_idle_timeout_minutes` + Coordinated SSO Logout เฉพาะเซสชัน SSO (`full_logout=1&reason=idle_timeout` + `prompt=login`, ห้ามส่ง Local Login ไป CIAM) + Local Password 90-Day Policy (หมวด G/H)
   - [ ] OWASP API Security Top 10 (2023) หมวด J: BOLA/BOPLA/BFLA, ไม่มี Dev Auth Fallback, ไม่รับ `?token=`, Rate Limit + Payload Cap, SSRF Guard, ปิด `/docs`/`/openapi.json` บน Production, Strict CORS, และ API Inventory ใน `04-data-and-api.md`
5. เสนอแผนการแก้ไขทีละข้อ (เรียงตามความเสี่ยง) เพื่อให้ทีมตรวจสอบและยืนยันก่อนลงมือแก้โค้ดจริง
```
