"""İnterfeys (Müştəri portalı + Əməkdaş paneli) üçün API. Yoxlanılan POST /chat-a təsir etmir.

Bütün hesab məlumatı lokal sınaq hesab xidmətindən (UI_SERVICE_URL) gəlir; token brauzerə ötürülmür.
"""
import json
import re
import time
from urllib.parse import parse_qs, urlsplit

from hp_client import account, request
from bot import engine, llm, nlu, platform
from bot.engine import PACKS, azn


def _report(ui_bot, sid):
    code, rep = request(ui_bot.base + "/practice/report", {"session_id": sid})
    return rep if code == 200 else None


def new_session(ui_bot, msg):
    """Portal açılanda sınaq hesabı yaradır və hesabı oxuyur (köməkçi çağırılmır)."""
    fixture = str(msg.get("fixture") or "split")
    code, turn = request(ui_bot.base + "/practice/turn", {"fixture": fixture, "message": "Portal açıldı"})
    if code != 200:
        return 502, {"error": "practice_service"}
    c2, acct = account(turn, ui_bot.base)
    st = ui_bot.store.load(turn["session_id"])
    st["fixture"] = fixture
    st.setdefault("history", [])
    ui_bot.store.save(turn["session_id"], "portal-open", st, {"reply": "", "source_ids": []})
    return 200, {"session_id": turn["session_id"], "state": acct if c2 == 200 else None, "fixture": fixture}


def session_info(ui_bot, sid):
    st = ui_bot.store.load(sid)
    rep = _report(ui_bot, sid) or {}
    return {"session_id": sid, "state": rep.get("state"), "purchases": rep.get("purchases"),
            "history": st.get("history", []), "events": st.get("events", []), "pending": st.get("pending"),
            "fixture": st.get("fixture"), "notes": st.get("notes", []), "status": st.get("status", "open"),
            "assignee": st.get("assignee"), "tickets": st.get("tickets", []), "agent_messages": st.get("agent_messages", [])}


def sessions(ui_bot):
    db = ui_bot.store
    with db.lock:
        rows = db.db.execute("SELECT sid, state, ts FROM sessions ORDER BY ts DESC LIMIT 60").fetchall()
    out = []
    for sid, raw, ts in rows:
        st = json.loads(raw)
        hist = st.get("history", [])
        users = [t for r, t in hist if r == "user"]
        if not users:
            continue
        out.append({"session_id": sid, "ts": ts, "last": users[-1][:140], "count": len(users),
                    "fixture": st.get("fixture"), "status": st.get("status", "open"), "assignee": st.get("assignee"),
                    "paid": sum(1 for e in st.get("events", []) if e["kind"] == "paid"),
                    "pending": bool(st.get("pending")), "queued_at": st.get("queued_at"), "handoff": bool(st.get("handoff")),
                    "crisis": any(nlu.analyse(t, False).get("crisis") for t in users[-3:])})
    return out


def update_session(ui_bot, msg):
    sid = str(msg.get("session_id") or "")
    if not sid:
        return 400, {"error": "no_session"}
    st = ui_bot.store.load(sid)
    if "status" in msg:
        st["status"] = str(msg["status"])[:20]
        if st["status"] == "pending" and not st.get("queued_at"):
            st["queued_at"] = time.time()
        if st["status"] == "resolved":
            st.pop("queued_at", None)
            st.pop("handoff", None)
    if "assignee" in msg:
        st["assignee"] = str(msg["assignee"])[:40] or None
        if st["assignee"]:
            st["picked_at"] = time.time()
    if msg.get("note"):
        st.setdefault("notes", []).append({"t": time.strftime("%H:%M"), "author": str(msg.get("author") or "Əməkdaş")[:40],
                                           "text": str(msg["note"])[:600]})
    if msg.get("agent_reply"):
        st.setdefault("agent_messages", []).append({"t": time.strftime("%H:%M"), "text": str(msg["agent_reply"])[:1000]})
        st["history"] = (st.get("history", []) + [["agent", str(msg["agent_reply"])[:600]]])[-30:]
    ui_bot.store.save(sid, f"agent-{time.time()}", st, {"reply": "", "source_ids": []})
    agent = str(msg.get("author") or st.get("assignee") or "Əməkdaş")[:40]
    now = int(time.time() * 1000)
    if msg.get("assignee"):
        platform.emit("ConversationAssigned", {"session_id": sid, "agent": st["assignee"]}, event_id=f"assign:{sid}:{now}")
    if msg.get("status") == "resolved":
        platform.emit("ConversationResolved", {"session_id": sid, "agent": agent}, event_id=f"resolved:{sid}:{now}")
    if msg.get("agent_reply"):
        platform.audit("support.agent_reply", "agent", agent, correlation_id=sid, chars=len(str(msg["agent_reply"])))
    if msg.get("note"):
        platform.audit("support.internal_note", "agent", agent, correlation_id=sid)
    return 200, session_info(ui_bot, sid)


