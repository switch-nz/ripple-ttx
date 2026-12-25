"use strict";
/* The Report tab: notes, results, actions and participants' feedback for each run, and the page to print. Uses the helpers in ui.html. */
const Report = (() => {
  const last = {};   // the quick note this device last made about each team
  let d = null, seen = "", chosen = "", logOf = "*";   // chosen: the report being looked at, blank for the latest. logOf: the team whose log is shown, * for all

  async function load(){
    d = await api("/api/report?id=" + encodeURIComponent(chosen));
    if(d.report?.id !== chosen) chosen = "";
  }
  async function show(){
    // The panel redraws whenever something changes. Fetch again only then.
    if(d) draw();
    const now = JSON.stringify(S.st.report);
    if(seen === now) return;
    seen = now;
    try{ await load(); }catch(e){ seen = ""; return toast(e.message, true); }
    const at = document.activeElement;
    if(S.tab === "report" && !($("#view").contains(at) && /INPUT|TEXTAREA|SELECT/.test(at.tagName))) draw();
  }

  const when = sec => { const m = Math.floor(sec/60); return Math.floor(m/60) + ":" + String(m%60).padStart(2,"0"); };
  const day = t => new Date(t*1000).toLocaleString([], {day:"numeric", month:"long", year:"numeric", hour:"numeric", minute:"2-digit"});
  const pick = (options, value) => options.map(([v,l]) => `<option value="${esc(v)}" ${v === value ? "selected" : ""}>${esc(l)}</option>`).join("");
  // What had just happened, to jog the memory of somebody finishing a quick note later
  const before = n => d.report.events.filter(e => ["inject","adhoc","web"].includes(e.kind) && e.el <= n.el && (!e.teams.length || !n.team || e.teams.includes(teamOf(n.team)))).at(-1)?.text || "";
  const teamOf = id => d.report.teams.find(t => t.id === id)?.name || "";

  /* The Run tab: one tap for each team, and what it has been seen to do */
  function quickCard(){
    const {id, teams} = S.st.report;
    if(!id || !teams.length) return "";
    return `<div class="card" id="quickNotes"><h2>Quick notes</h2>
      <p class="small muted" style="margin-top:0">One tap keeps the exercise time. Add the detail now or later. Participants never see these.</p>
      ${teams.map(t => { const n = last[t.id]?.rid === id && last[t.id], who = t.name || "The team";
        const did = [t.replies && `Replied to ${t.replies} ${t.replies === 1 ? "email" : "emails"}, last at ${when(t.reply)}`, t.post != null && `First posted at ${when(t.post)}`, t.site != null && `First changed its website at ${when(t.site)}`].filter(Boolean);
        return `<div class="rp-quick"><div class="rp-who"><b>${esc(who)}</b><div class="small muted">${did.join(" · ") || "No replies or posts seen yet"}</div></div>
          <div class="row"><button class="btn" data-act="rp-quick" data-kind="well" data-team="${esc(t.id)}" aria-label="Went well: ${esc(who)}">Went well</button><button class="btn" data-act="rp-quick" data-kind="improve" data-team="${esc(t.id)}" aria-label="To improve: ${esc(who)}">To improve</button></div>
          ${n ? `<div class="small rp-noted k-${n.kind}" role="status">Noted at ${when(n.el)}: <b>${n.kind === "well" ? "went well" : "to improve"}</b> <button class="btn sm" data-act="rp-note" data-id="${n.id}">Add detail</button><button class="btn sm ghost" data-act="rp-undo" data-id="${n.id}" data-team="${esc(t.id)}">Undo</button></div>` : ""}</div>`; }).join("")}</div>`;
  }
  async function quick(el){
    const {kind, team} = el.dataset, rid = S.st.report.id;
    el.disabled = true;   // so a double tap is one note
    chosen = "";
    if(await change({id: rid, do:"note", quick:true, kind, team})){
      const n = d.report.notes.at(-1);
      last[team] = {id: n.id, el: n.el, kind, rid};
      if(S.tab === "run") render();
    }else el.disabled = false;
  }

  function draw(){
    const r = d.report;
    if(!r){
      $("#view").innerHTML = `<div class="card empty"><p>There are no reports yet. One begins by itself when you start an exercise.</p><p class="small">It records what was sent and when. You add notes, results and agreed actions, then print it.</p><button class="btn primary" data-tab-go="run">Go to Run</button></div>`;
      return;
    }
    const cols = r.teams.length ? r.teams : [{id:"", name:""}], notes = [...r.notes].sort((a,b) => b.el - a.el);
    const blank = notes.filter(n => !n.text).length;
    const live = r.id === d.current && ["running","paused"].includes(S.st.clock.status);
    const top = $(".rp-logs")?.scrollTop || 0;   // a new entry mustn't move the one being read
    $("#view").innerHTML = `<div class="grid">
      <div class="card">
        <div class="row"><div style="flex:1;min-width:240px"><b style="font-size:17px">${esc(r.title)}</b> ${r.rehearsal ? `<span class="chip">Rehearsal</span>` : ""}
          <div class="small muted">${day(r.started)}${live ? ". What you send is recorded as you go." : `, ${when(r.length)} on the clock`}</div></div>
          <a class="btn primary" style="text-decoration:none" href="api/report/print?id=${encodeURIComponent(r.id)}" target="_blank">View and print</a></div>
        <div class="row" style="margin-top:12px">${d.reports.length > 1 ? `<label class="small muted" for="rpPick">Report</label><select id="rpPick" style="max-width:420px">${pick(d.reports.map(x => [x.id, `${day(x.started)}: ${x.title}${x.rehearsal ? " (rehearsal)" : ""}`]), r.id)}</select>` : ""}
          <span class="spacer"></span>${live ? "" : `<button class="btn ghost" data-act="rp-delete">Delete this report</button>`}</div>
      </div>

      <div class="card"><div class="row"><h2 style="margin:0;flex:1">Notes</h2><button class="btn" data-act="rp-note">+ Note</button></div>
        ${blank ? `<p class="small" id="rpBlank"><b>${blank} quick ${blank === 1 ? "note has" : "notes have"} no detail yet.</b> ${blank === 1 ? "It's" : "They're"} left out of the printed report until you add some.</p>` : ""}
        ${notes.length ? notes.map(n => `<div class="rp-note k-${esc(n.kind)}"><b class="rp-time">${when(n.el)}</b><div style="flex:1;min-width:0"><div class="rp-text">${n.text ? esc(n.text) : `<span class="muted">No detail yet.${before(n) ? ` Just before this: ${esc(before(n))}` : ""}</span>`}</div>
            <div class="small muted">${[d.kinds[n.kind], teamOf(n.team), r.objectives.find(o => o.id === n.objective)?.text, n.by && "by " + n.by].filter(Boolean).map(esc).join(" · ")}</div></div>
            ${watching() && n.by_id !== S.st.me.id ? "" : `<button class="btn sm ghost" data-act="rp-note" data-id="${n.id}">${n.text ? "Edit" : "Add detail"}</button>`}</div>`).join("")
          : `<p class="muted">Write down what you see as it happens. Each note keeps the exercise time, and there's a button on the Run tab too. Participants never see them.</p>`}</div>

      ${firsts(r)}

      ${logs(r)}

      <div class="card"><h2>Objectives</h2>
        ${r.objectives.map((o, i) => `<div class="rp-obj"><div style="flex:1 1 320px"><b>${i+1}. ${esc(o.text)}</b>
            <textarea class="b-prose" rows="2" data-rp="objective" data-id="${o.id}" data-k="comment" maxlength="2000" aria-label="Comment on objective ${i+1}" placeholder="What you saw (optional)">${esc(o.comment)}</textarea></div>
          <div class="rp-rates">${cols.map(t => `<label class="small"><span class="muted">${esc(t.name || "Result")}</span><select data-rp="objective" data-id="${o.id}" data-k="rating" data-team="${esc(t.id)}" aria-label="Result of objective ${i+1}${t.name ? " for " + esc(t.name) : ""}">${pick([["", "Not rated"], ...Object.entries(d.ratings)], o.ratings[t.id] || "")}</select></label>`).join("")}
            <button class="btn sm ghost" data-act="rp-del" data-kind="objective" data-id="${o.id}" aria-label="Remove objective ${i+1}">Remove</button></div></div>`).join("") || `<p class="muted">This exercise has no objectives. Add the ones you want to look at.</p>`}
        <div class="row" style="margin-top:12px"><input type="text" id="rpObj" maxlength="300" aria-label="New objective" placeholder="Add an objective" style="flex:1"><button class="btn" data-act="rp-add" data-kind="objective">Add</button></div></div>

      <div class="card"><h2>Agreed actions</h2>
        ${r.actions.length ? `<div class="tablewrap"><table style="min-width:560px"><thead><tr><th>Action</th><th>Who</th><th>By when</th><th></th></tr></thead><tbody>
          ${r.actions.map(a => `<tr>${[["what","Action",500],["who","Who",100],["when","By when",60]].map(([k,l,m]) => `<td ${k === "what" ? 'style="width:55%"' : ""}><input type="text" data-rp="action" data-id="${a.id}" data-k="${k}" maxlength="${m}" aria-label="${l}" value="${esc(a[k])}"></td>`).join("")}
            <td><button class="btn sm ghost" data-act="rp-del" data-kind="action" data-id="${a.id}">Remove</button></td></tr>`).join("")}</tbody></table></div>` : `<p class="muted">What will change because of this exercise? Agree these together before everyone leaves.</p>`}
        <div class="row" style="margin-top:12px"><input type="text" id="rpAct" maxlength="500" aria-label="New action" placeholder="Add an action" style="flex:1"><button class="btn" data-act="rp-add" data-kind="action">Add</button></div></div>

      <div class="card"><h2>Summary</h2><textarea class="b-prose" rows="5" data-rp="summary" maxlength="6000" aria-label="Summary" style="font-family:var(--sans);font-size:15px" placeholder="A few sentences for someone who wasn't there. It goes at the top of the report.">${esc(r.summary)}</textarea></div>

      ${feedback(r)}
    </div>`;
    if(top) $(".rp-logs")?.scrollTo(0, top);
    if(watching()){   // an observer reads the report, and changes only their own notes
      for(const el of document.querySelectorAll("#view [data-rp], #rpFull, #rpOpen")) el.disabled = true;
      for(const el of document.querySelectorAll("#rpObj, #rpAct")) el.parentElement.remove();
    }
  }

  function firsts(r){
    if(!r.firsts.length) return "";
    return `<div class="card"><h2>First responses</h2><p class="small muted" style="margin-top:0">Recorded automatically. It sees replies made with the Reply button, posts from the organisation's own account and changes made with the team's website login, so a team may have done more than this.</p>
      <div class="rp-logs">${[...r.firsts].sort((a,b) => b.el - a.el).map(f => `<div class="rp-note"><b class="rp-time">${when(f.el)}</b><div style="flex:1;min-width:0">${teamOf(f.team) ? `<b>${esc(teamOf(f.team))}.</b> ` : ""}${esc(f.said)}</div></div>`).join("")}</div></div>`;
  }

  function logs(r){
    if(r.teams.length && logOf !== "*" && !teamOf(logOf)) logOf = "*";
    const shown = r.log.filter(e => logOf === "*" || e.team === logOf).reverse(), picked = r.log.filter(e => e.pick).length;
    const keepers = (r.teams.length ? r.teams : [{id:"", name:""}]).map(t => `${t.name ? esc(t.name) + ": " : "Kept by "}${r.takers[t.id] ? `<b>${esc(r.takers[t.id])}</b>` : "nobody chosen yet"}`).join(" · ");
    return `<div class="card"><div class="row"><h2 style="margin:0;flex:1">${r.teams.length ? "Teams' logs" : "The team's log"}</h2>
        ${r.teams.length ? `<select id="rpLogOf" aria-label="Whose log to show" style="max-width:220px">${pick([["*", "Every team"], ...r.teams.map(t => [t.id, t.name])], logOf)}</select>` : ""}</div>
      <div class="small muted" style="margin-top:6px">${keepers}</div>
      ${r.log.length ? `<p class="small muted">Written by the ${r.teams.length ? "teams" : "team"}. Choose the entries that matter for the main part of the report${picked ? ` (${picked} so far)` : ""}.</p>
        <div class="rp-logs">${shown.map(e => `<div class="rp-note k-${e.kind === "decision" ? "decision" : e.kind === "action" ? "well" : "note"}"><b class="rp-time">${when(e.el)}</b><div style="flex:1;min-width:0"><div class="rp-text">${esc(e.text)}</div>
          <div class="small muted">${[teamOf(e.team), d.log_kinds[e.kind], e.edited ? "changed later" : ""].filter(Boolean).map(esc).join(" · ")}</div></div>
          <button class="btn sm ${e.pick ? "primary" : ""}" data-act="rp-pick" data-id="${e.id}" data-on="${e.pick ? "" : 1}" aria-pressed="${e.pick}">${e.pick ? "✓ In the report" : "Add to report"}</button></div>`).join("") || `<p class="muted">This team hasn't written anything yet.</p>`}</div>
        <label class="small" style="display:block;margin-top:14px"><input type="checkbox" id="rpFull" ${r.full_log ? "checked" : ""}> Print the full ${r.teams.length ? "logs" : "log"} at the end of the report as well</label>`
      : `<p class="muted">${d.log_address ? `Each team chooses one or two note takers. They write at <b>${esc(d.log_address)}</b>, using the code on their team sheet.` : "This panel has no address for team logs. It can be added in Settings, under Team sheets."}</p>`}</div>`;
  }

  function feedback(r){
    const open = d.feedback_open === r.id, all = r.feedback;
    const score = k => { const n = all.map(a => a.ratings[k]).filter(Boolean); return n.length ? (n.reduce((a,b) => a+b)/n.length).toFixed(1) + " out of 5" : "No answers"; };
    return `<div class="card"><div class="row"><div style="flex:1;min-width:240px"><h2 style="margin:0">Participants' feedback</h2>
        <div class="small muted" style="margin-top:4px">${d.address ? "A one-minute form that people fill in on their own device. Names aren't asked for." : "This panel has no address for the form. It can be added in Settings, under Team sheets."}</div></div>
        ${d.address ? `<label class="switch"><span>${open ? "Open" : "Closed"}</span><input type="checkbox" id="rpOpen" aria-label="Feedback form" ${open ? "checked" : ""}><i></i></label>` : ""}</div>
      ${open ? `<div class="row rp-open">${d.qr}<div><div>People can answer at</div><b style="font-size:19px">${esc(d.address)}</b><div style="margin-top:8px"><a class="btn sm" style="text-decoration:none" href="api/report/sign" target="_blank">Show it large</a></div></div></div>` : ""}
      ${all.length ? `<p><b>${all.length} ${all.length === 1 ? "person has" : "people have"} answered</b></p>
        <div class="tablewrap"><table style="min-width:0"><tbody>${d.questions.map(([k,q]) => `<tr><td>${esc(q)}</td><td style="white-space:nowrap"><b>${score(k)}</b></td></tr>`).join("")}</tbody></table></div>
        ${d.comments.map(([k,q]) => { const said = all.filter(a => a.comments[k]); return said.length ? `<h3 style="margin:16px 0 6px;font-size:15px">${esc(q)}</h3>${said.map(a => `<div class="post"><div class="rp-text">${esc(a.comments[k])}</div>${teamOf(a.team) ? `<div class="small muted">${esc(teamOf(a.team))}</div>` : ""}</div>`).join("")}` : ""; }).join("")}` : ""}</div>`;
  }

  /* quiet: something typed was saved, so leave the page alone in case the next box is already in use */
  async function change(body, quiet){
    try{
      d = await api("/api/report", {id: d?.report?.id || S.st.report.id, ...body});
      if(!quiet && S.tab === "report") draw();
      return true;
    }catch(e){ toast(e.message, true); return false; }
  }

  async function noteModal(item){
    // From the Run tab, it's always about the exercise that's running
    if(S.tab !== "report") chosen = "";
    const at = elapsedNow();
    if(!d || S.tab !== "report") try{ await load(); }catch(e){ return toast(e.message, true); }
    const r = d.report, n = r?.notes.find(x => x.id === item) || {kind:"note", text:"", team:"", objective:"", el: r?.id === d.current ? at : r?.length};
    if(!r) return;
    if(item && !r.notes.some(x => x.id === item)) return toast("That note has been deleted.", true);
    const jog = item && !n.text && before(n);
    openModal(`<h3>${!item ? "Note" : n.text ? "Edit note" : "Add detail"}</h3>
      ${jog ? `<p class="small muted">Just before this: ${esc(jog)}</p>` : ""}
      <label class="f"><span>What did you see?</span><textarea id="rpText" maxlength="4000" style="min-height:120px;font-family:var(--sans);font-size:15px">${esc(n.text)}</textarea></label>
      <div class="rolepick" role="radiogroup" aria-label="Kind of note">${Object.entries(d.kinds).map(([k,l]) => `<label><input type="radio" name="rpKind" value="${k}" ${k === n.kind ? "checked" : ""}> ${esc(l)}</label>`).join("")}</div>
      <div class="row" style="gap:10px;flex-wrap:nowrap;align-items:flex-start"><label class="f" style="flex:0 0 110px"><span>Exercise time</span><input type="text" id="rpAt" inputmode="numeric" value="${when(n.el)}"></label>
        ${r.teams.length ? `<label class="f" style="flex:1"><span>Team</span><select id="rpTeam">${pick([["", "All teams"], ...r.teams.map(t => [t.id, t.name])], n.team)}</select></label>` : ""}</div>
      ${r.objectives.length ? `<label class="f"><span>About an objective (optional)</span><select id="rpAbout">${pick([["", "None"], ...r.objectives.map((o,i) => [o.id, `${i+1}. ${o.text}`])], n.objective)}</select></label>` : ""}
      <div class="row">${item ? `<button class="btn ghost" data-act="rp-del" data-kind="note" data-id="${esc(item)}">Delete</button>` : ""}<span class="spacer"></span><button class="btn ghost" data-act="close">Cancel</button><button class="btn primary" data-act="rp-save" data-id="${esc(item || "")}" data-el="${Math.round(n.el)}">Save note</button></div>`);
    $("#rpText").focus();
  }
  async function saveNote(el){
    const typed = $("#rpAt").value.trim(), m = typed.match(/^(\d{1,2}):([0-5]\d)$/), was = +el.dataset.el;
    if(!m) return toast("Write the time as hours and minutes, such as 0:45", true);
    const body = {do:"note", item: el.dataset.id, text: $("#rpText").value, kind: document.querySelector("[name=rpKind]:checked")?.value,
      el: typed === when(was) ? was : (+m[1]*60 + +m[2])*60, team: $("#rpTeam")?.value, objective: $("#rpAbout")?.value};
    el.disabled = true;
    if(await change(body)){
      closeModal(); toast("Note saved");
      for(const t in last) if(last[t].id === body.item) delete last[t];   // finished with
      if(S.tab === "run") render();
    } else el.disabled = false;
  }

  document.addEventListener("click", async e => {
    const el = e.target.closest("[data-act]"), act = el?.dataset.act;
    if(!/^rp-/.test(act || "")) return;
    const {id, kind} = el.dataset;
    if(act === "rp-note") return noteModal(id);
    if(act === "rp-quick") return quick(el);
    if(act === "rp-undo"){
      if(await change({id: S.st.report.id, do:"note-delete", item: id})){ delete last[el.dataset.team]; if(S.tab === "run") render(); }
      return;
    }
    if(act === "rp-pick") return change({do:"log-pick", item: id, on: !!el.dataset.on});
    if(act === "rp-save") return saveNote(el);
    if(act === "rp-add"){
      const box = $(kind === "action" ? "#rpAct" : "#rpObj");
      return change({do: kind, [kind === "action" ? "what" : "text"]: box.value});
    }
    if(act === "rp-del"){
      if(!confirm(kind === "note" ? "Delete this note?" : `Remove this ${kind} from the report?`)) return;
      if(await change({do: kind + "-delete", item: id}) && kind === "note"){
        closeModal();
        for(const t in last) if(last[t].id === id) delete last[t];
        if(S.tab === "run") render();
      }
      return;
    }
    if(act === "rp-delete" && confirm("Delete this report, with its notes and feedback? You can't get it back.") && await change({do:"delete"})) chosen = "";
  });
  document.addEventListener("change", async e => {
    const el = e.target;
    if(el.id === "rpPick"){ chosen = el.value; el.blur(); try{ await load(); draw(); }catch(x){ toast(x.message, true); } return; }
    if(el.id === "rpLogOf"){ logOf = el.value; el.blur(); return draw(); }
    if(el.id === "rpFull"){ el.blur(); return change({do:"full-log", on: el.checked}); }
    if(el.id === "rpOpen"){ el.blur(); return change({do:"feedback", open: el.checked}); }
    const {rp, id, k, team} = el.dataset;
    if(rp) change(rp === "summary" ? {do:"summary", text: el.value} : {do: rp, item: id, [k]: el.value, team}, true);
  });
  document.addEventListener("keydown", e => {
    if(e.key === "Enter" && /^rp(Obj|Act)$/.test(e.target.id)) e.target.nextElementSibling.click();
  });
  return {show, quickCard};
})();
