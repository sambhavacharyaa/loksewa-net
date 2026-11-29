(function () {
  function openLightbox(src) {
    var lightbox = document.querySelector(".lightbox");
    if (!lightbox) return;
    var img = lightbox.querySelector(".lightbox__img");
    img.src = src;
    lightbox.classList.add("is-open");
  }

  function closeLightbox() {
    var lightbox = document.querySelector(".lightbox");
    if (!lightbox) return;
    lightbox.classList.remove("is-open");
    lightbox.querySelector(".lightbox__img").src = "";
  }

  document.addEventListener("click", function (e) {
    var trigger = e.target.closest(".js-lightbox-trigger");
    if (trigger) {
      openLightbox(trigger.getAttribute("data-src"));
      return;
    }
    if (e.target.closest(".lightbox__close") || e.target.classList.contains("lightbox")) {
      closeLightbox();
    }
  });

  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") closeLightbox();
  });
})();
