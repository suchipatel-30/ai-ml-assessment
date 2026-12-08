/* Single-page app: login -> interests -> home (search + recommendations) | admin CMS. Talks to the FastAPI backend. */
const $ = (s, el = document) => el.querySelector(s);
const esc = (s) => String(s ?? "").replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c]));
const app = $("#app");
const state = { token: localStorage.getItem("token"), user: JSON.parse(localStorage.getItem("user") || "null") };
const ICON_CAM = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round"><path d="M4 8h3l2-2.5h6L17 8h3v11H4z"/><circle cx="12" cy="13" r="3.6"/></svg>`;
const ICON_SEARCH = `<svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round"><circle cx="11" cy="11" r="6.5"/><path d="M16 16l4.5 4.5"/></svg>`;

function toast(msg) { const t = $("#toast"); t.textContent = msg; t.classList.add("show"); clearTimeout(toast.t); toast.t = setTimeout(() => t.classList.remove("show"), 2600); }

async function api(path, { method = "GET", json, form, urlencoded } = {}) {
  const headers = {}; let body;
  if (state.token) headers.Authorization = "Bearer " + state.token;
  if (json) { headers["Content-Type"] = "application/json"; body = JSON.stringify(json); }
  if (form) body = form;
  if (urlencoded) { headers["Content-Type"] = "application/x-www-form-urlencoded"; body = new URLSearchParams(urlencoded); }
  const res = await fetch(path, { method, headers, body });
  if (res.status === 401 && state.token) { logout(); throw new Error("Session expired. Please sign in again."); }
  if (res.status === 204) return null;
  const data = await res.json().catch(() => ({}));
  if (!res.ok) throw new Error(typeof data.detail === "string" ? data.detail : (data.detail?.[0]?.msg || "Something went wrong"));
  return data;
}
function setSession(tok, user) { state.token = tok; state.user = user; localStorage.setItem("token", tok); localStorage.setItem("user", JSON.stringify(user)); }
function logout() { state.token = null; state.user = null; localStorage.clear(); location.hash = "#/login"; }
const money = (p) => (p == null ? "" : new Intl.NumberFormat(undefined, { style: "currency", currency: "USD" }).format(p));

/* ---------------- router ---------------- */
function route() {
  const r = location.hash.replace("#", "") || "/";
  if (!state.token) return r === "/register" ? authView(true) : authView(false);
  const u = state.user;
  if (u.role === "admin") return r === "/admin" ? adminView() : (location.hash = "#/admin");
  if (!u.onboarding_completed) return r === "/onboarding" ? onboardingView() : (location.hash = "#/onboarding");
  if (r === "/onboarding") return onboardingView(true);
  return homeView();
}
window.addEventListener("hashchange", route);

function shell(inner) {
  app.innerHTML = `<header class="topbar"><div class="topbar-in">
      <div class="brand" id="brand">look<i>book</i></div>
      <span class="who">${esc(state.user.full_name)}${state.user.role === "admin" ? " · admin" : ""}</span>
      ${state.user.role === "user" ? '<button class="btn small" id="edit-int">Edit interests</button>' : ""}
      <button class="btn small" id="logout">Sign out</button></div></header><main class="wrap">${inner}</main>`;
  $("#logout").onclick = logout;
  $("#brand").onclick = () => (location.hash = state.user.role === "admin" ? "#/admin" : "#/home");
  if ($("#edit-int")) $("#edit-int").onclick = () => (location.hash = "#/onboarding");
}

/* ---------------- auth ---------------- */
function authView(register) {
  app.innerHTML = `<div class="auth"><section class="auth-hero"><h1>Find it by how it looks.</h1>
    <p>Upload a photo or describe what you want. We match it against the catalogue and only show what actually fits.</p></section>
    <section class="auth-form"><form class="auth-card" id="f">
      <h2>${register ? "Create your account" : "Sign in"}</h2>
      <p class="sub">${register ? "It takes a few seconds." : "Welcome back."}</p>
      ${register ? '<div class="field"><label for="n">Full name</label><input id="n" required maxlength="120" autocomplete="name"></div>' : ""}
      <div class="field"><label for="e">Email</label><input id="e" type="email" required autocomplete="email"></div>
      <div class="field"><label for="p">Password</label><input id="p" type="password" required minlength="${register ? 8 : 1}" autocomplete="${register ? "new-password" : "current-password"}"></div>
      <div class="error" id="err"></div>
      <button class="btn primary" style="width:100%" id="go">${register ? "Create account" : "Sign in"}</button>
      <p class="sub" style="margin-top:16px">${register ? "Have an account?" : "New here?"}
        <button type="button" class="linklike" id="sw">${register ? "Sign in" : "Create an account"}</button></p>
    </form></section></div>`;
  $("#sw").onclick = () => (location.hash = register ? "#/login" : "#/register");
  $("#f").onsubmit = async (ev) => {
    ev.preventDefault(); $("#err").textContent = ""; $("#go").disabled = true;
    try {
      const data = register
        ? await api("/api/auth/register", { method: "POST", json: { email: $("#e").value, password: $("#p").value, full_name: $("#n").value } })
        : await api("/api/auth/login", { method: "POST", urlencoded: { username: $("#e").value, password: $("#p").value } });
      setSession(data.access_token, data.user);
      location.hash = "#/";
    } catch (e) { $("#err").textContent = e.message; $("#go").disabled = false; }
  };
}