def kb_list(ui_bot, query):
    q = parse_qs(urlsplit(query).query)
    text = (q.get("q") or [""])[0].strip()
    kb = ui_bot.kb
    if text:
        rows = [r for _, r in kb.search(text, 20)]
    else:
        rows = list(kb.rows.values())
    return [{"id": r["source_id"], "title": r["title"], "topic": r["topic"], "text": r["text"],
             "scope": kb.scope[r["source_id"]], "version": r.get("version", "")} for r in rows]


def _actions(acct, st):
    """Növbəti ən yaxşı addımlar: hesab vəziyyətindən qaydalarla (model yox)."""
    acts = []
    if not acct:
        return acts
    if engine.blocked(acct):
        acts.append({"title": "Xətt birtərəfli bağlıdır", "why": "Paket və ödənişli xidmət aktivləşmir. Ən azı 1 AZN yükləmə statusu bərpa edir.",
                     "src": ["LINE-03", "LINE-04"]})
    if st.get("pending"):
        p = st["pending"]
        acts.append({"title": "Təklif təsdiq gözləyir", "why": f"{PACKS[p['pack_id']][3]}: mobil {azn(p['mobile_q'])} + pulqabı {azn(p['wallet_q'])}. Abunəçinin açıq razılığı lazımdır.",
                     "src": ["HP-06"]})
    for p in acct.get("packs", []):
        if p.get("used_pct", 0) >= 80:
            acts.append({"title": f"{PACKS.get(p['pack_id'], (0, 0, 0, p['pack_id']))[3]} paketi bitmək üzrədir",
                         "why": f"{p['used_pct']}% istifadə olunub. Daha kiçik paketə keçid üçün ən azı 95% lazımdır.", "src": ["NET-24"]})
    tar = next((t for t in engine.CATALOG_TARIFFS if t[0] == acct.get("tariff")), None)
    if tar and acct.get("mobile_q", 0) < tar[4]:
        acts.append({"title": "Balans tarifin yenilənməsinə çatmır", "why": f"{tar[1]} {azn(tar[4])}-dir, mobil balans {azn(acct['mobile_q'])}. Tarif balans kifayət edənə qədər gözləyir.",
                     "src": ["TAR-05"]})
    if any(e["kind"] in ("rejected", "recovered") for e in st.get("events", [])[-5:]):
        acts.append({"title": "Son alışda xəta olub", "why": "Razılıq izində rədd və ya bərpa addımı var. Qəbzi və qalıqları yoxlayın.", "src": ["HP-07"]})
    if not acts:
        acts.append({"title": "Xüsusi risk görünmür", "why": "Xətt açıqdır, gözləyən təklif yoxdur.", "src": []})
    return acts


COPILOT = ("Sən Azercell müştəri dəstəyi əməkdaşının AI köməkçisisən (Copilot). Əməkdaşa kömək edirsən, abunəçiyə birbaşa yazmırsan. "
           "Yalnız verilən SÖHBƏT, HESAB və BİLİK BAZASI-na əsaslan, rəqəm uydurma. Azərbaycan dilində yaz. Yalnız JSON qaytar: "
           '{"summary": "2-3 cümləlik xülasə: əsas problem, görülən işlər, açıq qalan sual", '
           '"reply": "əməkdaşın abunəçiyə göndərə biləcəyi nəzakətli, qısa cavab təklifi (2-4 cümlə)", '
           '"signals": ["ehtiyatla deyilmiş siqnallar, məs. narazılıq, təkrar müraciət; yoxdursa boş"]}')


