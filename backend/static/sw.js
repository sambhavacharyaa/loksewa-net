// Minimal push-only service worker — this app isn't a full offline PWA
// (no cache-first asset strategy, no manifest-driven install prompt yet),
// just enough to receive and display a Web Push notification, which the
// Push API requires a registered service worker for either way.

self.addEventListener("activate", function (event) {
  // Without this, a page open at the moment of the *first* registration
  // is never "controlled" until it's reloaded — harmless for subscribing
  // (that only needs the registration, not control), but it means
  // `navigator.serviceWorker.ready` would hang on that first load for
  // anything that does check it.
  event.waitUntil(self.clients.claim());
});

self.addEventListener("push", function (event) {
  var data = {};
  try {
    data = event.data ? event.data.json() : {};
  } catch (e) {
    // Not JSON — ignore rather than crash the handler over a malformed payload.
  }
  var title = data.title || "loksewa.net";
  var options = {
    body: data.body || "",
    // The square icon mark, not the full wordmark lockup — the OS crops
    // notification icons to a square/circle regardless, so the mark reads
    // far better here than a ~6:1 wide logo would.
    icon: "/static/images/icon-mark.png",
    data: { url: data.url || "/" },
  };
  event.waitUntil(self.registration.showNotification(title, options));
});

self.addEventListener("notificationclick", function (event) {
  event.notification.close();
  var url = (event.notification.data && event.notification.data.url) || "/";
  event.waitUntil(
    self.clients.matchAll({ type: "window" }).then(function (clientList) {
      for (var i = 0; i < clientList.length; i++) {
        if (clientList[i].url === url && "focus" in clientList[i]) {
          return clientList[i].focus();
        }
      }
      if (self.clients.openWindow) return self.clients.openWindow(url);
    })
  );
});
