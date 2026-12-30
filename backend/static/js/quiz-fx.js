(function () {
  "use strict";

  var SOUND_KEY = "quizfx_sound";
  var HAPTICS_KEY = "quizfx_haptics";
  var HINT_KEY = "quizfx_hint_seen";

  // Tunables: freq (Hz), dur (seconds), gain (0-1, before masterGain),
  // vibrate (ms on/off). Tweak and listen on /dev/quiz-fx/.
  var CONFIG = {
    masterGain: 0.25,
    streakThresholds: [3, 5, 10],
    correct: { notes: [n(523.25, 0.11, "triangle", 0.22), n(659.25, 0.12, "triangle", 0.22)], gap: 0.02, vibrate: [15] },
    wrong: { notes: [n(200, 0.16, "sine", 0.18, 170)], gap: 0, vibrate: [60, 40, 60] },
    streak3: {
      notes: [n(659.25, 0.09, "triangle", 0.22), n(784, 0.09, "triangle", 0.24), n(988, 0.11, "triangle", 0.26)],
      gap: 0.015,
      vibrate: [20, 30, 20, 30, 40],
    },
    streak5: {
      notes: [n(784, 0.08, "triangle", 0.24), n(988, 0.08, "triangle", 0.26), n(1175, 0.1, "triangle", 0.28)],
      gap: 0.012,
      vibrate: [20, 30, 20, 30, 40],
    },
    streak10: {
      notes: [n(988, 0.08, "triangle", 0.26), n(1175, 0.08, "triangle", 0.28), n(1568, 0.08, "triangle", 0.3), n(1976, 0.14, "triangle", 0.3)],
      gap: 0.01,
      vibrate: [20, 30, 20, 30, 40],
    },
    completePassed: {
      notes: [n(523.25, 0.13, "triangle", 0.24), n(659.25, 0.13, "triangle", 0.26), n(784, 0.2, "triangle", 0.28)],
      gap: 0.03,
      vibrate: [20, 40, 20, 40, 80],
    },
    completeFailed: { notes: [n(440, 0.16, "sine", 0.16), n(392, 0.22, "sine", 0.14)], gap: 0.03, vibrate: null },
    reward: { notes: [n(1200, 0.06, "triangle", 0.2), n(1600, 0.07, "triangle", 0.22)], gap: 0.015, vibrate: null },
    tick: { notes: [n(1000, 0.015, "sine", 0.05)], gap: 0, vibrate: null },
  };

  function n(freq, dur, type, gain, freqEnd) {
    return { freq: freq, dur: dur, type: type, gain: gain, freqEnd: freqEnd };
  }

  function defaultPrefs() {
    return { sound: false, haptics: true };
  }

  function readPrefs(storage) {
    var prefs = defaultPrefs();
    if (!storage) return prefs;
    try {
      var sound = storage.getItem(SOUND_KEY);
      var haptics = storage.getItem(HAPTICS_KEY);
      if (sound !== null) prefs.sound = sound === "1";
      if (haptics !== null) prefs.haptics = haptics === "1";
    } catch (e) {
      return defaultPrefs();
    }
    return prefs;
  }

  function writePref(storage, key, value) {
    if (!storage) return;
    try {
      storage.setItem(key, value ? "1" : "0");
    } catch (e) {
      /* blocked storage — preference just won't survive a reload */
    }
  }

  function resetStreak() {
    return { count: 0, fired: [] };
  }

  // Each threshold fires once per streak; a wrong answer resets both.
  function pickStreakEffect(count, fired) {
    fired = fired || [];
    if (CONFIG.streakThresholds.indexOf(count) !== -1 && fired.indexOf(count) === -1) {
      return { name: "streak" + count, firedThresholds: fired.concat(count) };
    }
    return { name: null, firedThresholds: fired };
  }

  function pickCompleteEffect(passed) {
    return passed ? "completePassed" : "completeFailed";
  }

  function supportsVibration(nav) {
    return !!(nav && typeof nav.vibrate === "function");
  }

  function shouldVibrate(hapticsOn, reducedMotion, supported) {
    return !!(hapticsOn && supported && !reducedMotion);
  }

  function shouldPlaySound(soundOn, audioSupported) {
    return !!(soundOn && audioSupported);
  }

  var pureApi = {
    CONFIG: CONFIG,
    defaultPrefs: defaultPrefs,
    readPrefs: readPrefs,
    writePref: writePref,
    resetStreak: resetStreak,
    pickStreakEffect: pickStreakEffect,
    pickCompleteEffect: pickCompleteEffect,
    supportsVibration: supportsVibration,
    shouldVibrate: shouldVibrate,
    shouldPlaySound: shouldPlaySound,
  };

  if (typeof module !== "undefined" && module.exports) {
    module.exports = pureApi;
    return; // Node test env — nothing below touches the DOM.
  }
  if (typeof window === "undefined" || typeof document === "undefined") return;

  // Browser runtime

  function safeStorage() {
    try {
      window.localStorage.getItem("quizfx_probe");
      return window.localStorage;
    } catch (e) {
      return null;
    }
  }

  function prefersReducedMotion() {
    try {
      return !!(window.matchMedia && window.matchMedia("(prefers-reduced-motion: reduce)").matches);
    } catch (e) {
      return false;
    }
  }

  var storage = safeStorage();
  var prefs = readPrefs(storage);
  var streakState = resetStreak();
  var audioCtx = null;
  var activeGains = [];

  function ensureContext() {
    if (audioCtx) {
      try {
        audioCtx.resume();
      } catch (e) {}
      return audioCtx;
    }
    var Ctor = window.AudioContext || window.webkitAudioContext;
    if (!Ctor) return null;
    try {
      audioCtx = new Ctor();
      audioCtx.resume();
    } catch (e) {
      audioCtx = null;
    }
    return audioCtx;
  }

  function duckActive() {
    var now = audioCtx.currentTime;
    activeGains.forEach(function (gain) {
      try {
        gain.gain.cancelScheduledValues(now);
        gain.gain.setTargetAtTime(0, now, 0.008);
      } catch (e) {}
    });
    activeGains = [];
  }

  function playTone(ctx, note, startAt) {
    var osc = ctx.createOscillator();
    var gain = ctx.createGain();
    osc.type = note.type;
    osc.frequency.setValueAtTime(note.freq, startAt);
    if (note.freqEnd) osc.frequency.exponentialRampToValueAtTime(Math.max(note.freqEnd, 1), startAt + note.dur);
    gain.gain.setValueAtTime(0, startAt);
    gain.gain.linearRampToValueAtTime(note.gain * CONFIG.masterGain, startAt + 0.012);
    gain.gain.exponentialRampToValueAtTime(0.0001, startAt + note.dur);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(startAt);
    osc.stop(startAt + note.dur + 0.02);
    activeGains.push(gain);
    osc.onended = function () {
      var idx = activeGains.indexOf(gain);
      if (idx !== -1) activeGains.splice(idx, 1);
      try {
        osc.disconnect();
        gain.disconnect();
      } catch (e) {}
    };
  }

  function playEffect(name) {
    if (!shouldPlaySound(prefs.sound, true)) return;
    var effect = CONFIG[name];
    if (!effect) return;
    var ctx = ensureContext();
    if (!ctx) return;
    try {
      duckActive();
      var t = ctx.currentTime;
      effect.notes.forEach(function (note) {
        playTone(ctx, note, t);
        t += note.dur + (effect.gap || 0);
      });
    } catch (e) {
      /* best-effort synth — never breaks the quiz */
    }
  }

  function vibrate(name) {
    var effect = CONFIG[name];
    if (!effect || !effect.vibrate) return;
    if (!shouldVibrate(prefs.haptics, prefersReducedMotion(), supportsVibration(window.navigator))) return;
    try {
      window.navigator.vibrate(effect.vibrate);
    } catch (e) {}
  }

  // Audio + vibration both need a real, recent gesture on a real phone
  // (Android Chrome enforces this; Playwright/automated testing mostly
  // doesn't, so a call site can look fine there and still be silently
  // blocked for real). userActivation lets us check instead of guess: if
  // no gesture is active, queue for the page's next tap/key rather than
  // firing (and likely failing) now. Unsupported browsers (Safari,
  // Firefox) just fire immediately, as there's no way to check there.
  var GESTURE_EVENTS = ["pointerdown", "touchstart", "keydown"];
  var pendingEffects = [];
  var gestureQueued = false;

  function isActivated() {
    try {
      return !window.navigator.userActivation || window.navigator.userActivation.isActive;
    } catch (e) {
      return true;
    }
  }

  function onFirstGesture() {
    GESTURE_EVENTS.forEach(function (evt) {
      document.removeEventListener(evt, onFirstGesture);
    });
    gestureQueued = false;
    var queued = pendingEffects;
    pendingEffects = [];
    queued.forEach(fireNow);
  }

  function fireNow(name) {
    if (document.hidden) return;
    playEffect(name);
    vibrate(name);
  }

  function fire(name) {
    if (document.hidden) return;
    if (isActivated()) {
      fireNow(name);
      return;
    }
    pendingEffects.push(name);
    if (!gestureQueued) {
      gestureQueued = true;
      GESTURE_EVENTS.forEach(function (evt) {
        document.addEventListener(evt, onFirstGesture, { once: true, passive: true });
      });
    }
  }

  var QuizFX = {
    correct: function () {
      fire("correct");
    },
    wrong: function () {
      streakState = resetStreak();
      fire("wrong");
    },
    streak: function (count) {
      var picked = pickStreakEffect(count, streakState.fired);
      streakState = { count: count, fired: picked.firedThresholds };
      if (picked.name) fire(picked.name);
    },
    complete: function (opts) {
      fire(pickCompleteEffect(opts && opts.passed));
    },
    reward: function () {
      fire("reward");
    },
    tick: function () {
      fire("tick");
    },
    setSound: function (value) {
      prefs.sound = !!value;
      writePref(storage, SOUND_KEY, prefs.sound);
    },
    setHaptics: function (value) {
      prefs.haptics = !!value;
      writePref(storage, HAPTICS_KEY, prefs.haptics);
    },
    state: function () {
      return { sound: prefs.sound, haptics: prefs.haptics };
    },
    // dev tuning page only — bypasses the once-per-streak gating.
    _devPlay: function (name) {
      fire(name);
    },
  };
  window.QuizFX = QuizFX;

  document.addEventListener("visibilitychange", function () {
    if (document.hidden && audioCtx) {
      try {
        audioCtx.suspend();
      } catch (e) {}
    }
  });

  // Speaker trigger + two switches + an optional one-time hint, reused
  // via templates/partials/_quizfx_toggle.html's [data-quizfx-root].
  function syncUI(root) {
    var soundSwitch = root.querySelector("[data-quizfx-sound]");
    var hapticsSwitch = root.querySelector("[data-quizfx-haptics]");
    var trigger = root.querySelector("[data-quizfx-trigger]");
    if (soundSwitch) soundSwitch.setAttribute("aria-checked", String(prefs.sound));
    if (hapticsSwitch) hapticsSwitch.setAttribute("aria-checked", String(prefs.haptics));
    if (trigger) trigger.classList.toggle("quizfx-toggle--muted", !prefs.sound);
  }

  function dismissHint(root) {
    var hint = root.querySelector("[data-quizfx-hint]");
    if (!hint) return;
    if (storage && storage.getItem(HINT_KEY)) {
      hint.remove();
      return;
    }
    function close() {
      hint.remove();
      writePref(storage, HINT_KEY, true);
      document.removeEventListener("click", onAnyClick);
    }
    function onAnyClick(e) {
      if (!hint.contains(e.target)) close();
    }
    var closeBtn = hint.querySelector("[data-quizfx-hint-close]");
    if (closeBtn) closeBtn.addEventListener("click", close);
    document.addEventListener("click", onAnyClick);
  }

  function initRoot(root) {
    var soundSwitch = root.querySelector("[data-quizfx-sound]");
    var hapticsSwitch = root.querySelector("[data-quizfx-haptics]");
    syncUI(root);
    if (soundSwitch) {
      soundSwitch.addEventListener("click", function () {
        ensureContext(); // the switch click is itself the unlocking gesture
        QuizFX.setSound(!prefs.sound);
        syncUI(root);
        if (prefs.sound) fire("correct"); // immediate preview
      });
    }
    if (hapticsSwitch) {
      hapticsSwitch.addEventListener("click", function () {
        QuizFX.setHaptics(!prefs.haptics);
        syncUI(root);
        if (prefs.haptics) vibrate("correct");
      });
    }
    dismissHint(root);
  }

  document.querySelectorAll("[data-quizfx-root]").forEach(initRoot);
})();
