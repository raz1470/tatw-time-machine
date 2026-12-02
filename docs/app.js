/* TATW Time Machine: plain JS, no build step. Data: data/episodes.json, data/songs.json */
{
  const app = document.getElementById("app");
  const YEARS = [2004, 2005, 2006, 2007, 2008, 2009, 2010, 2011, 2012];
  const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
  const toDate = (d) => new Date(d + "T12:00:00");
  const longDate = (d) => toDate(d).toLocaleDateString("en-GB", { weekday: "long", day: "numeric", month: "long", year: "numeric" });
  const year = (d) => d.slice(0, 4);
  const HEART = '<svg width="18" height="18" viewBox="0 0 24 24" stroke-width="2" aria-hidden="true"><path d="M12 21s-7.5-4.6-9.5-9.2C1 8.3 3.2 5 6.6 5c2 0 3.6 1.1 5.4 3 1.8-1.9 3.4-3 5.4-3 3.4 0 5.6 3.3 4.1 6.8C19.5 16.4 12 21 12 21z"/></svg>';

  // ---------- small persistent prefs (this browser only) ----------
  const store = {
    get(k, fallback) { try { const v = localStorage.getItem("tatw." + k); return v == null ? fallback : JSON.parse(v); } catch { return fallback; } },
    set(k, v) { try { localStorage.setItem("tatw." + k, JSON.stringify(v)); } catch { /* storage unavailable */ } },
  };
  const state = {
    year: YEARS.includes(store.get("year", 2006)) ? store.get("year", 2006) : 2006,
    hearts: new Set(store.get("hearts", [])),
    done: new Set(store.get("done", [])),          // episodes listened to the end
    prog: store.get("prog", {}),                    // "n" or "n.part" -> seconds reached
    last: store.get("last", null),                  // { n, part, t, at } most recent episode played
    q: "", sort: "plays", rotw: false, limit: 100, open: new Set(),
    gq: "", gopen: new Set(),
  };

  let EPS = [], SONGS = [], SONG_EPS = new Map(), GUESTS = [];

  // ---------- this week in another year ----------
  const now = new Date();
  document.getElementById("today").innerHTML = "Today: <b>" + esc(now.toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short", year: "numeric" })) + "</b>";

  function episodeForYear(y) {
    const target = new Date(y, now.getMonth(), now.getDate(), 12);
    let best = null, bestGap = Infinity;
    for (const e of EPS) {
      const gap = Math.abs(toDate(e.d) - target);
      if (gap < bestGap) { best = e; bestGap = gap; }
    }
    const ended = y === 2012 && target > toDate(EPS[EPS.length - 1].d);
    return { ep: best, ended };
  }

  // ---------- player with automatic fallback to other uploads ----------
  let ytReady = false;
  window.onYouTubeIframeAPIReady = () => { ytReady = true; };
  if (window.YT && window.YT.Player) ytReady = true;

  let PLAYER = null, PLAYER_ID = null;
  const clock = (x) => { const h = Math.floor(x / 3600), m = Math.floor(x / 60) % 60, sec = x % 60;
    return (h ? h + ":" + String(m).padStart(2, "0") : m) + ":" + String(sec).padStart(2, "0"); };

  // Jump the video to a track's start time (from the CueNation cue sheets)
  function seek(sec) {
    if (PLAYER && PLAYER.seekTo) { PLAYER.seekTo(sec, true); PLAYER.playVideo && PLAYER.playVideo(); }
    else if (PLAYER_ID) {
      const f = document.querySelector("#player iframe");
      if (f) f.src = "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(PLAYER_ID) + "?rel=0&autoplay=1&start=" + sec;
    }
    const box = document.getElementById("player");
    if (box && box.getBoundingClientRect().top < 0) box.scrollIntoView({ behavior: "smooth", block: "start" });
  }

  // ---------- listening progress (this browser only) ----------
  let TICK = null;
  const pkey = (n, part) => String(n) + (part ? "." + part : "");
  function saveProgress() {
    store.set("done", [...state.done]); store.set("prog", state.prog); store.set("last", state.last);
  }
  function setLast(n, part, t) {
    state.last = { n, part: part || 0, t: Math.floor(t || 0), at: Date.now() };
    saveProgress();
  }
  function markDone(n, yes) {
    if (yes) { state.done.add(n); for (const k of Object.keys(state.prog)) if (k.split(".")[0] === String(n)) delete state.prog[k]; }
    else state.done.delete(n);
    saveProgress();
  }

  function mountPlayer(ep, partIdx) {
    PLAYER = null; PLAYER_ID = null;
    clearInterval(TICK);
    const key = pkey(ep.n, partIdx);
    const resumeAt = state.done.has(ep.n) ? 0 : (state.prog[key] || 0);
    const box = document.getElementById("player");
    const parts = ep.v.filter((v) => !v[1].startsWith("alt"));
    const alts = ep.v.filter((v) => v[1].startsWith("alt"));
    const queue = [parts[partIdx] || parts[0], ...alts].filter(Boolean);
    const search = "https://www.youtube.com/results?search_query=" + encodeURIComponent("Trance Around The World " + ep.n);
    const fail = (text) => {
      box.innerHTML = '<div class="msg"><p>' + esc(text) + '</p><a class="btn" href="' + search + '" target="_blank" rel="noopener">Search YouTube for #' + ep.n + "</a></div>";
    };
    if (!queue.length) return fail("No upload of episode #" + ep.n + " has been found yet.");
    const tryAt = (i) => {
      if (i >= queue.length) return fail("This upload is no longer available on YouTube.");
      const id = queue[i][0];
      const open = document.getElementById("ytopen");
      if (open) open.href = "https://www.youtube.com/watch?v=" + encodeURIComponent(id);
      if (ytReady) {
        box.innerHTML = '<div id="yt"></div>';
        PLAYER_ID = id;
        const p = new YT.Player("yt", {
          videoId: id,
          playerVars: { rel: 0, playsinline: 1, start: resumeAt > 30 ? resumeAt : 0 },
          events: {
            onError: () => tryAt(i + 1),
            onStateChange: (ev) => {
              clearInterval(TICK);
              if (ev.data === 1) {                       // playing: save position every 5 s
                const save = () => {
                  const t = Math.floor(p.getCurrentTime() || 0), d = p.getDuration() || 0;
                  state.prog[key] = t; setLast(ep.n, partIdx, t);
                  if (d && t > d - 90 && parts.length <= 1) { markDone(ep.n, true); updateDoneBtn(ep.n); }
                };
                save(); TICK = setInterval(save, 5000);
              }
              if (ev.data === 0 && parts.length <= 1) { markDone(ep.n, true); updateDoneBtn(ep.n); }  // ended
            },
          },
        });
        PLAYER = p;
      } else {
        PLAYER_ID = id;
        box.innerHTML = '<iframe src="https://www.youtube-nocookie.com/embed/' + encodeURIComponent(id) + '?rel=0" title="Trance Around The World ' + ep.n + '" allow="encrypted-media; picture-in-picture; fullscreen" allowfullscreen></iframe>';
      }
    };
    tryAt(0);
  }

  // ---------- episode page (This week + #ep-N) ----------
  function trackRow(t, i) {
    const [s, artist, title, mix, label, tag, , start] = t;
    const song = s >= 0 ? SONGS[s] : null;
    const name = esc(artist) + (title ? " — " + esc(title) : "");
    const sub = [mix, label].filter(Boolean).map(esc).join(" · ");

    const num = start != null
      ? '<button class="no seek" data-seek="' + start + '" aria-label="Play from ' + clock(start) + '">' + clock(start) + "</button>"
      : '<span class="no">' + (i + 1) + "</span>";
    return "<li>" + num + '<span class="who"><span class="name">' +
      (song ? '<a href="#tracks" data-song="' + s + '">' + name + "</a>" : name) + "</span>" +
      (sub ? '<span class="sub">' + sub + "</span>" : "") +
      (tag && tag !== "Guest mix" ? '<span class="tag">' + esc(tag) + "</span>" : "") + "</span></li>";
  }

  function tracklist(ep) {
    if (!ep.t.length) return '<p class="sub">No tracklist was found for this episode.</p>';
    let html = ep.t.some((t) => t[7] != null)
      ? '<p class="sub seek-tip">Tap a time to jump to that track.</p>'
      : "", n = 0;
    for (const hour of [1, 2]) {
      const ts = ep.t.filter((t) => t[6] === hour);
      if (!ts.length) continue;
      const head = hour === 1 ? "Hour one" : "Hour two" + (ep.g ? ": " + esc(ep.g) + " guest mix" : "");
      html += '<h3 class="hour">' + head + '</h3><ol class="tl">' + ts.map((t) => trackRow(t, n++)).join("") + "</ol>";
    }
    return html;
  }

  // Every episode from the same year as `ep`, so any one can be picked
  function yearList(ep) {
    const y = year(ep.d);
    const eps = EPS.filter((e) => year(e.d) === y);
    const short = (d) => toDate(d).toLocaleDateString("en-GB", { day: "numeric", month: "short" });
    return '<section class="card"><h2>All ' + eps.length + " episodes from " + y + '</h2><ol class="eplist">' +
      eps.map((e) =>
        '<li><a href="#ep-' + e.n + '"' + (e.n === ep.n ? ' aria-current="true"' : "") + ">" +
        '<span class="l1"><span class="num">#' + e.n + '</span><span class="dt"' + (e.est ? ' title="Estimated air date"' : "") + ">" + esc(short(e.d)) + "</span>" +
        (state.done.has(e.n) ? '<span class="lst" title="Listened">✓</span>' : (Object.keys(state.prog).some((k) => k.split(".")[0] === String(e.n)) || (state.last && state.last.n === e.n)) ? '<span class="lst part" title="In progress">◐</span>' : "") +
        (state.hearts.has(e.n) ? '<span class="hrt" aria-label="hearted">' + HEART + "</span>" : "") +
        (e.v.length ? "" : '<span class="nov">no video</span>') + "</span>" +
        '<span class="gst">' + (e.g ? '<span class="gl">Guest mix</span> ' + esc(e.g) : '<span class="gl">No guest mix listed</span>') + "</span>" +
        "</a></li>").join("") + "</ol></section>";
  }

  let CURRENT = 0, CURRENT_PART = 0;
  function updateDoneBtn(n) {
    const b = document.getElementById("done");
    if (!b || CURRENT !== n) return;
    const on = state.done.has(n);
    b.setAttribute("aria-pressed", on); b.textContent = on ? "✓ Listened" : "Mark as listened";
  }
  function continueBar(current) {
    const l = state.last;
    if (!l || !EPS[l.n - 1] || l.n === current) return "";
    const e = EPS[l.n - 1];
    const finished = state.done.has(l.n);
    const next = finished ? EPS.find((x) => x.n > l.n && !state.done.has(x.n) && x.v.length) : null;
    if (finished && !next) return "";
    const target = finished ? next : e;
    const label = finished
      ? "Up next: <b>#" + target.n + "</b> · " + esc(year(target.d))
      : "Pick up where you left off: <b>#" + e.n + "</b>" + (l.t > 30 ? " · " + clock(l.t) + " in" : "") + " · " + esc(year(e.d));
    return '<a class="continue" href="#ep-' + target.n + '"><span>' + label + '</span><span aria-hidden="true">→</span></a>';
  }

  function renderEpisode(n, week) {
    let ep = EPS[n - 1], ended = false;
    if (week) ({ ep, ended } = episodeForYear(state.year));
    const parts = ep.v.filter((v) => !v[1].startsWith("alt"));
    const hearted = state.hearts.has(ep.n);
    CURRENT = ep.n; CURRENT_PART = 0;
    const listened = state.done.has(ep.n);
    const resume = !listened ? (state.prog[pkey(ep.n, 0)] || 0) : 0;
    const yearPills = week
      ? '<div class="pills"><span class="lbl">Rewind to</span>' + YEARS.map((y) =>
          '<button class="pill" data-year="' + y + '" aria-pressed="' + (y === state.year) + '">' + y + "</button>").join("") + "</div>"
      : "";
    const partPills = parts.length > 1
      ? '<div class="pills"><span class="lbl">Sets</span>' + parts.map((p, i) =>
          '<button class="pill" data-part="' + i + '" aria-pressed="' + (i === 0) + '">' + esc(p[1] || "Part " + (i + 1)) + "</button>").join("") + "</div>"
      : "";
    const heartList = [...state.hearts].sort((a, b) => a - b);
    app.innerHTML =
      continueBar(ep.n) +
      '<section class="ep"><div class="ep-main">' + yearPills +
      '<div class="player" id="player"></div>' + partPills +
      '<div><div class="kicker">' + (week ? "This week in " + state.year : "Episode " + ep.n) + "</div>" +
      '<div class="ep-title"><h1>Trance Around The World #' + ep.n + "</h1>" +
      '<button class="btn heart" id="heart" aria-pressed="' + hearted + '" aria-label="' + (hearted ? "Remove from" : "Add to") + ' your hearts">' + HEART + (hearted ? "Hearted" : "Heart") + "</button>" +
      '<button class="btn" id="done" aria-pressed="' + listened + '">' + (listened ? "✓ Listened" : "Mark as listened") + "</button></div>" +
      '<p class="meta">Aired ' + (ep.est ? "about " : "") + "<b>" + esc(longDate(ep.d)) + "</b>" + (ep.g ? " · Guest mix: <b>" + esc(ep.g) + "</b>" : "") + "</p>" +
      (resume > 30 ? '<p class="sub resume">Resuming from ' + clock(resume) + ' · <button class="linkish" id="restart">Start over</button></p>' : "") + "</div>" +
      (ended ? '<p class="note">TATW ended with #450 in Bangalore on 10 November 2012, the show that became Group Therapy 001, so 2012 plays the finale from here on.</p>' : "") +
      '<div class="row">' +
      (ep.n > 1 ? '<a class="btn" href="#ep-' + (ep.n - 1) + '">← #' + (ep.n - 1) + "</a>" : "") +
      (ep.n < 450 ? '<a class="btn" href="#ep-' + (ep.n + 1) + '">#' + (ep.n + 1) + " →</a>" : "") +
      (week ? "" : '<a class="btn" href="#week">This week</a>') +
      (ep.v.length ? '<a class="btn" id="ytopen" href="#" target="_blank" rel="noopener">Open in YouTube app</a>' : "") + "</div>" +
      (ep.v.length ? '<p class="sub yt-tip">On a phone, open it in the YouTube app to keep listening with the screen off (YouTube Premium).</p>' : "") +
      yearList(ep) + '</div><aside class="ep-side"><div class="card"><h2>Tracklist</h2>' + tracklist(ep) + "</div>" +
      '<div class="card"><h2>Your hearts</h2>' + (heartList.length
        ? '<div class="chips">' + heartList.map((h) => '<a class="chip" href="#ep-' + h + '">#' + h + " · " + year(EPS[h - 1].d) + "</a>").join("") + "</div>"
        : '<p class="sub">Heart an episode to keep it here. Saved in this browser only.</p>') +
      "</div></aside></section>";

    mountPlayer(ep, 0);
    document.getElementById("done").addEventListener("click", () => {
      markDone(ep.n, !state.done.has(ep.n));
      if (state.done.has(ep.n) && (!state.last || state.last.n === ep.n)) setLast(ep.n, 0, 0);
      updateDoneBtn(ep.n);
    });
    const rs = document.getElementById("restart");
    if (rs) rs.addEventListener("click", () => { delete state.prog[pkey(ep.n, 0)]; saveProgress(); seek(0); rs.parentElement.remove(); });
    app.querySelectorAll("[data-year]").forEach((b) => b.addEventListener("click", () => {
      state.year = +b.dataset.year; store.set("year", state.year); renderEpisode(0, true);
    }));
    app.querySelectorAll("[data-part]").forEach((b) => b.addEventListener("click", () => {
      app.querySelectorAll("[data-part]").forEach((x) => x.setAttribute("aria-pressed", x === b));
      CURRENT_PART = +b.dataset.part;
      mountPlayer(ep, +b.dataset.part);
    }));
    document.getElementById("heart").addEventListener("click", () => {
      state.hearts.has(ep.n) ? state.hearts.delete(ep.n) : state.hearts.add(ep.n);
      store.set("hearts", [...state.hearts]);
      renderEpisode(ep.n, week);
    });
  }

  // ---------- Every track ----------
  function renderTracks() {
    app.innerHTML =
      '<section class="head"><h1>Every track ever played</h1><p class="meta">' + SONGS.length.toLocaleString("en-GB") +
      " songs across " + EPS.filter((e) => e.t.length).length + ' tracklists, 2004–2012</p></section>' +
      '<div class="tools">' +
      '<input id="q" class="search" type="search" placeholder="Search artist or track" value="' + esc(state.q) + '" aria-label="Search artist or track">' +
      '<div class="pills"><span class="lbl">Sort</span>' +
      [["plays", "Most played"], ["old", "Oldest first"], ["new", "Newest first"], ["az", "A–Z"]].map(([k, l]) =>
        '<button class="pill" data-sort="' + k + '" aria-pressed="' + (state.sort === k) + '">' + l + "</button>").join("") +
      '<button class="pill" id="rotw" aria-pressed="' + state.rotw + '">Records of the Week</button></div></div>' +
      '<p class="count" id="count"></p><div class="list" id="list"></div><div id="morebox"></div>';
    const q = document.getElementById("q");
    q.addEventListener("input", () => { state.q = q.value; state.limit = 100; drawTracks(); });
    app.querySelectorAll("[data-sort]").forEach((b) => b.addEventListener("click", () => {
      state.sort = b.dataset.sort; state.limit = 100;
      app.querySelectorAll("[data-sort]").forEach((x) => x.setAttribute("aria-pressed", x === b)); drawTracks();
    }));
    document.getElementById("rotw").addEventListener("click", (e) => {
      state.rotw = !state.rotw; e.currentTarget.setAttribute("aria-pressed", state.rotw); state.limit = 100; drawTracks();
    });
    drawTracks();
  }

  function drawTracks() {
    const words = state.q.toLowerCase().split(/\s+/).filter(Boolean);
    let idx = SONGS.map((_, i) => i).filter((i) => {
      const s = SONGS[i];
      if (state.rotw && !s[5]) return false;
      const hay = (s[0] + " " + s[1]).toLowerCase();
      return words.every((w) => hay.includes(w));
    });
    const by = {
      plays: (a, b) => SONGS[b][2] - SONGS[a][2] || SONGS[a][3] - SONGS[b][3],
      old: (a, b) => SONGS[a][3] - SONGS[b][3],
      new: (a, b) => SONGS[b][4] - SONGS[a][4],
      az: (a, b) => (SONGS[a][0] + SONGS[a][1]).localeCompare(SONGS[b][0] + SONGS[b][1]),
    };
    idx.sort(by[state.sort]);
    document.getElementById("count").textContent = idx.length.toLocaleString("en-GB") + (idx.length === 1 ? " song" : " songs");
    const list = document.getElementById("list");
    list.innerHTML = idx.length ? idx.slice(0, state.limit).map((i) => {
      const [artist, title, plays, first, last, rotw] = SONGS[i];
      const open = state.open.has(i);
      return '<div class="item"><button data-song="' + i + '" aria-expanded="' + open + '"><span><span class="t">' + esc(artist) + " — " + esc(title) +
        '</span><br><span class="s">First played #' + first + " (" + year(EPS[first - 1].d) + ")" + (last !== first ? " · last #" + last + " (" + year(EPS[last - 1].d) + ")" : "") +
        (rotw ? ' · <span class="tag">Record of the Week</span>' : "") + '</span></span><span class="n">' + plays + "<small>" + (plays === 1 ? "play" : "plays") + "</small></span></button>" +
        (open ? '<div class="more"><div class="chips">' + (SONG_EPS.get(i) || []).map((n) => '<a class="chip" href="#ep-' + n + '">#' + n + " · " + year(EPS[n - 1].d) + "</a>").join("") + "</div></div>" : "") +
        "</div>";
    }).join("") : '<p class="empty" style="padding:20px">No songs match.</p>';
    list.querySelectorAll("[data-song]").forEach((b) => b.addEventListener("click", () => {
      const i = +b.dataset.song; state.open.has(i) ? state.open.delete(i) : state.open.add(i); drawTracks();
    }));
    const more = document.getElementById("morebox");
    more.innerHTML = idx.length > state.limit ? '<button class="btn more-btn" id="more">Show more (' + (idx.length - state.limit).toLocaleString("en-GB") + " left)</button>" : "";
    if (more.firstChild) more.firstChild.addEventListener("click", () => { state.limit += 200; drawTracks(); });
  }

  // ---------- Guest mixes ----------
  function renderGuests() {
    app.innerHTML =
      '<section class="head"><h1>Guest mixes</h1><p class="meta">' + GUESTS.length + " DJs played hour two of TATW</p></section>" +
      '<div class="tools"><input id="gq" class="search" type="search" placeholder="Search guest DJs" aria-label="Search guest DJs" value="' + esc(state.gq) + '"></div>' +
      '<div class="list" id="glist"></div>';
    const gq = document.getElementById("gq");
    gq.addEventListener("input", () => { state.gq = gq.value; drawGuests(); });
    drawGuests();
  }

  function drawGuests() {
    const q = state.gq.toLowerCase().trim();
    const rows = GUESTS.filter((g) => g.name.toLowerCase().includes(q));
    const list = document.getElementById("glist");
    list.innerHTML = rows.length ? rows.map((g) => {
      const open = state.gopen.has(g.name);
      return '<div class="item"><button data-g="' + esc(g.name) + '" aria-expanded="' + open + '"><span><span class="t">' + esc(g.name) +
        '</span><br><span class="s">First guest mix #' + g.eps[0] + " (" + year(EPS[g.eps[0] - 1].d) + ')</span></span><span class="n">' + g.eps.length +
        "<small>" + (g.eps.length === 1 ? "mix" : "mixes") + "</small></span></button>" +
        (open ? '<div class="more"><div class="chips">' + g.eps.map((n) => '<a class="chip" href="#ep-' + n + '">#' + n + " · " + year(EPS[n - 1].d) + "</a>").join("") + "</div></div>" : "") +
        "</div>";
    }).join("") : '<p class="empty" style="padding:20px">No guests match.</p>';
    list.querySelectorAll("[data-g]").forEach((b) => b.addEventListener("click", () => {
      const k = b.dataset.g; state.gopen.has(k) ? state.gopen.delete(k) : state.gopen.add(k); drawGuests();
    }));
  }

  // ---------- About ----------
  // Fill these in when you've decided: episode number, song as "Artist — Title", guest DJ name.
  const OWNER = { name: "Ryan OSullivan" };
  // guest: the episode number of the favourite guest mix
  const PICKS = { episode: null, song: "P.O.S. — Gravity", guest: 324 };

  function pickCard(kind, label, body) {
    return '<div class="pick"><div class="lbl">' + label + "</div>" + body + "</div>";
  }

  function renderAbout() {
    const withVideo = EPS.filter((e) => e.v.length).length;
    const withList = EPS.filter((e) => e.t.length).length;
    const rotw = SONGS.filter((s) => s[5]).length;
    const top = SONGS.map((s, i) => i).sort((a, b) => SONGS[b][2] - SONGS[a][2]).slice(0, 5);
    const topGuests = GUESTS.slice(0, 5);
    const yr = (n) => year(EPS[n - 1].d);

    let ep = "", song = "", guest = "";
    if (PICKS.episode) {
      const e = EPS[PICKS.episode - 1];
      ep = '<a class="pick-t" href="#ep-' + e.n + '">#' + e.n + "</a><p class=\"sub\">" + esc(longDate(e.d)) + (e.g ? " · guest mix " + esc(e.g) : "") + "</p>";
    }
    if (PICKS.song) {
      const i = SONGS.findIndex((s) => (s[0] + " — " + s[1]).toLowerCase() === PICKS.song.toLowerCase());
      if (i >= 0) {
        const [a, t, plays, first, last] = SONGS[i];
        song = '<a class="pick-t" href="#tracks" data-song="' + i + '">' + esc(a) + " — " + esc(t) + '</a><p class="sub">Played on ' + plays + " episodes, from #" + first + " (" + yr(first) + ") to #" + last + " (" + yr(last) + ")</p>" +
          '<a class="btn" href="#ep-' + first + '">Hear its first play</a>';
      } else song = '<p class="pick-t">' + esc(PICKS.song) + "</p>";
    }
    if (PICKS.guest) {
      const e = EPS[PICKS.guest - 1];
      const g = GUESTS.find((x) => x.name === e.g);
      guest = '<a class="pick-t" href="#ep-' + e.n + '">' + esc(e.g) + "</a><p class=\"sub\">Trance Around The World #" + e.n + " · " + esc(longDate(e.d)) +
        (g && g.eps.length > 1 ? "<br>One of " + g.eps.length + " guest mixes by " + esc(e.g) : "") + "</p>" +
        '<a class="btn" href="#ep-' + e.n + '">Play the mix</a>';
    }
    const tbd = '<p class="pick-t tbd">Still deciding…</p>';

    app.innerHTML =
      '<article class="about">' +
      '<section class="head"><h1>Every week, for nine years</h1><p class="lede">Trance Around The World was Above &amp; Beyond’s weekly radio show: two hours of new trance, a Record of the Week, and a guest mix in hour two. It ran for 450 episodes, from January 2004 to November 2012. This site brings it back, one week at a time.</p></section>' +

      '<section class="cols">' +
      '<div class="card"><h2>Above &amp; Beyond</h2>' +
      "<p>Jono Grant and Paavo Siljamäki met at the University of Westminster and started the Anjunabeats label in 1999 to release their own music. In 2000 Tony McGuinness, then working at Warner Music, was asked to remix Chakra’s “Home” and brought the two of them in to help. That remix made them a trio: Above &amp; Beyond.</p>" +
      "<p>They also recorded under other names, which turn up all through the tracklists: OceanLab, Tranquility Base, Dirt Devils, Rollerball and Tongue of God.</p></div>" +

      '<div class="card"><h2>The show</h2>' +
      "<p>TATW started in January 2004 and went out every week, with regular features fans waited for:</p>" +
      '<ul class="feat"><li><b>Record of the Week</b>: the trio’s pick of the new releases</li><li><b>Web Vote Winner</b>: the track listeners voted for online</li><li><b>Stuck in the Box</b>: a classic pulled out of the record box. The feature was retired for a while and came back from episode #369</li><li><b>Guest mix</b>: a different DJ took over hour two</li></ul>' +
      "<p>The last episode, #450, was a live show in Bangalore on 10 November 2012. It ended TATW and became the first episode of Group Therapy, the show they still host today.</p></div>" +
      "</section>" +

      '<section class="card"><h2>The archive in numbers</h2><div class="stats">' +
      [[450, "episodes"], [withVideo, "on YouTube"], [withList, "tracklists"], [SONGS.length.toLocaleString("en-GB"), "songs"], [GUESTS.length, "guest DJs"], [rotw, "Records of the Week"]]
        .map(([n, l]) => '<div class="stat"><b>' + n + "</b><span>" + l + "</span></div>").join("") + "</div>" +
      '<div class="cols tight"><div><h3 class="hour">Most played songs</h3><ol class="tl">' +
      top.map((i, k) => '<li><span class="no">' + (k + 1) + '</span><span class="who"><span class="name"><a href="#tracks" data-song="' + i + '">' + esc(SONGS[i][0]) + " — " + esc(SONGS[i][1]) + '</a></span><span class="sub">' + SONGS[i][2] + " plays</span></span></li>").join("") +
      '</ol></div><div><h3 class="hour">Most frequent guests</h3><ol class="tl">' +
      topGuests.map((g, k) => '<li><span class="no">' + (k + 1) + '</span><span class="who"><span class="name"><a href="#ep-' + g.eps[0] + '">' + esc(g.name) + '</a></span><span class="sub">' + g.eps.length + " guest mixes</span></span></li>").join("") +
      "</ol></div></div></section>" +

      '<section class="card me"><h2>Why I built this</h2>' +
      "<blockquote><p>A weekly listener back in the day, turned daily listener on YouTube today. Trance has never been the same since the last show in 2012, and the Time Machine aims to bring back the nostalgia for those who know the sound, and to introduce it to a new generation.</p><footer>— " + esc(OWNER.name) + "</footer></blockquote>" +
      '<div class="picks">' +
      pickCard("episode", "My favourite episode", ep || tbd) +
      pickCard("song", "My favourite song", song || tbd) +
      pickCard("guest", "My favourite guest mix", guest || tbd) +
      "</div></section>" +

      '<p class="sub sources">Sources: <a href="https://en.wikipedia.org/wiki/Above_%26_Beyond_(band)" target="_blank" rel="noopener">Wikipedia: Above &amp; Beyond</a> · ' +
      '<a href="https://djmag.com/top100djs/2012/8/Above-&amp;-Beyond" target="_blank" rel="noopener">DJ Mag Top 100 (2012)</a> · ' +
      '<a href="https://www.last.fm/tag/tatw+stuck+in+the+box" target="_blank" rel="noopener">Last.fm: Stuck in the Box</a> · ' +
      '<a href="https://www.missmalini.com/2012/11/13/top-10-things-that-made-trance-around-the-world-in-bangalore-epic" target="_blank" rel="noopener">MissMalini on TATW 450</a>. Episode and track figures come from this site’s own data; track times and many air dates come from the cue sheets shared on <a href="https://cuenation.com/?page=cues&amp;folder=tatw" target="_blank" rel="noopener">CueNation</a>.</p>' +
      "</article>";
  }

  // ---------- anonymous page counts (GoatCounter) ----------
  // Each tab and episode is counted as its own page, e.g. /ep-324, /tracks
  function countView(h) {
    const m = h.match(/^ep-(\d+)$/);
    const title = m ? "Episode " + m[1] : { week: "This week", tracks: "Every track", guests: "Guest mixes", about: "About" }[h] || h;
    document.title = title + " · TATW Time Machine";
    let tries = 0;
    const send = () => {
      if (window.goatcounter && window.goatcounter.count) window.goatcounter.count({ path: "/" + h, title });
      else if (tries++ < 20) setTimeout(send, 500);
    };
    send();
  }

  // ---------- routing ----------
  function route() {
    const h = location.hash.slice(1) || "week";
    countView(h);
    const m = h.match(/^ep-(\d{1,3})$/);
    const tab = m ? "" : h;
    document.querySelectorAll(".tabs a").forEach((a) => {
      if (a.dataset.tab === tab) a.setAttribute("aria-current", "page");
      else a.removeAttribute("aria-current");
    });
    if (m && +m[1] >= 1 && +m[1] <= 450) renderEpisode(+m[1], false);
    else if (h === "tracks") renderTracks();
    else if (h === "guests") renderGuests();
    else if (h === "about") renderAbout();
    else renderEpisode(0, true);
    window.scrollTo(0, 0);
  }

  // A song link in a tracklist opens Every track filtered to that song
  app.addEventListener("click", (e) => {
    if (e.target.closest("#ytopen")) {
      const n = +(location.hash.match(/ep-(\d+)/) || [])[1] || CURRENT;
      if (n) setLast(n, CURRENT_PART, state.last && state.last.n === n ? state.last.t : 0);
    }
    const b = e.target.closest("button[data-seek]");
    if (b) { seek(+b.dataset.seek); return; }
    const a = e.target.closest("a[data-song]");
    if (!a) return;
    const i = +a.dataset.song;
    state.q = SONGS[i][0] + " " + SONGS[i][1];
    state.open = new Set([i]); state.rotw = false; state.limit = 100;
    if (location.hash === "#tracks") { e.preventDefault(); renderTracks(); }
  });

  Promise.all([fetch("data/episodes.json?v=20261202f").then((r) => r.json()), fetch("data/songs.json?v=20261202f").then((r) => r.json())])
    .then(([eps, songs]) => {
      EPS = eps; SONGS = songs;
      for (const e of EPS) for (const t of e.t) {
        if (t[0] < 0) continue;
        const l = SONG_EPS.get(t[0]) || [];
        if (l[l.length - 1] !== e.n) l.push(e.n);
        SONG_EPS.set(t[0], l);
      }
      const g = new Map();
      for (const e of EPS) if (e.g) {
        const k = e.g.toLowerCase();
        if (!g.has(k)) g.set(k, { name: e.g, eps: [] });
        g.get(k).eps.push(e.n);
      }
      GUESTS = [...g.values()].sort((a, b) => b.eps.length - a.eps.length || a.name.localeCompare(b.name));
      window.addEventListener("hashchange", route);
      route();
    })
    .catch(() => {
      app.innerHTML = '<p class="empty">Couldn’t load the episode data. If you opened index.html directly, run a local server instead (see README).</p>';
    });
}
