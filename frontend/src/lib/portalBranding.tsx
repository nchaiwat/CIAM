"use client";

import React, { useEffect, useState } from "react";
import type { LucideIcon } from "lucide-react";
import {
  Activity,
  Armchair,
  BarChart3,
  Boxes,
  Briefcase,
  Building2,
  Calculator,
  CalendarCheck,
  ClipboardCheck,
  Compass,
  CreditCard,
  Database,
  Factory,
  FileSpreadsheet,
  FolderKanban,
  Globe,
  Layers,
  Monitor,
  PackageCheck,
  Rocket,
  ScanBarcode,
  ShieldCheck,
  ShoppingCart,
  Sparkles,
  Target,
  Truck,
  Users,
  Wallet,
  Workflow,
  Wrench,
} from "lucide-react";

export interface PortalColorPreset {
  key: string;
  labelTh: string;
  swatch: string;
  iconContainer: string;
  cardGlow: string;
  btn: string;
}

export interface PortalIconPreset {
  key: string;
  labelTh: string;
  Icon: LucideIcon;
}

export interface PortalBrandingInput {
  id?: number;
  app_code: string;
  app_name?: string;
  connector_type?: string;
  is_active?: boolean;
  sso_enabled?: boolean;
  portal_color?: string | null;
  portal_icon?: string | null;
  portal_logo_url?: string | null;
}

export interface ResolvedPortalTheme {
  colorKey: string;
  iconKey: string;
  colorPreset: PortalColorPreset;
  iconPreset: PortalIconPreset;
  logoUrl: string | null;
}