/* ---------------- onboarding ---------------- */
async function onboardingView(editing = false) {
  shell(`<h1>${editing ? "Your interests" : "What are you into?"}</h1><p class="sub" style="color:var(--muted)">Tick the categories you like. Your home page starts with these and keeps adapting to what you search.</p><div class="spinner"></div>`);
  const [cats, picked] = await Promise.all([api("/api/categories"), api("/api/me/preferences")]);
  const sel = new Set(picked);
  const render = () => {
    $(".wrap").innerHTML = `<h1>${editing ? "Your interests" : "What are you into?"}</h1>
      <p style="color:var(--muted);margin:8px 0 24px">Tick the categories you like. Your home page starts with these and keeps adapting to what you search.</p>
      ${cats.length ? `<div class="chips" id="chips">${cats.map((c) => `<button class="chip" aria-pressed="${sel.has(c.id)}" data-id="${c.id}">${esc(c.name)}</button>`).join("")}</div>`
        : '<div class="empty"><strong>No categories yet</strong>An admin needs to add categories first.</div>'}
      <div class="row" style="margin-top:28px"><button class="btn primary" id="save" ${sel.size ? "" : "disabled"}>Save and continue</button>
      ${editing ? "" : '<button class="btn" id="skip">Skip for now</button>'}</div><div class="error" id="err"></div>`;
    document.querySelectorAll(".chip").forEach((b) => (b.onclick = () => { const id = +b.dataset.id; sel.has(id) ? sel.delete(id) : sel.add(id); render(); }));
    const done = async () => {
      try { await api("/api/me/preferences", { method: "PUT", json: { category_ids: [...sel] } }); state.user.onboarding_completed = true; setSession(state.token, state.user); location.hash = "#/home"; }
      catch (e) { $("#err").textContent = e.message; }
    };
    $("#save").onclick = done; if ($("#skip")) $("#skip").onclick = done;
  };
  render();
}

/* ---------------- shopper app: filters | products | gift advisor ---------------- */
const fmtCount = (n) => new Intl.NumberFormat().format(n);
const skeleton = (n = 8) => `<div class="grid">${Array.from({ length: n }, () => '<div class="card sk"><div class="sk-img"></div><div class="sk-line"></div><div class="sk-line short"></div></div>').join("")}</div>`;
const emptyBox = (title, text) => `<div class="empty"><strong>${esc(title)}</strong>${esc(text)}</div>`;

function card(p) {
  return `<button class="card" data-id="${p.id}"><div class="thumb"><img loading="lazy" src="${esc(p.thumbnail)}" alt="${esc(p.name)}"></div>
    <div class="meta"><span class="name">${esc(p.name)}</span><span class="sub">${esc(p.category_name)}${p.subcategory_name ? " · " + esc(p.subcategory_name) : ""}</span>
    ${p.price != null ? `<span class="price">${money(p.price)}</span>` : ""}</div></button>`;
}
const grid = (list) => `<div class="grid">${list.map(card).join("")}</div>`;
function bindCards(root, list) { const m = new Map(list.map((p) => [p.id, p])); root.querySelectorAll(".card[data-id]").forEach((c) => (c.onclick = () => openProduct(m.get(+c.dataset.id)))); }

/* Endless list: loads the next page when you scroll near the end. The number of items is whatever the server found. */
function infiniteList(container, fetchPage) {
  const gridEl = document.createElement("div"); gridEl.className = "grid";
  const sentinel = document.createElement("div"); sentinel.className = "sentinel";
  container.append(gridEl, sentinel);
  const reg = new Map(); let offset = 0, loading = false, done = false, io;
  gridEl.onclick = (e) => { const c = e.target.closest(".card[data-id]"); if (c) openProduct(reg.get(+c.dataset.id)); };
  const next = async () => {
    if (loading || done) return; loading = true;
    try {
      const { items, total } = await fetchPage(offset);
      items.forEach((p) => reg.set(p.id, p)); gridEl.insertAdjacentHTML("beforeend", items.map(card).join("")); offset += items.length;
      if (!items.length || offset >= total) { done = true; if (io) io.disconnect(); sentinel.remove(); }
    } finally { loading = false; }
  };
  io = new IntersectionObserver((es) => es[0].isIntersecting && next().catch(() => {}), { rootMargin: "600px" });
  next().then(() => { if (!done) io.observe(sentinel); }).catch(() => {});
}
function addSection(container, title, items) {
  const sec = document.createElement("section"); sec.className = "section fade";
  if (title) sec.innerHTML = `<h2>${esc(title)} <span class="count">${fmtCount(items.length)}</span></h2>`;
  const slot = document.createElement("div"); sec.appendChild(slot); container.appendChild(sec);
  infiniteList(slot, async (off) => ({ items: items.slice(off, off + 24), total: items.length }));
}