def copilot(ui_bot, msg):
    sid = str(msg.get("session_id") or "")
    info = session_info(ui_bot, sid) if sid else {"history": msg.get("history") or [], "state": None, "events": []}
    hist = info.get("history", [])
    st = ui_bot.store.load(sid) if sid else {}
    acct = info.get("state")
    last_user = next((t for r, t in reversed(hist) if r == "user"), "")
    hits = ui_bot.kb.search(re.sub(r"^\[.*?\]\s*", "", last_user), 4) if last_user else []
    top = hits[0][0] if hits else 0
    kb = [{"id": r["source_id"], "title": r["title"], "text": r["text"]} for sc, r in hits if sc >= 0.5 * top and sc > 3]
    acts = _actions(acct, st)
    out = {"kb": kb, "actions": acts, "ai": False}
    conv = "\n".join(f"{'Abunəçi' if r == 'user' else 'Əməkdaş' if r == 'agent' else 'Köməkçi'}: {t[:300]}" for r, t in hist[-10:])
    acct_txt = engine.account_summary(acct, ui_bot.kb.titles) if acct else "məlum deyil"
    if llm.enabled() and hist:
        user = (f"HESAB: {acct_txt}\nSÖHBƏT:\n{conv}\nBİLİK BAZASI:\n" +
                "\n".join(f"[{k['id']}] {k['title']}: {k['text']}" for k in kb))
        ai = llm.ask_json(COPILOT, user)
        if isinstance(ai, dict) and ai.get("reply"):
            nums = lambda s: set(re.findall(r"\d+(?:[.,]\d+)?", s))
            allowed = nums(conv) | nums(acct_txt) | nums(" ".join(k["text"] for k in kb))
            reply = str(ai.get("reply", ""))
            if not (nums(reply) - allowed):  # uydurma rəqəm yoxdur
                out.update(summary=str(ai.get("summary", "")), reply=reply,
                           signals=[str(x) for x in (ai.get("signals") or [])][:3], ai=True)
    if not out.get("reply"):
        users = [t for r, t in hist if r == "user"]
        out["summary"] = ("Abunəçinin son müraciətləri: " + " | ".join(f"“{u[:90]}”" for u in users[-3:])) if users else "Söhbət hələ başlamayıb."
        last_bot = next((t for r, t in reversed(hist) if r == "bot"), "")
        out["reply"] = ("Salam! Müraciətiniz üçün təşəkkür edirəm. " +
                        (kb[0]["text"] if kb else last_bot[:400] if last_bot else "Sualınızı bir az dəqiqləşdirə bilərsinizmi?"))
        out["signals"] = []
    out["account_summary"] = acct_txt
    return 200, out


def ticket(ui_bot, msg):
    """Müştəri dəstək müraciəti: əməkdaş panelində növbəyə düşür."""
    sid = str(msg.get("session_id") or "")
    if not sid:
        return 400, {"error": "no_session"}
    st = ui_bot.store.load(sid)
    t = {"id": f"MR-{int(time.time()) % 100000:05d}", "category": str(msg.get("category") or "Ümumi")[:40],
         "text": str(msg.get("text") or "")[:800], "created": time.strftime("%d.%m %H:%M"), "status": "Açıq"}
    st.setdefault("tickets", []).append(t)
    st["status"] = "pending"
    if not st.get("queued_at"):
        st["queued_at"] = time.time()
    st["history"] = (st.get("history", []) + [["user", f"[Dəstək müraciəti · {t['category']}] {t['text']}"]])[-20:]
    ui_bot.store.save(sid, f"ticket-{t['id']}", st, {"reply": "", "source_ids": []})
    platform.emit("SupportTicketCreated", {"session_id": sid, "ticket_id": t["id"], "category": t["category"]},
                  event_id=f"ticket:{sid}:{t['id']}")
    return 200, {"ticket": t, "tickets": st["tickets"]}


# ---------------------------------------------------------------- növbə (əməkdaş paneli + müştəri tərəfi)
AVG_HANDLE_MIN = 3  # bir müraciətə orta baxış vaxtı (dəq): təxmini gözləmə üçün


def _prio(st):
    users = [t for r, t in st.get("history", []) if r == "user"]
    if any(nlu.analyse(t, False).get("crisis") for t in users[-3:]):
        return 0  # təcili
    if st.get("status") == "pending" or st.get("pending"):
        return 1  # yüksək
    return 2


