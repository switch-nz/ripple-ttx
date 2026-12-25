"use strict";
/* Logins for co-facilitators and observers, on the Settings tab. What each may do is in people.py. Uses the helpers in ui.html. */
const People = (() => {
  const ROLES = {co: ["Co-facilitator", "Runs the exercise with you. Can't change this server's settings, logins, backups or updates."],
    observer: ["Observer", "Watches the exercise and writes notes for the report. Can't send or change anything else."]};
  let made = null;   // the login that was just made. Its password can't be shown again

  function card(){
    const list = S.st.people || [];
    return `<div class="card"><h2>Other people's logins</h2>
      <p class="small muted" style="margin-top:0">Optional. Give each person who helps their own login, so you don't have to share yours.</p>
      ${list.length ? `<ul class="b-list" style="margin-bottom:12px">${list.map(x => `<li style="flex-wrap:wrap"><div style="flex:1;min-width:120px"><b>${esc(x.name)}</b><div class="small muted">Username <code>${esc(x.username)}</code></div></div>
        <select data-pe-role="${esc(x.id)}" aria-label="What ${esc(x.name)} can do" style="width:auto">${Object.entries(ROLES).map(([k,[l]]) => `<option value="${k}" ${k === x.role ? "selected" : ""}>${l}</option>`).join("")}</select>
        <button class="btn sm" data-act="pe-password" data-id="${esc(x.id)}">New password</button><button class="btn sm ghost" data-act="pe-delete" data-id="${esc(x.id)}" aria-label="Remove ${esc(x.name)}'s login">Remove</button></li>`).join("")}</ul>` : ""}
      <button class="btn" data-act="pe-add">Add someone</button>
      ${S.st.default_login ? `<p class="help">Your own login is still the starting one, which anyone can look up. Change it too, or these limits don't protect much.</p>` : ""}</div>`;
  }
  function addModal(){
    openModal(`<h3>Add someone</h3>
      <label class="f"><span>Their name</span><input type="text" id="peName" maxlength="40" autocomplete="off"></label>
      <div class="pe-pick" role="radiogroup" aria-label="What they can do">${Object.entries(ROLES).map(([k,[l,about]]) => `<label><input type="radio" name="peRole" value="${k}" ${k === "co" ? "checked" : ""}><div><b>${l}</b><div class="small muted">${about}</div></div></label>`).join("")}</div>
      <div class="row"><button class="btn ghost" data-act="close">Cancel</button><span class="spacer"></span><button class="btn primary" data-act="pe-make">Make their login</button></div>`);
    $("#peName").focus();
  }
  const address = () => `http://${S.st.config.nginx_panel_vhost || "ripple.rpl"}/control/`;
  const slip = x => `<p>${ROLES[x.role][0]} login for <b>${esc(x.name)}</b></p><table class="logins"><tr><td>Address</td><td>${esc(address())}</td></tr><tr><td>Username</td><td>${esc(x.username)}</td></tr><tr><td>Password</td><td>${esc(x.password)}</td></tr></table>`;
  function show(login){
    made = login;
    openModal(`<h3>Give these to ${esc(made.name)}</h3>${slip(made)}
      <p class="help">The password is only shown now. If it's lost, choose New password.</p>
      <div class="row"><button class="btn" data-act="pe-print">Print</button><span class="spacer"></span><button class="btn primary" data-act="close">Done</button></div>`);
  }
  async function change(body){
    const r = await act("/api/people", body, "Saved");
    if(r?.login) show(r.login);
    return r;
  }

  document.addEventListener("click", async e => {
    const el = e.target.closest('[data-act^="pe-"]');
    if(!el) return;
    const x = S.st.people?.find(p => p.id === el.dataset.id);
    switch(el.dataset.act){
      case "pe-add": addModal(); break;
      case "pe-make": el.disabled = true; if(!await change({do:"add", name: $("#peName").value, role: document.querySelector("[name=peRole]:checked").value})) el.disabled = false; break;
      case "pe-password": if(confirm(`Make a new password for ${x.name}? The old one stops working, and they're signed out.`)) change({do:"password", id: x.id}); break;
      case "pe-delete": if(confirm(`Remove ${x.name}'s login? They're signed out straight away. Their notes stay in the reports.`)) change({do:"delete", id: x.id}); break;
      case "pe-print": $("#print").innerHTML = slip(made); window.print(); break;
    }
  });
  document.addEventListener("change", e => {
    const id = e.target.dataset.peRole;
    if(!id) return;
    const role = e.target.value;
    e.target.blur();   // the panel doesn't redraw under a field that's in use
    change({do:"role", id, role});
  });
  document.addEventListener("keydown", e => { if(e.key === "Enter" && e.target.id === "peName") document.querySelector('[data-act="pe-make"]').click(); });
  return {card, roleName: role => ROLES[role]?.[0] || ""};
})();