async function homeView() {
  app.innerHTML = `<header class="topbar"><div class="topbar-in wide">
      <div class="brand" id="brand" title="Home">look<i>book</i></div>
      <form class="searchbar" id="sf" role="search">
        <span class="img-chip hidden" id="imgchip"><img id="imgchip-img" alt=""><span>Photo</span></span>
        <input type="search" id="q" placeholder="Search products or describe what you need…" aria-label="Search products" maxlength="300" autocomplete="off">
        <button type="button" class="icon-btn hidden" id="clr" title="Clear search (Esc)" aria-label="Clear search">✕</button>
        <button type="button" class="icon-btn" id="cam" title="Search with a photo" aria-label="Search with a photo">${ICON_CAM}</button>
        <input type="file" id="file" accept="image/*" class="hidden">
        <button class="icon-btn go" aria-label="Search" title="Search">${ICON_SEARCH}</button></form>
      <span class="who">${esc(state.user.full_name)}</span><button class="btn small" id="edit-int">Interests</button><button class="btn small" id="logout">Sign out</button></div></header>
    <div class="app3"><aside class="filters" id="side"></aside><main class="center"><div class="toolbar" id="toolbar"></div><div id="out"></div></main><aside class="chatcol" id="chatcol"></aside></div>
    <div class="dock"><button class="btn" id="open-filters">☰ Filters</button><button class="btn primary" id="open-chat">🎁 Gift advisor</button></div><div class="scrim" id="scrim"></div>`;
  $("#logout").onclick = logout;
  $("#edit-int").onclick = () => (location.hash = "#/onboarding");

  const out = $("#out"), tb = $("#toolbar");
  const F = { category_id: null, subcategory_id: null, min_price: "", max_price: "", sort: "new" };
  let S = null, cats = [], mode = "home", token = 0, lastSig = "";   // token: ignore responses that arrive out of order

  const filterQS = () => { const p = new URLSearchParams(); if (F.category_id) p.set("category_id", F.category_id); if (F.subcategory_id) p.set("subcategory_id", F.subcategory_id);
    if (F.min_price !== "") p.set("min_price", F.min_price); if (F.max_price !== "") p.set("max_price", F.max_price); return p; };
  const anyFilter = () => F.category_id || F.min_price !== "" || F.max_price !== "";
  const fail = (e) => (out.innerHTML = `<div class="error">${esc(e.message)}</div>`);
  const refresh = () => (S ? runSearch() : anyFilter() ? browse() : showHome());

  /* ---- left: filters ---- */
  function renderSide() {
    $("#side").innerHTML = `<div class="side-head"><h3>Categories</h3><button class="linklike" id="clearf">Reset</button></div>
      <button class="cat ${!F.category_id ? "on" : ""}" data-c=""><span>All products</span><em>${fmtCount(cats.reduce((a, c) => a + c.product_count, 0))}</em></button>
      ${cats.filter((c) => c.product_count).map((c) => `<div><button class="cat ${F.category_id === c.id && !F.subcategory_id ? "on" : ""}" data-c="${c.id}"><span>${esc(c.name)}</span><em>${c.product_count}</em></button>
        ${F.category_id === c.id ? c.subcategories.filter((s) => s.product_count).map((s) => `<button class="cat sub ${F.subcategory_id === s.id ? "on" : ""}" data-s="${s.id}"><span>${esc(s.name)}</span><em>${s.product_count}</em></button>`).join("") : ""}</div>`).join("")}
      <h3>Price</h3><div class="price-row"><input id="pmin" type="number" min="0" placeholder="Min" value="${esc(F.min_price)}" aria-label="Minimum price"><span>–</span><input id="pmax" type="number" min="0" placeholder="Max" value="${esc(F.max_price)}" aria-label="Maximum price"></div>
      <button class="btn small primary" id="apply" style="margin-top:10px;width:100%">Apply price</button>`;
    document.querySelectorAll("#side [data-c]").forEach((b) => (b.onclick = () => { F.category_id = b.dataset.c ? +b.dataset.c : null; F.subcategory_id = null; closeDrawers(); renderSide(); refresh(); }));
    document.querySelectorAll("#side [data-s]").forEach((b) => (b.onclick = () => { F.subcategory_id = +b.dataset.s; closeDrawers(); renderSide(); refresh(); }));
    const price = () => { F.min_price = $("#pmin").value; F.max_price = $("#pmax").value; closeDrawers(); refresh(); };
    $("#apply").onclick = price; ["#pmin", "#pmax"].forEach((s) => $(s).addEventListener("keydown", (e) => e.key === "Enter" && price()));
    $("#clearf").onclick = () => { Object.assign(F, { category_id: null, subcategory_id: null, min_price: "", max_price: "" }); renderSide(); refresh(); };
  }

  /* ---- middle: toolbar (title, count, active filters, sort) ---- */
  function renderToolbar(title, count, opts = {}) {
    const chips = [], cat = cats.find((c) => c.id === F.category_id), sub = cat && cat.subcategories.find((s) => s.id === F.subcategory_id);
    if (cat) chips.push(["cat", cat.name]); if (sub) chips.push(["sub", sub.name]);
    if (F.min_price !== "" || F.max_price !== "") chips.push(["price", `${F.min_price || 0} – ${F.max_price || "any"}`]);
    const sorts = opts.sort === "search" ? [["relevance", "Most relevant"], ["price_asc", "Price: low to high"], ["price_desc", "Price: high to low"]] : opts.sort === "browse" ? [["new", "Newest"], ["price_asc", "Price: low to high"], ["price_desc", "Price: high to low"]] : null;
    const cur = opts.sort === "search" ? S.sort : F.sort;
    tb.innerHTML = `<div class="tb-left"><h2>${esc(title)}</h2>${count != null ? `<span class="count">${fmtCount(count)} item${count === 1 ? "" : "s"}</span>` : ""}</div>
      <div class="tb-chips">${chips.map(([k, t]) => `<button class="fchip" data-k="${k}">${esc(t)} ✕</button>`).join("")}${(opts.recent || []).map((q) => `<button class="fchip recent" data-q="${esc(q)}">↻ ${esc(q)}</button>`).join("")}</div>
      ${sorts ? `<select id="sortsel" aria-label="Sort">${sorts.map(([v, l]) => `<option value="${v}" ${cur === v ? "selected" : ""}>${l}</option>`).join("")}</select>` : ""}`;
    tb.querySelectorAll("[data-k]").forEach((b) => (b.onclick = () => { const k = b.dataset.k; if (k === "cat") { F.category_id = null; F.subcategory_id = null; } else if (k === "sub") F.subcategory_id = null; else { F.min_price = ""; F.max_price = ""; } renderSide(); refresh(); }));
    tb.querySelectorAll("[data-q]").forEach((b) => (b.onclick = () => { $("#q").value = b.dataset.q; $("#sf").requestSubmit(); }));
    if ($("#sortsel")) $("#sortsel").onchange = () => { if (opts.sort === "search") { S.sort = $("#sortsel").value; renderResults(); } else { F.sort = $("#sortsel").value; browse(); } };
  }

  /* ---- home: recommendations (refresh themselves as you browse) ---- */
  const sigOf = (d) => JSON.stringify(d.rows.map((r) => [r.key, r.products.map((p) => p.id)]));
  function renderHome(d, animate) {
    renderToolbar("Discover", null, { recent: d.recent_searches });
    out.innerHTML = d.rows.map((r) => `<section class="section ${animate ? "fade" : ""}"><h2>${esc(r.title)}</h2>${grid(r.products)}</section>`).join("") || emptyBox("Nothing here yet", "Products will appear once the catalogue has items.");
    bindCards(out, d.rows.flatMap((r) => r.products));
  }
  async function showHome() {
    mode = "home"; const my = ++token; renderToolbar("Discover", null); out.innerHTML = skeleton(8);
    let d; try { d = await api("/api/home"); } catch (e) { return fail(e); }
    if (my !== token) return; lastSig = sigOf(d); renderHome(d, false);
  }
  async function refreshRecs() {
    if (mode !== "home") return;
    try { const d = await api("/api/home"); if (mode !== "home") return; const sig = sigOf(d); if (sig === lastSig) return; lastSig = sig; renderHome(d, true); } catch { /* keep what is shown */ }
  }
  window.__refreshRecs = refreshRecs;

  /* ---- browse with filters ---- */
  function browse() {
    mode = "browse"; const my = ++token; out.innerHTML = "";
    const base = filterQS(); base.set("sort", F.sort); const cat = cats.find((c) => c.id === F.category_id);
    const title = cat ? cat.name : "Filtered products"; renderToolbar(title, null, { sort: "browse" });
    infiniteList(out, async (off) => {
      const p = new URLSearchParams(base); p.set("limit", 24); p.set("offset", off);
      const d = await api("/api/products?" + p);
      if (my === token) { renderToolbar(title, d.total, { sort: "browse" }); if (off === 0 && !d.total) out.insertAdjacentHTML("beforeend", emptyBox("No products match these filters", "Try a wider price range or another category.")); }
      return d;
    });
  }

  /* ---- search (text or photo) ---- */
  async function runSearch() {
    mode = "search"; const my = ++token; out.innerHTML = skeleton(8);
    renderToolbar(S.type === "text" ? `Results for “${S.q}”` : "Results for your photo", null);
    const qs = filterQS(); let data;
    try {
      if (S.type === "text") { qs.set("q", S.q); data = await api("/api/search/text?" + qs); }
      else { const fd = new FormData(); fd.append("file", S.file); data = await api("/api/search/image?" + qs, { method: "POST", form: fd }); }
    } catch (e) { return fail(e); }
    if (my !== token) return; S.data = data; renderResults();
  }
  function renderResults() {
    const d = S.data, label = S.type === "text" ? `“${S.q}”` : "your photo"; let list = d.results.slice();
    if (S.sort === "price_asc") list.sort((a, b) => (a.price ?? 1e12) - (b.price ?? 1e12)); else if (S.sort === "price_desc") list.sort((a, b) => (b.price ?? -1) - (a.price ?? -1));
    renderToolbar(S.type === "text" ? `Results for ${label}` : "Results for your photo", d.count, { sort: "search" });
    out.innerHTML = "";
    if (!d.count) { out.innerHTML = emptyBox("No products found", `Nothing in the catalogue matches ${label}${anyFilter() ? " with these filters" : ""}. Try different words or another photo.`); return; }
    if (S.type === "image" && S.sort === "relevance") {
      const best = list.filter((p) => p.tier === "match"), rel = list.filter((p) => p.tier !== "match");
      if (best.length) addSection(out, "Best matches", best);
      if (rel.length) addSection(out, best.length ? "Related items" : "No exact match, but these are related", rel);
    } else addSection(out, null, list);
    if (d.related.length) addSection(out, "Similar products you may like", d.related);
  }

  /* ---- search bar behaviour ---- */
  const syncBar = () => { const img = S && S.type === "image"; $("#imgchip").classList.toggle("hidden", !img); if (img) $("#imgchip-img").src = S.url; $("#clr").classList.toggle("hidden", !(S || $("#q").value)); };
  const clearSearch = () => { S = null; $("#q").value = ""; $("#file").value = ""; syncBar(); refresh(); };
  $("#clr").onclick = clearSearch;
  $("#q").addEventListener("input", syncBar);
  $("#q").addEventListener("keydown", (e) => e.key === "Escape" && clearSearch());
  $("#sf").onsubmit = (ev) => { ev.preventDefault(); const q = $("#q").value.trim(); if (q.length < 2) return; $("#file").value = ""; S = { type: "text", q, sort: "relevance" }; syncBar(); runSearch(); };
  $("#cam").onclick = () => $("#file").click();
  $("#file").onchange = () => { const f = $("#file").files[0]; if (!f) return; $("#q").value = ""; S = { type: "image", file: f, url: URL.createObjectURL(f), sort: "relevance" }; syncBar(); runSearch(); };
  $("#brand").onclick = () => { Object.assign(F, { category_id: null, subcategory_id: null, min_price: "", max_price: "" }); S = null; $("#q").value = ""; $("#file").value = ""; syncBar(); renderSide(); showHome(); };
  if (window.__homeKey) document.removeEventListener("keydown", window.__homeKey);
  window.__homeKey = (e) => { if (e.key === "/" && !/INPUT|TEXTAREA|SELECT/.test(document.activeElement.tagName)) { e.preventDefault(); $("#q") && $("#q").focus(); } };
  document.addEventListener("keydown", window.__homeKey);
  if (window.__homeVis) document.removeEventListener("visibilitychange", window.__homeVis);
  window.__homeVis = () => document.visibilityState === "visible" && window.__refreshRecs && window.__refreshRecs();
  document.addEventListener("visibilitychange", window.__homeVis);

  /* ---- small-screen drawers ---- */
  const closeDrawers = () => { $("#side").classList.remove("open"); $("#chatcol").classList.remove("open"); $("#scrim").classList.remove("show"); };
  $("#open-filters").onclick = () => { $("#side").classList.add("open"); $("#scrim").classList.add("show"); };
  $("#open-chat").onclick = () => { $("#chatcol").classList.add("open"); $("#scrim").classList.add("show"); };
  $("#scrim").onclick = closeDrawers;

  mountChat($("#chatcol"), closeDrawers);
  try { cats = await api("/api/categories"); } catch (e) { return fail(e); }
  renderSide(); showHome();
}

