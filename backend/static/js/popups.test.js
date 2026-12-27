const test = require("node:test");
const assert = require("node:assert/strict");
const { evaluatePopup, globalBlockReason, pickPopup, pathMatches, DAY_MS } = require("./popups.js");

const NOW = Date.parse("2026-12-27T12:00:00Z");

function basePopup(overrides) {
  return Object.assign(
    {
      type: "telegram",
      enabled: true,
      priority: 1,
      device: "all",
      startAt: null,
      endAt: null,
      includeOnlyPaths: [],
      delayMinSeconds: 15,
      delayMaxSeconds: 30,
      snoozeDays: 3,
      maxDismissals: 3,
      afterClickDays: 180,
      version: 1,
    },
    overrides
  );
}

function baseSettings(overrides) {
  return Object.assign(
    {
      enabled: true,
      maxPerSession: 1,
      globalCooldownHours: 24,
      excludedPaths: [],
      excludeInAppBrowsers: true,
    },
    overrides
  );
}

function baseCtx(overrides) {
  return Object.assign(
    {
      now: NOW,
      path: "/en/",
      device: "desktop",
      isStandalone: false,
      pwaInstallable: false,
      isInAppBrowser: false,
      inputFocused: false,
      anyOverlayOpen: false,
      suppressedByAttribute: false,
    },
    overrides
  );
}

test("pathMatches: exact, prefix and wildcard patterns", () => {
  assert.equal(pathMatches("/en/quiz/take/", ["/en/quiz/take/"]), true);
  assert.equal(pathMatches("/en/quiz/take/1/", ["/en/quiz/take/"]), true);
  assert.equal(pathMatches("/en/other/", ["/en/quiz/take/"]), false);
  assert.equal(pathMatches("/en/community/post/abc/edit/", ["*edit*"]), true);
  assert.equal(pathMatches("/en/", []), false);
});

test("evaluatePopup: disabled popup is never eligible", () => {
  const result = evaluatePopup(basePopup({ enabled: false }), {}, baseCtx());
  assert.equal(result.eligible, false);
  assert.equal(result.reason, "disabled");
});

test("evaluatePopup: device targeting excludes a mismatched device", () => {
  const popup = basePopup({ device: "mobile" });
  assert.equal(evaluatePopup(popup, {}, baseCtx({ device: "desktop" })).eligible, false);
  assert.equal(evaluatePopup(popup, {}, baseCtx({ device: "mobile" })).eligible, true);
});

test("evaluatePopup: PWA requires installability and is blocked when standalone", () => {
  const pwa = basePopup({ type: "pwa" });
  assert.equal(evaluatePopup(pwa, {}, baseCtx({ pwaInstallable: false })).reason, "not-installable");
  assert.equal(evaluatePopup(pwa, {}, baseCtx({ pwaInstallable: true, isStandalone: true })).reason, "standalone");
  assert.equal(evaluatePopup(pwa, {}, baseCtx({ pwaInstallable: true })).eligible, true);
});

test("evaluatePopup: PWA already installed is never shown again", () => {
  const pwa = basePopup({ type: "pwa" });
  const state = { installedAt: NOW - DAY_MS };
  assert.equal(evaluatePopup(pwa, state, baseCtx({ pwaInstallable: true })).reason, "installed");
});

test("evaluatePopup: joined cooldown blocks telegram/whatsapp until afterClickDays passes", () => {
  const popup = basePopup({ afterClickDays: 180, version: 1 });
  const state = { joinedAt: NOW - 10 * DAY_MS, joinedVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).reason, "joined-cooldown");
  const pastCooldown = { joinedAt: NOW - 200 * DAY_MS, joinedVersion: 1 };
  assert.equal(evaluatePopup(popup, pastCooldown, baseCtx()).eligible, true);
});

test("evaluatePopup: version bump resets the joined cooldown", () => {
  const popup = basePopup({ afterClickDays: 180, version: 2 });
  const state = { joinedAt: NOW - 10 * DAY_MS, joinedVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).eligible, true);
});

test("evaluatePopup: snooze doubles on each dismissal, capped at 30 days", () => {
  const popup = basePopup({ snoozeDays: 3, maxDismissals: 10, version: 1 });
  // 1st dismissal: 3 days
  let state = { dismissCount: 1, dismissAt: NOW - 2 * DAY_MS, dismissVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).reason, "snoozed");
  state = { dismissCount: 1, dismissAt: NOW - 4 * DAY_MS, dismissVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).eligible, true);
  // 2nd dismissal: 6 days
  state = { dismissCount: 2, dismissAt: NOW - 5 * DAY_MS, dismissVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).reason, "snoozed");
  state = { dismissCount: 2, dismissAt: NOW - 7 * DAY_MS, dismissVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).eligible, true);
  // 5th dismissal would be 3*2^4=48 days uncapped, but caps at 30
  state = { dismissCount: 5, dismissAt: NOW - 29 * DAY_MS, dismissVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).reason, "snoozed");
  state = { dismissCount: 5, dismissAt: NOW - 31 * DAY_MS, dismissVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).eligible, true);
});

