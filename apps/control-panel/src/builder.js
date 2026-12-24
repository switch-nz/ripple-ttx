/* The exercise builder, on the Exercises tab. Uses S, api, act, toast, esc, openModal and closeModal from ui.html.
   The exercise is edited here in the browser and saved as a whole. Uploaded files are kept straight away. */
"use strict";
const Builder = (() => {
  let B = null;                       // the exercise being edited
  let drawn = false;
  const STEPS = [["about","About"], ["people","People"], ["files","Files"], ["timeline","Timeline"], ["slides","Slides"], ["check","Check"]];
  const WEB = {deface:"Replace its front page", outage:"Show a “temporarily offline” page", nginx503:"Take it down (error 503)", restore:"Put it back to normal"};
  const SWITCH = {on:"Switch it on", off:"Switch it off"};    // offered once the panel says which sites are on
  const PICTURE = /\.(png|jpe?g|gif|webp)$/i;
  const view = () => document.getElementById("view");
  const base = p => p.split("/").pop();
  const size = n => n < 1024 ? n + " bytes" : n < 1048576 ? Math.round(n/1024) + " KB" : (n/1048576).toFixed(1) + " MB";
  const domain = () => S.st.config.mail_domain;
  const shown = a => (a || "").replace("{domain}", domain());      // {domain} keeps an exercise working on another server
  const stored = a => { const t = a.trim(); return t.toLowerCase().endsWith("@" + domain().toLowerCase()) ? t.slice(0, -domain().length) + "{domain}" : t; };
  const known = key => [...new Set(S.st.exercises.map(e => e[key]).filter(Boolean))].sort();
  const options = (list, v) => list.map(([k,l]) => `<option value="${esc(k)}" ${k===v?"selected":""}>${esc(l)}</option>`).join("");

  /* ------------------------------------------------ open, save, close */
  async function open(id, step){
    if(B?.dirty && !confirm(`Leave “${B.ex.title}” without saving your changes?`)) return;
    try{
      const r = await api("/api/builder/open?id=" + encodeURIComponent(id));
      B = {id, revision:r.revision, draft:r.draft, running:r.running, ex:r.exercise, files:r.files, limits:r.limits, step:step || "about",
           open:null, dirty:false, busy:false, found:null, deck:r.slides, ...splitSlides(r.slides.slides, r.exercise.injects)};
      drawn = false;
      if(S.tab !== "exercises") setTab("exercises"); else draw();
      window.scrollTo(0, 0);
    }catch(e){ toast(e.message, true); }
  }
  function splitSlides(slides, injects){
    const ids = new Set(injects.map(i => i.id)), first = slides.findIndex(s => ids.has(s.id)), debrief = slides.findIndex(s => s.id === "debrief");
    const turn = first >= 0 ? first : debrief >= 0 ? debrief : slides.length;
    return {opening: slides.filter((s,n) => n < turn), closing: slides.filter((s,n) => n >= turn && !ids.has(s.id)),
            shows: Object.fromEntries(slides.filter(s => ids.has(s.id)).map(s => [s.id, s]))};
  }
  const inOrder = () => B.ex.injects.slice().sort((a,b) => (a.at_min == null) - (b.at_min == null) || (a.at_min||0) - (b.at_min||0));
  function autoSlide(i){
    const to = i.to_roles.includes("all") || !i.to_roles.length ? "everyone" : i.to_roles.length < 2 ? i.to_roles[0] : i.to_roles.slice(0,-1).join(", ") + " and " + i.to_roles.at(-1);
    if(!(i.subject || i.body || i.drop?.length) && (i.social?.length || i.news?.length))
      return i.social?.length ? {title:"People are talking online", body:"Check social media" + (i.news?.length ? " and the news." : ".")} : {title:"There's a new story in the news", body:"Check the news site."};
    const what = i.subject || i.body ? "Check your email." : i.drop?.length ? "Check your file share." : "Listen to the facilitator.";
    return {title:"A message for " + to, body:what};
  }
  function payload(){
    for(const i of B.ex.injects) if(B.shows[i.id]?.auto) Object.assign(B.shows[i.id], autoSlide(i));
    const slides = [...B.opening, ...inOrder().map(i => B.shows[i.id]).filter(Boolean), ...B.closing];
    return {id:B.id, revision:B.revision, exercise:B.ex, slides:{...B.deck, name:B.ex.title, slides}};
  }
  async function save(ready){
    if(B.busy) return false;
    B.busy = true; buttons();
    const sent = B, wasReady = !B.draft, edits = B.edits = 0;
    try{
      const r = await api("/api/builder/save", {...payload(), ready});
      Object.assign(sent, {revision:r.revision, draft:r.draft, dirty: sent.edits !== edits, found:{problems:r.problems, advice:r.advice}});
      if(ready && r.draft){
        sent.step = "check";
        toast(wasReady ? "Saved as a draft, because something is missing" : "Saved. A few things need finishing first", true);
      } else toast(r.draft ? "Draft saved" : ready && !wasReady ? "Ready. You'll find it on the Exercises tab" : "Saved");
      if(r.deselected) toast("It was the selected exercise. Select it again when it's ready.", true);
      return true;
    }catch(e){ toast(e.message, true); return false; }
    finally{ sent.busy = false; if(B === sent){ await poll(true); draw(); } }
  }
  function close(){
    if(B.dirty && !confirm("Close without saving your changes?")) return;
    B = null; drawn = false; render(); window.scrollTo(0, 0);
  }
  async function check(){
    const {id, exercise, slides} = payload(), asked = B;
    try{ const r = await api("/api/builder/check", {id, exercise, slides}); asked.found = {problems:r.problems, advice:r.advice}; }
    catch(e){ toast(e.message, true); }
    if(B === asked && B.step === "check") draw();
  }

  /* ------------------------------------------------ drawing */
  function show(){ if(!drawn || !view().querySelector(".b-head")) draw(); }   // the 2-second refresh never redraws a form in use
  function touched(){ B.edits = (B.edits||0) + 1; if(!B.dirty){ B.dirty = true; buttons(); } }
  function buttons(){
    const el = document.getElementById("bButtons"); if(!el) return;
    el.innerHTML = `<span class="chip ${B.draft?"st-held":"st-fired"}">${B.draft?"Draft":"Ready to use"}</span>${B.dirty?'<span class="chip st-due">Unsaved changes</span>':""}
      <button class="btn ghost" data-act="b-close">Close</button>
      <button class="btn ${B.draft?"":"primary"}" data-act="b-save" ${B.busy||B.running?"disabled":""}>${B.busy?"Saving…":"Save"}</button>
      ${B.draft ? `<button class="btn primary" data-act="b-ready" ${B.busy||B.running?"disabled":""}>Finish and make available</button>` : ""}`;
  }
  function draw(){
    if(!B) return;
    const back = keepFocus(), y = window.scrollY;
    view().innerHTML = `<div class="grid">
      <div class="b-head grid" style="gap:10px"><div class="row"><h1 id="bTitle">${esc(B.ex.title)}</h1><span class="spacer"></span><span class="row" id="bButtons"></span></div>
        <div class="b-steps">${STEPS.map(([k,l]) => `<button class="${B.step===k?"on":""}" data-act="b-step" data-k="${k}">${l}${k==="check"&&B.found?.problems.length?`<span class="count">${B.found.problems.length}</span>`:""}</button>`).join("")}</div></div>
      ${B.running ? `<div class="alert">This exercise is running, so you can look but not save. End it first.</div>` : ""}
      ${{about, people, files, timeline, slides, check:checks}[B.step]()}
      ${{about:nextStep("people","People"), people:nextStep("files","Files"), files:nextStep("timeline","Timeline"), timeline:nextStep("slides","Slides"), slides:nextStep("check","Check")}[B.step] || ""}</div>`;
    drawn = true; buttons();
    back();
    window.scrollTo(0, y);
  }
  /* remembers the field or button in use, and returns what puts the cursor back in its new copy */
  function keepFocus(){
    const el = document.activeElement;
    if(!view().contains(el)) return () => {};
    const box = el.type === "checkbox", same = Object.entries(el.dataset).map(([k,v]) => `[data-${k}="${CSS.escape(v)}"]`).join("") + (box ? `[value="${CSS.escape(el.value)}"]` : "");
    let from = null, to = null;
    try{ from = el.selectionStart; to = el.selectionEnd; }catch(e){}
    return () => {
      const now = same && (view().querySelector(same) || (box && view().querySelector(`[data-b="${CSS.escape(el.dataset.b)}"]`)));
      if(!now) return;
      now.focus({preventScroll:true});
      if(!box && el.value === "" && now.value) now.select?.();      // filled in for them: typing replaces it
      else if(from != null) try{ now.setSelectionRange(from, to); }catch(e){}
    };
  }
  const nextStep = (k, l) => `<div class="row"><span class="spacer"></span><button class="btn" data-act="b-step" data-k="${k}">Next: ${l}</button></div>`;
  const field = (label, path, v, help, extra="") => `<label class="f"><span>${label}</span><input type="text" data-b="${path}" value="${esc(v)}" ${extra}>${help?`<div class="help">${help}</div>`:""}</label>`;
  const area = (label, path, v, help, cls="") => `<label class="f"><span>${label}</span><textarea class="b-prose ${cls}" data-b="${path}">${esc(v)}</textarea>${help?`<div class="help">${help}</div>`:""}</label>`;
  const toggle = (label, name, on, more="") => `<label class="switch"><input type="checkbox" data-b="${name}" ${on?"checked":""} ${more}><i></i><span>${label}</span></label>`;

  function about(){
    const x = B.ex;
    return `<div class="card">
      ${field("Name", "ex.title", x.title, "", 'maxlength="120"')}
      <div class="b-two">
        ${field("Sector", "ex.sector", x.sector, "Leave it empty if it suits everyone.", 'list="bSectors" maxlength="60"')}
        ${field("Type of incident", "ex.incident_type", x.incident_type, "For example ransomware or insider threat.", 'list="bTypes" maxlength="60"')}</div>
      <datalist id="bSectors">${known("sector").map(s => `<option value="${esc(s)}">`).join("")}</datalist>
      <datalist id="bTypes">${known("incident_type").map(s => `<option value="${esc(s)}">`).join("")}</datalist>
      <label class="f" style="max-width:200px"><span>How long it takes, in minutes</span><input type="number" min="1" max="1440" data-b="ex.duration_min" value="${x.duration_min||""}"></label>
      ${area("Summary", "ex.summary", x.summary, "One or two sentences. Facilitators see it when they choose an exercise.")}
      ${area("Facilitator briefing", "ex.briefing", x.briefing, "Goals, pacing and anything else the person running it should know. Participants never see it. Numbered lines under “Key learning objectives:” go in the report.", "tall")}
    </div>
    ${siteCard()}
    <div class="card row"><div class="small muted">Everything in an exercise should be made up. Anyone you give it to can read all of it.</div><span class="spacer"></span>
      <button class="btn danger" data-act="b-delete" ${B.running?"disabled":""}>Delete this exercise</button></div>`;
  }

  const host = s => { try{ return new URL(s.url).hostname; }catch(e){ return s.label.toLowerCase(); } };
  function siteCard(){
    const all = (S.st.websites||[]).filter(s => !s.protected), listed = B.ex.sites || [], changes = new Set(B.ex.injects.flatMap(i => (i.web||[]).filter(w => w.action !== "on").map(w => w.site)));
    const rows = [...all.map(s => [host(s), s.title || s.label, changes.has(s.id)]), ...listed.filter(h => !all.some(s => host(s) === h)).map(h => [h, h + " (not on this server)", false])];
    return rows.length ? `<div class="card"><h2>Websites</h2><p class="small muted" style="margin-top:0">The websites participants visit in this exercise. Any that an inject changes are included already.</p>
      <div class="rolepick" style="margin:0">${rows.map(([h,l,used]) => `<label title="${esc(h)}"><input type="checkbox" data-b="site" value="${esc(h)}" ${used||listed.includes(h)?"checked":""} ${used?"disabled":""}> ${esc(l)}</label>`).join("")}</div></div>` : "";
  }

  function people(){
    const used = k => B.ex.injects.filter(i => i.from === k).length;
    return `<div class="card"><h2>Roles</h2>
      <p class="small muted" style="margin-top:0">The teams or jobs people play. Each gets a mailbox, or you can give roles to named people on the Participants tab. Injects go to roles.</p>
      ${B.ex.roles.map((r,n) => `<div class="row" style="margin-bottom:8px;max-width:460px;flex-wrap:nowrap"><input type="text" data-b="role.${n}" value="${esc(r)}" maxlength="40" aria-label="Role"><button class="btn sm ghost" data-act="b-role-del" data-n="${n}" title="Remove ${esc(r)}">✕</button></div>`).join("")}
      <button class="btn" data-act="b-role-add">+ Add a role</button></div>
    <div class="card"><h2>Characters</h2>
      <p class="small muted" style="margin-top:0">The people and systems that send messages. You play them: replies come to the facilitator's mailbox. For someone outside the organisation, use an invented address ending in <code>.example</code>.</p>
      ${Object.entries(B.ex.personas).map(([k,p]) => `<div class="b-people">
        <input type="text" data-b="who.${esc(k)}.name" value="${esc(p.name)}" placeholder="Name and job" aria-label="Name" maxlength="120">
        <input type="text" data-b="who.${esc(k)}.email" value="${esc(shown(p.email))}" placeholder="name@${esc(domain())}" aria-label="Email address" maxlength="200">
        <label class="small"><input type="checkbox" data-b="who.${esc(k)}.reporter" ${p.reporter||["media","tv","radio"].includes(k)?"checked":""} ${["media","tv","radio"].includes(k)?"disabled":""}> Journalist</label>
        <button class="btn sm ghost" data-act="b-who-del" data-k="${esc(k)}" title="Remove${used(k)?` (sends ${used(k)})`:""}">✕</button></div>`).join("")}
      <button class="btn" data-act="b-who-add">+ Add a character</button></div>`;
  }

  const usedBy = f => [...B.ex.injects.filter(i => (i.attachments||[]).includes(f) || (i.drop||[]).some(d => d.file === f) || (i.web||[]).some(w => w.page === f)).map(i => i.title || i.id),
    ...[...B.opening, ...Object.values(B.shows), ...B.closing].filter(s => s.image_file === f).map(s => "slide: " + s.title)];
  const fileUrl = (f, look) => `api/builder/file?id=${encodeURIComponent(B.id)}&path=${encodeURIComponent(f)}${look?"&view=1":""}`;
  function files(){
    const total = B.files.reduce((n,f) => n + f.size, 0);
    return `<div class="card"><h2>Files</h2>
      <p class="small muted" style="margin-top:0">Logs, letters, screenshots, pictures and web pages. Add them here, then use them on the Timeline as email attachments, files in a role's shared folder, or a replacement for a website's front page. Pictures can go on slides too.</p>
      <div class="b-drop" id="bDrop"><button class="btn primary" data-act="b-upload" ${B.running?"disabled":""}>Choose files</button><div class="small muted" style="margin-top:8px">or drag them here</div></div>
      <ul class="b-list" style="margin-top:12px">${B.files.map(f => { const u = usedBy(f.path); return `<li>${PICTURE.test(f.path) ? `<img class="b-thumb" alt="" loading="lazy" src="${esc(fileUrl(f.path,true))}">` : ""}
        <div style="min-width:0;overflow-wrap:anywhere"><b>${esc(base(f.path))}</b> <span class="small muted">${size(f.size)}</span><div class="small muted">${u.length ? "Used in " + esc(u.join(", ")) : "Not used yet"}</div></div>
        <span class="spacer"></span><a class="btn sm" style="text-decoration:none" download href="${esc(fileUrl(f.path))}">Download</a>
        <button class="btn sm ghost" data-act="b-file-del" data-f="${esc(f.path)}" title="Delete" ${B.running?"disabled":""}>✕</button></li>`; }).join("")}</ul>
      <p class="help">${size(total)} of ${size(B.limits.files)} used. Files are kept as soon as they're uploaded. Uploading one with the same name replaces it.</p></div>`;
  }

  function timeline(){
    const rows = inOrder();
    return `<div class="row"><div class="small muted">Each inject is something that happens to the team. It's sent at its time, or when you press Send.</div><span class="spacer"></span><button class="btn primary" data-act="b-inj-add">+ Add an inject</button></div>
      <div>${rows.map(i => injectRow(i, B.ex.injects.indexOf(i))).join("") || `<div class="card empty">Nothing happens yet. Add the first inject.</div>`}</div>
      ${rows.length > 4 ? `<div class="row"><span class="spacer"></span><button class="btn" data-act="b-inj-add">+ Add an inject</button></div>` : ""}`;
  }
  const parts = i => ({email: !!(i.subject || i.body || i._email), files: !!(i.drop?.length || i._files), web: !!i.web?.length, social: !!i.social?.length, news: !!i.news?.length});
  function injectRow(i, n){
    const on = B.open === i.id, p = parts(i), chips = Object.keys(p).filter(k => p[k]);
    const to = i.to_roles.includes("all") ? "Everyone" : i.to_roles.join(", ") || "nobody yet";
    return `<div class="inj"><div class="inj-head" data-act="b-inj" data-id="${esc(i.id)}" role="button" tabindex="0" aria-expanded="${on}">
        <div class="inj-time">${fmtAt(i.at_min)}</div>
        <div><div class="inj-title">${esc(i.title || "New inject")}</div><div class="inj-meta">${(chips.length?chips:["facilitator"]).map(c => `<span class="chip ${c}">${c}</span>`).join("")}${chips.length&&chips.every(c => ["web","social","news"].includes(c))?"":`<span>→ ${esc(to)}</span>`}</div></div>
        <div></div><div class="small muted">${on?"Close":"Edit"}</div></div>
      ${on ? `<div class="inj-body">${injectForm(i, n, p)}</div>` : ""}</div>`;
  }
  function rolePick(name, list){
    return `<div class="rolepick"><label><input type="checkbox" data-b="${name}" value="all" ${list.includes("all")?"checked":""}> Everyone</label>
      ${[...new Set([...B.ex.roles, ...list.filter(r => r !== "all")])].map(r => `<label><input type="checkbox" data-b="${name}" value="${esc(r)}" ${list.includes(r)?"checked":""}> ${esc(r)}</label>`).join("")}</div>`;
  }
  function filePick(name, list){
    const all = [...new Set([...B.files.map(f => f.path), ...list])];
    return `<div class="rolepick">${all.map(f => `<label><input type="checkbox" data-b="${name}" value="${esc(f)}" ${list.includes(f)?"checked":""}> ${esc(base(f))}${B.files.some(x => x.path === f)?"":" (missing)"}</label>`).join("")}
      <button class="btn sm" data-act="b-upload" data-into="${name}">+ Upload a file</button></div>`;
  }
  function injectForm(i, n, p){
    const at = `inj.${n}.`, personas = Object.entries(B.ex.personas).map(([k,v]) => [k, `${v.name} <${shown(v.email)}>`]);
    if(i.from && !B.ex.personas[i.from]) personas.push([i.from, shown(i.from)]);
    const sites = (S.st.websites||[]).filter(s => !s.protected).map(s => [s.id, s.label]);
    const pages = B.files.filter(f => /\.html?$/i.test(f.path)).map(f => [f.path, base(f.path)]);
    const slide = B.shows[i.id], auto = autoSlide(i);
    return `<div class="b-two">${field("Name", at+"title", i.title, "For your timeline. Participants don't see it.", 'maxlength="120"')}
        <div><label class="f" style="margin-bottom:6px"><span>When</span><select data-b="${at}when">${options([["timed","At a set time"],["manual","When I press Send"]], i.at_min==null?"manual":"timed")}</select></label>
        ${i.at_min==null ? "" : `<div class="row small"><input type="number" min="0" max="1440" step="1" data-b="${at}at_min" value="${i.at_min}" style="width:90px" aria-label="Minutes after the start"> minutes after the start
          <label><input type="checkbox" data-b="${at}hold" ${i.hold?"checked":""}> Wait for me to release it</label></div>`}</div></div>
      <div class="b-part">${toggle("Send an email", at+"part.email", p.email)}${p.email ? `<div style="margin-top:8px">
        <label class="f"><span>From</span><select data-b="${at}from">${options([["","Exercise Control"], ...personas], i.from||"")}</select><div class="help">Add characters on the People step.</div></label>
        <span class="small muted">To</span>${rolePick(at+"to_roles", i.to_roles)}
        ${field("Subject", at+"subject", i.subject||"", "", 'maxlength="200"')}
        ${area("Message", at+"body", i.body||"", "{time} and {date} are filled in when it's sent.", "tall")}
        <label class="small" style="display:block;margin-bottom:10px"><input type="checkbox" data-b="${at}priority" ${i.priority==="high"?"checked":""}> Mark as high priority</label>
        <span class="small muted">Attachments</span>${filePick(at+"attachments", i.attachments||[])}</div>` : ""}</div>
      <div class="b-part">${toggle("Put files in shared folders", at+"part.files", p.files)}${p.files ? `<div style="margin-top:8px">
        ${filePick(at+"drop", (i.drop||[]).map(d => d.file))}
        ${p.email ? `<label class="small" style="display:block;margin-bottom:8px"><input type="checkbox" data-b="${at}samedrop" ${i.drop_roles?"":"checked"}> For the same roles as the email</label>` : `<span class="small muted">For</span>`}
        ${!p.email ? rolePick(at+"to_roles", i.to_roles) : i.drop_roles ? rolePick(at+"drop_roles", i.drop_roles) : ""}</div>` : ""}</div>
      <div class="b-part">${toggle("Change a website", at+"part.web", p.web)}${p.web ? `<div style="margin-top:8px">
        ${i.web.map((w,m) => `<div class="row" style="margin-bottom:8px"><select data-b="${at}web.${m}.site" style="flex:1;min-width:160px" aria-label="Website">${options([["","Choose a website…"], ...sites, ...(w.site && !sites.some(s => s[0]===w.site) ? [[w.site, w.site + " (not on this server)"]] : [])], w.site)}</select>
          <select data-b="${at}web.${m}.action" style="flex:1;min-width:160px" aria-label="What happens">${options(Object.entries((S.st.websites||[]).some(s => "on" in s) || SWITCH[w.action] ? {...WEB, ...SWITCH} : WEB), w.action)}</select>
          ${["deface","outage"].includes(w.action) ? `<select data-b="${at}web.${m}.page" style="flex:1;min-width:160px" aria-label="Page to show">${options([["", "RIPPLE's standard page"], ...pages, ...(w.page && !pages.some(x => x[0]===w.page) ? [[w.page, base(w.page) + " (missing)"]] : [])], w.page||"")}</select>` : ""}
          <button class="btn sm ghost" data-act="b-web-del" data-n="${n}" data-m="${m}" title="Remove">✕</button></div>`).join("")}
        <button class="btn sm" data-act="b-web-add" data-n="${n}">+ Another website</button>
        <div class="help">To show your own page, upload it as a single .html file.</div></div>` : ""}</div>
      <div class="b-part">${toggle("Post on social media", at+"part.social", p.social)}${p.social ? `<div style="margin-top:8px">
        ${i.social.map((s,m) => `<div class="b-part" style="margin-bottom:10px"><div class="b-two"><label class="f"><span>Site</span><select data-b="${at}social.${m}.site">${options(Object.entries(SOCIAL), s.site)}</select></label>
          ${field("Posted by", `${at}social.${m}.name`, s.name, "A person, a group or a news channel. A new name gets its own account.", 'maxlength="60"')}</div>
          ${area("Post", `${at}social.${m}.text`, s.text, s.site === "why" ? "Up to 280 characters." : "")}
          <div class="row small"><label>Likes <input type="number" min="0" data-b="${at}social.${m}.likes" value="${s.likes||0}" style="width:90px"></label><label>Shares <input type="number" min="0" data-b="${at}social.${m}.shares" value="${s.shares||0}" style="width:90px"></label>
            <span class="spacer"></span><button class="btn sm ghost" data-act="b-pub-del" data-k="social" data-n="${n}" data-m="${m}">Remove</button></div></div>`).join("")}
        <button class="btn sm" data-act="b-pub-add" data-k="social" data-n="${n}">+ Another post</button>
        <div class="help">Every team sees these and can reply. Don't use the name of the organisation your teams play.</div></div>` : ""}</div>
      <div class="b-part">${toggle("Publish a news story", at+"part.news", p.news)}${p.news ? `<div style="margin-top:8px">
        ${i.news.map((s,m) => `<div class="b-part" style="margin-bottom:10px">${field("Headline", `${at}news.${m}.title`, s.title, "", 'maxlength="200"')}
          <div class="b-two"><label class="f"><span>Section</span><select data-b="${at}news.${m}.category">${options(NEWS_SECTIONS.map(c => [c,c]), s.category)}</select></label>
          ${field("Written by (optional)", `${at}news.${m}.byline`, s.byline||"", "", 'maxlength="100"')}</div>
          ${field("One-sentence summary", `${at}news.${m}.summary`, s.summary||"", "", 'maxlength="400"')}
          ${area("Story", `${at}news.${m}.body`, s.body, "Leave an empty line between paragraphs.", "tall")}
          <button class="btn sm ghost" data-act="b-pub-del" data-k="news" data-n="${n}" data-m="${m}">Remove</button></div>`).join("")}
        <button class="btn sm" data-act="b-pub-add" data-k="news" data-n="${n}">+ Another story</button></div>` : ""}</div>
      ${p.email || p.files || p.web || p.social || p.news ? "" : `<div class="small muted">With none of these on, it's a prompt for you, such as something to read aloud. Say what to do in the notes.</div>`}
      ${area("Facilitator notes", at+"notes", i.notes||"", "What to watch for and how to help. Participants never see this.")}
      ${toggle("Show a slide when this is sent", at+"part.slide", !!slide)}
      ${slide ? `<div class="b-part"><label class="small"><input type="checkbox" data-b="${at}autoslide" ${slide.auto?"checked":""}> Write it for me</label>
        ${slide.auto ? `<div class="b-slide"><b>${esc(auto.title)}</b><div>${esc(auto.body)}</div></div>` : slideForm(slide, `show.${i.id}.`)}
        <div class="help">Everyone in the room sees slides. Don't put in anything only some roles should know.</div></div>` : ""}
      <div class="row"><button class="btn sm" data-act="b-inj-copy" data-n="${n}">Duplicate</button><button class="btn sm danger" data-act="b-inj-del" data-n="${n}">Delete this inject</button></div>`;
  }

  function slideForm(s, at){
    const pics = B.files.filter(f => PICTURE.test(f.path)).map(f => [f.path, base(f.path)]);
    if(s.image_file && !pics.some(p => p[0] === s.image_file)) pics.push([s.image_file, base(s.image_file) + " (missing)"]);
    return `${field("Title", at+"title", s.title, "", 'maxlength="200"')}
      <label class="f"><span>Text</span><textarea class="b-prose" data-b="${at}body">${esc(s.body)}</textarea><div class="help">One point per line, five at most.</div></label>
      <div class="b-two"><label class="f"><span>Style</span><select data-b="${at}layout">${options([["bullets","Points"],["center","Centred"],["title","Title"]], s.layout)}</select></label>
      <label class="f"><span>Picture</span><select data-b="${at}image_file">${options([["", pics.length ? "None" : "None (upload one on Files)"], ...pics], s.image_file||"")}</select></label></div>`;
  }
  function slides(){
    const block = (title, help, list, key) => `<div class="card"><h2>${title}</h2><p class="small muted" style="margin-top:0">${help}</p>
      ${B[list].map((s,n) => `<div class="b-part" style="margin-bottom:12px"><div class="row"><b class="small">${s.id==="debrief" ? "Shown when the exercise ends" : list==="opening"&&!n ? "Shown when the exercise is selected" : ""}</b><span class="spacer"></span>
        ${s.id==="debrief" ? "" : `<button class="btn sm ghost" data-act="b-slide-del" data-list="${list}" data-n="${n}">Remove</button>`}</div>
        ${slideForm(s, `${key}.${n}.`)}${area("Presenter's notes", `${key}.${n}.notes`, s.notes||"", "")}</div>`).join("")}
      <button class="btn" data-act="b-slide-add" data-list="${list}">+ Add a slide</button></div>`;
    const looks = [["midnight","Midnight (dark blue)"],["ocean","Ocean (blue)"],["forest","Forest (green)"],["sunset","Sunset (orange)"],["plum","Plum (purple)"],["crimson","Crimson (red)"],["slate","Slate (grey)"],["paper","Paper (light)"]];
    return `<div class="card"><label class="f" style="max-width:280px;margin:0"><span>Colours</span><select data-b="deck.theme">${options(looks, B.deck.theme)}</select></label></div>
      ${block("Before it starts", "On screen while people arrive and you explain how it works.", "opening", "opening")}
      <div class="card small muted">Slides for injects are on the Timeline, with each inject.</div>
      ${block("At the end", "For the discussion afterwards.", "closing", "closing")}`;
  }

  function checks(){
    const f = B.found;
    if(!f){ check(); return `<div class="card empty">Checking…</div>`; }
    const items = list => `<ul class="b-list">${list.map(p => `<li><span style="min-width:0;overflow-wrap:anywhere">${esc(p.text)}</span><span class="spacer"></span><button class="btn sm" data-act="b-goto" data-k="${p.step}" data-id="${esc(p.inject||"")}">Go to it</button></li>`).join("")}</ul>`;
    return `<div class="card"><h2>${f.problems.length ? "To finish first" : "Nothing is missing"}</h2>
        ${f.problems.length ? items(f.problems) : `<p style="margin:0">${B.draft ? "Choose “Finish and make available” to add it to the exercises you can select." : "It's on the Exercises tab, ready to select."}</p>`}</div>
      ${f.advice.length ? `<div class="card"><h2>Suggestions</h2><p class="small muted" style="margin-top:0">These don't stop you using it.</p>${items(f.advice)}</div>` : ""}
      <div class="card small muted">Before using it with people, turn on Rehearsal mode in Settings and run it once.</div>`;
  }

  /* ------------------------------------------------ edits */
  function setRoles(list, role, on){
    if(role === "all") return on ? ["all"] : [];
    const out = list.filter(r => r !== role && r !== "all");
    return on ? B.ex.roles.filter(r => out.includes(r) || r === role).concat(out.filter(r => !B.ex.roles.includes(r))) : out;
  }
  const put = (o, k, v) => { if(v === "" || v == null || v === false || (Array.isArray(v) && !v.length)) delete o[k]; else o[k] = v; };
  /* typing changes the exercise at once; what changes the form's shape is redrawn when the field is left */
  function edit(t, done){
    const [what, ...rest] = t.dataset.b.split("."), v = t.type === "checkbox" ? t.checked : t.value;
    if(t.type === "checkbox" && !done) return;        // the change event follows
    let redraw = false;
    if(what === "ex"){
      B.ex[rest[0]] = rest[0] === "duration_min" ? +v || 0 : v;
      if(rest[0] === "title") document.getElementById("bTitle").textContent = v || "Untitled";
    } else if(what === "site") B.ex.sites = v ? [...(B.ex.sites||[]), t.value] : B.ex.sites.filter(h => h !== t.value);
    else if(what === "deck") B.deck[rest[0]] = v;
    else if(what === "role"){
      if(!done) return touched();
      const n = +rest[0], old = B.ex.roles[n], name = v.replace(/[\\/:*?"<>|]/g, " ").replace(/\s+/g, " ").trim();
      if(name === old) return;
      if(!name || name.toLowerCase() === "all" || B.ex.roles.some((r,m) => m !== n && r.toLowerCase() === name.toLowerCase())){ if(name) toast("Give each role its own name", true); redraw = true; }
      else {
        B.ex.roles[n] = name; redraw = true;
        for(const i of B.ex.injects) for(const k of ["to_roles","drop_roles"]) if(i[k]) i[k] = i[k].map(r => r === old ? name : r);
      }
    } else if(what === "who"){
      const f = rest.pop(), p = B.ex.personas[rest.join(".")];
      if(f === "reporter") put(p, "reporter", v);
      else if(f === "email") p.email = stored(v);
      else {
        p.name = v;
        if(done && !p.email && v.trim()){ p.email = (v.replace(/\(.*/, "").normalize("NFKD").toLowerCase().replace(/[^a-z0-9]+/g, ".").replace(/^\.+|\.+$/g, "") || "someone") + "@{domain}"; redraw = true; }
      }
    } else if(what === "inj") redraw = editInject(B.ex.injects[+rest[0]], rest.slice(1), t, v, done);
    else {
      const s = what === "show" ? B.shows[rest[0]] : B[what][+rest[0]];
      if(["notes","image_file"].includes(rest[1])) put(s, rest[1], v); else s[rest[1]] = v;
    }
    B.found = null; touched();
    if(redraw && (t.type === "checkbox" || t.tagName === "SELECT")) draw();
    else if(redraw){ redrawAfter = true; if(!pressing) setTimeout(redrawNow); }
  }
  // Leaving a field: redrawing at once would replace what the person is moving to, before the click or the cursor reaches it
  let pressing = false, redrawAfter = false;
  document.addEventListener("pointerdown", () => { pressing = true; }, true);
  for(const up of ["pointerup", "pointercancel"]) document.addEventListener(up, () => { pressing = false; setTimeout(redrawNow); }, true);
  function redrawNow(){ if(redrawAfter && !pressing){ redrawAfter = false; if(S.tab === "exercises") draw(); } }
  function editInject(i, [k, a, b], t, v, done){
    if(k === "title" || k === "subject" || k === "body" || k === "notes" || k === "from"){
      if(k === "title") i.title = v; else put(i, k, v);
      if(k === "subject" || k === "body") i._email = true;      // clearing both keeps the form open
      return false;
    }
    if((k === "social" || k === "news") && !["site","category"].includes(b)){ i[k][a][b] = ["likes","shares"].includes(b) ? Math.max(0, +v || 0) : v; return false; }
    if(!done) return false;
    if(k === "social" || k === "news") i[k][a][b] = v;
    if(k === "at_min"){ i.at_min = Math.max(0, +v || 0); return true; }
    if(k === "when") i.at_min = v === "manual" ? null : lastTime();
    if(k === "hold") put(i, "hold", v);
    if(k === "priority") put(i, "priority", v ? "high" : "");
    if(k === "to_roles") i.to_roles = setRoles(i.to_roles, t.value, v);
    if(k === "drop_roles") i.drop_roles = setRoles(i.drop_roles, t.value, v);
    if(k === "samedrop") { if(v) delete i.drop_roles; else i.drop_roles = [...i.to_roles]; }
    if(k === "attachments") put(i, k, v ? [...(i.attachments||[]), t.value] : i.attachments.filter(f => f !== t.value));
    if(k === "drop") { put(i, k, v ? [...(i.drop||[]), {file:t.value}] : i.drop.filter(d => d.file !== t.value)); i._files = true; }
    if(k === "web"){ if(b === "page") put(i.web[a], b, v); else i.web[a][b] = v; if(b === "action" && !["deface","outage"].includes(v)) delete i.web[a].page; }
    if(k === "autoslide"){ const s = B.shows[i.id]; Object.assign(s, autoSlide(i)); put(s, "auto", v); }
    if(k === "part"){
      if(a === "slide"){ if(v) B.shows[i.id] = {id:i.id, ...autoSlide(i), layout:"bullets", auto:true}; else if(sure(!B.shows[i.id].auto, "Remove this slide's text?")) delete B.shows[i.id]; }
      if(a === "email"){ if(v) i._email = true; else if(sure(i.subject || i.body, "Remove this email?")) for(const x of ["_email","subject","body","from","to","priority","attachments"]) delete i[x]; }
      if(a === "files"){ if(v) i._files = true; else for(const x of ["_files","drop","drop_roles"]) delete i[x]; }
      if(PUBLIC[a]){ if(v) i[a] = [PUBLIC[a]()]; else if(sure(i[a]?.some(x => x.text || x.title || x.body), a === "news" ? "Remove these stories?" : "Remove these posts?")) delete i[a]; }
      if(a === "web"){ if(v) i.web = [{site:"", action:"deface"}]; else delete i.web; }
    }
    return true;
  }
  const PUBLIC = {social: () => ({site:"why", name:"", text:""}), news: () => ({title:"", category:"National", summary:"", body:""})};
  const sure = (needed, question) => !needed || confirm(question);
  const lastTime = () => { const t = B.ex.injects.map(i => i.at_min).filter(m => m != null); return t.length ? Math.max(...t) + 10 : 0; };
  function newId(prefix, taken){ for(let n = 1; ; n++){ const id = prefix + String(n).padStart(2, "0"); if(!taken.includes(id)) return id; } }
  const slideIds = () => [...B.opening, ...B.closing].map(s => s.id);
  function addInject(i){ B.ex.injects.push(i); B.open = i.id; B.found = null; touched(); draw(); view().querySelector(`[data-b="inj.${B.ex.injects.length-1}.title"]`)?.focus(); }

  /* ------------------------------------------------ files */
  async function send(url, file){
    const r = await fetch(url, {method:"POST", credentials:"same-origin", headers:{"Content-Type":"application/octet-stream", "X-Ripple":"1"}, body:file});
    if(r.status === 401){ showLogin(); throw new Error("Signed out"); }
    const j = await r.json().catch(() => ({}));
    if(!r.ok) throw new Error(j.error || (r.status === 413 ? "That file is too big." : "The upload didn't work. Try again."));
    return j;
  }
  function choose(accept, many){
    return new Promise(done => { const f = document.createElement("input"); f.type = "file"; f.accept = accept; f.multiple = many; f.onchange = () => done([...f.files]); f.click(); });
  }
  async function upload(list, into){
    const b = B, added = [];
    toast(list.length > 1 ? `Uploading ${list.length} files…` : `Uploading ${list[0].name}…`);
    for(const f of list){
      if(f.size > b.limits.files){ toast(`${f.name} is too big. One exercise can hold ${size(b.limits.files)} of files.`, true); continue; }
      if(b.files.some(x => x.path === "files/" + f.name) && !confirm(`Replace the ${f.name} that's already here?`)) continue;
      try{ const r = await send(`api/builder/upload?id=${encodeURIComponent(b.id)}&name=${encodeURIComponent(f.name)}`, f); b.files = r.files; added.push(r.path); }
      catch(e){ toast(`${f.name}: ${e.message}`, true); }
    }
    if(into && added.length){
      const [, n, k] = into.split("."), i = b.ex.injects[+n];
      if(k === "drop") i.drop = [...(i.drop||[]).filter(d => !added.includes(d.file)), ...added.map(file => ({file}))];
      else i[k] = [...new Set([...(i[k]||[]), ...added])];
      if(B === b) touched();
    }
    b.found = null;
    if(added.length) toast(added.length === 1 ? base(added[0]) + " added" : added.length + " files added");
    if(B === b && S.tab === "exercises") draw();
  }

  /* ------------------------------------------------ creating */
  function newModal(copyOf){
    const from = copyOf && S.st.exercises.find(e => e.id === copyOf);
    openModal(`<h3>${from ? "Copy " + esc(from.title) : "Create an exercise"}</h3>
      <form id="bNew" data-from="${esc(copyOf||"")}">
      <label class="f"><span>Name</span><input type="text" id="bnTitle" maxlength="120" required value="${from ? esc("My " + from.title) : ""}" placeholder="For example: The Missing Laptop"></label>
      ${from ? `<p class="small muted">You'll get your own copy of everything in it. The original stays as it is.</p>` : `
      <div class="b-two"><label class="f"><span>Sector (optional)</span><input type="text" id="bnSector" list="bnS" maxlength="60" value="${esc(S.st.config.sector||"")}"></label>
      <label class="f"><span>Type of incident (optional)</span><input type="text" id="bnType" list="bnT" maxlength="60" placeholder="For example: Ransomware"></label></div>
      <datalist id="bnS">${known("sector").map(s => `<option value="${esc(s)}">`).join("")}</datalist><datalist id="bnT">${known("incident_type").map(s => `<option value="${esc(s)}">`).join("")}</datalist>
      <div class="steps"><label><input type="radio" name="bnStart" value="framework" checked><div><b>Start from a framework</b><div class="small muted">Two hours of incident coordination, public messages and media pressure, already written. You fill in what goes wrong.</div></div></label>
        <label><input type="radio" name="bnStart" value="blank"><div><b>Start empty</b><div class="small muted">Write everything yourself.</div></div></label></div>
      <label class="f" id="bnOrgWrap"><span>The made-up organisation in the story</span><input type="text" id="bnOrg" maxlength="80" placeholder="For example: Tidewell Homewares"></label>
      <p class="small muted">To start from an exercise you already have, use “Copy and edit” on its card.</p>`}
      <div class="row"><span class="spacer"></span><button type="button" class="btn ghost" data-act="close">Cancel</button><button class="btn primary">${from ? "Make a copy" : "Create"}</button></div></form>`);
    document.getElementById("bnTitle").select();
  }
  document.addEventListener("submit", async e => {
    if(e.target.id !== "bNew") return;
    e.preventDefault();
    const val = id => document.getElementById(id)?.value || "", from = e.target.dataset.from, b = e.target.querySelector(".primary");
    b.disabled = true;
    try{
      const r = await api("/api/builder/create", {title:val("bnTitle"), sector:val("bnSector"), incident_type:val("bnType"), organisation:val("bnOrg"),
        from, start: from ? "copy" : e.target.querySelector("[name=bnStart]:checked").value});
      closeModal(); await poll(true); await open(r.id);
    }catch(err){ toast(err.message, true); b.disabled = false; }
  });

  /* ------------------------------------------------ events */
  document.addEventListener("click", async e => {
    const el = e.target.closest('[data-act^="b-"]'); if(!el) return;
    const n = +el.dataset.n, a = el.dataset.act;
    if(a === "b-new" || a === "b-copy" || a === "b-edit" || a === "b-import"){
      if(a === "b-new") return newModal();
      if(a === "b-copy") return newModal(el.dataset.id);
      if(a === "b-edit") return open(el.dataset.id);
      const [f] = await choose(".zip", false); if(!f) return;
      toast(`Adding ${f.name}…`);
      try{ const r = await send("api/builder/import", f); S.exFilter = {sector:"", incident_type:""}; await poll(true); toast(r.draft ? `${r.title} was added as a draft, because something is missing` : `${r.title} was added`, r.draft); }
      catch(err){ toast(err.message, true); }
      return;
    }
    if(!B) return;
    const changed = () => { B.found = null; touched(); draw(); };
    switch(a){
      case "b-close": close(); break;
      case "b-save": save(!B.draft); break;
      case "b-ready": save(true); break;
      case "b-step": B.step = el.dataset.k; if(B.step === "check") B.found = null; draw(); window.scrollTo(0, 0); break;
      case "b-goto": B.step = el.dataset.k; B.open = el.dataset.id || null; draw();
        if(B.open) view().querySelector(`.inj-head[data-id="${CSS.escape(B.open)}"]`)?.scrollIntoView({block:"center"}); else window.scrollTo(0, 0); break;
      case "b-delete":
        if(!confirm(`Delete “${B.ex.title}” and its files? This can't be undone. To keep a copy, cancel, close it and choose “Save to a file” first.`)) return;
        try{ await api("/api/builder/delete", {id:B.id}); B = null; drawn = false; toast("Exercise deleted"); await poll(true); }catch(err){ toast(err.message, true); } break;
      case "b-role-add": B.ex.roles.push(newRole()); changed(); { const f = view().querySelector(`[data-b="role.${B.ex.roles.length-1}"]`); f.focus(); f.select(); } break;
      case "b-role-del": {
        const r = B.ex.roles[n], used = B.ex.injects.filter(i => i.to_roles.includes(r) || i.drop_roles?.includes(r)).length;
        if(used && !confirm(`${r} gets ${used} inject${used>1?"s":""}. Remove it from those too?`)) return;
        B.ex.roles.splice(n, 1);
        for(const i of B.ex.injects) for(const k of ["to_roles","drop_roles"]) if(i[k]) i[k] = i[k].filter(x => x !== r);
        changed(); break; }
      case "b-who-add": { const k = newId("p", Object.keys(B.ex.personas)); B.ex.personas[k] = {name:"", email:""}; changed(); view().querySelector(`[data-b="who.${k}.name"]`).focus(); break; }
      case "b-who-del": {
        const k = el.dataset.k, used = B.ex.injects.filter(i => i.from === k);
        if(used.length && !confirm(`They send ${used.length} inject${used.length>1?"s":""}, which will come from Exercise Control instead. Remove them?`)) return;
        used.forEach(i => delete i.from); delete B.ex.personas[k]; changed(); break; }
      case "b-inj": B.open = B.open === el.dataset.id ? null : el.dataset.id; draw(); break;
      case "b-inj-add": { const id = newId("I", [...B.ex.injects.map(i => i.id), ...slideIds()]); B.shows[id] = {id, title:"", body:"", layout:"bullets", auto:true};
        addInject({id, title:"", at_min:lastTime(), to_roles:[], _email:true}); break; }
      case "b-inj-copy": {
        const old = B.ex.injects[n], id = newId("I", [...B.ex.injects.map(i => i.id), ...slideIds()]), copy = JSON.parse(JSON.stringify(old));
        if(B.shows[old.id]) B.shows[id] = {...B.shows[old.id], id};
        addInject({...copy, id, title:"Copy of " + old.title}); break; }
      case "b-inj-del":
        if(!confirm(`Delete “${B.ex.injects[n].title || "this inject"}”?`)) return;
        delete B.shows[B.ex.injects[n].id]; B.ex.injects.splice(n, 1); B.open = null; changed(); break;
      case "b-pub-add": B.ex.injects[n][el.dataset.k].push(PUBLIC[el.dataset.k]()); changed(); break;
      case "b-pub-del": { const i = B.ex.injects[n], k = el.dataset.k; i[k].splice(+el.dataset.m, 1); if(!i[k].length) delete i[k]; changed(); break; }
      case "b-web-add": B.ex.injects[n].web.push({site:"", action:"deface"}); changed(); break;
      case "b-web-del": B.ex.injects[n].web.splice(+el.dataset.m, 1); changed(); break;
      case "b-slide-add": B[el.dataset.list].push({id:newId("s", [...slideIds(), ...B.ex.injects.map(i => i.id)]), title:"New slide", body:"", layout:"bullets"}); changed(); break;
      case "b-slide-del": if(confirm("Remove this slide?")){ B[el.dataset.list].splice(n, 1); changed(); } break;
      case "b-upload": { const into = el.dataset.into, list = await choose("", true); if(list.length) upload(list, into); break; }
      case "b-file-del": {
        const f = el.dataset.f, used = usedBy(f);
        if(!confirm(used.length ? `${base(f)} is used in ${used.join(", ")}. Delete it anyway?` : `Delete ${base(f)}?`)) return;
        try{ B.files = (await api("/api/builder/remove-file", {id:B.id, path:f})).files; B.found = null; draw(); }catch(err){ toast(err.message, true); } break; }
    }
  });
  const newRole = () => { let n = B.ex.roles.length + 1; while(B.ex.roles.includes("Role " + n)) n++; return "Role " + n; };
  document.addEventListener("input", e => { if(B && e.target.dataset.b) edit(e.target, false); });
  document.addEventListener("change", e => {
    if(B && e.target.dataset.b) edit(e.target, true);
    if(e.target.name === "bnStart") document.getElementById("bnOrgWrap").classList.toggle("hidden", e.target.value !== "framework");
  });
  document.addEventListener("keydown", e => { if((e.key === "Enter" || e.key === " ") && e.target.matches?.('[data-act="b-inj"]')){ e.preventDefault(); e.target.click(); } });
  const overDrop = e => B && B.step === "files" && !B.running && e.target.closest?.("#bDrop");
  document.addEventListener("dragover", e => { if(overDrop(e)){ e.preventDefault(); document.getElementById("bDrop").classList.add("over"); } });
  document.addEventListener("dragleave", e => { if(overDrop(e)) document.getElementById("bDrop").classList.remove("over"); });
  document.addEventListener("drop", e => { if(overDrop(e)){ e.preventDefault(); if(e.dataTransfer.files.length) upload([...e.dataTransfer.files]); } });

  return {isOpen: () => !!B, unsaved: () => !!B?.dirty, show};
})();
