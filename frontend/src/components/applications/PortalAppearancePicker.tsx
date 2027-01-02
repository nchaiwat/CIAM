"use client";

import React, { useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowUpRight,
  Check,
  ImagePlus,
  Moon,
  Palette,
  Sparkles,
  Sun,
  Trash2,
  Upload,
} from "lucide-react";
import type { ConnectedApp } from "@/lib/api";
import {
  PORTAL_COLOR_PRESETS,
  PORTAL_ICON_PRESETS,
  PortalAppIcon,
  getColorConflicts,
  getIconConflicts,
  getNextAvailableColor,
  getNextAvailableIcon,
  resolvePortalTheme,
} from "@/lib/portalBranding";

interface PortalAppearancePickerProps {
  appName: string;
  appCode: string;
  currentAppId?: number | null;
  portalColor: string;
  portalIcon: string;
  portalLogoUrl: string;
  onChangeColor: (colorKey: string) => void;
  onChangeIcon: (iconKey: string) => void;
  onChangeLogoUrl: (logoUrl: string) => void;
  existingApps: ConnectedApp[];
  compact?: boolean;
}

const MAX_UPLOAD_BYTES = 2 * 1024 * 1024; // 2 MB raw file before canvas resize to 128x128 PNG

async function rasterizeImageToPngDataUrl(file: File): Promise<string> {
  if (file.size > MAX_UPLOAD_BYTES) {
    throw new Error("ขนาดไฟล์รูปภาพเกิน 2 MB กรุณาเลือกไฟล์ที่เล็กลง");
  }

  const rawDataUrl = await new Promise<string>((resolve, reject) => {
    const reader = new FileReader();
    reader.onload = () => resolve(String(reader.result || ""));
    reader.onerror = () => reject(new Error("ไม่สามารถอ่านไฟล์รูปภาพได้"));
    reader.readAsDataURL(file);
  });

  const img = await new Promise<HTMLImageElement>((resolve, reject) => {
    const el = new Image();
    el.onload = () => resolve(el);
    el.onerror = () => reject(new Error("ไม่สามารถถอดรหัสไฟล์รูปภาพนี้ได้ กรุณาใช้ไฟล์ PNG, JPEG, WebP หรือ SVG มาตรฐาน"));
    el.src = rawDataUrl;
  });

  const targetSize = 128;
  const canvas = document.createElement("canvas");
  canvas.width = targetSize;
  canvas.height = targetSize;
  const ctx = canvas.getContext("2d");
  if (!ctx) {
    throw new Error("เบราว์เซอร์ไม่รองรับการประมวลผลรูปภาพ Canvas");
  }

  ctx.clearRect(0, 0, targetSize, targetSize);
  const srcW = img.naturalWidth || img.width || targetSize;
  const srcH = img.naturalHeight || img.height || targetSize;
  const scale = Math.min(targetSize / srcW, targetSize / srcH);
  const drawW = Math.max(1, Math.round(srcW * scale));
  const drawH = Math.max(1, Math.round(srcH * scale));
  const offsetX = Math.round((targetSize - drawW) / 2);
  const offsetY = Math.round((targetSize - drawH) / 2);

  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = "high";
  ctx.drawImage(img, offsetX, offsetY, drawW, drawH);

  return canvas.toDataURL("image/png");
}

