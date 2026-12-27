(function () {
  "use strict";

  var DAY_MS = 24 * 60 * 60 * 1000;
  var STATE_PREFIX = "lk_popup_state_v1_";
  var SESSION_KEY = "lk_popup_session_v1";

  // Pure logic below — no DOM/Date.now()/storage — so it's unit-testable
  // directly (see static/js/popups.test.js).

  function escapeRegex(s) {
    return s.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
  }

  function pathMatches(path, patterns) {
    if (!patterns || !patterns.length) return false;
    for (var i = 0; i < patterns.length; i++) {
      var pattern = (patterns[i] || "").trim();
      if (!pattern) continue;
      if (pattern.indexOf("*") === -1) {
        if (path === pattern || path.indexOf(pattern) === 0) return true;
      } else {
        var re = new RegExp("^" + pattern.split("*").map(escapeRegex).join(".*") + "$");
        if (re.test(path)) return true;
      }
    }
    return false;
  }

  // One popup's own rules: device/schedule targeting, PWA installability,
  // and its personal dismiss/join history.
  function evaluatePopup(popup, state, ctx) {
    state = state || {};
    if (!popup.enabled) return { eligible: false, reason: "disabled" };
    if (popup.device && popup.device !== "all" && popup.device !== ctx.device) {
      return { eligible: false, reason: "device" };
    }
    if (popup.startAt && ctx.now < Date.parse(popup.startAt)) return { eligible: false, reason: "not-started" };
    if (popup.endAt && ctx.now > Date.parse(popup.endAt)) return { eligible: false, reason: "ended" };
    if (popup.includeOnlyPaths && popup.includeOnlyPaths.length && !pathMatches(ctx.path, popup.includeOnlyPaths)) {
      return { eligible: false, reason: "path-not-included" };
    }

    if (popup.type === "pwa") {
      if (ctx.isStandalone) return { eligible: false, reason: "standalone" };
      if (!ctx.pwaInstallable) return { eligible: false, reason: "not-installable" };
      if (state.installedAt) return { eligible: false, reason: "installed" };
    } else if (state.joinedAt && state.joinedVersion === popup.version) {
      if (ctx.now - state.joinedAt < popup.afterClickDays * DAY_MS) {
        return { eligible: false, reason: "joined-cooldown" };
      }
    }

    // A version bump resets dismissal history entirely.
    if (state.dismissCount > 0 && state.dismissVersion === popup.version) {
      if (state.dismissCount >= popup.maxDismissals) return { eligible: false, reason: "max-dismissals" };
      var snoozeDays = Math.min(popup.snoozeDays * Math.pow(2, state.dismissCount - 1), 30);
      if (ctx.now - state.dismissAt < snoozeDays * DAY_MS) return { eligible: false, reason: "snoozed" };
    }

    return { eligible: true, reason: "eligible" };
  }

  // The "only one popup ever" gate: session cap, global cooldown, and
  // page-level suppression. Returns a block reason, or null.
  function globalBlockReason(settings, session, ctx) {
    if (!settings.enabled) return "settings-disabled";
    if (ctx.suppressedByAttribute) return "suppressed-path";
    if (ctx.anyOverlayOpen) return "overlay-open";
    if (ctx.inputFocused) return "input-focused";
    if (settings.excludeInAppBrowsers && ctx.isInAppBrowser) return "in-app-browser";
    if (pathMatches(ctx.path, settings.excludedPaths)) return "excluded-path";
    if (session.shownCount >= settings.maxPerSession) return "session-cap";
    if (session.lastShownAt && ctx.now - session.lastShownAt < settings.globalCooldownHours * 60 * 60 * 1000) {
      return "global-cooldown";
    }
    return null;
  }

  // Highest-priority eligible popup for this page view, or null.
  // `states` is a plain object keyed by popup type.
  function pickPopup(popups, states, session, settings, ctx) {
    var blocked = globalBlockReason(settings, session, ctx);
    if (blocked) return { chosen: null, reason: blocked };
    var sorted = popups.slice().sort(function (a, b) {
      return a.priority - b.priority;
    });
    for (var i = 0; i < sorted.length; i++) {
      var popup = sorted[i];
      var result = evaluatePopup(popup, states[popup.type], ctx);
      if (result.eligible) return { chosen: popup.type, reason: "eligible" };
    }
    return { chosen: null, reason: "none-eligible" };
  }

  var pureApi = { pathMatches: pathMatches, evaluatePopup: evaluatePopup, globalBlockReason: globalBlockReason, pickPopup: pickPopup, DAY_MS: DAY_MS };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = pureApi;
    return; // Node test env — nothing below touches the DOM.
  }
  if (typeof window === "undefined" || typeof document === "undefined") return;

  // Browser runtime

  var configEl = document.getElementById("popup-config");
  if (!configEl) return;
  var config;
  try {
    config = JSON.parse(configEl.textContent || "{}");
  } catch (e) {
    return;
  }
  if (!config || !config.popups || !config.popups.length) return;
  var EVENT_URL = configEl.getAttribute("data-event-url") || "";

  function safeGet(storage, key) {
    try {
      var raw = storage.getItem(key);
      return raw ? JSON.parse(raw) : null;
    } catch (e) {
      return null;
    }
  }
  function safeSet(storage, key, value) {
    try {
      storage.setItem(key, JSON.stringify(value));
    } catch (e) {
      /* unavailable — degrade to "always eligible" */
    }
  }

  function getPopupState(type) {
    return safeGet(window.localStorage, STATE_PREFIX + type) || {};
  }
  function setPopupState(type, state) {
    safeSet(window.localStorage, STATE_PREFIX + type, state);
  }
  function getSession() {
    return safeGet(window.sessionStorage, SESSION_KEY) || { shownCount: 0, lastShownAt: null, impressedTypes: [] };
  }
  function setSession(session) {
    safeSet(window.sessionStorage, SESSION_KEY, session);
  }
  function getAllStates() {
    var states = {};
    config.popups.forEach(function (p) {
      states[p.type] = getPopupState(p.type);
    });
    return states;
  }

  function detectDevice() {
    return window.matchMedia("(max-width: 768px)").matches ? "mobile" : "desktop";
  }
  function isStandaloneDisplay() {
    return window.matchMedia("(display-mode: standalone)").matches || window.navigator.standalone === true;
  }
  function isIOS() {
    return /iphone|ipad|ipod/i.test(window.navigator.userAgent) && !window.MSStream;
  }
  function isInAppBrowser() {
    return /FBAN|FBAV|Instagram|Line\//i.test(window.navigator.userAgent || "");
  }
  function isInputFocused() {
    var el = document.activeElement;
    if (!el) return false;
    return el.tagName === "INPUT" || el.tagName === "TEXTAREA" || el.isContentEditable;
  }
  function isAnyOverlayOpen() {
    return !!document.querySelector(".auth-modal.is-open, .lightbox.is-open, .dropdown-menu.is-open");
  }
  function isSuppressedByAttribute() {
    return document.body.hasAttribute("data-popup-suppress");
  }

  function buildContext() {
    return {
      now: Date.now(),
      path: window.location.pathname,
      device: detectDevice(),
      isStandalone: isStandaloneDisplay(),
      pwaInstallable: isIOS() ? !isStandaloneDisplay() : deferredInstallPrompt !== null,
      isInAppBrowser: isInAppBrowser(),
      inputFocused: isInputFocused(),
      anyOverlayOpen: isAnyOverlayOpen(),
      suppressedByAttribute: isSuppressedByAttribute(),
    };
  }

  function getPopupConfig(type) {
    for (var i = 0; i < config.popups.length; i++) {
      if (config.popups[i].type === type) return config.popups[i];
    }
    return null;
  }

  // PWA installability
  var deferredInstallPrompt = null;
  window.addEventListener("beforeinstallprompt", function (e) {
    e.preventDefault();
    deferredInstallPrompt = e;
  });
  window.addEventListener("appinstalled", function () {
    var state = getPopupState("pwa");
    state.installedAt = Date.now();
    setPopupState("pwa", state);
    deferredInstallPrompt = null;
    if (activeType === "pwa") hideDialog();
    sendBeaconEvent("pwa", "install_completed");
  });

  // Registered eagerly (not just on push opt-in) — Chromium only offers
  // beforeinstallprompt once a controlling SW with a fetch handler is
  // active. Safe alongside push-prompt.js's later register() call: same
  // scriptURL/scope resolves to the same registration, not a second worker.
  if ("serviceWorker" in navigator) {
    window.addEventListener("load", function () {
      navigator.serviceWorker.register("/sw.js").catch(function () {});
    });
  }

  function sendBeaconEvent(type, event) {
    if (!EVENT_URL) return;
    var popup = getPopupConfig(type);
    try {
      var payload = JSON.stringify({ type: type, event: event, version: popup ? popup.version : 1 });
      if (navigator.sendBeacon) {
        navigator.sendBeacon(EVENT_URL, new Blob([payload], { type: "application/json" }));
      } else {
        fetch(EVENT_URL, { method: "POST", body: payload, headers: { "Content-Type": "application/json" }, keepalive: true }).catch(function () {});
      }
    } catch (e) {
      /* best-effort only */
    }
  }
  function sendImpressionOnce(type, session) {
    session.impressedTypes = session.impressedTypes || [];
    if (session.impressedTypes.indexOf(type) !== -1) return;
    session.impressedTypes.push(type);
    setSession(session);
    sendBeaconEvent(type, "impression");
  }

  // Dialog rendering
  function escapeHtml(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }

  var backdropEl = document.getElementById("popup-backdrop");
  var dialogEl = document.getElementById("popup-dialog");
  var activeType = null;
  var focusedBeforeOpen = null;

  function iconSymbolFor(type) {
    if (type === "whatsapp") return "icon-whatsapp";
    if (type === "telegram") return "icon-telegram";
    return "icon-download"; // PWA install
  }

  function renderDialog(popup) {
    var isIOSVariant = popup.type === "pwa" && isIOS();
    dialogEl.className = "popup-dialog popup-dialog--" + popup.type;
    var html =
      '<button type="button" class="popup-dialog__close" data-popup-action="dismiss" aria-label="' +
      escapeHtml(config.closeLabel || "Close") +
      '"><svg class="icon" viewBox="0 0 24 24" aria-hidden="true"><use href="#icon-close"></use></svg></button>' +
      '<span class="popup-dialog__icon" aria-hidden="true"><svg class="icon" viewBox="0 0 24 24"><use href="#' +
      iconSymbolFor(popup.type) +
      '"></use></svg></span>' +
      '<h2 class="popup-dialog__title" id="popup-dialog-title">' +
      escapeHtml(popup.title) +
      "</h2>" +
      '<p class="popup-dialog__description" id="popup-dialog-desc">' +
      escapeHtml(popup.description) +
      "</p>";
    if (isIOSVariant) {
      html +=
        '<ol class="popup-dialog__ios-steps">' +
        "<li>" +
        escapeHtml(config.iosShareLabel) +
        "</li>" +
        "<li>" +
        escapeHtml(config.iosHomeScreenLabel) +
        "</li>" +
        "</ol>";
    }
    html += '<div class="popup-dialog__footer">' + '<button type="button" class="popup-dialog__maybe-later" data-popup-action="dismiss">' + escapeHtml(popup.maybeLater) + "</button>";
    if (!isIOSVariant) {
      html += '<button type="button" class="popup-dialog__primary" data-popup-action="primary">' + escapeHtml(popup.primaryButton) + "</button>";
    }
    html += "</div>";
    dialogEl.innerHTML = html;
  }

  function showDialog(popup, session) {
    renderDialog(popup);
    activeType = popup.type;
    focusedBeforeOpen = document.activeElement;
    backdropEl.classList.add("is-visible");
    dialogEl.classList.add("is-open");
    dialogEl.setAttribute("aria-hidden", "false");
    document.body.classList.add("popup-open");
    requestAnimationFrame(function () {
      dialogEl.classList.add("is-visible");
      dialogEl.focus();
    });
    session.shownCount += 1;
    session.lastShownAt = Date.now();
    setSession(session);
    sendImpressionOnce(popup.type, session);
    document.addEventListener("keydown", onKeydown);
  }

  function hideDialog() {
    if (!activeType) return;
    backdropEl.classList.remove("is-visible");
    dialogEl.classList.remove("is-visible");
    dialogEl.setAttribute("aria-hidden", "true");
    document.body.classList.remove("popup-open");
    document.removeEventListener("keydown", onKeydown);
    activeType = null;
    if (focusedBeforeOpen && typeof focusedBeforeOpen.focus === "function") {
      focusedBeforeOpen.focus();
    }
    focusedBeforeOpen = null;
    setTimeout(function () {
      dialogEl.classList.remove("is-open");
      dialogEl.innerHTML = "";
    }, 200);
  }

  function onKeydown(e) {
    if (e.key === "Escape") {
      e.preventDefault();
      dismissActive();
    } else if (e.key === "Tab") {
      trapFocus(e);
    }
  }

  function trapFocus(e) {
    var focusable = dialogEl.querySelectorAll("button, [href], input, select, textarea, [tabindex]:not([tabindex='-1'])");
    if (!focusable.length) return;
    var first = focusable[0];
    var last = focusable[focusable.length - 1];
    if (e.shiftKey && document.activeElement === first) {
      e.preventDefault();
      last.focus();
    } else if (!e.shiftKey && document.activeElement === last) {
      e.preventDefault();
      first.focus();
    }
  }

  function dismissActive() {
    if (!activeType) return;
    var type = activeType;
    var state = getPopupState(type);
    var popup = getPopupConfig(type);
    if (state.dismissVersion !== (popup && popup.version)) {
      state.dismissCount = 0;
    }
    state.dismissCount = (state.dismissCount || 0) + 1;
    state.dismissAt = Date.now();
    state.dismissVersion = popup ? popup.version : state.dismissVersion;
    setPopupState(type, state);
    sendBeaconEvent(type, "dismiss");
    hideDialog();
  }

  function primaryActionActive() {
    if (!activeType) return;
    var type = activeType;
    var popup = getPopupConfig(type);
    if (type === "pwa") {
      if (deferredInstallPrompt) {
        var prompt = deferredInstallPrompt;
        deferredInstallPrompt = null;
        prompt.prompt();
        prompt.userChoice.then(function (choice) {
          if (choice.outcome === "accepted") sendBeaconEvent("pwa", "install_accepted");
        });
      }
      hideDialog();
      return;
    }
    var state = getPopupState(type);
    state.joinedAt = Date.now();
    state.joinedVersion = popup ? popup.version : state.joinedVersion;
    setPopupState(type, state);
    hideDialog();
    // /go/<channel>/ is the single source of truth for the click count —
    // not the beacon, to avoid double counting.
    window.open("/go/" + type + "/", "_blank", "noopener,noreferrer");
  }

  dialogEl.addEventListener("click", function (e) {
    var action = e.target.closest ? e.target.closest("[data-popup-action]") : null;
    if (!action) return;
    if (action.getAttribute("data-popup-action") === "dismiss") dismissActive();
    else if (action.getAttribute("data-popup-action") === "primary") primaryActionActive();
  });
  backdropEl.addEventListener("click", dismissActive);

  // The chosen popup is armed with one random [delayMin, delayMax] delay
  // that only advances while the tab is visible.
  var armedType = null;
  var armedRemainingMs = 0;
  var armedTimer = null;
  var armedLastTick = null;

  function clearArmed() {
    if (armedTimer) clearInterval(armedTimer);
    armedTimer = null;
    armedType = null;
  }

  function tick() {
    if (document.hidden) {
      armedLastTick = null;
      return;
    }
    var now = Date.now();
    if (armedLastTick === null) armedLastTick = now;
    armedRemainingMs -= now - armedLastTick;
    armedLastTick = now;
    if (armedRemainingMs <= 0) {
      fireArmed();
    }
  }

  function fireArmed() {
    var type = armedType;
    clearArmed();
    if (!type) return;
    var ctx = buildContext();
    var popup = getPopupConfig(type);
    var result = popup ? evaluatePopup(popup, getPopupState(type), ctx) : { eligible: false };
    var blocked = globalBlockReason(config, getSession(), ctx);
    if (!popup || !result.eligible || blocked) return; // conditions changed since arming — just skip, don't force it
    showDialog(popup, getSession());
  }

  function armPopup(type) {
    var popup = getPopupConfig(type);
    if (!popup) return;
    armedType = type;
    var delayMin = popup.delayMinSeconds || 15;
    var delayMax = Math.max(popup.delayMaxSeconds || 30, delayMin);
    armedRemainingMs = (delayMin + Math.random() * (delayMax - delayMin)) * 1000;
    armedLastTick = document.hidden ? null : Date.now();
    armedTimer = setInterval(tick, 1000);
  }

  function evaluateAndArm() {
    if (armedType) return; // already have a candidate queued for this page view
    var ctx = buildContext();
    var decision = pickPopup(config.popups, getAllStates(), getSession(), config, ctx);
    if (decision.chosen) armPopup(decision.chosen);
  }

  // push-prompt.js's existing integration point — it only ever calls
  // canShow("push")/markShown("push"), unchanged here.
  window.popupGate = {
    canShow: function (id) {
      if (activeType) return false;
      var session = getSession();
      if (session.shownCount >= config.maxPerSession) return false;
      if (id === "push") {
        // A higher-priority popup still queued this page view goes first.
        return !armedType && !pickPopup(config.popups, getAllStates(), getSession(), config, buildContext()).chosen;
      }
      return true;
    },
    markShown: function (id) {
      var session = getSession();
      session.shownCount += 1;
      session.lastShownAt = Date.now();
      setSession(session);
    },
  };

  // ?popup=pwa|telegram|whatsapp forces that popup now; ?popup=reset
  // clears all stored state. Gated by config.debug (settings.DEBUG).
  function runDebugHelpers() {
    if (!config.debug) return false;
    var params = new URLSearchParams(window.location.search);
    var forced = params.get("popup");
    if (!forced) return false;
    if (forced === "reset") {
      config.popups.forEach(function (p) {
        try {
          window.localStorage.removeItem(STATE_PREFIX + p.type);
        } catch (e) {
          /* ignore */
        }
      });
      try {
        window.sessionStorage.removeItem(SESSION_KEY);
      } catch (e) {
        /* ignore */
      }
      return true;
    }
    var popup = getPopupConfig(forced);
    if (popup) showDialog(popup, getSession());
    return true;
  }

  function init() {
    if (runDebugHelpers()) return;
    evaluateAndArm();
    document.addEventListener("visibilitychange", function () {
      if (!document.hidden) armedLastTick = Date.now();
    });
  }

  window.addEventListener("load", function () {
    if ("requestIdleCallback" in window) {
      window.requestIdleCallback(init, { timeout: 2000 });
    } else {
      setTimeout(init, 200);
    }
  });
})();