// All Tailwind classes are static literal strings so Tailwind v4 JIT includes every class in production CSS.
export const PORTAL_COLOR_PRESETS: PortalColorPreset[] = [
  {
    key: "amber",
    labelTh: "ส้มอำพัน",
    swatch: "bg-gradient-to-tr from-amber-500 to-orange-600",
    iconContainer: "bg-gradient-to-tr from-amber-500 to-orange-600 shadow-md shadow-amber-500/25",
    cardGlow: "hover:border-amber-400/90 hover:shadow-amber-500/10",
    btn: "bg-gradient-to-r from-amber-500 to-orange-600 hover:from-amber-600 hover:to-orange-700 text-white shadow-sm shadow-amber-500/25",
  },
  {
    key: "emerald",
    labelTh: "เขียวมรกต",
    swatch: "bg-gradient-to-tr from-emerald-500 to-teal-600",
    iconContainer: "bg-gradient-to-tr from-emerald-500 to-teal-600 shadow-md shadow-emerald-500/25",
    cardGlow: "hover:border-emerald-400/90 hover:shadow-emerald-500/10",
    btn: "bg-gradient-to-r from-emerald-500 to-teal-600 hover:from-emerald-600 hover:to-teal-700 text-white shadow-sm shadow-emerald-500/25",
  },
  {
    key: "blue",
    labelTh: "น้ำเงินรอยัล",
    swatch: "bg-gradient-to-tr from-blue-500 to-indigo-600",
    iconContainer: "bg-gradient-to-tr from-blue-500 to-indigo-600 shadow-md shadow-blue-500/25",
    cardGlow: "hover:border-blue-400/90 hover:shadow-blue-500/10",
    btn: "bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white shadow-sm shadow-blue-500/25",
  },
  {
    key: "indigo",
    labelTh: "ครามอินดิโก",
    swatch: "bg-gradient-to-tr from-indigo-500 to-purple-600",
    iconContainer: "bg-gradient-to-tr from-indigo-500 to-purple-600 shadow-md shadow-indigo-500/25",
    cardGlow: "hover:border-indigo-400/90 hover:shadow-indigo-500/10",
    btn: "bg-gradient-to-r from-indigo-600 to-purple-600 hover:from-indigo-700 hover:to-purple-700 text-white shadow-sm shadow-indigo-500/25",
  },
  {
    key: "cyan",
    labelTh: "ฟ้าไซแอน",
    swatch: "bg-gradient-to-tr from-cyan-500 to-blue-600",
    iconContainer: "bg-gradient-to-tr from-cyan-500 to-blue-600 shadow-md shadow-cyan-500/25",
    cardGlow: "hover:border-cyan-400/90 hover:shadow-cyan-500/10",
    btn: "bg-gradient-to-r from-cyan-600 to-blue-600 hover:from-cyan-700 hover:to-blue-700 text-white shadow-sm shadow-cyan-500/25",
  },
  {
    key: "violet",
    labelTh: "ม่วงไวโอเล็ต",
    swatch: "bg-gradient-to-tr from-violet-500 to-fuchsia-600",
    iconContainer: "bg-gradient-to-tr from-violet-500 to-fuchsia-600 shadow-md shadow-violet-500/25",
    cardGlow: "hover:border-violet-400/90 hover:shadow-violet-500/10",
    btn: "bg-gradient-to-r from-violet-600 to-fuchsia-600 hover:from-violet-700 hover:to-fuchsia-700 text-white shadow-sm shadow-violet-500/25",
  },
  {
    key: "rose",
    labelTh: "แดงกุหลาบ",
    swatch: "bg-gradient-to-tr from-rose-500 to-red-600",
    iconContainer: "bg-gradient-to-tr from-rose-500 to-red-600 shadow-md shadow-rose-500/25",
    cardGlow: "hover:border-rose-400/90 hover:shadow-rose-500/10",
    btn: "bg-gradient-to-r from-rose-500 to-red-600 hover:from-rose-600 hover:to-red-700 text-white shadow-sm shadow-rose-500/25",
  },
  {
    key: "lime",
    labelTh: "เขียวมะนาว",
    swatch: "bg-gradient-to-tr from-lime-500 to-emerald-600",
    iconContainer: "bg-gradient-to-tr from-lime-500 to-emerald-600 shadow-md shadow-lime-500/25",
    cardGlow: "hover:border-lime-400/90 hover:shadow-lime-500/10",
    btn: "bg-gradient-to-r from-lime-600 to-emerald-600 hover:from-lime-700 hover:to-emerald-700 text-white shadow-sm shadow-lime-500/25",
  },
  {
    key: "gold",
    labelTh: "เหลืองทอง",
    swatch: "bg-gradient-to-tr from-yellow-500 to-amber-600",
    iconContainer: "bg-gradient-to-tr from-yellow-500 to-amber-600 shadow-md shadow-yellow-500/25",
    cardGlow: "hover:border-yellow-400/90 hover:shadow-yellow-500/10",
    btn: "bg-gradient-to-r from-yellow-500 to-amber-600 hover:from-yellow-600 hover:to-amber-700 text-white shadow-sm shadow-yellow-500/25",
  },
  {
    key: "teal",
    labelTh: "เขียวน้ำทะเล",
    swatch: "bg-gradient-to-tr from-teal-500 to-cyan-600",
    iconContainer: "bg-gradient-to-tr from-teal-500 to-cyan-600 shadow-md shadow-teal-500/25",
    cardGlow: "hover:border-teal-400/90 hover:shadow-teal-500/10",
    btn: "bg-gradient-to-r from-teal-500 to-cyan-600 hover:from-teal-600 hover:to-cyan-700 text-white shadow-sm shadow-teal-500/25",
  },
  {
    key: "purple",
    labelTh: "ม่วงพลัม",
    swatch: "bg-gradient-to-tr from-purple-500 to-indigo-600",
    iconContainer: "bg-gradient-to-tr from-purple-500 to-indigo-600 shadow-md shadow-purple-500/25",
    cardGlow: "hover:border-purple-400/90 hover:shadow-purple-500/10",
    btn: "bg-gradient-to-r from-purple-600 to-indigo-600 hover:from-purple-700 hover:to-indigo-700 text-white shadow-sm shadow-purple-500/25",
  },
  {
    key: "crimson",
    labelTh: "แดงทับทิม",
    swatch: "bg-gradient-to-tr from-red-600 to-rose-700",
    iconContainer: "bg-gradient-to-tr from-red-600 to-rose-700 shadow-md shadow-red-500/25",
    cardGlow: "hover:border-red-400/90 hover:shadow-red-500/10",
    btn: "bg-gradient-to-r from-red-600 to-rose-700 hover:from-red-700 hover:to-rose-800 text-white shadow-sm shadow-red-500/25",
  },
  {
    key: "sky",
    labelTh: "ฟ้าสกาย",
    swatch: "bg-gradient-to-tr from-sky-500 to-blue-500",
    iconContainer: "bg-gradient-to-tr from-sky-500 to-blue-500 shadow-md shadow-sky-500/25",
    cardGlow: "hover:border-sky-400/90 hover:shadow-sky-500/10",
    btn: "bg-gradient-to-r from-sky-500 to-blue-600 hover:from-sky-600 hover:to-blue-700 text-white shadow-sm shadow-sky-500/25",
  },
  {
    key: "orange",
    labelTh: "ส้มสด",
    swatch: "bg-gradient-to-tr from-orange-500 to-red-500",
    iconContainer: "bg-gradient-to-tr from-orange-500 to-red-500 shadow-md shadow-orange-500/25",
    cardGlow: "hover:border-orange-400/90 hover:shadow-orange-500/10",
    btn: "bg-gradient-to-r from-orange-500 to-red-500 hover:from-orange-600 hover:to-red-600 text-white shadow-sm shadow-orange-500/25",
  },
  {
    key: "fuchsia",
    labelTh: "ชมพูฟูเชีย",
    swatch: "bg-gradient-to-tr from-fuchsia-500 to-pink-600",
    iconContainer: "bg-gradient-to-tr from-fuchsia-500 to-pink-600 shadow-md shadow-fuchsia-500/25",
    cardGlow: "hover:border-fuchsia-400/90 hover:shadow-fuchsia-500/10",
    btn: "bg-gradient-to-r from-fuchsia-500 to-pink-600 hover:from-fuchsia-600 hover:to-pink-700 text-white shadow-sm shadow-fuchsia-500/25",
  },
  {
    key: "cobalt",
    labelTh: "น้ำเงินเข้ม",
    swatch: "bg-gradient-to-tr from-blue-700 to-slate-800",
    iconContainer: "bg-gradient-to-tr from-blue-700 to-slate-800 shadow-md shadow-blue-700/25",
    cardGlow: "hover:border-blue-500/90 hover:shadow-blue-500/15",
    btn: "bg-gradient-to-r from-blue-700 to-indigo-800 hover:from-blue-800 hover:to-indigo-900 text-white shadow-sm shadow-blue-700/25",
  },
  {
    key: "mint",
    labelTh: "เขียวมิ้นต์",
    swatch: "bg-gradient-to-tr from-green-500 to-emerald-600",
    iconContainer: "bg-gradient-to-tr from-green-500 to-emerald-600 shadow-md shadow-green-500/25",
    cardGlow: "hover:border-green-400/90 hover:shadow-green-500/10",
    btn: "bg-gradient-to-r from-green-600 to-emerald-600 hover:from-green-700 hover:to-emerald-700 text-white shadow-sm shadow-green-500/25",
  },
  {
    key: "slate",
    labelTh: "เทาเข้ม",
    swatch: "bg-gradient-to-tr from-slate-600 to-slate-800",
    iconContainer: "bg-gradient-to-tr from-slate-600 to-slate-800 shadow-md shadow-slate-500/25",
    cardGlow: "hover:border-slate-400/90 hover:shadow-slate-500/10",
    btn: "bg-gradient-to-r from-slate-700 to-slate-900 hover:from-slate-800 hover:to-black text-white shadow-sm shadow-slate-700/25",
  },
];

