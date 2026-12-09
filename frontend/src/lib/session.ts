"use client";

import { useEffect, useState } from "react";
import { API_BASE_URL } from "./api";

/**
 * Default SSO Portal Idle Session Timeout: 30 minutes (1,800,000 ms)
 * Zero-Trust Enforcement: Idle timeout is strictly enforced across both CIAM Portal and
 * cross-app SSO returns (no indefinite 8-hour bypass when navigating to Spoke Apps),
 * matching server-side `last_activity_at` and token revocation enforcement.
 */
export const DEFAULT_IDLE_TIMEOUT_MINUTES = 30;
export const DEFAULT_IDLE_TIMEOUT_MS = DEFAULT_IDLE_TIMEOUT_MINUTES * 60 * 1000;
export const SERVER_SESSION_CHECK_INTERVAL_MS = 60 * 1000;

const STORAGE_TOKEN_KEY = "ciam_token";
const STORAGE_USER_KEY = "ciam_user";
const STORAGE_LAST_ACTIVITY_KEY = "ciam_last_activity";
const STORAGE_IN_SPOKE_APP_KEY = "ciam_in_spoke_app";
const SESSION_MANUAL_LOGOUT_KEY = "ciam_manual_logout";

let isManualLogoutInProgress = false;

/**
 * Decode JWT payload safely on the client without external libraries.
 */
function parseJwtPayload(token: string | null): Record<string, any> | null {
  if (!token) return null;
  try {
    const parts = token.split(".");
    if (parts.length !== 3) return null;
    const base64Url = parts[1];
    const base64 = base64Url.replace(/-/g, "+").replace(/_/g, "/");
    const padded = base64.padEnd(base64.length + ((4 - (base64.length % 4)) % 4), "=");
    const jsonPayload = decodeURIComponent(
      atob(padded)
        .split("")
        .map((c) => "%" + ("00" + c.charCodeAt(0).toString(16)).slice(-2))
        .join("")
    );
    const parsed = JSON.parse(jsonPayload);
    return parsed && typeof parsed === "object" ? parsed : null;
  } catch {
    return null;
  }
}

/**
 * Return the JWT expiration timestamp (`exp`) in milliseconds, or null if unavailable.
 */
export function getJwtExpirationMs(token: string | null): number | null {
  const parsed = parseJwtPayload(token);
  if (parsed && typeof parsed.exp === "number" && parsed.exp > 0) {
    return parsed.exp * 1000;
  }
  return null;
}

/**
 * Return the JWT issuance timestamp (`auth_ts_ms` or `iat`) in milliseconds, or null if unavailable.
 */
export function getJwtIssuedAtMs(token: string | null): number | null {
  const parsed = parseJwtPayload(token);
  if (!parsed) return null;
  if (typeof parsed.auth_ts_ms === "number" && parsed.auth_ts_ms > 0) {
    return parsed.auth_ts_ms;
  }
  if (typeof parsed.iat === "number" && parsed.iat > 0) {
    return parsed.iat * 1000;
  }
  return null;
}

/**
 * Best-effort server-side session revocation before clearing local storage.
 */
export function revokeServerSessionBestEffort(reason: string = "manual"): void {
  if (typeof window === "undefined") return;
  try {
    const token = localStorage.getItem(STORAGE_TOKEN_KEY);
    if (!token) return;
    fetch(`${API_BASE_URL}/auth/logout`, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        Authorization: `Bearer ${token}`,
      },
      body: JSON.stringify({ reason }),
      keepalive: true,
    }).catch(() => {});
  } catch {}
}

/**
 * Record user activity on the CIAM Portal and clear the "in spoke app" pause flag.
 */
export function markSessionActivity(): void {
  if (typeof window === "undefined") return;
  try {
    isManualLogoutInProgress = false;
    sessionStorage.removeItem(SESSION_MANUAL_LOGOUT_KEY);
    localStorage.setItem(STORAGE_LAST_ACTIVITY_KEY, String(Date.now()));
    localStorage.removeItem(STORAGE_IN_SPOKE_APP_KEY);
  } catch {}
}

