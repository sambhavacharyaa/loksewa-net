// Minimal service worker — push notifications plus just enough of a
// `fetch` handler to satisfy PWA installability (Chromium's install
// criteria require a service worker with a fetch handler registered in
// scope; it doesn't need to actually cache anything). This is still not
// a full offline-first PWA: every request just passes straight through
// to the network, unchanged.

self.addEventListener("fetch", function (event) {
  event.respondWith(fetch(event.request));
});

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
