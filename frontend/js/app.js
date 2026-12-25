// QueueCast single-page frontend (hash routing, no build step).
const $app = document.getElementById("app");
const $nav = document.getElementById("nav");
const $toast = document.getElementById("toast");

const state = { user: null, returnTo: null, timer: null, category: "All", query: "" };

/* ---------------------------------------------------------- helpers */
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) =>
  ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));

const levelOf = (m) => (m < 20 ? "fast" : m < 45 ? "moderate" : "busy");
const ago = (m) => (m <= 0 ? "just now" : `${m} min ago`);
const plural = (n, w) => `${n} ${w}${n === 1 ? "" : "s"}`;

let toastTimer;
function toast(msg, isError = false) {
  $toast.textContent = msg;
  $toast.className = "toast show" + (isError ? " error" : "");
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => ($toast.className = "toast"), 3200);
}

function stopTimers() {
  if (state.timer) clearInterval(state.timer);
  state.timer = null;
}

function renderNav() {
  $nav.innerHTML = state.user
    ? `<span class="who" title="${esc(state.user.email)}">Hi, ${esc(state.user.name.split(" ")[0])}</span>
       <button class="btn ghost small" id="logout">Log out</button>`
    : `<a class="btn ghost small" href="#/login">Log in</a>`;
  const out = document.getElementById("logout");
  if (out) out.onclick = async () => {
    await api.post("/api/auth/logout");
    state.user = null;
    renderNav();
    toast("You're logged out.");
    route();
  };
}

function needLogin(returnHash, message) {
  state.returnTo = returnHash;
  toast(message || "Please log in first.", true);
  location.hash = "#/login";
}

/* ---------------------------------------------------------- home */
function cardHtml(l) {
  const e = l.estimate;
  let pill, level, meta;
  if (e.has_live) {
    level = e.level;
    pill = `<div class="pill ${level}">${e.low}–${e.high}<small>min wait</small></div>`;
    meta = `<span class="dot ${e.freshness}"></span><span>Updated ${ago(e.newest_age)} · ${plural(e.reports, "report")}</span>`;
  } else if (l.typical_now) {
    level = levelOf(l.typical_now);
    pill = `<div class="pill ${level}">~${l.typical_now}<small>usually</small></div>`;
    meta = `<span class="dot"></span><span>No recent reports · typical for this time</span>`;
  } else {
    level = "";
    pill = `<div class="pill">–<small>no data</small></div>`;
    meta = `<span class="dot"></span><span>No reports yet. Be the first.</span>`;
  }
  return `<a class="card ${level}" href="#/place/${l.id}">
    <h3>${esc(l.name)}</h3>${pill}
    <div class="addr">${esc(l.address)}</div>
    <div class="meta"><span class="tag">${esc(l.category)}</span>${meta}</div>
  </a>`;
}

async function loadList() {
  const box = document.getElementById("list");
  if (!box) return;
  const params = new URLSearchParams();
  if (state.query) params.set("q", state.query);
  if (state.category !== "All") params.set("category", state.category);
  try {
    const { locations } = await api.get("/api/locations?" + params);
    if (!document.getElementById("list")) return;
    box.innerHTML = locations.length
      ? locations.map(cardHtml).join("")
      : `<div class="empty"><h3>No places match that search</h3>
         <p>Try a shorter name, or add this place so others can report its queue.</p>
         <a class="btn" href="#/add">Add a place</a></div>`;
  } catch (e) {
    box.innerHTML = `<div class="empty"><h3>Couldn't load places</h3><p>${esc(e.message)}</p></div>`;
  }
}

