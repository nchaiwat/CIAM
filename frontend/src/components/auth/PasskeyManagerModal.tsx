"use client";

import React, { useEffect, useState } from "react";
import {
  X,
  ScanFace,
  Fingerprint,
  Plus,
  Trash2,
  ShieldCheck,
  RefreshCw,
  CheckCircle2,
  AlertTriangle,
  Cloud,
  Smartphone,
} from "lucide-react";
import { ciamApi, PasskeyCredentialItem } from "@/lib/api";
import {
  getBiometricLabel,
  getDefaultDeviceLabel,
  isPlatformAuthenticatorAvailable,
  isWebAuthnSupported,
  markPasskeyEnrolledOnDevice,
  registerPasskeyOnDevice,
} from "@/lib/webauthn";

interface PasskeyManagerModalProps {
  isOpen: boolean;
  onClose: () => void;
  onCountChanged?: (count: number) => void;
}

export default function PasskeyManagerModal({
  isOpen,
  onClose,
  onCountChanged,
}: PasskeyManagerModalProps) {
  const [passkeys, setPasskeys] = useState<PasskeyCredentialItem[]>([]);
  const [loading, setLoading] = useState(false);
  const [registering, setRegistering] = useState(false);
  const [deletingId, setDeletingId] = useState<number | null>(null);
  const [deviceLabel, setDeviceLabel] = useState("");
  const [supported, setSupported] = useState(true);
  const [platformReady, setPlatformReady] = useState(true);
  const [biometricLabel, setBiometricLabel] = useState("Face ID / Passkey");
  const [successMsg, setSuccessMsg] = useState<string | null>(null);
  const [errorMsg, setErrorMsg] = useState<string | null>(null);

  const loadPasskeys = async () => {
    setLoading(true);
    try {
      const items = await ciamApi.listMyPasskeys();
      setPasskeys(items);
      markPasskeyEnrolledOnDevice(items.length > 0);
      if (onCountChanged) onCountChanged(items.length);
    } catch (err: any) {
      setErrorMsg(err.message || "ไม่สามารถโหลดรายการอุปกรณ์ Passkey ได้");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!isOpen) return;
    setSuccessMsg(null);
    setErrorMsg(null);
    setDeviceLabel(getDefaultDeviceLabel());
    setBiometricLabel(getBiometricLabel());
    setSupported(isWebAuthnSupported());
    isPlatformAuthenticatorAvailable().then((ok) => setPlatformReady(ok));
    loadPasskeys();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [isOpen]);

  const handleRegister = async (e: React.FormEvent) => {
    e.preventDefault();
    setRegistering(true);
    setSuccessMsg(null);
    setErrorMsg(null);
    try {
      const saved = await registerPasskeyOnDevice(deviceLabel);
      setSuccessMsg(`เปิดใช้งาน ${biometricLabel} บน "${saved.device_label}" เรียบร้อยแล้ว`);
      await loadPasskeys();
    } catch (err: any) {
      setErrorMsg(err.message || "ไม่สามารถลงทะเบียน Face ID / Passkey ได้");
    } finally {
      setRegistering(false);
    }
  };

  const handleDelete = async (item: PasskeyCredentialItem) => {
    if (!confirm(`ต้องการยกเลิก Passkey "${item.device_label}" หรือไม่?`)) return;
    setDeletingId(item.id);
    setSuccessMsg(null);
    setErrorMsg(null);
    try {
      await ciamApi.deleteMyPasskey(item.id);
      setSuccessMsg(`ยกเลิก "${item.device_label}" เรียบร้อยแล้ว`);
      await loadPasskeys();
    } catch (err: any) {
      setErrorMsg(err.message || "ไม่สามารถยกเลิก Passkey ได้");
    } finally {
      setDeletingId(null);
    }
  };

  if (!isOpen) return null;

  const isApple = biometricLabel.includes("Face ID") || biometricLabel.includes("Touch ID");

  return (
    <div className="fixed inset-0 z-[60] overflow-y-auto bg-slate-900/60 backdrop-blur-xs p-4 flex justify-center items-start sm:items-center py-6 sm:py-10">
      <div className="bg-white rounded-2xl border border-slate-200 shadow-2xl max-w-lg w-full max-h-[90vh] flex flex-col overflow-hidden animate-in fade-in zoom-in-95 duration-150">
        {/* Header */}
        <div className="px-5 py-4 bg-gradient-to-r from-[#06193b] via-[#0c2957] to-slate-900 text-white flex items-center justify-between shrink-0">
          <div className="flex items-center gap-3 min-w-0">
            <div className="w-10 h-10 rounded-xl bg-sky-500/20 border border-sky-400/30 flex items-center justify-center text-sky-300 shrink-0">
              {isApple ? <ScanFace className="w-5 h-5" /> : <Fingerprint className="w-5 h-5" />}
            </div>
            <div className="min-w-0">
              <h2 className="text-sm sm:text-base font-extrabold tracking-tight truncate">
                ตั้งค่า {biometricLabel} (Passkey)
              </h2>
              <p className="text-[11px] text-sky-200/80 truncate">
                เข้าใช้งาน Central IAM แบบไร้รหัสผ่าน รวดเร็วและปลอดภัย
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={onClose}
            className="p-1.5 rounded-lg text-slate-300 hover:text-white hover:bg-white/10 transition-colors cursor-pointer"
            aria-label="ปิดหน้าต่าง"
          >
            <X className="w-5 h-5" />
          </button>
        </div>

        {/* Body */}
        <div className="p-5 overflow-y-auto space-y-4">
          {/* Security Callout */}
          <div className="p-3.5 rounded-xl bg-sky-50 border border-sky-200 text-xs text-sky-950 flex items-start gap-2.5">
            <ShieldCheck className="w-4 h-4 text-sky-600 shrink-0 mt-0.5" />
            <div className="space-y-1 leading-relaxed">
              <div className="font-bold">มาตรฐานความปลอดภัย WebAuthn / FIDO2</div>
              <p className="text-[11px] text-sky-800">
                กุญแจส่วนตัวถูกเก็บไว้ใน Secure Enclave ของเครื่องคุณ ไม่มีการเก็บรหัสผ่าน AD ในอุปกรณ์ และหากบัญชีถูกระงับสิทธิ์หรือ Offboard ระบบจะยกเลิก Passkey ทุกเครื่องโดยอัตโนมัติ
              </p>
            </div>
          </div>

          {successMsg && (
            <div className="p-3 rounded-xl bg-emerald-50 border border-emerald-200 text-emerald-800 text-xs font-bold flex items-center gap-2">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
              <span>{successMsg}</span>
            </div>
          )}

          {errorMsg && (
            <div className="p-3 rounded-xl bg-rose-50 border border-rose-200 text-rose-800 text-xs font-bold flex items-center gap-2">
              <AlertTriangle className="w-4 h-4 text-rose-600 shrink-0" />
              <span>{errorMsg}</span>
            </div>
          )}

          {/* Register Form */}
          {!supported ? (
            <div className="p-4 rounded-xl bg-amber-50 border border-amber-200 text-amber-900 text-xs space-y-1">
              <div className="font-bold flex items-center gap-1.5">
                <AlertTriangle className="w-4 h-4 text-amber-600" />
                <span>อุปกรณ์หรือหน้าเว็บนี้ยังไม่รองรับ Passkey</span>
              </div>
              <p className="text-[11px] text-amber-800">
                กรุณาเปิดผ่าน HTTPS บน Safari (iOS 16+), Chrome หรือ Edge เวอร์ชันล่าสุด เพื่อเปิดใช้งาน Face ID / Touch ID
              </p>
            </div>
          ) : (
            <form onSubmit={handleRegister} className="p-4 rounded-xl bg-slate-50 border border-slate-200 space-y-3">
              <div>
                <label className="block text-xs font-bold text-slate-700 mb-1">
                  ชื่ออุปกรณ์สำหรับจดจำ
                </label>
                <input
                  type="text"
                  value={deviceLabel}
                  onChange={(e) => setDeviceLabel(e.target.value)}
                  maxLength={100}
                  placeholder="เช่น iPhone ของฉัน (Face ID)"
                  className="w-full px-3 py-2 rounded-lg border border-slate-300 bg-white text-base sm:text-xs font-medium text-slate-900 focus:outline-none focus:ring-2 focus:ring-blue-500/30 focus:border-blue-600"
                />
              </div>
              {!platformReady && (
                <p className="text-[11px] text-amber-700">
                  * ไม่พบเซ็นเซอร์ Face ID / ลายนิ้วมือบนอุปกรณ์นี้ แต่อาจยังรองรับ Passkey ผ่านอุปกรณ์ใกล้เคียงหรือ iCloud Keychain ได้
                </p>
              )}
              <button
                type="submit"
                disabled={registering}
                className="w-full min-h-[44px] flex items-center justify-center gap-2 px-4 py-2.5 rounded-xl bg-gradient-to-r from-blue-600 to-indigo-600 hover:from-blue-700 hover:to-indigo-700 text-white text-xs font-bold shadow-sm transition-all disabled:opacity-50 cursor-pointer"
              >
                {registering ? (
                  <>
                    <RefreshCw className="w-4 h-4 animate-spin" />
                    <span>กำลังสแกนและบันทึก...</span>
                  </>
                ) : (
                  <>
                    <Plus className="w-4 h-4" />
                    <span>เพิ่ม {biometricLabel} บนเครื่องนี้</span>
                  </>
                )}
              </button>
            </form>
          )}

          {/* Enrolled Passkeys List */}
          <div className="space-y-2">
            <div className="flex items-center justify-between">
              <h3 className="text-xs font-extrabold text-slate-800">
                อุปกรณ์ที่ลงทะเบียนแล้ว ({passkeys.length})
              </h3>
              <button
                type="button"
                onClick={loadPasskeys}
                disabled={loading}
                className="inline-flex items-center gap-1 text-[11px] font-semibold text-blue-600 hover:text-blue-800 cursor-pointer"
              >
                <RefreshCw className={`w-3 h-3 ${loading ? "animate-spin" : ""}`} />
                รีเฟรช
              </button>
            </div>

            {loading && passkeys.length === 0 ? (
              <div className="py-6 text-center text-xs text-slate-400">กำลังโหลดรายการ...</div>
            ) : passkeys.length === 0 ? (
              <div className="p-5 rounded-xl border border-dashed border-slate-300 text-center text-xs text-slate-500">
                ยังไม่มีอุปกรณ์ที่ผูก {biometricLabel} ไว้
              </div>
            ) : (
              <div className="space-y-2">
                {passkeys.map((pk) => (
                  <div
                    key={pk.id}
                    className="p-3 rounded-xl border border-slate-200 bg-white flex items-center justify-between gap-3"
                  >
                    <div className="flex items-center gap-2.5 min-w-0">
                      <div className="w-9 h-9 rounded-lg bg-slate-100 text-slate-700 flex items-center justify-center shrink-0">
                        <Smartphone className="w-4 h-4" />
                      </div>
                      <div className="min-w-0">
                        <div className="text-xs font-bold text-slate-900 flex items-center gap-1.5 flex-wrap">
                          <span className="truncate">{pk.device_label}</span>
                          {pk.backup_state && (
                            <span className="inline-flex items-center gap-0.5 px-1.5 py-0.5 rounded-full bg-sky-50 border border-sky-200 text-sky-700 text-[9px] font-bold">
                              <Cloud className="w-2.5 h-2.5" />
                              iCloud / Synced
                            </span>
                          )}
                        </div>
                        <div className="text-[10px] text-slate-500 mt-0.5">
                          สร้างเมื่อ:{" "}
                          {pk.created_at
                            ? new Date(pk.created_at).toLocaleString("th-TH")
                            : "-"}
                          {pk.last_used_at && (
                            <>
                              {" • "}ใช้ล่าสุด:{" "}
                              {new Date(pk.last_used_at).toLocaleString("th-TH")}
                            </>
                          )}
                        </div>
                      </div>
                    </div>

                    <button
                      type="button"
                      onClick={() => handleDelete(pk)}
                      disabled={deletingId === pk.id}
                      className="p-2 rounded-lg border border-rose-200 bg-rose-50 hover:bg-rose-100 text-rose-600 transition-colors cursor-pointer disabled:opacity-50 shrink-0"
                      title="ยกเลิก Passkey นี้"
                    >
                      {deletingId === pk.id ? (
                        <RefreshCw className="w-3.5 h-3.5 animate-spin" />
                      ) : (
                        <Trash2 className="w-3.5 h-3.5" />
                      )}
                    </button>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
