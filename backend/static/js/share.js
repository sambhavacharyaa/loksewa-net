(function () {
  function flashCopied(btn) {
    var use = btn.querySelector("use");
    if (!use) return;
    var originalHref = use.getAttribute("href");
    var originalLabel = btn.getAttribute("aria-label");
    var copiedText = btn.getAttribute("data-copied-text");

    use.setAttribute("href", "#icon-check");
    btn.classList.add("is-copied");
    if (copiedText) btn.setAttribute("aria-label", copiedText);

    setTimeout(function () {
      use.setAttribute("href", originalHref);
      btn.classList.remove("is-copied");
      if (originalLabel) btn.setAttribute("aria-label", originalLabel);
    }, 1500);
  }

  document.addEventListener("click", function (e) {
    var btn = e.target.closest(".js-share");
    if (!btn) return;
    var url = btn.getAttribute("data-url");
    if (!url) return;

    if (navigator.share) {
      navigator.share({ url: url }).catch(function () {
        // user cancelled the native share sheet — nothing to do
      });
      return;
    }

    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(url).then(function () {
        flashCopied(btn);
      });
    }
  });
})();
