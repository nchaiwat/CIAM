## สรุปการเปลี่ยนแปลง (Summary)
<!-- อธิบายสั้นๆ ว่า PR นี้เพิ่มฟีเจอร์หรือแก้ไขปัญหาอะไร -->

## ประเภทของการเปลี่ยนแปลง (Type of Change)
- [ ] ฟีเจอร์ใหม่ (`feat`)
- [ ] แก้ไขบั๊ก (`fix`)
- [ ] ปรับปรุงโครงสร้าง / เอกสาร (`refactor` / `docs`)
- [ ] การเปลี่ยนแปลงด้านความปลอดภัย / Auth / SSO (`security`)

## เช็กลิสต์มาตรฐาน Window Asia (No Doc, No Done)
- [ ] **Blueprint Sync:** อัปเดตไฟล์ที่เกี่ยวข้องใน `docs/blueprint/*.md` ให้ตรงกับโค้ดที่แก้ไขแล้ว *(หากมีการเปลี่ยน API, DB Model, Service หรือ Flow)*
- [ ] **Zero Secrets:** ตรวจสอบแล้วว่าไม่มีรหัสผ่าน, Secret Key, API Key หรือ Token จริงในโค้ดหรือไฟล์ `docs/blueprint/*.md`
- [ ] **Zero `.env` Dependency:** การตั้งค่าใหม่ที่ต้องปรับหน้างานได้ เก็บใน `system_settings` แทนการ Hardcode ใน `.env`
- [ ] **Audit Trail IP:** Action สำคัญบันทึก Log พร้อม `ip_address` ไม่เป็น `NULL`
- [ ] **OWASP API Top 10 (2023):** ตรวจสิทธิ์ BOLA/BOPLA/BFLA, ไม่มี Dev Auth Bypass/Token ใน URL, มี Rate Limit/Payload Cap, SSRF Guard และปิด `/docs` บน Production แล้ว
- [ ] **Verification:** รัน Automated Tests และ Type-Check / Build ผ่าน 100% แล้ว

## ผลการทดสอบ (Verification Evidence)
- Backend Tests: `<!-- เช่น pytest: XX/XX passed -->`
- Frontend Type Check / Build: `<!-- เช่น npx tsc --noEmit: 0 errors -->`
