"use client";

import { ciamApi, PasskeyCredentialItem } from "@/lib/api";

const PASSKEY_ENROLLED_KEY = "ciam_passkey_enrolled";

export function isWebAuthnSupported(): boolean {
  if (typeof window === "undefined") return false;
  return (
    window.isSecureContext &&
    typeof window.PublicKeyCredential !== "undefined" &&
    typeof navigator !== "undefined" &&
    typeof navigator.credentials !== "undefined" &&
    typeof navigator.credentials.create === "function" &&
    typeof navigator.credentials.get === "function"
  );
}

export async function isPlatformAuthenticatorAvailable(): Promise<boolean> {
  if (!isWebAuthnSupported()) return false;
  try {
    return await window.PublicKeyCredential.isUserVerifyingPlatformAuthenticatorAvailable();
  } catch {
    return false;
  }
}

export function getBiometricLabel(): string {
  if (typeof navigator === "undefined") return "Face ID / Passkey";
  const ua = (navigator.userAgent || "").toLowerCase();
  if (ua.includes("iphone") || ua.includes("ipad")) return "Face ID / Touch ID";
  if (ua.includes("android")) return "สแกนนิ้ว / Passkey";
  if (ua.includes("macintosh") || ua.includes("mac os x")) return "Touch ID / Passkey";
  if (ua.includes("windows")) return "Windows Hello / Passkey";
  return "Face ID / Passkey";
}

export function getDefaultDeviceLabel(): string {
  if (typeof navigator === "undefined") return "Passkey Device";
  const ua = (navigator.userAgent || "").toLowerCase();
  if (ua.includes("iphone")) return "iPhone (Face ID)";
  if (ua.includes("ipad")) return "iPad (Face ID / Touch ID)";
  if (ua.includes("android")) return "Android (Biometrics)";
  if (ua.includes("macintosh") || ua.includes("mac os x")) return "Mac (Touch ID)";
  if (ua.includes("windows")) return "Windows Hello PC";
  return "Passkey Device";
}

export function isPasskeyEnrolledOnDevice(): boolean {
  if (typeof window === "undefined") return false;
  try {
    return localStorage.getItem(PASSKEY_ENROLLED_KEY) === "1";
  } catch {
    return false;
  }
}

export function markPasskeyEnrolledOnDevice(enrolled: boolean): void {
  if (typeof window === "undefined") return;
  try {
    if (enrolled) {
      localStorage.setItem(PASSKEY_ENROLLED_KEY, "1");
    } else {
      localStorage.removeItem(PASSKEY_ENROLLED_KEY);
    }
  } catch {
    // ignore storage errors
  }
}

export function base64urlToUint8Array(base64url: string): Uint8Array {
  const clean = (base64url || "").trim().replace(/-/g, "+").replace(/_/g, "/");
  const pad = "=".repeat((4 - (clean.length % 4)) % 4);
  const raw = atob(clean + pad);
  const bytes = new Uint8Array(raw.length);
  for (let i = 0; i < raw.length; i += 1) {
    bytes[i] = raw.charCodeAt(i);
  }
  return bytes;
}

function toArrayBuffer(bytes: Uint8Array): ArrayBuffer {
  return bytes.buffer.slice(bytes.byteOffset, bytes.byteOffset + bytes.byteLength) as ArrayBuffer;
}

export function arrayBufferToBase64url(buffer: ArrayBuffer): string {
  const bytes = new Uint8Array(buffer);
  let binary = "";
  for (let i = 0; i < bytes.byteLength; i += 1) {
    binary += String.fromCharCode(bytes[i]);
  }
  return btoa(binary).replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
}

function mapWebAuthnError(err: unknown): Error {
  if (err instanceof DOMException) {
    if (err.name === "NotAllowedError" || err.name === "AbortError") {
      return new Error("ยกเลิกการยืนยันตัวตนด้วย Face ID / Passkey หรือหมดเวลา");
    }
    if (err.name === "InvalidStateError") {
      return new Error("อุปกรณ์นี้ลงทะเบียน Passkey สำหรับบัญชีนี้ไว้แล้ว");
    }
    if (err.name === "SecurityError") {
      return new Error("โดเมนหรือ HTTPS ไม่ถูกต้องสำหรับใช้งาน Face ID / Passkey");
    }
    if (err.name === "NotSupportedError") {
      return new Error("อุปกรณ์หรือเบราว์เซอร์นี้ไม่รองรับ Face ID / Passkey");
    }
  }
  if (err instanceof Error) return err;
  return new Error("เกิดข้อผิดพลาดในการยืนยันตัวตนด้วย Passkey");
}

