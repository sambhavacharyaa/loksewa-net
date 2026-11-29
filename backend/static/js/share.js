(function () {
  function flashCopied(btn) {
    var label = btn.querySelector(".js-share-label");
    if (!label) return;
    var original = label.textContent;
    var copiedText = btn.getAttribute("data-copied-text") || original;
    label.textContent = copiedText;
    setTimeout(function () {
      label.textContent = original;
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
