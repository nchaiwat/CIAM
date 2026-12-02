from datetime import datetime, timezone
import io
import re
import zipfile
from pathlib import Path
from typing import Any, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException, Request, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_admin
from app.core.bot_defense import extract_client_ip
from app.core.database import get_db
from app.models.audit import IamAuditLog
from app.models.user import AdminUser
from app.schemas.application import CURRENT_SPOKE_FRAMEWORK_VERSION

router = APIRouter(prefix="/system/blueprint", tags=["System Blueprint"])

ALLOWED_BLUEPRINT_ROLES = {"SUPER_ADMIN", "ADMIN", "AUDITOR"}

SECTION_METADATA: Dict[str, Dict[str, Any]] = {
    "01-architecture.md": {
        "order": 1,
        "title": "01. สถาปัตยกรรมระบบ (System Architecture)",
        "subtitle": "ภาพรวมโครงสร้าง Stack, พอร์ตเชื่อมต่อ, โหมด Spoke A/B/C และมาตรการความปลอดภัย",
        "category": "Architecture",
    },
    "02-business-flows.md": {
        "order": 2,
        "title": "02. แผนผังการทำงานหลัก (Business & Security Flows)",
        "subtitle": "ลำดับขั้นตอน Login Challenge, OIDC PKCE Bounce, Two-Way Sync, Offboarding และ Alerting",
        "category": "Flows",
    },
    "03-functions-catalog.md": {
        "order": 3,
        "title": "03. สารบัญโมดูลและฟังก์ชัน (Functions Catalog)",
        "subtitle": "รายละเอียด API Routers, Core Services และ Connectors พร้อมหน้าที่และสิทธิ์เข้าถึง",
        "category": "Functions",
    },
    "04-data-and-api.md": {
        "order": 4,
        "title": "04. โครงสร้างข้อมูลและ RBAC (Data Model & API Matrix)",
        "subtitle": "ER Diagram ตาราง PostgreSQL หลัก ช่องทาง API และตารางสิทธิ์แยกตามบทบาท",
        "category": "Data & API",
    },
    "05-decisions-and-gotchas.md": {
        "order": 5,
        "title": "05. การตัดสินใจและข้อควรระวัง (ADRs & Gotchas)",
        "subtitle": "บันทึกการตัดสินใจเชิงสถาปัตยกรรม ข้อจำกัดพอร์ต และเช็กลิสต์ก่อนปิดงาน",
        "category": "Governance",
    },
}


def require_blueprint_admin(
    current_user: AdminUser = Depends(get_current_admin),
) -> AdminUser:
    """Enforce strict Admin / Auditor RBAC for System Blueprint inspection."""
    role = (current_user.role or "").strip().upper()
    if role not in ALLOWED_BLUEPRINT_ROLES:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="การเข้าถึงถูกปฏิเสธ: เฉพาะผู้ดูแลระบบ (Admin / Auditor) เท่านั้นที่สามารถเข้าดู System Blueprint ได้",
        )
    return current_user


def _resolve_existing_path(relative_parts: List[str], expect_dir: bool = True) -> Optional[Path]:
    """Locate a repository directory or file safely across Docker and local workspace layouts."""
    current_file = Path(__file__).resolve()
    backend_root = current_file.parents[3]   # .../backend
    repo_root = current_file.parents[4] if len(current_file.parents) > 4 else backend_root
    candidates = [
        Path("/app").joinpath(*relative_parts),
        repo_root.joinpath(*relative_parts),
        backend_root.joinpath(*relative_parts),
        Path.cwd().joinpath(*relative_parts),
    ]
    for candidate in candidates:
        if expect_dir and candidate.exists() and candidate.is_dir():
            return candidate.resolve()
        if not expect_dir and candidate.exists() and candidate.is_file():
            return candidate.resolve()
    return None


def _resolve_blueprint_dir() -> Optional[Path]:
    """Locate docs/blueprint directory safely across Docker and local workspace layouts."""
    return _resolve_existing_path(["docs", "blueprint"], expect_dir=True)


def _resolve_starter_kit_dir() -> Optional[Path]:
    """Locate starter-kit directory safely across Docker and local workspace layouts."""
    return _resolve_existing_path(["starter-kit"], expect_dir=True)


def _resolve_spoke_spec_file() -> Optional[Path]:
    """Locate SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md safely."""
    return _resolve_existing_path(["SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md"], expect_dir=False)


