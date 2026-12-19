/* AI köməkçi: mətn, zəngin cavablar, təsdiq kartı, STT və səsli rejim.
   Mesajlar serverdəki eyni köməkçiyə gedir; ödəniş qaydaları kodda (server) yoxlanır. */
window.Assistant = (() => {
  let msgs = [], busy = false, evSeen = 0, agentSeen = 0, pollT = null;
  const SUGG = ["Balansımı yoxla", "Mənim üçün uyğun internet paketi tap", "Aktiv paketlərimi göstər", "Niyə internetim tez bitir?",
                "3 GB və 6 GB paketlərini müqayisə et", "Gündə 1 GB işlədirəm, hansı paket uyğundur?"];
  const PEND_SUGG = ["Neçəyədir?", "Pulqabımdan istifadə etmə", "Xeyr, istəmirəm"];

  function reset() { msgs = []; evSeen = 0; agentSeen = 0; }

  function richFor(m) {
    let h = "";
    if (m.pending) {
      const p = m.pending, pk = Data.byId(p.pack_id), tot = p.mobile_q + p.wallet_q, mw = Math.max(p.mobile_q ? 20 : 0, 100 * p.mobile_q / tot);
      h += `<div class="rich confirm" data-quote="${esc(p.quote_request_id)}">
        <div class="tiny muted" style="font-weight:600">AKTİVLƏŞDİRMƏ TƏSDİQİ</div>
        <div class="rh"><b>${esc(pk.name)} əlavə paket</b><span class="p num">${azn(tot)}</span></div>
        <div class="small muted">${pk.days} gün · hər ${pk.days} gündən bir avtomatik yenilənir · əsas tarif dəyişmir (GEN-01)</div>
        <div class="split" style="margin-top:10px">${p.mobile_q ? `<div class="m" style="flex:${mw}">Mobil balans ${azn(p.mobile_q)}</div>` : ""}${p.wallet_q ? `<div class="w" style="flex:${100 - mw}">Pulqabı ${azn(p.wallet_q)}</div>` : ""}</div>
        ${p.wallet_q ? `<div class="tiny muted" style="margin-top:6px">Əvvəlcə mobil balans istifadə olunur, çatmayan hissə yalnız sizin razılığınızla və yalnız bu alış üçün pulqabından tutulur (HP-05).</div>` : ""}
        <div class="acts"><button class="btn primary" data-act="confirm">Təsdiqlə və aktivləşdir</button>
        ${p.wallet_q ? `<button class="btn secondary" data-q="Pulqabımdan istifadə etmə">Pulqabısız</button>` : ""}
        <button class="btn ghost" data-q="Xeyr, istəmirəm">Ləğv et</button></div></div>`;
    }
    for (const e of m.events || []) {
      if (e.kind === "paid" && e.receipt) {
        const r = e.receipt, pk = Data.byId(r.pack_id) || {name: r.pack_id};
        h += `<div class="rich result-ok"><b>✓ Aktivləşdirildi${e.replay ? " (təkrar sorğu, yeni ödəniş yoxdur)" : ""}</b>
          <div class="receipt"><div style="text-align:center">HACKPROP · QƏBZ</div><div style="text-align:center">${esc(e.d || "")} ${esc(e.t)}</div><hr>
          <div class="r"><span>${esc(pk.name)} paket</span><span>${r.days} gün</span></div>
          <div class="r"><span>Mobil balans</span><span>−${azn(r.paid_mobile_q)}</span></div><div class="r"><span>Pulqabı</span><span>−${azn(r.paid_wallet_q)}</span></div><hr>
          <div class="r"><b>Cəmi</b><b>${azn(r.price_q)}</b></div><div style="text-align:center">№ ${esc(String(r.receipt_id).slice(0, 14))}</div></div></div>`;
      } else if (e.kind === "rejected") {
        h += `<div class="rich result-bad"><b>✕ Aktivləşdirmə alınmadı</b><div class="small">${esc(e.text)} Hesabınızdan pul tutulmayıb.</div></div>`;
      } else if (e.kind === "recovered" && /tapıldı/.test(e.text)) {
        h += `<div class="rich result-unk"><b>Nəticə əvvəlcə naməlum idi</b><div class="small">${esc(e.text)}</div></div>`;
      }
    }
    if (m.suggestBuy) h += `<div class="acts" style="margin-top:8px"><button class="btn secondary sm" data-q="Bəli, təklif hazırla">Təklif hazırla</button><a class="btn ghost sm" href="#/c/explore">Kataloqda müqayisə et</a></div>`;
    return h;
  }

  function msgHtml(m) {
    if (m.role === "me") return `<div class="msg me">${esc(m.text)}</div>`;
    if (m.role === "typing") return `<div class="msg bot"><span class="typing"><i></i><i></i><i></i></span> <span class="tiny muted" id="stage">${esc(m.stage || "Hesabınız yoxlanılır…")}</span></div>`;
    if (m.role === "agent") return `<div class="msg bot agent"><div class="tiny muted" style="margin-bottom:3px">Operator · ${esc(m.t || "")}</div><div class="txt">${esc(m.text)}</div></div>`;
    if (m.role === "err") return `<div class="msg bot"><div class="txt" style="border-color:#f0c9c6;background:var(--bad-soft)">${esc(m.text)}</div><div class="meta"><button class="btn ghost sm" data-retry="${esc(m.retry)}">↻ Yenidən göndər</button></div></div>`;
    const src = (m.sources || []);
    return `<div class="msg bot"><div class="txt">${ussd(m.text)}</div>${richFor(m)}
      <div class="meta">${m.ms != null ? `<span class="badge ${m.via === "model" ? "info" : "teal"}">${m.via === "model" ? "AI model" : "ani cavab"} · ${(m.ms / 1000).toFixed(1)} san</span>` : ""}
      ${src.map((s, i) => `<button class="src" data-src="${i}" aria-expanded="false" title="${esc(s.title)}">${esc(s.id)}</button>`).join("")}
      <button class="btn ghost sm" data-say aria-label="Səsləndir">🔊</button></div><div class="srcwrap"></div></div>`;
  }

  function draw() {
    const log = $("#chatlog"); if (!log) return;
    log.innerHTML = msgs.length ? msgs.map(msgHtml).join("") : `<div class="empty"><b>Salam! Sizə necə kömək edə bilərəm?</b>Balans, paket seçimi, aktivləşdirmə, rominq və dəstək suallarını yazın və ya mikrofonla deyin. Heç bir ödəniş açıq razılığınız olmadan edilmir.</div>`;
    log.querySelectorAll(".msg.bot").forEach((el, idx) => {
      const m = msgs.filter(x => x.role !== "me")[idx];
      if (!m) return;
      el.querySelectorAll("[data-src]").forEach(b => b.onclick = () => {
        const s = m.sources[b.dataset.src], open = b.getAttribute("aria-expanded") !== "true";
        el.querySelectorAll("[data-src]").forEach(x => x.setAttribute("aria-expanded", "false")); b.setAttribute("aria-expanded", open);
        el.querySelector(".srcwrap").innerHTML = open ? `<div class="srcbox"><b>${esc(s.id)} · ${esc(s.title)}</b><br>${ussd(s.text)}</div>` : "";
      });
      const say = el.querySelector("[data-say]"); if (say) say.onclick = () => Voice.speak(m.text);
    });
    // köhnəlmiş təklif kartlarını söndür
    const live = App.S.pendingQuote;
    log.querySelectorAll(".rich.confirm").forEach(c => { if (c.dataset.quote !== live) c.querySelectorAll("button").forEach(b => b.disabled = true); });
    const sg = $("#chatsugg"); if (sg) sg.innerHTML = (App.S.pendingQuote ? PEND_SUGG : SUGG).map(q => `<button data-q="${esc(q)}">${esc(q)}</button>`).join("");
    log.scrollTop = log.scrollHeight;
    const side = $("#chatside"); if (side) side.innerHTML = Portal.miniAccount();
  }

  async function send(text, opts = {}) {
    text = String(text || "").trim(); if (!text || busy) return null;
    if (qState && qState.assigned && App.S.sid && !opts.ai) {  // canlı operator: mesaj birbaşa əməkdaşa gedir
      msgs.push({role: "me", text}); draw();
      try { await api("/ui/customer", {session_id: App.S.sid, text});
        if (!opNoted) { msgs.push({role: "agent", text: "Mesajınız operator " + qState.assigned + "-ə çatdırıldı. Cavab burada görünəcək.", t: "sistem"}); opNoted = true; draw(); } }
      catch (_) { msgs.push({role: "err", text: "Mesaj operatora çatdırılmadı, yenidən cəhd edin."}); draw(); }
      return null;
    }
    busy = true; msgs.push({role: "me", text});
    const typing = {role: "typing"}; msgs.push(typing); draw();
    const stages = ["Hesabınız yoxlanılır…", "Bilik bazasında axtarıram…", "Cavabı hazırlayıram…", "Hesablamanı yoxlayıram…"]; let si = 0;
    const timer = setInterval(() => { typing.stage = stages[Math.min(++si, stages.length - 1)]; const el = $("#stage"); if (el) el.textContent = typing.stage; }, 1500);
    let out = null;
    try {
      const j = await api("/ui/send", {message: text, session_id: App.S.sid, fixture: App.S.fixture});
      App.S.sid = j.session_id; App.S.acct = j.state || App.S.acct; App.S.purchases = j.purchases || 0;
      const all = j.events || [], fresh = all.slice(evSeen); evSeen = all.length; App.S.events = all;
      App.S.pendingQuote = j.pending ? j.pending.quote_request_id : null;
      out = {role: "bot", text: j.reply, sources: j.sources || [], ms: j.ms, via: j.via, pending: j.pending, events: fresh,
             suggestBuy: !j.pending && /Təklif hazırlayım\?|Aktiv etməyimi istəyirsiniz\?/.test(j.reply)};
      msgs.splice(msgs.indexOf(typing), 1, out);
    } catch (e) {
      msgs.splice(msgs.indexOf(typing), 1, {role: "err", text: e.status === 502 ? "Sınaq hesab xidmətinə qoşulmaq olmadı. service.py işləyirmi?" : "Mesaj göndərilmədi: " + e.message, retry: text});
    }
    clearInterval(timer); busy = false; draw();
    return out;
  }

  let qState = null, qAssigned = null, opNoted = false;
  function drawQueue() {
    const b = $("#qban"); if (!b) return;
    if (qState && qState.in_queue) b.innerHTML = `<div class="qbanner">⏳ Operator növbəsindəsiniz: <b>${qState.position}-ci</b> yer, təxmini gözləmə ~${qState.eta_min} dəq. AI köməkçi ilə yazışmağa davam edə bilərsiniz.</div>`;
    else if (qState && qState.assigned) b.innerHTML = `<div class="qbanner ok">👤 Canlı operator ${esc(qState.assigned)} söhbətdədir: mesajlarınız birbaşa ona gedir.</div>`;
    else b.innerHTML = "";
  }
  async function pollAgent() {
    if (!App.S.sid || !$("#chatlog")) return;
    try {
      const q = await api("/ui/queue?sid=" + encodeURIComponent(App.S.sid));
      if (q.assigned && q.assigned !== qAssigned && (qState && (qState.in_queue || qState.assigned))) toast("Operator " + q.assigned + " söhbətə qoşuldu", "ok");
      if (q.in_queue || q.assigned) { qState = q; qAssigned = q.assigned || null; }
      else if (qState && !q.assigned) { if (qState.assigned) { msgs.push({role: "agent", text: "Operator söhbəti bağladı. AI köməkçi yenidən sizinlədir.", t: "sistem"}); draw(); } qState = null; qAssigned = null; opNoted = false; }
      drawQueue();
    } catch (_) {}
    try {
      const j = await api("/ui/session?sid=" + encodeURIComponent(App.S.sid));
      const am = j.agent_messages || [];
      if (am.length > agentSeen) { am.slice(agentSeen).forEach(a => msgs.push({role: "agent", text: a.text, t: a.t})); agentSeen = am.length; draw(); toast("Operatordan yeni mesaj"); }
    } catch (_) {}
  }

  function mount(el) {
    const topics = [["Tarif seçimi və müqayisə", "İstifadəmə görə hansı tarif və ya paket mənim üçün daha sərfəlidir?"], ["İnternet limitinin artırılması", "İnternetim bitir, əlavə paket lazımdır"],
      ["Xaricdə rominq qiymətləri", "Rominq necə işləyir və necə aktivləşdirim?"], ["Faktura və ödəniş sualı", "Pulum hara gedir? Balansımı izah et"], ["eSIM aktivləşdirilməsi", "eSIM necə aktivləşdirilir?"]];
    el.innerHTML = `<div class="page v4chat" style="max-width:none"><div class="chatwrap">
      <aside class="chist"><button class="btn primary" id="newChat" style="width:100%">+ Yeni Söhbət</button>
        <label class="csearch" style="max-width:none;margin:10px 0"><span>⌕</span><input placeholder="Mövzularda axtar..." id="histQ"></label>
        <div class="chlist">${topics.map(([t, q], k) => `<button class="${k === 0 ? "on" : ""}" data-q="${q}"><b>${t}</b><span>Sualı göndər</span></button>`).join("")}</div>
        <div class="grow"></div><div class="cuser" style="border:1px solid var(--line);border-radius:10px;padding:8px 10px"><div class="avatar">${esc(Data.persona(App.S.fixture).name.split(" ").map(x => x[0]).join(""))}</div><div><b>${esc(Data.persona(App.S.fixture).name)}</b><span>Abunəçi</span></div></div></aside>
      <section class="chat" aria-label="AI köməkçi">
        <div class="card-hd v4ch">
          <span class="v4av"><span class="asislogo" aria-hidden="true"></span></span>
          <div class="grow" style="flex:1"><h3>AsisCell AI Köməkçi</h3><div class="tiny"><span style="color:var(--ok)">Onlayn</span> <span class="muted">· Süni İntellekt Dəstəyi</span></div></div>
          <button class="btn secondary sm" id="voiceBtn">🎙 Səsli rejim</button>
          <a class="btn secondary sm" href="#/c/explore">▥ Müqayisə aləti</a>
          <button class="btn secondary sm opv4" id="opBtn" title="Canlı operatorla danışmaq">☊ Canlı operatora keç</button></div>
        <div id="qban"></div>
        <div class="log" id="chatlog" aria-live="polite"></div>
        <div class="sttbar hidden" id="sttbar"></div>
        <div class="sugg" id="chatsugg"></div>
        <div class="composer">
          <button class="ibtn" type="button" title="Fayl əlavə et" onclick="toast('Fayl göndərmə bu demoda deaktivdir')">📎</button>
          <button class="ibtn" type="button" title="Şəkil əlavə et" onclick="toast('Şəkil göndərmə bu demoda deaktivdir')">🖼</button>
          <button class="ibtn" id="micBtn" aria-label="Səslə yaz" title="Səslə yaz (mətn göndərilməzdən əvvəl redaktə oluna bilər)">🎙</button>
          <textarea class="input" id="chatin" rows="1" placeholder="AI Köməkçiyə yazın (məs. Balansımı yoxla, Tarifimi dəyiş)..." aria-label="Mesaj"></textarea>
          <button class="ibtn send" id="sendBtn" aria-label="Göndər">➤</button>
        </div>
      </section>
      <aside class="chat-side" id="chatside"></aside></div></div>`;
    const ta = $("#chatin");
    $("#newChat").onclick = async () => { await App.ensureSession(true); reset(); mount(el); toast("Yeni söhbət başladı", "ok"); };
    $("#histQ").oninput = e => { const q = e.target.value.toLowerCase(); el.querySelectorAll(".chlist button").forEach(b => b.style.display = b.innerText.toLowerCase().includes(q) ? "" : "none"); };
    const go = () => { const v = ta.value; ta.value = ""; ta.style.height = ""; send(v); };
    $("#sendBtn").onclick = go;
    ta.onkeydown = e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); go(); } };
    ta.oninput = () => { ta.style.height = "auto"; ta.style.height = Math.min(120, ta.scrollHeight) + "px"; };
    el.addEventListener("click", e => {
      const q = e.target.closest("[data-q]"); if (q) { send(q.dataset.q); return; }
      const r = e.target.closest("[data-retry]"); if (r) { msgs = msgs.filter(m => m.role !== "err"); send(r.dataset.retry); return; }
      const c = e.target.closest('[data-act="confirm"]');
      if (c) { c.closest(".rich").querySelectorAll("button").forEach(b => b.disabled = true); send("Bəli, aktiv et"); }
    });
    $("#micBtn").onclick = () => Voice.stt(ta);
    $("#voiceBtn").onclick = () => Voice.openMode();
    $("#opBtn").onclick = async () => {
      if (!App.S.sid) { toast("Əvvəlcə köməkçiyə bir mesaj yazın", "bad"); return; }
      try { const q = await api("/ui/handoff", {session_id: App.S.sid}); qState = q; drawQueue(); toast("Operator növbəsinə əlavə olundunuz", "ok"); }
      catch (_) { toast("Növbəyə qoşulmaq alınmadı", "bad"); }
    };
    drawQueue();
    draw();
    clearInterval(pollT); pollT = setInterval(pollAgent, 3000);
  }
  return {mount, send, reset, draw, get msgs() { return msgs; }};
})();

