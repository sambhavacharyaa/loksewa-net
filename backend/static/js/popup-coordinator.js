(function () {
  // Shared gate so the community-join banner and the push-notification
  // prompt never show at once, and so at most one of them shows per
  // session (storage-backed, not an in-memory flag, since "per session"
  // and the 24h cross-session rule both need to survive page loads).
  window.popupGate = window.popupGate || {
    SESSION_KEY: "loksewa_popup_shown_session",
    COMMUNITY_LAST_SHOWN_KEY: "loksewa_community_last_shown_at",
    PUSH_AFTER_COMMUNITY_COOLDOWN_MS: 24 * 60 * 60 * 1000,

    // Community has priority: set synchronously by community-prompt.js,
    // before push-prompt.js's own setup runs (guaranteed by the plain,
    // in-order <script> tags in base.html — community-prompt.js loads
    // before push-prompt.js, and neither is deferred). true means
    // "community could still show later this page view or a future one
    // this session" — push defers for the whole session while that
    // holds, re-evaluated fresh on every page load. false means
    // community has permanently opted out or is currently snoozed, so
    // there's no contention and push may proceed on its own timer.
    communityMayShow: true,

    storage: function (fn, fallback) {
      try {
        return fn();
      } catch (e) {
        return fallback;
      }
    },

    // A belt-and-suspenders check against the real DOM, not just this
    // object's own bookkeeping — catches two `.is-visible` popups
    // regardless of how that happened.
    anyPopupVisible: function () {
      return !!document.querySelector('[id$="-prompt"].is-visible');
    },

    shownThisSession: function () {
      var self = this;
      return this.storage(function () {
        return !!sessionStorage.getItem(self.SESSION_KEY);
      }, false);
    },

    canShow: function (id) {
      if (this.anyPopupVisible() || this.shownThisSession()) return false;
      if (id === "push") {
        if (this.communityMayShow) return false;
        var self = this;
        var lastCommunity = this.storage(function () {
          return localStorage.getItem(self.COMMUNITY_LAST_SHOWN_KEY);
        }, null);
        if (lastCommunity && Date.now() - parseInt(lastCommunity, 10) < this.PUSH_AFTER_COMMUNITY_COOLDOWN_MS) {
          return false;
        }
      }
      return true;
    },

    markShown: function (id) {
      var self = this;
      this.storage(function () {
        sessionStorage.setItem(self.SESSION_KEY, id);
      });
      if (id === "community") {
        this.storage(function () {
          localStorage.setItem(self.COMMUNITY_LAST_SHOWN_KEY, String(Date.now()));
        });
      }
    },
  };
})();
