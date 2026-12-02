"use client";

import React, { useEffect, useMemo, useState } from "react";
import Link from "next/link";
import {
  ArrowLeft,
  BookOpen,
  Bot,
  Check,
  Copy,
  Download,
  FileCode2,
  GitBranch,
  Layers,
  Package,
  Printer,
  RefreshCw,
  Search,
  ShieldAlert,
  ShieldCheck,
  Sparkles,
  X,
} from "lucide-react";
import {
  BlueprintSection,
  ciamApi,
  StarterKitManifestResponse,
  SystemBlueprintResponse,
} from "@/lib/api";
import { formatDateTime } from "@/lib/date";
import BlueprintMarkdownViewer from "@/components/blueprint/BlueprintMarkdownViewer";

const ALLOWED_ROLES = new Set(["SUPER_ADMIN", "ADMIN", "AUDITOR"]);

const STANDARD_AGENTS_MD_SNIPPET = `# Window Asia AI Coding & Application Blueprint Rules (AGENTS.md)

## 1. Session Startup Protocol (บังคับทุกครั้งที่เริ่มงาน)
ก่อนตอบคำถามหรือแก้ไขโค้ด AI Agent ต้องอ่านไฟล์เหล่านี้โดยอัตโนมัติ:
1. docs/blueprint/01-architecture.md
2. docs/blueprint/02-business-flows.md
3. docs/blueprint/03-functions-catalog.md
4. docs/blueprint/04-data-and-api.md
5. docs/blueprint/05-decisions-and-gotchas.md

## 2. No Doc, No Done (บังคับก่อน Commit ทุกครั้ง)
เมื่อมีการเพิ่ม/แก้ไข API Route, Database Model, Business Flow, SSO/RBAC หรือ Service สำคัญ:
- ต้องอัปเดตไฟล์ที่เกี่ยวข้องใน docs/blueprint/*.md ให้ตรงกับโค้ดจริง 100%
- ห้ามใส่ Secret Key, Password, Token หรือ Connection String จริงลงใน docs/blueprint/ เด็ดขาด
- ต้องผ่าน Unit Test และ Type Check ก่อน git commit & git push`;

const BLUEPRINT_GENERATOR_PROMPT = `กรุณาสแกน Codebase ของระบบนี้ทั้งหมด (Routers, Controllers, Services, Models, Database Schema, Auth/SSO/RBAC และ UI หลัก) แล้วสร้างชุดเอกสาร Application Blueprint มาตรฐาน Window Asia ในโฟลเดอร์ docs/blueprint/ จำนวน 5 ไฟล์:
1. docs/blueprint/01-architecture.md (Tech Stack, Ports, System Topology Mermaid diagram)
2. docs/blueprint/02-business-flows.md (Sequence / Flowchart Mermaid diagrams ของทุก Flow หลัก)
3. docs/blueprint/03-functions-catalog.md (ตารางสรุป Module, API, Function, Input/Output, Business Rule)
4. docs/blueprint/04-data-and-api.md (ER Diagram Mermaid ของฐานข้อมูล และ RBAC Permission Matrix)
5. docs/blueprint/05-decisions-and-gotchas.md (ADRs, ข้อจำกัด, Checklist ก่อน Deploy)

ข้อบังคับสำคัญ:
- อ้างอิงเฉพาะชื่อไฟล์ ฟังก์ชัน ตาราง และ Flow ที่มีอยู่จริงในโค้ดเท่านั้น ห้ามเดา
- ห้ามใส่รหัสผ่าน, API Key, Secret หรือ Token จริงในเอกสารเด็ดขาด
- จากนั้นสร้าง Admin-only API GET /api/v1/system/blueprint และหน้า System Blueprint ในหน้า System Settings เพื่อให้อ่านและ Export .md ได้ทันที`;

