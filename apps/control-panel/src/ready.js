"use strict";
/* "Ready to start?" on the Run tab: tries everything an exercise needs, and says what to fix. The checks are in ready_check.py. Uses the helpers in ui.html. */
const Ready = (() => {
  // Each finding can name one button
  const FIX = {
    restart: () => S.st.config.setup_command ? `<button class="btn sm" data-act="power" data-do="restart">Restart the server</button>` : "",
    router: () => `<button class="btn sm" data-act="router-steps">Show me the router steps</button>`,
    login: () => `<button class="btn sm" data-act="login-change">Change it</button>`,
    clock: () => S.st.config.setup_command ? `<button class="btn sm" data-act="clock-set">Set it from this device</button>` : "",
    mail: () => again("mail", "Set up the mailboxes again"),
    teams: () => again("teams", "Try again"),
    sites: () => again("sites", "Put them back"),
    slides: () => again("slides", "Show the first slide"),
    reset: () => tab("reset", "Go to Reset"), settings: () => tab("settings", "Go to Settings"), exercises: () => tab("exercises", "Go to Exercises"),
    websites: () => tab("websites", "Go to Websites"), participants: () => tab("participants", "Go to Participants"),
  };
  const again = (fix, label) => `<button class="btn sm" data-act="rc-fix" data-fix="${fix}">${label}</button>`;
  const tab = (to, label) => `<button class="btn sm" data-tab-go="${to}">${label}</button>`;
  const MARK = {ok:"✓", warn:"!", problem:"✕", busy:"…", waiting:"", skipped:"–"};
  const SAY = {ok:"Working", warn:"Look at this", problem:"Needs fixing", busy:"Checking", waiting:"Waiting", skipped:"Not checked"};

  function part(p, busy){
    const words = p.status === "busy" ? (p.id === "exercise" && S.st.team_setup.status === "working" ? "Waiting for the websites to be made…" : p.id === "email" ? "Sending a test message to every mailbox…" : "Checking…")
      : p.status === "waiting" ? "" : p.status === "skipped" ? (S.st.dry_run ? "Not checked in rehearsal mode." : "Nothing to check.") : "";
    return `<div class="rc-part rc-${p.status}"><b role="img" aria-label="${SAY[p.status]}">${MARK[p.status]}</b><b>${esc(p.label)}</b><div class="rc-said">${words}${p.found.map(f =>
      `<div class="rc-find"><div>${f.status === "ok" || !f.help ? esc(f.text) : `<b>${esc(f.text)}</b> ${esc(f.help)}`}</div>${!busy && f.fix ? FIX[f.fix]() : ""}</div>`).join("")}</div></div>`;
  }
  // What the server can't see for itself
  function yourself(){
    const c = S.st.config, home = c.nginx_panel_vhost || "ripple.rpl";
    return `<h2 style="margin:18px 0 6px">Only you can check these</h2><ul class="small" style="margin:0;padding-left:20px;display:grid;gap:6px">
      <li>Join a phone to ${c.wifi_name ? `the Wi-Fi, <b>${esc(c.wifi_name)}</b>,` : "the participants' network"} and open <b>http://${esc(home)}</b>. If it doesn't load, the router needs setting up. <a href="#" data-act="router-steps">Show me how</a></li>
      ${S.st.slides_ready ? `<li>Open <b>http://${esc(home)}/audience</b> on the projector or big screen.</li>` : ""}
      <li>Print the <a href="#" data-tab-go="sheets">team sheets</a>${c.sheets_url ? ", or let teams open them on their own screens" : ""}.</li></ul>`;
  }
  function card(){
    const st = S.st, r = st.ready_check;
    if(["running","paused"].includes(st.clock.status)) return "";
    const found = r ? r.parts.flatMap(p => p.found) : [], n = s => found.filter(f => f.status === s).length, bad = n("problem"), look = n("warn");
    const count = (x, one, many) => `${x} ${x === 1 ? one : many}`;
    const said = !r ? "Tries the emails, websites, shared files and slides, and says what to fix. It takes about a minute."
      : r.busy ? "Checking. You can carry on, but don't start the exercise until it's finished."
      : r.stale ? "Something has changed since this check. Check again."
      : bad ? `${count(bad, "thing needs", "things need")} fixing before you start.` : look ? `Nothing is broken. ${count(look, "thing", "things")} to look at.` : "Everything works.";
    const time = r && !r.busy ? ` <span class="muted">Checked ${new Date(r.at*1000).toLocaleString([], {weekday:"long", hour:"numeric", minute:"2-digit"})}.</span>` : "";
    return `<div class="card" id="readyCard"><div class="row"><div style="flex:1;min-width:240px"><b style="font-size:17px">Ready to start?</b>
        <div class="small" role="status">${said}${time}</div></div>
        <button class="btn ${r ? "" : "primary"}" data-act="rc-start" ${r?.busy ? "disabled" : ""}>${r?.busy ? "Checking…" : r ? "Check again" : "Check everything"}</button></div>
      ${r ? `<div class="rc-parts" ${r.stale ? 'style="opacity:.6"' : ""}>${r.parts.map(p => part(p, r.busy)).join("")}</div>${r.busy ? "" : yourself()}` : ""}</div>`;
  }
  document.addEventListener("click", async e => {
    const el = e.target.closest('[data-act^="rc-"]');
    if(!el) return;
    el.disabled = true;
    if(!await act("/api/ready", {time: Date.now()/1000, fix: el.dataset.fix})) el.disabled = false;
  });
  return {card};
})();