/**
 * Legacy-compatible helper: records navigation timestamp without disabling idle timeout.
 */
export function markNavigatingToSpokeApp(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem(STORAGE_IN_SPOKE_APP_KEY);
    localStorage.setItem(STORAGE_LAST_ACTIVITY_KEY, String(Date.now()));
  } catch {}
}

/**
 * Clear all CIAM session storage keys cleanly (Full Logout from CIAM).
 */
export function clearSessionStorage(): void {
  if (typeof window === "undefined") return;
  try {
    localStorage.removeItem(STORAGE_TOKEN_KEY);
    localStorage.removeItem(STORAGE_USER_KEY);
    localStorage.removeItem(STORAGE_LAST_ACTIVITY_KEY);
    localStorage.removeItem(STORAGE_IN_SPOKE_APP_KEY);
  } catch {}
}

/**
 * Perform an intentional user-initiated logout without triggering any session-expired warning.
 */
export function performManualLogout(targetUrl: string = "/login"): void {
  if (typeof window === "undefined") return;
  try {
    isManualLogoutInProgress = true;
    sessionStorage.setItem(SESSION_MANUAL_LOGOUT_KEY, "1");
  } catch {}
  revokeServerSessionBestEffort("manual");
  clearSessionStorage();
  window.location.replace(targetUrl);
}

/**
 * Check ONLY whether the underlying CIAM JWT token exists and has not passed its absolute `exp` (8 hours).
 * Used when returning from a Spoke App Client to /portal or /oauth/authorize so that time spent working
 * inside an App Client is never treated as Portal Idle Time.
 */
export function checkTokenValidOnReturn(): {
  valid: boolean;
  reason: "missing" | "token_expired" | null;
} {
  if (typeof window === "undefined") {
    return { valid: true, reason: null };
  }
  const token = localStorage.getItem(STORAGE_TOKEN_KEY);
  if (!token) {
    return { valid: false, reason: "missing" };
  }
  const jwtExpMs = getJwtExpirationMs(token);
  if (jwtExpMs !== null && Date.now() >= jwtExpMs) {
    return { valid: false, reason: "token_expired" };
  }
  return { valid: true, reason: null };
}

/**
 * Check if the current CIAM Portal session is expired either by JWT `exp` or by Portal Idle Timeout (30 mins).
 * If the user is currently flagged as working inside a Spoke App (`ciam_in_spoke_app === "1"`),
 * Portal Idle Timeout is paused and only JWT `exp` applies.
 */
export function checkSessionExpiration(
  idleTimeoutMs: number = DEFAULT_IDLE_TIMEOUT_MS
): { expired: boolean; reason: "missing" | "token_expired" | "idle_timeout" | null; remainingMs: number } {
  if (typeof window === "undefined") {
    return { expired: false, reason: null, remainingMs: idleTimeoutMs };
  }

  const token = localStorage.getItem(STORAGE_TOKEN_KEY);
  if (!token) {
    return { expired: true, reason: "missing", remainingMs: 0 };
  }

  const now = Date.now();

  // 1. Check JWT absolute expiration (`exp` claim, default 8 hours)
  const jwtExpMs = getJwtExpirationMs(token);
  if (jwtExpMs !== null && now >= jwtExpMs) {
    return { expired: true, reason: "token_expired", remainingMs: 0 };
  }

  // Clean up any legacy pause flag so idle timeout is always enforced
  try {
    if (localStorage.getItem(STORAGE_IN_SPOKE_APP_KEY)) {
      localStorage.removeItem(STORAGE_IN_SPOKE_APP_KEY);
    }
  } catch {}

  // 2. Strictly enforce 30-minute sliding idle timeout across Portal and Spoke returns
  let lastActivityMs = Number(localStorage.getItem(STORAGE_LAST_ACTIVITY_KEY) || "0");
  if (!lastActivityMs || Number.isNaN(lastActivityMs) || lastActivityMs > now) {
    lastActivityMs = getJwtIssuedAtMs(token) ?? now;
    try {
      localStorage.setItem(STORAGE_LAST_ACTIVITY_KEY, String(lastActivityMs));
    } catch {}
  }

  const idleDeadlineMs = lastActivityMs + idleTimeoutMs;
  if (now >= idleDeadlineMs) {
    return { expired: true, reason: "idle_timeout", remainingMs: 0 };
  }

  const effectiveDeadlineMs = jwtExpMs !== null ? Math.min(jwtExpMs, idleDeadlineMs) : idleDeadlineMs;
  return {
    expired: false,
    reason: null,
    remainingMs: Math.max(0, effectiveDeadlineMs - now),
  };
}

