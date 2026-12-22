import { Dropdown } from "bootstrap";

// Small RIPPLE behaviours shared by every page.

function markActiveNav() {
  const path = window.location.pathname.replace(/\/+$/, "") || "/";
  document.querySelectorAll(".r-nav [data-nav-match]").forEach(link => {
    const match = link.getAttribute("data-nav-match");
    if (match && (path === match || path.startsWith(match + "/"))) {
      link.classList.add("active");
      link.setAttribute("aria-current", "page");
    }
  });
}

function formatSpan(seconds) {
  const d = Math.floor(seconds / 86400);
  const h = Math.floor((seconds % 86400) / 3600);
  const m = Math.floor((seconds % 3600) / 60);
  const s = Math.floor(seconds % 60);
  if (d > 0) return `${d}d ${h}h`;
  if (h > 0) return `${h}h ${String(m).padStart(2, "0")}m`;
  return `${m}:${String(s).padStart(2, "0")}`;
}

// Event clock in the navbar: counts down to the start, then to the end.
function eventClock() {
  const el = document.querySelector("[data-ripple-clock]");
  if (!el) return;
  const start = Number(window.init.start) || null;
  const end = Number(window.init.end) || null;
  if (!start && !end) return;

  const label = el.querySelector(".r-clock-label");
  const value = el.querySelector(".r-clock-value");

  const tick = () => {
    const now = Date.now() / 1000;
    let state;
    if (start && now < start) {
      state = "pending";
      label.textContent = el.dataset.labelStarts;
      value.textContent = formatSpan(start - now);
    } else if (end && now < end) {
      state = end - now < 900 ? "closing" : "live";
      label.textContent = el.dataset.labelLeft;
      value.textContent = formatSpan(end - now);
    } else if (end) {
      state = "ended";
      label.textContent = el.dataset.labelEnded;
      value.textContent = "";
    } else {
      state = "live";
      label.textContent = el.dataset.labelLive;
      value.textContent = "";
    }
    el.dataset.state = state;
    el.hidden = false;
  };
  tick();
  setInterval(tick, 1000);
}

export default () => {
  document.querySelectorAll('[data-bs-toggle="dropdown"]').forEach(el => {
    Dropdown.getOrCreateInstance(el);
  });
  markActiveNav();
  eventClock();
};
