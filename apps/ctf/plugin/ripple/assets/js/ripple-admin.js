// RIPPLE admin shell: highlight the current page in the sidebar and run the event clock.
(function () {
  "use strict";

  function markActive() {
    var here = window.location.pathname.replace(/\/+$/, "");
    var query = window.location.search;
    var best = null;
    var bestLen = -1;
    document.querySelectorAll(".ra-nav__link[data-ra-match]").forEach(function (link) {
      var url = new URL(link.getAttribute("data-ra-match"), window.location.origin);
      var path = url.pathname.replace(/\/+$/, "");
      var exact = link.hasAttribute("data-ra-exact");
      var hit;
      if (url.search) {
        hit = here === path && query.indexOf(url.search.slice(1)) !== -1;
      } else if (exact) {
        hit = here === path && !/submission_type=/.test(query);
      } else {
        hit = here === path || here.indexOf(path + "/") === 0;
      }
      // Challenge editing lives under /admin/challenges/<id>; users under /admin/users/<id>
      if (hit && path.length + (url.search ? 1000 : 0) > bestLen) {
        best = link;
        bestLen = path.length + (url.search ? 1000 : 0);
      }
    });
    // "New page" and page editing live at /admin/pages/...
    if (best) {
      best.classList.add("is-active");
      best.setAttribute("aria-current", "page");
    }
  }

  function span(seconds) {
    var d = Math.floor(seconds / 86400);
    var h = Math.floor((seconds % 86400) / 3600);
    var m = Math.floor((seconds % 3600) / 60);
    var s = Math.floor(seconds % 60);
    if (d > 0) return d + "d " + h + "h";
    if (h > 0) return h + "h " + String(m).padStart(2, "0") + "m";
    return m + ":" + String(s).padStart(2, "0");
  }

  function clock() {
    var el = document.querySelector("[data-ra-clock]");
    if (!el || !window.init) return;
    var start = Number(window.init.start) || null;
    var end = Number(window.init.end) || null;
    if (!start && !end) return;
    var label = el.querySelector(".ra-top__clock-label");
    var value = el.querySelector(".ra-top__clock-value");
    function tick() {
      var now = Date.now() / 1000;
      var state;
      if (start && now < start) {
        state = "pending"; label.textContent = "Starts in"; value.textContent = span(start - now);
      } else if (end && now < end) {
        state = end - now < 900 ? "closing" : "live"; label.textContent = "Ends in"; value.textContent = span(end - now);
      } else if (end) {
        state = "ended"; label.textContent = "Event ended"; value.textContent = "";
      } else {
        state = "live"; label.textContent = "Live"; value.textContent = "";
      }
      el.setAttribute("data-state", state);
      el.hidden = false;
    }
    tick();
    setInterval(tick, 1000);
  }

  // Close the mobile drawer after choosing a page
  function drawer() {
    var toggle = document.getElementById("ra-nav-toggle");
    if (!toggle) return;
    document.querySelectorAll(".ra-nav__link").forEach(function (a) {
      a.addEventListener("click", function () { toggle.checked = false; });
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") toggle.checked = false;
    });
  }

  function ready(fn) {
    if (document.readyState !== "loading") fn();
    else document.addEventListener("DOMContentLoaded", fn);
  }
  ready(function () { markActive(); clock(); drawer(); });
})();