/* ---------------- right: gift advisor chat (Ollama / Qwen) ---------------- */
function mountChat(root, onClose) {
  root.innerHTML = `<div class="chat-head"><div><strong>🎁 Gift advisor</strong><small id="chat-sub">Tell me who it’s for</small></div><span style="flex:1"></span>
      <button class="btn small" id="chat-new">New chat</button><button class="btn small chat-x" id="chat-x" aria-label="Close">✕</button></div>
    <div class="chat-body" id="chat-body"></div>
    <form class="chat-form" id="chat-form"><input id="chat-in" placeholder="e.g. gift for my mother who loves cooking" maxlength="500" autocomplete="off"><button class="btn primary" id="chat-send">Send</button></form>`;
  const body = $("#chat-body"); let hist = [], busy = false;
  const scroll = () => (body.scrollTop = body.scrollHeight);
  const bubble = (role, text) => { body.insertAdjacentHTML("beforeend", `<div class="msg ${role}">${esc(text)}</div>`); scroll(); };
  function intro() {
    hist = []; body.innerHTML = "";
    bubble("bot", "Hi! Tell me who the gift is for, what they enjoy and your budget. I’ll pick the 5 best ideas from the store.");
    body.insertAdjacentHTML("beforeend", `<div class="chips" id="sugg">${["Gift for my mother who loves cooking", "Birthday gift for my brother under $100", "Anniversary gift for my wife, she likes jewellery"].map((t) => `<button class="chip link">${t}</button>`).join("")}</div>`);
    document.querySelectorAll("#sugg .chip").forEach((b) => (b.onclick = () => send(b.textContent)));
  }
  async function checkStatus() {
    try { const st = await api("/api/chat/status"); const ok = st.ollama && st.model_ready; $("#chat-sub").textContent = ok ? "Online · " + st.model : "Offline"; if (!ok) bubble("bot", "⚠️ The AI model isn’t ready. " + st.hint); } catch { /* ignore */ }
  }
  async function send(text) {
    text = text.trim(); if (!text || busy) return; busy = true; $("#chat-send").disabled = true; $("#chat-in").value = ""; if ($("#sugg")) $("#sugg").remove();
    bubble("user", text); hist.push({ role: "user", content: text });
    body.insertAdjacentHTML("beforeend", '<div class="msg bot typing" id="typing"><i></i><i></i><i></i></div>'); scroll();
    try {
      const r = await api("/api/chat", { method: "POST", json: { messages: hist } });
      $("#typing").remove(); bubble("bot", r.reply); hist.push({ role: "assistant", content: r.reply });
      if (r.picks.length) {
        body.insertAdjacentHTML("beforeend", `<div class="picks">${r.picks.map((x, i) => `<button class="pick" data-i="${i}"><img src="${esc(x.product.thumbnail)}" alt=""><div><b>${i + 1}. ${esc(x.product.name)}</b>
          <span>${x.product.price != null ? money(x.product.price) + " · " : ""}${esc(x.product.category_name)}</span><p>${esc(x.reason)}</p></div></button>`).join("")}</div>`);
        const last = body.querySelectorAll(".picks"); last[last.length - 1].querySelectorAll(".pick").forEach((el) => (el.onclick = () => { onClose(); openProduct(r.picks[+el.dataset.i].product); })); scroll();
      }
    } catch (e) { const t = $("#typing"); if (t) t.remove(); bubble("bot", "Sorry, " + e.message); }
    busy = false; $("#chat-send").disabled = false; $("#chat-in").focus();
  }
  $("#chat-x").onclick = onClose; $("#chat-new").onclick = intro;
  $("#chat-form").onsubmit = (ev) => { ev.preventDefault(); send($("#chat-in").value); };
  intro(); checkStatus();
}

