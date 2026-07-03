/* SiteGPT — shared shell + helpers. Each page calls SiteGPT.init('<pageKey>', crumb). */
const API = ""; // served by the same FastAPI origin

// apply saved theme immediately so there's no flash of the wrong colors
document.documentElement.dataset.theme = localStorage.getItem("sitegpt_theme") || "light";

const NAV = [
  ["index",      "Sites",       "index.html",      '<path d="M3 7h18M3 12h18M3 17h18"/>'],
  ["dashboard",  "Dashboard",   "dashboard.html",  '<path d="M4 13h6V4H4zM14 20h6v-9h-6zM14 8h6V4h-6zM4 20h6v-4H4z"/>'],
  ["playground", "Playground",  "playground.html", '<path d="M21 15a2 2 0 0 1-2 2H8l-4 4V5a2 2 0 0 1 2-2h13a2 2 0 0 1 2 2z"/>'],
  ["evals",      "Evaluations", "evals.html",      '<path d="M9 11l3 3L22 4M21 12v7a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h11"/>'],
  ["install",    "Install",     "install.html",    '<path d="M16 18l6-6-6-6M8 6l-6 6 6 6"/>'],
];

const SiteGPT = {
  siteId(){ return localStorage.getItem("sitegpt_site"); },
  setSite(id){ localStorage.setItem("sitegpt_site", String(id)); },

  api(path, opts){
    return fetch(API + path, opts).then(r => {
      if (!r.ok) return r.text().then(t => { throw new Error(r.status + " " + t); });
      return r.json();
    });
  },

  toast(msg){
    let t = document.getElementById("toast");
    if (!t){ t = document.createElement("div"); t.id = "toast"; t.className = "toast"; document.body.appendChild(t); }
    t.textContent = msg; t.style.display = "block";
    clearTimeout(t._h); t._h = setTimeout(() => t.style.display = "none", 3400);
  },

  pct(x){ return x == null ? "\u2014" : (Math.round(x * 1000) / 10) + "%"; },
  esc(s){ return String(s == null ? "" : s).replace(/[&<>"]/g, c => ({ "&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;" }[c])); },

  async init(active, crumb){
    // adopt ?id= into stored state so links are shareable
    const q = new URLSearchParams(location.search).get("id");
    if (q) this.setSite(q);

    document.body.innerHTML = `
      <div class="layout">
        <aside class="sidebar">
          <div class="logo"><span class="mark">\u25C8</span>SiteGPT</div>
          <nav class="nav">${NAV.map(n =>
            `<a href="${n[2]}" class="${n[0]===active?'on':''}" data-key="${n[0]}">
               <svg viewBox="0 0 24 24">${n[3]}</svg><span>${n[1]}</span></a>`).join("")}</nav>
          <div class="side-foot">Crawl \u00b7 Chunk \u00b7 Retrieve<br>Re-Rank</div>
        </aside>
        <div class="main">
          <div class="topbar">
            <div class="crumb">${crumb || ""}</div>
            <div class="sp"></div>
            <span id="statusPill" class="pill work" style="display:none"></span>
            <button id="themeToggle" class="icon-btn" title="Toggle light/dark" aria-label="Toggle theme"></button>
            <select id="siteSwitch" class="site-switch"></select>
          </div>
          <div class="content" id="content"></div>
        </div>
      </div>`;

    await this.loadSwitcher(active);
    this.applyThemeIcon();
    const tt = document.getElementById("themeToggle");
    if (tt) tt.onclick = () => this.toggleTheme();
    return this.siteId();
  },

  toggleTheme(){
    const next = document.documentElement.dataset.theme === "dark" ? "light" : "dark";
    document.documentElement.dataset.theme = next;
    localStorage.setItem("sitegpt_theme", next);
    this.applyThemeIcon();
  },
  applyThemeIcon(){
    const btn = document.getElementById("themeToggle"); if (!btn) return;
    const dark = document.documentElement.dataset.theme === "dark";
    btn.innerHTML = dark
      ? '<svg viewBox="0 0 24 24"><circle cx="12" cy="12" r="4"/><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4"/></svg>'
      : '<svg viewBox="0 0 24 24"><path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8z"/></svg>';
  },

  async loadSwitcher(active){
    const sel = document.getElementById("siteSwitch");
    let sites = [];
    try { sites = await this.api("/api/sites"); } catch(e){}
    if (!sites.length){
      sel.innerHTML = `<option>No sites yet</option>`;
      return;
    }
    let cur = this.siteId();
    if (!cur || !sites.find(s => String(s.id) === String(cur))){
      cur = sites[0].id; this.setSite(cur);
    }
    sel.innerHTML = sites.map(s =>
      `<option value="${s.id}" ${String(s.id)===String(cur)?"selected":""}>${this.esc((s.title||s.url).slice(0,40))}</option>`
    ).join("");
    sel.onchange = () => {
      this.setSite(sel.value);
      // re-navigate so the whole page reloads for the new site (stay on same page unless on Sites)
      location.href = (active === "index" ? "dashboard.html" : location.pathname) + "?id=" + sel.value;
    };
    this.setStatus(sites.find(s => String(s.id) === String(cur)));
  },

  setStatus(site){
    const p = document.getElementById("statusPill");
    if (!p || !site) return;
    const map = { ready:"ready", crawling:"work", indexing:"work", failed:"fail" };
    p.style.display = "inline-block";
    p.className = "pill " + (map[site.status] || "work");
    p.textContent = site.status === "ready"
      ? `${site.n_pages} pages \u00b7 ${site.n_chunks} chunks`
      : site.status;
  },

  // guard pages that need a ready site
  async requireSite(){
    const id = this.siteId();
    if (!id){ document.getElementById("content").innerHTML =
      `<p class="empty">No site selected. <a href="index.html">Add or pick a site</a> first.</p>`; return null; }
    return id;
  },
};