export default function PortalAppearancePicker({
  appName,
  appCode,
  currentAppId,
  portalColor,
  portalIcon,
  portalLogoUrl,
  onChangeColor,
  onChangeIcon,
  onChangeLogoUrl,
  existingApps,
  compact = false,
}: PortalAppearancePickerProps) {
  const [previewDark, setPreviewDark] = useState(true);
  const [iconMode, setIconMode] = useState<"standard" | "custom">(
    portalLogoUrl.trim() ? "custom" : "standard"
  );
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [uploading, setUploading] = useState(false);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const previewApp = {
    id: currentAppId ?? undefined,
    app_code: appCode || "app",
    app_name: appName || "ชื่อระบบงาน",
    portal_color: portalColor || null,
    portal_icon: portalIcon || null,
    portal_logo_url: portalLogoUrl.trim() || null,
  };

  const resolvedTheme = resolvePortalTheme(previewApp, existingApps);
  const colorConflicts = getColorConflicts(
    resolvedTheme.colorKey,
    currentAppId,
    existingApps,
    appCode
  );
  const iconConflicts = portalLogoUrl.trim()
    ? []
    : getIconConflicts(resolvedTheme.iconKey, currentAppId, existingApps, appCode);

  const handleFileChange = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setUploadError(null);
    setUploading(true);
    try {
      const pngDataUrl = await rasterizeImageToPngDataUrl(file);
      onChangeLogoUrl(pngDataUrl);
      setIconMode("custom");
    } catch (err: any) {
      setUploadError(err?.message || "อัปโหลดรูปภาพไม่สำเร็จ");
    } finally {
      setUploading(false);
      if (fileInputRef.current) fileInputRef.current.value = "";
    }
  };

  return (
    <div className={compact ? "space-y-3" : "space-y-4"}>
      {/* 1. Live Portal Card Preview */}
      <div
        className={`rounded-xl border p-3.5 transition-colors ${
          previewDark
            ? "bg-slate-950 border-slate-800 text-slate-100"
            : "bg-sky-50/70 border-sky-200 text-slate-800"
        }`}
      >
        <div className="flex items-center justify-between mb-2.5">
          <div className="flex items-center gap-1.5 text-[11px] font-bold">
            <Palette className={`w-3.5 h-3.5 ${previewDark ? "text-sky-400" : "text-blue-600"}`} />
            <span>ตัวอย่างการ์ดบน SSO Portal</span>
          </div>
          <button
            type="button"
            onClick={() => setPreviewDark((v) => !v)}
            className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold border cursor-pointer transition-colors ${
              previewDark
                ? "bg-slate-800 border-slate-700 text-amber-300 hover:bg-slate-700"
                : "bg-white border-slate-300 text-slate-700 hover:bg-slate-100"
            }`}
          >
            {previewDark ? <Sun className="w-3 h-3" /> : <Moon className="w-3 h-3" />}
            <span>{previewDark ? "ดูโหมดสว่าง" : "ดูโหมดมืด"}</span>
          </button>
        </div>

        <div
          className={`max-w-xs mx-auto rounded-2xl border p-3.5 space-y-3 transition-all ${
            previewDark
              ? "bg-slate-900/90 border-slate-700/90 shadow-lg"
              : `bg-white/95 border-slate-200 shadow-sm ${resolvedTheme.colorPreset.cardGlow}`
          }`}
        >
          <div className="flex items-start justify-between gap-2">
            <PortalAppIcon app={previewApp} theme={resolvedTheme} isDark={previewDark} />
            <div className="flex flex-col items-end gap-1">
              <span
                className={`text-[10px] font-black tracking-wider px-1.5 py-0.5 rounded border font-mono ${
                  previewDark
                    ? "bg-slate-800 text-slate-200 border-slate-700"
                    : "bg-slate-100 text-slate-700 border-slate-200"
                }`}
              >
                {(appCode || "app").toLowerCase()}
              </span>
              <span
                className={`inline-flex items-center gap-1 text-[10px] font-bold px-2 py-0.5 rounded-full border ${
                  previewDark
                    ? "bg-emerald-950/70 text-emerald-300 border-emerald-800"
                    : "bg-emerald-50 text-emerald-700 border-emerald-200"
                }`}
              >
                <span className="w-1.5 h-1.5 rounded-full bg-emerald-500"></span>
                พร้อมใช้
              </span>
            </div>
          </div>
          <div>
            <div className={`font-black text-sm truncate ${previewDark ? "text-white" : "text-slate-900"}`}>
              {appName || "ชื่อระบบงาน"}
            </div>
            <div className="text-[10px] text-slate-400 font-medium truncate">
              สี: {resolvedTheme.colorPreset.labelTh} •{" "}
              {portalLogoUrl.trim() ? "โลโก้เฉพาะ" : resolvedTheme.iconPreset.labelTh}
            </div>
          </div>
          <div
            className={`w-full py-2 px-3 rounded-xl text-xs font-black flex items-center justify-center gap-1.5 ${resolvedTheme.colorPreset.btn}`}
          >
            <span>เข้าใช้งานระบบ</span>
            <ArrowUpRight className="w-3.5 h-3.5" />
          </div>
        </div>
      </div>

      {/* 2. Color Theme Swatches */}
      <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg space-y-2.5">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <label className="font-bold text-slate-800 text-xs">
            สีธีมการ์ด (Theme Color) — {resolvedTheme.colorPreset.labelTh}
          </label>
          <button
            type="button"
            onClick={() =>
              onChangeColor(getNextAvailableColor(currentAppId, existingApps, appCode))
            }
            className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white hover:bg-blue-50 border border-slate-300 text-blue-700 text-[10px] font-bold cursor-pointer"
          >
            <Sparkles className="w-3 h-3" />
            <span>เลือกสีที่ยังว่าง</span>
          </button>
        </div>

        <div className={`grid gap-1.5 ${compact ? "grid-cols-6 sm:grid-cols-9" : "grid-cols-6 sm:grid-cols-9"}`}>
          {PORTAL_COLOR_PRESETS.map((preset) => {
            const isSelected = resolvedTheme.colorKey === preset.key;
            const usedBy = getColorConflicts(preset.key, currentAppId, existingApps, appCode);
            const usedLabel =
              usedBy.length > 0
                ? ` (ใช้อยู่โดย: ${usedBy.map((u) => u.app_code.toUpperCase()).join(", ")})`
                : " (ยังว่าง)";
            return (
              <button
                key={preset.key}
                type="button"
                onClick={() => onChangeColor(preset.key)}
                title={`${preset.labelTh}${usedLabel}`}
                className={`relative h-8 rounded-lg flex items-center justify-center transition-all cursor-pointer ${preset.swatch} ${
                  isSelected
                    ? "ring-2 ring-offset-2 ring-slate-900 scale-105 shadow-md"
                    : "opacity-90 hover:opacity-100 hover:scale-105 border border-black/10"
                }`}
              >
                {isSelected && <Check className="w-4 h-4 text-white drop-shadow" />}
                {usedBy.length > 0 && !isSelected && (
                  <span
                    className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-amber-400 border-2 border-white shadow-2xs"
                    aria-hidden="true"
                  />
                )}
              </button>
            );
          })}
        </div>

        {colorConflicts.length > 0 && (
          <div className="p-2 rounded-md bg-amber-50 border border-amber-300 text-amber-900 text-[11px] flex items-center justify-between gap-2 flex-wrap">
            <div className="flex items-center gap-1.5">
              <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
              <span>
                สี <strong>{resolvedTheme.colorPreset.labelTh}</strong> ซ้ำกับ:{" "}
                <strong>{colorConflicts.map((c) => c.app_name || c.app_code.toUpperCase()).join(", ")}</strong>{" "}
                (ยังบันทึกได้ตามต้องการ)
              </span>
            </div>
            <button
              type="button"
              onClick={() =>
                onChangeColor(getNextAvailableColor(currentAppId, existingApps, appCode))
              }
              className="px-2 py-0.5 rounded bg-amber-200/80 hover:bg-amber-300 text-amber-950 font-bold text-[10px] cursor-pointer shrink-0"
            >
              สลับสีว่าง
            </button>
          </div>
        )}
      </div>

      {/* 3. Standard Icon vs Custom Brand Logo */}
      <div className="p-3 bg-slate-50 border border-slate-200 rounded-lg space-y-2.5">
        <div className="flex items-center justify-between gap-2 flex-wrap">
          <div className="inline-flex rounded-lg border border-slate-300 bg-white p-0.5 text-[11px] font-bold">
            <button
              type="button"
              onClick={() => setIconMode("standard")}
              className={`px-2.5 py-1 rounded-md cursor-pointer transition-colors ${
                iconMode === "standard"
                  ? "bg-slate-900 text-white"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              ไอคอนมาตรฐาน ({PORTAL_ICON_PRESETS.length} แบบ)
            </button>
            <button
              type="button"
              onClick={() => setIconMode("custom")}
              className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-md cursor-pointer transition-colors ${
                iconMode === "custom"
                  ? "bg-blue-600 text-white"
                  : "text-slate-600 hover:text-slate-900"
              }`}
            >
              <ImagePlus className="w-3.5 h-3.5" />
              <span>โลโก้เฉพาะ (Custom)</span>
            </button>
          </div>

          {iconMode === "standard" && (
            <button
              type="button"
              onClick={() =>
                onChangeIcon(getNextAvailableIcon(currentAppId, existingApps, appCode))
              }
              className="inline-flex items-center gap-1 px-2 py-0.5 rounded bg-white hover:bg-blue-50 border border-slate-300 text-blue-700 text-[10px] font-bold cursor-pointer"
            >
              <Sparkles className="w-3 h-3" />
              <span>เลือกไอคอนที่ยังว่าง</span>
            </button>
          )}
        </div>

        {iconMode === "standard" ? (
          <div className="space-y-2">
            {portalLogoUrl.trim() && (
              <div className="p-2 rounded-md bg-blue-50 border border-blue-200 text-blue-900 text-[11px] flex items-center justify-between gap-2">
                <span>ขณะนี้ระบบยังแสดง <strong>โลโก้เฉพาะ</strong> อยู่บน Portal หากต้องการใช้ไอคอนมาตรฐานกรุณาล้างโลโก้ออก</span>
                <button
                  type="button"
                  onClick={() => onChangeLogoUrl("")}
                  className="px-2 py-0.5 rounded bg-white border border-blue-300 text-blue-800 font-bold text-[10px] hover:bg-blue-100 cursor-pointer shrink-0"
                >
                  ล้างโลโก้
                </button>
              </div>
            )}

            <div className={`grid gap-1.5 ${compact ? "grid-cols-6 sm:grid-cols-10" : "grid-cols-6 sm:grid-cols-10"}`}>
              {PORTAL_ICON_PRESETS.map((preset) => {
                const IconComp = preset.Icon;
                const isSelected = resolvedTheme.iconKey === preset.key;
                const usedBy = getIconConflicts(preset.key, currentAppId, existingApps, appCode);
                const usedLabel =
                  usedBy.length > 0
                    ? ` (ใช้อยู่โดย: ${usedBy.map((u) => u.app_code.toUpperCase()).join(", ")})`
                    : " (ยังว่าง)";
                return (
                  <button
                    key={preset.key}
                    type="button"
                    onClick={() => onChangeIcon(preset.key)}
                    title={`${preset.labelTh}${usedLabel}`}
                    className={`relative h-9 rounded-lg flex items-center justify-center border transition-all cursor-pointer ${
                      isSelected
                        ? `${resolvedTheme.colorPreset.iconContainer} text-white border-transparent scale-105`
                        : "bg-white border-slate-200 text-slate-600 hover:bg-slate-100 hover:text-slate-900"
                    }`}
                  >
                    <IconComp className="w-4 h-4" />
                    {usedBy.length > 0 && !isSelected && (
                      <span
                        className="absolute -top-1 -right-1 w-2.5 h-2.5 rounded-full bg-amber-400 border-2 border-white shadow-2xs"
                        aria-hidden="true"
                      />
                    )}
                  </button>
                );
              })}
            </div>

            {iconConflicts.length > 0 && (
              <div className="p-2 rounded-md bg-amber-50 border border-amber-300 text-amber-900 text-[11px] flex items-center justify-between gap-2 flex-wrap">
                <div className="flex items-center gap-1.5">
                  <AlertTriangle className="w-3.5 h-3.5 text-amber-600 shrink-0" />
                  <span>
                    ไอคอน <strong>{resolvedTheme.iconPreset.labelTh}</strong> ซ้ำกับ:{" "}
                    <strong>{iconConflicts.map((c) => c.app_name || c.app_code.toUpperCase()).join(", ")}</strong>{" "}
                    (ยังบันทึกได้ตามต้องการ)
                  </span>
                </div>
                <button
                  type="button"
                  onClick={() =>
                    onChangeIcon(getNextAvailableIcon(currentAppId, existingApps, appCode))
                  }
                  className="px-2 py-0.5 rounded bg-amber-200/80 hover:bg-amber-300 text-amber-950 font-bold text-[10px] cursor-pointer shrink-0"
                >
                  สลับไอคอนว่าง
                </button>
              </div>
            )}
          </div>
        ) : (
          <div className="space-y-2.5">
            <div className="flex items-center gap-2 flex-wrap">
              <input
                ref={fileInputRef}
                type="file"
                accept="image/png,image/jpeg,image/webp,image/gif,image/x-icon,image/svg+xml"
                onChange={handleFileChange}
                className="hidden"
              />
              <button
                type="button"
                disabled={uploading}
                onClick={() => fileInputRef.current?.click()}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 rounded-md bg-blue-600 hover:bg-blue-700 disabled:bg-blue-300 text-white text-xs font-bold cursor-pointer"
              >
                <Upload className="w-3.5 h-3.5" />
                <span>{uploading ? "กำลังแปลงไฟล์..." : "อัปโหลดไฟล์โลโก้ (PNG/JPG/WebP/SVG)"}</span>
              </button>
              {portalLogoUrl.trim() && (
                <button
                  type="button"
                  onClick={() => {
                    onChangeLogoUrl("");
                    setUploadError(null);
                  }}
                  className="inline-flex items-center gap-1 px-2.5 py-1.5 rounded-md bg-white hover:bg-rose-50 border border-rose-300 text-rose-700 text-xs font-bold cursor-pointer"
                >
                  <Trash2 className="w-3.5 h-3.5" />
                  <span>ล้างโลโก้ (ใช้ไอคอนมาตรฐาน)</span>
                </button>
              )}
            </div>

            {uploadError && (
              <div className="p-2 rounded-md bg-rose-50 border border-rose-200 text-rose-800 text-[11px] font-medium">
                {uploadError}
              </div>
            )}

            <div>
              <label className="block text-[11px] font-bold text-slate-700 mb-1">
                หรือวาง URL รูปภาพโลโก้ (https://...)
              </label>
              <input
                type="text"
                value={portalLogoUrl.startsWith("data:") ? "" : portalLogoUrl}
                onChange={(e) => {
                  setUploadError(null);
                  onChangeLogoUrl(e.target.value);
                }}
                placeholder={
                  portalLogoUrl.startsWith("data:")
                    ? "อัปโหลดไฟล์โลโก้ไว้แล้ว (พิมพ์ URL ใหม่เพื่อแทนที่ หรือกดล้างโลโก้)"
                    : "https://example.com/assets/logo.png"
                }
                className="w-full px-3 py-1.5 bg-white border border-slate-300 rounded-md text-slate-900 font-mono text-xs focus:outline-none focus:border-blue-600"
              />
            </div>

            <p className="text-[10px] text-slate-500">
              * ไฟล์ที่อัปโหลดจะถูกย่อขนาดและแปลงเป็น PNG 128×128 อัตโนมัติ (ปลอดภัยจาก SVG XSS) และใช้แทนไอคอนมาตรฐานเมื่อมีค่าอยู่
            </p>
          </div>
        )}
      </div>
    </div>
  );
}
