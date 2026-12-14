"use client";

import React, { useEffect, useState, Suspense } from "react";
import { useRouter, useSearchParams } from "next/navigation";
import { ShieldCheck, RefreshCw } from "lucide-react";
import {
  checkSessionExpiration,
  clearSessionStorage,
  revokeServerSessionBestEffort,
} from "@/lib/session";

function OAuthLogoutContent() {
  const router = useRouter();
  const searchParams = useSearchParams();
  const postLogoutRedirectUri =
    searchParams.get("post_logout_redirect_uri") ||
    searchParams.get("redirect_uri") ||
    "";
  const fullLogout = searchParams.get("full_logout") === "1";
  const returnToPortal = searchParams.get("return_to_portal") === "1";
  const reason = (searchParams.get("reason") || "").trim().toLowerCase();
  const [statusMode, setStatusMode] = useState<"portal" | "full_logout" | "idle_timeout">("portal");

  useEffect(() => {
    const sessionCheck = checkSessionExpiration();
    const isIdleTimeout = reason === "idle_timeout" || sessionCheck.reason === "idle_timeout";
    const hasSafeRedirectUri =
      Boolean(postLogoutRedirectUri) &&
      (postLogoutRedirectUri.startsWith("http://") ||
        postLogoutRedirectUri.startsWith("https://") ||
        (postLogoutRedirectUri.startsWith("/") && !postLogoutRedirectUri.startsWith("//")));

    // Full sign-out if explicitly requested, idle-timed out, or CIAM session is expired/missing
    if (fullLogout || isIdleTimeout || sessionCheck.expired) {
      setStatusMode(isIdleTimeout ? "idle_timeout" : "full_logout");
      revokeServerSessionBestEffort(isIdleTimeout ? "idle_timeout" : "manual");
      clearSessionStorage();
      const timer = setTimeout(() => {
        if (hasSafeRedirectUri) {
          window.location.replace(postLogoutRedirectUri);
        } else if (isIdleTimeout) {
          router.replace("/login?expired=1&reason=idle_timeout");
        } else {
          router.replace("/login");
        }
      }, 250);
      return () => clearTimeout(timer);
    }

    // Active CIAM session within 30-min window:
    // Return to /portal ONLY when explicitly requested via return_to_portal=1 (or when no redirect URI is given)
    if (returnToPortal || !hasSafeRedirectUri) {
      setStatusMode("portal");
      const timer = setTimeout(() => {
        router.replace("/portal");
      }, 250);
      return () => clearTimeout(timer);
    }

    setStatusMode("full_logout");
    const timer = setTimeout(() => {
      window.location.replace(postLogoutRedirectUri);
    }, 250);

    return () => clearTimeout(timer);
  }, [postLogoutRedirectUri, fullLogout, returnToPortal, reason, router]);

  return (
    <div className="min-h-[100dvh] bg-gradient-to-br from-[#070d1e] via-[#0b1426] to-[#0f2347] flex flex-col items-center justify-center px-4 py-6 text-slate-100">
      <div className="bg-slate-900/80 backdrop-blur-xl border border-slate-700/80 rounded-2xl shadow-2xl p-6 sm:p-8 max-w-md w-full text-center space-y-4">
        <div className="inline-flex items-center justify-center w-12 h-12 rounded-2xl bg-gradient-to-tr from-blue-600 to-cyan-500 shadow-lg mx-auto">
          <ShieldCheck className="w-6 h-6 text-white" />
        </div>
        <h1 className="text-lg font-extrabold text-white">
          {statusMode === "idle_timeout"
            ? "ออกจากระบบเพื่อความปลอดภัย (Idle Timeout)..."
            : statusMode === "full_logout"
            ? "กำลังออกจากระบบ Single Sign-On..."
            : "กำลังกลับสู่หน้า SSO App Portal..."}
        </h1>
        <p className="text-xs text-slate-400">
          {statusMode === "idle_timeout"
            ? "เซสชันหมดเวลาเนื่องจากไม่มีการใช้งาน ระบบได้เพิกถอนสิทธิ์กลางเรียบร้อยแล้ว กรุณาเข้าสู่ระบบใหม่อีกครั้ง"
            : statusMode === "full_logout"
            ? "ล้างข้อมูลเซสชันกลางเรียบร้อยแล้ว กำลังนำท่านไปยังหน้าเข้าสู่ระบบ"
            : "ออกจากระบบลูกเรียบร้อยแล้ว กำลังนำท่านกลับไปยังหน้า Central IAM SSO Portal"}
        </p>
        <RefreshCw className="w-5 h-5 text-sky-400 animate-spin mx-auto" />
      </div>
    </div>
  );
}

export default function OAuthLogoutPage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[100dvh] bg-[#070d1e] flex items-center justify-center px-4 text-center text-slate-300 text-sm">
          กำลังนำทางกลับสู่หน้า SSO Portal...
        </div>
      }
    >
      <OAuthLogoutContent />
    </Suspense>
  );
}