/* ---------------- product detail ---------------- */
async function openProduct(p) {
  if (!p) return;
  api(`/api/products/${p.id}/view`, { method: "POST" }).then(() => window.__refreshRecs && window.__refreshRecs()).catch(() => {});
  const bg = document.createElement("div"); bg.className = "modal-bg";
  bg.innerHTML = `<div class="modal" role="dialog" aria-modal="true" aria-label="${esc(p.name)}"><button class="btn small close">✕ Close</button>
    <div class="detail"><div class="gallery"><img class="big" src="${esc(p.images[0].url)}" alt="${esc(p.name)}">
      <div class="thumbs">${p.images.map((i, k) => `<img src="${esc(i.url)}" alt="" class="${k ? "" : "on"}">`).join("")}</div></div>
      <div><p class="crumb">${esc(p.category_name)}${p.subcategory_name ? " › " + esc(p.subcategory_name) : ""}</p><h2>${esc(p.name)}</h2>
      ${p.price != null ? `<p class="bigprice">${money(p.price)}</p>` : ""}<p class="desc">${esc(p.description)}</p></div></div>
    <div class="section"><h2>Similar products</h2><div id="sim">${skeleton(4)}</div></div></div>`;
  document.body.appendChild(bg);
  const onKey = (e) => e.key === "Escape" && close();
  const close = () => { bg.remove(); document.removeEventListener("keydown", onKey); };
  document.addEventListener("keydown", onKey);
  bg.querySelector(".close").onclick = close; bg.onclick = (e) => e.target === bg && close();
  bg.querySelectorAll(".thumbs img").forEach((t) => (t.onclick = () => { bg.querySelector(".big").src = t.src; bg.querySelectorAll(".thumbs img").forEach((x) => x.classList.remove("on")); t.classList.add("on"); }));
  try {
    const sim = await api(`/api/products/${p.id}/similar?limit=12`); const box = $("#sim", bg);
    box.innerHTML = sim.length ? grid(sim) : '<p style="color:var(--muted)">No close matches yet.</p>';
    const m = new Map(sim.map((x) => [x.id, x])); box.querySelectorAll(".card[data-id]").forEach((c) => (c.onclick = () => { const item = m.get(+c.dataset.id); close(); openProduct(item); }));
  } catch { /* ignore */ }
}


