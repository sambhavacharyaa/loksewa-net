(function () {
  // Vote (like) and favorite forms used to be plain POSTs — clicking "like"
  // reloaded the whole page just to flip one button. The views already
  // supported returning JSON for an XHR request (`X-Requested-With`); this
  // was the missing other half, intercepting the submit and applying the
  // response in place instead of letting the browser navigate.

  function submitAjax(form) {
    return fetch(form.action, {
      method: "POST",
      headers: { "X-Requested-With": "XMLHttpRequest" },
      body: new FormData(form),
    }).then(function (res) {
      return res.json();
    });
  }

  function handleVote(form) {
    var button = form.querySelector("button[type=submit]");
    var label = button.querySelector("span") || button;
    submitAjax(form).then(function (data) {
      button.classList.toggle("is-liked", !!data.liked);
      label.textContent = button.dataset.label + " · " + data.score;
    });
  }

  function handleFavorite(form) {
    var button = form.querySelector("button[type=submit]");
    submitAjax(form).then(function (data) {
      button.classList.toggle("is-active", !!data.favorited);
      var newLabel = data.favorited ? button.dataset.labelRemove : button.dataset.labelAdd;
      if (newLabel) {
        button.setAttribute("aria-label", newLabel);
        var span = button.querySelector("span");
        if (span) span.textContent = newLabel;
      }
      // Close the "..." dropdown this button might live inside, same as a
      // real navigation would have (dropdown.js only closes on an outside
      // click, which an in-place update never triggers).
      var menu = form.closest(".dropdown-menu.is-open");
      if (menu) menu.classList.remove("is-open");
    });
  }

  document.addEventListener("submit", function (e) {
    var form = e.target;
    if (!(form instanceof HTMLFormElement)) return;
    if (form.classList.contains("post-action-form")) {
      e.preventDefault();
      handleVote(form);
    } else if (form.classList.contains("js-ajax-favorite")) {
      e.preventDefault();
      handleFavorite(form);
    }
  });
})();
