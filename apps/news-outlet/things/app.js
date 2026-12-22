/* "things" — dependency-free news site client. Runs fully offline. */
(function () {
  "use strict";

  var API_BASE = "api"; // relative, so it works at a docroot or a subfolder

  async function req(method, path, body) {
    var opts = { method: method, headers: {}, credentials: "same-origin" };
    if (body !== undefined) {
      opts.headers["Content-Type"] = "application/json";
      opts.body = JSON.stringify(body);
    }
    var res = await fetch(API_BASE + path, opts);
    var data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) throw new Error((data && data.error) || ("request failed (" + res.status + ")"));
    return data;
  }
  async function upload(file) {
    var fd = new FormData();
    fd.append("file", file);
    var res = await fetch(API_BASE + "/upload", { method: "POST", body: fd, credentials: "same-origin" });
    var data = null;
    try { data = await res.json(); } catch (e) { data = null; }
    if (!res.ok) throw new Error((data && data.error) || ("upload failed (" + res.status + ")"));
    return data;
  }

  var API = {
    config: function () { return req("GET", "/config"); },
    home: function () { return req("GET", "/home"); },
    articles: function (cat, q) {
      var p = "/articles?limit=40";
      if (cat) p += "&category=" + encodeURIComponent(cat);
      if (q) p += "&q=" + encodeURIComponent(q);
      return req("GET", p);
    },
    article: function (slug) { return req("GET", "/article/" + encodeURIComponent(slug)); },
    quizzes: function () { return req("GET", "/quizzes"); },
    quiz: function (id) { return req("GET", "/quiz/" + id); },
    login: function (u, p) { return req("POST", "/admin/login", { username: u, password: p }); },
    logout: function () { return req("POST", "/admin/logout"); },
    adminArticles: function () { return req("GET", "/admin/articles"); },
    saveArticle: function (id, a) { return req("POST", "/admin/article" + (id ? "/" + id : ""), a); },
    deleteArticle: function (id) { return req("POST", "/admin/article/" + id + "/delete"); },
    adminQuizzes: function () { return req("GET", "/admin/quizzes"); },
    saveQuiz: function (id, qz) { return req("POST", "/admin/quiz" + (id ? "/" + id : ""), qz); },
    deleteQuiz: function (id) { return req("POST", "/admin/quiz/" + id + "/delete"); },
    upload: upload,
  };

  // ---- helpers ----
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
  function fmtDate(ts) {
    var d = new Date(ts * 1000);
    var months = ["Jan","Feb","Mar","Apr","May","Jun","Jul","Aug","Sep","Oct","Nov","Dec"];
    var h = d.getHours(), m = d.getMinutes();
    var ap = h >= 12 ? "pm" : "am"; var h12 = h % 12; if (h12 === 0) h12 = 12;
    var mm = m < 10 ? "0" + m : "" + m;
    return h12 + ":" + mm + ap + ", " + d.getDate() + " " + months[d.getMonth()] + " " + d.getFullYear();
  }
  function bodyHTML(body) {
    return String(body || "").split(/\n{2,}/).map(function (p) {
      return "<p>" + esc(p).replace(/\n/g, "<br>") + "</p>";
    }).join("");
  }
  function heroImg(image, cls) {
    if (!image) return "";
    return '<img class="' + (cls || "") + '" src="' + esc(image) + '" alt="">';
  }
  function catColor(cat) {
    var m = {
      "National": "#b3261e", "World": "#1f6feb", "Politics": "#6f42c1", "Business": "#0a7d33",
      "Sport": "#e8590c", "Entertainment": "#d6336c", "Technology": "#0b7285", "Life & Style": "#087f5b"
    };
    return m[cat] || "#b3261e";
  }
  var state = { cfg: null };
  var app = function () { return document.getElementById("app"); };
  function go(hash) { if (location.hash === hash) route(); else location.hash = hash; }

  // ---- chrome (masthead + nav + footer) ----
  function chrome(activeCat, inner) {
    var cats = state.cfg.categories.map(function (c) {
      var active = c === activeCat ? ' class="active"' : "";
      return '<a' + active + ' href="#/section/' + encodeURIComponent(c) + '">' + esc(c) + "</a>";
    }).join("");
    return (
      '<header class="masthead">' +
        '<div class="bar">' +
          '<a class="logo" href="#/">' + esc(state.cfg.name) + '</a>' +
          '<div class="tagline">' + esc(state.cfg.tagline) + '</div>' +
          '<div class="spacer"></div>' +
          '<input id="q" class="search" placeholder="Search things...">' +
        '</div>' +
        '<nav class="nav"><a href="#/"' + (activeCat ? "" : ' class="active"') + '>Home</a>' + cats +
          '<a href="#/quiz" class="quizlink">Things Quiz</a></nav>' +
      '</header>' +
      '<main class="wrap">' + inner + '</main>' +
      '<footer class="foot"><div>' + esc(state.cfg.name) + ' — a training newsroom. Not a real news service.</div>' +
        '<a href="#/admin">' + (state.cfg.admin ? "Admin console" : "Admin") + '</a></footer>'
    );
  }
  function afterChrome(activeCat) {
    var q = document.getElementById("q");
    if (q) q.addEventListener("keydown", function (e) {
      if (e.key === "Enter" && q.value.trim()) go("#/search/" + encodeURIComponent(q.value.trim()));
    });
  }

  function card(a, opts) {
    opts = opts || {};
    var img = a.image
      ? '<div class="thumb">' + heroImg(a.image) + "</div>"
      : '<div class="thumb ph" style="background:' + catColor(a.category) + '"></div>';
    return (
      '<a class="card ' + (opts.big ? "big" : "") + '" href="#/article/' + encodeURIComponent(a.slug) + '">' +
        img +
        '<div class="ct">' +
          '<span class="kicker" style="color:' + catColor(a.category) + '">' + esc(a.category) + "</span>" +
          "<h3>" + esc(a.title) + "</h3>" +
          (opts.summary ? "<p>" + esc(a.summary) + "</p>" : "") +
          '<span class="by">' + esc(a.byline) + "</span>" +
        "</div>" +
      "</a>"
    );
  }

  // ---- views ----
  async function renderHome() {
    var d = await API.home();
    var lead = d.lead
      ? '<a class="lead" href="#/article/' + encodeURIComponent(d.lead.slug) + '">' +
          (d.lead.image ? '<div class="lead-img">' + heroImg(d.lead.image) + "</div>"
                        : '<div class="lead-img ph" style="background:' + catColor(d.lead.category) + '"></div>') +
          '<div class="lead-ct"><span class="kicker" style="color:' + catColor(d.lead.category) + '">' +
            esc(d.lead.category) + "</span><h1>" + esc(d.lead.title) + "</h1><p>" + esc(d.lead.summary) +
            '</p><span class="by">' + esc(d.lead.byline) + "</span></div></a>"
      : "";
    var top = d.top.length
      ? '<div class="grid top">' + d.top.slice(0, 6).map(function (a) { return card(a, { summary: true }); }).join("") + "</div>"
      : "";
    var quiz = d.latest_quiz
      ? '<a class="quizcard" href="#/quiz/' + d.latest_quiz.id + '">' +
          "<div><span class=\"qk\">TAKE THE QUIZ</span><h2>" + esc(d.latest_quiz.title) + "</h2>" +
          "<p>" + d.latest_quiz.question_count + " questions to test yourself. Think you can get 10 out of 10?</p></div>" +
          '<span class="qgo">Start quiz &rarr;</span></a>'
      : "";
    var sections = d.by_category.map(function (s) {
      return (
        '<section class="sec"><h2 class="sec-h" style="border-color:' + catColor(s.category) + '">' +
          '<a href="#/section/' + encodeURIComponent(s.category) + '">' + esc(s.category) + "</a></h2>" +
          '<div class="grid">' + s.articles.map(function (a) { return card(a, { summary: true }); }).join("") + "</div>" +
        "</section>"
      );
    }).join("");
    app().innerHTML = chrome(null, lead + top + quiz + sections);
    afterChrome(null);
  }

  async function renderSection(cat) {
    var list = await API.articles(cat, null);
    var body = list.length
      ? '<div class="grid">' + list.map(function (a) { return card(a, { summary: true }); }).join("") + "</div>"
      : '<div class="empty">No stories in this section yet.</div>';
    app().innerHTML = chrome(cat, '<h1 class="page-h" style="border-color:' + catColor(cat) + '">' + esc(cat) + "</h1>" + body);
    afterChrome(cat);
  }

  async function renderSearch(q) {
    var list = await API.articles(null, q);
    var body = list.length
      ? '<div class="grid">' + list.map(function (a) { return card(a, { summary: true }); }).join("") + "</div>"
      : '<div class="empty">No stories match &ldquo;' + esc(q) + "&rdquo;.</div>";
    app().innerHTML = chrome(null, '<h1 class="page-h">Search: ' + esc(q) + "</h1>" + body);
    afterChrome(null);
  }

  async function renderArticle(slug) {
    var d;
    try { d = await API.article(slug); }
    catch (e) { app().innerHTML = chrome(null, '<div class="empty">' + esc(e.message) + "</div>"); afterChrome(null); return; }
    var a = d.article;
    var related = d.related.length
      ? '<aside class="related"><h3>More ' + esc(a.category) + "</h3>" +
          d.related.map(function (r) { return card(r, {}); }).join("") + "</aside>"
      : "";
    var inner =
      '<article class="article">' +
        '<span class="kicker" style="color:' + catColor(a.category) + '">' + esc(a.category) + "</span>" +
        "<h1>" + esc(a.title) + "</h1>" +
        '<p class="standfirst">' + esc(a.summary) + "</p>" +
        '<div class="meta">' + esc(a.byline) + " &middot; " + fmtDate(a.created_at) +
          (a.published ? "" : ' &middot; <span class="draft">DRAFT</span>') + "</div>" +
        (a.image ? '<figure class="hero">' + heroImg(a.image) + "</figure>" : "") +
        '<div class="body">' + bodyHTML(a.body) + "</div>" +
      "</article>" + related;
    app().innerHTML = chrome(a.category, '<a class="back" href="#/">&larr; Home</a>' + inner);
    afterChrome(a.category);
  }

  // ---- quiz ----
  async function renderQuizList() {
    var list = await API.quizzes();
    if (list.length === 1) { go("#/quiz/" + list[0].id); return; }
    var body = list.length
      ? list.map(function (q) {
          return '<a class="quizcard" href="#/quiz/' + q.id + '"><div><span class="qk">QUIZ</span><h2>' +
            esc(q.title) + "</h2><p>" + q.question_count + ' questions</p></div><span class="qgo">Start &rarr;</span></a>';
        }).join("")
      : '<div class="empty">No quizzes yet.</div>';
    app().innerHTML = chrome(null, '<h1 class="page-h quiz-h">The Things Quiz</h1>' + body);
    afterChrome(null);
  }

  async function renderQuiz(id) {
    var quiz = await API.quiz(id);
    var qs = quiz.questions;
    var idx = 0, score = 0, answered = false;
    app().innerHTML = chrome(null, '<div class="quizbox"><div id="quizinner"></div></div>');
    afterChrome(null);
    var box = document.getElementById("quizinner");

    function draw() {
      if (idx >= qs.length) { drawResult(); return; }
      var q = qs[idx];
      answered = false;
      box.innerHTML =
        '<div class="quiz-top"><span class="qprog">Question ' + (idx + 1) + " of " + qs.length +
          '</span><span class="qscore">Score: ' + score + "</span></div>" +
        '<h2 class="quiz-q">' + esc(q.question) + "</h2>" +
        '<div class="quiz-opts">' + q.options.map(function (o, i) {
          return '<button class="opt" data-i="' + i + '">' + esc(o) + "</button>";
        }).join("") + "</div>" +
        '<div class="quiz-exp" id="exp" hidden></div>' +
        '<div class="quiz-nav"><button id="next" hidden>' +
          (idx === qs.length - 1 ? "See results" : "Next question") + " &rarr;</button></div>";
      var opts = box.querySelectorAll(".opt");
      opts.forEach(function (btn) {
        btn.addEventListener("click", function () {
          if (answered) return;
          answered = true;
          var chosen = parseInt(btn.dataset.i, 10);
          opts.forEach(function (b, i) {
            b.disabled = true;
            if (i === q.correct) b.classList.add("correct");
            if (i === chosen && chosen !== q.correct) b.classList.add("wrong");
          });
          if (chosen === q.correct) score++;
          var exp = document.getElementById("exp");
          exp.hidden = false;
          exp.innerHTML = (chosen === q.correct ? '<b class="ok">Correct!</b> ' : '<b class="no">Not quite.</b> ') +
            (q.explanation ? esc(q.explanation) : "");
          var next = document.getElementById("next");
          next.hidden = false;
        });
      });
      var next = document.getElementById("next");
      next.addEventListener("click", function () { idx++; draw(); });
    }
    function drawResult() {
      var pct = Math.round((score / qs.length) * 100);
      var msg = pct >= 90 ? "Outstanding! Are you a secret quizmaster?"
        : pct >= 70 ? "Great effort — very sharp."
        : pct >= 40 ? "Not bad. Room to brush up!"
        : "Everyone starts somewhere — give it another go!";
      box.innerHTML =
        '<div class="quiz-result"><span class="qk">' + esc(quiz.title) + "</span>" +
          "<div class=\"big-score\">" + score + " / " + qs.length + "</div>" +
          "<p>" + msg + "</p>" +
          '<div class="quiz-nav"><button id="again">Play again</button> ' +
          '<a class="btnlink" href="#/">Back to home</a></div></div>';
      document.getElementById("again").addEventListener("click", function () {
        idx = 0; score = 0; draw();
      });
    }
    draw();
  }

  // ---- admin ----
  async function renderAdmin() {
    var me = state.cfg.admin;
    if (!me) { renderAdminLogin(); return; }
    var mode = (location.hash.split("/")[2]) || "dash";
    if (mode === "article") { renderArticleEditor(location.hash.split("/")[3]); return; }
    if (mode === "quiz") { renderQuizEditor(location.hash.split("/")[3]); return; }
    renderAdminDash();
  }

  function renderAdminLogin() {
    app().innerHTML = chrome(null,
      '<div class="adminwrap"><div class="admincard"><h1>Admin sign in</h1>' +
      '<p class="hint">Public visitors don\u2019t need an account. This is only for editors posting content.</p>' +
      '<input id="au" placeholder="Username" autocomplete="username">' +
      '<input id="ap" type="password" placeholder="Password" autocomplete="current-password">' +
      '<button id="ab" class="primary">Sign in</button><div class="err" id="ae"></div></div></div>');
    afterChrome(null);
    document.getElementById("ab").addEventListener("click", doLogin);
    document.getElementById("ap").addEventListener("keydown", function (e) { if (e.key === "Enter") doLogin(); });
    async function doLogin() {
      try {
        var r = await API.login(document.getElementById("au").value.trim(), document.getElementById("ap").value);
        state.cfg.admin = { username: r.username };
        go("#/admin");
      } catch (e) { document.getElementById("ae").textContent = e.message; }
    }
  }

  async function renderAdminDash() {
    var arts = await API.adminArticles();
    var quizzes = await API.adminQuizzes();
    var artRows = arts.map(function (a) {
      return '<tr><td><a href="#/article/' + encodeURIComponent(a.slug) + '">' + esc(a.title) + "</a>" +
        (a.published ? "" : ' <span class="draft">DRAFT</span>') + "</td>" +
        "<td>" + esc(a.category) + "</td><td>" + fmtDate(a.created_at) + "</td>" +
        '<td class="ra"><a href="#/admin/article/' + a.id + '">Edit</a> ' +
        '<button class="link del" data-del-art="' + a.id + '">Delete</button></td></tr>';
    }).join("");
    var quizRows = quizzes.map(function (q) {
      return "<tr><td>" + esc(q.title) + (q.published ? "" : ' <span class="draft">DRAFT</span>') + "</td>" +
        "<td>" + q.question_count + " questions</td>" +
        '<td class="ra"><a href="#/admin/quiz/' + q.id + '">Edit</a> ' +
        '<button class="link del" data-del-quiz="' + q.id + '">Delete</button></td></tr>';
    }).join("");
    app().innerHTML = chrome(null,
      '<div class="adminwrap"><div class="adminhead"><h1>Newsroom console</h1>' +
        '<div>Signed in as <b>' + esc(state.cfg.admin.username) + "</b> " +
        '<button id="logout" class="link">Sign out</button></div></div>' +
      '<div class="adminsec"><div class="adminsec-h"><h2>Articles</h2>' +
        '<a class="primary" href="#/admin/article/new">+ New article</a></div>' +
        '<table class="admintable"><thead><tr><th>Headline</th><th>Section</th><th>Published</th><th></th></tr></thead>' +
        "<tbody>" + (artRows || '<tr><td colspan="4" class="empty">No articles yet.</td></tr>') + "</tbody></table></div>" +
      '<div class="adminsec"><div class="adminsec-h"><h2>Quizzes</h2>' +
        '<a class="primary" href="#/admin/quiz/new">+ New quiz</a></div>' +
        '<table class="admintable"><thead><tr><th>Title</th><th>Questions</th><th></th></tr></thead>' +
        "<tbody>" + (quizRows || '<tr><td colspan="3" class="empty">No quizzes yet.</td></tr>') + "</tbody></table></div>" +
      "</div>");
    afterChrome(null);
    document.getElementById("logout").addEventListener("click", async function () {
      await API.logout(); state.cfg.admin = null; go("#/");
    });
    app().querySelectorAll("[data-del-art]").forEach(function (b) {
      b.addEventListener("click", async function () {
        if (!confirm("Delete this article?")) return;
        await API.deleteArticle(b.dataset.delArt); renderAdminDash();
      });
    });
    app().querySelectorAll("[data-del-quiz]").forEach(function (b) {
      b.addEventListener("click", async function () {
        if (!confirm("Delete this quiz?")) return;
        await API.deleteQuiz(b.dataset.delQuiz); renderAdminDash();
      });
    });
  }

  async function renderArticleEditor(idOrNew) {
    var editing = idOrNew && idOrNew !== "new";
    var a = { title: "", category: state.cfg.categories[0], byline: "Things reporter",
              summary: "", body: "", image: null, published: true, id: null };
    if (editing) {
      var all = await API.adminArticles();
      var found = all.filter(function (x) { return String(x.id) === String(idOrNew); })[0];
      if (found) {
        var full = await API.article(found.slug);
        a = full.article;
      }
    }
    var catOpts = state.cfg.categories.map(function (c) {
      return '<option' + (c === a.category ? " selected" : "") + ">" + esc(c) + "</option>";
    }).join("");
    app().innerHTML = chrome(null,
      '<div class="adminwrap"><a class="back" href="#/admin">&larr; Console</a>' +
      "<h1>" + (editing ? "Edit article" : "New article") + "</h1>" +
      '<div class="form">' +
        '<label>Headline<input id="f_title" value="' + esc(a.title) + '"></label>' +
        '<div class="row2"><label>Section<select id="f_cat">' + catOpts + "</select></label>" +
        '<label>Byline<input id="f_byline" value="' + esc(a.byline) + '"></label></div>' +
        '<label>Standfirst (summary)<textarea id="f_summary" rows="2">' + esc(a.summary) + "</textarea></label>" +
        '<label>Body<textarea id="f_body" rows="12" placeholder="Write the story. Leave a blank line between paragraphs.">' + esc(a.body || "") + "</textarea></label>" +
        '<label>Hero image</label><div id="heromount"></div>' +
        '<label class="ck"><input type="checkbox" id="f_pub"' + (a.published ? " checked" : "") + "> Published</label>" +
        '<div class="formactions"><button id="save" class="primary">' + (editing ? "Save changes" : "Publish article") + "</button>" +
        '<a class="btnlink" href="#/admin">Cancel</a><span class="err" id="saveerr"></span></div>' +
      "</div></div>");
    afterChrome(null);
    var heroState = { image: a.image };
    var mount = document.getElementById("heromount");
    function drawHero() {
      mount.innerHTML = heroState.image
        ? '<div class="heroprev">' + heroImg(heroState.image) + '<button type="button" id="herox">Remove</button></div>'
        : '<button type="button" id="heropick" class="pickbtn">\uD83D\uDCF7 Upload hero image</button>';
      var pick = document.getElementById("heropick");
      if (pick) pick.addEventListener("click", function () {
        chooseImage(async function (f) {
          try { var up = await API.upload(f); heroState.image = up.url; drawHero(); }
          catch (e) { alert(e.message); }
        });
      });
      var x = document.getElementById("herox");
      if (x) x.addEventListener("click", function () { heroState.image = null; drawHero(); });
    }
    drawHero();
    document.getElementById("save").addEventListener("click", async function () {
      var payload = {
        title: document.getElementById("f_title").value.trim(),
        category: document.getElementById("f_cat").value,
        byline: document.getElementById("f_byline").value.trim(),
        summary: document.getElementById("f_summary").value.trim(),
        body: document.getElementById("f_body").value,
        image: heroState.image,
        published: document.getElementById("f_pub").checked,
      };
      try { await API.saveArticle(editing ? a.id : null, payload); go("#/admin"); }
      catch (e) { document.getElementById("saveerr").textContent = e.message; }
    });
  }

  async function renderQuizEditor(idOrNew) {
    var editing = idOrNew && idOrNew !== "new";
    var qz = { title: "Things Quiz", published: true, questions: [] };
    if (editing) { qz = await API.quiz(idOrNew); }
    if (!qz.questions.length) qz.questions = [blankQ()];
    function blankQ() { return { question: "", options: ["", "", "", ""], correct: 0, explanation: "" }; }

    app().innerHTML = chrome(null,
      '<div class="adminwrap"><a class="back" href="#/admin">&larr; Console</a>' +
      "<h1>" + (editing ? "Edit quiz" : "New quiz") + "</h1>" +
      '<div class="form"><label>Quiz title<input id="q_title" value="' + esc(qz.title) + '"></label>' +
      '<label class="ck"><input type="checkbox" id="q_pub"' + (qz.published ? " checked" : "") + "> Published</label>" +
      '<div id="qlist"></div>' +
      '<button id="addq" class="pickbtn">+ Add question</button>' +
      '<div class="formactions"><button id="qsave" class="primary">' + (editing ? "Save quiz" : "Create quiz") + "</button>" +
      '<a class="btnlink" href="#/admin">Cancel</a><span class="err" id="qerr"></span></div></div></div>');
    afterChrome(null);

    var list = document.getElementById("qlist");
    function drawList() {
      list.innerHTML = qz.questions.map(function (q, qi) {
        var opts = [0, 1, 2, 3].map(function (oi) {
          var val = q.options[oi] != null ? q.options[oi] : "";
          return '<div class="optrow"><input type="radio" name="correct' + qi + '" ' +
            (q.correct === oi ? "checked" : "") + ' data-correct="' + qi + "," + oi + '">' +
            '<input class="optin" data-opt="' + qi + "," + oi + '" value="' + esc(val) + '" placeholder="Option ' + (oi + 1) + '"></div>';
        }).join("");
        return '<div class="qedit"><div class="qedit-h"><b>Question ' + (qi + 1) + "</b>" +
          '<button type="button" class="link del" data-delq="' + qi + '">Remove</button></div>' +
          '<input class="qtext" data-qtext="' + qi + '" value="' + esc(q.question) + '" placeholder="Question text">' +
          '<div class="opts">' + opts + "</div>" +
          '<input class="qexp" data-qexp="' + qi + '" value="' + esc(q.explanation || "") + '" placeholder="Explanation (optional)"></div>';
      }).join("");
      // wire inputs
      list.querySelectorAll("[data-qtext]").forEach(function (el) {
        el.addEventListener("input", function () { qz.questions[+el.dataset.qtext].question = el.value; });
      });
      list.querySelectorAll("[data-qexp]").forEach(function (el) {
        el.addEventListener("input", function () { qz.questions[+el.dataset.qexp].explanation = el.value; });
      });
      list.querySelectorAll("[data-opt]").forEach(function (el) {
        el.addEventListener("input", function () {
          var p = el.dataset.opt.split(","); qz.questions[+p[0]].options[+p[1]] = el.value;
        });
      });
      list.querySelectorAll("[data-correct]").forEach(function (el) {
        el.addEventListener("change", function () {
          var p = el.dataset.correct.split(","); qz.questions[+p[0]].correct = +p[1];
        });
      });
      list.querySelectorAll("[data-delq]").forEach(function (el) {
        el.addEventListener("click", function () {
          qz.questions.splice(+el.dataset.delq, 1);
          if (!qz.questions.length) qz.questions = [blankQ()];
          drawList();
        });
      });
    }
    drawList();
    document.getElementById("addq").addEventListener("click", function () { qz.questions.push(blankQ()); drawList(); });
    document.getElementById("qsave").addEventListener("click", async function () {
      var payload = {
        title: document.getElementById("q_title").value.trim(),
        published: document.getElementById("q_pub").checked,
        questions: qz.questions.map(function (q) {
          return { question: q.question, options: q.options.filter(function (o) { return String(o).trim() !== ""; }),
                   correct: q.correct, explanation: q.explanation };
        }),
      };
      try { await API.saveQuiz(editing ? qz.id : null, payload); go("#/admin"); }
      catch (e) { document.getElementById("qerr").textContent = e.message; }
    });
  }

  function chooseImage(cb) {
    var inp = document.createElement("input");
    inp.type = "file"; inp.accept = "image/jpeg,image/png,image/gif,image/webp"; inp.style.display = "none";
    document.body.appendChild(inp);
    inp.addEventListener("change", function () {
      var f = inp.files && inp.files[0] ? inp.files[0] : null;
      document.body.removeChild(inp);
      if (f && cb) cb(f);
    });
    inp.click();
  }

  // ---- router ----
  async function route() {
    try {
      var h = location.hash || "#/";
      var parts = h.replace(/^#\//, "").split("/");
      var head = parts[0] || "";
      if (head === "") return await renderHome();
      if (head === "section") return await renderSection(decodeURIComponent(parts[1] || ""));
      if (head === "search") return await renderSearch(decodeURIComponent(parts[1] || ""));
      if (head === "article") return await renderArticle(decodeURIComponent(parts[1] || ""));
      if (head === "quiz") return parts[1] ? await renderQuiz(parts[1]) : await renderQuizList();
      if (head === "admin") return await renderAdmin();
      return await renderHome();
    } catch (e) {
      app().innerHTML = chrome(null, '<div class="empty">Something went wrong: ' + esc(e.message) + "</div>");
      afterChrome(null);
    }
  }

  window.addEventListener("hashchange", route);
  (async function init() {
    try { state.cfg = await API.config(); }
    catch (e) {
      document.getElementById("app").innerHTML =
        '<div style="padding:40px;font-family:sans-serif">Could not reach the server. Is the database set up? ' +
        'Run <code>php setup.php</code>.<br><br>' + esc(e.message) + "</div>";
      return;
    }
    route();
  })();
})();
