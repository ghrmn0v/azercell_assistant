/* Ümumi köməkçilər, marşrutlaşdırma, düzən, modal və bildirişlər */
window.$ = s => document.querySelector(s);
window.$$ = s => [...document.querySelectorAll(s)];
window.esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
window.azn = q => (q / 100).toFixed(2).replace(".", ",") + " AZN";
window.gbf = g => (g < 1 ? Math.round(g * 1000) + " MB" : String(+g.toFixed(1)).replace(".", ",") + " GB");
window.ussd = s => esc(s).replace(/(\*[\d*#]+#|\b2525\b|\*1111|\b1001\b|\b2112\b|\b7575\b|\b1005\b|\b112\b)/g, '<span class="code">$1</span>');

window.api = async (path, body) => {
  const r = await fetch(path, body === undefined ? {} : {method:"POST", headers:{"Content-Type":"application/json"}, body:JSON.stringify(body)});
  let j = null; try { j = await r.json(); } catch (_) {}
  if (!r.ok) throw Object.assign(new Error((j && j.error) || ("HTTP " + r.status)), {status:r.status, body:j});
  return j;
};

window.toast = (text, kind = "") => {
  const t = document.createElement("div"); t.className = "toast " + kind; t.textContent = text;
  $("#toasts").appendChild(t); setTimeout(() => t.remove(), 3800);
};

window.modal = ({title, body, foot = "", wide = false, onMount}) => {
  const m = document.createElement("div"); m.className = "modal";
  m.innerHTML = `<div class="box ${wide ? "wide" : ""}" role="dialog" aria-modal="true" aria-label="${esc(title)}">
    <div class="mh"><h2 class="grow">${esc(title)}</h2><button class="btn ghost sm" data-close aria-label="Bağla">✕</button></div>
    <div class="mb">${body}</div>${foot ? `<div class="mf">${foot}</div>` : ""}</div>`;
  const close = () => { m.remove(); document.removeEventListener("keydown", onKey); };
  const onKey = e => { if (e.key === "Escape") close(); };
  m.addEventListener("click", e => { if (e.target === m || e.target.closest("[data-close]")) close(); });
  document.addEventListener("keydown", onKey);
  document.body.appendChild(m); onMount && onMount(m, close);
  return close;
};

window.App = (() => {
  const S = {role: null, fixture: localStorage.getItem("hp.fx") || "split", sid: null, acct: null, purchases: 0, events: [], tickets: [], agentMsgs: [], lang: "az"};
  const customerNav = [
    ["overview", "Ana səhifə", "⌂"], ["packages", "Paketlərim", "▦"], ["explore", "Paketləri araşdır", "◈"],
    ["usage", "İstifadə statistikası", "▤"], ["tx", "Əməliyyatlar", "⇄"], ["assistant", "AI köməkçi", "✦"],
    ["support", "Dəstək", "☏"], ["settings", "Ayarlar", "⚙"]];
  const agentNav = [
    ["inbox", "Gələnlər", "✉"], ["mine", "Mənə təyin olunan", "◉"], ["unassigned", "Təyin olunmayan", "○"], ["all", "Bütün söhbətlər", "≡"],
    ["pending", "Gözləyən", "◔"], ["resolved", "Həll olunmuş", "✓"], ["customers", "Müştərilər", "☺"],
    ["kb", "Bilik bazası", "▥"], ["analytics", "Analitika", "▲"], ["asettings", "Ayarlar", "⚙"]];

  async function ensureSession(force) {
    if (S.sid && !force) return;
    const j = await api("/ui/session", {fixture: S.fixture});
    S.sid = j.session_id; S.acct = j.state; S.events = []; S.purchases = 0; S.tickets = []; S.agentMsgs = [];
    Assistant.reset();
  }
  async function refresh() {
    if (!S.sid) return;
    const j = await api("/ui/session?sid=" + encodeURIComponent(S.sid));
    if (j.state) S.acct = j.state;
    S.purchases = j.purchases || 0; S.events = j.events || []; S.tickets = j.tickets || []; S.agentMsgs = j.agent_messages || [];
  }

  function shell(role, active, content, title, actions = "") {
    const nav = role === "c" ? customerNav : agentNav;
    const p = Data.persona(S.fixture);
    const who = role === "c"
      ? `<div class="avatar">${esc(p.name.split(" ").map(x => x[0]).join(""))}</div><div class="t"><b>${esc(p.name)}</b><span class="tiny muted">${esc(p.phone)} · demo</span></div>`
      : `<div class="avatar">NƏ</div><div class="t"><b>Nərmin Əhmədova</b><span class="tiny muted">Dəstək əməkdaşı · demo</span></div>`;
    $("#app").innerHTML = `<div class="shell">
      <aside class="side" id="side">
        <div class="brand"><span class="logo">H</span><div>HackProp<small>${role === "c" ? "Müştəri portalı" : "Əməkdaş paneli"}</small></div></div>
        <nav class="nav">${nav.map(([k, l, i]) => `<a href="#/${role}/${k}" class="${k === active ? "on" : ""}"><span class="ico">${i}</span>${l}${k === "inbox" && role === "a" ? `<span class="cnt" id="inboxCnt"></span>` : ""}</a>`).join("")}</nav>
        <div class="grow"></div>
        <a class="btn ghost sm" href="#/">↺ Mühiti dəyiş</a>
        <div class="who">${who}</div>
      </aside>
      <main class="main">
        <div class="topbar"><button class="btn ghost menu-btn" id="menuBtn" aria-label="Menyu">☰</button><h2 class="grow">${esc(title)}</h2>${actions}</div>
        <div id="view">${content}</div>
      </main></div>`;
    $("#menuBtn").onclick = () => $("#side").classList.toggle("open");
  }

  function entry() {
    S.role = null;
    $("#app").innerHTML = `<div class="entry"><div class="wrap">
      <div class="brand" style="padding:0 0 10px"><span class="logo">H</span><div>HackProp<small>Telekom müştəri təcrübəsi platforması</small></div></div>
      <h1>Hansı mühitə daxil olursunuz?</h1>
      <p class="muted">Bu, sınaq versiyasıdır. Hesab məlumatları HackProp sınaq hesab xidmətindən gəlir, ödənişlər şərtidir. Adlar və nömrələr demo məqsədlidir.</p>
      <div class="roles">
        <div class="role"><div class="t">Müştəri portalı</div>
          <ul><li>Balans, tarif və paketlər</li><li>Paket kataloqu, müqayisə, AI tövsiyə</li><li>AI köməkçi: mətn və səs, təsdiqli aktivləşdirmə</li><li>Əməliyyatlar və dəstək</li></ul>
          <div class="small muted" style="margin-top:4px">Sınaq müştərisini seçin:</div>
          <div class="grid" style="gap:6px;max-height:230px;overflow:auto" id="personas">${Data.PERSONAS.map(p => `
            <button class="persona ${p.fixture === S.fixture ? "on" : ""}" data-fx="${p.fixture}"><span class="avatar">${esc(p.name.split(" ").map(x => x[0]).join(""))}</span>
            <span style="text-align:left;flex:1"><b style="display:block;font-size:13px">${esc(p.name)}</b><span class="tiny muted">${esc(p.desc)}</span></span></button>`).join("")}</div>
          <button class="btn primary" id="goC" style="align-self:flex-start">Portala daxil ol</button></div>
        <div class="role"><div class="t">Əməkdaş paneli</div>
          <ul><li>Müraciətlər qutusu (portaldakı real söhbətlər daxil)</li><li>Müştəri konteksti və razılıq izi</li><li>AI Copilot: xülasə, cavab təklifi, bilik bazası</li><li>Müştərilər, bilik bazası, analitika</li></ul>
          <p class="small muted">AI cavab təklif edir, amma heç vaxt özü göndərmir: son qərar əməkdaşındır.</p>
          <button class="btn secondary" id="goA" style="align-self:flex-start;margin-top:auto">Panelə daxil ol</button></div>
      </div></div></div>`;
    $$("#personas .persona").forEach(b => b.onclick = () => { S.fixture = b.dataset.fx; localStorage.setItem("hp.fx", S.fixture); $$("#personas .persona").forEach(x => x.classList.toggle("on", x === b)); });
    $("#goC").onclick = async () => { S.sid = null; await ensureSession(true); location.hash = "#/c/overview"; };
    $("#goA").onclick = () => { location.hash = "#/a/inbox"; };
  }

  async function route() {
    const [, role, page, arg] = (location.hash || "#/").split("/");
    try {
      if (role === "c") {
        S.role = "c";
        if (!S.sid) await ensureSession(true);
        await Portal.render(page || "overview", arg);
      } else if (role === "a") {
        S.role = "a";
        await Agent.render(page || "inbox", arg);
      } else entry();
    } catch (e) {
      console.error(e);
      const v = $("#view") || $("#app");
      v.innerHTML = `<div class="page"><div class="card"><div class="empty"><b>Məlumat yüklənmədi</b>${esc(e.status === 502 ? "Sınaq hesab xidməti (service.py) işləmir. Onu işə salıb səhifəni yeniləyin." : e.message)}<div style="margin-top:12px"><button class="btn secondary" onclick="location.reload()">Yenidən cəhd et</button></div></div></div></div>`;
    }
    window.scrollTo(0, 0);
  }
  function start() { addEventListener("hashchange", route); route(); }
  return {S, start, shell, refresh, ensureSession, route};
})();
