/*
 * Embeddable support chat widget.
 * Drop this on any page:
 *   <script src="https://YOUR_HOST/widget.js"
 *           data-site-id="1"
 *           data-api="https://YOUR_HOST"
 *           data-accent="#2f6f5e"
 *           data-title="Ask us anything"></script>
 * Self-contained: injects its own styles, no dependencies.
 */
(function () {
  var script = document.currentScript;
  var SITE_ID = script.getAttribute("data-site-id");
  var API = (script.getAttribute("data-api") || "").replace(/\/$/, "");
  var ACCENT = script.getAttribute("data-accent") || "#2f6f5e";
  var TITLE = script.getAttribute("data-title") || "Ask us anything";

  var css =
    ".wcb-btn{position:fixed;bottom:22px;right:22px;width:56px;height:56px;border-radius:50%;" +
    "background:" + ACCENT + ";color:#fff;border:none;cursor:pointer;box-shadow:0 6px 22px rgba(0,0,0,.22);" +
    "font-size:24px;z-index:2147483000;display:flex;align-items:center;justify-content:center}" +
    ".wcb-panel{position:fixed;bottom:90px;right:22px;width:376px;max-width:calc(100vw - 44px);height:520px;" +
    "max-height:calc(100vh - 120px);background:#fff;border-radius:16px;box-shadow:0 12px 48px rgba(0,0,0,.24);" +
    "display:none;flex-direction:column;overflow:hidden;z-index:2147483000;font-family:system-ui,-apple-system,sans-serif}" +
    ".wcb-open{display:flex}" +
    ".wcb-head{background:" + ACCENT + ";color:#fff;padding:14px 16px;font-weight:600;font-size:15px}" +
    ".wcb-log{flex:1;overflow-y:auto;padding:16px;background:#f7f8f7}" +
    ".wcb-msg{margin-bottom:12px;font-size:14px;line-height:1.5;max-width:85%;padding:10px 12px;border-radius:12px}" +
    ".wcb-user{background:" + ACCENT + ";color:#fff;margin-left:auto;border-bottom-right-radius:4px}" +
    ".wcb-bot{background:#fff;color:#1a1a1a;border:1px solid #e6e6e6;border-bottom-left-radius:4px}" +
    ".wcb-cite{display:block;margin-top:8px;font-size:12px}" +
    ".wcb-cite a{color:" + ACCENT + ";text-decoration:none;display:block;margin-top:3px}" +
    ".wcb-cite a:hover{text-decoration:underline}" +
    ".wcb-foot{display:flex;border-top:1px solid #eee;padding:10px}" +
    ".wcb-in{flex:1;border:1px solid #ddd;border-radius:10px;padding:10px 12px;font-size:14px;outline:none}" +
    ".wcb-in:focus{border-color:" + ACCENT + "}" +
    ".wcb-send{background:" + ACCENT + ";color:#fff;border:none;border-radius:10px;margin-left:8px;padding:0 16px;cursor:pointer;font-size:14px}" +
    ".wcb-send:disabled{opacity:.5;cursor:default}" +
    ".wcb-dots span{display:inline-block;width:6px;height:6px;margin:0 2px;background:#bbb;border-radius:50%;animation:wcbb 1s infinite}" +
    ".wcb-dots span:nth-child(2){animation-delay:.2s}.wcb-dots span:nth-child(3){animation-delay:.4s}" +
    "@keyframes wcbb{0%,60%,100%{opacity:.3}30%{opacity:1}}";

  var style = document.createElement("style");
  style.textContent = css;
  document.head.appendChild(style);

  var btn = el("button", "wcb-btn", "\u2709");
  var panel = el("div", "wcb-panel");
  panel.innerHTML =
    '<div class="wcb-head">' + esc(TITLE) + "</div>" +
    '<div class="wcb-log" id="wcb-log"></div>' +
    '<div class="wcb-foot">' +
    '<input class="wcb-in" id="wcb-in" placeholder="Type your question..." />' +
    '<button class="wcb-send" id="wcb-send">Send</button></div>';
  document.body.appendChild(btn);
  document.body.appendChild(panel);

  var log = panel.querySelector("#wcb-log");
  var input = panel.querySelector("#wcb-in");
  var send = panel.querySelector("#wcb-send");
  var greeted = false;

  btn.onclick = function () {
    panel.classList.toggle("wcb-open");
    if (panel.classList.contains("wcb-open")) {
      if (!greeted) { addBot("Hi! Ask me anything about this site."); greeted = true; }
      input.focus();
    }
  };
  send.onclick = ask;
  input.addEventListener("keydown", function (e) { if (e.key === "Enter") ask(); });

  function ask() {
    var q = input.value.trim();
    if (!q) return;
    addUser(q);
    input.value = "";
    send.disabled = true;
    var typing = addTyping();

    fetch(API + "/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ site_id: Number(SITE_ID), question: q }),
    })
      .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
      .then(function (data) {
        typing.remove();
        addBot(data.answer, data.citations);
      })
      .catch(function () {
        typing.remove();
        addBot("Something went wrong reaching support. Please try again in a moment.");
      })
      .finally(function () { send.disabled = false; input.focus(); });
  }

  function addUser(t) { push("wcb-user", esc(t)); }
  function addBot(t, cites) {
    var html = esc(t);
    if (cites && cites.length) {
      html += '<span class="wcb-cite">Sources:';
      cites.forEach(function (c) {
        html += '<a href="' + esc(c.url) + '" target="_blank" rel="noopener">' +
          esc(c.title || c.url) + "</a>";
      });
      html += "</span>";
    }
    push("wcb-bot", html);
  }
  function addTyping() {
    return push("wcb-bot", '<span class="wcb-dots"><span></span><span></span><span></span></span>');
  }
  function push(cls, html) {
    var m = el("div", "wcb-msg " + cls);
    m.innerHTML = html;
    log.appendChild(m);
    log.scrollTop = log.scrollHeight;
    return m;
  }
  function el(tag, cls, text) {
    var e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text) e.textContent = text;
    return e;
  }
  function esc(s) {
    return String(s == null ? "" : s).replace(/[&<>"']/g, function (c) {
      return { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" }[c];
    });
  }
})();
