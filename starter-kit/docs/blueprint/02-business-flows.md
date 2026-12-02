# 02. แผนผังการทำงานหลัก (Core Business & Security Flows)

---

## 1. การเข้าสู่ระบบผ่าน Central IAM SSO (OIDC PKCE Flow)

```mermaid
sequenceDiagram
    autonumber
    actor U as พนักงาน
    participant APP as Spoke App (/auth/start & /callback)
    participant CIAM as Central IAM (/oauth/authorize & /token)

    U->>APP: เปิดระบบหรือคลิกจาก CIAM Portal
    APP->>APP: สร้าง PKCE (code_verifier, code_challenge) + state
    APP->>CIAM: Redirect -> /oauth/authorize
    CIAM-->>APP: Redirect กลับ Callback (?code=...&state=...)
    Note over APP: Step 0 Guard: ตรวจ ciam_sso_enabled & break_glass
    APP->>CIAM: POST /api/v1/oauth/token (แลก RS256 Token)
    CIAM-->>APP: id_token + access_token
    APP->>APP: ตรวจสถานะ Active ใน DB ภายใน -> สร้าง Session
```

## 2. ลำดับการทำงานธุรกิจหลักของระบบ (Core Business Workflows)
<!-- เพิ่ม Mermaid flowchart / sequenceDiagram ของงานหลักในระบบ เช่น Approval, Sync, Webhook -->

```mermaid
flowchart LR
    START["จุดเริ่มต้น"] --> VALIDATE["ตรวจสอบสิทธิ์ & Input"]
    VALIDATE --> PROCESS["ประมวลผล Business Logic"]
    PROCESS --> LOG["บันทึก transaction_logs (พร้อม ip_address)"]
```