export const PORTAL_ICON_PRESETS: PortalIconPreset[] = [
  { key: "boxes", labelTh: "คลัง/วัตถุดิบ", Icon: Boxes },
  { key: "clipboard-check", labelTh: "ตรวจสอบคุณภาพ", Icon: ClipboardCheck },
  { key: "file-spreadsheet", labelTh: "เอกสาร/ตาราง", Icon: FileSpreadsheet },
  { key: "building-2", labelTh: "องค์กร/ERP", Icon: Building2 },
  { key: "activity", labelTh: "กราฟ/ชีพจร", Icon: Activity },
  { key: "monitor", labelTh: "เดสก์ท็อป", Icon: Monitor },
  { key: "workflow", labelTh: "เวิร์กโฟลว์", Icon: Workflow },
  { key: "target", labelTh: "เป้าหมาย", Icon: Target },
  { key: "scan-barcode", labelTh: "สแกน/ลงทะเบียน", Icon: ScanBarcode },
  { key: "wallet", labelTh: "กระเป๋าเงิน", Icon: Wallet },
  { key: "shopping-cart", labelTh: "จัดซื้อ", Icon: ShoppingCart },
  { key: "armchair", labelTh: "เฟอร์นิเจอร์/ภายใน", Icon: Armchair },
  { key: "truck", labelTh: "ขนส่ง/ยานพาหนะ", Icon: Truck },
  { key: "rocket", labelTh: "โปรเจกต์/เปิดตัว", Icon: Rocket },
  { key: "package-check", labelTh: "ตรวจรับสินค้า", Icon: PackageCheck },
  { key: "compass", labelTh: "นำทาง/สำรวจ", Icon: Compass },
  { key: "layers", labelTh: "เลเยอร์/ระบบ", Icon: Layers },
  { key: "briefcase", labelTh: "ธุรกิจ/บริหาร", Icon: Briefcase },
  { key: "factory", labelTh: "โรงงาน/ผลิต", Icon: Factory },
  { key: "bar-chart-3", labelTh: "รายงานวิเคราะห์", Icon: BarChart3 },
  { key: "calculator", labelTh: "บัญชี/คำนวณ", Icon: Calculator },
  { key: "users", labelTh: "บุคลากร/HR", Icon: Users },
  { key: "wrench", labelTh: "ซ่อมบำรุง", Icon: Wrench },
  { key: "calendar-check", labelTh: "ตาราง/อนุมัติ", Icon: CalendarCheck },
  { key: "globe", labelTh: "เว็บ/บริการ", Icon: Globe },
  { key: "database", labelTh: "ฐานข้อมูล", Icon: Database },
  { key: "shield-check", labelTh: "ความปลอดภัย", Icon: ShieldCheck },
  { key: "sparkles", labelTh: "AI/อัตโนมัติ", Icon: Sparkles },
  { key: "folder-kanban", labelTh: "งาน/บอร์ด", Icon: FolderKanban },
  { key: "credit-card", labelTh: "การเงิน/จ่าย", Icon: CreditCard },
];

