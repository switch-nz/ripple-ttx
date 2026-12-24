"use strict";
/* The Team sheets tab: print them, and let teams open theirs on their own screens. Uses the helpers in ui.html. */
const Sheets = (() => {
  let d = null, seen = "", note = null;   // note: what's typed and not saved yet

  async function show(){
    // The panel redraws whenever something changes. Fetch again only then, and keep what's being typed.
    if(d) draw();
    if(seen === S.sig) return;
    seen = S.sig;
    try{ d = await api("/api/sheets"); }catch(e){ seen = ""; return toast(e.message, true); }
    if(S.tab === "sheets" && document.activeElement?.id !== "tsNote") draw();
  }

  const nameOf = t => t.name ? (/team$/i.test(t.name) ? t.name : t.name + " team") : "Everyone";

  function draw(){
    const many = d.teams.length > 1, empty = !d.teams.some(t => t.people);
    $("#view").innerHTML = `<div class="grid">
      <div class="card">
        <div class="row"><div style="flex:1;min-width:240px"><b style="font-size:17px">Team sheets</b>
          <div class="small muted">A page for each team with its people, their logins and the addresses they need${d.organisation ? `, styled for ${esc(d.organisation)}` : ""}.
          ${d.organisation ? "" : "Choose an exercise and the sheets take on the look of its organisation."}</div></div>
          <a class="btn primary" style="text-decoration:none" href="api/sheets/print" target="_blank">${many ? "View and print all" : "View and print"}</a></div>
        ${empty ? `<div class="alert" style="margin-top:14px">Nobody is on the sheets yet. Add people on the Participants tab first.</div>` : ""}
        <label class="f" style="margin:18px 0 0"><span>Note to put on every sheet, such as the room or the start time. The Wi-Fi details are added from Settings</span>
          <textarea id="tsNote" class="b-prose" maxlength="600" style="font-family:var(--sans);font-size:15px">${esc(note ?? d.note)}</textarea></label>
        <div class="row" style="margin-top:8px"><button class="btn" data-act="ts-note" ${note === null ? "disabled" : ""}>Save note</button></div>
      </div>
      <div class="card">
        <div class="row"><div style="flex:1;min-width:240px"><b style="font-size:17px">Online sheets</b>
          <div class="small muted">${d.address ? `Each team opens its sheet at <b>${esc(d.address)}</b> with its own code. One team's code never opens another team's sheet.`
            : `This panel has no address for online sheets. It can be added in Settings, under Team sheets.`}</div></div>
          ${d.address ? `<label class="switch"><span>${d.online ? "On" : "Off"}</span><input type="checkbox" id="tsOnline" aria-label="Online team sheets" ${d.online ? "checked" : ""}><i></i></label>` : ""}</div>
        ${d.address ? `<div class="tablewrap" style="margin-top:14px"><table style="min-width:0">
          <thead><tr><th>Team</th><th>People</th><th>Code</th><th></th></tr></thead>
          <tbody>${d.teams.map(t => `<tr><td><b>${esc(nameOf(t))}</b></td><td>${t.people}</td><td style="font:700 18px var(--mono);white-space:nowrap">${esc(t.code)}</td>
            <td style="text-align:right">${many ? `<a class="btn sm" style="text-decoration:none" href="api/sheets/print?team=${encodeURIComponent(t.id)}" target="_blank">View and print</a>` : ""}</td></tr>`).join("")}</tbody></table></div>
          <div class="row" style="margin-top:12px"><span class="small muted" style="flex:1;min-width:240px">The same code opens the team's own log at <b>${esc(d.address)}/log</b>, even when the online sheets are off. It's on the printed sheet too. Make new codes when a different group takes over.</span>
          <button class="btn" data-act="ts-codes">Make new codes</button></div>` : ""}
      </div>
    </div>`;
  }

  async function change(body, done){
    try{ d = await api("/api/sheets", body); if("note" in body) note = null; toast(done); }catch(e){ toast(e.message, true); }
    if(S.tab === "sheets") draw();
  }

  document.addEventListener("input", e => {
    if(e.target.id !== "tsNote") return;
    note = e.target.value === d.note ? null : e.target.value;
    document.querySelector('[data-act="ts-note"]').disabled = note === null;
  });
  document.addEventListener("change", e => {
    if(e.target.id === "tsOnline") change({online: e.target.checked}, e.target.checked ? "Teams can open their sheets" : "Online sheets are closed");
  });
  document.addEventListener("click", e => {
    const act = e.target.closest("[data-act]")?.dataset.act;
    if(act === "ts-note")change({note: note}, "Note saved");
    if(act === "ts-codes" && confirm("Make new codes? The codes on sheets you've already printed will stop working.")) change({new_codes: true}, "New codes made");
  });
  return {show, unsaved: () => note !== null};
})();