async function viewHome() {
  const { categories } = await api.get("/api/categories");
  const cats = ["All", ...categories];
  $app.innerHTML = `
    <section class="hero">
      <h1>How long is the queue right now?</h1>
      <p>Check the wait at RTOs, hospitals, banks and passport offices before you leave home.</p>
    </section>
    <div class="search">
      <svg viewBox="0 0 24 24" fill="none" stroke-width="2.2" stroke-linecap="round" aria-hidden="true"><circle cx="11" cy="11" r="7"/><path d="m20 20-3.5-3.5"/></svg>
      <input id="q" type="search" placeholder="Search a place or area" aria-label="Search places" value="${esc(state.query)}" autocomplete="off">
    </div>
    <div class="chips" role="group" aria-label="Filter by type">
      ${cats.map((c) => `<button class="chip" data-cat="${esc(c)}" aria-pressed="${c === state.category}">${esc(c)}</button>`).join("")}
    </div>
    <div class="list" id="list"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div></div>
    <p class="addrow">Can't find your place? <a href="#/add">Add it</a></p>`;

  let t;
  document.getElementById("q").oninput = (ev) => {
    clearTimeout(t);
    t = setTimeout(() => { state.query = ev.target.value.trim(); loadList(); }, 250);
  };
  document.querySelectorAll(".chip[data-cat]").forEach((b) => (b.onclick = () => {
    state.category = b.dataset.cat;
    document.querySelectorAll(".chip[data-cat]").forEach((x) => x.setAttribute("aria-pressed", x === b));
    loadList();
  }));
  await loadList();
  state.timer = setInterval(loadList, 60000);
}

/* ---------------------------------------------------------- place */
function boardHtml(e, history) {
  if (!e.has_live) {
    const t = history.typical_now;
    return `<div class="board none">
      <div class="label">Estimated wait</div>
      <div class="big">No recent reports</div>
      <p class="sub">${t ? `This place is usually about <b>${t.avg} min</b> at this time of day.`
                          : "There isn't enough history for this place yet."}
        Standing in the queue? Share an update below.</p></div>`;
  }
  const dots = Math.min(e.queue_length, 24);
  const strip = Array.from({ length: Math.max(dots, 1) }, (_, i) => `<i class="${i < dots ? "on" : ""}"></i>`).join("");
  return `<div class="board ${e.level}">
    <div class="label">Estimated wait</div>
    <div class="big">${e.low}–${e.high}<span>min</span></div>
    <p class="sub">Based on ${plural(e.reports, "report")} · about ${plural(e.queue_length, "person").replace("persons", "people")} in line${e.queue_length > 24 ? " (showing 24)" : ""}</p>
    <div class="queue-strip" aria-hidden="true">${strip}</div>
    <div class="fresh-row"><span>Updated ${ago(e.newest_age)}</span>
      <div class="fresh-bar" title="How fresh this estimate is"><b class="${e.freshness}" style="width:${Math.max(e.freshness_pct, 6)}%"></b></div></div>
    ${e.unreliable ? `<div class="warn">Several people say this looks outdated. Treat it with caution.</div>` : ""}
  </div>`;
}

function feedbackHtml(e) {
  if (!e.has_live) return "";
  return `<div class="panel">
    <h2>Does this match what you see?</h2>
    <p class="hint">Quick taps keep estimates honest for the next person.</p>
    <div class="feedback">
      <button class="btn ghost" data-fb="confirm">👍 Looks right</button>
      <button class="btn ghost" data-fb="dispute">🕒 Looks outdated</button>
    </div>
    <p class="feedback-note">${e.confirms} confirmed · ${e.disputes} said outdated (last 30 min)</p>
  </div>`;
}