export const DEFAULT_SPOKE_PORTAL_BRANDING: Record<string, [string, string]> = {
  irm: ["amber", "boxes"],
  qms: ["emerald", "clipboard-check"],
  qol: ["blue", "file-spreadsheet"],
  sap_b1: ["indigo", "building-2"],
  mtpulse: ["cyan", "activity"],
  wa_rdt2: ["cobalt", "monitor"],
  worksync: ["violet", "workflow"],
  apex: ["rose", "target"],
  proregis: ["lime", "scan-barcode"],
  pettycash: ["gold", "wallet"],
  epcs: ["teal", "shopping-cart"],
  quad: ["purple", "armchair"],
  fleetsys: ["orange", "truck"],
};

const COLOR_MAP = new Map<string, PortalColorPreset>(
  PORTAL_COLOR_PRESETS.map((p) => [p.key, p])
);
const ICON_MAP = new Map<string, PortalIconPreset>(
  PORTAL_ICON_PRESETS.map((p) => [p.key, p])
);

const VIVID_COLOR_KEYS = PORTAL_COLOR_PRESETS.filter((p) => p.key !== "slate").map((p) => p.key);
const DIRECT_INFRA_CODES = new Set(["ad", "m365", "pfsense_ho", "pfsense_fac", "sap_b1", "wa_rdt2"]);
const DIRECT_INFRA_TYPES = new Set(["AD_PROXY", "SAP_B1", "M365", "PFSENSE", "RDP"]);

function isRelevantBrandingPeer(app: PortalBrandingInput): boolean {
  if (app.is_active === false) return false;
  if (app.sso_enabled === false) return false;
  const code = (app.app_code || "").toLowerCase();
  const ctype = (app.connector_type || "").toUpperCase();
  if (DIRECT_INFRA_CODES.has(code) && code !== "wa_rdt2") return false;
  if (DIRECT_INFRA_TYPES.has(ctype) && ctype !== "RDP") return false;
  return true;
}

function stableHash(str: string): number {
  let h = 0;
  for (let i = 0; i < str.length; i++) {
    h = (h * 31 + str.charCodeAt(i)) >>> 0;
  }
  return h;
}

function resolveColorKey(
  app: PortalBrandingInput,
  usedColors?: Set<string>
): string {
  const explicit = (app.portal_color || "").trim().toLowerCase();
  if (explicit && COLOR_MAP.has(explicit)) return explicit;

  const code = (app.app_code || "").trim().toLowerCase();
  const def = DEFAULT_SPOKE_PORTAL_BRANDING[code];
  if (def && COLOR_MAP.has(def[0])) return def[0];

  if (usedColors) {
    const unused = VIVID_COLOR_KEYS.find((k) => !usedColors.has(k));
    if (unused) return unused;
  }
  return VIVID_COLOR_KEYS[stableHash(code || "app") % VIVID_COLOR_KEYS.length];
}