/**
 * Immediately log off the user and redirect to /login without waiting for any user action.
 */
export function triggerImmediateLogoff(
  reason: "token_expired" | "idle_timeout" | "missing" | "revoked" = "token_expired"
): void {
  if (typeof window === "undefined") return;

  // If the user explicitly clicked Logout, never hijack the navigation with an expired=1 notice
  try {
    if (isManualLogoutInProgress || sessionStorage.getItem(SESSION_MANUAL_LOGOUT_KEY) === "1") {
      return;
    }
  } catch {}

  revokeServerSessionBestEffort(reason);
  clearSessionStorage();

  const currentPath = window.location.pathname || "/portal";
  if (
    currentPath.includes("/login") ||
    currentPath.includes("/portal/callback") ||
    currentPath.includes("/oauth/authorize") ||
    currentPath.includes("/oauth/logout")
  ) {
    return;
  }

  const redirectTarget = encodeURIComponent(currentPath + (window.location.search || ""));

  // If token was simply missing (e.g. cleared in another tab or never logged in), redirect cleanly without expired=1
  if (reason === "missing") {
    window.location.replace(`/login?redirect=${redirectTarget}`);
    return;
  }

  window.location.replace(`/login?expired=1&reason=${reason}&redirect=${redirectTarget}`);
}

/**
 * Proactive React Hook for SSO Portal (/portal) and Admin Console.
 * - On arrival at /portal (including when returning after logging out from an App Client),
 *   verifies the JWT token is still valid and resets the 30-minute Portal Idle Timer to 30:00.
 * - While staying on /portal without going to an App Client, counts down the 30-minute Idle Timer
 *   and immediately logs off the exact second it reaches 00:00 WITHOUT waiting for any user action.
 */