/* Səs yazıcı: mikrofon → 16 kHz mono WAV. Danışıq bitəndə (susqunluq) özü dayanır. Səs yalnız tanıma üçün göndərilir, saxlanmır. */
window.Recorder = (() => {
  const RATE = 16000;
  function wav(samples) {
    const b = new ArrayBuffer(44 + samples.length * 2), v = new DataView(b);
    const w = (o, str) => { for (let i = 0; i < str.length; i++) v.setUint8(o + i, str.charCodeAt(i)); };
    w(0, "RIFF"); v.setUint32(4, 36 + samples.length * 2, true); w(8, "WAVE"); w(12, "fmt ");
    v.setUint32(16, 16, true); v.setUint16(20, 1, true); v.setUint16(22, 1, true); v.setUint32(24, RATE, true);
    v.setUint32(28, RATE * 2, true); v.setUint16(32, 2, true); v.setUint16(34, 16, true); w(36, "data"); v.setUint32(40, samples.length * 2, true);
    for (let i = 0; i < samples.length; i++) { const x = Math.max(-1, Math.min(1, samples[i])); v.setInt16(44 + i * 2, x < 0 ? x * 0x8000 : x * 0x7fff, true); }
    return b;
  }
  function b64(buf) { let s = ""; const u = new Uint8Array(buf); for (let i = 0; i < u.length; i += 0x8000) s += String.fromCharCode.apply(null, u.subarray(i, i + 0x8000)); return btoa(s); }
  async function start({onLevel, onAuto, maxSec = 30, silenceMs = 1300, noSpeechMs = 8000} = {}) {
    const stream = await navigator.mediaDevices.getUserMedia({audio: {echoCancellation: true, noiseSuppression: true, autoGainControl: true, channelCount: 1}});
    const ctx = new (window.AudioContext || window.webkitAudioContext)();
    const src = ctx.createMediaStreamSource(stream), proc = ctx.createScriptProcessor(4096, 1, 1);
    const ratio = ctx.sampleRate / RATE, chunks = []; let total = 0, floor = 0.004, spoke = false, lastVoice = 0, done = false;
    const t0 = performance.now();
    proc.onaudioprocess = e => {
      if (done) return;
      const d = e.inputBuffer.getChannelData(0); let sum = 0;
      for (let i = 0; i < d.length; i++) sum += d[i] * d[i];
      const rms = Math.sqrt(sum / d.length), now = performance.now();
      if (!spoke) floor = floor * 0.95 + rms * 0.05;
      const voiced = rms > Math.max(0.012, floor * 3);
      if (voiced) { spoke = true; lastVoice = now; }
      onLevel && onLevel(Math.min(1, rms * 12), voiced);
      const n = Math.floor(d.length / ratio), out = new Float32Array(n);
      for (let i = 0; i < n; i++) out[i] = d[Math.floor(i * ratio)];
      chunks.push(out); total += n;
      if ((spoke && now - lastVoice > silenceMs) || (!spoke && now - t0 > noSpeechMs) || now - t0 > maxSec * 1000) onAuto && onAuto();
    };
    src.connect(proc); proc.connect(ctx.destination);
    return {
      get spoke() { return spoke; },
      stop() {
        if (done) return null; done = true;
        try { proc.disconnect(); src.disconnect(); } catch (_) {}
        stream.getTracks().forEach(t => t.stop()); ctx.close();
        if (!spoke) return null;
        const all = new Float32Array(total); let o = 0; for (const c of chunks) { all.set(c, o); o += c.length; }
        let peak = 0; for (let i = 0; i < all.length; i++) peak = Math.max(peak, Math.abs(all[i]));
        if (peak > 0 && peak < 0.5) { const g = 0.9 / peak; for (let i = 0; i < all.length; i++) all[i] *= g; } // səsi gücləndir
        return b64(wav(all));
      },
      cancel() { done = true; try { proc.disconnect(); src.disconnect(); } catch (_) {} stream.getTracks().forEach(t => t.stop()); ctx.close(); }
    };
  }
  async function transcribe(audio) {
    const r = await fetch("/ui/stt", {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify({audio, mime: "audio/wav"})});
    const j = await r.json().catch(() => ({}));
    if (!r.ok) throw new Error(j.error || ("HTTP " + r.status));
    return (j.text || "").trim();
  }
  const ok = !!(navigator.mediaDevices && navigator.mediaDevices.getUserMedia && (window.AudioContext || window.webkitAudioContext));
  return {start, transcribe, ok};
})();

