"use client";

import React, { useState, useEffect, Suspense } from "react";
import { useSearchParams } from "next/navigation";
import {
  ShieldCheck,
  Lock,
  ArrowRight,
  AlertTriangle,
  CheckCircle2,
  Building2,
  Sparkles,
  KeyRound,
  Eye,
  EyeOff,
  Fingerprint,
  ScanFace,
  RefreshCw,
  Info,
  UserCheck,
} from "lucide-react";
import { api, AuthorizeMeta } from "@/lib/api";
import {
  authenticateOidcWithPasskey,
  getBiometricLabel,
  isPasskeyEnrolledOnDevice,
  isWebAuthnSupported,
} from "@/lib/webauthn";
import {
  checkSessionExpiration,
  clearSessionStorage,
  getJwtIssuedAtMs,
  markSessionActivity,
  revokeServerSessionBestEffort,
} from "@/lib/session";

function AuthorizeContent() {
  const searchParams = useSearchParams();

  const responseType = searchParams.get("response_type") || "code";
  const clientId = searchParams.get("client_id") || "";
  const redirectUri = searchParams.get("redirect_uri") || "";
  const scope = searchParams.get("scope") || "openid profile email";
  const state = searchParams.get("state") || "";
  const codeChallenge = searchParams.get("code_challenge") || "";
  const codeChallengeMethod = searchParams.get("code_challenge_method") || "S256";
  const nonce = searchParams.get("nonce") || "";
  const prompt = searchParams.get("prompt") || "";
  const maxAgeParam = searchParams.get("max_age") || "";
  const reasonParam = searchParams.get("reason") || "";

  const [meta, setMeta] = useState<AuthorizeMeta | null>(null);
  const [reauthNotice, setReauthNotice] = useState<string | null>(null);
  const [loadingMeta, setLoadingMeta] = useState(true);
  const [validationError, setValidationError] = useState<string | null>(null);

  // Seamless SSO states
  const [checkingSeamless, setCheckingSeamless] = useState(false);
  const [seamlessUser, setSeamlessUser] = useState<{
    username: string;
    full_name: string;
    department?: string;
  } | null>(null);
  const [switchAccount, setSwitchAccount] = useState(false);

  // Form states
  const [username, setUsername] = useState("");
  const [password, setPassword] = useState("");
  const [showPassword, setShowPassword] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [loginError, setLoginError] = useState<string | null>(null);
  const [redirecting, setRedirecting] = useState(false);
  const [redirectTarget, setRedirectTarget] = useState<string | null>(null);
  const [passkeySupported, setPasskeySupported] = useState(false);
  const [passkeyEnrolled, setPasskeyEnrolled] = useState(false);
  const [biometricLabel, setBiometricLabel] = useState("Face ID / Passkey");
  const [passkeyLoading, setPasskeyLoading] = useState(false);

  useEffect(() => {
    setPasskeySupported(isWebAuthnSupported());
    setPasskeyEnrolled(isPasskeyEnrolledOnDevice());
    setBiometricLabel(getBiometricLabel());
  }, []);

  useEffect(() => {
    if (!clientId || !redirectUri) {
      setValidationError("พารามิเตอร์ไม่ครบถ้วน: จำเป็นต้องระบุ 'client_id' และ 'redirect_uri'");
      setLoadingMeta(false);
      return;
    }

    const checkMetaAndSession = async () => {
      setLoadingMeta(true);
      setValidationError(null);

      let fetchedMeta: AuthorizeMeta | null = null;
      try {
        const metaQuery: Record<string, string> = {
          response_type: responseType,
          client_id: clientId,
          redirect_uri: redirectUri,
          scope,
          state,
          nonce,
          code_challenge: codeChallenge,
          code_challenge_method: codeChallengeMethod,
        };
        if (prompt) metaQuery.prompt = prompt;
        if (maxAgeParam) metaQuery.max_age = maxAgeParam;
        if (reasonParam) metaQuery.reason = reasonParam;
        fetchedMeta = await api.getAuthorizeMeta(metaQuery);
        setMeta(fetchedMeta);
      } catch (err: any) {
        console.error("Authorize check error:", err);
        setValidationError(
          err.message || "ไม่สามารถยืนยันข้อมูล Spoke Client ได้ หรือ Redirect URI ไม่ตรงกับที่ลงทะเบียนไว้"
        );
        setLoadingMeta(false);
        return;
      }

      // Check if user already has a valid, non-expired, non-idle CIAM JWT token
      const savedToken = typeof window !== "undefined" ? localStorage.getItem("ciam_token") : null;
      const savedUserStr = typeof window !== "undefined" ? localStorage.getItem("ciam_user") : null;
      const sessionCheck = checkSessionExpiration();
      const parsedMaxAge = maxAgeParam !== "" && !Number.isNaN(Number(maxAgeParam)) ? Number(maxAgeParam) : undefined;
      const issuedAtMs = getJwtIssuedAtMs(savedToken);
      const maxAgeExceeded =
        parsedMaxAge !== undefined &&
        (parsedMaxAge <= 0 ||
          !issuedAtMs ||
          (Date.now() - issuedAtMs) / 1000 > parsedMaxAge);

      const forceReauth =
        prompt.trim().toLowerCase() === "login" ||
        reasonParam.trim().toLowerCase() === "idle_timeout" ||
        maxAgeExceeded;

      if (forceReauth || sessionCheck.expired) {
        const isIdleReason =
          reasonParam.trim().toLowerCase() === "idle_timeout" ||
          sessionCheck.reason === "idle_timeout";
        if (savedToken) {
          revokeServerSessionBestEffort(isIdleReason ? "idle_timeout" : "reauth");
          clearSessionStorage();
        }
        if (isIdleReason) {
          setReauthNotice(
            "เซสชันหมดเวลาเนื่องจากไม่มีการใช้งานเกินกำหนด (Idle Timeout) กรุณายืนยันตัวตนด้วยรหัสผ่านใหม่อีกครั้งเพื่อความปลอดภัย"
          );
        } else if (prompt.trim().toLowerCase() === "login" || maxAgeExceeded) {
          setReauthNotice(
            "ระบบลูกต้องการให้ยืนยันตัวตนใหม่อีกครั้ง กรุณากรอกชื่อผู้ใช้และรหัสผ่าน"
          );
        } else {
          setReauthNotice(null);
        }
        setCheckingSeamless(false);
        setSeamlessUser(null);
        setLoadingMeta(false);
        return;
      }

      if (savedToken && !sessionCheck.expired && !switchAccount) {
        let cachedUser = null;
        try {
          if (savedUserStr) cachedUser = JSON.parse(savedUserStr);
        } catch {
          // ignore parse error
        }

        if (cachedUser) {
          setSeamlessUser(cachedUser);
        }
        setCheckingSeamless(true);
        setLoadingMeta(false);

        try {
          const ssoRes = await api.submitSeamlessAuthorize({
            client_id: clientId,
            redirect_uri: redirectUri,
            scope,
            state: state || undefined,
            nonce: nonce || undefined,
            code_challenge: codeChallenge || undefined,
            code_challenge_method: codeChallengeMethod || undefined,
            prompt: prompt || undefined,
            max_age: parsedMaxAge,
            reason: reasonParam || undefined,
          });

          if (ssoRes.status === "SUCCESS" && ssoRes.redirect_to) {
            markSessionActivity();
            if (ssoRes.user) {
              setSeamlessUser(ssoRes.user);
            }
            setRedirecting(true);
            setRedirectTarget(ssoRes.redirect_to);
            setTimeout(() => {
              window.location.href = ssoRes.redirect_to;
            }, 800);
            return;
          }
        } catch (err: any) {
          console.warn("Seamless SSO attempt failed:", err);
          if (
            err.status === 403 ||
            (typeof err.message === "string" &&
              (err.message.includes("สิทธิ์") || err.message.includes("ระงับ")))
          ) {
            setValidationError(err.message || "ท่านไม่ได้รับสิทธิ์เข้าใช้งานระบบนี้");
            setCheckingSeamless(false);
            return;
          }

          // In case session expired (401) or invalid, silently clear and drop back to login form
          clearSessionStorage();
          setCheckingSeamless(false);
          setSeamlessUser(null);
        }
      } else {
        setLoadingMeta(false);
      }
    };

    checkMetaAndSession();
  }, [clientId, redirectUri, responseType, scope, state, nonce, codeChallenge, codeChallengeMethod, prompt, maxAgeParam, reasonParam, switchAccount]);

  const handleSwitchAccount = () => {
    clearSessionStorage();
    setSwitchAccount(true);
    setCheckingSeamless(false);
    setSeamlessUser(null);
    setLoginError(null);
  };

  const handleLogin = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!username.trim() || !password) {
      setLoginError("กรุณากรอกชื่อผู้ใช้และรหัสผ่าน");
      return;
    }

    setSubmitting(true);
    setLoginError(null);

    try {
      const res = await api.submitAuthorizeLogin({
        username: username.trim(),
        password,
        client_id: clientId,
        redirect_uri: redirectUri,
        scope,
        state: state || undefined,
        nonce: nonce || undefined,
        code_challenge: codeChallenge || undefined,
        code_challenge_method: codeChallengeMethod || undefined,
      });

      if (res.status === "SUCCESS" && res.redirect_to) {
        // Save token and user for subsequent Seamless SSO across apps
        if (typeof window !== "undefined") {
          if (res.access_token) {
            localStorage.setItem("ciam_token", res.access_token);
          }
          if (res.user) {
            localStorage.setItem("ciam_user", JSON.stringify(res.user));
          }
          markSessionActivity();
        }

        if (res.user) {
          setSeamlessUser(res.user);
        }
        setRedirecting(true);
        setRedirectTarget(res.redirect_to);
        // Smooth transition before redirect
        setTimeout(() => {
          window.location.href = res.redirect_to;
        }, 1000);
      }
    } catch (err: any) {
      console.error("Authorize login failed:", err);
      setLoginError(err.message || "ชื่อผู้ใช้หรือรหัสผ่าน Active Directory ไม่ถูกต้อง");
      setSubmitting(false);
    }
  };

  const handlePasskeyLogin = async () => {
    setPasskeyLoading(true);
    setLoginError(null);
    try {
      const res = await authenticateOidcWithPasskey(
        {
          client_id: clientId,
          redirect_uri: redirectUri,
          scope,
          state: state || undefined,
          nonce: nonce || undefined,
          code_challenge: codeChallenge || undefined,
          code_challenge_method: codeChallengeMethod || undefined,
        },
        username.trim() || undefined
      );
      if (res.status === "SUCCESS" && res.redirect_to) {
        if (typeof window !== "undefined") {
          if (res.access_token) localStorage.setItem("ciam_token", res.access_token);
          if (res.user) localStorage.setItem("ciam_user", JSON.stringify(res.user));
          markSessionActivity();
        }
        if (res.user) setSeamlessUser(res.user);
        setRedirecting(true);
        setRedirectTarget(res.redirect_to);
        setTimeout(() => {
          window.location.href = res.redirect_to;
        }, 700);
      }
    } catch (err: any) {
      setLoginError(err.message || "ไม่สามารถยืนยันตัวตนด้วย Face ID / Passkey ได้");
      setPasskeyLoading(false);
    }
  };

  return (
    <div className="min-h-[100dvh] bg-gradient-to-br from-[#070d1e] via-[#0b1426] to-[#0f2347] flex flex-col items-center justify-center px-3.5 py-6 sm:p-4 pb-[max(1.5rem,env(safe-area-inset-bottom))] text-slate-100 relative overflow-x-clip">
      {/* Background ambient lighting */}
      <div className="absolute top-1/4 left-1/2 -translate-x-1/2 -translate-y-1/2 w-[550px] h-[550px] bg-blue-600/15 rounded-full blur-[120px] pointer-events-none" />
      <div className="absolute bottom-10 right-10 w-96 h-96 bg-cyan-500/10 rounded-full blur-3xl pointer-events-none" />

      {/* Main Container */}
      <div className="relative z-10 w-full max-w-md">
        {/* Brand Header */}
        <div className="text-center mb-4 sm:mb-6 space-y-2">
          <div className="inline-flex items-center justify-center w-12 h-12 sm:w-14 sm:h-14 rounded-2xl bg-gradient-to-tr from-blue-600 to-cyan-500 shadow-xl shadow-blue-500/30 ring-4 ring-blue-500/20 mb-1">
            <ShieldCheck className="w-7 h-7 sm:w-8 sm:h-8 text-white" />
          </div>
          <h1 className="text-lg sm:text-xl font-extrabold text-white tracking-tight">
            Window Asia Central IAM
          </h1>
          <p className="text-xs text-slate-400">
            ระบบยืนยันตัวตนกลาง Single Sign-On (OIDC / OAuth 2.0)
          </p>
        </div>

        {/* Card Box */}
        <div className="bg-slate-900/80 backdrop-blur-xl border border-slate-700/80 rounded-2xl shadow-2xl p-5 sm:p-8 space-y-5 sm:space-y-6">
          {/* Loading Meta State */}
          {loadingMeta && (
            <div className="py-12 text-center space-y-3">
              <RefreshCw className="w-8 h-8 text-blue-400 animate-spin mx-auto" />
              <p className="text-xs text-slate-400 font-medium">
                กำลังตรวจสอบความปลอดภัยและสิทธิ์ของระบบลูก...
              </p>
            </div>
          )}

          {/* Validation Error State */}
          {!loadingMeta && validationError && (
            <div className="space-y-4">
              <div className="p-4 rounded-xl bg-rose-500/15 border border-rose-500/30 text-rose-300 space-y-2">
                <div className="flex items-center gap-2 font-bold text-sm text-rose-200">
                  <AlertTriangle className="w-5 h-5 text-rose-400 shrink-0" />
                  <span>คำขอเข้าสู่ระบบไม่ถูกต้อง (Access Denied)</span>
                </div>
                <p className="text-xs leading-relaxed text-rose-300">
                  {validationError}
                </p>
              </div>

              <div className="text-[11px] sm:text-xs text-slate-400 space-y-1 bg-slate-950/60 p-3 rounded-lg border border-slate-800 font-mono">
                <div className="break-all">Client ID: {clientId || "None"}</div>
                <div className="break-all">Redirect URI: {redirectUri || "None"}</div>
              </div>

              <div className="flex flex-col sm:flex-row gap-2.5">
                <button
                  onClick={() => window.history.back()}
                  className="flex-1 min-h-[44px] py-2.5 rounded-xl bg-slate-800 hover:bg-slate-700 text-slate-300 text-xs font-semibold transition-colors cursor-pointer"
                >
                  ย้อนกลับ
                </button>
                <button
                  onClick={handleSwitchAccount}
                  className="flex-1 min-h-[44px] py-2.5 rounded-xl bg-blue-600 hover:bg-blue-500 text-white text-xs font-semibold transition-colors cursor-pointer"
                >
                  สลับบัญชีผู้ใช้
                </button>
              </div>
            </div>
          )}

          {/* Seamless SSO In-Progress State */}
          {!loadingMeta && !validationError && checkingSeamless && !redirecting && (
            <div className="py-8 text-center space-y-5 animate-in fade-in duration-300">
              <div className="w-16 h-16 bg-blue-500/20 border border-blue-400/40 rounded-full flex items-center justify-center mx-auto text-blue-400 ring-8 ring-blue-500/10">
                <RefreshCw className="w-8 h-8 animate-spin text-blue-400" />
              </div>
              <div className="space-y-2">
                <div className="inline-flex items-center gap-1.5 px-3 py-1 rounded-full bg-emerald-500/15 border border-emerald-500/30 text-emerald-300 text-xs font-semibold">
                  <UserCheck className="w-3.5 h-3.5 text-emerald-400" />
                  <span>ตรวจพบเซสชันการเข้าสู่ระบบ (Active Session)</span>
                </div>
                <h3 className="text-base font-bold text-white pt-1">
                  {seamlessUser ? `กำลังเข้าสู่ระบบในชื่อ ${seamlessUser.full_name || seamlessUser.username}` : "กำลังยืนยันตัวตนอัตโนมัติ..."}
                </h3>
                <p className="text-xs text-slate-400 leading-relaxed max-w-xs mx-auto">
                  กำลังนำทางกลับสู่ระบบ <span className="text-blue-300 font-semibold">{meta?.app_name || "เป้าหมาย"}</span> โดยไม่ต้องกรอกรหัสผ่านซ้ำ...
                </p>
              </div>

              <div className="w-full max-w-[12rem] h-1.5 bg-slate-800 rounded-full overflow-hidden mx-auto">
                <div className="w-full h-full bg-gradient-to-r from-blue-500 via-cyan-400 to-blue-500 animate-pulse" />
              </div>

              <div className="pt-2">
                <button
                  type="button"
                  onClick={handleSwitchAccount}
                  className="py-2 px-3 inline-block text-xs text-slate-400 hover:text-slate-200 underline underline-offset-4 transition-colors cursor-pointer"
                >
                  ไม่ใช่บัญชีของคุณ? สลับบัญชี / เข้าสู่ระบบด้วยบัญชีอื่น
                </button>
              </div>
            </div>
          )}

          {/* Redirecting Success State */}
          {!loadingMeta && !validationError && redirecting && (
            <div className="py-10 text-center space-y-4 animate-in fade-in zoom-in duration-300">
              <div className="w-16 h-16 bg-emerald-500/20 border border-emerald-400/30 rounded-full flex items-center justify-center mx-auto text-emerald-400 ring-8 ring-emerald-500/10">
                <CheckCircle2 className="w-9 h-9 animate-bounce text-emerald-400" />
              </div>
              <div className="space-y-1">
                <h3 className="text-base font-bold text-white">
                  {seamlessUser ? `ยืนยันตัวตนสำเร็จ: ${seamlessUser.full_name || seamlessUser.username}` : "ยืนยันตัวตนสำเร็จ!"}
                </h3>
                <p className="text-xs text-slate-400">
                  กำลังนำทางกลับสู่ระบบ <span className="text-white font-medium">{meta?.app_name || "เป้าหมาย"}</span>...
                </p>
              </div>
              <div className="w-full max-w-[12rem] h-1.5 bg-slate-800 rounded-full overflow-hidden mx-auto">
                <div className="w-full h-full bg-gradient-to-r from-blue-500 to-emerald-400 animate-pulse" />
              </div>
            </div>
          )}

          {/* Ready & Active Login Form */}
          {!loadingMeta && !validationError && !checkingSeamless && !redirecting && meta && (
            <>
              {/* Spoke Application Banner */}
              <div className="p-3.5 rounded-xl bg-blue-500/10 border border-blue-500/20 text-slate-300 space-y-1.5">
                <div className="flex flex-wrap items-center justify-between gap-1.5">
                  <span className="text-[11px] font-semibold text-blue-400 uppercase tracking-wider">
                    กำลังขอสิทธิ์เข้าสู่ระบบ:
                  </span>
                  <span className="px-2 py-0.5 rounded bg-blue-500/20 text-blue-300 text-[10px] font-bold">
                    SSO Active
                  </span>
                </div>
                <div className="text-sm font-bold text-white flex items-center gap-2 min-w-0">
                  <Building2 className="w-4 h-4 text-blue-400 shrink-0" />
                  <span className="break-words min-w-0">{meta.app_name}</span>
                </div>
              </div>

              {/* Re-auth / Idle Timeout Notice */}
              {reauthNotice && !loginError && (
                <div className="p-3 rounded-lg bg-amber-500/15 border border-amber-500/30 text-amber-200 text-xs flex items-start gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 text-amber-400 mt-0.5" />
                  <span>{reauthNotice}</span>
                </div>
              )}

              {/* Login Error Alert */}
              {loginError && (
                <div className="p-3 rounded-lg bg-rose-500/15 border border-rose-500/30 text-rose-300 text-xs flex items-center gap-2">
                  <AlertTriangle className="w-4 h-4 shrink-0 text-rose-400" />
                  <span>{loginError}</span>
                </div>
              )}

              {/* Credentials Form */}
              <form onSubmit={handleLogin} className="space-y-4">
                <div className="space-y-1.5">
                  <label htmlFor="sso-username" className="text-xs font-semibold text-slate-300 flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
                    <span>ชื่อผู้ใช้ (AD Username)</span>
                    <span className="text-[11px] text-slate-500 font-normal">เช่น admin, Chaiwat.N</span>
                  </label>
                  <div className="relative">
                    <Fingerprint className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                    <input
                      id="sso-username"
                      name="username"
                      type="text"
                      value={username}
                      onChange={(e) => setUsername(e.target.value)}
                      placeholder="กรอกชื่อผู้ใช้ (AD Username)..."
                      required
                      autoComplete="username"
                      autoCapitalize="none"
                      autoCorrect="off"
                      spellCheck={false}
                      enterKeyHint="next"
                      className="w-full pl-10 pr-4 py-3 sm:py-2.5 bg-slate-950/70 border border-slate-700 rounded-xl text-base sm:text-sm text-white placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/40 focus:border-blue-500 transition-all [color-scheme:dark]"
                    />
                  </div>
                </div>

                <div className="space-y-1.5">
                  <label htmlFor="sso-password" className="text-xs font-semibold text-slate-300 flex flex-wrap items-center justify-between gap-x-2 gap-y-0.5">
                    <span>รหัสผ่าน (Password)</span>
                    <span className="text-[11px] text-blue-400/80">
                      รหัสผ่าน Active Directory
                    </span>
                  </label>
                  <div className="relative">
                    <Lock className="w-4 h-4 text-slate-400 absolute left-3.5 top-1/2 -translate-y-1/2 pointer-events-none" />
                    <input
                      id="sso-password"
                      name="password"
                      type={showPassword ? "text" : "password"}
                      value={password}
                      onChange={(e) => setPassword(e.target.value)}
                      placeholder="กรอกรหัสผ่านของคุณ..."
                      required
                      autoComplete="current-password"
                      enterKeyHint="go"
                      className="w-full pl-10 pr-12 py-3 sm:py-2.5 bg-slate-950/70 border border-slate-700 rounded-xl text-base sm:text-sm text-white placeholder:text-slate-500 focus:outline-none focus:ring-2 focus:ring-blue-500/40 focus:border-blue-500 transition-all [color-scheme:dark]"
                    />
                    <button
                      type="button"
                      onClick={() => setShowPassword(!showPassword)}
                      tabIndex={-1}
                      className="absolute inset-y-0 right-0 w-11 flex items-center justify-center text-slate-400 hover:text-slate-200 transition-colors cursor-pointer"
                      title={showPassword ? "ซ่อนรหัสผ่าน" : "แสดงรหัสผ่าน"}
                      aria-label={showPassword ? "ซ่อนรหัสผ่าน" : "แสดงรหัสผ่าน"}
                    >
                      {showPassword ? <EyeOff className="w-4 h-4" /> : <Eye className="w-4 h-4" />}
                    </button>
                  </div>
                </div>

                {/* Submit Action */}
                <button
                  type="submit"
                  disabled={submitting}
                  className="w-full min-h-[48px] py-3.5 sm:py-3 px-4 rounded-xl bg-gradient-to-r from-blue-600 to-blue-500 hover:from-blue-500 hover:to-blue-400 text-white font-bold text-base sm:text-sm shadow-lg shadow-blue-600/30 flex items-center justify-center gap-2 transition-all active:scale-98 disabled:opacity-70 cursor-pointer"
                >
                  {submitting ? (
                    <>
                      <RefreshCw className="w-4 h-4 animate-spin" />
                      <span>กำลังยืนยันตัวตน...</span>
                    </>
                  ) : (
                    <>
                      <span>
                        ยืนยันตัวตนและเข้าสู่ระบบ <span className="hidden sm:inline">(Sign In)</span>
                      </span>
                      <ArrowRight className="w-4 h-4" />
                    </>
                  )}
                </button>

                {passkeySupported && (
                  <div className="pt-1 space-y-2.5">
                    <div className="relative flex items-center justify-center">
                      <div className="border-t border-slate-700/80 w-full" />
                      <span className="px-2.5 text-[11px] text-slate-400 shrink-0">หรือ</span>
                      <div className="border-t border-slate-700/80 w-full" />
                    </div>
                    <button
                      type="button"
                      onClick={handlePasskeyLogin}
                      disabled={submitting || passkeyLoading}
                      className={`w-full min-h-[48px] py-3 sm:py-2.5 px-4 rounded-xl border text-sm font-bold flex items-center justify-center gap-2 transition-all active:scale-98 disabled:opacity-60 cursor-pointer ${
                        passkeyEnrolled
                          ? "bg-sky-500/20 hover:bg-sky-500/30 border-sky-400/50 text-sky-200"
                          : "bg-slate-800/80 hover:bg-slate-800 border-slate-700 text-slate-200"
                      }`}
                    >
                      {passkeyLoading ? (
                        <>
                          <RefreshCw className="w-4 h-4 animate-spin" />
                          <span>กำลังสแกน {biometricLabel}...</span>
                        </>
                      ) : (
                        <>
                          {biometricLabel.includes("Face ID") || biometricLabel.includes("Touch ID") ? (
                            <ScanFace className="w-4 h-4 text-sky-300" />
                          ) : (
                            <Fingerprint className="w-4 h-4 text-sky-300" />
                          )}
                          <span>เข้าสู่ระบบด้วย {biometricLabel}</span>
                        </>
                      )}
                    </button>
                  </div>
                )}
              </form>
            </>
          )}
        </div>

        {/* Security Footer */}
        <div className="mt-6 text-center text-[11px] text-slate-500 space-y-1">
          <p>Window Asia Public Company Limited • IT Security Division</p>
          <p className="font-mono text-slate-600">PKCE S256 Cryptographically Secured</p>
        </div>
      </div>
    </div>
  );
}

export default function AuthorizePage() {
  return (
    <Suspense
      fallback={
        <div className="min-h-[100dvh] bg-[#070d1e] flex items-center justify-center px-4 text-center text-slate-300 text-sm">
          <RefreshCw className="w-6 h-6 animate-spin text-blue-500 mr-2 shrink-0" />
          กำลังโหลดหน้าต่างยืนยันตัวตน...
        </div>
      }
    >
      <AuthorizeContent />
    </Suspense>
  );
}
