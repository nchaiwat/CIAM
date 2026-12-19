"use client";

import React, { useState, useEffect } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { Menu, LogOut, User, Shield, PanelLeft, Rocket, Activity } from "lucide-react";
import { AdminUserOut, LiveHealthSnapshot, AdGatewayNodeHealth, ciamApi } from "@/lib/api";
import AdminProfileModal from "@/components/profile/AdminProfileModal";
import NotificationBell from "@/components/notifications/NotificationBell";
import { performManualLogout } from "@/lib/session";

interface HeaderProps {
  collapsed: boolean;
  setCollapsed: (collapsed: boolean) => void;
  setMobileOpen: (open: boolean) => void;
}

export default function Header({
  collapsed,
  setCollapsed,
  setMobileOpen,
}: HeaderProps) {
  const router = useRouter();
  const [currentUser, setCurrentUser] = useState<AdminUserOut | null>(null);
  const [profileModalOpen, setProfileModalOpen] = useState(false);
  const [profileModalTab, setProfileModalTab] = useState<"profile" | "telegram">("profile");
  const [liveHealth, setLiveHealth] = useState<LiveHealthSnapshot | null>(null);

  useEffect(() => {
    try {
      const stored = localStorage.getItem("ciam_user");
      if (stored) {
        setCurrentUser(JSON.parse(stored));
      }
    } catch {}

    // Check AD Gateway Cluster & SAP B1 Status
    const checkHealthStatus = async () => {
      try {
        const res = await ciamApi.getHealthMonitorStatus();
        if (res?.live_health) {
          setLiveHealth(res.live_health);
        }
      } catch (err) {
        console.warn("Could not check Live Health status:", err);
      }
    };

    checkHealthStatus();
    const timer = setInterval(checkHealthStatus, 30000);
    return () => clearInterval(timer);
  }, []);

  const adNodes: AdGatewayNodeHealth[] =
    liveHealth?.ad_sync_agent?.servers && liveHealth.ad_sync_agent.servers.length > 0
      ? liveHealth.ad_sync_agent.servers
      : liveHealth?.ad_sync_agent
      ? [
          {
            id: "ad-primary",
            name: "AD Sync Agent",
            short_label: "AD1",
            role_label: "PRIMARY",
            priority: 1,
            is_primary: true,
            url: liveHealth.ad_sync_agent.base_url,
            channel_type: "SSH_TUNNEL",
            enabled: true,
            is_online: liveHealth.ad_sync_agent.is_online,
            latency_ms: liveHealth.ad_sync_agent.latency_ms,
            message: liveHealth.ad_sync_agent.message,
          },
        ]
      : [];

  const sapHealth = liveHealth?.sap_b1 || null;

  const openHealthTab = () => {
    setProfileModalTab("telegram");
    setProfileModalOpen(true);
  };

  const openProfileTab = () => {
    setProfileModalTab("profile");
    setProfileModalOpen(true);
  };

  const handleLogout = () => {
    if (confirm("คุณต้องการออกจากระบบ Central IAM หรือไม่?")) {
      performManualLogout("/login");
    }
  };

  return (
    <header className="sticky top-0 z-30 h-11 bg-white/95 backdrop-blur-xs border-b border-slate-200 px-3 sm:px-5 flex items-center justify-between gap-2 shadow-2xs">
      {/* Left section: Toggle Sidebar + Live AD1/AD2.../SAP Status Pills */}
      <div className="flex items-center gap-1.5 sm:gap-2 min-w-0 overflow-x-auto scrollbar-none">
        {/* Mobile Toggle Button */}
        <button
          onClick={() => setMobileOpen(true)}
          className="lg:hidden p-1.5 rounded-md text-slate-600 hover:text-slate-900 hover:bg-slate-100 transition-colors shrink-0"
          title="เปิดเมนู"
        >
          <Menu className="w-4 h-4" />
        </button>

        {/* Desktop Toggle Button: "ซ่อนเมนู" */}
        <button
          onClick={() => setCollapsed(!collapsed)}
          className="hidden lg:flex items-center space-x-1.5 px-2.5 py-1 rounded-md border border-slate-200 bg-slate-50 hover:bg-slate-100 text-slate-700 text-[11px] font-bold transition-all shadow-2xs shrink-0"
          title={collapsed ? "ขยายเมนู" : "ซ่อนเมนู"}
        >
          <PanelLeft className="w-3.5 h-3.5 text-slate-600" />
          <span>{collapsed ? "แสดงเมนู" : "ซ่อนเมนู"}</span>
        </button>

        {/* Live Status Pills: AD1, AD2, ... + SAP B1 */}
        {!liveHealth ? (
          <div className="flex items-center space-x-1.5 px-2.5 py-0.5 rounded-full border border-slate-200 bg-slate-50 text-slate-500 text-[10px] font-semibold shrink-0">
            <Activity className="w-3 h-3 animate-pulse text-slate-400" />
            <span>กำลังตรวจสถานะ...</span>
          </div>
        ) : (
          <>
            {adNodes.map((node, idx) => {
              const label = node.short_label || `AD${idx + 1}`;
              return (
                <button
                  key={node.id || label}
                  type="button"
                  onClick={openHealthTab}
                  className={`flex items-center space-x-1.5 px-2.5 py-0.5 rounded-full border text-[11px] font-bold transition-all cursor-pointer shadow-2xs shrink-0 ${
                    node.is_online
                      ? "bg-emerald-50 border-emerald-300 text-emerald-800 hover:bg-emerald-100"
                      : "bg-rose-50 border-rose-300 text-rose-800 hover:bg-rose-100"
                  }`}
                  title={`${label} • ${node.name} (${node.role_label})\nURL: ${node.url}\nสถานะ: ${
                    node.is_online ? "ONLINE ปกติ" : "OFFLINE"
                  } • Latency: ${node.latency_ms || 0}ms\n${node.message || ""}`}
                >
                  <span className="relative flex h-2 w-2 shrink-0">
                    {node.is_online && (
                      <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                    )}
                    <span
                      className={`relative inline-flex rounded-full h-2 w-2 ${
                        node.is_online ? "bg-emerald-500" : "bg-rose-500"
                      }`}
                    ></span>
                  </span>
                  <span className="font-semibold">{label}</span>
                  <span
                    className={`font-mono text-[10px] px-1 rounded ${
                      node.is_online
                        ? "bg-emerald-100 text-emerald-900 font-extrabold"
                        : "bg-rose-100 text-rose-900 font-extrabold"
                    }`}
                  >
                    {node.is_online ? "ONLINE" : "OFFLINE"}
                  </span>
                  {node.latency_ms > 0 && (
                    <span
                      className={`hidden xl:inline text-[10px] font-mono ${
                        node.is_online ? "text-emerald-700" : "text-rose-700"
                      }`}
                    >
                      {node.latency_ms}ms
                    </span>
                  )}
                </button>
              );
            })}

            {sapHealth && (
              <button
                type="button"
                onClick={openHealthTab}
                className={`flex items-center space-x-1.5 px-2.5 py-0.5 rounded-full border text-[11px] font-bold transition-all cursor-pointer shadow-2xs shrink-0 ${
                  sapHealth.is_online
                    ? "bg-emerald-50 border-emerald-300 text-emerald-800 hover:bg-emerald-100"
                    : "bg-rose-50 border-rose-300 text-rose-800 hover:bg-rose-100"
                }`}
                title={`SAP Business One (ERP)\nURL: ${sapHealth.base_url}\nสถานะ: ${
                  sapHealth.is_online ? "ONLINE ปกติ" : "OFFLINE"
                } • Latency: ${sapHealth.latency_ms || 0}ms\n${sapHealth.message || ""}`}
              >
                <span className="relative flex h-2 w-2 shrink-0">
                  {sapHealth.is_online && (
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                  )}
                  <span
                    className={`relative inline-flex rounded-full h-2 w-2 ${
                      sapHealth.is_online ? "bg-emerald-500" : "bg-rose-500"
                    }`}
                  ></span>
                </span>
                <span className="font-semibold">SAP</span>
                <span
                  className={`font-mono text-[10px] px-1 rounded ${
                    sapHealth.is_online
                      ? "bg-emerald-100 text-emerald-900 font-extrabold"
                      : "bg-rose-100 text-rose-900 font-extrabold"
                  }`}
                >
                  {sapHealth.is_online ? "ONLINE" : "OFFLINE"}
                </span>
                {sapHealth.latency_ms > 0 && (
                  <span
                    className={`hidden xl:inline text-[10px] font-mono ${
                      sapHealth.is_online ? "text-emerald-700" : "text-rose-700"
                    }`}
                  >
                    {sapHealth.latency_ms}ms
                  </span>
                )}
              </button>
            )}
          </>
        )}
      </div>

      {/* Right section: Notification Bell + App Portal + User Profile + Logout (Icon Only) */}
      <div className="flex items-center space-x-2 sm:space-x-3 shrink-0">
        {/* PWA Web Push & Notification Inbox */}
        <NotificationBell variant="light" />

        {/* Quick App Portal Switcher */}
        <Link
          href="/portal"
          className="flex items-center space-x-1 px-2.5 py-1 rounded-md bg-sky-50 hover:bg-sky-100 border border-sky-200 text-sky-700 text-[11px] font-bold transition-all shadow-2xs"
          title="ไปยังหน้า App Portal (Single Sign-On สำหรับพนักงาน)"
        >
          <Rocket className="w-3 h-3 text-sky-600" />
          <span className="hidden sm:inline">App Portal</span>
        </Link>

        {/* User Profile Card */}
        <button
          onClick={openProfileTab}
          className="flex items-center space-x-2 pl-1.5 pr-2.5 py-0.5 rounded-lg hover:bg-slate-100/90 border border-transparent hover:border-slate-200 transition-all text-left cursor-pointer"
          title="คลิกเพื่อแก้ไขโปรไฟล์ & ตั้งค่าแจ้งเตือน Telegram"
        >
          <div className="w-7 h-7 rounded-full bg-blue-100 border border-blue-300 flex items-center justify-center text-blue-700 font-bold shadow-2xs relative">
            <User className="w-3.5 h-3.5" />
            <span className="absolute -bottom-0.5 -right-0.5 w-2 h-2 bg-emerald-500 border border-white rounded-full"></span>
          </div>
          <div className="leading-tight hidden sm:block">
            <div className="text-[11px] font-extrabold text-slate-900 leading-none">
              {currentUser?.full_name || "Chaiwat Nilawan"}
            </div>
            <div className="text-[9px] font-semibold text-blue-600 leading-none mt-0.5">
              {currentUser?.role || "SUPER_ADMIN"}
            </div>
          </div>
        </button>

        {/* Logout Button: Pure Icon Only (Point 7) */}
        <button
          onClick={handleLogout}
          className="p-1.5 rounded-md border border-slate-200 bg-white hover:bg-rose-50 hover:border-rose-300 hover:text-rose-700 text-slate-500 transition-all shadow-2xs cursor-pointer"
          title="ออกจากระบบ (Sign Out)"
        >
          <LogOut className="w-3.5 h-3.5 text-rose-600" />
        </button>
      </div>

      {/* Admin Profile & Telegram Health Monitor Modal */}
      <AdminProfileModal
        isOpen={profileModalOpen}
        onClose={() => setProfileModalOpen(false)}
        currentUser={currentUser}
        initialTab={profileModalTab}
        onUserUpdated={(updated) => setCurrentUser(updated)}
      />
    </header>
  );
}