STARTER_KIT_METADATA: Dict[str, Dict[str, Any]] = {
    "README.md": {
        "order": 1,
        "title": "README — คู่มือเริ่มต้นใช้งาน (Greenfield & Brownfield)",
        "category": "Overview",
        "description": "คู่มือใช้งาน 5 นาทีสำหรับทั้งโปรเจกต์ใหม่และโปรเจกต์เดิม",
    },
    "AGENTS_TEMPLATE.md": {
        "order": 2,
        "title": "AGENTS.md Template (กฎเหล็ก AI ประจำ Repo)",
        "category": "AI Rules",
        "description": "วางเป็น AGENTS.md / .cursorrules ที่ Root ของทุก Repo เพื่อคุม No-Doc-No-Done",
    },
    "GREENFIELD_PROMPT.md": {
        "order": 3,
        "title": "Greenfield Prompt (โปรเจกต์ใหม่)",
        "category": "Prompts",
        "description": "Prompt ตั้งต้นให้ AI วางโครงระบบใหม่ตรงมาตรฐานองค์กรตั้งแต่วันแรก",
    },
    "BROWNFIELD_AUDIT_PROMPT.md": {
        "order": 4,
        "title": "Brownfield Audit Prompt (โปรเจกต์เดิม / ทำค้างอยู่)",
        "category": "Prompts",
        "description": "Prompt ให้ AI สแกนสร้าง Blueprint และออกตาราง Gap Report โดยไม่รื้อระบบเดิม",
    },
    "GO_LIVE_CHECKLIST.md": {
        "order": 5,
        "title": "Go-Live & Compliance Checklist",
        "category": "Governance",
        "description": "เกณฑ์ตรวจรับก่อนเปิดใช้งานจริงบน Central IAM Portal",
    },
    ".github/PULL_REQUEST_TEMPLATE.md": {
        "order": 6,
        "title": "GitHub Pull Request Template",
        "category": "Governance",
        "description": "Checklist บังคับก่อน Merge PR (Blueprint Sync + Zero Secrets + Tests)",
    },
}


def _load_starter_kit_files() -> List[Dict[str, Any]]:
    """Read and sort all files inside starter-kit/ with path containment protection."""
    kit_dir = _resolve_starter_kit_dir()
    if kit_dir is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ไม่พบโฟลเดอร์ชุดมาตรฐานนักพัฒนา (starter-kit)",
        )

    files: List[Dict[str, Any]] = []
    for idx, file_path in enumerate(sorted(kit_dir.rglob("*"), key=lambda p: p.as_posix().lower()), start=1):
        if not file_path.is_file():
            continue
        resolved = file_path.resolve()
        if kit_dir not in resolved.parents:
            continue

        rel_path = resolved.relative_to(kit_dir).as_posix()
        content = resolved.read_text(encoding="utf-8")
        meta = STARTER_KIT_METADATA.get(rel_path, {})
        order = meta.get("order") or (100 + idx)
        title = meta.get("title") or _extract_heading(content, rel_path)
        category = meta.get("category") or ("Blueprint Template" if rel_path.startswith("docs/blueprint/") else "Template")
        description = meta.get("description") or f"เทมเพลตมาตรฐาน: {rel_path}"

        files.append({
            "path": rel_path,
            "filename": resolved.name,
            "order": order,
            "title": title,
            "category": category,
            "description": description,
            "content": content,
            "size_bytes": len(content.encode("utf-8")),
        })

    files.sort(key=lambda item: (item["order"], item["path"]))
    if not files:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ไม่พบไฟล์เทมเพลตในโฟลเดอร์ starter-kit",
        )
    return files


def _extract_heading(content: str, fallback: str) -> str:
    """Extract first Markdown H1 heading as fallback title."""
    for line in content.splitlines():
        stripped = line.strip()
        if stripped.startswith("# "):
            return stripped[2:].strip()
    return fallback


def _load_blueprint_sections() -> List[Dict[str, Any]]:
    """Read and sort Markdown blueprint documents safely from docs/blueprint."""
    bp_dir = _resolve_blueprint_dir()
    if bp_dir is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ไม่พบโฟลเดอร์เอกสารพิมพ์เขียวระบบ (docs/blueprint)",
        )

    sections: List[Dict[str, Any]] = []
    md_files = sorted(bp_dir.glob("*.md"), key=lambda p: p.name.lower())

    for idx, file_path in enumerate(md_files, start=1):
        resolved = file_path.resolve()
        # Path containment guard against symlink / traversal escapes
        if bp_dir not in resolved.parents:
            continue

        content = resolved.read_text(encoding="utf-8")
        stat = resolved.stat()
        updated_iso = datetime.fromtimestamp(stat.st_mtime, tz=timezone.utc).isoformat()
        meta = SECTION_METADATA.get(resolved.name, {})
        section_id = re.sub(r"[^a-z0-9\-_]", "-", resolved.stem.lower())
        title = meta.get("title") or _extract_heading(content, resolved.stem)
        subtitle = meta.get("subtitle") or "เอกสารรายละเอียดระบบ (Docs-as-Code)"
        category = meta.get("category") or "Documentation"
        order = meta.get("order") or (100 + idx)

        sections.append({
            "id": section_id,
            "order": order,
            "filename": resolved.name,
            "title": title,
            "subtitle": subtitle,
            "category": category,
            "content": content,
            "updated_at": updated_iso,
            "size_bytes": len(content.encode("utf-8")),
            "line_count": len(content.splitlines()),
            "has_mermaid": "```mermaid" in content,
        })

    sections.sort(key=lambda item: (item["order"], item["filename"]))
    if not sections:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="ไม่พบไฟล์เอกสาร Markdown ใน docs/blueprint",
        )
    return sections