function historyHtml(h) {
  if (!h.cells.length) {
    return `<div class="panel"><h2>Best time to visit</h2>
      <p class="hint">No history yet. Every check-in helps build the weekly pattern for this place.</p></div>`;
  }
  const byKey = {};
  h.cells.forEach((c) => (byKey[c.day + "|" + c.slot] = c));
  const now = h.typical_now;
  const slotSub = { Morning: "before 12", Afternoon: "12–4", Evening: "after 4" };
  const rows = h.slots.map((s) => `<tr><th class="day" scope="row">${s}<small>${slotSub[s] || ""}</small></th>${h.days.map((d, di) => {
    const c = byKey[di + "|" + s];
    if (!c) return `<td aria-label="${d} ${s}: no data">–</td>`;
    const isNow = now && now.day === di && now.slot === s;
    return `<td class="${levelOf(c.avg)}${isNow ? " now" : ""}" aria-label="${d} ${s}: about ${c.avg} minutes">${c.avg}</td>`;
  }).join("")}</tr>`).join("");
  const nameOf = (c) => `${h.days[c.day]} ${c.slot.toLowerCase()}`;
  return `<div class="panel">
    <h2>Best time to visit</h2>
    <p class="hint">Average wait in minutes, from past check-ins.</p>
    ${h.fastest ? `<div class="callouts">
      <div class="callout good"><small>Usually fastest</small><b>${esc(nameOf(h.fastest))}</b> · ${h.fastest.avg} min</div>
      <div class="callout bad"><small>Usually slowest</small><b>${esc(nameOf(h.slowest))}</b> · ${h.slowest.avg} min</div></div>` : ""}
    <table class="heat"><thead><tr><th class="day"></th>${h.days.map((d) => `<th scope="col">${d.slice(0, 3)}</th>`).join("")}</tr></thead>
      <tbody>${rows}</tbody></table>
    <div class="legend"><span style="--c:var(--fast)">under 20 min</span><span style="--c:var(--moderate)">20–45 min</span><span style="--c:var(--busy)">over 45 min</span>${now ? "<span style=\"--c:var(--ink)\">outlined = right now</span>" : ""}</div>
  </div>`;
}

function stepperHtml(key, label, unit, chips, max) {
  return `<div class="field"><span class="lbl" id="l_${key}">${label}</span>
    <div class="stepper" role="group" aria-labelledby="l_${key}">
      <button type="button" data-key="${key}" data-d="-1" aria-label="Decrease">−</button>
      <input id="${key}" inputmode="numeric" pattern="[0-9]*" value="0" data-max="${max}" aria-labelledby="l_${key}">
      <button type="button" data-key="${key}" data-d="1" aria-label="Increase">+</button>
      <span class="unit">${unit}</span>
    </div>
    <div class="quick">${chips.map((c) => `<button type="button" class="chip" data-key="${key}" data-set="${c}">${c}</button>`).join("")}</div></div>`;
}

function checkinHtml(id, cooldown) {
  if (!state.user) {
    return `<div class="panel"><h2>I'm in this queue</h2>
      <p class="hint">Share where you are in line. It takes a few seconds and helps everyone planning a visit.</p>
      <div class="login-prompt"><span>Log in to share an update.</span>
        <span><a class="btn small" href="#/login" id="goLogin">Log in</a>
        <a class="btn ghost small" href="#/register" id="goReg">Create account</a></span></div></div>`;
  }
  return `<div class="panel"><h2>I'm in this queue</h2>
    <p class="hint">Two quick numbers. Rough is fine.</p>
    ${stepperHtml("people_ahead", "How many people are ahead of you?", "people", [0, 5, 10, 20, 30, 50], 500)}
    ${stepperHtml("wait_so_far", "How long have you waited so far?", "min", [0, 10, 20, 30, 45, 60], 600)}
    <button class="btn block" id="submitCheckin" ${cooldown ? "disabled" : ""}>${cooldown ? `Thanks! Update again in about ${cooldown} min` : "Share my queue update"}</button></div>`;
}

async function viewPlace(id) {
  $app.innerHTML = `<a class="back" href="#/">← All places</a><div class="skeleton"></div>`;
  let d;
  try { d = await api.get(`/api/locations/${id}`); }
  catch (e) {
    $app.innerHTML = `<a class="back" href="#/">← All places</a><div class="empty"><h3>Place not found</h3><p>${esc(e.message)}</p><a class="btn" href="#/">Browse places</a></div>`;
    return;
  }
  const loc = d.location;
  $app.innerHTML = `
    <a class="back" href="#/">← All places</a>
    <div class="loc-head"><h1>${esc(loc.name)}</h1><p>${esc(loc.address)} · ${esc(loc.category)}</p></div>
    <div id="board"></div><div id="feedback"></div><div id="checkin"></div><div id="history"></div>`;

  const paintLive = (est, hist) => {
    document.getElementById("board").innerHTML = boardHtml(est, hist);
    document.getElementById("feedback").innerHTML = feedbackHtml(est);
    document.querySelectorAll("[data-fb]").forEach((b) => (b.onclick = () => sendFeedback(id, b.dataset.fb)));
  };
  const paintHistory = (hist) => (document.getElementById("history").innerHTML = historyHtml(hist));

  paintLive(d.estimate, d.history);
  paintHistory(d.history);
  paintCheckin(id, d.checkin_cooldown);

  state.timer = setInterval(async () => {
    try {
      const fresh = await api.get(`/api/locations/${id}`);
      paintLive(fresh.estimate, fresh.history);
      paintHistory(fresh.history);
    } catch (_) { /* keep showing the last good data */ }
  }, 30000);
}