function serializeAssertionCredential(credential: PublicKeyCredential): Record<string, any> {
  const response = credential.response as AuthenticatorAssertionResponse;
  return {
    id: credential.id,
    rawId: arrayBufferToBase64url(credential.rawId),
    type: credential.type,
    response: {
      clientDataJSON: arrayBufferToBase64url(response.clientDataJSON),
      authenticatorData: arrayBufferToBase64url(response.authenticatorData),
      signature: arrayBufferToBase64url(response.signature),
      userHandle: response.userHandle ? arrayBufferToBase64url(response.userHandle) : null,
    },
  };
}

export async function registerPasskeyOnDevice(customLabel?: string): Promise<PasskeyCredentialItem> {
  if (!isWebAuthnSupported()) {
    throw new Error("เบราว์เซอร์หรืออุปกรณ์นี้ไม่รองรับ Face ID / Passkey (ต้องเปิดผ่าน HTTPS)");
  }
  const rawOptions = await ciamApi.getPasskeyRegisterOptions();
  const publicKey: PublicKeyCredentialCreationOptions = {
    challenge: toArrayBuffer(base64urlToUint8Array(rawOptions.challenge)),
    rp: rawOptions.rp,
    user: {
      id: toArrayBuffer(base64urlToUint8Array(rawOptions.user.id)),
      name: rawOptions.user.name,
      displayName: rawOptions.user.displayName,
    },
    pubKeyCredParams: rawOptions.pubKeyCredParams,
    timeout: rawOptions.timeout || 120000,
    attestation: rawOptions.attestation || "none",
    authenticatorSelection: rawOptions.authenticatorSelection || {
      authenticatorAttachment: "platform",
      residentKey: "required",
      userVerification: "required",
    },
    excludeCredentials: (rawOptions.excludeCredentials || []).map((c: any) => ({
      type: c.type || "public-key",
      id: toArrayBuffer(base64urlToUint8Array(c.id)),
      transports: c.transports,
    })),
  };

  let created: Credential | null = null;
  try {
    created = await navigator.credentials.create({ publicKey });
  } catch (err) {
    throw mapWebAuthnError(err);
  }
  if (!created || !(created instanceof PublicKeyCredential)) {
    throw new Error("ไม่สามารถสร้าง Passkey บนอุปกรณ์นี้ได้");
  }

  const attResp = created.response as AuthenticatorAttestationResponse;
  const transports =
    typeof attResp.getTransports === "function" ? attResp.getTransports() : ["internal"];

  const saved = await ciamApi.verifyPasskeyRegister({
    id: created.id,
    rawId: arrayBufferToBase64url(created.rawId),
    type: created.type,
    device_label: (customLabel || "").trim() || getDefaultDeviceLabel(),
    response: {
      clientDataJSON: arrayBufferToBase64url(attResp.clientDataJSON),
      attestationObject: arrayBufferToBase64url(attResp.attestationObject),
      transports,
    },
  });
  markPasskeyEnrolledOnDevice(true);
  return saved;
}

async function getAssertionFromDevice(username?: string): Promise<Record<string, any>> {
  if (!isWebAuthnSupported()) {
    throw new Error("เบราว์เซอร์หรืออุปกรณ์นี้ไม่รองรับ Face ID / Passkey (ต้องเปิดผ่าน HTTPS)");
  }
  const rawOptions = await ciamApi.getPasskeyLoginOptions(username);
  const publicKey: PublicKeyCredentialRequestOptions = {
    challenge: toArrayBuffer(base64urlToUint8Array(rawOptions.challenge)),
    rpId: rawOptions.rpId,
    timeout: rawOptions.timeout || 120000,
    userVerification: rawOptions.userVerification || "required",
    allowCredentials: (rawOptions.allowCredentials || []).map((c: any) => ({
      type: c.type || "public-key",
      id: toArrayBuffer(base64urlToUint8Array(c.id)),
      transports: c.transports,
    })),
  };

  let assertion: Credential | null = null;
  try {
    assertion = await navigator.credentials.get({ publicKey });
  } catch (err) {
    throw mapWebAuthnError(err);
  }
  if (!assertion || !(assertion instanceof PublicKeyCredential)) {
    throw new Error("ไม่พบการยืนยันตัวตนจาก Face ID / Passkey");
  }
  return serializeAssertionCredential(assertion);
}

export async function authenticateWithPasskey(username?: string) {
  const assertion = await getAssertionFromDevice(username);
  const res = await ciamApi.verifyPasskeyLogin(assertion);
  markPasskeyEnrolledOnDevice(true);
  return res;
}

export async function authenticateOidcWithPasskey(
  oidcParams: {
    client_id: string;
    redirect_uri: string;
    scope?: string;
    state?: string;
    nonce?: string;
    code_challenge?: string;
    code_challenge_method?: string;
  },
  username?: string
) {
  const assertion = await getAssertionFromDevice(username);
  const res = await ciamApi.submitOidcAuthorizePasskey({
    ...oidcParams,
    assertion,
  });
  markPasskeyEnrolledOnDevice(true);
  return res;
}