function resolveIconKey(
  app: PortalBrandingInput,
  usedIcons?: Set<string>
): string {
  const explicit = (app.portal_icon || "").trim().toLowerCase();
  if (explicit && ICON_MAP.has(explicit)) return explicit;

  const code = (app.app_code || "").trim().toLowerCase();
  const def = DEFAULT_SPOKE_PORTAL_BRANDING[code];
  if (def && ICON_MAP.has(def[1])) return def[1];

  if (usedIcons) {
    const unused = PORTAL_ICON_PRESETS.find((p) => !usedIcons.has(p.key));
    if (unused) return unused.key;
  }
  return PORTAL_ICON_PRESETS[stableHash(code || "app") % PORTAL_ICON_PRESETS.length].key;
}

export function resolvePortalTheme(
  app: PortalBrandingInput,
  allApps?: PortalBrandingInput[]
): ResolvedPortalTheme {
  const appCodeLow = (app.app_code || "").trim().toLowerCase();
  let usedColors: Set<string> | undefined;
  let usedIcons: Set<string> | undefined;

  if (allApps && allApps.length > 0) {
    usedColors = new Set<string>();
    usedIcons = new Set<string>();
    for (const peer of allApps) {
      const peerCodeLow = (peer.app_code || "").trim().toLowerCase();
      if (peerCodeLow === appCodeLow) continue;
      const peerColor = (peer.portal_color || "").trim().toLowerCase();
      if (peerColor && COLOR_MAP.has(peerColor)) {
        usedColors.add(peerColor);
      } else if (DEFAULT_SPOKE_PORTAL_BRANDING[peerCodeLow]) {
        usedColors.add(DEFAULT_SPOKE_PORTAL_BRANDING[peerCodeLow][0]);
      }
      const peerIcon = (peer.portal_icon || "").trim().toLowerCase();
      if (peerIcon && ICON_MAP.has(peerIcon)) {
        usedIcons.add(peerIcon);
      } else if (DEFAULT_SPOKE_PORTAL_BRANDING[peerCodeLow]) {
        usedIcons.add(DEFAULT_SPOKE_PORTAL_BRANDING[peerCodeLow][1]);
      }
    }
  }

  const colorKey = resolveColorKey(app, usedColors);
  const iconKey = resolveIconKey(app, usedIcons);
  const colorPreset = COLOR_MAP.get(colorKey) || PORTAL_COLOR_PRESETS[PORTAL_COLOR_PRESETS.length - 1];
  const iconPreset = ICON_MAP.get(iconKey) || ICON_MAP.get("layers")!;
  const logoRaw = (app.portal_logo_url || "").trim();

  return {
    colorKey,
    iconKey,
    colorPreset,
    iconPreset,
    logoUrl: logoRaw || null,
  };
}

export function getAutoSuggestedBranding(existingApps: PortalBrandingInput[]): {
  portal_color: string;
  portal_icon: string;
} {
  const usedColors = new Set<string>();
  const usedIcons = new Set<string>();
  for (const app of existingApps) {
    if (!isRelevantBrandingPeer(app)) continue;
    const t = resolvePortalTheme(app);
    usedColors.add(t.colorKey);
    usedIcons.add(t.iconKey);
  }
  const color = VIVID_COLOR_KEYS.find((k) => !usedColors.has(k)) || VIVID_COLOR_KEYS[0];
  const icon = PORTAL_ICON_PRESETS.find((p) => !usedIcons.has(p.key))?.key || "layers";
  return { portal_color: color, portal_icon: icon };
}

export function getColorConflicts(
  colorKey: string,
  currentAppId: number | null | undefined,
  allApps: PortalBrandingInput[],
  currentAppCode?: string
): PortalBrandingInput[] {
  const target = (colorKey || "").trim().toLowerCase();
  if (!target) return [];
  const curCode = (currentAppCode || "").trim().toLowerCase();
  return allApps.filter((peer) => {
    if (!isRelevantBrandingPeer(peer)) return false;
    if (currentAppId != null && peer.id === currentAppId) return false;
    if (currentAppId == null && curCode && (peer.app_code || "").toLowerCase() === curCode) return false;
    const resolved = resolvePortalTheme(peer);
    return resolved.colorKey === target;
  });
}