function paintCheckin(id, cooldown) {
  const box = document.getElementById("checkin");
  box.innerHTML = checkinHtml(id, cooldown);
  const goL = document.getElementById("goLogin"), goR = document.getElementById("goReg");
  if (goL) goL.onclick = () => (state.returnTo = `#/place/${id}`);
  if (goR) goR.onclick = () => (state.returnTo = `#/place/${id}`);
  if (!state.user) return;

  const input = (k) => document.getElementById(k);
  const clamp = (el, v) => Math.max(0, Math.min(Number(el.dataset.max), v));
  box.querySelectorAll("[data-d]").forEach((b) => (b.onclick = () => {
    const el = input(b.dataset.key);
    el.value = clamp(el, (parseInt(el.value, 10) || 0) + Number(b.dataset.d));
  }));
  box.querySelectorAll("[data-set]").forEach((b) => (b.onclick = () => (input(b.dataset.key).value = b.dataset.set)));
  box.querySelectorAll(".stepper input").forEach((el) => (el.oninput = () => {
    const v = el.value.replace(/\D/g, "");
    el.value = v === "" ? "" : clamp(el, parseInt(v, 10));
  }));

  const btn = document.getElementById("submitCheckin");
  btn.onclick = async () => {
    btn.disabled = true;
    try {
      const r = await api.post(`/api/locations/${id}/checkins`, {
        people_ahead: parseInt(input("people_ahead").value, 10) || 0,
        wait_so_far: parseInt(input("wait_so_far").value, 10) || 0,
      });
      document.getElementById("board").innerHTML = boardHtml(r.estimate, r.history);
      document.getElementById("feedback").innerHTML = feedbackHtml(r.estimate);
      document.querySelectorAll("[data-fb]").forEach((b) => (b.onclick = () => sendFeedback(id, b.dataset.fb)));
      document.getElementById("history").innerHTML = historyHtml(r.history);
      toast("Thanks! Your update is live.");
      paintCheckin(id, 5);
      document.getElementById("board").scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (e) {
      btn.disabled = false;
      if (e.status === 401) { state.user = null; renderNav(); return needLogin(`#/place/${id}`, e.message); }
      toast(e.message, true);
    }
  };
}

async function sendFeedback(id, type) {
  if (!state.user) return needLogin(`#/place/${id}`, "Log in to confirm or dispute an estimate.");
  try {
    const r = await api.post(`/api/locations/${id}/feedback`, { type });
    const d = await api.get(`/api/locations/${id}`);
    document.getElementById("board").innerHTML = boardHtml(r.estimate, d.history);
    document.getElementById("feedback").innerHTML = feedbackHtml(r.estimate);
    document.querySelectorAll("[data-fb]").forEach((b) => (b.onclick = () => sendFeedback(id, b.dataset.fb)));
    toast(type === "confirm" ? "Thanks for confirming." : "Thanks. We'll treat this estimate with caution.");
  } catch (e) { toast(e.message, true); }
}

/* ---------------------------------------------------------- auth + add place */
function viewAuth(mode) {
  const reg = mode === "register";
  $app.innerHTML = `<div class="auth">
    <h1>${reg ? "Create your account" : "Welcome back"}</h1>
    <p class="sub">${reg ? "An account lets you share queue updates and confirm estimates." : "Log in to share queue updates and confirm estimates."}</p>
    <form id="authForm" novalidate>
      ${reg ? `<div class="form-field"><label for="name">Your name</label><input id="name" autocomplete="name" required></div>` : ""}
      <div class="form-field"><label for="email">Email</label><input id="email" type="email" autocomplete="email" required></div>
      <div class="form-field"><label for="password">Password</label><input id="password" type="password" autocomplete="${reg ? "new-password" : "current-password"}" ${reg ? 'minlength="6"' : ""} required></div>
      <div id="formError"></div>
      <button class="btn block" type="submit">${reg ? "Create account" : "Log in"}</button>
    </form>
    <p class="switch">${reg ? 'Already have an account? <a href="#/login">Log in</a>' : 'New here? <a href="#/register">Create an account</a>'}</p>
    ${reg ? "" : `<div class="demo-note">Just exploring? <button class="linkish" id="demo" type="button">Use the demo account</button></div>`}
  </div>`;
  const demo = document.getElementById("demo");
  if (demo) demo.onclick = () => {
    document.getElementById("email").value = "demo@queuecast.test";
    document.getElementById("password").value = "demo1234";
  };
  document.getElementById("authForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const btn = ev.target.querySelector("button[type=submit]");
    const val = (i) => document.getElementById(i).value;
    const body = { email: val("email"), password: val("password") };
    if (reg) body.name = val("name");
    btn.disabled = true;
    try {
      const r = await api.post(`/api/auth/${reg ? "register" : "login"}`, body);
      state.user = r.user;
      renderNav();
      toast(reg ? "Account created. Welcome!" : "You're logged in.");
      const back = state.returnTo || "#/";
      state.returnTo = null;
      location.hash = back;
    } catch (e) {
      btn.disabled = false;
      document.getElementById("formError").innerHTML = `<div class="form-error" role="alert">${esc(e.message)}</div>`;
    }
  };
}

async function viewAdd() {
  if (!state.user) return needLogin("#/add", "Log in to add a place.");
  const { categories } = await api.get("/api/categories");
  $app.innerHTML = `<a class="back" href="#/">← All places</a><div class="auth">
    <h1>Add a place</h1><p class="sub">New places appear for everyone straight away.</p>
    <form id="addForm" novalidate>
      <div class="form-field"><label for="pname">Name of the place</label><input id="pname" placeholder="e.g. Taluk Office - Certificates" required></div>
      <div class="form-field"><label for="pcat">Type</label><select id="pcat">${categories.map((c) => `<option>${esc(c)}</option>`).join("")}</select></div>
      <div class="form-field"><label for="paddr">Address or area</label><input id="paddr" placeholder="Street, area or landmark" required></div>
      <div id="formError"></div>
      <button class="btn block" type="submit">Add place</button>
    </form></div>`;
  document.getElementById("addForm").onsubmit = async (ev) => {
    ev.preventDefault();
    const btn = ev.target.querySelector("button[type=submit]");
    btn.disabled = true;
    try {
      const r = await api.post("/api/locations", { name: document.getElementById("pname").value, category: document.getElementById("pcat").value, address: document.getElementById("paddr").value });
      toast("Place added.");
      location.hash = `#/place/${r.location.id}`;
    } catch (e) {
      btn.disabled = false;
      document.getElementById("formError").innerHTML = `<div class="form-error" role="alert">${esc(e.message)}</div>`;
    }
  };
}

/* ---------------------------------------------------------- router */
async function route() {
  stopTimers();
  const hash = location.hash || "#/";
  window.scrollTo(0, 0);
  try {
    let m;
    if ((m = hash.match(/^#\/place\/(\d+)/))) await viewPlace(m[1]);
    else if (hash.startsWith("#/login")) viewAuth("login");
    else if (hash.startsWith("#/register")) viewAuth("register");
    else if (hash.startsWith("#/add")) await viewAdd();
    else await viewHome();
  } catch (e) {
    $app.innerHTML = `<div class="empty"><h3>Something went wrong</h3><p>${esc(e.message)}</p><button class="btn" onclick="location.reload()">Try again</button></div>`;
  }
}

window.addEventListener("hashchange", route);
(async function init() {
  try { state.user = (await api.get("/api/auth/me")).user; } catch (_) {}
  renderNav();
  route();
})();