export default function SystemBlueprintPage() {
  const [roleAllowed, setRoleAllowed] = useState<boolean | null>(null);
  const [currentRole, setCurrentRole] = useState<string>("");
  const [loading, setLoading] = useState(true);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);
  const [blueprint, setBlueprint] = useState<SystemBlueprintResponse | null>(null);
  const [activeId, setActiveId] = useState<string>("");
  const [searchQuery, setSearchQuery] = useState("");
  const [exporting, setExporting] = useState(false);
  const [downloadingStarterKit, setDownloadingStarterKit] = useState(false);
  const [showAiGuideModal, setShowAiGuideModal] = useState(false);
  const [starterKit, setStarterKit] = useState<StarterKitManifestResponse | null>(null);
  const [starterKitLoading, setStarterKitLoading] = useState(false);
  const [activeKitPath, setActiveKitPath] = useState<string>("AGENTS_TEMPLATE.md");
  const [copiedKey, setCopiedKey] = useState<string | null>(null);

  const loadBlueprint = async () => {
    try {
      setLoading(true);
      setErrorMsg(null);
      const data = await ciamApi.getSystemBlueprint();
      setBlueprint(data);
      if (data.sections.length > 0) {
        setActiveId((prev) =>
          prev && data.sections.some((s) => s.id === prev) ? prev : data.sections[0].id
        );
      }
    } catch (err: any) {
      setErrorMsg(err?.message || "ไม่สามารถโหลดข้อมูล System Blueprint ได้");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    try {
      const raw = localStorage.getItem("ciam_user");
      if (raw) {
        const parsed = JSON.parse(raw);
        const role = String(parsed?.role || "").toUpperCase();
        setCurrentRole(role);
        if (!ALLOWED_ROLES.has(role)) {
          setRoleAllowed(false);
          setLoading(false);
          return;
        }
      }
    } catch {}
    setRoleAllowed(true);
    loadBlueprint();
  }, []);

  const filteredSections = useMemo<BlueprintSection[]>(() => {
    if (!blueprint) return [];
    const q = searchQuery.trim().toLowerCase();
    if (!q) return blueprint.sections;
    return blueprint.sections.filter(
      (sec) =>
        sec.title.toLowerCase().includes(q) ||
        sec.subtitle.toLowerCase().includes(q) ||
        sec.filename.toLowerCase().includes(q) ||
        sec.content.toLowerCase().includes(q)
    );
  }, [blueprint, searchQuery]);

  const activeSection = useMemo<BlueprintSection | null>(() => {
    if (!filteredSections.length) return null;
    return filteredSections.find((s) => s.id === activeId) || filteredSections[0];
  }, [filteredSections, activeId]);

  const triggerBlobDownload = (blob: Blob, filename: string) => {
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = filename;
    document.body.appendChild(a);
    a.click();
    a.remove();
    URL.revokeObjectURL(url);
  };

  const handleExportMarkdown = async () => {
    try {
      setExporting(true);
      const { blob, filename } = await ciamApi.downloadSystemBlueprint();
      triggerBlobDownload(blob, filename);
    } catch (err: any) {
      alert(`ส่งออกเอกสารไม่สำเร็จ: ${err?.message || err}`);
    } finally {
      setExporting(false);
    }
  };

  const handleDownloadStarterKit = async () => {
    try {
      setDownloadingStarterKit(true);
      const { blob, filename } = await ciamApi.downloadStarterKitZip();
      triggerBlobDownload(blob, filename);
    } catch (err: any) {
      alert(`ดาวน์โหลด Dev Starter Kit ไม่สำเร็จ: ${err?.message || err}`);
    } finally {
      setDownloadingStarterKit(false);
    }
  };

  const handleOpenAiGuideModal = async () => {
    setShowAiGuideModal(true);
    if (!starterKit && !starterKitLoading) {
      try {
        setStarterKitLoading(true);
        const manifest = await ciamApi.getStarterKitManifest();
        setStarterKit(manifest);
        if (manifest.files.length > 0) {
          const preferred = manifest.files.find((f) => f.path === "AGENTS_TEMPLATE.md") || manifest.files[0];
          setActiveKitPath(preferred.path);
        }
      } catch {
        // Fallback to embedded snippets if manifest fails
      } finally {
        setStarterKitLoading(false);
      }
    }
  };

  const handleCopySnippet = async (key: string, text: string) => {
    try {
      await navigator.clipboard.writeText(text);
      setCopiedKey(key);
      setTimeout(() => setCopiedKey(null), 2000);
    } catch {}
  };

  if (roleAllowed === false) {
    return (
      <div className="max-w-xl mx-auto mt-14 bg-white border border-rose-200 rounded-2xl p-8 text-center shadow-sm space-y-4">
        <div className="w-14 h-14 mx-auto rounded-2xl bg-rose-50 border border-rose-200 flex items-center justify-center text-rose-600">
          <ShieldAlert className="w-7 h-7" />
        </div>
        <h1 className="text-lg font-black text-slate-900">
          จำกัดสิทธิ์เฉพาะผู้ดูแลระบบ (Admin / Auditor Only)
        </h1>
        <p className="text-xs text-slate-600 leading-relaxed">
          บัญชีของคุณมีบทบาท <span className="font-mono font-bold text-rose-700">{currentRole || "UNKNOWN"}</span>{" "}
          ไม่ได้รับอนุญาตให้เข้าถึงเอกสารพิมพ์เขียวสถาปัตยกรรมระบบ (System Blueprint)
        </p>
        <div className="pt-2">
          <Link
            href="/settings"
            className="inline-flex items-center gap-1.5 px-4 py-2 rounded-xl bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold"
          >
            <ArrowLeft className="w-3.5 h-3.5" />
            <span>กลับหน้าตั้งค่าระบบ</span>
          </Link>
        </div>
      </div>
    );
  }

  return (
    <div className="space-y-5 max-w-7xl mx-auto pb-16">
      {/* Top Breadcrumb & Header */}
      <div className="flex flex-col lg:flex-row lg:items-center lg:justify-between gap-4 pb-3 border-b border-slate-200 print:border-none">
        <div className="space-y-1.5">
          <div className="flex items-center gap-2 text-xs text-slate-500 font-semibold print:hidden">
            <Link
              href="/settings"
              className="inline-flex items-center gap-1 text-blue-600 hover:text-blue-800 hover:underline"
            >
              <ArrowLeft className="w-3.5 h-3.5" />
              <span>ตั้งค่าระบบ (System Settings)</span>
            </Link>
            <span>/</span>
            <span className="text-slate-700">System Blueprint</span>
          </div>

          <div className="flex items-center gap-3">
            <div className="w-10 h-10 rounded-xl bg-gradient-to-br from-indigo-600 to-blue-700 flex items-center justify-center text-white shadow-sm shrink-0">
              <Layers className="w-5 h-5" />
            </div>
            <div>
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-xl font-black text-slate-900 tracking-tight">
                  พิมพ์เขียวและสถาปัตยกรรมระบบ (System Blueprint)
                </h1>
                <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-indigo-50 border border-indigo-200 text-indigo-700 text-[10px] font-extrabold uppercase tracking-wide">
                  <ShieldCheck className="w-3 h-3" />
                  Admin / Auditor Only
                </span>
                {blueprint && (
                  <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full bg-emerald-50 border border-emerald-200 text-emerald-700 text-[10px] font-bold">
                    Spec v{blueprint.framework_version}
                  </span>
                )}
              </div>
              <p className="text-xs text-slate-500 font-medium mt-0.5">
                แหล่งข้อมูลเดียวจาก Git (Docs-as-Code: <code className="text-slate-700">docs/blueprint/*.md</code>)
                {blueprint?.last_updated_at && (
                  <> • อัปเดตล่าสุด: <strong className="text-slate-700">{formatDateTime(blueprint.last_updated_at)}</strong></>
                )}
              </p>
            </div>
          </div>
        </div>

        {/* Action Bar */}
        <div className="flex flex-wrap items-center gap-2 print:hidden">
          <button
            type="button"
            onClick={handleOpenAiGuideModal}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-violet-50 border border-violet-200 hover:bg-violet-100 text-violet-800 text-xs font-bold transition cursor-pointer"
          >
            <Bot className="w-3.5 h-3.5" />
            <span>คู่มือ &amp; Starter Kit ทีม Dev</span>
          </button>

          <button
            type="button"
            onClick={handleDownloadStarterKit}
            disabled={downloadingStarterKit}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-emerald-50 border border-emerald-200 hover:bg-emerald-100 text-emerald-800 text-xs font-bold transition cursor-pointer disabled:opacity-50"
          >
            <Package className="w-3.5 h-3.5" />
            <span>{downloadingStarterKit ? "กำลังแพ็ก..." : "ดาวน์โหลด Dev Starter Kit (.zip)"}</span>
          </button>

          <button
            type="button"
            onClick={loadBlueprint}
            disabled={loading}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-bold shadow-2xs transition cursor-pointer disabled:opacity-50"
          >
            <RefreshCw className={`w-3.5 h-3.5 ${loading ? "animate-spin" : ""}`} />
            <span>รีเฟรช</span>
          </button>

          <button
            type="button"
            onClick={() => window.print()}
            disabled={!blueprint}
            className="inline-flex items-center gap-1.5 px-3 py-2 rounded-lg bg-white border border-slate-300 hover:bg-slate-50 text-slate-700 text-xs font-bold shadow-2xs transition cursor-pointer disabled:opacity-50"
          >
            <Printer className="w-3.5 h-3.5" />
            <span>พิมพ์ / PDF</span>
          </button>

          <button
            type="button"
            onClick={handleExportMarkdown}
            disabled={exporting || !blueprint}
            className="inline-flex items-center gap-1.5 px-3.5 py-2 rounded-lg bg-blue-600 hover:bg-blue-700 text-white text-xs font-bold shadow-xs transition cursor-pointer disabled:opacity-50"
          >
            <Download className="w-3.5 h-3.5" />
            <span>{exporting ? "กำลังส่งออก..." : "Export .md รวม"}</span>
          </button>
        </div>
      </div>

      {errorMsg && (
        <div className="bg-rose-50 border border-rose-200 rounded-xl p-4 text-xs text-rose-700 font-semibold flex items-center justify-between gap-3">
          <span>{errorMsg}</span>
          <button
            type="button"
            onClick={loadBlueprint}
            className="px-3 py-1 rounded-lg bg-rose-600 text-white font-bold hover:bg-rose-700 cursor-pointer"
          >
            ลองใหม่
          </button>
        </div>
      )}

      {loading && !blueprint ? (
        <div className="bg-white rounded-xl border border-slate-200 p-12 text-center space-y-3">
          <RefreshCw className="w-7 h-7 text-blue-600 animate-spin mx-auto" />
          <p className="text-xs font-semibold text-slate-500">กำลังโหลดเอกสารพิมพ์เขียวระบบ...</p>
        </div>
      ) : blueprint ? (
        <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-start">
          {/* Left Navigation / TOC */}
          <aside className="lg:col-span-4 xl:col-span-3 space-y-3 lg:sticky lg:top-16 print:hidden">
            {/* Search Box */}
            <div className="bg-white rounded-xl border border-slate-200 p-3 shadow-2xs space-y-2">
              <div className="relative">
                <Search className="w-3.5 h-3.5 text-slate-400 absolute left-3 top-1/2 -translate-y-1/2" />
                <input
                  type="text"
                  value={searchQuery}
                  onChange={(e) => setSearchQuery(e.target.value)}
                  placeholder="ค้นหาหัวข้อ / ชื่อฟังก์ชัน / ตาราง..."
                  className="w-full pl-8 pr-7 py-2 rounded-lg border border-slate-200 text-xs text-slate-800 placeholder:text-slate-400 focus:outline-none focus:border-blue-500"
                />
                {searchQuery && (
                  <button
                    type="button"
                    onClick={() => setSearchQuery("")}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-slate-400 hover:text-slate-600 cursor-pointer"
                  >
                    <X className="w-3.5 h-3.5" />
                  </button>
                )}
              </div>
              <div className="flex items-center justify-between text-[11px] text-slate-500 px-1">
                <span>พบ {filteredSections.length} จาก {blueprint.total_sections} หมวด</span>
                <span className="font-mono text-[10px]">Git Docs-as-Code</span>
              </div>
            </div>

            {/* Section Cards */}
            <div className="bg-white rounded-xl border border-slate-200 overflow-hidden shadow-2xs divide-y divide-slate-100">
              {filteredSections.length === 0 ? (
                <div className="p-5 text-center text-xs text-slate-500">
                  ไม่พบหัวข้อที่ตรงกับคำค้นหา
                </div>
              ) : (
                filteredSections.map((sec) => {
                  const isActive = activeSection?.id === sec.id;
                  return (
                    <button
                      key={sec.id}
                      type="button"
                      onClick={() => setActiveId(sec.id)}
                      className={`w-full text-left p-3.5 transition-colors cursor-pointer ${
                        isActive
                          ? "bg-blue-50/90 border-l-4 border-l-blue-600"
                          : "hover:bg-slate-50 border-l-4 border-l-transparent"
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <span
                          className={`text-xs font-extrabold leading-snug ${
                            isActive ? "text-blue-900" : "text-slate-800"
                          }`}
                        >
                          {sec.title}
                        </span>
                        {sec.has_mermaid && (
                          <span className="shrink-0 px-1.5 py-0.5 rounded bg-indigo-100 text-indigo-700 text-[9px] font-bold">
                            Diagram
                          </span>
                        )}
                      </div>
                      <p className="text-[11px] text-slate-500 mt-1 line-clamp-2 leading-snug">
                        {sec.subtitle}
                      </p>
                      <div className="mt-2 flex items-center justify-between text-[10px] text-slate-400 font-mono">
                        <span>{sec.filename}</span>
                        <span>{sec.line_count} lines</span>
                      </div>
                    </button>
                  );
                })
              )}
            </div>
          </aside>

          {/* Right Document Viewer */}
          <section className="lg:col-span-8 xl:col-span-9">
            {activeSection ? (
              <div className="bg-white rounded-2xl border border-slate-200 shadow-sm overflow-hidden">
                <div className="px-5 py-3.5 bg-slate-900 text-white flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2.5 min-w-0">
                    <FileCode2 className="w-4 h-4 text-sky-400 shrink-0" />
                    <span className="font-mono text-xs font-bold text-sky-200 truncate">
                      docs/blueprint/{activeSection.filename}
                    </span>
                    <span className="px-2 py-0.5 rounded bg-slate-800 text-slate-200 text-[10px] font-bold">
                      {activeSection.category}
                    </span>
                  </div>
                  <div className="text-[11px] text-slate-300">
                    แก้ไขล่าสุด: {formatDateTime(activeSection.updated_at)}
                  </div>
                </div>

                <div className="p-5 sm:p-7">
                  <BlueprintMarkdownViewer content={activeSection.content} />
                </div>
              </div>
            ) : (
              <div className="bg-white rounded-2xl border border-slate-200 p-10 text-center text-xs text-slate-500">
                เลือกหมวดเอกสารด้านซ้ายเพื่ออ่านรายละเอียด Blueprint
              </div>
            )}
          </section>
        </div>
      ) : null}

      {/* AI Governance & Starter Kit Modal for Spoke Dev Teams */}
      {showAiGuideModal && (() => {
        const activeKitFile =
          starterKit?.files.find((f) => f.path === activeKitPath) || starterKit?.files[0] || null;
        return (
          <div className="fixed inset-0 z-50 bg-slate-950/60 backdrop-blur-xs flex items-center justify-center p-4">
            <div className="bg-white rounded-2xl max-w-4xl w-full max-h-[88vh] flex flex-col shadow-2xl border border-slate-200 overflow-hidden">
              <div className="px-5 py-4 bg-slate-900 text-white flex items-center justify-between gap-3">
                <div className="flex items-center gap-2.5">
                  <Sparkles className="w-5 h-5 text-violet-400 shrink-0" />
                  <div>
                    <h2 className="text-sm font-extrabold">
                      Window Asia Enterprise Dev Starter Kit (Spec v{starterKit?.version || "2.16.0"})
                    </h2>
                    <p className="text-[11px] text-slate-300">
                      ชุดมาตรฐานกลางสำหรับทุกทีม Dev (ทั้งโปรเจกต์ใหม่ Greenfield และโปรเจกต์เดิม Brownfield)
                    </p>
                  </div>
                </div>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleDownloadStarterKit}
                    disabled={downloadingStarterKit}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-lg bg-emerald-500 hover:bg-emerald-600 text-slate-950 text-xs font-extrabold transition cursor-pointer disabled:opacity-60"
                  >
                    <Download className="w-3.5 h-3.5" />
                    <span>{downloadingStarterKit ? "กำลังแพ็ก..." : "โหลดทั้งหมด (.zip)"}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => setShowAiGuideModal(false)}
                    className="w-8 h-8 rounded-lg hover:bg-slate-800 text-slate-400 hover:text-white flex items-center justify-center cursor-pointer"
                  >
                    <X className="w-4 h-4" />
                  </button>
                </div>
              </div>

              <div className="p-5 overflow-y-auto space-y-4 text-xs text-slate-700">
                <div className="bg-blue-50 border border-blue-200 rounded-xl p-3.5 space-y-1 text-blue-950">
                  <div className="font-bold flex items-center gap-1.5">
                    <GitBranch className="w-4 h-4 text-blue-600" />
                    <span>วิธีใช้งานสำหรับทุกทีมพัฒนา (Docs-as-Code + In-App Viewer)</span>
                  </div>
                  <p className="leading-relaxed">
                    ดาวน์โหลด <strong>Starter Kit (.zip)</strong> แล้วแตกวางที่ Root ของ Repo: เปลี่ยน{" "}
                    <code className="font-mono font-bold">AGENTS_TEMPLATE.md</code> เป็น{" "}
                    <code className="font-mono font-bold">AGENTS.md</code> → เลือกใช้{" "}
                    <code className="font-mono font-bold">GREENFIELD_PROMPT.md</code> (เริ่มโปรเจกต์ใหม่) หรือ{" "}
                    <code className="font-mono font-bold">BROWNFIELD_AUDIT_PROMPT.md</code> (ระบบเดิม/ทำค้างอยู่)
                  </p>
                </div>

                {starterKitLoading ? (
                  <div className="p-8 text-center text-xs text-slate-500 flex items-center justify-center gap-2">
                    <RefreshCw className="w-4 h-4 animate-spin text-violet-600" />
                    <span>กำลังโหลดรายการไฟล์ Starter Kit...</span>
                  </div>
                ) : starterKit && starterKit.files.length > 0 ? (
                  <div className="space-y-3">
                    <div className="flex flex-wrap gap-1.5">
                      {starterKit.files.map((item) => {
                        const selected = activeKitFile?.path === item.path;
                        return (
                          <button
                            key={item.path}
                            type="button"
                            onClick={() => setActiveKitPath(item.path)}
                            className={`px-2.5 py-1.5 rounded-lg text-[11px] font-bold border transition cursor-pointer ${
                              selected
                                ? "bg-slate-900 text-white border-slate-900"
                                : "bg-slate-50 text-slate-700 border-slate-200 hover:bg-slate-100"
                            }`}
                          >
                            {item.path}
                          </button>
                        );
                      })}
                    </div>

                    {activeKitFile && (
                      <div className="rounded-xl border border-slate-200 overflow-hidden">
                        <div className="px-3.5 py-2.5 bg-slate-100 border-b border-slate-200 flex flex-wrap items-center justify-between gap-2">
                          <div>
                            <div className="font-extrabold text-slate-900">{activeKitFile.title}</div>
                            <div className="text-[11px] text-slate-500">{activeKitFile.description}</div>
                          </div>
                          <button
                            type="button"
                            onClick={() => handleCopySnippet(activeKitFile.path, activeKitFile.content)}
                            className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-900 text-white text-[11px] font-bold hover:bg-slate-800 cursor-pointer"
                          >
                            {copiedKey === activeKitFile.path ? (
                              <Check className="w-3 h-3 text-emerald-400" />
                            ) : (
                              <Copy className="w-3 h-3" />
                            )}
                            <span>{copiedKey === activeKitFile.path ? "คัดลอกแล้ว" : "คัดลอกไฟล์นี้"}</span>
                          </button>
                        </div>
                        <pre className="p-3.5 bg-slate-950 text-slate-100 font-mono text-[11px] overflow-x-auto max-h-80 leading-relaxed whitespace-pre-wrap">
                          {activeKitFile.content}
                        </pre>
                      </div>
                    )}
                  </div>
                ) : (
                  <>
                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-extrabold text-slate-900 flex items-center gap-1.5">
                          <BookOpen className="w-4 h-4 text-indigo-600" />
                          <span>1. กฎมาตรฐานประจำ Repo (วางใน AGENTS.md / .cursorrules)</span>
                        </span>
                        <button
                          type="button"
                          onClick={() => handleCopySnippet("agents", STANDARD_AGENTS_MD_SNIPPET)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-slate-900 text-white text-[11px] font-bold hover:bg-slate-800 cursor-pointer"
                        >
                          {copiedKey === "agents" ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
                          <span>{copiedKey === "agents" ? "คัดลอกแล้ว" : "คัดลอก AGENTS.md"}</span>
                        </button>
                      </div>
                      <pre className="p-3.5 rounded-xl bg-slate-950 text-slate-100 font-mono text-[11px] overflow-x-auto leading-relaxed">
                        {STANDARD_AGENTS_MD_SNIPPET}
                      </pre>
                    </div>

                    <div className="space-y-2">
                      <div className="flex items-center justify-between">
                        <span className="font-extrabold text-slate-900 flex items-center gap-1.5">
                          <Bot className="w-4 h-4 text-violet-600" />
                          <span>2. One-Shot Prompt สำหรับให้ AI สร้าง Blueprint ย้อนหลังให้ระบบลูก</span>
                        </span>
                        <button
                          type="button"
                          onClick={() => handleCopySnippet("prompt", BLUEPRINT_GENERATOR_PROMPT)}
                          className="inline-flex items-center gap-1 px-2.5 py-1 rounded-md bg-violet-700 text-white text-[11px] font-bold hover:bg-violet-800 cursor-pointer"
                        >
                          {copiedKey === "prompt" ? <Check className="w-3 h-3 text-emerald-300" /> : <Copy className="w-3 h-3" />}
                          <span>{copiedKey === "prompt" ? "คัดลอกแล้ว" : "คัดลอก Prompt"}</span>
                        </button>
                      </div>
                      <pre className="p-3.5 rounded-xl bg-slate-950 text-slate-100 font-mono text-[11px] overflow-x-auto leading-relaxed whitespace-pre-wrap">
                        {BLUEPRINT_GENERATOR_PROMPT}
                      </pre>
                    </div>
                  </>
                )}
              </div>

              <div className="px-5 py-3 bg-slate-50 border-t border-slate-200 flex justify-end">
                <button
                  type="button"
                  onClick={() => setShowAiGuideModal(false)}
                  className="px-4 py-2 rounded-lg bg-slate-900 hover:bg-slate-800 text-white text-xs font-bold cursor-pointer"
                >
                  ปิดหน้าต่าง
                </button>
              </div>
            </div>
          </div>
        );
      })()}
    </div>
  );
}
