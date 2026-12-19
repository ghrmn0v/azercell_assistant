/* Müştəri portalı. Hesab məlumatı real (sınaq hesab xidməti), kataloq bilik bazasından. */
window.Portal = (() => {
  const S = App.S;
  let compare = new Set(), exploreState = {type: "all", sort: "rec", maxPrice: 100, minGb: 0, days: "all", need: 10};

  const tariff = () => Data.byId(S.acct?.tariff);
  const blocked = () => S.acct && S.acct.line_status !== "active";
  const lastPack = () => (S.acct?.packs || []).slice(-1)[0];
  const per28 = x => ({gb: x.gb * 28 / x.days, q: Math.round(x.q * 28 / x.days)});

  function eligibility(p) {
    if (!S.acct) return {ok: false, label: "Hesab yüklənmir", cls: ""};
    if (p.type === "tariff") return {ok: false, label: "Tarif: kodla keçid", cls: "", tariff: true};
    if (!p.buy) return {ok: false, label: "Kodla qoşulma", cls: "", code: true};
    if (blocked()) return {ok: false, label: "Xətt bağlıdır", cls: "bad", why: "LINE-03"};
    const lp = lastPack(), cur = lp && Data.byId(lp.pack_id);
    if (cur && cur.gb > p.gb && lp.used_pct < 95) return {ok: false, label: `95% şərti (${lp.used_pct}%)`, cls: "bad", why: "NET-24"};
    const tot = S.acct.mobile_q + S.acct.wallet_q;
    if (tot < p.q) return {ok: false, label: `${azn(p.q - tot)} çatmır`, cls: "bad", why: "HP-05"};
    if (S.acct.mobile_q < p.q) return {ok: true, label: `Pulqabı ${azn(p.q - S.acct.mobile_q)}`, cls: "warn"};
    return {ok: true, label: "Mobil balans bəs edir", cls: "ok"};
  }

  function miniAccount() {
    const a = S.acct; if (!a) return "";
    const t = tariff(), p = Data.persona(S.fixture);
    return `<div class="card"><div class="bd"><div class="small muted">${esc(p.name)}</div>
      <div class="grid g2" style="gap:10px;margin:10px 0"><div><div class="tiny muted">Mobil balans</div><b class="num" style="font-size:18px">${azn(a.mobile_q)}</b></div>
      <div><div class="tiny muted">Pulqabı</div><b class="num" style="font-size:18px;color:#a06a12">${azn(a.wallet_q)}</b></div></div>
      <div class="kv"><span>Tarif</span><span>${esc(t ? t.name : a.tariff)}</span></div>
      <div class="kv"><span>Xətt</span>${a.line_status === "active" ? '<span class="badge ok dotb">aktiv</span>' : '<span class="badge bad dotb">birtərəfli bağlı</span>'}</div>
      ${(a.packs || []).map(x => `<div class="kv"><span>${esc(Data.byId(x.pack_id)?.name || x.pack_id)}</span><span>${x.used_pct}% istifadə</span></div>`).join("")}
      </div></div>${trail(true)}`;
  }

  function trail(compact) {
    const ev = S.events || [];
    const N = {quote: "Təklif", consent: "Razılıq", call: "Hesab xidməti", paid: "Ödəniş", cancel: "Ləğv", rejected: "Rədd", recovered: "Bərpa"};
    return `<div class="card" style="margin-top:12px"><div class="hd"><h3 class="grow">Razılıq izi</h3><span class="tiny muted">hər ödəniş addımı</span></div><div class="bd">
      ${ev.length ? ev.slice(compact ? -6 : -40).map(e => `<div class="list-row" style="align-items:flex-start;padding:7px 0"><span class="badge ${e.kind === "paid" ? "ok" : e.kind === "rejected" || e.kind === "cancel" ? "bad" : e.kind === "recovered" ? "warn" : "teal"}">${N[e.kind] || e.kind}</span><div class="small" style="flex:1">${esc(e.text)}<div class="tiny muted">${esc(e.t)}</div></div></div>`).join("")
        : '<div class="small muted">Təklif verildikdən sonra razılıq, ödəniş və qəbz addımları burada görünəcək.</div>'}</div></div>`;
  }

  function insights() {
    const a = S.acct, out = []; if (!a) return out;
    const t = tariff();
    if (blocked()) out.push(["bad", "!", "Xəttiniz birtərəfli bağlıdır", "Ən azı 1 AZN yükləyin. Bağlı xətdə paket və tarif aktivləşmir (LINE-03, LINE-04)."]);
    (a.packs || []).forEach(p => { const pk = Data.byId(p.pack_id); if (!pk) return;
      if (p.used_pct >= 80) out.push(["warn", "↗", `${pk.name} paketi bitmək üzrədir`, `${p.used_pct}% istifadə olunub, təxminən ${gbf(pk.gb * (100 - p.used_pct) / 100)} qalıb.`]);
      else out.push(["info", "i", `${pk.name}: ${gbf(pk.gb * (100 - p.used_pct) / 100)} qalıb`, `${p.used_pct}% istifadə olunub. ${p.auto_renew ? "Avtomatik yenilənir." : "Müddəti bitəndə yenilənməyəcək (NET-25)."}`]); });
    if (t && a.mobile_q < t.q) out.push(["warn", "₼", "Balans tarifin yenilənməsinə çatmır", `${t.name} ${azn(t.q)}-dir, mobil balansınız ${azn(a.mobile_q)}. Tarif balans kifayət edənə qədər gözləyir (TAR-05).`]);
    if (!a.roaming_active) out.push(["info", "✈", "Rominq bağlıdır", "Xaricə səfərdən əvvəl Azercell tətbiqində aktivləşdirin (ROAM-01)."]);
    out.push(["info", "◷", "İstifadə tarixçəsi yoxdur", "Sınaq hesabı keçmiş istifadəni vermir, ona görə istifadə proqnozu göstərmirik."]);
    return out;
  }

  /* ---------- səhifələr ---------- */
  function overview() {
    const a = S.acct; if (!a) return `<div class="page"><div class="empty"><b>Hesab yüklənir…</b></div></div>`;
    const t = tariff(), p = Data.persona(S.fixture), packs = a.packs || [];
    const seed = [...(S.fixture || "x")].reduce((x, c) => x + c.charCodeAt(0), 0);
    const demo = (base, k) => Math.max(18, Math.min(88, base + ((seed * k) % 21) - 10));  // təxmini göstərici (sınaq hesabı qalığı vermir)
    const pk = packs[0] && Data.byId(packs[0].pack_id);
    const gbTot = (t ? t.gb : 0) + (pk ? pk.gb : 0);
    const netLeftPct = pk ? 100 - packs[0].used_pct : demo(56, 3);
    const minLeft = demo(70, 5), smsLeft = demo(60, 7);
    const card = (ico, name, left, tot, unit, pct, foot, badge = "") => `<div class="ucard"><div class="uh"><span>${ico}</span><b>${name}</b>${badge}</div>
      <div class="ul"><b>${left} ${unit} qaldı</b><span> / ${tot} ${unit} limit</span><em>${pct}% ${name === "İnternet" ? "istifadə olunub" : "qalıb"}</em></div>
      <div class="ubar"><i style="width:${pct}%"></i></div><div class="uf">${foot}</div></div>`;
    const ins = insights().find(x => x[0] !== "info") || insights()[0];
    const tr = Array.from({length: 30}, (_, k) => 140 + ((seed * (k + 3) * 37) % 360) + (k % 9 === 8 ? 300 : 0));
    const W = 860, H = 150, mx = 1000, X = k => 40 + k * (W - 60) / 29, Y = v => 12 + (H - 30) * (1 - v / mx);
    const path = tr.map((v, k) => `${k ? "L" : "M"}${X(k).toFixed(1)},${Y(v).toFixed(1)}`).join("");
    const avg = Math.round(tr.reduce((x, y) => x + y, 0) / tr.length);
    const rows = txRows().slice(0, 4);
    const lc = t ? `${azn(t.q)} / ${t.days} gün` : "";
    const nobal = "toast('Balans yükləmə bu sınaqda mümkün deyil (HP-01)')";
    return `<div class="page v4">
      <div class="mhero"><h1>Salam, ${esc(p.name)}</h1><p>${esc(p.phone)} · ${esc(t ? t.name : a.tariff)} <span class="badge ny">Yeni İl ❄</span></p>
        <div class="mbal"><span class="pine" aria-hidden="true"></span><div class="grow"><div class="small">Balansım</div><div class="bigbal num">${azn(a.mobile_q)}</div>
          <div class="tiny">${t ? `Tarif haqqı: ${azn(t.q)} / ${t.days} gün` : ""}</div></div><button class="btn sm" onclick="${nobal}">+ Balansı artır</button></div>
        <div class="mact">${[["#/c/explore", "🎁", "Paket seç"], ["", "$", "Balans artır"], ["#/c/assistant", "◍", "Rominq", "Rominq necə işləyir və necə aktivləşdirim?"], ["#/c/support", "☊", "Dəstək"]]
          .map(([h, i, l, q]) => h ? `<a href="${h}" ${q ? `data-ask="${q}"` : ""}><span>${i}</span>${l}</a>` : `<a href="javascript:void 0" onclick="${nobal}"><span>${i}</span>${l}</a>`).join("")}</div></div>
      <div class="v4head"><div class="grow"><h1>Şəxsi kabinet • ${esc(p.name)}</h1><p>${a.line_status === "active" ? "Aktiv abunəçi" : "Xətt birtərəfli bağlı"} · Nömrə ${esc(p.phone)}</p></div>
        <div class="tcard"><span class="ti">🏷</span><div><b>Cari Tarif: ${esc(t ? t.name : a.tariff)} <span class="badge ny">Yeni İl ❄</span></b><span>${lc} · ${a.line_status === "active" ? "aktiv" : "bağlı"}</span></div><button class="btn secondary sm" data-detail="${esc(a.tariff)}">Tarifi idarə et</button></div></div>
      <div class="v4grid"><div class="v4main">
        <div class="card"><div class="hd"><h3 class="grow">Paket istifadəsi</h3><button class="btn ghost sm" id="refreshBtn">↻ Yenilə</button></div>
          <div class="ugrid">
            ${card("◍", "İnternet", gbf(gbTot * netLeftPct / 100).replace(" GB", ""), gbf(gbTot).replace(" GB", ""), "GB", pk ? packs[0].used_pct : 100 - netLeftPct, `Əsas paket: ${t ? gbf(t.gb) : "—"}${pk ? ` · ${esc(pk.name)}: ${packs[0].used_pct}% istifadə` : " · Sosial şəbəkələr: tarifə görə"}`)}
            ${card("☏", "Dəqiqələr (Ölkədaxili)", Math.round((t ? t.min : 0) * minLeft / 100), t ? t.min : 0, "Dəq", minLeft, "Şəbəkədaxili və ölkədaxili istiqamətlər")}
            ${card("✉", "SMS (Ölkədaxili)", Math.round((t ? t.sms : 0) * smsLeft / 100), t ? t.sms : 0, "SMS", smsLeft, "Ölkədaxili bütün nömrələrə")}
          </div>${pk ? "" : '<div class="tiny muted" style="padding:0 16px 12px">Qalıq göstəriciləri təxminidir: sınaq hesabı real qalığı vermir (BAL-01).</div>'}</div>
        <div class="aitip"><span>💡</span><div><b>AI Tövsiyəsi:</b> ${esc(ins ? ins[2] + ". " + ins[3] : "İstifadənizə uyğun paket üçün AI köməkçidən soruşun.")}</div>
          <a class="btn primary sm" href="#/c/assistant" data-ask="İstifadəmə görə mənə ən sərfəli paketi tövsiyə et">Təklifə bax</a><button class="btn ghost sm" onclick="this.parentNode.remove()">Gizlət</button></div>
        <div class="card"><div class="hd"><h3 class="grow">İnternet Trafiki (Son 30 gün)</h3><div class="seg"><b>Həftəlik</b><span>Aylıq</span></div></div><div class="bd">
          <svg class="tchart" viewBox="0 0 ${W} ${H + 14}" role="img" aria-label="Günlük internet trafiki">
            ${[0, 250, 500, 1000].map(v => `<line x1="40" x2="${W - 20}" y1="${Y(v)}" y2="${Y(v)}" class="g"/><text x="0" y="${Y(v) + 4}">${v ? (v >= 1000 ? "1 GB" : v + " MB") : "0"}</text>`).join("")}
            <line x1="40" x2="${W - 20}" y1="${Y(avg)}" y2="${Y(avg)}" class="avg"/><text x="${W - 90}" y="${Y(avg) - 6}" class="av">${avg} MB/gün</text>
            <path d="${path}L${X(29)},${Y(0)}L${X(0)},${Y(0)}Z" class="ar"/><path d="${path}" class="ln"/>
            ${tr.map((v, k) => `<circle cx="${X(k)}" cy="${Y(v)}" r="3.2"/><text x="${X(k)}" y="${H + 12}" text-anchor="middle">${k + 1}</text>`).join("")}
          </svg><div class="tiny muted">Təxmini istifadə profili (demo) · real tarixçə sınaq hesabında yoxdur</div></div></div>
        <div class="card"><div class="hd"><h3 class="grow">Son Əməliyyatlar</h3><a class="btn ghost sm" href="#/c/tx">Hamısı →</a></div>
          ${rows.length ? `<table class="tbl"><thead><tr><th>Tarix</th><th>Əməliyyat növü</th><th>Status</th><th style="text-align:right">Məbləğ</th></tr></thead><tbody>${rows.map(r => `<tr><td class="num">${esc(r.d || "")} ${esc(r.t || "")}</td><td>${esc(r.desc)}</td><td><span class="badge ${r.status === "Uğursuz" ? "bad" : "ok"}">${esc(r.status || "Uğurlu")}</span></td><td class="num" style="text-align:right;color:${r.amount < 0 ? "var(--bad)" : "var(--ok)"}">${r.amount ? (r.amount > 0 ? "+" : "") + azn(r.amount) : "—"}</td></tr>`).join("")}</tbody></table>`
            : '<div class="empty"><b>Bu sessiyada əməliyyat yoxdur</b>AI köməkçi ilə aktivləşdirdiyiniz paketlər burada görünəcək.</div>'}</div>
      </div><aside class="v4side">
        <div class="card"><div class="bd"><div class="small muted">Balansım:</div><div class="bigbal num">${azn(a.mobile_q)}</div>
          <button class="btn primary" style="width:100%" onclick="toast('Balans yükləmə bu sınaqda mümkün deyil (HP-01)')">+ Balansı artır</button>
          <div class="chips3">${["5 AZN", "10 AZN", "20 AZN"].map(x => `<button class="btn secondary sm" onclick="toast('Balans yükləmə bu sınaqda mümkün deyil (HP-01)')">${x}</button>`).join("")}</div>
          <div class="tiny muted" style="margin-top:8px">HackProp Wallet: ${azn(a.wallet_q)} · yalnız razılığınızla</div></div></div>
        <div class="card qlinks">${[["#/c/explore", "▦", "Paket Kataloqu"], ["#/c/assistant", "◍", "Rominq xidmətləri", "Rominqi necə aktivləşdirim?"], ["#/c/support", "▯", "SIM / eSIM idarəetmə"], ["#/c/support", "☊", "Dəstək sorğusu yaradın"], ["#/c/assistant", "✦", "AI Köməkçidən soruş"]]
          .map(([h, i, l, q]) => `<a href="${h}" ${q ? `data-ask="${q}"` : ""}><span>${i}</span>${l}</a>`).join("")}</div>
        <div class="card"><div class="hd"><h3 class="grow">Aktiv xidmətlər (4)</h3></div><div class="bd svc">
          <div><span>▮ Mobil xətt</span><b class="badge ${a.line_status === "active" ? "ok" : "bad"}">${a.line_status === "active" ? "Aktiv" : "Bağlı"}</b></div>
          <div><span>▦ Əlavə paketlər</span><b class="badge teal">${packs.length}</b></div>
          <div><span>◍ Rominq</span><b class="badge ${a.roaming_active ? "ok" : ""}">${a.roaming_active ? "Aktiv" : "Deaktiv"}</b></div>
          <div><span>↻ Avto-yenilənmə</span><b class="badge">${packs.some(x => x.auto_renew) ? "Aktiv" : "Deaktiv"}</b></div></div></div>
      </aside></div></div>`;
  }

  function packages() {
    const a = S.acct, packs = a.packs || [];
    const hist = (S.events || []).filter(e => e.kind === "paid" && e.receipt);
    return `<div class="page"><div class="page-head"><div class="grow"><h1>Paketlərim</h1><p>Aktiv əlavə internet paketləri və bu sessiyadakı alışlar</p></div><a class="btn primary" href="#/c/explore">+ Yeni paket</a></div>
      <div class="grid g2">${packs.length ? packs.map(p => { const pk = Data.byId(p.pack_id) || {name: p.pack_id, gb: 0, days: 0, q: 0};
        return `<div class="card"><div class="bd"><div style="display:flex;justify-content:space-between;align-items:flex-start"><div><h2>${esc(pk.name)}</h2><div class="small muted">${pk.id} · ${azn(pk.q)} / ${pk.days} gün</div></div>
          ${p.auto_renew ? '<span class="badge ok">Aktiv · yenilənir</span>' : '<span class="badge warn">Aktiv · yenilənməyəcək</span>'}</div>
          <div style="margin:14px 0 6px;display:flex;justify-content:space-between" class="small"><span>İnternet</span><span class="num">${gbf(pk.gb * (100 - p.used_pct) / 100)} / ${gbf(pk.gb)}</span></div>
          <div class="bar ${p.used_pct >= 95 ? "bad" : p.used_pct >= 80 ? "warn" : ""}"><i style="width:${p.used_pct}%"></i></div>
          <div class="kv" style="margin-top:10px"><span>Dəqiqə / SMS</span><span>paketə daxil deyil</span></div>
          <div class="kv"><span>Aktivləşmə / bitmə tarixi</span><span>hesabda göstərilmir</span></div>
          <div style="display:flex;gap:8px;margin-top:12px"><button class="btn secondary sm" data-detail="${pk.id}">Ətraflı</button>
          <a class="btn ghost sm" href="#/c/assistant" data-ask="Paket yenilənməsin, amma qalan internetimi itirmək istəmirəm">Yenilənməni idarə et</a></div></div></div>`; }).join("")
        : `<div class="card" style="grid-column:1/-1"><div class="empty"><b>Aktiv əlavə paket yoxdur</b>Tarifinizə əlavə internet lazımdırsa, kataloqa baxın.<div style="margin-top:10px"><a class="btn primary" href="#/c/explore">Paketləri araşdır</a></div></div></div>`}</div>
      <div class="card" style="margin-top:16px"><div class="hd"><h3 class="grow">Paket tarixçəsi</h3><span class="tiny muted">bu sessiyanın qəbzlərindən</span></div>
        ${hist.length ? `<table class="tbl"><thead><tr><th>Paket</th><th>Tarix</th><th>Müddət</th><th>Qiymət</th><th>Status</th></tr></thead><tbody>${hist.map(e => { const r = e.receipt, pk = Data.byId(r.pack_id) || {};
          return `<tr><td>${esc(pk.name || r.pack_id)}</td><td class="num">${esc(e.d || "")} ${esc(e.t)}</td><td>${r.days} gün</td><td class="num">${azn(r.price_q)}</td><td><span class="badge ok">Aktivləşdirildi</span></td></tr>`; }).join("")}</tbody></table>`
          : '<div class="empty"><b>Hələ alış yoxdur</b>Sınaq hesabı keçmiş tarixçəni vermir; bu sessiyada etdiyiniz alışlar burada görünəcək.</div>'}</div></div>`;
  }

  function explore() {
    const st = exploreState;
    let list = Data.ALL.filter(p => (st.type === "all" || (st.type === "pack" ? p.type !== "tariff" : p.type === st.type))
      && p.q / 100 <= st.maxPrice && p.gb >= st.minGb && (st.days === "all" || String(p.days) === st.days));
    const val = p => per28(p).q / Math.max(0.1, per28(p).gb);
    const rec = recommendation();
    list.sort((a, b) => st.sort === "price" ? a.q - b.q : st.sort === "gb" ? b.gb - a.gb : st.sort === "value" ? val(a) - val(b)
      : ((rec && b.id === rec.id) - (rec && a.id === rec.id)) || (eligibility(b).ok - eligibility(a).ok) || a.q - b.q);
    return `<div class="page"><div class="page-head"><div class="grow"><h1>Paketləri araşdır</h1><p>Əlavə internet paketləri və tariflər · qiymətlər bilik bazasından</p></div>
      <button class="btn secondary" id="cmpBtn" ${compare.size < 2 ? "disabled" : ""}>Müqayisə et (${compare.size})</button></div>
      ${recCard(rec)}
      <div class="filters">
        <div class="seg" id="fType">${[["all", "Hamısı"], ["pack", "Əlavə paket"], ["tariff", "Tarif"]].map(([k, l]) => `<button class="${st.type === k ? "on" : ""}" data-v="${k}">${l}</button>`).join("")}</div>
        <select class="input" id="fDays" aria-label="Müddət"><option value="all">Bütün müddətlər</option>${[1, 7, 14, 28].map(d => `<option value="${d}" ${st.days === String(d) ? "selected" : ""}>${d} gün</option>`).join("")}</select>
        <select class="input" id="fGb" aria-label="İnternet"><option value="0">İstənilən həcm</option>${[3, 6, 10, 25].map(g => `<option value="${g}" ${st.minGb === g ? "selected" : ""}>${g} GB-dan çox</option>`).join("")}</select>
        <label class="small muted">Maks. qiymət <input type="range" id="fPrice" min="1" max="100" value="${st.maxPrice}" style="vertical-align:middle"> <b class="num">${st.maxPrice} AZN</b></label>
        <span class="grow" style="flex:1"></span>
        <select class="input" id="fSort" aria-label="Sırala">${[["rec", "Tövsiyə olunan"], ["price", "Ən ucuz"], ["gb", "Ən çox internet"], ["value", "Ən sərfəli (1 GB)"]].map(([k, l]) => `<option value="${k}" ${st.sort === k ? "selected" : ""}>${l}</option>`).join("")}</select>
      </div>
      <div class="grid g3">${list.map(p => { const e = eligibility(p), pp = per28(p);
        return `<div class="pack-card ${compare.has(p.id) ? "sel" : ""}"><div style="display:flex;justify-content:space-between;gap:8px"><div><b>${esc(p.name)}</b><div class="tiny muted">${p.id} · ${p.type === "tariff" ? "Tarif" : p.type === "daily" ? "Günlük paket" : "Əlavə paket"}</div></div>
          <label class="tiny muted" style="display:flex;gap:4px;align-items:center"><input type="checkbox" data-cmp="${p.id}" ${compare.has(p.id) ? "checked" : ""}>Müqayisə</label></div>
          <div class="price num">${azn(p.q)} <span class="small muted" style="font-weight:400">/ ${p.days} gün</span></div>
          <div class="feat"><span>🌐 ${gbf(p.gb)}</span><span>📞 ${p.min ? p.min + " dəq" : "—"}</span><span>✉ ${p.sms ? p.sms + " SMS" : "—"}</span></div>
          <div class="tiny muted">28 günə ${azn(pp.q)} · 1 GB ${azn(Math.round(pp.q / Math.max(.1, pp.gb)))}${p.renew !== false ? " · avtomatik yenilənir" : ""}</div>
          <div class="foot"><span class="badge ${e.cls}">${esc(e.label)}</span><span style="flex:1"></span><button class="btn ghost sm" data-detail="${p.id}">Ətraflı</button>
          ${p.buy ? `<button class="btn primary sm" data-activate="${p.id}" ${e.ok ? "" : "disabled"}>Aktivləşdir</button>` : ""}</div></div>`; }).join("") || '<div class="card" style="grid-column:1/-1"><div class="empty"><b>Filtrə uyğun paket yoxdur</b>Filtrləri genişləndirin.</div></div>'}</div></div>`;
  }

  function recommendation() {
    // 28 günlük ehtiyac (istifadəçi seçir) + cari tarifə görə ən sərfəli alına bilən yol; qərar izahlıdır
    const t = tariff(), need = exploreState.need, cur = t ? per28(t).gb : 0, rest = Math.max(0, need - cur);
    if (rest <= 0) return {id: null, need, cur, rest, text: `${t ? t.name : "Tarifiniz"} 28 gündə təxminən ${gbf(cur)} verir və seçdiyiniz ${need} GB ehtiyac üçün kifayətdir.`};
    const c = Data.PACKS.filter(p => p.days === 28 && p.gb >= rest).sort((a, b) => a.q - b.q)[0];
    if (!c) return null;
    return {id: c.id, pack: c, need, cur, rest, text: `28 gündə ${need} GB ehtiyac üçün tarifinizdən ${gbf(cur)} gəlir, ${gbf(rest)} çatmır. Ən ucuz uyğun əlavə paket ${c.name}-dır (${azn(c.q)}). Tarif dəyişmir (GEN-01).`};
  }
  function recCard(r) {
    return `<div class="card" style="margin-bottom:16px"><div class="bd" style="display:flex;gap:18px;align-items:center;flex-wrap:wrap">
      <div style="flex:1;min-width:260px"><div class="small muted">Sizə uyğun tövsiyə · hesabınız və seçdiyiniz ehtiyac əsasında</div>
        <div style="margin-top:4px">${esc(r ? r.text : "Uyğun paket tapılmadı.")}</div>
        <label class="small muted" style="display:block;margin-top:8px">28 günə nə qədər internet lazımdır? <input type="range" id="needR" min="1" max="60" value="${exploreState.need}" style="vertical-align:middle"> <b class="num">${exploreState.need} GB</b></label></div>
      ${r && r.pack ? `<div style="display:flex;gap:8px"><button class="btn secondary" data-detail="${r.pack.id}">Ətraflı</button>${r.pack.buy ? `<button class="btn primary" data-activate="${r.pack.id}" ${eligibility(r.pack).ok ? "" : "disabled"}>Təklif al</button>` : `<span class="small">Qoşulma: <span class="code">${r.pack.code}</span></span>`}</div>` : ""}
      </div></div>`;
  }

  function detail(id) {
    const p = Data.byId(id); if (!p) return;
    api("/ui/kb?q=" + encodeURIComponent(p.id)).then(rows => {
      const kb = rows.find(r => r.id === p.id), e = eligibility(p);
      modal({title: p.name, body: `<div class="grid g2" style="gap:10px;margin-bottom:12px">
          <div class="kv"><span>Qiymət</span><b class="num">${azn(p.q)}</b></div><div class="kv"><span>Müddət</span><span>${p.days} gün</span></div>
          <div class="kv"><span>İnternet</span><span>${gbf(p.gb)}</span></div><div class="kv"><span>Dəqiqə / SMS</span><span>${p.min || "—"} / ${p.sms || "—"}</span></div>
          <div class="kv"><span>Qoşulma kodu</span><span class="code">${p.code}</span></div><div class="kv"><span>Uyğunluq</span><span class="badge ${e.cls}">${esc(e.label)}</span></div></div>
        <h3>Təsvir</h3><p class="small">${kb ? ussd(kb.text) : "—"}</p>
        <h3>Şərtlər</h3><ul class="small" style="padding-left:18px;color:var(--ink2)">
          ${p.type === "tariff" ? "<li>Tarif keçidində əvvəlki tarifin istifadə olunmamış bonusları silinir (TAR-02).</li><li>Tarif bu çatda dəyişdirilmir; kodla və ya Azercell tətbiqində qoşulun (HP-01, DM-07).</li>"
            : `<li>Əlavə paket əsas tarifi dəyişmir (GEN-01).</li><li>Daha kiçik paketə keçid üçün cari paketin ən azı 95%-i istifadə olunmalıdır (NET-24).</li><li>Avtomatik yenilənməni ayrıca dayandırmaq olar (GEN-02).</li>${p.buy ? "<li>Ödəniş: əvvəlcə mobil balans, çatmayan hissə razılığınızla pulqabından (HP-05).</li>" : "<li>Bu paket sınaq çatında aktivləşdirilmir, kodla qoşulun (HP-02).</li>"}`}</ul>
        <div class="tiny muted">Mənbə: ${p.id}${kb ? " · " + esc(kb.title) : ""}</div>`,
        foot: p.buy ? `<button class="btn ghost" data-close>Bağla</button><button class="btn primary" data-close data-activate="${p.id}" ${e.ok ? "" : "disabled"}>Aktivləşdirmə təklifi al</button>` : `<button class="btn secondary" data-close>Bağla</button>`});
    });
  }

  function compareModal() {
    const ps = [...compare].map(Data.byId);
    const rows = [["Qiymət", p => azn(p.q)], ["Müddət", p => p.days + " gün"], ["İnternet", p => gbf(p.gb)], ["Dəqiqə", p => p.min || "—"], ["SMS", p => p.sms || "—"],
      ["28 günə qiymət", p => azn(per28(p).q)], ["1 GB qiyməti", p => azn(Math.round(per28(p).q / Math.max(.1, per28(p).gb)))], ["Növ", p => p.type === "tariff" ? "Tarif (tarifi dəyişir)" : "Əlavə paket (tarif dəyişmir)"],
      ["Uyğunluq", p => `<span class="badge ${eligibility(p).cls}">${esc(eligibility(p).label)}</span>`]];
    const best = (fn) => { const v = ps.map(fn); return v.indexOf(Math.min(...v)); };
    const cheap = best(p => p.q), value = best(p => per28(p).q / per28(p).gb);
    modal({title: "Paket müqayisəsi", wide: true, body: `<table class="tbl"><thead><tr><th>Xüsusiyyət</th>${ps.map(p => `<th>${esc(p.name)}<div class="tiny muted">${p.id}</div></th>`).join("")}</tr></thead><tbody>
      ${rows.map(([l, fn]) => `<tr><td class="muted">${l}</td>${ps.map((p, i) => `<td class="num" style="${(l === "Qiymət" && i === cheap) || (l === "1 GB qiyməti" && i === value) ? "background:var(--ok-soft);font-weight:600" : ""}">${fn(p)}</td>`).join("")}</tr>`).join("")}</tbody></table>
      <p class="small muted" style="margin-top:10px">Yaşıl: ən ucuz qiymət və ən sərfəli 1 GB. Aktivləşdirmə yalnız təsdiq kartından sonra baş verir.</p>`,
      foot: `<button class="btn ghost" data-close id="cmpClear">Seçimi təmizlə</button>${ps.filter(p => p.buy).map(p => `<button class="btn secondary" data-close data-activate="${p.id}" ${eligibility(p).ok ? "" : "disabled"}>${esc(p.name)}: təklif al</button>`).join("")}`,
      onMount: (m) => m.querySelector("#cmpClear").onclick = () => { compare.clear(); render("explore"); }});
  }

  function activate(id) {
    const p = Data.byId(id);
    location.hash = "#/c/assistant";
    setTimeout(() => Assistant.send(`${p.days} günlük ${p.gb} GB paketi al`), 150);
  }

  function usage() {
    const a = S.acct, t = tariff();
    // pul axını proqnozu (renewal) — mövcud funksiya qorunur
    const lp = (a.packs || []).filter(p => p.auto_renew).slice(-1)[0], pk = lp && Data.byId(lp.pack_id);
    const ch = [];
    if (t) for (let d = t.days; d <= 56; d += t.days) ch.push({d, q: t.q, what: t.name + " tarifi", kind: "tar"});
    if (pk) for (let d = pk.days; d <= 56; d += pk.days) ch.push({d, q: pk.q, what: pk.name + " paketi", kind: "pack"});
    ch.sort((x, y) => x.d - y.d || (x.kind === "tar" ? -1 : 1));
    let bal = a.mobile_q, fail = null; ch.forEach(c => { if (bal >= c.q) { bal -= c.q; c.ok = true; } else { c.ok = false; fail = fail || c; } });
    const weeks = [...Array(8)].map((_, i) => ch.filter(c => c.d > i * 7 && c.d <= (i + 1) * 7)), maxQ = Math.max(400, ...weeks.map(w => w.reduce((s, c) => s + c.q, 0)));
    return `<div class="page"><div class="page-head"><div class="grow"><h1>İstifadə statistikası</h1><p>Cari istehlak və avtomatik yenilənmələrin proqnozu</p></div></div>
      <div class="grid g2">
        <div class="card"><div class="hd"><h3 class="grow">Cari istehlak</h3></div><div class="bd">
          ${(a.packs || []).map(p => { const x = Data.byId(p.pack_id) || {name: p.pack_id, gb: 0}; return `<div style="margin-bottom:12px"><div class="small" style="display:flex;justify-content:space-between"><b>${esc(x.name)}</b><span class="num">${gbf(x.gb * p.used_pct / 100)} / ${gbf(x.gb)}</span></div><div class="bar ${p.used_pct >= 80 ? "warn" : ""}" style="margin-top:6px"><i style="width:${p.used_pct}%"></i></div></div>`; }).join("") || '<p class="small muted">Aktiv əlavə paket yoxdur.</p>'}
          ${t ? `<div class="kv"><span>Tarif paketi</span><span>${gbf(t.gb)} · ${t.min} dəq · ${t.sms} SMS / ${t.days} gün</span></div>` : ""}
          <div class="kv"><span>Tarif qalığı (dəqiqə, SMS, internet)</span><span class="muted">sınaq hesabında yoxdur</span></div></div></div>
        <div class="card"><div class="hd"><h3 class="grow">Zamanla istifadə</h3><div class="seg"><button class="on">Gün</button><button>Həftə</button><button>Ay</button></div></div>
          <div class="empty"><b>İstifadə tarixçəsi mövcud deyil</b>Sınaq hesab xidməti gündəlik istifadə vermir. Uydurma qrafik göstərmirik; real API qoşulanda internet, dəqiqə və SMS qrafikləri burada olacaq.</div></div>
      </div>
      <div class="card" style="margin-top:16px"><div class="hd"><h3 class="grow">Pul axını: növbəti 8 həftə</h3><span class="badge teal">hesabdan hesablanır</span></div><div class="bd">
        <p class="small muted" style="margin-top:0">Avtomatik yenilənmələr mobil balansdan tutulur, pulqabı yenilənmələrə istifadə olunmur (HP-05). Yenilənmə tarixi hesabda olmadığı üçün dövrlər bu gündən hesablanır, təxminidir.</p>
        <div class="fc">${weeks.map(w => `<div>${w.map(c => `<span class="${c.ok ? (c.kind === "pack" ? "pack" : "") : "fail"}" style="height:${Math.max(6, 96 * c.q / maxQ)}px" title="${esc(c.what)}: ${azn(c.q)}"></span>`).join("")}</div>`).join("")}</div>
        <div class="fcx">${weeks.map((_, i) => `<span>${i + 1}-ci h.</span>`).join("")}</div>
        ${fail ? `<div class="insight" style="margin-top:10px"><span class="ic bad">!</span><div class="small">Təxminən ${fail.d}-ci gün ${esc(fail.what)} üçün mobil balans çatmayacaq (${azn(fail.q)}). ${fail.kind === "tar" ? "Tarif balans kifayət edənə qədər gözləyir (TAR-05)." : "Paket 90 gün sonra yenidən cəhd edir, yenə çatmasa ləğv olunur (NET-26)."}</div></div>`
          : ch.length ? `<div class="insight" style="margin-top:10px"><span class="ic ok">✓</span><div class="small">8 həftə ərzində bütün yenilənmələrə mobil balans çatır. Təxmini qalıq: ${azn(bal)}.</div></div>` : ""}</div></div></div>`;
  }

  let txFilter = {q: "", type: "all", page: 1};
  function txRows() {
    const out = [];
    (S.events || []).forEach(e => {
      if (e.kind === "paid" && e.receipt) { const r = e.receipt, pk = Data.byId(r.pack_id) || {name: r.pack_id};
        out.push({id: r.receipt_id, d: e.d, t: e.t, desc: `${pk.name} paketi aktivləşdirildi${e.replay ? " (təkrar sorğu)" : ""}`, type: "Paket aktivləşdirmə", amount: -r.price_q, src: r.paid_wallet_q && r.paid_mobile_q ? "Mobil + Pulqabı" : r.paid_wallet_q ? "Pulqabı" : "Mobil balans", status: "Uğurlu", r}); }
      if (e.kind === "rejected") { const pk = Data.byId(e.pack_id) || {name: e.pack_id || "Paket"};
        out.push({id: "—", d: e.d, t: e.t, desc: `${pk.name} paketi: ödəniş rədd edildi`, type: "Paket aktivləşdirmə", amount: 0, src: "—", status: "Uğursuz", e}); }
    });
    return out.reverse();
  }
  function tx() {
    const all = txRows(), f = txFilter;
    const rows = all.filter(r => (f.type === "all" || r.status === f.type) && (!f.q || (r.desc + r.id).toLowerCase().includes(f.q.toLowerCase())));
    const per = 10, pages = Math.max(1, Math.ceil(rows.length / per)); f.page = Math.min(f.page, pages);
    return `<div class="page"><div class="page-head"><div class="grow"><h1>Əməliyyatlar</h1><p>Bu sessiyadakı ödənişlər · qəbzlər hesab xidmətindən</p></div></div>
      <div class="filters"><div class="search" style="width:280px"><input class="input" id="txQ" placeholder="Axtar: paket, qəbz nömrəsi" value="${esc(f.q)}"></div>
        <div class="seg" id="txT">${[["all", "Hamısı"], ["Uğurlu", "Uğurlu"], ["Uğursuz", "Uğursuz"]].map(([k, l]) => `<button class="${f.type === k ? "on" : ""}" data-v="${k}">${l}</button>`).join("")}</div></div>
      <div class="card">${rows.length ? `<table class="tbl"><thead><tr><th>Qəbz</th><th>Tarix</th><th>Təsvir</th><th>Növ</th><th>Mənbə</th><th style="text-align:right">Məbləğ</th><th>Status</th></tr></thead><tbody>
        ${rows.slice((f.page - 1) * per, f.page * per).map((r, i) => `<tr class="click" data-tx="${(f.page - 1) * per + i}"><td class="code" style="background:none">${esc(String(r.id).slice(0, 12))}</td><td class="num">${esc(r.d || "")} ${esc(r.t)}</td><td>${esc(r.desc)}</td><td>${esc(r.type)}</td><td>${esc(r.src)}</td>
          <td class="num amt ${r.amount < 0 ? "neg" : ""}" style="text-align:right">${r.amount ? "−" + azn(-r.amount) : "0,00 AZN"}</td><td><span class="badge ${r.status === "Uğurlu" ? "ok" : "bad"}">${r.status}</span></td></tr>`).join("")}</tbody></table>
        <div style="display:flex;justify-content:flex-end;gap:6px;padding:10px 12px"><button class="btn ghost sm" id="pgPrev" ${f.page <= 1 ? "disabled" : ""}>← Əvvəlki</button><span class="small muted" style="align-self:center">${f.page} / ${pages}</span><button class="btn ghost sm" id="pgNext" ${f.page >= pages ? "disabled" : ""}>Növbəti →</button></div>`
        : `<div class="empty"><b>${all.length ? "Filtrə uyğun əməliyyat yoxdur" : "Hələ əməliyyat yoxdur"}</b>Sınaq hesabı keçmiş əməliyyatları vermir. Bu sessiyada paket aktivləşdirəndə qəbz burada görünəcək.<div style="margin-top:10px"><a class="btn primary" href="#/c/explore">Paketləri araşdır</a></div></div>`}</div></div>`;
  }
  function txDetail(r) {
    modal({title: "Əməliyyat təfərrüatı", body: r.r ? `<div class="kv"><span>Qəbz nömrəsi</span><span class="code">${esc(r.id)}</span></div><div class="kv"><span>Tarix</span><span>${esc(r.d || "")} ${esc(r.t)}</span></div>
        <div class="kv"><span>Paket</span><span>${esc(Data.byId(r.r.pack_id)?.name || r.r.pack_id)} · ${r.r.days} gün</span></div><div class="kv"><span>Status</span><span class="badge ok">Uğurlu</span></div>
        <h3 style="margin:14px 0 8px">Ödəniş bölgüsü</h3><div class="split">${r.r.paid_mobile_q ? `<div class="m" style="flex:${r.r.paid_mobile_q}">Mobil ${azn(r.r.paid_mobile_q)}</div>` : ""}${r.r.paid_wallet_q ? `<div class="w" style="flex:${r.r.paid_wallet_q}">Pulqabı ${azn(r.r.paid_wallet_q)}</div>` : ""}</div>
        <div class="kv" style="margin-top:8px"><span>Mobil balans</span><span class="num">−${azn(r.r.paid_mobile_q)}</span></div><div class="kv"><span>HackProp Wallet</span><span class="num">−${azn(r.r.paid_wallet_q)}</span></div><div class="kv"><span><b>Cəmi</b></span><b class="num">${azn(r.r.price_q)}</b></div>`
      : `<div class="kv"><span>Status</span><span class="badge bad">Uğursuz</span></div><p class="small">${esc(r.e.text)} Hesabdan pul tutulmayıb.</p>`, foot: '<button class="btn secondary" data-close>Bağla</button>'});
  }

  function support() {
    const tk = S.tickets || [], am = S.agentMsgs || [];
    return `<div class="page"><div class="page-head"><div class="grow"><h1>Dəstək</h1><p>Müraciətlər və operatorla əlaqə</p></div><button class="btn primary" id="newTicket">+ Yeni müraciət</button></div>
      <div class="grid g21">
        <div class="card"><div class="hd"><h3 class="grow">Müraciətlərim</h3></div>
          ${tk.length ? `<table class="tbl"><thead><tr><th>Nömrə</th><th>Kateqoriya</th><th>Yaradılıb</th><th>Status</th></tr></thead><tbody>${tk.slice().reverse().map(t => `<tr class="click" data-ticket="${esc(t.id)}"><td class="code" style="background:none">${esc(t.id)}</td><td>${esc(t.category)}</td><td>${esc(t.created)}</td><td><span class="badge ${am.length ? "info" : "warn"}">${am.length ? "Cavablandırılıb" : "Açıq"}</span></td></tr>`).join("")}</tbody></table>`
            : '<div class="empty"><b>Müraciət yoxdur</b>AI köməkçi problemi həll edə bilmirsə, buradan operatora müraciət edin.</div>'}</div>
        <div class="card"><div class="hd"><h3 class="grow">Əlaqə kanalları</h3></div><div class="bd small">
          <div class="list-row"><div><b>Onlayn dəstək</b><div class="muted">24/7 · söhbətdə “Operator” yazın (SUP-01)</div></div></div>
          <div class="list-row"><div><b>Telefon: <span class="code">*1111</span></b><div class="muted">24/7 · zəng 0,10 AZN (SUP-02)</div></div></div>
          <div class="list-row"><div><b>Təcili hal</b><div class="muted">Həyat təhlükəsi varsa: <span class="code">112</span></div></div></div></div></div>
      </div>
      ${am.length ? `<div class="card" style="margin-top:16px"><div class="hd"><h3 class="grow">Operatorun cavabları</h3></div><div class="bd">${am.map(m => `<div class="list-row"><span class="badge info">Operator · ${esc(m.t)}</span><div class="small" style="flex:1">${esc(m.text)}</div></div>`).join("")}</div></div>` : ""}
      <p class="tiny muted" style="margin-top:12px">Müraciətlər əməkdaş panelinə düşür (demo mühitdə eyni kompüterdə). Sorğu nömrəsi bu sınaq platformasında yaradılır, real Azercell sistemi deyil.</p></div>`;
  }
  function ticketModal() {
    modal({title: "Yeni dəstək müraciəti", body: `<label class="small muted">Kateqoriya</label><select class="input" id="tkCat" style="width:100%;margin:4px 0 12px">${["İnternet paketi", "Balans və ödəniş", "Xətt bağlıdır", "Rominq", "Digər"].map(c => `<option>${c}</option>`).join("")}</select>
      <label class="small muted">Problemi qısa yazın</label><textarea class="input" id="tkText" rows="4" style="width:100%;margin-top:4px" placeholder="Məsələn: paket aldım, amma internet işləmir"></textarea>
      <p class="tiny muted">Kart, PIN və ya təsdiq kodu yazmayın.</p>`,
      foot: '<button class="btn ghost" data-close>Ləğv et</button><button class="btn primary" id="tkSend">Göndər</button>',
      onMount: (m, close) => m.querySelector("#tkSend").onclick = async () => {
        const text = m.querySelector("#tkText").value.trim(); if (!text) { toast("Problemi yazın", "bad"); return; }
        const j = await api("/ui/ticket", {session_id: S.sid, category: m.querySelector("#tkCat").value, text});
        S.tickets = j.tickets; close(); toast(`Müraciət ${j.ticket.id} yaradıldı`, "ok"); render("support"); }});
  }

  function settings() {
    const p = Data.persona(S.fixture);
    const pref = JSON.parse(localStorage.getItem("hp.pref") || '{"push":true,"sms":false,"news":false,"history":true}');
    return `<div class="page"><div class="page-head"><div class="grow"><h1>Ayarlar</h1><p>Şəxsi məlumatlar və üstünlüklər</p></div></div>
      <div class="note-demo" style="margin-bottom:14px">Demo: bu sınaq versiyasında ayarlar yalnız bu brauzerdə saxlanılır.</div>
      <div class="grid g2">
        <div class="card"><div class="hd"><h3>Şəxsi məlumatlar</h3></div><div class="bd"><div class="kv"><span>Ad, soyad</span><span>${esc(p.name)}</span></div><div class="kv"><span>Nömrə</span><span>${esc(p.phone)}</span></div><div class="kv"><span>Xətt növü</span><span>Fakturasız</span></div></div></div>
        <div class="card"><div class="hd"><h3>Dil</h3></div><div class="bd"><div class="seg" id="langSeg"><button class="${S.lang === "az" ? "on" : ""}" data-v="az">Azərbaycanca</button><button class="${S.lang === "en" ? "on" : ""}" data-v="en">English (qismən)</button></div>
          <p class="small muted">Köməkçi Azərbaycan dilində cavab verir.</p></div></div>
        <div class="card"><div class="hd"><h3>Bildirişlər</h3></div><div class="bd">${[["push", "Balans azalanda xəbər ver"], ["sms", "Paket bitəndə SMS"], ["news", "Kampaniyalar"]].map(([k, l]) => `<label class="kv" style="cursor:pointer"><span>${l}</span><input type="checkbox" data-pref="${k}" ${pref[k] ? "checked" : ""}></label>`).join("")}</div></div>
        <div class="card"><div class="hd"><h3>Məxfilik və təhlükəsizlik</h3></div><div class="bd">
          <label class="kv" style="cursor:pointer"><span>Söhbət tarixçəsini bu cihazda göstər</span><input type="checkbox" data-pref="history" ${pref.history ? "checked" : ""}></label>
          <div class="kv"><span>Giriş açarları</span><span class="muted">brauzerə ötürülmür</span></div>
          <div class="kv"><span>Aktiv sessiya</span><span class="tiny code">${esc(String(S.sid).slice(0, 12))}…</span></div>
          <button class="btn secondary sm" id="endSess" style="margin-top:10px">Sessiyanı bitir və yenidən başla</button></div></div>
      </div></div>`;
  }

  /* ---------- render ---------- */
  async function render(page, arg) {
    const titles = {overview: "Ana səhifə", packages: "Paketlərim", explore: "Paketləri araşdır", usage: "İstifadə statistikası", tx: "Əməliyyatlar", assistant: "AI köməkçi", support: "Dəstək", settings: "Ayarlar"};
    if (!titles[page]) page = "overview";
    if (page !== "assistant") await App.refresh().catch(() => {});
    App.shell("c", page, "", titles[page], `<span class="badge ${S.acct && S.acct.line_status === "active" ? "ok" : "bad"} dotb">${S.acct && S.acct.line_status === "active" ? "Xətt aktiv" : "Xətt bağlı"}</span>`);
    const v = $("#view");
    if (page === "assistant") { Assistant.mount(v); return; }
    v.innerHTML = {overview, packages, explore, usage, tx, support, settings}[page]();
    bind(page, v);
  }
  function bind(page, v) {
    v.addEventListener("click", e => {
      const d = e.target.closest("[data-detail]"); if (d) { detail(d.dataset.detail); return; }
      const a = e.target.closest("[data-activate]"); if (a && !a.disabled) { activate(a.dataset.activate); return; }
      const ask = e.target.closest("[data-ask]"); if (ask) { e.preventDefault(); location.hash = "#/c/assistant"; setTimeout(() => Assistant.send(ask.dataset.ask), 150); }
    });
    if (page === "overview") $("#refreshBtn").onclick = async () => { await App.refresh(); render("overview"); toast("Hesab yeniləndi"); };
    if (page === "explore") {
      v.querySelectorAll("[data-cmp]").forEach(c => c.onchange = () => { c.checked ? compare.size < 3 ? compare.add(c.dataset.cmp) : (c.checked = false, toast("Ən çox 3 paket müqayisə olunur")) : compare.delete(c.dataset.cmp); render("explore"); });
      $("#cmpBtn").onclick = compareModal;
      $$("#fType button").forEach(b => b.onclick = () => { exploreState.type = b.dataset.v; render("explore"); });
      $("#fDays").onchange = e => { exploreState.days = e.target.value; render("explore"); };
      $("#fGb").onchange = e => { exploreState.minGb = +e.target.value; render("explore"); };
      $("#fSort").onchange = e => { exploreState.sort = e.target.value; render("explore"); };
      $("#fPrice").onchange = e => { exploreState.maxPrice = +e.target.value; render("explore"); };
      $("#needR").onchange = e => { exploreState.need = +e.target.value; render("explore"); };
    }
    if (page === "tx") {
      const rows = () => txRows().filter(r => (txFilter.type === "all" || r.status === txFilter.type) && (!txFilter.q || (r.desc + r.id).toLowerCase().includes(txFilter.q.toLowerCase())));
      $("#txQ").onchange = e => { txFilter.q = e.target.value; txFilter.page = 1; render("tx"); };
      $$("#txT button").forEach(b => b.onclick = () => { txFilter.type = b.dataset.v; txFilter.page = 1; render("tx"); });
      v.querySelectorAll("[data-tx]").forEach(tr => tr.onclick = () => txDetail(rows()[+tr.dataset.tx]));
      const pp = $("#pgPrev"), pn = $("#pgNext"); pp && (pp.onclick = () => { txFilter.page--; render("tx"); }); pn && (pn.onclick = () => { txFilter.page++; render("tx"); });
    }
    if (page === "support") {
      $("#newTicket").onclick = ticketModal;
      v.querySelectorAll("[data-ticket]").forEach(tr => tr.onclick = () => { const t = S.tickets.find(x => x.id === tr.dataset.ticket);
        modal({title: `Müraciət ${t.id}`, body: `<div class="kv"><span>Kateqoriya</span><span>${esc(t.category)}</span></div><div class="kv"><span>Yaradılıb</span><span>${esc(t.created)}</span></div>
          <h3 style="margin:12px 0 6px">Tarixçə</h3><div class="list-row"><span class="badge">Siz</span><div class="small">${esc(t.text)}</div></div>
          ${(S.agentMsgs || []).map(m => `<div class="list-row"><span class="badge info">Operator ${esc(m.t)}</span><div class="small">${esc(m.text)}</div></div>`).join("") || '<p class="small muted">Operator cavabı gözlənilir.</p>'}`,
          foot: '<a class="btn secondary" href="#/c/assistant" data-close>Köməkçiyə yaz</a>'}); });
    }
    if (page === "settings") {
      v.querySelectorAll("[data-pref]").forEach(c => c.onchange = () => { const p = JSON.parse(localStorage.getItem("hp.pref") || "{}"); p[c.dataset.pref] = c.checked; localStorage.setItem("hp.pref", JSON.stringify(p)); toast("Saxlanıldı"); });
      $$("#langSeg button").forEach(b => b.onclick = () => { S.lang = b.dataset.v; toast(S.lang === "en" ? "English: yalnız bəzi başlıqlar (demo)" : "Azərbaycan dili"); render("settings"); });
      $("#endSess").onclick = async () => { await App.ensureSession(true); toast("Yeni sessiya başladı", "ok"); location.hash = "#/c/overview"; };
    }
  }
  // modal içindəki "aktivləşdir" düymələri üçün bir dəfəlik qlobal dinləyici
  document.addEventListener("click", e => { const a = e.target.closest(".modal [data-activate]"); if (a && !a.disabled) activate(a.dataset.activate); });
  return {render, miniAccount, trail};
})();
