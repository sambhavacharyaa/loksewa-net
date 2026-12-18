(function () {
  var template = document.getElementById("community-prompt-template");
  if (!template) return;

  function storage(fn, fallback) {
    try {
      return fn();
    } catch (e) {
      return fallback;
    }
  }

  var NEXT_PAGE_MS = (parseInt(template.dataset.nextPageSeconds, 10) || 3) * 1000;
  var FIRST_VISIT_MS = (parseInt(template.dataset.firstVisitSeconds, 10) || 15) * 1000;
  var SCROLL_PERCENT = parseInt(template.dataset.scrollPercent, 10) || 25;
  var RETURNING_MS = (parseInt(template.dataset.returningSeconds, 10) || 5) * 1000;
  var POST_QUIZ_MS = (parseInt(template.dataset.postQuizSeconds, 10) || 2) * 1000;
  var SNOOZE_DAYS = (template.dataset.snoozeDays || "3,14,60")
    .split(",")
    .map(function (n) {
      return parseInt(n, 10);
    })
    .filter(function (n) {
      return !isNaN(n);
    });
  var EVENT_URL = template.dataset.eventUrl || "";
  var DEBUG_HELPERS = template.dataset.debugHelpers === "true";
  var EXIT_INTENT_MIN_MS = 10000;
  var IDLE_MS = 800;
  var POLL_MS = 300;

  var OPTED_OUT_KEY = "loksewa_community_opted_out";
  var DISMISS_COUNT_KEY = "loksewa_community_dismiss_count";
  var DISMISS_AT_KEY = "loksewa_community_dismissed_at";
  var PAGEVIEW_KEY = "loksewa_pageviews_count";
  var SESSION_START_KEY = "loksewa_session_started_at";
  var VISIT_COUNT_KEY = "loksewa_visit_count";
  var LAST_VISIT_DATE_KEY = "loksewa_last_visit_date";
  var POST_QUIZ_PENDING_KEY = "loksewa_post_quiz_pending";

  function joinedKey(channel) {
    return "loksewa_community_joined_" + channel;
  }

  // --- DEBUG-only test helpers (section 4) --------------------------
  // The query params do nothing at all unless the template itself
  // rendered data-debug-helpers="true", which only happens when
  // settings.DEBUG is True — enforced server-side, not by hiding a
  // client-side check that a user could just skip past.
  if (DEBUG_HELPERS) {
    var params = new URLSearchParams(window.location.search);
    if (params.get("community_prompt") === "reset") {
      storage(function () {
        [
          OPTED_OUT_KEY,
          DISMISS_COUNT_KEY,
          DISMISS_AT_KEY,
          joinedKey("whatsapp"),
          joinedKey("telegram"),
          VISIT_COUNT_KEY,
          LAST_VISIT_DATE_KEY,
        ].forEach(function (k) {
          localStorage.removeItem(k);
        });
        if (window.popupGate) localStorage.removeItem(window.popupGate.COMMUNITY_LAST_SHOWN_KEY);
      });
      storage(function () {
        [PAGEVIEW_KEY, SESSION_START_KEY, POST_QUIZ_PENDING_KEY].forEach(function (k) {
          sessionStorage.removeItem(k);
        });
        if (window.popupGate) sessionStorage.removeItem(window.popupGate.SESSION_KEY);
      });
      params.delete("community_prompt");
      var qs = params.toString();
      window.history.replaceState(null, "", window.location.pathname + (qs ? "?" + qs : ""));
    }
  }

  function hasJoined(channel) {
    return storage(function () {
      return localStorage.getItem(joinedKey(channel)) === "1";
    }, false);
  }

  function bothJoined() {
    return hasJoined("whatsapp") && hasJoined("telegram");
  }

  function optedOut() {
    return storage(function () {
      return localStorage.getItem(OPTED_OUT_KEY) === "1";
    }, false);
  }

  // Progressive snooze: the Nth dismissal uses SNOOZE_DAYS[N-1]; once N
  // exceeds the list, it never auto-shows again (a 4-day list would mean
  // 4 tiers before "never" — the length itself is the setting, not a
  // hardcoded "3 strikes").
  function dismissCount() {
    return storage(function () {
      return parseInt(localStorage.getItem(DISMISS_COUNT_KEY), 10) || 0;
    }, 0);
  }

  function currentlySnoozed() {
    var count = dismissCount();
    if (count === 0) return false;
    if (count > SNOOZE_DAYS.length) return true;
    var lastAt = storage(function () {
      return parseInt(localStorage.getItem(DISMISS_AT_KEY), 10) || 0;
    }, 0);
    var windowMs = SNOOZE_DAYS[count - 1] * 24 * 60 * 60 * 1000;
    return !!lastAt && Date.now() - lastAt < windowMs;
  }

  function recordDismiss() {
    var count = dismissCount() + 1;
    storage(function () {
      localStorage.setItem(DISMISS_COUNT_KEY, String(count));
      localStorage.setItem(DISMISS_AT_KEY, String(Date.now()));
    });
  }

  function sendEvent(event) {
    if (!EVENT_URL) return;
    var csrftoken = storage(function () {
      var match = document.cookie.match("(^|;)\\s*csrftoken\\s*=\\s*([^;]+)");
      return match ? decodeURIComponent(match[2]) : "";
    }, "");
    try {
      fetch(EVENT_URL, {
        method: "POST",
        headers: { "Content-Type": "application/json", "X-CSRFToken": csrftoken },
        body: JSON.stringify({ event: event }),
        keepalive: true,
        credentials: "same-origin",
      }).catch(function () {});
    } catch (e) {
      /* best-effort analytics beacon — never blocks the feature itself */
    }
  }

  var forceOpen = DEBUG_HELPERS && new URLSearchParams(window.location.search).get("community_prompt") === "1";

  // Computed synchronously, before push-prompt.js runs its own setup —
  // lets push know (via window.popupGate.communityMayShow) whether this
  // overlay might still show later this session, without waiting for
  // any trigger to actually fire first.
  var mayShow = forceOpen || (!optedOut() && !bothJoined() && !currentlySnoozed());
  window.popupGate.communityMayShow = mayShow;

  if (!mayShow) return;

  // --- Session / page-view bookkeeping (drives triggers A/B/C) ------
  var isNewSession = !storage(function () {
    return !!sessionStorage.getItem(SESSION_START_KEY);
  }, false);

  var pageviews = storage(function () {
    var n = (parseInt(sessionStorage.getItem(PAGEVIEW_KEY), 10) || 0) + 1;
    sessionStorage.setItem(PAGEVIEW_KEY, String(n));
    return n;
  }, 1);

  storage(function () {
    if (!sessionStorage.getItem(SESSION_START_KEY)) {
      sessionStorage.setItem(SESSION_START_KEY, String(Date.now()));
    }
  });

  var isReturningVisitor = false;
  if (isNewSession) {
    sendEvent("session");
    var today = new Date().toISOString().slice(0, 10);
    var lastVisitDate = storage(function () {
      return localStorage.getItem(LAST_VISIT_DATE_KEY);
    }, null);
    isReturningVisitor = !!lastVisitDate && lastVisitDate !== today;
    storage(function () {
      localStorage.setItem(LAST_VISIT_DATE_KEY, today);
      var visits = (parseInt(localStorage.getItem(VISIT_COUNT_KEY), 10) || 0) + 1;
      localStorage.setItem(VISIT_COUNT_KEY, String(visits));
    });
  }

  // One-shot: read-and-clear, regardless of whether trigger D actually
  // ends up firing on this page — "the next page" means this one.
  var postQuizPending = storage(function () {
    var v = sessionStorage.getItem(POST_QUIZ_PENDING_KEY) === "1";
    if (v) sessionStorage.removeItem(POST_QUIZ_PENDING_KEY);
    return v;
  }, false);

  // SEARCH-ENTRY RULE: a visitor landing from a search engine sees the
  // actual page first — triggers B and C (both page-1-only "on arrival"
  // signals) are suppressed on that first page. A is structurally
  // impossible on page 1 anyway; D and E are untouched by this rule.
  var SEARCH_ENGINE_RE = /(^|\.)google\.|(^|\.)bing\.|duckduckgo\.com|search\.yahoo\.|(^|\.)yahoo\.|yandex\.|baidu\.com|ecosia\.org/i;
  var isSearchReferrer = storage(function () {
    return SEARCH_ENGINE_RE.test(document.referrer || "");
  }, false);
  var suppressFirstPageTriggers = pageviews === 1 && isSearchReferrer;

  function anyOtherModalOpen() {
    return !!document.querySelector(".auth-modal.is-open") || !!document.querySelector("dialog[open]:not(#community-prompt)");
  }

  function inputFocused() {
    var el = document.activeElement;
    if (!el) return false;
    var tag = el.tagName;
    return tag === "INPUT" || tag === "TEXTAREA" || el.isContentEditable;
  }

  function keyboardOpen() {
    if (!window.visualViewport) return false;
    return window.visualViewport.height < window.innerHeight * 0.75;
  }

  var lastScrollOrTouchAt = Date.now();
  function markActivity() {
    lastScrollOrTouchAt = Date.now();
  }
  window.addEventListener("scroll", markActivity, { passive: true });
  window.addEventListener("touchstart", markActivity, { passive: true });
  window.addEventListener("touchmove", markActivity, { passive: true });

  function scrollPercent() {
    var doc = document.documentElement;
    var scrollable = doc.scrollHeight - window.innerHeight;
    if (scrollable <= 0) return 100;
    return ((window.scrollY || doc.scrollTop) / scrollable) * 100;
  }

  function guardsPass() {
    return !anyOtherModalOpen() && !inputFocused() && !keyboardOpen() && Date.now() - lastScrollOrTouchAt >= IDLE_MS;
  }

  // Trigger E: desktop/mouse only — a touch device has no pointer to
  // leave through the top edge in the first place.
  var exitIntentDetected = false;
  if (window.matchMedia && window.matchMedia("(hover: hover) and (pointer: fine)").matches) {
    document.addEventListener("mouseout", function (e) {
      if (e.clientY <= 0 && !e.relatedTarget) exitIntentDetected = true;
    });
  }

  var pageLoadedAt = Date.now();

  function firstTrueTrigger() {
    var elapsed = Date.now() - pageLoadedAt;
    if (pageviews >= 2 && elapsed >= NEXT_PAGE_MS) return "A";
    if (
      pageviews === 1 &&
      !suppressFirstPageTriggers &&
      elapsed >= FIRST_VISIT_MS &&
      scrollPercent() >= SCROLL_PERCENT
    ) {
      return "B";
    }
    if (pageviews === 1 && !suppressFirstPageTriggers && isReturningVisitor && elapsed >= RETURNING_MS) {
      return "C";
    }
    if (postQuizPending && elapsed >= POST_QUIZ_MS) return "D";
    if (exitIntentDetected && elapsed >= EXIT_INTENT_MIN_MS) return "E";
    return null;
  }

  var scrollLockY = 0;
  var previouslyFocused = null;

  function lockBodyScroll() {
    scrollLockY = window.scrollY || document.documentElement.scrollTop;
    var scrollbarWidth = window.innerWidth - document.documentElement.clientWidth;
    document.body.style.position = "fixed";
    document.body.style.top = -scrollLockY + "px";
    document.body.style.left = "0";
    document.body.style.right = "0";
    document.body.style.width = "100%";
    if (scrollbarWidth > 0) document.body.style.paddingRight = scrollbarWidth + "px";
  }

  function unlockBodyScroll() {
    document.body.style.position = "";
    document.body.style.top = "";
    document.body.style.left = "";
    document.body.style.right = "";
    document.body.style.width = "";
    document.body.style.paddingRight = "";
    window.scrollTo(0, scrollLockY);
  }

  function openDialog(dialog, triggerLetter) {
    previouslyFocused = document.activeElement;
    lockBodyScroll();
    document.body.classList.add("popup-open");
    dialog.showModal();
    requestAnimationFrame(function () {
      dialog.classList.add("is-visible");
    });
    var firstRow = dialog.querySelector(".community-dialog__row");
    if (firstRow) firstRow.focus();
    window.popupGate.markShown("community");
    sendEvent("shown");
    if (triggerLetter) sendEvent("shown_" + triggerLetter);
  }

  function hideJoinedRows(dialog) {
    ["whatsapp", "telegram"].forEach(function (channel) {
      if (!hasJoined(channel)) return;
      var row = dialog.querySelector('[data-channel="' + channel + '"]');
      if (row) row.style.display = "none";
    });
  }

  function attachHandlers(dialog) {
    dialog.addEventListener("close", function () {
      dialog.classList.remove("is-visible");
      unlockBodyScroll();
      document.body.classList.remove("popup-open");
      if (previouslyFocused && typeof previouslyFocused.focus === "function") {
        previouslyFocused.focus();
      }
    });

    // Esc fires 'cancel' first, then the browser closes the dialog
    // natively — this only needs to record the dismissal, not call
    // close() itself.
    dialog.addEventListener("cancel", function () {
      recordDismiss();
      sendEvent("dismissed");
    });

    // A click that lands directly on the <dialog> element (not a real
    // child — the content sits in its own padding box) is a backdrop
    // click, since the native ::backdrop itself isn't a reachable DOM
    // target.
    dialog.addEventListener("click", function (e) {
      if (e.target !== dialog) return;
      recordDismiss();
      sendEvent("dismissed");
      dialog.close();
    });

    document.getElementById("community-prompt-close").addEventListener("click", function () {
      recordDismiss();
      sendEvent("dismissed");
      dialog.close();
    });

    document.getElementById("community-prompt-dismiss").addEventListener("click", function () {
      recordDismiss();
      sendEvent("dismissed");
      dialog.close();
    });

    document.getElementById("community-prompt-joined").addEventListener("click", function () {
      storage(function () {
        localStorage.setItem(OPTED_OUT_KEY, "1");
      });
      sendEvent("already_joined");
      dialog.close();
    });

    var rows = dialog.querySelectorAll(".community-dialog__row");
    for (var i = 0; i < rows.length; i++) {
      rows[i].addEventListener("click", function (e) {
        var channel = e.currentTarget.dataset.channel;
        storage(function () {
          localStorage.setItem(joinedKey(channel), "1");
        });
        sendEvent(channel === "whatsapp" ? "joined_whatsapp" : "joined_telegram");
        dialog.close();
      });
    }
  }

  function init() {
    var fragment = template.content.cloneNode(true);
    document.body.appendChild(fragment);
    var dialog = document.getElementById("community-prompt");
    hideJoinedRows(dialog);
    attachHandlers(dialog);

    if (forceOpen) {
      openDialog(dialog, null);
      return;
    }

    var timer = setInterval(function () {
      if (!guardsPass() || !window.popupGate.canShow("community")) return;
      var letter = firstTrueTrigger();
      if (!letter) return;
      clearInterval(timer);
      openDialog(dialog, letter);
    }, POLL_MS);
  }

  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", init);
  } else {
    init();
  }
})();
