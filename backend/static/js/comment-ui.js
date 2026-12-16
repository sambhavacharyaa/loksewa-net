(function () {
  // Reply and inline-edit forms for comments — both start collapsed
  // (`.is-collapsed`, plain display:none) and are revealed by toggling
  // that class on click, same idea as dropdown.js but simple enough not
  // to need its own close-on-outside-click handling.

  document.addEventListener("click", function (e) {
    var replyToggle = e.target.closest(".js-toggle-collapse");
    if (replyToggle) {
      var target = document.getElementById(replyToggle.dataset.target);
      if (!target) return;
      target.classList.toggle("is-collapsed");
      if (!target.classList.contains("is-collapsed")) {
        var input = target.querySelector("input[name=body], textarea[name=body]");
        if (input) input.focus();
      }
      return;
    }

    var editToggle = e.target.closest(".js-comment-edit-toggle");
    if (editToggle) {
      var card = editToggle.closest(".post-card");
      if (!card) return;
      var text = card.querySelector(".js-comment-text");
      var form = card.querySelector(".js-comment-edit-form");
      if (text) text.classList.toggle("is-collapsed");
      if (form) {
        form.classList.toggle("is-collapsed");
        if (!form.classList.contains("is-collapsed")) {
          var textarea = form.querySelector("textarea");
          if (textarea) textarea.focus();
        }
      }
    }
  });
})();
