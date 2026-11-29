(function () {
  function closeAll(except) {
    document.querySelectorAll(".dropdown-menu.is-open").forEach(function (el) {
      if (el !== except) el.classList.remove("is-open");
    });
  }

  document.addEventListener("click", function (e) {
    var trigger = e.target.closest(".dropdown-trigger");
    if (trigger) {
      var menu = trigger.nextElementSibling;
      var isOpen = menu.classList.contains("is-open");
      closeAll();
      if (!isOpen) menu.classList.add("is-open");
      e.stopPropagation();
      return;
    }
    if (!e.target.closest(".dropdown-menu")) {
      closeAll();
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeAll();
  });
})();