export function getIconConflicts(
  iconKey: string,
  currentAppId: number | null | undefined,
  allApps: PortalBrandingInput[],
  currentAppCode?: string
): PortalBrandingInput[] {
  const target = (iconKey || "").trim().toLowerCase();
  if (!target) return [];
  const curCode = (currentAppCode || "").trim().toLowerCase();
  return allApps.filter((peer) => {
    if (!isRelevantBrandingPeer(peer)) return false;
    if (currentAppId != null && peer.id === currentAppId) return false;
    if (currentAppId == null && curCode && (peer.app_code || "").toLowerCase() === curCode) return false;
    const resolved = resolvePortalTheme(peer);
    return resolved.iconKey === target;
  });
}

export function getNextAvailableColor(
  currentAppId: number | null | undefined,
  allApps: PortalBrandingInput[],
  currentAppCode?: string
): string {
  const used = new Set<string>();
  const curCode = (currentAppCode || "").trim().toLowerCase();
  for (const peer of allApps) {
    if (!isRelevantBrandingPeer(peer)) continue;
    if (currentAppId != null && peer.id === currentAppId) continue;
    if (currentAppId == null && curCode && (peer.app_code || "").toLowerCase() === curCode) continue;
    used.add(resolvePortalTheme(peer).colorKey);
  }
  return VIVID_COLOR_KEYS.find((k) => !used.has(k)) || VIVID_COLOR_KEYS[0];
}

export function getNextAvailableIcon(
  currentAppId: number | null | undefined,
  allApps: PortalBrandingInput[],
  currentAppCode?: string
): string {
  const used = new Set<string>();
  const curCode = (currentAppCode || "").trim().toLowerCase();
  for (const peer of allApps) {
    if (!isRelevantBrandingPeer(peer)) continue;
    if (currentAppId != null && peer.id === currentAppId) continue;
    if (currentAppId == null && curCode && (peer.app_code || "").toLowerCase() === curCode) continue;
    used.add(resolvePortalTheme(peer).iconKey);
  }
  return PORTAL_ICON_PRESETS.find((p) => !used.has(p.key))?.key || "layers";
}

export function PortalAppIcon({
  app,
  theme,
  size = "md",
  grayscale = false,
  isDark = false,
  className = "",
}: {
  app: PortalBrandingInput;
  theme?: ResolvedPortalTheme;
  size?: "sm" | "md" | "lg";
  grayscale?: boolean;
  isDark?: boolean;
  className?: string;
}) {
  const resolved = theme || resolvePortalTheme(app);
  const [imgError, setImgError] = useState(false);

  useEffect(() => {
    setImgError(false);
  }, [resolved.logoUrl]);

  const sizeClass =
    size === "sm"
      ? "w-10 h-10 rounded-lg"
      : size === "lg"
      ? "w-12 h-12 rounded-xl"
      : "w-11 h-11 rounded-xl";

  const iconSizeClass =
    size === "sm" ? "w-5 h-5" : size === "lg" ? "w-6 h-6" : "w-5.5 h-5.5";

  const ringClass = isDark ? "ring-2 ring-slate-800" : "ring-2 ring-white";

  if (resolved.logoUrl && !imgError) {
    return (
      <div
        className={`${sizeClass} flex items-center justify-center shrink-0 overflow-hidden p-1.5 transition-transform duration-200 ${ringClass} ${
          grayscale
            ? isDark
              ? "bg-slate-800 grayscale opacity-70"
              : "bg-slate-200 grayscale opacity-75"
            : isDark
            ? "bg-white/95 shadow-md"
            : "bg-white border border-slate-200/80 shadow-sm"
        } ${className}`}
      >
        {/* eslint-disable-next-line @next/next/no-img-element */}
        <img
          src={resolved.logoUrl}
          alt={app.app_name || app.app_code}
          className="w-full h-full object-contain rounded-sm"
          onError={() => setImgError(true)}
        />
      </div>
    );
  }

  const IconComp = resolved.iconPreset.Icon;
  return (
    <div
      className={`${sizeClass} flex items-center justify-center shrink-0 transition-transform duration-200 ${ringClass} ${
        grayscale
          ? isDark
            ? "bg-slate-800 text-slate-500 shadow-none grayscale"
            : "bg-slate-200 text-slate-400 shadow-none grayscale"
          : `${resolved.colorPreset.iconContainer} text-white`
      } ${className}`}
    >
      <IconComp className={`${iconSizeClass} ${grayscale ? "" : "text-white"}`} />
    </div>
  );
}
