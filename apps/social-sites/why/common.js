/* Shared, dependency-free client for all three training platforms.
   No external libraries, no CDN — everything runs offline. */
(function () {
  "use strict";

  const API_ROOT = "api";  // build step rewrites to "api" for subfolder hosting

  async function req(method, path, body) {
    const opts = { method, headers: {}, credentials: "same-origin" };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    const res = await fetch(API_ROOT + path, opts);
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) {
      const msg = (data && data.error) || ("request failed (" + res.status + ")");
      throw new Error(msg);
    }
    return data;
  }

  async function upload(file) {
    const fd = new FormData();
    fd.append("file", file);
    const res = await fetch(API_ROOT + "/upload", {
      method: "POST", body: fd, credentials: "same-origin",
    });
    let data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) {
      throw new Error((data && data.error) || ("upload failed (" + res.status + ")"));
    }
    return data; // { url: "uploads/xxxx.jpg" }
  }

  // Read live each call: common.js loads before the page sets window.PLATFORM.
  const plat = () => window.PLATFORM;

  window.API = {
    config:   ()            => req("GET", "/config?platform=" + plat()),
    register: (d)           => req("POST", "/register", Object.assign({ platform: plat() }, d)),
    login:    (u, p)        => req("POST", "/login", { platform: plat(), username: u, password: p }),
    logout:   ()            => req("POST", "/logout"),
    feed:     (scope)       => req("GET", "/feed?scope=" + (scope || "all")),
    post:     (content, image) => req("POST", "/post", { content, image }),
    like:     (id)          => req("POST", "/post/" + id + "/like"),
    reply:    (id, content, image) => req("POST", "/post/" + id + "/reply", { content, image }),
    getPost:  (id)          => req("GET", "/post/" + id),
    user:     (name)        => req("GET", "/user/" + encodeURIComponent(name)),
    follow:   (name)        => req("POST", "/user/" + encodeURIComponent(name) + "/follow"),
    search:   (q)           => req("GET", "/search?q=" + encodeURIComponent(q)),
    suggestions: ()         => req("GET", "/suggestions"),
    updateMe: (d)           => req("POST", "/me", d),
    setRegistration: (open) => req("POST", "/admin/registration", { open }),
    upload,
  };

  // ---- helpers ----
  window.H = {
    esc(s) {
      return String(s == null ? "" : s).replace(/[&<>"']/g, c => ({
        "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;",
      })[c]);
    },
    initials(name) {
      const parts = String(name || "?").trim().split(/\s+/);
      return ((parts[0]?.[0] || "?") + (parts[1]?.[0] || "")).toUpperCase();
    },
    timeAgo(ts) {
      const s = Math.max(1, Math.floor(Date.now() / 1000 - ts));
      if (s < 60) return s + "s";
      const m = Math.floor(s / 60); if (m < 60) return m + "m";
      const h = Math.floor(m / 60); if (h < 24) return h + "h";
      const d = Math.floor(h / 24); if (d < 7) return d + "d";
      const w = Math.floor(d / 7); if (w < 5) return w + "w";
      return new Date(ts * 1000).toLocaleDateString();
    },
    // linkify hashtags and @mentions without any external library
    rich(text) {
      let t = H.esc(text);
      t = t.replace(/(^|\s)#([A-Za-z0-9_]+)/g, '$1<span class="tag">#$2</span>');
      t = t.replace(/(^|\s)@([A-Za-z0-9_.]+)/g, '$1<span class="tag">@$2</span>');
      return t.replace(/\n/g, "<br>");
    },
    // Blue verification tick for official accounts (used by the exercise seed).
    tick(verified) {
      return verified ? '<span class="vtick" title="Verified official account">\u2713</span>' : "";
    },
    // <img> markup for a post's optional image (relative path, e.g. uploads/x.jpg)
    imgHTML(image) {
      if (!image) return "";
      return '<div class="post-media"><img src="' + H.esc(image) +
             '" alt="attachment" loading="lazy"></div>';
    },
    /* Inject a photo picker (button + hidden input + preview) into `mount`.
       Returns { file(): File|null, clear() }. onChange fires when the selection
       changes so callers can re-evaluate their submit button. */
    mediaPicker(mount, onChange) {
      const wrap = document.createElement("div");
      wrap.className = "media-picker";
      wrap.innerHTML =
        '<label class="media-btn" title="Add photo">' +
          '<span>\uD83D\uDCF7 Photo</span>' +
          '<input type="file" accept="image/jpeg,image/png,image/gif,image/webp" hidden>' +
        '</label>' +
        '<div class="media-preview" hidden><img alt="preview">' +
          '<button type="button" class="media-x" title="Remove">\u2715</button></div>';
      mount.appendChild(wrap);
      const input = wrap.querySelector("input");
      const prev = wrap.querySelector(".media-preview");
      const img = wrap.querySelector(".media-preview img");
      let file = null;
      function set(f) {
        file = f;
        if (file) { img.src = URL.createObjectURL(file); prev.hidden = false; }
        else { prev.hidden = true; input.value = ""; }
        if (onChange) onChange(file);
      }
      input.addEventListener("change", () =>
        set(input.files && input.files[0] ? input.files[0] : null));
      wrap.querySelector(".media-x").addEventListener("click", () => set(null));
      return { file: () => file, clear: () => set(null) };
    },
    /* Opens a native file chooser and calls cb(File) once a file is picked. */
    chooseImage(cb) {
      const inp = document.createElement("input");
      inp.type = "file";
      inp.accept = "image/jpeg,image/png,image/gif,image/webp";
      inp.style.display = "none";
      document.body.appendChild(inp);
      inp.addEventListener("change", () => {
        const f = inp.files && inp.files[0] ? inp.files[0] : null;
        document.body.removeChild(inp);
        if (f && cb) cb(f);
      });
      inp.click();
    },
  };

  // Shared styling for the media UI so all three platforms look consistent.
  var css =
    ".post-media{margin-top:10px}" +
    ".post-media img{max-width:100%;max-height:520px;border-radius:14px;" +
      "border:1px solid rgba(128,128,128,.25);display:block}" +
    ".media-picker{display:inline-flex;align-items:center;gap:10px;flex-wrap:wrap}" +
    ".media-btn{cursor:pointer;font-size:14px;color:#1d9bf0;display:inline-flex;" +
      "align-items:center;gap:4px;user-select:none}" +
    ".media-btn:hover{text-decoration:underline}" +
    ".media-preview{position:relative;display:inline-block}" +
    ".media-preview[hidden]{display:none}" +
    ".media-preview img{max-height:160px;max-width:100%;border-radius:12px;display:block}" +
    ".media-x{position:absolute;top:6px;right:6px;border:none;background:rgba(0,0,0,.6);" +
      "color:#fff;width:26px;height:26px;border-radius:50%;cursor:pointer;font-size:13px;line-height:1}" +
    ".vtick{display:inline-flex;align-items:center;justify-content:center;width:15px;height:15px;"+
      "border-radius:50%;background:#1d9bf0;color:#fff;font-size:10px;font-weight:700;margin-left:4px;"+
      "vertical-align:middle;line-height:1}" +
    ".avatar-wrap{position:relative;display:inline-block}" +
    ".avatar img{display:block}" +
    ".avatar-cam{position:absolute;right:-2px;bottom:-2px;background:#fff;border-radius:50%;" +
      "width:26px;height:26px;display:flex;align-items:center;justify-content:center;font-size:14px;" +
      "box-shadow:0 0 0 1px rgba(0,0,0,.2);cursor:pointer}";
  var style = document.createElement("style");
  style.textContent = css;
  (document.head || document.documentElement).appendChild(style);
})();
