/* Əməkdaş paneli: müraciətlər, söhbət, müştəri konteksti, AI Copilot, müştərilər, bilik bazası, analitika.
   Real: portalda aparılan söhbətlər və hesab məlumatı. Demo: işarələnmiş nümunə söhbətlər və trend. */
window.Agent = (() => {
  let convs = [], sel = null, info = null, cop = null, mode = "reply", listQ = "", prio = "all", demo = JSON.parse(JSON.stringify(Data.DEMO_CONVS));
  const ME = "Nərmin";  // daxil olmuş əməkdaş (Ayarlar: Nərmin Əhmədova)

  async function loadConvs() {
    let real = [];
    try { real = await api("/ui/sessions"); } catch (_) {}
    convs = real.map(r => { const p = Data.persona(r.fixture);
      return {id: r.session_id, real: true, name: p.name, phone: p.phone + " · #" + r.session_id.slice(-4).toUpperCase(), status: r.status === "pending" ? "pending" : r.status, assignee: r.assignee,
        priority: r.crisis ? "urgent" : r.status === "pending" ? "high" : r.pending ? "high" : "normal", last: r.last, unread: r.status !== "resolved" && !r.assignee,
        ts: new Date(r.ts * 1000).toLocaleTimeString("az", {hour: "2-digit", minute: "2-digit"}), crisis: r.crisis, count: r.count, paid: r.paid, fixture: r.fixture,
        queuedAt: r.queued_at || null, handoff: r.handoff}; })
      .concat(demo.map((d, i) => { if (d.queuedAt === undefined) d.queuedAt = d.status !== "resolved" && !d.assignee ? Date.now() / 1000 - 60 * (d.waitMin || 3 + i * 4) : null;
        return {...d, last: d.msgs[d.msgs.length - 1][1]}; }));
  }
  const PR = {urgent: ["bad", "Təcili"], high: ["warn", "Yüksək"], normal: ["", "Normal"], low: ["", "Aşağı"]};
  const ST = {open: ["info", "Açıq"], pending: ["warn", "Gözləyir"], resolved: ["ok", "Həll olunub"]};

  const RANK = {urgent: 0, high: 1, normal: 2, low: 3};
  const waitS = c => c.queuedAt && !c.assignee && c.status !== "resolved" ? Math.max(0, Date.now() / 1000 - c.queuedAt) : null;
  const fmtWait = s => s < 60 ? "<1 dəq" : Math.floor(s / 60) + " dəq";
  const slaCls = s => s >= 600 ? "bad" : s >= 300 ? "warn" : "info";
  // real portal müştəriləri həmişə demo nümunələrdən qabaqda; daxilində prioritet, sonra ən çox gözləyən
  const queue = () => convs.filter(c => waitS(c) !== null).sort((a, b) => (a.demo ? 1 : 0) - (b.demo ? 1 : 0) || RANK[a.priority] - RANK[b.priority] || a.queuedAt - b.queuedAt);

  function filtered(view) {
    return convs.filter(c => (view === "mine" ? c.assignee === ME : view === "unassigned" ? !c.assignee : view === "pending" ? c.status === "pending" : view === "resolved" ? c.status === "resolved" : view === "inbox" ? c.status !== "resolved" : true)
      && (prio === "all" || c.priority === prio) && (!listQ || (c.name + c.phone + c.last).toLowerCase().includes(listQ.toLowerCase())))
      .sort((a, b) => (a.demo ? 1 : 0) - (b.demo ? 1 : 0) || RANK[a.priority] - RANK[b.priority] || (a.queuedAt || 9e12) - (b.queuedAt || 9e12));  // real əvvəl, prioritet, ən çox gözləyən
  }

  function listCol(view) {
    const list = filtered(view);
    return `<div class="listhd"><div class="search"><input class="input" id="cq" placeholder="Ad, nömrə, mesaj" value="${esc(listQ)}"></div>
      <div style="display:flex;gap:6px;align-items:center"><select class="input" id="cprio" style="flex:1"><option value="all">Bütün prioritetlər</option>${Object.entries(PR).map(([k, [, l]]) => `<option value="${k}" ${prio === k ? "selected" : ""}>${l}</option>`).join("")}</select>
      <button class="btn ghost sm" id="creload" title="Yenilə">↻</button></div>
      ${(() => { const q = queue(); const longest = q.length ? Math.max(...q.map(waitS)) : 0;
        return `<div class="qbar"><div class="small"><b>Növbədə: ${q.length}</b>${q.length ? ` · ən uzun gözləmə <span class="badge ${slaCls(longest)}">${fmtWait(longest)}</span>` : " · gözləyən yoxdur"}</div>
        <button class="btn primary sm" id="qnext" ${q.length ? "" : "disabled"}>Növbəti müraciəti götür</button></div>`; })()}</div>
      ${list.map(c => `<button class="conv ${sel && sel.id === c.id ? "on" : ""}" data-conv="${esc(c.id)}">
        <div class="r1">${c.unread ? '<span class="unread"></span>' : ""}<b>${esc(c.name)}</b><span class="tiny muted">${esc(c.ts)}</span></div>
        <div class="tiny muted">${esc(c.phone)}</div><div class="pv">${esc(c.last)}</div>
        <div class="r3"><span class="badge ${ST[c.status]?.[0] || ""}">${ST[c.status]?.[1] || c.status}</span>${c.priority !== "normal" ? `<span class="badge ${PR[c.priority][0]}">${PR[c.priority][1]}</span>` : ""}
        <span class="badge">${c.assignee ? "👤 " + esc(c.assignee) : "təyin olunmayıb"}</span>${waitS(c) !== null ? `<span class="badge ${slaCls(waitS(c))}" title="Növbədə gözləmə (SLA: 5 dəq sarı, 10 dəq qırmızı)">⏱ ${fmtWait(waitS(c))}</span>` : ""}${c.handoff ? '<span class="badge warn">operator istəyir</span>' : ""}${c.demo ? '<span class="badge demo">demo</span>' : '<span class="badge teal">portal</span>'}</div></button>`).join("")
        || '<div class="empty"><b>Söhbət yoxdur</b>Müştəri portalında AI köməkçiyə yazın: söhbət burada görünəcək.</div>'}`;
  }

  function timeline() {
    if (!sel) return `<div class="empty" style="margin:auto"><b>Söhbət seçin</b>Soldakı siyahıdan müştəri söhbətini açın.</div>`;
    const items = [];
    if (sel.real && info) {
      (info.history || []).forEach(([r, t]) => items.push(r === "user" ? `<div class="tmsg c"><div class="w">Müştəri</div>${esc(t)}</div>` : r === "agent" ? `<div class="tmsg a"><div class="w">Əməkdaş</div>${esc(t)}</div>` : `<div class="tmsg b"><div class="w">AI köməkçi</div>${esc(t)}</div>`));
      (info.events || []).filter(e => ["paid", "rejected", "recovered", "cancel"].includes(e.kind)).forEach(e => items.push(`<div class="tsys">${esc(e.t)} · ${esc(e.text)}</div>`));
      (info.notes || []).forEach(n => items.push(`<div class="tnote"><div class="w">Daxili qeyd · ${esc(n.author)} · ${esc(n.t)} · müştəri görmür</div>${esc(n.text)}</div>`));
    } else {
      sel.msgs.forEach(([r, t]) => items.push(r === "user" ? `<div class="tmsg c"><div class="w">Müştəri</div>${esc(t)}</div>` : r === "agent" ? `<div class="tmsg a"><div class="w">Əməkdaş</div>${esc(t)}</div>` : `<div class="tmsg b"><div class="w">AI köməkçi</div>${esc(t)}</div>`));
      (sel.notes || []).forEach(n => items.push(`<div class="tnote"><div class="w">Daxili qeyd · ${esc(n.author)} · ${esc(n.t)} · müştəri görmür</div>${esc(n.text)}</div>`));
    }
    return `<div class="th"><button class="btn ghost sm menu-back" id="backList" aria-label="Siyahıya qayıt">←</button><div class="grow"><b>${esc(sel.name)}</b> ${sel.demo ? '<span class="badge demo">demo</span>' : ""}<div class="tiny muted">${esc(sel.phone)}${sel.real ? " · portal söhbəti" : ""}</div></div>
      <select class="input" id="tstatus" aria-label="Status">${Object.entries(ST).map(([k, [, l]]) => `<option value="${k}" ${sel.status === k ? "selected" : ""}>${l}</option>`).join("")}</select>
      <select class="input" id="tassign" aria-label="Təyin et"><option value="">Təyin olunmayıb</option>${[ME, "Kənan", "Ləman", "Orxan"].map(a => `<option ${sel.assignee === a ? "selected" : ""}>${a}</option>`).join("")}</select>
      <button class="btn primary sm" id="tresolve">✓ Həll olundu</button></div>
      ${sel.crisis ? '<div class="note-demo" style="margin:10px 18px 0;background:var(--bad-soft);border-color:#f0c9c6;color:#9c2f2a">Diqqət: söhbətdə özünəzərər və ya zorakılıq ifadəsi var. Prioritetlə baxın, 112-yə yönləndirmə tövsiyə olunub.</div>' : ""}
      <div class="tl" id="tl">${items.join("") || '<div class="tsys">Mesaj yoxdur</div>'}</div>
      <div class="acomp ${mode === "note" ? "note" : ""}"><div class="modes"><div class="seg"><button class="${mode === "reply" ? "on" : ""}" data-mode="reply">Cavab</button><button class="${mode === "note" ? "on" : ""}" data-mode="note">Daxili qeyd</button></div>
        <span class="tiny muted" style="align-self:center">${mode === "note" ? "Qeyd müştəriyə göndərilmir" : "Mesaj müştərinin portalında görünəcək"}</span></div>
        <textarea class="input" id="acomp" placeholder="${mode === "note" ? "Komanda üçün qeyd…" : "Müştəriyə cavab yazın…"}"></textarea>
        <div class="row"><span class="tiny muted" id="acount">0 simvol</span><span style="flex:1"></span><button class="btn ghost sm" id="aclear">Təmizlə</button><button class="btn primary" id="asend">${mode === "note" ? "Qeydi saxla" : "Göndər"}</button></div></div>`;
  }

  function copilotCol() {
    if (!sel) return `<div class="empty">Söhbət seçiləndə müştəri konteksti və AI Copilot burada görünəcək.</div>`;
    const a = sel.real ? info?.state : null, t = Data.byId(a ? a.tariff : sel.tariff);
    const ev = sel.real ? (info?.events || []).filter(e => e.kind === "paid" || e.kind === "rejected").slice(-3) : [];
    return `<div class="sec"><h3>Müştəri</h3>
        <div class="kv"><span>Ad</span><span>${esc(sel.name)}</span></div><div class="kv"><span>Nömrə</span><span>${esc(sel.phone)}</span></div>
        ${a ? `<div class="kv"><span>Mobil balans</span><b class="num">${azn(a.mobile_q)}</b></div><div class="kv"><span>Pulqabı</span><b class="num">${azn(a.wallet_q)}</b></div>
          <div class="kv"><span>Tarif</span><span>${esc(t ? t.name : a.tariff)}</span></div><div class="kv"><span>Xətt</span>${a.line_status === "active" ? '<span class="badge ok">aktiv</span>' : '<span class="badge bad">birtərəfli bağlı</span>'}</div>
          ${(a.packs || []).map(p => `<div class="kv"><span>${esc(Data.byId(p.pack_id)?.name || p.pack_id)}</span><span>${p.used_pct}% · ${p.auto_renew ? "yenilənir" : "yenilənmir"}</span></div>`).join("")}
          ${ev.length ? `<div class="tiny muted" style="margin-top:8px">Son əməliyyatlar</div>${ev.map(e => `<div class="tiny">${esc(e.t)} · ${esc(e.text.slice(0, 90))}</div>`).join("")}` : ""}
          ${(info.tickets || []).length ? `<div class="tiny muted" style="margin-top:8px">Açıq müraciət: ${info.tickets.map(x => esc(x.id + " · " + x.category)).join(", ")}</div>` : ""}`
          : `<div class="kv"><span>Tarif</span><span>${esc(t ? t.name : "—")}</span></div><div class="note-demo" style="margin-top:8px">Demo müştəri: hesab məlumatı yoxdur.</div>`}
      </div>
      <div class="sec"><h3>✦ AI Copilot ${cop?.ai ? '<span class="badge info">model</span>' : cop ? '<span class="badge">qaydalar</span>' : ""}<span style="flex:1"></span><button class="btn ghost sm" id="copRe">↻ Yenidən</button></h3>
        ${cop ? `<div class="tiny muted">Xülasə</div><div class="aibox" style="margin-bottom:10px">${esc(cop.summary || "")}</div>
          <div class="tiny muted">Cavab təklifi · göndərməzdən əvvəl yoxlayın</div><div class="aibox">${esc(cop.reply || "")}</div>
          <div style="display:flex;gap:6px;margin-top:8px"><button class="btn secondary sm" id="copIns">Cavaba əlavə et</button><button class="btn ghost sm" id="copCopy">Köçür</button></div>
          ${(cop.signals || []).length ? `<div class="tiny muted" style="margin-top:10px">Siqnallar (AI ehtimalı, fakt deyil)</div>${cop.signals.map(s => `<span class="badge warn" style="margin:3px 3px 0 0">${esc(s)}</span>`).join("")}` : ""}`
          : '<div class="skeleton" style="width:90%"></div><div class="skeleton" style="width:70%;margin-top:8px"></div>'}</div>
      <div class="sec"><h3>Növbəti addım</h3>${cop ? (cop.actions || []).map(x => `<div class="act"><b>${esc(x.title)}</b><span class="muted">${esc(x.why)}</span> ${(x.src || []).map(s => `<span class="src">${s}</span>`).join(" ")}</div>`).join("") || '<span class="small muted">Tövsiyə yoxdur</span>' : ""}</div>
      <div class="sec"><h3>Bilik bazası</h3><div class="search" style="margin-bottom:6px"><input class="input" id="kbq" placeholder="Bilik bazasında axtar"></div>
        <div id="kbres">${cop ? (cop.kb || []).map(k => kbHit(k)).join("") || '<span class="small muted">Uyğun bölmə tapılmadı</span>' : ""}</div></div>`;
  }
  const kbHit = k => `<div class="kbhit"><span class="src">${esc(k.id)}</span> <b>${esc(k.title)}</b><div class="muted">${esc(k.text.slice(0, 140))}${k.text.length > 140 ? "…" : ""}</div><a href="#/a/kb/${esc(k.id)}" class="tiny">Məqaləni aç</a> · <button class="tiny" style="color:var(--teal)" data-cite="${esc(k.id)}">Cavaba istinad et</button></div>`;

  async function openConv(id) {
    sel = convs.find(c => c.id === id); info = null; cop = null; mode = "reply";
    if (!sel) return;
    sel.unread = false;
    if (sel.real) info = await api("/ui/session?sid=" + encodeURIComponent(id));
    drawWork();
    try { cop = await api("/ui/copilot", sel.real ? {session_id: id} : {history: sel.msgs}); } catch (_) { cop = {summary: "Copilot hazırda əlçatan deyil.", reply: "", actions: [], kb: []}; }
    drawWork(true);
  }

  function drawWork(keepText) {
    const txt = keepText && $("#acomp") ? $("#acomp").value : "";
    $("#thread").innerHTML = timeline(); $("#copi").innerHTML = copilotCol();
    if (txt && $("#acomp")) $("#acomp").value = txt;
    const tl = $("#tl"); tl && (tl.scrollTop = tl.scrollHeight);
    $$(".conv").forEach(b => b.classList.toggle("on", sel && b.dataset.conv === sel.id));
    if (innerWidth <= 860) { $(".list-col").classList.toggle("hide-m", !!sel); $("#thread").classList.toggle("hide-m", !sel); }
    bindWork();
  }

  async function save(patch) {
    if (sel.real) { info = await api("/ui/agent", {session_id: sel.id, author: ME, ...patch}); Object.assign(sel, {status: info.status, assignee: info.assignee}); }
    else { if (patch.status) sel.status = patch.status; if ("assignee" in patch) sel.assignee = patch.assignee || null;
      if (patch.note) sel.notes.push({t: new Date().toLocaleTimeString("az", {hour: "2-digit", minute: "2-digit"}), author: ME, text: patch.note});
      if (patch.agent_reply) sel.msgs.push(["agent", patch.agent_reply]); const d = demo.find(x => x.id === sel.id); Object.assign(d, sel); }
  }

  function bindWork() {
    const c = $("#acomp");
    if (c) c.oninput = () => $("#acount").textContent = c.value.length + " simvol";
    $$("[data-mode]").forEach(b => b.onclick = () => { mode = b.dataset.mode; drawWork(true); });
    const send = $("#asend"); if (send) send.onclick = async () => {
      const v = c.value.trim(); if (!v) { toast("Mətn boşdur", "bad"); return; }
      await save(mode === "note" ? {note: v} : {agent_reply: v, status: sel.status === "resolved" ? "open" : sel.status});
      c.value = ""; toast(mode === "note" ? "Daxili qeyd saxlanıldı" : "Cavab göndərildi", "ok"); drawWork(); };
    const cl = $("#aclear"); if (cl) cl.onclick = () => { c.value = ""; };
    const ts = $("#tstatus"); if (ts) ts.onchange = async e => { await save({status: e.target.value}); toast("Status: " + ST[e.target.value][1]); await refreshList(); };
    const ta = $("#tassign"); if (ta) ta.onchange = async e => { await save({assignee: e.target.value}); toast(e.target.value ? "Təyin olundu: " + e.target.value : "Təyinat götürüldü"); await refreshList(); };
    const tr = $("#tresolve"); if (tr) tr.onclick = async () => { await save({status: "resolved"}); toast("Həll olundu kimi işarələndi", "ok"); await refreshList(); drawWork(); };
    const bl = $("#backList"); if (bl) bl.onclick = () => { sel = null; $(".list-col").classList.remove("hide-m"); $("#thread").classList.add("hide-m"); };
    const ins = $("#copIns"); if (ins) ins.onclick = () => { mode = "reply"; drawWork(true); $("#acomp").value = cop.reply; $("#acomp").focus(); toast("Təklif cavaba əlavə olundu, göndərməzdən əvvəl yoxlayın"); };
    const cp = $("#copCopy"); if (cp) cp.onclick = () => { navigator.clipboard && navigator.clipboard.writeText(cop.reply); toast("Köçürüldü"); };
    const re = $("#copRe"); if (re) re.onclick = async () => { cop = null; drawWork(true); cop = await api("/ui/copilot", sel.real ? {session_id: sel.id} : {history: sel.msgs}).catch(() => ({summary: "Xəta", reply: "", actions: [], kb: []})); drawWork(true); };
    const kq = $("#kbq"); if (kq) kq.onchange = async () => { const rows = await api("/ui/kb?q=" + encodeURIComponent(kq.value)); $("#kbres").innerHTML = rows.slice(0, 5).map(kbHit).join("") || '<span class="small muted">Tapılmadı</span>'; bindCite(); };
    bindCite();
  }
  function bindCite() { $$("[data-cite]").forEach(b => b.onclick = () => { const c = $("#acomp"); if (!c) return; c.value = (c.value ? c.value + " " : "") + `(${b.dataset.cite})`; c.focus(); }); }

  async function refreshList() { const view = location.hash.split("/")[2] || "inbox"; await loadConvs(); const l = $(".list-col"); if (l) { l.innerHTML = listCol(view); bindList(view); } }
  function bindList(view) {
    $$(".conv").forEach(b => b.onclick = () => openConv(b.dataset.conv));
    $("#cq").onchange = e => { listQ = e.target.value; refreshList(); };
    $("#cprio").onchange = e => { prio = e.target.value; refreshList(); };
    $("#creload").onclick = async () => { await refreshList(); toast("Siyahı yeniləndi"); };
    const qn = $("#qnext"); if (qn) qn.onclick = async () => {
      const top = queue()[0]; if (!top) { toast("Növbədə gözləyən müraciət yoxdur"); return; }
      const waited = fmtWait(waitS(top));
      sel = top; await save({assignee: ME, status: "open"}); sel.queuedAt = null;
      const d = demo.find(x => x.id === top.id); if (d) d.queuedAt = null;
      toast(`${top.name} sizə təyin olundu (gözləmə: ${waited})`, "ok");
      await refreshList(); await openConv(top.id); };
    const cnt = $("#inboxCnt"); if (cnt) cnt.textContent = convs.filter(c => c.status !== "resolved").length;
  }

  let autoT = null, liveT = null;
  async function liveThread() {  // açıq söhbətə müştərinin yeni mesajları canlı düşsün
    if (!sel || !sel.real || !$("#tl")) return;
    try {
      const j = await api("/ui/session?sid=" + encodeURIComponent(sel.id));
      const before = (info && info.history || []).length;
      if ((j.history || []).length !== before || (j.notes || []).length !== (info && info.notes || []).length) {
        const fresh = (j.history || []).slice(before).filter(([r]) => r === "user");
        info = j; drawWork(true); if (fresh.length) toast("Müştəridən yeni mesaj");
      }
    } catch (_) {}
  }
  async function workspace(view, arg) {
    clearInterval(autoT); clearInterval(liveT);
    liveT = setInterval(() => { if (!location.hash.startsWith("#/a/")) { clearInterval(liveT); return; } liveThread(); }, 3000);
    autoT = setInterval(() => { if (!location.hash.startsWith("#/a/") || !$(".list-col")) { clearInterval(autoT); return; }
      if (document.activeElement && document.activeElement.id === "cq") return; refreshList(); }, 10000);
    await loadConvs();
    const titles = {inbox: "Gələnlər", mine: "Mənə təyin olunan", unassigned: "Təyin olunmayan", all: "Bütün söhbətlər", pending: "Gözləyən", resolved: "Həll olunmuş"};
    App.shell("a", view, `<div class="ag"><div class="col list-col">${listCol(view)}</div><div class="col thread hide-m" id="thread"></div><div class="col copi copi-col" id="copi"></div></div>`, titles[view],
      `<span class="badge teal">${convs.filter(c => c.real).length} portal söhbəti</span><span class="badge demo">${demo.length} demo</span>`);
    bindList(view);
    if (arg) await openConv(decodeURIComponent(arg)); else if (sel && convs.find(c => c.id === sel.id)) await openConv(sel.id); else { sel = null; drawWork(); $("#thread").classList.remove("hide-m"); }
  }

  async function customers() {
    await loadConvs();
    App.shell("a", "customers", `<div class="page"><div class="page-head"><div class="grow"><h1>Müştərilər</h1><p>Portal sessiyaları (real sınaq hesabları) və demo müştərilər</p></div></div>
      <div class="filters"><div class="search" style="width:300px"><input class="input" id="custQ" placeholder="Ad və ya nömrə"></div></div>
      <div class="card"><table class="tbl"><thead><tr><th>Müştəri</th><th>Nömrə</th><th>Mənbə</th><th>Status</th><th>Son müraciət</th><th></th></tr></thead><tbody id="custBody"></tbody></table></div></div>`, "Müştərilər");
    const draw = q => { $("#custBody").innerHTML = convs.filter(c => !q || (c.name + c.phone).toLowerCase().includes(q.toLowerCase())).map(c => `<tr class="click" data-cust="${esc(c.id)}"><td><b>${esc(c.name)}</b></td><td>${esc(c.phone)}</td><td>${c.demo ? '<span class="badge demo">demo</span>' : '<span class="badge teal">portal</span>'}</td><td><span class="badge ${ST[c.status]?.[0]}">${ST[c.status]?.[1]}</span></td><td class="small">${esc(c.last.slice(0, 70))}</td><td><span class="btn ghost sm">Profil →</span></td></tr>`).join("") || '<tr><td colspan="6"><div class="empty">Müştəri yoxdur</div></td></tr>';
      $$("[data-cust]").forEach(r => r.onclick = () => profile(r.dataset.cust)); };
    draw(""); $("#custQ").oninput = e => draw(e.target.value);
  }
  async function profile(id) {
    const c = convs.find(x => x.id === id); let inf = null;
    if (c.real) inf = await api("/ui/session?sid=" + encodeURIComponent(id));
    const a = inf?.state, t = Data.byId(a ? a.tariff : c.tariff);
    modal({title: c.name, wide: true, body: `<div class="grid g2"><div><h3 style="margin-bottom:6px">Hesab</h3>${a ? `<div class="kv"><span>Mobil balans</span><b>${azn(a.mobile_q)}</b></div><div class="kv"><span>Pulqabı</span><b>${azn(a.wallet_q)}</b></div><div class="kv"><span>Tarif</span><span>${esc(t?.name || a.tariff)}</span></div><div class="kv"><span>Xətt</span><span>${a.line_status === "active" ? "aktiv" : "birtərəfli bağlı"}</span></div>${(a.packs || []).map(p => `<div class="kv"><span>${esc(Data.byId(p.pack_id)?.name || p.pack_id)}</span><span>${p.used_pct}%</span></div>`).join("")}` : '<div class="note-demo">Demo müştəri: hesab məlumatı yoxdur.</div>'}</div>
      <div><h3 style="margin-bottom:6px">Dəstək tarixçəsi</h3><div class="kv"><span>Status</span><span>${ST[c.status]?.[1]}</span></div><div class="kv"><span>Mesaj sayı</span><span>${c.real ? c.count : c.msgs.length}</span></div>${c.real ? `<div class="kv"><span>Alışlar</span><span>${c.paid}</span></div>` : ""}${(inf?.tickets || []).map(x => `<div class="kv"><span>${esc(x.id)}</span><span>${esc(x.category)}</span></div>`).join("")}${(inf?.notes || c.notes || []).map(n => `<div class="tnote" style="margin-top:6px"><div class="w">${esc(n.author)} · ${esc(n.t)}</div>${esc(n.text)}</div>`).join("")}</div></div>`,
      foot: `<a class="btn primary" href="#/a/all/${encodeURIComponent(id)}" data-close>Söhbəti aç</a>`});
  }

  async function kb(arg) {
    const rows = await api("/ui/kb");
    if (arg) {
      const r = rows.find(x => x.id === decodeURIComponent(arg));
      App.shell("a", "kb", `<div class="page kbart"><a href="#/a/kb" class="small">← Bilik bazası</a>${r ? `<h1 style="margin:10px 0 4px">${esc(r.title)}</h1><div class="small muted"><span class="src">${esc(r.id)}</span> · ${esc(r.topic)} · ${r.scope === "optional" ? "əlavə bölmə" : r.scope === "policy" ? "yarış qaydası" : "əsas bölmə"} · versiya ${esc(r.version)}</div><p>${ussd(r.text)}</p>
        <div class="card"><div class="bd small"><b>Bu mövzuda digər bölmələr</b>${rows.filter(x => x.topic === r.topic && x.id !== r.id).map(x => `<div style="margin-top:6px"><a href="#/a/kb/${esc(x.id)}">${esc(x.id)} · ${esc(x.title)}</a></div>`).join("")}</div></div>` : '<div class="empty">Məqalə tapılmadı</div>'}</div>`, "Bilik bazası");
      return;
    }
    const topics = [...new Set(rows.map(r => r.topic))];
    App.shell("a", "kb", `<div class="page"><div class="page-head"><div class="grow"><h1>Bilik bazası</h1><p>${rows.length} bölmə · köməkçinin istinad etdiyi mənbələr</p></div></div>
      <div class="filters"><div class="search" style="width:340px"><input class="input" id="kbQ" placeholder="Axtar: rominq, 95%, pulqabı…"></div>
        <select class="input" id="kbT"><option value="">Bütün kateqoriyalar</option>${topics.map(t => `<option>${esc(t)}</option>`).join("")}</select></div>
      <div class="card"><table class="tbl"><thead><tr><th>Kod</th><th>Başlıq</th><th>Kateqoriya</th><th>Növ</th></tr></thead><tbody id="kbBody"></tbody></table></div></div>`, "Bilik bazası");
    const draw = async () => { const q = $("#kbQ").value.trim(), tp = $("#kbT").value; const list = (q ? await api("/ui/kb?q=" + encodeURIComponent(q)) : rows).filter(r => !tp || r.topic === tp);
      $("#kbBody").innerHTML = list.map(r => `<tr class="click" onclick="location.hash='#/a/kb/${esc(r.id)}'"><td><span class="src">${esc(r.id)}</span></td><td><b>${esc(r.title)}</b><div class="tiny muted">${esc(r.text.slice(0, 110))}…</div></td><td class="small">${esc(r.topic)}</td><td><span class="badge">${r.scope === "optional" ? "əlavə" : r.scope === "policy" ? "qayda" : "əsas"}</span></td></tr>`).join("") || '<tr><td colspan="4"><div class="empty">Tapılmadı</div></td></tr>'; };
    $("#kbQ").onchange = draw; $("#kbT").onchange = draw; draw();
  }

  async function analytics() {
    await loadConvs();
    const real = convs.filter(c => c.real), open = real.filter(c => c.status !== "resolved").length, res = real.filter(c => c.status === "resolved").length;
    const paid = real.reduce((s, c) => s + (c.paid || 0), 0), esc_ = real.filter(c => c.status === "pending").length, crisis = real.filter(c => c.crisis).length;
    const T = Data.DEMO_TREND, mx = Math.max(...T.conv);
    App.shell("a", "analytics", `<div class="page"><div class="page-head"><div class="grow"><h1>Analitika</h1><p>Portal sessiyalarından real göstəricilər və işarələnmiş demo trend</p></div></div>
      <div class="grid g4">${[["Portal söhbətləri", real.length, "bu serverdə"], ["Açıq", open, "həll olunmamış"], ["Həll olunmuş", res, real.length ? Math.round(100 * res / real.length) + "%" : "—"], ["Operatora ötürülmə", esc_, real.length ? Math.round(100 * esc_ / real.length) + "% · dəstək müraciəti" : "—"],
        ["Alışlar", paid, "təsdiqlə aktivləşdirilən"], ["Təhlükəsizlik siqnalı", crisis, "böhran ifadəsi olan söhbət"], ["AI ilə cavablanan", real.length ? "100%" : "—", "hər müştəri mesajına köməkçi cavab verir"], ["Orta cavab vaxtı", "ölçülmür", "sorğu jurnalı saxlanmır"]]
        .map(([l, v, s]) => `<div class="card kpi"><div class="bd"><div class="label">${l}</div><div class="val num">${v}</div><div class="sub">${s}</div></div></div>`).join("")}</div>
      <div class="card" style="margin-top:16px"><div class="hd"><h3 class="grow">Gündəlik söhbətlər və AI dəstəyi</h3><span class="badge demo">demo məlumat</span></div><div class="bd">
        <svg viewBox="0 0 700 220" style="width:100%;height:220px" role="img" aria-label="Demo trend qrafiki">${T.days.map((d, i) => { const x = 40 + i * 92, h1 = 160 * T.conv[i] / mx, h2 = 160 * T.ai[i] / mx;
          return `<rect x="${x}" y="${180 - h1}" width="30" height="${h1}" rx="3" fill="#cfe6e2"><title>${d}: ${T.conv[i]} söhbət</title></rect><rect x="${x + 34}" y="${180 - h2}" width="30" height="${h2}" rx="3" fill="#1f7a6d"><title>${d}: ${T.ai[i]} AI ilə</title></rect><text x="${x + 32}" y="200" text-anchor="middle" font-size="11" fill="#737b85">${d}</text>`; }).join("")}
          <line x1="30" y1="180" x2="690" y2="180" stroke="#e8ebef"/></svg>
        <div class="small muted"><span style="display:inline-block;width:10px;height:10px;background:#cfe6e2;border-radius:2px"></span> Cəmi söhbət &nbsp; <span style="display:inline-block;width:10px;height:10px;background:#1f7a6d;border-radius:2px"></span> AI ilə həll · Real API qoşulanda bu qrafik canlı məlumatla əvəzlənəcək.</div></div></div></div>`, "Analitika");
  }

  function asettings() {
    App.shell("a", "asettings", `<div class="page"><div class="page-head"><div class="grow"><h1>Ayarlar</h1></div></div><div class="note-demo" style="margin-bottom:14px">Demo: əməkdaş ayarları bu brauzerdə saxlanılır.</div>
      <div class="grid g2"><div class="card"><div class="hd"><h3>Profil</h3></div><div class="bd"><div class="kv"><span>Ad</span><span>Nərmin Əhmədova</span></div><div class="kv"><span>Rol</span><span>Dəstək əməkdaşı</span></div><div class="kv"><span>Növbə</span><span>09:00 – 18:00</span></div></div></div>
      <div class="card"><div class="hd"><h3>AI Copilot</h3></div><div class="bd">${[["copAuto", "Söhbət açılanda xülasəni avtomatik hazırla", true], ["copKb", "Bilik bazası nəticələrini göstər", true]].map(([k, l, d]) => `<label class="kv" style="cursor:pointer"><span>${l}</span><input type="checkbox" ${JSON.parse(localStorage.getItem("hp." + k) ?? d) ? "checked" : ""} onchange="localStorage.setItem('hp.${k}',this.checked);toast('Saxlanıldı')"></label>`).join("")}
        <div class="kv"><span>Avtomatik göndərmə</span><span class="badge">söndürülüb · həmişə əməkdaş təsdiqləyir</span></div></div></div></div></div>`, "Ayarlar");
  }

  async function render(page, arg) {
    if (["inbox", "mine", "unassigned", "all", "pending", "resolved"].includes(page)) return workspace(page, arg);
    if (page === "customers") return customers();
    if (page === "kb") return kb(arg);
    if (page === "analytics") return analytics();
    if (page === "asettings") return asettings();
    return workspace("inbox");
  }
  return {render};
})();