export function useSessionWatchdog(options?: {
  enabled?: boolean;
  idleTimeoutMs?: number;
}): { remainingSeconds: number } {
  const enabled = options?.enabled ?? true;
  const idleTimeoutMs = options?.idleTimeoutMs ?? DEFAULT_IDLE_TIMEOUT_MS;
  const [remainingSeconds, setRemainingSeconds] = useState<number>(
    Math.floor(idleTimeoutMs / 1000)
  );

  useEffect(() => {
    if (!enabled || typeof window === "undefined") return;

    // On arrival/return to SSO Portal, strictly verify both JWT exp and 30-minute idle timeout
    const initialStatus = checkSessionExpiration(idleTimeoutMs);
    if (initialStatus.expired) {
      triggerImmediateLogoff(initialStatus.reason || "idle_timeout");
      return;
    }

    // Session is valid within the 30-min window: slide activity on explicit arrival
    markSessionActivity();

    let exactTimeoutId: ReturnType<typeof setTimeout> | null = null;

    const scheduleExactDeadlineTimer = () => {
      if (exactTimeoutId) clearTimeout(exactTimeoutId);
      const status = checkSessionExpiration(idleTimeoutMs);
      if (status.expired) {
        triggerImmediateLogoff(status.reason || "token_expired");
        return;
      }
      setRemainingSeconds(Math.ceil(status.remainingMs / 1000));
      exactTimeoutId = setTimeout(() => {
        const verify = checkSessionExpiration(idleTimeoutMs);
        if (verify.expired) {
          triggerImmediateLogoff(verify.reason || "token_expired");
        } else {
          scheduleExactDeadlineTimer();
        }
      }, Math.min(status.remainingMs + 50, 2147483647));
    };

    scheduleExactDeadlineTimer();

    // Throttled user activity listener (updates ciam_last_activity at most every 5 seconds while on Portal)
    let lastRecordedAt = Date.now();
    const handleUserActivity = () => {
      const now = Date.now();
      if (now - lastRecordedAt >= 5000) {
        lastRecordedAt = now;
        const token = localStorage.getItem(STORAGE_TOKEN_KEY);
        const jwtExpMs = getJwtExpirationMs(token);
        if (!token || (jwtExpMs !== null && now >= jwtExpMs)) {
          triggerImmediateLogoff("token_expired");
          return;
        }
        markSessionActivity();
        scheduleExactDeadlineTimer();
      }
    };

    const activityEvents: (keyof WindowEventMap)[] = [
      "mousemove",
      "mousedown",
      "keydown",
      "touchstart",
      "scroll",
      "click",
    ];
    activityEvents.forEach((evt) =>
      window.addEventListener(evt, handleUserActivity, { passive: true })
    );

    // 1-second tick interval to update remaining time & trigger immediate zero-action logoff at 00:00
    const tickInterval = setInterval(() => {
      const status = checkSessionExpiration(idleTimeoutMs);
      if (status.expired) {
        triggerImmediateLogoff(status.reason || "token_expired");
        return;
      }
      setRemainingSeconds(Math.ceil(status.remainingMs / 1000));
    }, 1000);

    // Background Server Session Heartbeat (every 60s) to catch server-side revocation / AD disable without user action
    const serverHeartbeatInterval = setInterval(async () => {
      const token = localStorage.getItem(STORAGE_TOKEN_KEY);
      if (!token) {
        triggerImmediateLogoff("missing");
        return;
      }
      try {
        const res = await fetch(`${API_BASE_URL}/auth/me`, {
          method: "GET",
          headers: {
            "Content-Type": "application/json",
            Authorization: `Bearer ${token}`,
          },
          cache: "no-store",
        });
        if (res.status === 401 || res.status === 403) {
          triggerImmediateLogoff("revoked");
        }
      } catch {
        // Ignore transient network hiccups
      }
    }, SERVER_SESSION_CHECK_INTERVAL_MS);

    // Cross-tab synchronization
    const handleStorageChange = (e: StorageEvent) => {
      if (e.key === STORAGE_TOKEN_KEY && !e.newValue) {
        triggerImmediateLogoff("missing");
      } else if (e.key === STORAGE_LAST_ACTIVITY_KEY && e.newValue) {
        scheduleExactDeadlineTimer();
      }
    };
    window.addEventListener("storage", handleStorageChange);

    // Strictly verify session expiration whenever tab becomes visible/focused
    const handleVisibilityOrFocus = () => {
      if (document.visibilityState === "visible") {
        const status = checkSessionExpiration(idleTimeoutMs);
        if (status.expired) {
          triggerImmediateLogoff(status.reason || "idle_timeout");
        } else {
          setRemainingSeconds(Math.ceil(status.remainingMs / 1000));
        }
      }
    };
    window.addEventListener("focus", handleVisibilityOrFocus);
    document.addEventListener("visibilitychange", handleVisibilityOrFocus);

    return () => {
      if (exactTimeoutId) clearTimeout(exactTimeoutId);
      clearInterval(tickInterval);
      clearInterval(serverHeartbeatInterval);
      activityEvents.forEach((evt) =>
        window.removeEventListener(evt, handleUserActivity)
      );
      window.removeEventListener("storage", handleStorageChange);
      window.removeEventListener("focus", handleVisibilityOrFocus);
      document.removeEventListener("visibilitychange", handleVisibilityOrFocus);
    };
  }, [enabled, idleTimeoutMs]);

  return { remainingSeconds };
}