test("evaluatePopup: max dismissals reached means never again", () => {
  const popup = basePopup({ snoozeDays: 1, maxDismissals: 3, version: 1 });
  const state = { dismissCount: 3, dismissAt: NOW - 100 * DAY_MS, dismissVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).reason, "max-dismissals");
});

test("evaluatePopup: version bump resets dismissal history entirely", () => {
  const popup = basePopup({ snoozeDays: 1, maxDismissals: 1, version: 2 });
  const state = { dismissCount: 1, dismissAt: NOW, dismissVersion: 1 };
  assert.equal(evaluatePopup(popup, state, baseCtx()).eligible, true);
});

test("evaluatePopup: scheduling window (startAt/endAt)", () => {
  const popup = basePopup({ startAt: "2027-01-01T00:00:00Z" });
  assert.equal(evaluatePopup(popup, {}, baseCtx()).reason, "not-started");
  const ended = basePopup({ endAt: "2026-01-01T00:00:00Z" });
  assert.equal(evaluatePopup(ended, {}, baseCtx()).reason, "ended");
});

test("evaluatePopup: includeOnlyPaths restricts to matching pages", () => {
  const popup = basePopup({ includeOnlyPaths: ["/en/rewards/"] });
  assert.equal(evaluatePopup(popup, {}, baseCtx({ path: "/en/" })).reason, "path-not-included");
  assert.equal(evaluatePopup(popup, {}, baseCtx({ path: "/en/rewards/" })).eligible, true);
});

test("globalBlockReason: settings disabled blocks everything", () => {
  assert.equal(globalBlockReason(baseSettings({ enabled: false }), { shownCount: 0 }, baseCtx()), "settings-disabled");
});

test("globalBlockReason: suppression rules (quiz in progress, overlay, input, excluded path, in-app browser)", () => {
  const settings = baseSettings();
  const session = { shownCount: 0 };
  assert.equal(globalBlockReason(settings, session, baseCtx({ suppressedByAttribute: true })), "suppressed-path");
  assert.equal(globalBlockReason(settings, session, baseCtx({ anyOverlayOpen: true })), "overlay-open");
  assert.equal(globalBlockReason(settings, session, baseCtx({ inputFocused: true })), "input-focused");
  assert.equal(globalBlockReason(settings, session, baseCtx({ isInAppBrowser: true })), "in-app-browser");
  assert.equal(
    globalBlockReason(baseSettings({ excludedPaths: ["/en/quiz/take/"] }), session, baseCtx({ path: "/en/quiz/take/" })),
    "excluded-path"
  );
});

test("globalBlockReason: session cap stops a second popup in the same session", () => {
  const settings = baseSettings({ maxPerSession: 1 });
  assert.equal(globalBlockReason(settings, { shownCount: 1 }, baseCtx()), "session-cap");
  assert.equal(globalBlockReason(settings, { shownCount: 0 }, baseCtx()), null);
});

test("globalBlockReason: global cooldown between any two popups", () => {
  const settings = baseSettings({ globalCooldownHours: 24, maxPerSession: 5 });
  const recently = { shownCount: 1, lastShownAt: NOW - 1 * 60 * 60 * 1000 };
  assert.equal(globalBlockReason(settings, recently, baseCtx()), "global-cooldown");
  const longAgo = { shownCount: 1, lastShownAt: NOW - 25 * 60 * 60 * 1000 };
  assert.equal(globalBlockReason(settings, longAgo, baseCtx()), null);
});

test("pickPopup: priority order picks the lowest-priority-number eligible popup", () => {
  const popups = [basePopup({ type: "whatsapp", priority: 2 }), basePopup({ type: "pwa", priority: 0 }), basePopup({ type: "telegram", priority: 1 })];
  const states = { pwa: {}, telegram: {}, whatsapp: {} };
  const ctx = baseCtx({ pwaInstallable: true });
  const decision = pickPopup(popups, states, { shownCount: 0 }, baseSettings(), ctx);
  assert.equal(decision.chosen, "pwa");
});

test("pickPopup: falls through to the next popup when the highest priority one is ineligible", () => {
  const popups = [basePopup({ type: "pwa", priority: 0 }), basePopup({ type: "telegram", priority: 1 })];
  const states = { pwa: {}, telegram: {} };
  const ctx = baseCtx({ pwaInstallable: false }); // pwa not installable
  const decision = pickPopup(popups, states, { shownCount: 0 }, baseSettings(), ctx);
  assert.equal(decision.chosen, "telegram");
});

test("pickPopup: returns null when nothing is eligible", () => {
  const popups = [basePopup({ type: "telegram", enabled: false })];
  const decision = pickPopup(popups, { telegram: {} }, { shownCount: 0 }, baseSettings(), baseCtx());
  assert.equal(decision.chosen, null);
});

test("pickPopup: respects the global gate even with eligible popups", () => {
  const popups = [basePopup({ type: "telegram" })];
  const decision = pickPopup(popups, { telegram: {} }, { shownCount: 1 }, baseSettings({ maxPerSession: 1 }), baseCtx());
  assert.equal(decision.chosen, null);
  assert.equal(decision.reason, "session-cap");
});
