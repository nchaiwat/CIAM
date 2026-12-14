/* eslint-disable no-restricted-globals */
/**
 * Central IAM Push-Only Service Worker (Safe PWA Prototype)
 *
 * Security Principle:
 * - NO fetch interception / caching for /api/*, /oauth/*, or /login routes
 *   so OIDC PKCE state, authorization codes, and live directory queries are never stale.
 * - Handles Web Push delivery and deep-link notificationclick navigation cleanly.
 */

self.addEventListener("install", (event) => {
  event.waitUntil(self.skipWaiting());
});

self.addEventListener("activate", (event) => {
  event.waitUntil(self.clients.claim());
});

self.addEventListener("push", (event) => {
  let payload = {
    title: "Central IAM",
    body: "มีการแจ้งเตือนใหม่จากระบบ Central IAM",
    url: "/",
    icon: "/icons/icon-192x192.png",
    badge: "/icons/icon-192x192.png",
    tag: `ciam-notification-${Date.now()}`,
  };

  if (event.data) {
    try {
      const parsed = event.data.json();
      payload = { ...payload, ...parsed };
    } catch (_err) {
      try {
        payload.body = event.data.text() || payload.body;
      } catch (_ignored) {}
    }
  }

  const options = {
    body: payload.body,
    icon: payload.icon || "/icons/icon-192x192.png",
    badge: payload.badge || "/icons/icon-192x192.png",
    tag: payload.tag || `ciam-notification-${Date.now()}`,
    renotify: true,
    silent: false,
    vibrate: [200, 100, 200],
    timestamp: payload.timestamp || Date.now(),
    requireInteraction: payload.severity === "critical",
    data: {
      url: payload.url || "/",
      category: payload.category || "SYSTEM",
      severity: payload.severity || "info",
    },
  };

  const tasks = [self.registration.showNotification(payload.title || "Central IAM", options)];

  if (self.navigator && typeof self.navigator.setAppBadge === "function") {
    try {
      if (typeof payload.unread_count === "number" && payload.unread_count > 0) {
        tasks.push(Promise.resolve(self.navigator.setAppBadge(payload.unread_count)).catch(() => {}));
      } else {
        tasks.push(Promise.resolve(self.navigator.setAppBadge()).catch(() => {}));
      }
    } catch (_badgeErr) {}
  }

  event.waitUntil(Promise.all(tasks));
});

self.addEventListener("pushsubscriptionchange", (event) => {
  const appServerKey = event.oldSubscription && event.oldSubscription.options
    ? event.oldSubscription.options.applicationServerKey
    : null;
  if (!appServerKey || !self.registration || !self.registration.pushManager) {
    return;
  }
  event.waitUntil(
    self.registration.pushManager
      .subscribe({
        userVisibleOnly: true,
        applicationServerKey: appServerKey,
      })
      .catch(() => {})
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const rawUrl = (event.notification.data && event.notification.data.url) || "/";

  let targetUrl = "/";
  try {
    const resolved = new URL(rawUrl, self.location.origin);
    if (resolved.origin === self.location.origin) {
      targetUrl = resolved.pathname + resolved.search + resolved.hash;
    }
  } catch (_err) {
    targetUrl = "/";
  }

  const fullTargetUrl = new URL(targetUrl, self.location.origin).href;

  event.waitUntil(
    self.clients.matchAll({ type: "window", includeUncontrolled: true }).then((clientList) => {
      for (const client of clientList) {
        if (client.url.startsWith(self.location.origin) && "focus" in client) {
          client.focus();
          if ("navigate" in client) {
            return client.navigate(fullTargetUrl);
          }
          return client;
        }
      }
      if (self.clients.openWindow) {
        return self.clients.openWindow(fullTargetUrl);
      }
      return undefined;
    })
  );
});
