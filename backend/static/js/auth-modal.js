(function () {
  function getModal() {
    return document.getElementById("auth-modal");
  }

  function openModal() {
    var modal = getModal();
    if (!modal) return;
    modal.classList.add("is-open");
    modal.setAttribute("aria-hidden", "false");
    document.body.style.overflow = "hidden";
    var email = modal.querySelector("input[type=email]");
    if (email) email.focus();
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