/* ---------------- admin CMS ---------------- */
async function adminView(tab = "products") {
  shell(`<h1>Catalogue manager</h1><div id="stats" class="stats" style="margin-top:16px"></div>
    <div class="tabs"><button class="btn ${tab === "products" ? "primary" : ""}" data-t="products">Products</button><button class="btn ${tab === "categories" ? "primary" : ""}" data-t="categories">Categories</button></div><div id="tab"></div>`);
  document.querySelectorAll(".tabs .btn").forEach((b) => (b.onclick = () => adminView(b.dataset.t)));
  const st = await api("/api/admin/stats");
  $("#stats").innerHTML = Object.entries(st).map(([k, v]) => `<div class="stat"><b>${v}</b>${k}</div>`).join("");
  const cats = await api("/api/categories");
  tab === "categories" ? adminCategories(cats) : adminProducts(cats);
}

function adminCategories(cats) {
  $("#tab").innerHTML = `<div class="panel"><h3>New category</h3><form id="cf" class="row" style="margin-top:12px"><div class="field"><label>Name</label><input id="cn" required maxlength="100"></div>
    <div class="field"><label>Description (optional)</label><input id="cd"></div><button class="btn primary">Add category</button></form></div>
    <div class="panel">${cats.length ? cats.map((c) => `<div class="cat-item"><div class="row"><strong>${esc(c.name)}</strong><span style="flex:1"></span><button class="btn small danger" data-dc="${c.id}">Delete</button></div>
      <div class="chips" style="margin:10px 0">${c.subcategories.map((s) => `<span class="chip static">${esc(s.name)} <button class="linklike" data-ds="${s.id}" aria-label="Remove ${esc(s.name)}">×</button></span>`).join("") || '<span style="color:var(--muted)">No sub-categories</span>'}</div>
      <form class="row" data-sf="${c.id}"><input placeholder="New sub-category" required maxlength="100" style="padding:7px 10px;border:1px solid var(--line);border-radius:10px;background:var(--card)"><button class="btn small">Add sub-category</button></form></div>`).join("") : "<p>No categories yet.</p>"}</div>`;
  const go = (fn) => async (...a) => { try { await fn(...a); adminView("categories"); } catch (e) { toast(e.message); } };
  $("#cf").onsubmit = go(async (e) => { e.preventDefault(); await api("/api/admin/categories", { method: "POST", json: { name: $("#cn").value, description: $("#cd").value || null } }); });
  document.querySelectorAll("[data-dc]").forEach((b) => (b.onclick = go(async () => { if (confirm("Delete this category?")) await api(`/api/admin/categories/${b.dataset.dc}`, { method: "DELETE" }); })));
  document.querySelectorAll("[data-ds]").forEach((b) => (b.onclick = go(async () => api(`/api/admin/subcategories/${b.dataset.ds}`, { method: "DELETE" }))));
  document.querySelectorAll("[data-sf]").forEach((f) => (f.onsubmit = go(async (e) => { e.preventDefault(); await api("/api/admin/subcategories", { method: "POST", json: { category_id: +f.dataset.sf, name: f.querySelector("input").value } }); })));
}

