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
})();
