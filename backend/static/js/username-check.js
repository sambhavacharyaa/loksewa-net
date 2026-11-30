(function () {
  var USERNAME_RE = /^[a-z0-9_]{3,20}$/;

  function setStatus(statusEl, state) {
    statusEl.className = "input-status input-status--" + state;
    if (state === "loading") {
      statusEl.innerHTML = '<span class="input-status__spinner"></span>';
    } else if (state === "available") {
      statusEl.innerHTML = '<svg class="icon" viewBox="0 0 24 24"><use href="#icon-check"/></svg>';
    } else if (state === "taken") {
      statusEl.innerHTML = '<svg class="icon" viewBox="0 0 24 24"><use href="#icon-close"/></svg>';
    } else {
      statusEl.innerHTML = "";
    }
  }

  function wire(input) {
    var statusEl = input.parentElement.querySelector("[data-username-status]");
    var checkUrl = input.dataset.checkUrl;
    if (!statusEl || !checkUrl) return;

    var timer = null;
    var requestId = 0;

    input.addEventListener("input", function () {
      var value = input.value.trim().toLowerCase();
      clearTimeout(timer);
      requestId += 1;
      var thisRequest = requestId;

      if (!value) {
        setStatus(statusEl, "idle");
        return;
      }
      if (!USERNAME_RE.test(value)) {
        setStatus(statusEl, "taken");
        return;
      }

      setStatus(statusEl, "loading");
      timer = setTimeout(function () {
        fetch(checkUrl + "?username=" + encodeURIComponent(value), {
          headers: { "X-Requested-With": "XMLHttpRequest" },
        })
          .then(function (res) {
            return res.json();
          })
          .then(function (data) {
            if (thisRequest !== requestId) return; // a newer keystroke already superseded this
            setStatus(statusEl, data.available ? "available" : "taken");
          })
          .catch(function () {
            if (thisRequest !== requestId) return;
            setStatus(statusEl, "idle");
          });
      }, 350);
    });
  }

  document.querySelectorAll("input[name=username]").forEach(wire);
})();
