(() => {
  const $ = (s, el = document) => el.querySelector(s);
  const LS = {
    get: (k, d) => { try { return JSON.parse(localStorage.getItem("radar." + k)) ?? d; } catch { return d; } },
    set: (k, v) => localStorage.setItem("radar." + k, JSON.stringify(v)),
  };

  const ALL_LEVELS = ["senior", "lead", "staff", "manager", "mid", "unspecified"];
  const state = Object.assign(
    { region: "all", mode: "all", levels: ALL_LEVELS, fresh: "all", list: "open", q: "" },
    LS.get("filters", {}), { q: "" });
  const marks = LS.get("marks", {});            // uid -> "saved" | "applied" | "hidden"
  const prevVisit = LS.get("lastVisit", null);   // jobs found after this are highlighted
  LS.set("lastVisit", new Date().toISOString());

  let db = { jobs: [], sources: [] };
  let knownUids = null;

  // ---- formatting -----------------------------------------------------------
  const MIN = 6e4, HOUR = 36e5, DAY = 864e5;
  const ago = (iso) => {
    const d = Date.now() - new Date(iso).getTime();
    if (d < MIN) return "just now";
    if (d < HOUR) return Math.round(d / MIN) + " min ago";
    if (d < DAY) return Math.round(d / HOUR) + " h ago";
    if (d < 30 * DAY) return Math.round(d / DAY) + " d ago";
    return new Date(iso).toLocaleDateString(undefined, { day: "numeric", month: "short" });
  };
  const dayLabel = (iso) => {
    const d = new Date(iso), t = new Date(); t.setHours(0, 0, 0, 0);
    const diff = Math.round((t - new Date(d).setHours(0, 0, 0, 0)) / DAY);
    if (diff <= 0) return "Today";
    if (diff === 1) return "Yesterday";
    return d.toLocaleDateString(undefined, { weekday: "long", day: "numeric", month: "short" });
  };
  const hue = (s) => [...s].reduce((h, c) => (h * 31 + c.charCodeAt(0)) % 360, 7);
  const WP = { remote: "Remote", hybrid: "Hybrid", onsite: "Office" };
  const LV = { senior: "Senior", lead: "Lead", staff: "Staff", principal: "Principal", manager: "Manager", mid: "Mid (II)", unspecified: "Unlevelled" };
  const isNew = (j) => !j.baseline && prevVisit && j.first_seen > prevVisit;

  // ---- filtering ------------------------------------------------------------
  function visible() {
    const q = state.q.trim().toLowerCase();
    const levels = new Set(state.levels.flatMap((l) => (l === "staff" ? ["staff", "principal"] : [l])));
    const since = state.fresh === "all" ? 0 : Date.now() - Number(state.fresh) * DAY;
    return db.jobs.filter((j) => {
      const mark = marks[j.uid];
      if (state.list === "closed") { if (j.active) return false; }
      else if (!j.active) return false;
      if (state.list === "open" && (mark === "hidden" || mark === "applied")) return false;
      if (["saved", "applied", "hidden"].includes(state.list) && mark !== state.list) return false;
      if (state.region !== "all" && j.region !== state.region) return false;
      if (state.mode !== "all" && j.workplace !== state.mode) return false;
      if (!levels.has(j.level)) return false;
      if (since && (j.baseline || new Date(j.first_seen) < since)) return false;
      if (q && !(j.company + " " + j.title + " " + j.location).toLowerCase().includes(q)) return false;
      return true;
    });
  }

  // ---- rendering ------------------------------------------------------------
  function renderStats() {
    const live = db.jobs.filter((j) => j.active && marks[j.uid] !== "hidden");
    const fresh = (days) => live.filter((j) => !j.baseline && Date.now() - new Date(j.first_seen) < days * DAY).length;
    const ok = db.sources.filter((s) => s.ok).length;
    const cells = [
      [fresh(1), "New in last 24 h", "hot"],
      [fresh(7), "New this week", ""],
      [live.length, "Open roles", ""],
      [`${ok}<small style="font-size:15px;color:var(--ink-3)">/${db.sources.length}</small>`, "Careers feeds live", ""],
    ];
    $("#stats").innerHTML = cells.map(([n, l, c]) => `<div class="stat ${c}"><div class="n">${n}</div><div class="l">${l}</div></div>`).join("");
    $("#scan").innerHTML = db.generated_at
      ? `Board updated <b>${ago(db.generated_at)}</b><br>${db.sources.length} careers pages checked every few minutes`
      : "No scan yet";
  }

  function row(j) {
    const el = $("#rowTpl").content.firstElementChild.cloneNode(true);
    const logo = $(".logo", el);
    logo.textContent = j.company.replace(/[^A-Za-z0-9]/g, "").slice(0, 1).toUpperCase();
    logo.style.background = `hsl(${hue(j.company)} 45% 45%)`;
    const a = $(".title", el); a.textContent = j.title; a.href = j.url;
    $(".company", el).textContent = j.company;
    $(".loc", el).textContent = j.location || (j.region === "remote" ? "Remote" : "India");

    const tags = $(".tags", el);
    const tag = (text, cls = "") => { const t = document.createElement("span"); t.className = "tag " + cls; t.textContent = text; tags.append(t); };
    if (isNew(j)) tag("New", "new");
    if (j.workplace) tag(WP[j.workplace], j.workplace);
    else if (j.region === "bangalore") tag("Bangalore · mode not stated");
    if (j.region === "india") tag("India · city not stated");
    tag(LV[j.level] || j.level);
    const mark = marks[j.uid];
    if (mark === "applied") tag("Applied", "status");

    const when = $(".when", el);
    if (!j.active) when.innerHTML = `Closed <b>${ago(j.closed_at || j.last_seen)}</b>`;
    else if (j.baseline) when.innerHTML = j.posted_at ? `Listed <b>${ago(j.posted_at)}</b>` : "Open before tracking began";
    else {
      when.innerHTML = `Found <b>${ago(j.first_seen)}</b>`;
      if (j.posted_at && Math.abs(new Date(j.first_seen) - new Date(j.posted_at)) > 30 * MIN)
        when.innerHTML += `<br>listed ${ago(j.posted_at)}`;
    }

    for (const kind of ["save", "applied", "hide"]) {
      const value = kind === "save" ? "saved" : kind === "hide" ? "hidden" : "applied";
      const b = $("." + kind, el);
      if (mark === value) { b.classList.add("on"); b.setAttribute("aria-pressed", "true"); }
      b.addEventListener("click", () => {
        if (marks[j.uid] === value) delete marks[j.uid]; else marks[j.uid] = value;
        LS.set("marks", marks); render();
      });
    }
    if (isNew(j)) el.classList.add("unseen");
    if (mark === "hidden" || !j.active) el.classList.add("dim");
    return el;
  }

  function renderList() {
    const list = $("#list");
    list.replaceChildren();
    const jobs = visible();
    if (!jobs.length) {
      const msg = !db.generated_at
        ? ["The first scan hasn't run yet.", "Once it does, matching roles will appear here."]
        : db.jobs.length
          ? ["Nothing matches these filters.", "Try widening the level or location, or clear the search."]
          : ["No matching roles open right now.", "New ones show up here within minutes of being posted."];
      list.innerHTML = `<div class="empty"><b>${msg[0]}</b>${msg[1]}</div>`;
      return;
    }
    const groups = new Map();
    const fresh = jobs.filter((j) => !j.baseline).sort((a, b) => b.first_seen.localeCompare(a.first_seen));
    const base = jobs.filter((j) => j.baseline).sort((a, b) => (b.posted_at || "").localeCompare(a.posted_at || ""));
    for (const j of fresh) {
      const k = dayLabel(j.first_seen);
      if (!groups.has(k)) groups.set(k, []);
      groups.get(k).push(j);
    }
    if (base.length) groups.set("Already open when tracking began", base);
    for (const [label, items] of groups) {
      const h = document.createElement("div");
      h.className = "day";
      h.innerHTML = `<b></b><span>${items.length} role${items.length === 1 ? "" : "s"}</span>`;
      h.firstChild.textContent = label;
      list.append(h, ...items.map(row));
    }
  }

  function renderSources() {
    const bad = db.sources.filter((s) => !s.ok);
    $("#sources summary").textContent =
      `${db.sources.length} careers feeds watched` + (bad.length ? ` · ${bad.length} not answering` : "") +
      (db.last_scan_seconds ? ` · last scan took ${db.last_scan_seconds}s` : "");
    $("#srcGrid").replaceChildren(...db.sources.map((s) => {
      const d = document.createElement("div");
      d.className = "src" + (s.ok ? "" : " bad");
      d.title = s.error || `${s.postings} postings checked`;
      d.innerHTML = "<span></span><small></small>";
      d.firstChild.textContent = s.name;
      d.lastChild.textContent = s.ok ? `${s.matches} / ${s.postings}` : "error";
      return d;
    }));
  }

  function syncControls() {
    for (const box of document.querySelectorAll("[data-key]")) {
      const key = box.dataset.key;
      for (const b of box.querySelectorAll("button")) {
        const on = key === "levels" ? state.levels.includes(b.dataset.v) : state[key] === b.dataset.v;
        b.setAttribute("aria-pressed", String(on));
      }
    }
  }

  function render() {
    syncControls(); renderStats(); renderList(); renderSources();
    const n = db.jobs.filter((j) => j.active && isNew(j) && !marks[j.uid]).length;
    document.title = (n ? `(${n}) ` : "") + "Design Radar";
  }

  // ---- controls ---------------------------------------------------------------
  document.querySelectorAll("[data-key]").forEach((box) => box.addEventListener("click", (e) => {
    const b = e.target.closest("button"); if (!b) return;
    const key = box.dataset.key, v = b.dataset.v;
    if (key === "levels") {
      const s = new Set(state.levels); s.has(v) ? s.delete(v) : s.add(v);
      state.levels = s.size ? [...s] : ALL_LEVELS;
    } else state[key] = v;
    LS.set("filters", { ...state, q: "" }); render();
  }));
  $("#q").addEventListener("input", (e) => { state.q = e.target.value; renderList(); });

  const nb = $("#notifyBtn");
  const syncNotify = () => {
    if (!("Notification" in window)) nb.hidden = true;
    else if (Notification.permission === "granted") nb.textContent = "Tab alerts on";
  };
  nb.addEventListener("click", () => Notification.requestPermission().then(syncNotify));
  syncNotify();

  // ---- data -------------------------------------------------------------------
  async function load() {
    try {
      const r = await fetch("data/jobs.json?t=" + Date.now(), { cache: "no-store" });
      if (!r.ok) throw new Error(r.status);
      db = await r.json();
    } catch {
      if (!db.generated_at) $("#scan").textContent = "Couldn't load data";
      return render();
    }
    const uids = new Set(db.jobs.map((j) => j.uid));
    if (knownUids && "Notification" in window && Notification.permission === "granted") {
      const added = db.jobs.filter((j) => j.active && !j.baseline && !knownUids.has(j.uid));
      for (const j of added.slice(0, 5)) {
        const n = new Notification(`${j.company} — ${j.title}`, { body: j.location, tag: j.uid });
        n.onclick = () => window.open(j.url, "_blank");
      }
    }
    knownUids = uids;
    render();
  }
  load();
  setInterval(load, 2 * MIN);
  setInterval(renderStats, MIN);
})();