@router.get("")
def get_system_blueprint(
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_blueprint_admin),
):
    """Return structured System Blueprint documentation for Admins and Auditors."""
    sections = _load_blueprint_sections()
    latest_ts = max(s["updated_at"] for s in sections)
    client_ip = extract_client_ip(request)

    db.add(
        IamAuditLog(
            actor_username=f"admin:{current_user.username}",
            action_type="VIEW_SYSTEM_BLUEPRINT",
            target_username="SYSTEM_BLUEPRINT",
            execution_mode="GOVERNANCE",
            ip_address=client_ip,
            status="SUCCESS",
            reason="Administrator inspected System Blueprint documentation",
            details=f"Sections loaded: {len(sections)}, Role: {current_user.role}",
        )
    )
    db.commit()

    return {
        "app_name": "Central IAM",
        "app_code": "central_iam",
        "framework_version": CURRENT_SPOKE_FRAMEWORK_VERSION,
        "total_sections": len(sections),
        "last_updated_at": latest_ts,
        "viewer_username": current_user.username,
        "viewer_role": current_user.role,
        "sections": sections,
    }


@router.get("/export")
def export_system_blueprint(
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_blueprint_admin),
):
    """Export combined System Blueprint documentation as a single Markdown file."""
    sections = _load_blueprint_sections()
    client_ip = extract_client_ip(request)
    today_tag = datetime.now(timezone.utc).strftime("%Y%m%d")
    generated_at = datetime.now(timezone.utc).isoformat()

    parts = [
        "# Central IAM — System Application Blueprint (Combined Export)\n",
        f"> **Framework Version:** v{CURRENT_SPOKE_FRAMEWORK_VERSION}  ",
        f"> **Exported At (UTC):** {generated_at}  ",
        f"> **Exported By:** {current_user.username} ({current_user.role})  \n",
        "---\n",
    ]
    for sec in sections:
        parts.append(sec["content"].rstrip())
        parts.append("\n\n---\n")

    combined_md = "\n".join(parts)

    db.add(
        IamAuditLog(
            actor_username=f"admin:{current_user.username}",
            action_type="EXPORT_SYSTEM_BLUEPRINT",
            target_username="SYSTEM_BLUEPRINT",
            execution_mode="GOVERNANCE",
            ip_address=client_ip,
            status="SUCCESS",
            reason="Administrator exported combined System Blueprint Markdown",
            details=f"Sections exported: {len(sections)}, Bytes: {len(combined_md.encode('utf-8'))}",
        )
    )
    db.commit()

    return Response(
        content=combined_md,
        media_type="text/markdown; charset=utf-8",
        headers={
            "Content-Disposition": f'attachment; filename="CIAM_SYSTEM_BLUEPRINT_{today_tag}.md"',
            "Cache-Control": "no-store",
        },
    )


@router.get("/starter-kit")
def get_dev_starter_kit_manifest(
    current_user: AdminUser = Depends(require_blueprint_admin),
):
    """Return Window Asia Enterprise Dev Starter Kit manifest and templates for Admins."""
    files = _load_starter_kit_files()
    return {
        "kit_name": "Window Asia Enterprise Dev Starter Kit",
        "version": CURRENT_SPOKE_FRAMEWORK_VERSION,
        "total_files": len(files),
        "viewer_username": current_user.username,
        "files": files,
    }


@router.get("/starter-kit/download")
def download_dev_starter_kit_zip(
    request: Request,
    db: Session = Depends(get_db),
    current_user: AdminUser = Depends(require_blueprint_admin),
):
    """Package the full Window Asia Enterprise Dev Starter Kit + Spoke Spec as a downloadable ZIP."""
    files = _load_starter_kit_files()
    spec_path = _resolve_spoke_spec_file()
    client_ip = extract_client_ip(request)

    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as zf:
        root_folder = "windowasia-dev-starter-kit"
        for item in files:
            zf.writestr(f"{root_folder}/{item['path']}", item["content"].encode("utf-8"))
        if spec_path is not None:
            zf.writestr(
                f"{root_folder}/SPOKE_ENTERPRISE_INTEGRATION_SPECIFICATION.md",
                spec_path.read_bytes(),
            )

    zip_bytes = buf.getvalue()

    db.add(
        IamAuditLog(
            actor_username=f"admin:{current_user.username}",
            action_type="EXPORT_STARTER_KIT",
            target_username="DEV_STARTER_KIT",
            execution_mode="GOVERNANCE",
            ip_address=client_ip,
            status="SUCCESS",
            reason="Administrator downloaded Enterprise Dev Starter Kit ZIP",
            details=f"Files packaged: {len(files) + (1 if spec_path else 0)}, Bytes: {len(zip_bytes)}",
        )
    )
    db.commit()

    return Response(
        content=zip_bytes,
        media_type="application/zip",
        headers={
            "Content-Disposition": (
                f'attachment; filename="WindowAsia_Enterprise_Dev_Starter_Kit_v{CURRENT_SPOKE_FRAMEWORK_VERSION}.zip"'
            ),
            "Cache-Control": "no-store",
        },
    )
