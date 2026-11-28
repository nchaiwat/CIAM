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
    icon: "/window-asia-emblem.png",
    badge: "/window-asia-emblem.png",
    tag: "ciam-notification",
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
    icon: payload.icon || "/window-asia-emblem.png",
    badge: payload.badge || "/window-asia-emblem.png",
    tag: payload.tag || "ciam-notification",
    renotify: true,
    data: {
      url: payload.url || "/",
      category: payload.category || "SYSTEM",
      severity: payload.severity || "info",
    },
  };

  event.waitUntil(self.registration.showNotification(payload.title || "Central IAM", options));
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