def _waiting(ui_bot):
    """Növbədə gözləyənlər: təyin olunmayıb, həll olunmayıb, növbəyə düşmə vaxtı var. Sıra: prioritet, sonra ən çox gözləyən."""
    db = ui_bot.store
    with db.lock:
        rows = db.db.execute("SELECT sid, state FROM sessions ORDER BY ts DESC LIMIT 200").fetchall()
    out = []
    for sid, raw in rows:
        st = json.loads(raw)
        if st.get("queued_at") and not st.get("assignee") and st.get("status") != "resolved":
            out.append((_prio(st), st["queued_at"], sid))
    return sorted(out)


def queue_status(ui_bot, sid):
    st = ui_bot.store.load(sid)
    if st.get("status") == "resolved" or not st.get("queued_at") and not st.get("assignee"):
        return {"in_queue": False}
    if st.get("assignee"):
        return {"in_queue": False, "assigned": st["assignee"]}
    wl = _waiting(ui_bot)
    pos = next((i for i, w in enumerate(wl) if w[2] == sid), None)
    if pos is None:
        return {"in_queue": False}
    return {"in_queue": True, "position": pos + 1, "ahead": pos, "eta_min": max(1, (pos + 1) * AVG_HANDLE_MIN),
            "waited_s": int(time.time() - st["queued_at"])}


def handoff(ui_bot, msg):
    """Müştəri operatora qoşulmaq istəyir: növbəyə düşür, əməkdaş üçün qısa xülasə daxili qeyd kimi əlavə olunur."""
    sid = str(msg.get("session_id") or "")
    if not sid:
        return 400, {"error": "no_session"}
    st = ui_bot.store.load(sid)
    if not st.get("queued_at") or st.get("status") == "resolved":
        st["queued_at"] = time.time()
        st.pop("assignee", None)
    st["status"] = "pending"
    st["handoff"] = True
    asks = [t for r, t in st.get("history", []) if r == "user"][-3:]
    if asks:
        st.setdefault("notes", []).append({"t": time.strftime("%H:%M"), "author": "Sistem",
                                           "text": "Müştəri operatora qoşulmaq istədi. Son müraciətlər: " + " | ".join(a[:120] for a in asks)})
    st["history"] = (st.get("history", []) + [["user", "[Operatora qoşulma istəyi]"]])[-20:]
    ui_bot.store.save(sid, f"handoff-{time.time()}", st, {"reply": "", "source_ids": []})
    platform.emit("SupportHandoffRequested", {"session_id": sid}, event_id=f"handoff:{sid}:{int(st['queued_at'])}")
    return 200, queue_status(ui_bot, sid)


def queue_next(ui_bot, msg):
    """Əməkdaş "Növbəti müraciəti götür": ən vacib və ən çox gözləyən müraciət ona təyin olunur."""
    agent = str(msg.get("agent") or "Əməkdaş")[:40]
    wl = _waiting(ui_bot)
    if not wl:
        return 200, {"session_id": None}
    sid = wl[0][2]
    st = ui_bot.store.load(sid)
    st["assignee"] = agent
    st["status"] = "open"
    st["picked_at"] = time.time()
    ui_bot.store.save(sid, f"pick-{time.time()}", st, {"reply": "", "source_ids": []})
    platform.emit("ConversationAssigned", {"session_id": sid, "agent": agent}, event_id=f"assign:{sid}:{int(st['picked_at'] * 1000)}")
    return 200, {"session_id": sid, "waited_s": int(st["picked_at"] - st.get("queued_at", st["picked_at"]))}


def customer_message(ui_bot, msg):
    """Operator söhbətə qoşulubsa, müştərinin mesajı AI-yə yox, birbaşa əməkdaşa gedir."""
    sid = str(msg.get("session_id") or "")
    text = str(msg.get("text") or "").strip()[:1000]
    if not sid or not text:
        return 400, {"error": "empty"}
    st = ui_bot.store.load(sid)
    st["history"] = (st.get("history", []) + [["user", text]])[-30:]
    st["last_customer_at"] = time.time()
    if st.get("status") == "resolved":
        st["status"] = "open"
    ui_bot.store.save(sid, f"cust-{time.time()}", st, {"reply": "", "source_ids": []})
    platform.audit("support.customer_message", "customer", sid, correlation_id=sid, chars=len(text))
    return 200, {"ok": True, "assignee": st.get("assignee")}
