const test = require("node:test");
const assert = require("node:assert/strict");
const {
  defaultPrefs,
  readPrefs,
  writePref,
  resetStreak,
  pickStreakEffect,
  pickCompleteEffect,
  supportsVibration,
  shouldVibrate,
  shouldPlaySound,
} = require("./quiz-fx.js");

function fakeStorage(initial) {
  var data = Object.assign({}, initial);
  return {
    getItem: (k) => (k in data ? data[k] : null),
    setItem: (k, v) => {
      data[k] = v;
    },
    _data: data,
  };
}

function throwingStorage() {
  return {
    getItem: () => {
      throw new Error("blocked");
    },
    setItem: () => {
      throw new Error("blocked");
    },
  };
}

test("defaultPrefs: sound off, haptics on", () => {
  assert.deepEqual(defaultPrefs(), { sound: false, haptics: true });
});

test("readPrefs: null storage returns defaults", () => {
  assert.deepEqual(readPrefs(null), { sound: false, haptics: true });
});

test("readPrefs: blocked storage (throws) returns defaults", () => {
  assert.deepEqual(readPrefs(throwingStorage()), { sound: false, haptics: true });
});

test("readPrefs: reads stored 1/0 values", () => {
  var storage = fakeStorage({ quizfx_sound: "1", quizfx_haptics: "0" });
  assert.deepEqual(readPrefs(storage), { sound: true, haptics: false });
});

test("readPrefs: missing keys fall back to defaults individually", () => {
  var storage = fakeStorage({ quizfx_sound: "1" });
  assert.deepEqual(readPrefs(storage), { sound: true, haptics: true });
});

test("writePref: blocked storage does not throw", () => {
  assert.doesNotThrow(() => writePref(throwingStorage(), "quizfx_sound", true));
});

test("writePref: null storage does not throw", () => {
  assert.doesNotThrow(() => writePref(null, "quizfx_sound", true));
});

test("writePref: writes '1'/'0' strings", () => {
  var storage = fakeStorage();
  writePref(storage, "quizfx_sound", true);
  writePref(storage, "quizfx_haptics", false);
  assert.equal(storage._data.quizfx_sound, "1");
  assert.equal(storage._data.quizfx_haptics, "0");
});

test("resetStreak: zero count, empty fired list", () => {
  assert.deepEqual(resetStreak(), { count: 0, fired: [] });
});

test("pickStreakEffect: fires at 3, 5 and 10, not at other counts", () => {
  assert.equal(pickStreakEffect(1, []).name, null);
  assert.equal(pickStreakEffect(2, []).name, null);
  assert.equal(pickStreakEffect(3, []).name, "streak3");
  assert.equal(pickStreakEffect(4, []).name, null);
  assert.equal(pickStreakEffect(5, []).name, "streak5");
  assert.equal(pickStreakEffect(10, []).name, "streak10");
  assert.equal(pickStreakEffect(11, []).name, null);
});

test("pickStreakEffect: each threshold fires only once per streak", () => {
  var first = pickStreakEffect(3, []);
  assert.equal(first.name, "streak3");
  var second = pickStreakEffect(3, first.firedThresholds);
  assert.equal(second.name, null);
  assert.deepEqual(second.firedThresholds, [3]);
});

test("pickStreakEffect: thresholds are independent of each other", () => {
  var afterThree = pickStreakEffect(3, []).firedThresholds;
  var atFive = pickStreakEffect(5, afterThree);
  assert.equal(atFive.name, "streak5");
  assert.deepEqual(atFive.firedThresholds.sort(), [3, 5]);
});

test("pickStreakEffect: a fresh resetStreak() clears fired thresholds (simulating a wrong answer)", () => {
  var fired = pickStreakEffect(3, []).firedThresholds;
  assert.equal(pickStreakEffect(3, fired).name, null);
  var afterWrong = resetStreak();
  assert.equal(pickStreakEffect(3, afterWrong.fired).name, "streak3");
});

test("pickCompleteEffect: passed vs failed selection", () => {
  assert.equal(pickCompleteEffect(true), "completePassed");
  assert.equal(pickCompleteEffect(false), "completeFailed");
  assert.equal(pickCompleteEffect(undefined), "completeFailed");
});

test("supportsVibration: feature detection", () => {
  assert.equal(supportsVibration({ vibrate: () => {} }), true);
  assert.equal(supportsVibration({}), false);
  assert.equal(supportsVibration(null), false);
  assert.equal(supportsVibration({ vibrate: "not-a-function" }), false);
});

test("shouldVibrate: requires haptics on, supported, and not reduced-motion", () => {
  assert.equal(shouldVibrate(true, false, true), true);
  assert.equal(shouldVibrate(false, false, true), false);
  assert.equal(shouldVibrate(true, true, true), false);
  assert.equal(shouldVibrate(true, false, false), false);
});

test("shouldPlaySound: requires sound on and audio supported", () => {
  assert.equal(shouldPlaySound(true, true), true);
  assert.equal(shouldPlaySound(false, true), false);
  assert.equal(shouldPlaySound(true, false), false);
});