/* Səs: STT (redaktə olunan transkript) və səsli rejim (dinlə → düşün → danış, sözünü kəsmək mümkün) */
window.Voice = (() => {
  const SR = window.SpeechRecognition || window.webkitSpeechRecognition;
  let rec = null, mode = null;

  function bar(state, text) {
    const b = $("#sttbar"); if (!b) return;
    b.className = "sttbar" + (state === "err" ? " err" : state === "ok" ? " okc" : "") + (state === "idle" ? " hidden" : "");
    b.innerHTML = (state === "listening" ? '<span class="rec-dot"></span>' : "") + esc(text);
  }
  let serverSTT = true, cur = null;
  function sttBrowser(ta) {
    if (!SR) { bar("err", "Bu brauzer nitq tanımanı dəstəkləmir. Mətnlə yazmaq həmişə mümkündür."); return; }
    if (rec) { rec.stop(); return; }
    rec = new SR(); rec.lang = "az-AZ"; rec.interimResults = true; rec.continuous = false; rec.maxAlternatives = 1;
    const base = ta.value ? ta.value + " " : "";
    $("#micBtn").classList.add("on"); bar("listening", "Dinləyirəm… Danışın.");
    rec.onresult = e => { const t = [...e.results].map(r => r[0].transcript).join(" "); ta.value = base + t;
      if (e.results[e.results.length - 1].isFinal) bar("ok", "Transkript hazırdır. Yoxlayın, lazım olsa düzəldin və göndərin."); else bar("listening", "Transkript yazılır…"); };
    rec.onerror = e => bar("err", e.error === "not-allowed" ? "Mikrofon icazəsi verilməyib." : e.error === "no-speech" ? "Səs eşidilmədi. Yenidən cəhd edin." : "Tanıma xətası: " + e.error);
    rec.onend = () => { rec = null; const b = $("#micBtn"); b && b.classList.remove("on"); ta.focus(); };
    try { rec.start(); } catch (_) {}
  }
  async function stt(ta) {
    if (!serverSTT || !Recorder.ok) return sttBrowser(ta);
    if (cur) { finishStt(); return; }
    const btn = $("#micBtn");
    let finishing = false;
    async function finish() {
      if (finishing || !cur) return; finishing = true;
      const r = cur; cur = null; btn && btn.classList.remove("on");
      const audio = r.stop();
      if (!audio) { bar("err", "Səs eşidilmədi. Mikrofona yaxın, aydın danışın və yenidən cəhd edin."); return; }
      bar("listening", "Səs mətnə çevrilir…");
      try {
        const t = await Recorder.transcribe(audio);
        if (!t) { bar("err", "Sözlər anlaşılmadı. Bir də deyin və ya yazın."); return; }
        ta.value = (ta.value ? ta.value + " " : "") + t; ta.focus();
        bar("ok", "Transkript hazırdır. Yoxlayın, lazım olsa düzəldin və göndərin.");
      } catch (e) {
        if (String(e.message).includes("no_key")) { serverSTT = false; bar("err", "Server tanıması qoşulmayıb, brauzer tanımasına keçdim. Yenidən basın."); }
        else bar("err", "Tanıma alınmadı (" + e.message + "). Yenidən cəhd edin və ya yazın.");
      }
    }
    stt.finish = finish;
    try {
      cur = await Recorder.start({onAuto: () => finish()});
      btn && btn.classList.add("on"); bar("listening", "Dinləyirəm… Danışın, susanda özüm dayanacağam.");
    } catch (e) {
      cur = null; bar("err", e && e.name === "NotAllowedError" ? "Mikrofon icazəsi verilməyib. Ünvan sətrindən icazə verin." : "Mikrofon açılmadı: " + (e && e.message || e));
    }
  }
  function finishStt() { stt.finish && stt.finish(); }

  /* Səsləndirmə: ElevenLabs (server) -> Azərbaycan/türk brauzer səsi. Uyğun səs yoxdursa, ingiliscə OXUMURUQ. */
  let player = null, speakTok = 0;
  const brVoice = () => { const vs = ("speechSynthesis" in window) ? speechSynthesis.getVoices() : [];
    return vs.find(v => /^az/i.test(v.lang)) || vs.find(v => /^tr/i.test(v.lang)) || null; };
  function stopSpeaking() {
    speakTok++;
    if (player) { try { player.pause(); } catch (_) {} player = null; }
    if ("speechSynthesis" in window) speechSynthesis.cancel();
  }
  function isSpeaking() { return !!(player && !player.paused) || ("speechSynthesis" in window && speechSynthesis.speaking); }
  async function speak(text, onend) {
    stopSpeaking(); const tok = speakTok; const done = () => { if (tok === speakTok) onend && onend(); };
    try {
      const r = await fetch("/ui/tts", {method: "POST", headers: {"content-type": "application/json"}, body: JSON.stringify({text})});
      if (tok !== speakTok) return;
      if (r.ok) {
        const j = await r.json();
        const a = new Audio("data:" + j.mime + ";base64," + j.audio); player = a;
        a.onended = () => { if (player === a) player = null; done(); }; a.onerror = () => { if (player === a) player = null; done(); };
        await a.play(); return;
      }
    } catch (_) { if (tok !== speakTok) return; }
    const v = brVoice();
    if (!v) { toast("Azərbaycan dilində səs yoxdur: .env faylına ELEVENLABS_API_KEY əlavə edin. Cavab ekranda göstərilir."); done(); return; }
    const u = new SpeechSynthesisUtterance(String(text)); u.lang = v.lang; u.voice = v;
    u.onend = done; u.onerror = done; speechSynthesis.speak(u);
  }

  function openMode() {
    const ov = document.createElement("div"); ov.className = "voice";
    ov.innerHTML = `<div class="vh"><h2 class="grow">Səsli rejim</h2><span class="badge" id="vconn">Hazırlanır</span>
      <button class="btn secondary sm" id="vText">Mətnə qayıt</button></div>
      <div class="vb"><div class="stage">
        <div class="orb" id="orb"><div class="lv"><i></i><i></i><i></i><i></i><i></i></div></div>
        <div class="vstate" id="vstate">Başlamaq üçün “Danış” düyməsini basın</div>
        <div class="vcap" id="vcap"></div>
        <div class="vctl"><button class="btn primary" id="vTalk">🎙 Danış</button><button class="btn secondary" id="vMute">Səsi söndür</button>
          <button class="btn secondary" id="vInt" disabled>Sözünü kəs</button><button class="btn danger" id="vEnd">Bitir</button></div>
        <div class="tiny muted" style="max-width:520px;text-align:center">Səs ElevenLabs (və ya Gemini) ilə mətnə çevrilir, cavabı ElevenLabs Azərbaycan dilində səsləndirir. Səs yazısı saxlanmır. Söhbət mətn rejimi ilə eynidir. Mikrofon yalnız “Dinləyirəm” yazanda aktivdir. Ödənişi aydın «bəli, aktiv et» deməklə və ya ekrandakı düymə ilə təsdiqləyə bilərsiniz; təsdiqdən əvvəl məbləğ həmişə səsləndirilir.</div>
        <div id="vconfirm" style="width:100%;max-width:460px"></div>
      </div><div class="vside"><h3 style="margin-bottom:6px">Canlı transkript</h3><div id="vlog"></div></div></div>`;
    document.body.appendChild(ov);
    mode = {muted: false, live: true, listening: false};
    const st = (cls, text) => { $("#orb").className = "orb " + cls; $("#vstate").textContent = text; };
    const log = (who, t) => { $("#vlog").insertAdjacentHTML("beforeend", `<div class="vline"><b>${who}</b>${esc(t)}</div>`); $("#vlog").scrollTop = 1e9; };
    if (!SR && !Recorder.ok) { $("#vconn").className = "badge bad"; $("#vconn").textContent = "Nitq tanıma yoxdur"; st("", "Bu brauzer səsli rejimi dəstəkləmir. Mətn rejimindən istifadə edin."); $("#vTalk").disabled = true; }
    else { $("#vconn").className = "badge ok dotb"; $("#vconn").textContent = "Hazırdır"; }

    async function handleText(finalT) {
      if (!mode || !finalT.trim()) { st("", "Səs anlaşılmadı. Yenidən “Danış” basın."); return; }
      log("Siz", finalT); st("thinking", "Düşünürəm…"); $("#vcap").textContent = "";
      const out = await Assistant.send(finalT);
      if (!mode) return;
      if (!out) { st("", "Cavab alınmadı. Yenidən cəhd edin."); return; }
      log("Köməkçi", out.text); $("#vcap").textContent = out.text;
      if (out.pending) showConfirm();
      if (mode.muted) { st("", "Cavab ekranda. Davam etmək üçün “Danış” basın."); return; }
      st("speaking", "Danışıram… (sözümü kəsə bilərsiniz)"); $("#vInt").disabled = false;
      speak(out.text, () => { if (!mode) return; $("#vInt").disabled = true;
        if (mode.live && !mode.muted && mode.auto !== false) setTimeout(() => { if (mode && !mode.listening) listen(); }, 350);  // canlı söhbət: cavabdan sonra özü dinləyir
        else st("", "Növbəti sual üçün “Danış” basın."); });
    }
    async function listen() {
      if (!mode || !mode.live) return;
      const waiting = !!App.S.pendingQuote;
      if (waiting) showConfirm();  // səslə "bəli, aktiv et" / "xeyr" demək və ya düyməyə basmaq olar
      if (isSpeaking()) stopSpeaking();
      if (serverSTT && Recorder.ok) {
        let r, stopping = false;
        const stop = async () => {
          if (stopping || !r) return; stopping = true; mode && (mode.listening = false); $("#vTalk").textContent = "🎙 Danış";
          const audio = r.stop(); mode && (mode.rec = null);
          if (!audio) { st("", "Səs eşidilmədi. Danışmaq üçün “Danış” basın."); return; }
          st("thinking", "Səs mətnə çevrilir…");
          try { await handleText(await Recorder.transcribe(audio)); }
          catch (e) { if (String(e.message).includes("no_key")) serverSTT = false; st("", "Tanıma alınmadı. Yenidən cəhd edin."); }
        };
        try {
          r = await Recorder.start({onAuto: stop, onLevel: (lv) => { const o = $("#orb"); o && (o.style.transform = `scale(${1 + lv * 0.25})`); }});
        } catch (e) { st("", "Mikrofon icazəsi yoxdur."); $("#vconn").className = "badge warn"; $("#vconn").textContent = "Xəta"; return; }
        mode.rec = {stop, abort: () => r.cancel()}; mode.listening = true;
        st("listening", waiting ? "Dinləyirəm… «bəli, aktiv et» və ya «xeyr» deyin, ya da düyməyə basın" : "Dinləyirəm… susanda özüm dayanacağam"); $("#vTalk").textContent = "■ Dayan";
        return;
      }
      if (!SR) return;
      const r = new SR(); r.lang = "az-AZ"; r.interimResults = true; mode.rec = r; mode.listening = true;
      st("listening", "Dinləyirəm…"); $("#vTalk").textContent = "■ Dayan";
      let finalT = "";
      r.onresult = e => { const t = [...e.results].map(x => x[0].transcript).join(" "); $("#vcap").textContent = t;
        if (e.results[e.results.length - 1].isFinal) finalT = t; };
      r.onerror = e => { st("", e.error === "not-allowed" ? "Mikrofon icazəsi yoxdur." : "Səs eşidilmədi."); };
      r.onend = () => { mode && (mode.listening = false); $("#vTalk").textContent = "🎙 Danış"; handleText(finalT); };
      try { r.start(); } catch (_) {}
    }
    function showConfirm() {
      const p = App.S.pendingQuote ? Assistant.msgs.slice().reverse().find(m => m.pending)?.pending : null;
      const box = $("#vconfirm"); if (!box) return;
      if (!p) { box.innerHTML = ""; return; }
      const pk = Data.byId(p.pack_id);
      box.innerHTML = `<div class="rich confirm" style="max-width:none"><div class="rh"><b>${esc(pk.name)} paket</b><span class="p">${azn(p.mobile_q + p.wallet_q)}</span></div>
        <div class="small">Mobil ${azn(p.mobile_q)} + pulqabı ${azn(p.wallet_q)}</div>
        <div class="acts"><button class="btn primary" id="vc1">Təsdiqlə</button><button class="btn ghost" id="vc0">Ləğv et</button></div></div>`;
      const done = async txt => { box.innerHTML = ""; st("thinking", "İcra olunur…"); const o = await Assistant.send(txt); if (o && mode) { log("Köməkçi", o.text); $("#vcap").textContent = o.text; st("", "Hazırdır. Davam etmək üçün “Danış” basın."); if (!mode.muted) speak(o.text); } };
      $("#vc1").onclick = () => done("Bəli, aktiv et"); $("#vc0").onclick = () => done("Xeyr, istəmirəm");
    }
    $("#vTalk").onclick = () => { if (mode.listening && mode.rec) mode.rec.stop(); else listen(); };
    $("#vMute").onclick = () => { mode.muted = !mode.muted; $("#vMute").textContent = mode.muted ? "Səsi aç" : "Səsi söndür"; if (mode.muted) stopSpeaking(); };
    $("#vInt").onclick = () => { stopSpeaking(); $("#vInt").disabled = true; listen(); };
    const close = () => { if (mode && mode.rec) try { (mode.rec.abort || mode.rec.stop).call(mode.rec); } catch (_) {} stopSpeaking(); mode = null; ov.remove(); Assistant.draw(); };
    $("#vEnd").onclick = close; $("#vText").onclick = close;
  }
  return {stt, speak, stopSpeaking, openMode};
})();
