(function () {
  function getModal() {
    return document.getElementById("auth-modal");
  }

  function showView(modal, name) {
    modal.querySelectorAll(".auth-modal__view").forEach(function (view) {
      view.hidden = view.dataset.authView !== name;
    });
    var forgotForm = modal.querySelector(".auth-modal__forgot-form");
    if (forgotForm) forgotForm.hidden = true;
    var email = modal.querySelector('[data-auth-view="' + name + '"] input[type=email]');
    if (email) email.focus();
  }

  function openModal() {
    var modal = getModal();
    if (!modal) return;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    showView(modal, "default");
  }

  function closeModal() {
    var modal = getModal();
    if (!modal) return;
    modal.classList.remove("is-open");
    modal.setAttribute("aria-hidden", "true");
    document.body.style.overflow = "";
  }

  document.addEventListener("click", function (e) {
    if (e.target.closest(".js-auth-modal-close")) {
      closeModal();
      return;
    }
    var modal = getModal();
    if (modal && e.target.closest(".js-auth-show-password")) {
      showView(modal, "password");
      return;
    }
    if (modal && e.target.closest(".js-auth-show-default")) {
      showView(modal, "default");
      return;
    }
    if (modal && e.target.closest(".js-auth-show-forgot")) {
      var forgotForm = modal.querySelector(".auth-modal__forgot-form");
      if (forgotForm) {
        forgotForm.hidden = !forgotForm.hidden;
        if (!forgotForm.hidden) {
          var email = forgotForm.querySelector("input[type=email]");
          if (email) email.focus();
        }
      }
      return;
    }
    var link = e.target.closest('a[href$="/accounts/sign-in/"]');
    if (link && getModal()) {
      e.preventDefault();
      openModal();
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeModal();
  });

  // The old standalone /accounts/sign-in/ page no longer renders anything —
  // it redirects here with ?signin=1 for the no-JS-click cases (a direct
  // link, @login_required's server-side redirect, a bookmarked URL). This
  // is what makes the overlay still appear in those cases instead of just
  // landing on a bare page with nothing happening.
  var params = new URLSearchParams(window.location.search);
  if (params.get("signin") && getModal()) {
    openModal();
    params.delete("signin");
    var next = params.get("next");
    params.delete("next"); // not honored by the login flow yet — don't leave it stuck in the URL
    var qs = params.toString();
    window.history.replaceState(null, "", window.location.pathname + (qs ? "?" + qs : ""));
  }
})();
