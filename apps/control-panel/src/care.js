"use strict";
/* Backups and updates, on the Settings tab. Uses the helpers in ui.html. A restore and an update stop this panel for a while, so
   a cover takes over the page and asks the panel how it's going until it answers again. */
const Care = (() => {
  let d = null, busy = false, watching = false, seenEnd = "";
  const size = n => n >= 1e9 ? (n/1e9).toFixed(1) + " GB" : n >= 1e6 ? Math.round(n/1e6) + " MB" : Math.max(1, Math.round(n/1e3)) + " KB";
  const when = t => new Date(t*1000).toLocaleString([], {day:"numeric", month:"short", year:"numeric", hour:"numeric", minute:"2-digit"});
  const why = b => ({restore:"Made by itself before a restore", update:"Made by itself before an update"}[b.why] || (b.exercise ? "Exercise: " + b.exercise : b.platform || ""));
  const on = () => S.st?.config.care_command && S.st.care !== undefined;
  const covers = c => c.busy && ["restore","update"].includes(c.job);

  async function load(){
    busy = true;
    try{ d = await api("/api/care"); }catch(e){ d = {backups:[], version:"", problem:e.message}; }
    busy = false;
    if($("#careCard")) $("#careCard").innerHTML = inside();
  }
  // Settings asks for this whenever it draws itself
  function card(){
    if(!on()) return "";
    const end = JSON.stringify([S.st.care.started, S.st.care.ended]);
    if(!busy && (!d || end !== seenEnd)){ seenEnd = end; load(); }
    return `<div class="card" id="careCard">${inside()}</div>`;
  }
  function inside(){
    const no = S.st.care.busy ? "disabled" : "";
    return `<h2>Backups</h2>
      <p style="margin-top:0">A backup holds everything set up here: exercises, settings, teams, mailboxes, websites, slides and reports. Keep a copy somewhere other than this server.</p>
      <div class="row"><button class="btn primary" data-act="ca-backup" ${no}>Make a backup</button><button class="btn" data-act="ca-file" data-kind=".ripple-backup" ${no}>Restore from a file</button><button class="btn" data-act="ca-stick" ${no}>Use a USB stick</button></div>
      ${!d ? `<p class="small muted">Looking for backups…</p>` : d.problem ? `<p class="small" role="alert" style="color:var(--red)">${esc(d.problem)}</p>` : d.backups.length ? `<ul class="b-list" style="margin-top:10px">${d.backups.map(b => `<li style="flex-wrap:wrap">
          <div style="flex:1;min-width:210px"><b>${when(b.made)}</b><div class="small muted">${[esc(b.problem) || esc(why(b)), size(b.size)].filter(Boolean).join(" · ")}</div></div>
          <a class="btn sm" style="text-decoration:none" href="api/care/download?file=${encodeURIComponent(b.name)}">Download</a>
          <button class="btn sm" data-act="ca-stick" data-file="${esc(b.name)}" ${no}>Copy to USB</button>
          <button class="btn sm" data-act="ca-restore" data-file="${esc(b.name)}" ${b.problem ? "disabled" : no}>Restore</button>
          <button class="btn sm ghost" data-act="ca-delete" data-file="${esc(b.name)}" aria-label="Delete the backup from ${when(b.made)}" ${no}>Delete</button></li>`).join("")}</ul>` : `<p class="small muted">There are no backups on this server yet.</p>`}
      <p class="help">A backup has this server's passwords in it, so keep it private. Only restore backups that you or someone you trust made.</p>
      <h2 style="margin-top:22px">Updates</h2>
      <p style="margin-top:0">${d?.version ? `This server has RIPPLE <b>${esc(d.version)}</b>. ` : ""}An update keeps everything you've set up, and works with no internet. Download the update file on any computer, then choose it here.</p>
      <div class="row"><button class="btn" data-act="ca-file" data-kind=".ripple-update" ${no}>Choose an update file</button><button class="btn" data-act="ca-stick" ${no}>Use a USB stick</button></div>
      <p class="help">The new version's installer on a USB stick works too. Plug it in while the server is running and don't start from it. That way the server isn't wiped, and Ubuntu's security updates are installed as well.</p>`;
  }

  /* ---- the notice at the top, on every tab */
  function notice(){
    if(!on()) return "";
    const c = S.st.care;
    if(covers(c)) watch();
    if(c.busy) return covers(c) ? "" : `<div class="alert calm" role="status">${esc(c.title)}. You can carry on. ${esc(c.step)}</div>`;
    if(!c.state || c.seen || S.st.me.role !== "main") return "";
    const bad = c.state !== "done";
    return `<div class="alert row ${bad ? "" : "calm"}" role="status"><span style="flex:1;min-width:240px">${bad ? "<b>" + (c.state === "undone" ? "Nothing was lost, but it didn't work." : "That didn't work.") + "</b> " : ""}${esc(c.message)}</span>
      ${c.file && !bad ? `<a class="btn primary" style="text-decoration:none" href="api/care/download?file=${encodeURIComponent(c.file)}">Download it</a>` : ""}<button class="btn" data-act="ca-seen">OK</button></div>`;
  }

  /* ---- the cover, while the panel comes and goes */
  function cover(title, step, back){
    let el = $("#careCover");
    if(!el){ el = document.createElement("div"); el.id = "careCover"; document.body.append(el); }
    el.innerHTML = `<div class="card" role="status"><h1>${esc(title)}</h1><div class="ca-bar"><i></i></div><p><b>${esc(step)}</b></p>
      <p class="muted">${back || "This usually takes a few minutes, and longer on a Raspberry Pi. Leave the server on, and any USB stick in. This page carries on by itself."}</p></div>`;
  }
  async function watch(first){
    if(watching) return;
    watching = true;
    let title = first || S.st?.care.title || "Working", quiet = 0;
    cover(title, "Starting");
    for(;;){
      await new Promise(r => setTimeout(r, 2000));
      let s;
      try{ const r = await fetch("api/session", {cache:"no-store"}); if(!r.ok) throw 0; s = await r.json(); quiet = 0; }
      catch(e){ quiet++; cover(title, "The control panel is off while this happens. It comes back by itself.", quiet > 450 ? "This is taking much longer than it should. Turn the server off and on again. It then finishes, or goes back to how it was." : ""); continue; }
      if(s.care?.title){ title = s.care.title; cover(title, s.care.step || "Starting"); continue; }
      break;
    }
    watching = false;
    location.reload();   // a new version has a new page. The notice says how it went, after signing in
  }

  /* ---- choosing files */
  function pickFile(kind){
    const input = document.createElement("input");
    input.type = "file";   // no "accept": some browsers grey out endings they don't know
    input.onchange = () => input.files[0] && upload(input.files[0], kind);
    input.click();
  }
  function upload(file, kind){
    if(!file.name.endsWith(kind)) return toast(`Choose a file that ends in ${kind}. This one is ${file.name}`, true);
    const x = new XMLHttpRequest();
    openModal(`<h3>Sending the file to the server</h3><p>${esc(file.name)}, ${size(file.size)}</p><div class="progress"><i id="caUp"></i></div>
      <div class="row" style="margin-top:16px"><span class="spacer"></span><button class="btn" id="caStop">Cancel</button></div>`);
    $("#caStop").onclick = () => { x.abort(); closeModal(); };
    x.upload.onprogress = e => { if($("#caUp")) $("#caUp").style.width = 100*e.loaded/e.total + "%"; };
    const lost = () => { closeModal(); toast("The upload was cut off. Try again.", true); };
    x.onerror = lost;
    x.onload = () => {
      let r;
      try{ r = JSON.parse(x.responseText); }catch(e){ return lost(); }
      if(x.status === 401){ closeModal(); return showLogin(); }
      if(!r.ok || r.problem){ load(); return openModal(`<h3>This file can't be used</h3><p>${esc(r.error || r.problem)}</p><div class="row"><span class="spacer"></span><button class="btn primary" data-act="close">Close</button></div>`); }
      load();
      ask(r);
    };
    x.open("POST", "api/care/upload?name=" + encodeURIComponent(file.name));
    x.setRequestHeader("X-Ripple", "1");
    x.setRequestHeader("Content-Type", "application/octet-stream");
    x.send(file);
  }
  // Says what will happen, before it does
  function ask(f){
    const restore = f.kind === "backup", again = !restore && f.version === d?.version;
    openModal(restore ? `<h3>Restore this backup?</h3>
        <p>The server goes back to how it was on <b>${when(f.made)}</b>${f.exercise ? `, with the exercise <b>${esc(f.exercise)}</b>` : ""}. Everything set up or written since then is replaced.</p>
        <p>The logins go back too. Afterwards, sign in with the username and password this control panel had then.</p>
        <p class="small muted">A backup of how it is now is made first. If the restore doesn't work, the server goes back to it by itself. The network address stays the same.</p>`
      : `<h3>${again ? "Install this version again?" : `Update to RIPPLE ${esc(f.version)}?`}</h3>
        <p>${again ? `This server already has RIPPLE ${esc(f.version)}. Installing it again can fix a part that has stopped working.` : "Everything you've set up is kept."} Email, websites and slides stop for a few minutes, so don't do this while people are using them.</p>
        <p class="small muted">A backup is made first. If the update doesn't work, the server goes back to the version it has now by itself.</p>
        <p class="small muted">${f.checked ? "RIPPLE checks that the whole update is genuine before it changes anything." : "This server can't check who made this update, and an update can change anything on it. Only use files from RIPPLE's own downloads page."}</p>`);
    $(".modal").insertAdjacentHTML("beforeend", `<div class="row" style="margin-top:14px"><button class="btn ghost" data-act="close">Cancel</button><span class="spacer"></span>
      <button class="btn primary" data-act="ca-go" data-do="${restore ? "restore" : "update"}" data-file="${esc(f.file)}">${restore ? "Restore it" : again ? "Install it again" : "Update"}</button></div>`);
  }
  let sticks = [];
  async function look(file){
    openModal(`<h3>${file ? "Copy to a USB stick" : "Use a USB stick"}</h3><p>Looking at the USB sticks plugged into the server…</p>`);
    try{ sticks = (await api("/api/care", {do:"look"})).sticks; }catch(e){ closeModal(); return toast(e.message, true); }
    if(!$(".modal")) return;
    const row = s => {
      const name = `<b>${esc(s.name)}</b> <span class="small muted">${size(s.size)}</span>`;
      if(s.problem) return `<li><div>${name}<div class="small" style="color:var(--red)">${esc(s.problem)}</div></div></li>`;
      if(file) return `<li><div style="flex:1">${name}<div class="small muted">${s.writable ? size(s.free) + " free" : "This is an installer, so nothing can be saved on it."}</div></div>${s.writable ? `<button class="btn primary" data-act="ca-copy" data-device="${esc(s.device)}" data-file="${esc(file)}">Copy here</button>` : ""}</li>`;
      return `<li><div style="flex:1">${name}${s.items.length ? "" : `<div class="small muted">No backups or updates on it.</div>`}</div></li>` + s.items.map(i => `<li style="padding-left:18px"><div style="flex:1"><b>${i.kind === "backup" ? (i.made ? "Backup from " + when(i.made) : esc(i.name)) : "RIPPLE " + esc(i.version || i.name)}</b>
        <div class="small muted">${esc(i.problem || (i.kind === "backup" ? why(i) : i.name))}</div></div>${i.problem ? "" : `<button class="btn" data-act="ca-ask" data-file="${esc(i.file)}">${i.kind === "backup" ? "Restore" : i.version === d?.version ? "Install again" : "Update"}</button>`}</li>`).join("");
    };
    openModal(`<h3>${file ? "Copy to a USB stick" : "Use a USB stick"}</h3>
      ${sticks.length ? `<ul class="b-list">${sticks.map(row).join("")}</ul>` : `<p>No USB stick was found. Plug one into the server itself, not this computer, wait a few seconds and look again.</p>`}
      <div class="row" style="margin-top:14px"><button class="btn" data-act="ca-stick" data-file="${esc(file || "")}">Look again</button><span class="spacer"></span><button class="btn ghost" data-act="close">Close</button></div>`);
  }

  async function go(body, title){
    try{ await api("/api/care", body); }catch(e){ return toast(e.message, true); }
    closeModal();
    if(title){ S.settingsDirty = false; watch(title); } else await poll(true);
  }
  document.addEventListener("click", async e => {
    const el = e.target.closest("[data-act^='ca-']");
    if(!el) return;
    const file = el.dataset.file;
    switch(el.dataset.act){
      case "ca-backup": el.disabled = true; await go({do:"backup"}); if($("#careCard")) $("#careCard").innerHTML = inside(); break;
      case "ca-file": pickFile(el.dataset.kind); break;
      case "ca-stick": look(file); break;
      case "ca-restore": ask(Object.assign({file}, d.backups.find(b => b.name === file))); break;
      case "ca-ask": ask(sticks.flatMap(s => s.items || []).find(i => i.file === file)); break;
      case "ca-go": el.disabled = true; await go({do:el.dataset.do, file}, el.dataset.do === "restore" ? "Restoring a backup" : "Updating RIPPLE"); el.disabled = false; break;
      case "ca-copy": el.disabled = true; await go({do:"copy", file, device:el.dataset.device}); break;
      case "ca-seen": await act("/api/care", {do:"seen"}); break;
      case "ca-delete": {
        if(!confirm("Delete this backup from the server? It can't be brought back unless you've copied it somewhere else.")) break;
        try{ d = await api("/api/care", {do:"delete", file}); $("#careCard").innerHTML = inside(); toast("Backup deleted"); }catch(err){ toast(err.message, true); }
      }
    }
  });
  return {card, notice, watch};
})();