async function adminProducts(cats) {
  const prods = await api("/api/admin/products");
  $("#tab").innerHTML = `<div class="panel"><h3>Add product</h3><form id="pf" style="margin-top:12px">
      <div class="row"><div class="field"><label>Name</label><input id="pn" required maxlength="200"></div><div class="field"><label>Price (optional)</label><input id="pp" type="number" step="0.01" min="0"></div></div>
      <div class="row"><div class="field"><label>Category</label><select id="pc" required><option value="">Select…</option>${cats.map((c) => `<option value="${c.id}">${esc(c.name)}</option>`).join("")}</select></div>
        <div class="field"><label>Sub-category</label><select id="ps"><option value="">None</option></select></div></div>
      <div class="field"><label>Description</label><textarea id="pd" rows="3"></textarea></div>
      <div class="field"><label>Images (1 to 4)</label><input id="pi" type="file" accept="image/*" multiple required></div><div id="pv" class="img-edit"></div>
      <div class="error" id="perr"></div><button class="btn primary" id="pgo">Add product</button></form></div>
    <div class="panel"><h3>Products (${prods.length})</h3><table class="table" style="margin-top:8px"><tbody>${prods.map((p) => `<tr><td><img src="${esc(p.thumbnail)}" alt=""></td>
      <td><strong>${esc(p.name)}</strong><br><span style="color:var(--muted);font-size:13px">${esc(p.category_name)}${p.subcategory_name ? " · " + esc(p.subcategory_name) : ""} · ${p.images.length} img</span></td>
      <td style="text-align:right"><button class="btn small" data-e="${p.id}">Edit</button> <button class="btn small danger" data-d="${p.id}">Remove</button></td></tr>`).join("") || "<tr><td>No products yet.</td></tr>"}</tbody></table></div>`;
  $("#pc").onchange = () => { const c = cats.find((x) => x.id === +$("#pc").value); $("#ps").innerHTML = '<option value="">None</option>' + (c ? c.subcategories.map((s) => `<option value="${s.id}">${esc(s.name)}</option>`).join("") : ""); };
  $("#pi").onchange = () => { if ($("#pi").files.length > 4) { toast("Maximum 4 images"); $("#pi").value = ""; $("#pv").innerHTML = ""; return; } $("#pv").innerHTML = [...$("#pi").files].map((f) => `<img src="${URL.createObjectURL(f)}" alt="">`).join(""); };
  $("#pf").onsubmit = async (ev) => {
    ev.preventDefault(); $("#perr").textContent = ""; $("#pgo").disabled = true; $("#pgo").textContent = "Embedding images…";
    const fd = new FormData(); fd.append("name", $("#pn").value); fd.append("description", $("#pd").value); fd.append("category_id", $("#pc").value);
    if ($("#ps").value) fd.append("subcategory_id", $("#ps").value); if ($("#pp").value) fd.append("price", $("#pp").value);
    [...$("#pi").files].forEach((f) => fd.append("images", f));
    try { await api("/api/admin/products", { method: "POST", form: fd }); toast("Product added"); adminView("products"); }
    catch (e) { $("#perr").textContent = e.message; $("#pgo").disabled = false; $("#pgo").textContent = "Add product"; }
  };
  document.querySelectorAll("[data-d]").forEach((b) => (b.onclick = async () => { if (!confirm("Remove this product and its images?")) return; try { await api(`/api/admin/products/${b.dataset.d}`, { method: "DELETE" }); toast("Product removed"); adminView("products"); } catch (e) { toast(e.message); } }));
  document.querySelectorAll("[data-e]").forEach((b) => (b.onclick = () => editProduct(prods.find((p) => p.id === +b.dataset.e), cats)));
}

