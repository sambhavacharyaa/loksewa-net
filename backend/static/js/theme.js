(function () {
  function applyTheme(theme) {
    var root = document.documentElement;
    if (theme === "dark" || theme === "light") {
      root.setAttribute("data-theme", theme);
    } else {
      root.removeAttribute("data-theme");
    }
    try {
      localStorage.setItem("loksewa_theme", theme);
    } catch (e) {
      // private browsing / blocked storage
    }
  }

  function currentIsDark() {
    // Light is the app's default appearance regardless of OS preference
    // (main.css has no `prefers-color-scheme` auto-switch) — only an
    // explicit `data-theme="dark"` counts as dark.
    return document.documentElement.getAttribute("data-theme") === "dark";
  }

  document.addEventListener("DOMContentLoaded", function () {
    var btn = document.querySelector("[data-theme-toggle]");
    if (!btn) return;
    btn.addEventListener("click", function () {
      applyTheme(currentIsDark() ? "light" : "dark");
    });
  });
})();
