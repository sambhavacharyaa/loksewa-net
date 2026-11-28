// Minimal push service worker (PLAN.md §9 Phase 1). Only handles the two
// events web push notifications need — no offline caching yet.

self.addEventListener("push", (event) => {
  let data = { title: "loksewa.net", body: "", url: "/ne" };
  try {
    if (event.data) data = { ...data, ...event.data.json() };
  } catch {
    // ignore malformed payloads
  }

  event.waitUntil(
    self.registration.showNotification(data.title, {
      body: data.body,
      icon: "/icon.svg",
      data: { url: data.url },
    }),
  );
});

self.addEventListener("notificationclick", (event) => {
  event.notification.close();
  const url = event.notification.data?.url ?? "/ne";
  event.waitUntil(self.clients.openWindow(url));
});