function editProduct(p, cats) {
  const bg = document.createElement("div"); bg.className = "modal-bg";
  const draw = () => {
    bg.innerHTML = `<div class="modal"><button class="btn small close">Close</button><h2 style="margin-bottom:16px">Edit product</h2>
      <form id="ef"><div class="field"><label>Name</label><input id="en" value="${esc(p.name)}" required></div><div class="field"><label>Description</label><textarea id="ed" rows="4">${esc(p.description)}</textarea></div>
      <div class="row"><div class="field"><label>Price</label><input id="ep" type="number" step="0.01" value="${p.price ?? ""}"></div>
      <div class="field"><label>Status</label><select id="ea"><option value="true" ${p.is_active ? "selected" : ""}>Visible</option><option value="false" ${p.is_active ? "" : "selected"}>Hidden</option></select></div></div>
      <button class="btn primary">Save changes</button></form>
      <h3 style="margin:22px 0 10px">Images (${p.images.length}/4)</h3><div class="img-edit">${p.images.map((i) => `<figure><img src="${esc(i.url)}" alt=""><button class="btn small danger" data-di="${i.id}">×</button></figure>`).join("")}</div>
      ${p.images.length < 4 ? '<div class="field" style="margin-top:12px"><label>Add image</label><input type="file" id="ai" accept="image/*"></div>' : ""}</div>`;
    bg.querySelector(".close").onclick = () => { bg.remove(); adminView("products"); };
    bg.querySelector("#ef").onsubmit = async (ev) => { ev.preventDefault(); const fd = new FormData(); fd.append("name", $("#en", bg).value); fd.append("description", $("#ed", bg).value); fd.append("is_active", $("#ea", bg).value); if ($("#ep", bg).value) fd.append("price", $("#ep", bg).value);
      try { p = await api(`/api/admin/products/${p.id}`, { method: "PUT", form: fd }); toast("Saved"); draw(); } catch (e) { toast(e.message); } };
    bg.querySelectorAll("[data-di]").forEach((b) => (b.onclick = async () => { try { p = await api(`/api/admin/products/${p.id}/images/${b.dataset.di}`, { method: "DELETE" }); draw(); } catch (e) { toast(e.message); } }));
    if ($("#ai", bg)) $("#ai", bg).onchange = async (ev) => { const fd = new FormData(); fd.append("image", ev.target.files[0]); try { toast("Embedding image…"); p = await api(`/api/admin/products/${p.id}/images`, { method: "POST", form: fd }); draw(); } catch (e) { toast(e.message); } };
  };
  document.body.appendChild(bg); draw();
}

route();
