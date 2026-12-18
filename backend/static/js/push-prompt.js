(function () {
  // The mobile prompt sits just above the bottom nav; measuring its real
  // rendered height (rather than guessing a fixed rem value) is what
  // actually guarantees no overlap regardless of label length/locale or
  // the device's safe-area inset.
  function syncBottomNavHeight() {
    var nav = document.querySelector(".bottom-nav");
    if (!nav || getComputedStyle(nav).display === "none") return;
    document.documentElement.style.setProperty("--bottom-nav-h", nav.offsetHeight + "px");
  }
  syncBottomNavHeight();
  window.addEventListener("resize", syncBottomNavHeight);

  var prompt = document.getElementById("push-prompt");
  if (!prompt) return;
  if (!("Notification" in window) || !("serviceWorker" in navigator) || !("PushManager" in window)) {
    return; // unsupported browser — nothing to offer
  }

  var STORAGE_KEY = "loksewa_push_dismissed_at";
  var COOLDOWN_MS = 7 * 24 * 60 * 60 * 1000; // re-ask after a week, not never again

  function urlBase64ToUint8Array(base64String) {
    var padding = "=".repeat((4 - (base64String.length % 4)) % 4);
    var base64 = (base64String + padding).replace(/-/g, "+").replace(/_/g, "/");
    var rawData = window.atob(base64);
    var output = new Uint8Array(rawData.length);
    for (var i = 0; i < rawData.length; i++) output[i] = rawData.charCodeAt(i);
    return output;
  }

  function withTimeout(promise, ms) {
    return new Promise(function (resolve, reject) {
      var timer = setTimeout(function () {
        reject(new Error("timed out"));
      }, ms);
      promise.then(
        function (value) {
          clearTimeout(timer);
          resolve(value);
        },
        function (err) {
          clearTimeout(timer);
          reject(err);
        }
      );
    });
  }

  function sendSubscription(subscription) {
    var json = subscription.toJSON();
    // The subscribe endpoint is deliberately @csrf_exempt (a service
    // worker push subscription has no page/CSRF-cookie context of its
    // own to send a token from) — no X-CSRFToken needed here.
    return fetch(prompt.dataset.subscribeUrl, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ endpoint: json.endpoint, keys: json.keys, locale: prompt.dataset.locale || "ne" }),
    });
  }

  // The actual handshake with the browser's push service (Google's for
  // Chrome) is the one step a slow or unreachable network can hang on
  // indefinitely rather than reject quickly — bounded here so a flaky
  // connection leaves the button usable again instead of stuck disabled.
  var SUBSCRIBE_TIMEOUT_MS = 10000;

  function subscribe() {
    return navigator.serviceWorker
      .register("/sw.js")
      .then(function (registration) {
        return withTimeout(
          registration.pushManager.subscribe({
            userVisibleOnly: true,
            applicationServerKey: urlBase64ToUint8Array(prompt.dataset.vapidKey),
          }),
          SUBSCRIBE_TIMEOUT_MS
        );
      })
      .then(sendSubscription);
  }

  function subscribeSilently() {
    navigator.serviceWorker
      .register("/sw.js")
      .then(function (registration) {
        return registration.pushManager.getSubscription().then(function (existing) {
          return (
            existing ||
            withTimeout(
              registration.pushManager.subscribe({
                userVisibleOnly: true,
                applicationServerKey: urlBase64ToUint8Array(prompt.dataset.vapidKey),
              }),
              SUBSCRIBE_TIMEOUT_MS
            )
          );
        });
      })
      .then(sendSubscription)
      .catch(function () {
        // Best-effort — someone who already granted permission shouldn't
        // see an error over a background resubscribe attempt.
      });
  }

  function openPrompt() {
    prompt.classList.add("is-open");
    prompt.setAttribute("aria-hidden", "false");
    requestAnimationFrame(function () {
      prompt.classList.add("is-visible");
    });
    // Hides the "+" new-post FAB (and any other fixed control) while
    // this is open — see .popup-open in main.css. Safe to toggle
    // directly (not a counter) since the gate guarantees community and
    // push never show at once.
    document.body.classList.add("popup-open");
  }

  function closePrompt() {
    prompt.classList.remove("is-visible");
    prompt.setAttribute("aria-hidden", "true");
    document.body.classList.remove("popup-open");
    // Frees the shared slot regardless of how this prompt closed (the
    // dismiss link, Esc, or a successful enable) — one place rather than
    // every call site that can end up here.
    setTimeout(function () {
      prompt.classList.remove("is-open");
    }, 200);
  }

  function dismissedRecently() {
    var raw = localStorage.getItem(STORAGE_KEY);
    return !!raw && Date.now() - parseInt(raw, 10) < COOLDOWN_MS;
  }

  // The community-join banner has priority — window.popupGate.canShow
  // returns false for "push" for as long as community might still show
  // this session (see popup-coordinator.js), so this just retries every
  // few seconds rather than giving up outright.
  function tryOpen(afterMs) {
    setTimeout(function attempt() {
      if (!window.popupGate || window.popupGate.canShow("push")) {
        if (window.popupGate) window.popupGate.markShown("push");
        openPrompt();
        return;
      }
      setTimeout(attempt, 3000);
    }, afterMs);
  }

  if (Notification.permission === "granted") {
    subscribeSilently();
  } else if (Notification.permission === "default" && !dismissedRecently()) {
    if (prompt.dataset.deferUntilInteraction === "true") {
      // The rewards store asked not to show this until the visitor has
      // actually done something on the page — a cold popup competing
      // with the redeem flow for attention on the very first paint
      // would just be noise. Wait for their first real interaction
      // (a chip, a button, scrolling the grid) before the usual timer.
      var armed = false;
      var arm = function () {
        if (armed) return;
        armed = true;
        document.removeEventListener("click", arm);
        document.removeEventListener("keydown", arm);
        document.removeEventListener("scroll", arm);
        tryOpen(2000);
      };
      document.addEventListener("click", arm, { passive: true });
      document.addEventListener("keydown", arm);
      document.addEventListener("scroll", arm, { passive: true, once: true });
    } else {
      tryOpen(2000);
    }
  }
  // permission === "denied": never show anything — the browser would just refuse anyway.

  function dismiss() {
    localStorage.setItem(STORAGE_KEY, String(Date.now()));
    closePrompt();
  }

  document.getElementById("push-prompt-dismiss").addEventListener("click", dismiss);
  document.getElementById("push-prompt-close").addEventListener("click", dismiss);

  document.getElementById("push-prompt-enable").addEventListener("click", function () {
    var button = document.getElementById("push-prompt-enable");
    button.disabled = true;
    Notification.requestPermission()
      .then(function (permission) {
        if (permission !== "granted") return;
        return subscribe();
      })
      .catch(function () {
        // Permission granted but the subscribe round-trip failed or timed
        // out — nothing more to do here; there's no subscription to retry
        // automatically, and the prompt closing either way avoids a stuck
        // disabled button with no feedback.
      })
      .finally(function () {
        button.disabled = false;
        closePrompt();
      });
  });
})();
