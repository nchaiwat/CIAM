# 05. การตัดสินใจทางสถาปัตยกรรมและข้อควรระวัง (ADRs & Gotchas)

---

## 1. Architecture Decision Records (ADRs)

| ADR | หัวข้อการตัดสินใจ | เหตุผลและผลกระทบ |
| :--- | :--- | :--- |
| **ADR-01** | **Zero `.env` Dependency for Spoke Config** | เก็บคอนฟิกเชื่อมต่อ CIAM ใน `system_settings` เพื่อเปลี่ยนค่าและสลับ Break-Glass ได้ทันทีโดยไม่ต้อง Rebuild |
| **ADR-02** | **Docs-as-Code + Admin-Only Blueprint** | จัดเก็บพิมพ์เขียวใน `docs/blueprint/*.md` และเปิดหน้าตรวจสอบเฉพาะ Admin/Auditor เพื่อกัน Black-Box Codebase |

## 2. ข้อควรระวังสำคัญ (Developer Gotchas)
1. `[ระบุข้อจำกัดของฐานข้อมูล, Unique Constraint, Port, หรือ Reverse Proxy Header ของระบบนี้]`
2. `[ระบุสิ่งที่ห้ามแก้ไขโดยไม่ผ่านการทดสอบ]`

## 3. เช็กลิสต์ก่อน Commit (Pre-Commit Checklist)
- [ ] Unit/Integration Tests และ Type-Check ผ่าน 100%
- [ ] อัปเดต `docs/blueprint/*.md` ตรงกับโค้ดที่เปลี่ยนแล้ว (No Doc, No Done)
- [ ] ไม่มี Secret Key, Password หรือ Token จริงในโค้ดและเอกสาร
