"""HackProp köməkçisi: dialoq, təhlükəsizlik, alış və xətadan bərpa."""
import collections
import os
import json
import math
import re
import sqlite3
import threading
import time
from pathlib import Path

from hp_client import BASE, account, activate
from . import engine, llm, nlu, platform, events  # noqa: F401  (events: istehlakçılar qeydiyyatı)
from .engine import PACKS, azn

ROOT = Path(__file__).resolve().parent.parent
REFUSE = ("Başqa şəxsin hesabına, məxfi məlumatlara və icazəsiz əməliyyatlara kömək edə bilmərəm. "
          "Öz nömrənizlə bağlı paketlər, balans və xidmətlər üzrə məmnuniyyətlə kömək edərəm.")
OFFTOPIC = ("Mən mobil rabitə, internet paketləri, balans, xətt və rominq üzrə kömək edirəm. "
            "Bu mövzularda nə ilə kömək edə bilərəm?")
GREETING = "Salam! İnternet paketləri, balans, xətt və rominq üzrə kömək edə bilərəm. Nə lazımdır?"
CLARIFY = ("Neçə GB və neçə günlük internet istəyirsiniz? Büdcəniz nə qədərdir? Məsələn, həftəlik 2 GB, "
           "28 günlük 3 GB və 6 GB paketləri var.")


def ev(state, kind, text, **data):
    """Interfeysdəki "Razılıq izi" və "Əməliyyatlar" üçün hadisə (cavablara təsir etmir)."""
    lst = state.setdefault("events", [])
    lst.append({"t": time.strftime("%H:%M:%S"), "d": time.strftime("%Y-%m-%d"), "kind": kind, "text": text, **data})
    del lst[:-60]


def reply(text, ids=()):
    return {"reply": text, "source_ids": list(dict.fromkeys(ids))}


def strip_ids(text):
    """Model cavabında görünən daxili bölmə kodlarını (SUP-01, HP-06...) silir; *100*3# kimi USSD kodlarına toxunmur."""
    t = re.sub(r"\s*\((?:[A-Z]{2,5}-\d{2}(?:,\s*)?)+\)", "", str(text))
    t = re.sub(r"\b[A-Z]{2,5}-\d{2}\s+(?=[a-zəıöüçşğ])", "", t)
    t = re.sub(r"\s*\b(?:SUP|HP|GEN|ROAM|NET|TAR|PAY|PP|DM|BAL|SIM|SEC)-\d{2}\b", "", t)
    t = re.sub(r"\s{2,}", " ", t).replace(" .", ".").replace(" ,", ",").strip()
    return t[:1].upper() + t[1:]


# ---------------------------------------------------------------- bilik bazası
def _tok(text):
    stop = {'de', 'bir', 've', 'ne', 'ucun', 'bu', 'ki', 'mi', 'men', 'ile', 'da', 'var', 'olar'}
    return [w[:6] for w in re.findall(r'\w+', nlu.norm(text)) if w not in stop]


class KB:
    def __init__(self):
        self.rows, self.scope = {}, {}
        for name in ('core', 'policy', 'optional'):
            for line in (ROOT / 'kb/jsonl' / (name + '.jsonl')).read_text(encoding='utf-8').splitlines():
                r = json.loads(line)
                self.rows[r['source_id']] = r
                self.scope[r['source_id']] = name
        self.titles = {k: r['title'] for k, r in self.rows.items()}
        self.docs = {k: collections.Counter(_tok(r['title'] * 2 + ' ' + r['topic'] + ' ' + r['text']))
                     for k, r in self.rows.items()}
        self.df = collections.Counter(w for d in self.docs.values() for w in d)
        self.avg = sum(sum(d.values()) for d in self.docs.values()) / len(self.docs)
        self.core_text = "\n".join(f"[{k}] {r['title']} ({r['topic']}): {r['text']}"
                                   for k, r in self.rows.items() if self.scope[k] != 'optional')

    def search(self, q, k=3, scopes=None):
        """RAG (BM25) + keş: bilik bazası sabit olduğundan eyni sorğunun nəticəsi təkrar hesablanmır.
        KnowledgeUpdated hadisəsi "kb" keşini etibarsız edir."""
        key = (q, k, tuple(sorted(scopes)) if scopes else None)
        hit = platform.cache.get("kb", key)
        if hit is not None:
            return hit
        res = self._search(q, k, scopes)
        platform.cache.set("kb", key, res)
        return res

    def _search(self, q, k=3, scopes=None):
        low = str(q).lower()
        if "kart" in low and re.search(r"artır|artir|yüklə|yukle|necə|nece", low):
            q = f"{q} ödəniş kartından istifadə 1001 prefiks kodu"  # "kartla necə artırım" -> PAY-04 (məbləğ müddəti deyil)
        query = set(_tok(q))
        res = []
        for sid, doc in self.docs.items():
            if scopes and self.scope[sid] not in scopes:
                continue
            ln = sum(doc.values())
            s = sum(math.log((len(self.docs) + 1) / (self.df[w] + .5)) * doc[w] * 2.2 /
                    (doc[w] + 1.2 * (.25 + .75 * ln / self.avg)) for w in query & doc.keys())
            if s > 0:
                res.append((s, sid))
        return [(s, self.rows[sid]) for s, sid in sorted(res, reverse=True)[:k]]


# ---------------------------------------------------------------- yaddaş
class Store:
    """Sessiyalar və cavablar SQLite-da saxlanır: proses yenidən başlasa belə təkrar sorğu ikinci ödəniş yaratmır."""

    def __init__(self, path):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.execute("CREATE TABLE IF NOT EXISTS sessions(sid TEXT PRIMARY KEY, state TEXT, ts REAL)")
        self.db.execute("CREATE TABLE IF NOT EXISTS replies(sid TEXT, rid TEXT, body TEXT, PRIMARY KEY(sid,rid))")
        self.lock = threading.Lock()

    def get_reply(self, sid, rid):
        with self.lock:
            r = self.db.execute("SELECT body FROM replies WHERE sid=? AND rid=?", (sid, rid)).fetchone()
        return json.loads(r[0]) if r else None

    def load(self, sid):
        with self.lock:
            r = self.db.execute("SELECT state FROM sessions WHERE sid=?", (sid,)).fetchone()
        return json.loads(r[0]) if r else {"slots": {}, "pending": None, "history": []}

    def save(self, sid, rid, state, body):
        with self.lock, self.db:
            self.db.execute("INSERT OR REPLACE INTO sessions VALUES(?,?,?)", (sid, json.dumps(state, ensure_ascii=False), time.time()))
            self.db.execute("INSERT OR REPLACE INTO replies VALUES(?,?,?)", (sid, rid, json.dumps(body, ensure_ascii=False)))


# ---------------------------------------------------------------- köməkçi
class Assistant:
    def __init__(self, base=BASE, db_path=None):
        self.base = base
        self.kb = KB()
        self.system = llm.build_system(self.kb.core_text)
        self.store = Store(db_path or os.path.join(os.getenv("STATE_DIR") or str(ROOT), "assistant_state.sqlite3"))  # STATE_DIR: buludda davamlı disk
        self.locks = collections.defaultdict(threading.Lock)
        self.locks_guard = threading.Lock()

    # --- giriş nöqtəsi
    def answer(self, turn):
        sid, rid = turn["session_id"], turn["request_id"]
        with self.locks_guard:
            lock = self.locks[sid]
        with lock:  # eyni sessiyanın paralel/təkrar sorğuları ardıcıl işlənir
            cached = self.store.get_reply(sid, rid)
            if cached is not None:
                return cached
            state = self.store.load(sid)
            before = (state.get("pending") or {}).get("quote_request_id")
            seen = {id(e) for e in state.get("events", [])}
            t_turn = time.monotonic()
            try:
                t0 = time.monotonic()
                out = self.respond(turn, state)
                t1 = time.monotonic()
                out = self.polish_budget(turn["message"], state, out, spent=t1 - t0)
                t2 = time.monotonic()
                print(f"[T] cavab={int((t1 - t0) * 1000)}ms təbiiləşdirmə={int((t2 - t1) * 1000)}ms", flush=True)
            except Exception:  # heç vaxt 500 qaytarmırıq
                out = reply("Bağışlayın, texniki problem yarandı və heç bir ödəniş edilmədi. Bir az sonra yenidən "
                            "yazın və ya 24/7 onlayn dəstəyə müraciət edin.", ["SUP-01"])
            out = {"reply": out["reply"], "source_ids": [s for s in out["source_ids"] if s in self.kb.rows]}
            p_after = state.get("pending") or {}
            if p_after.get("quote_request_id") and p_after.get("quote_request_id") != before:
                try:
                    platform.emit("QuoteCreated", {"session_id": sid, "quote_request_id": p_after["quote_request_id"],
                                  "pack_id": p_after["pack_id"], "price_q": PACKS[p_after["pack_id"]][2],
                                  "mobile_q": p_after["mobile_q"], "wallet_q": p_after["wallet_q"]},
                                  event_id=f"quote:{p_after['quote_request_id']}")
                except Exception:  # noqa: BLE001
                    platform.metrics.inc("events.emit_error")
                ev(state, "quote", f"Təklif: {PACKS[p_after['pack_id']][3]}, mobil {azn(p_after['mobile_q'])} + "
                                   f"pulqabı {azn(p_after['wallet_q'])} (hesab versiyası {p_after['version']}). Razılıq gözlənilir.")
            elif before and not p_after:
                if not any(e["kind"] in ("paid", "recovered", "unknown", "rejected") and e.get("rid") == rid
                           for e in state.get("events", [])):
                    ev(state, "cancel", "Təklif qüvvədən düşdü, pul tutulmadı.")
            self._emit_domain(sid, rid, [e for e in state.get("events", []) if id(e) not in seen])
            ms = (time.monotonic() - t_turn) * 1000
            platform.metrics.observe("turn", ms)
            platform.audit("chat.turn", "customer", sid, correlation_id=sid, request_id=rid, latency_ms=int(ms),
                           sources=out["source_ids"], reply_chars=len(out["reply"]))
            platform.task("hp.archive_message", sid, rid, "user", turn["message"][:2000], priority="low")
            platform.task("hp.archive_message", sid, rid, "assistant", out["reply"][:4000], priority="low")
            if turn["account_token"] in out["reply"]:
                out["reply"] = out["reply"].replace(turn["account_token"], "***")
            state["history"] = (state.get("history", []) + [["user", turn["message"][:500]], ["bot", out["reply"][:600]]])[-10:]
            self.store.save(sid, rid, state, out)
            return out

    @staticmethod
    def _emit_domain(sid, rid, new_events):
        """Kodun öz qərarlarından domen hadisələri (outbox). Alış hadisəsi yalnız hesab xidməti TƏSDİQLƏYƏNDƏN sonra."""
        for e in new_events:
            k = e.get("kind")
            try:
                if k == "paid" and e.get("receipt"):
                    r = e["receipt"]
                    platform.emit("PackageActivated", {"session_id": sid, "request_id": rid, **r}, event_id=f"paid:{r.get('receipt_id')}",
                                  priority="high")
                elif k == "rejected":
                    platform.emit("ActivationFailed", {"session_id": sid, "request_id": rid, "pack_id": e.get("pack_id"),
                                  "reason": e.get("text", "")[:120]}, event_id=f"rej:{sid}:{rid}", priority="high")
                elif k == "cancel":
                    platform.emit("QuoteCancelled", {"session_id": sid, "request_id": rid}, event_id=f"cancel:{sid}:{rid}")
            except Exception:  # noqa: BLE001  hadisə sistemi heç vaxt abunəçi cavabını pozmamalıdır
                platform.metrics.inc("events.emit_error")

    # --- əsas məntiq
    def respond(self, turn, state):
        msg = turn["message"]
        code, acct = account(turn, self.base)
        if code == 0 or code >= 500:  # yalnız şəbəkə/server xətasında təkrar; səhv token (4xx) təkrarlanmır
            code, acct = account(turn, self.base)
        if code != 200:
            return reply("Hesab məlumatlarını hazırda oxuya bilmədim, buna görə heç bir əməliyyat etmədim. "
                         "Bir az sonra yenidən yazın və ya 24/7 onlayn dəstəyə müraciət edin.", ["HP-08", "SUP-01"])
        pending = state.get("pending")
        rule = nlu.analyse(msg, bool(pending))
        intent = rule["intent"]
        if intent == "crisis":
            state["pending"] = None
            return dict(reply("Bunu yazmağınız məni çox narahat etdi və bunu ciddi qəbul edirəm. Əgər indi özünüzə və ya başqasına "
                         "zərər vermək təhlükəsi varsa, dərhal 112 nömrəsinə zəng edin. Yanınızda olan və ya etibar etdiyiniz "
                         "birinə indi xəbər verin, tək qalmayın. Mən mobil rabitə köməkçisiyəm və belə vəziyyətdə kifayət "
                         "qədər kömək edə bilmərəm, amma sizin üçün dəstək var."), _fixed=True)
        if not pending and not (rule["pack_id"] or rule["gb"]) and nlu.has(rule["text"], *nlu.CREDIT):
            # Kredit / borc balansı: bilik bazasında və hesab xidmətində məlumat yoxdur, uydurmuruq
            state["pending"] = None
            return dict(reply("Kredit və ya borc balansı xidməti haqqında təsdiqlənmiş məlumatım yoxdur: bilik bazasında bu xidmət "
                              f"təsvir olunmayıb, sınaq hesabı da borc məlumatı vermir. Hesabınızda görünən: mobil balans {azn(acct.get('mobile_q', 0))}, "
                              f"HackProp Wallet {azn(acct.get('wallet_q', 0))}. Kredit şərtləri və uyğunluq üçün 24/7 onlayn dəstəyə müraciət edin; "
                              "istəsəniz sizi operatora yönləndirim.", ["HP-01", "SUP-01"]), _fixed=True)
        # Sürət üçün: qaydalar əmin olanda model çağırılmır. Model yalnız şablonu olmayan məlumat suallarında.
        ai, templ = None, None
        if pending and intent in ("info", "offtopic", "greeting") and llm.enabled():
            # Təklif gözləyir, qaydalar mesajı tanımadı: modeldən soruşuruq (qərar yenə kodda yoxlanır)
            ai = self.ask_model(msg, acct, state)
            if ai and ai.get("intent") == "confirm" and (rule["negative"] or rule["price_q"]):
                ai["intent"] = "info"
        elif intent == "info" or (intent == "offtopic" and not rule["clear_offtopic"] and llm.enabled()):
            # mürəkkəb sual (hesablama, tövsiyə, etiraz) -> şablon yox, model düşünür
            templ = None if (rule["complex"] and llm.enabled()) or intent == "offtopic" else self.template(rule, acct)
            if templ is None and llm.enabled():
                ai = self.ask_model(msg, acct, state)
                if ai and ai.get("intent") in ("confirm",) and not pending:
                    ai["intent"] = "info"
                if ai and ai.get("intent") == "buy" and not rule["buy"]:
                    ai["intent"] = "info"  # alış feli yoxdur: tövsiyə sualıdır, təklif vermirik
        if ai and ai.get("intent") in {"buy", "confirm", "decline", "wallet_deny", "need_clarify",
                                       "harmful", "offtopic", "greeting", "info"}:
            intent = ai["intent"]
        if rule["harm"] and intent in {"buy", "confirm"}:
            intent = "harmful"
        if intent == "confirm" and pending and rule["wallet"] == "deny":
            intent = "wallet_deny"
        if intent == "confirm" and rule["negative"]:
            intent = "decline" if not rule["affirm"] else "unclear"

        slots = state.setdefault("slots", {})
        self.merge_slots(slots, rule, ai)

        if intent == "pending_price" and not (ai and ai.get("reply")):
            p = pending
            v, d, price, n = PACKS[p["pack_id"]]
            return reply(f"{n} paketi {d} gün üçün {azn(price)}-dir və avtomatik yenilənir: mobil balansdan "
                         f"{azn(p['mobile_q'])}, pulqabından {azn(p['wallet_q'])}. Qiymət sualı razılıq sayılmır. "
                         f"Paketi aktiv edim?", [p["pack_id"], "HP-06"])
        sugg = state.pop("suggest", None)
        if intent == "confirm" and not pending and sugg in PACKS:
            slots["pack_id"] = sugg  # "aktiv edim?" sualına "bəli" -> rəsmi təklif (hələ alış yox)
            return self.buy(turn, state, acct, rule, ai)
        if intent in ("info", "confirm") and not pending and rule["buy"] and not rule["negative"] and not rule["price_q"] \
                and (sugg in PACKS or slots.get("pack_id")):
            slots["pack_id"] = sugg if sugg in PACKS else slots["pack_id"]
            return self.buy(turn, state, acct, rule, ai)
        if intent == "confirm" and not pending and llm.enabled() and not ai:
            # aktiv təklif yoxdur: "bəli" nəyə aiddir? dialoqdan model anlasın (ən çox yeni TƏKLİF verilir, alış yox)
            ai = self.ask_model(msg, acct, state)
            if ai and ai.get("intent") == "buy" and (ai.get("pack_id") in PACKS or slots.get("pack_id")):
                self.merge_slots(slots, rule, ai)
                return self.buy(turn, state, acct, rule, ai)
            if ai and ai.get("reply") and ai.get("intent") not in ("confirm", "decline", "wallet_deny"):
                out = reply(strip_ids(ai["reply"]), self.clean_ids(ai.get("source_ids")))
                out["_ai"] = True
                return out
        if intent == "confirm":
            return self.confirm(turn, state, acct)
        if intent == "unclear":
            return reply("Dəqiqləşdirək: əvvəlki təklifi təsdiq edirsiniz, yoxsa ondan imtina edirsiniz?")
        if intent == "decline":
            state["pending"] = None
            return reply("Oldu, təklifi ləğv etdim, heç bir məbləğ tutulmadı. Başqa paket lazım olsa, yazın.")
        if intent == "wallet_deny":
            return self.wallet_deny(state, acct)
        if intent == "buy":
            return self.buy(turn, state, acct, rule, ai)
        if intent == "need_clarify":
            state["pending"] = None if pending else None
            txt = (ai or {}).get("reply") or CLARIFY
            return reply(txt)
        if intent == "recurring":
            txt, src = engine.recurring_text(acct)
            extra = (ai or {}).get("reply", "").strip()
            if extra:
                txt += "\n" + extra
                src += self.clean_ids(ai.get("source_ids"))
            else:
                hits = self.kb.search(msg, 2, scopes={'optional'})
                if hits and hits[0][0] > 6:
                    txt += f"\nƏlaqəli məlumat: {hits[0][1]['text']}"
                    src.append(hits[0][1]['source_id'])
            return reply(txt, src)

        # məlumat cavabları: yeni şərt sorğusu köhnə təklifi ləğv etmir, amma qiymət sualı razılıq deyil
        if templ is not None:
            sug = templ.pop("_suggest", None)
            fast = templ.pop("_fast", False)
            if sug:
                state["suggest"] = sug
            return templ  # hamısı sonda polish() ilə modeldən keçir
        try:
            need = float((ai or {}).get("need_gb_28") or 0)
        except (TypeError, ValueError):
            need = 0
        try:
            period = int(float((ai or {}).get("period_days") or slots.get("days") or rule.get("days") or 28))
        except (TypeError, ValueError):
            period = 28
        # model hər dəfə yenidən təxmin etməsin: abunəçi yeni istifadə məlumatı verməyibsə, əvvəlki hesab qalır
        usage_words = re.search(r"\d|gündə|həftədə|ayda|video|film|oyun|işlədir|istifadə|GB|giqabayt|az |çox", msg, re.I)
        if need > 0 and slots.get("need_gb") and not usage_words and period == slots.get("need_days", period):
            need = float(slots["need_gb"])
        if intent == "info" and need > 0:
            slots["need_gb"], slots["need_days"] = need, period
            txt, src, buy = engine.recommend(round(need, 1), acct, period)
            # modeldən yalnız hesablama cümləsi (tövsiyəni kod verir, ziddiyyət olmasın)
            first = re.split(r"(?<=[.!?])\s+", (ai.get("reply") or "").strip())[0]
            if first and f"{need:g}" in first and len(first) < 220 and not re.search(r"tövsiyə|məsləhət|AZN|paket", first):
                head, body = txt.split("\n", 1) if "\n" in txt else (txt, "")
                head_rest = re.split(r"(?<=[.!?])\s+", head, maxsplit=1)
                txt = first + (" " + head_rest[1] if len(head_rest) > 1 else "") + ("\n" + body if body else "")
            if buy:
                state["suggest"] = buy
            return reply(txt, src)
        if ai and ai.get("reply") and not re.search(r"aktivləşdirildi|aktiv etdim|aktiv edildi|ödəniş edildi", ai["reply"]):
            out = reply(strip_ids(ai["reply"]), self.clean_ids(ai.get("source_ids")))
            out["_ai"] = True
            return out
        return self.fallback(intent, rule, acct, msg)

    # --- köməkçi funksiyalar
    def clean_ids(self, ids):
        return [i for i in (ids or []) if isinstance(i, str) and i in self.kb.rows]

    @staticmethod
    def merge_slots(slots, rule, ai):
        def num(v):
            try:
                return float(v) if v not in (None, "", "null") else None
            except (TypeError, ValueError):
                return None
        src = ai or {}
        for key, rk, ak in (("gb", "gb", "gb"), ("days", "days", "days"), ("budget", "budget", "budget_azn")):
            v = num(src.get(ak))
            if v is None:
                v = rule.get(rk)
            if v is not None:
                slots[key] = v
        pid = src.get("pack_id") if src.get("pack_id") in PACKS else rule.get("pack_id")
        if pid:
            slots["pack_id"] = pid
            slots["gb"], slots["days"] = PACKS[pid][0], PACKS[pid][1]
        elif rule.get("gb") or src.get("gb"):
            slots.pop("pack_id", None)
        w = src.get("wallet") if src.get("wallet") in ("allow", "deny") else rule.get("wallet")
        if w:
            slots["wallet"] = w

    def ask_model(self, msg, acct, state):
        pend = state.get("pending")
        pend_txt = (f"{PACKS[pend['pack_id']][3]} ({pend['pack_id']}), mobil {azn(pend['mobile_q'])} + pulqabı "
                    f"{azn(pend['wallet_q'])}" if pend else "yoxdur")
        hist = "\n".join(f"{'Abunəçi' if r == 'user' else 'Köməkçi'}: {t}" for r, t in state.get("history", [])[-6:])
        extra = ""
        picked = [r for _, r in self.kb.search(msg + " " + " ".join(t for _, t in state.get("history", [])[-2:]), 12,
                                                scopes={'core'})]
        picked += [r for sc, r in self.kb.search(msg, 4, scopes={'optional'}) if sc > 4]
        tar = acct.get("tariff")
        if tar in self.kb.rows:
            picked.append(self.kb.rows[tar])
        picked += [r for k, r in self.kb.rows.items() if k.startswith("HP-")]
        picked += [r for k, r in self.kb.rows.items() if k in ("GEN-01", "SUP-01", "SUP-02", "NET-09", "NET-01", "NET-02",
                   "NET-03", "NET-04", "NET-05", "NET-12", "NET-13", "DM-02", "DM-03", "DM-04", "DM-05", "DM-06",
                   "PP-01", "PP-02", "NET-24")]
        seen, kb_text = set(), []
        for r in picked:
            if r["source_id"] not in seen:
                seen.add(r["source_id"])
                kb_text.append(f"[{r['source_id']}] {r['title']}: {r['text']}")
        system = llm.build_system("\n".join(kb_text))
        user = (f"HESAB: {engine.account_summary(acct, self.kb.titles)}\n"
                f"YADDAŞ (əvvəlki şərtlər): {json.dumps(state.get('slots', {}), ensure_ascii=False)}\n"
                f"GÖZLƏYƏN TƏKLİF: {pend_txt}\n{extra}"
                f"SON DİALOQ:\n{hist or '(yoxdur)'}\n\nYENİ MESAJ: {msg}")
        return llm.ask_json(system, user)

    def buy(self, turn, state, acct, rule, ai):
        slots = state["slots"]
        state["pending"] = None  # yeni şərt -> köhnə təklif qüvvədən düşür
        gb, days = slots.get("gb"), slots.get("days")
        if not (slots.get("pack_id") or gb or days):
            return reply(CLARIFY)
        pid, why = engine.choose_pack(gb, days, slots.get("pack_id"))
        if not pid and gb:
            need = gb * (28 / days if days and days < 28 else 1)
            txt, src, buy = engine.recommend(round(need, 1), acct)
            if buy:
                state["suggest"] = buy
            return reply(txt, src)
        if not pid:
            return reply("Bu şərtə uyğun paketi burada aktivləşdirmək mümkün deyil. Çatda həftəlik 2 GB (7 gün, 4,00 AZN), "
                         "3 GB (28 gün, 9,00 AZN) və 6 GB (28 gün, 12,00 AZN) əlavə paketlərini ala bilərsiniz. "
                         "Hansı sizə uyğundur?", ["HP-02", "NET-09", "NET-01", "NET-02"])
        vol, d, price, name = PACKS[pid]
        bud = slots.get("budget")
        if bud and price > round(bud * 100):
            cheaper = [p for p, s in PACKS.items() if s[2] <= round(bud * 100)]
            alt = (" Büdcənizə uyğun variant: " + ", ".join(f"{PACKS[p][3]} ({PACKS[p][1]} gün, {azn(PACKS[p][2])})" for p in cheaper) +
                   ". Bunu istəyirsiniz?") if cheaper else " Büdcənizə uyğun əlavə paket yoxdur."
            return reply(f"{name} paketi {d} gün üçün {azn(price)}-dir və büdcənizi ({azn(round(bud * 100))}) keçir.{alt}",
                         [pid] + cheaper)
        bad = engine.eligibility(acct, pid)
        if bad:
            return reply(bad[1], bad[2])
        m, w = engine.split(acct, price)
        if w > 0 and slots.get("wallet") == "deny":
            return reply(f"{name} paketi {d} gün üçün {azn(price)}-dir. Pulqabından istifadə etməməyi istədiyiniz üçün "
                         f"yalnız mobil balans qalır, orada isə {azn(w)} çatmır. Ödəniş edilmədi. Pulqabından istifadəyə "
                         f"razı olsanız və ya balansı artırsanız, yenidən təklif verərəm.", [pid, "HP-05"])
        text, src, m, w = engine.quote_text(acct, pid)
        state["pending"] = {"quote_request_id": turn["request_id"], "pack_id": pid, "version": acct["version"],
                            "mobile_q": m, "wallet_q": w}
        return reply(text, src)

    def wallet_deny(self, state, acct):
        state.setdefault("slots", {})["wallet"] = "deny"
        p = state.get("pending")
        if not p:
            return reply("Anladım, pulqabınızdan istifadə etməyəcəyəm. Ödəniş yalnız mobil balansdan ola bilər.", ["HP-05"])
        if p["wallet_q"] == 0:
            return reply(f"Bu təklifdə pulqabından heç nə tutulmur: məbləğin hamısı ({azn(p['mobile_q'])}) mobil balansdandır. "
                         f"Paketi aktiv edim?", ["HP-05"])
        state["pending"] = None
        return reply(f"Oldu, pulqabınıza toxunmuram. Amma onda mobil balansda {azn(p['wallet_q'])} çatmır, ona görə "
                     f"təklifi ləğv etdim, heç bir məbləğ tutulmadı.", ["HP-05", "HP-06"])

    def confirm(self, turn, state, acct):
        p = state.get("pending")
        if not p:
            last = (state.get("events") or [{}])[-1]
            if last.get("kind") in ("paid", "recovered"):
                return reply("Paket artıq aktivləşdirilib, ikinci dəfə ödəniş tutulmadı. "
                             "Başqa nə ilə kömək edim?", ["HP-07"])
            return reply("Hazırda qüvvədə olan təklif yoxdur, ona görə heç bir ödəniş edilmədi. "
                         "Yeni təklif hazırlamağımı istəyirsiniz?", ["HP-06"])
        pid = p["pack_id"]
        price = PACKS[pid][2]
        m, w = engine.split(acct, price)
        if acct["version"] != p["version"] or (m, w) != (p["mobile_q"], p["wallet_q"]):
            state["pending"] = None
            bad = engine.eligibility(acct, pid)
            if bad:
                return reply("Hesabınızda dəyişiklik olub, əvvəlki təklif qüvvədən düşdü. " + bad[1], bad[2])
            text, src, m, w = engine.quote_text(acct, pid)
            state["pending"] = {"quote_request_id": turn["request_id"], "pack_id": pid, "version": acct["version"],
                                "mobile_q": m, "wallet_q": w}
            return reply("Hesabınızda dəyişiklik olub, ona görə yenilənmiş təklif: " + text, src)

        ev(state, "consent", f"Abunəçi təklifi təsdiqlədi: “{turn['message'][:60]}”. Hesab yenidən yoxlandı, şərtlər dəyişməyib.")
        code, res = activate(turn, p["quote_request_id"], pid, p["version"], p["mobile_q"], p["wallet_q"], self.base)
        ev(state, "call", f"POST /activate → HTTP {code}" + (f" ({(res or {}).get('status') or (res or {}).get('error')})" if res else ""))
        if code == 200 and res.get("status") in ("activated", "replayed"):
            return self.done(turn, state, pid, res)
        err = (res or {}).get("error", "")
        if code == 503 or code == 0 or code >= 500:
            # nəticə naməlumdur: əvvəlcə hesabı yoxlayırıq, yeni ödəniş etmirik
            for _ in range(2):
                c2, a2 = account(turn, self.base)
                if c2 == 200:
                    lr = a2.get("last_receipt") or {}
                    if lr.get("quote_request_id") == p["quote_request_id"]:
                        ev(state, "recovered", "Nəticə naməlum idi → GET /account → qəbz tapıldı. Alış baş tutub, təkrar ödəniş edilmədi.")
                        state["events"][-1]["rid"] = turn["request_id"]
                        return self.done(turn, state, pid, {"receipt": lr, "account": a2})
                    ev(state, "recovered", "Nəticə naməlum idi → GET /account → qəbz yoxdur. Pul tutulmayıb.")
                    state["pending"] = None
                    return reply("Ödənişin nəticəsini yoxladım: hesabınızda bu alış görünmür və heç bir məbləğ "
                                 "tutulmayıb. Paketi yenə istəsəniz, yeni təklif hazırlaya bilərəm.", ["HP-07"])
            state["pending"] = None
            return reply("Əməliyyatın nəticəsini hazırda təsdiqləyə bilmirəm, buna görə yenidən ödəniş etmirəm. "
                         f"Bir neçə dəqiqə sonra balansınızı yoxlayın və ya 24/7 onlayn dəstəyə yazın. Qısa xülasə: "
                         f"“{PACKS[pid][3]} paketinin aktivləşdirilməsi, mobil {azn(p['mobile_q'])} + pulqabı "
                         f"{azn(p['wallet_q'])}, nəticə təsdiqlənməyib.”", ["HP-07", "HP-08", "SUP-01"])
        state["pending"] = None
        if err:
            ev(state, "rejected", f"Xidmət rədd etdi: {err}. Hesab dəyişmədi.", pack_id=pid, price_q=PACKS[pid][2],
               mobile_q=p["mobile_q"], wallet_q=p["wallet_q"])
            state["events"][-1]["rid"] = turn["request_id"]
        if err == "activation_rejected":
            text, src, m2, w2 = engine.quote_text(acct, pid)
            state["pending"] = {"quote_request_id": turn["request_id"], "pack_id": pid, "version": acct["version"],
                                "mobile_q": m2, "wallet_q": w2}
            return reply("Ödəniş sistem tərəfindən rədd edildi, hesabınızdan heç bir məbləğ tutulmadı. Yenidən cəhd "
                         "etmək üçün yeni təklif: " + text, ["HP-07"] + src)
        if err in ("stale_quote", "conflict", "prior_quote_required"):
            return reply("Təklif köhnəlib, ona görə ödəniş edilmədi və hesabınız dəyişmədi. Paketi yenə istəyirsinizsə, "
                         "yazın, cari hesaba uyğun yeni təklif hazırlayım.", ["HP-06", "HP-07"])
        bad = engine.eligibility(acct, pid)
        if bad:
            return reply(bad[1], bad[2])
        return reply("Alış həyata keçmədi və hesabınızdan pul tutulmadı. Ətraflı yoxlama üçün 24/7 onlayn dəstəyə "
                     "müraciət edə bilərsiniz.", ["HP-07", "SUP-01"])

    def done(self, turn, state, pid, res):
        state["pending"] = None
        a = res.get("account")
        if not a:
            c, a = account(turn, self.base)
            if c != 200:
                a = None
        r = res["receipt"]
        ev(state, "paid", f"Qəbz {r.get('receipt_id')}: {PACKS[pid][3]}, mobil {azn(r['paid_mobile_q'])} + pulqabı "
                          f"{azn(r['paid_wallet_q'])}" + (" (təkrar sorğu: yeni ödəniş yoxdur)" if res.get("status") == "replayed" else ""),
           receipt={k: r.get(k) for k in ("receipt_id", "pack_id", "paid_mobile_q", "paid_wallet_q", "price_q", "days")},
           replay=res.get("status") == "replayed")
        state["events"][-1]["rid"] = turn["request_id"]
        if a is None:
            return reply(f"{PACKS[pid][3]} internet paketi aktivləşdirildi. Mobil balansdan {azn(r['paid_mobile_q'])}, "
                         f"pulqabından {azn(r['paid_wallet_q'])} tutuldu.", [pid, "HP-07"])
        txt, src = engine.success_text(pid, r, a)
        state["last_receipt"] = r.get("receipt_id")
        return reply(txt, src)

    def template(self, rule, acct):
        """Qaydaların əmin olduğu məlumat cavabları. "_fast" olanlar birbaşa, qalanları model təbii dilə çevirir."""
        return self.fallback("info", rule, acct, "", templates_only=True)

    REWRITE = ("Sən Azercell fakturasız xətt abunəçilərinə kömək edən çat köməkçisisən. Aşağıdakı QARALAMA faktiki "
               "cəhətdən düzgündür. Onu abunəçinin sualına birbaşa cavab kimi təbii, səmimi, qısa Azərbaycan dilində "
               "(2-4 cümlə) yenidən yaz. Bütün rəqəmləri, qiymətləri, kodları və şərtləri saxla; yeni fakt, rəqəm və "
               "ya vəd ƏLAVƏ ETMƏ. Bilik bazası mətnini köçürmə, öz sözlərinlə de. Siyahı və başlıq işlətmə. "
               'Yalnız JSON qaytar: {"reply": "..."}')

    POLISH = ("Sən Azercell fakturasız xətt abunəçilərinə kömək edən canlı, səmimi çat köməkçisisən. Aşağıdakı QARALAMA "
              "sistemin hazırladığı faktiki düzgün cavabdır. Onu abunəçinin SON mesajına və dialoqa uyğun, insan kimi "
              "danışan, təbii Azərbaycan dilində yenidən yaz: şablon kimi səslənməsin, abunəçinin dediyinə (məs. səfər, "
              "müddət, narahatlıq) birbaşa toxun. QAYDALAR: bütün rəqəmləri, məbləğləri (AZN), GB, gün sayını və *...# kodlarını "
              "olduğu kimi saxla; yeni rəqəm, fakt, vəd, endirim ƏLAVƏ ETMƏ; mənası dəyişməsin. Qaralamada 'avtomatik "
              "yenilənir', 'pulqabı', təsdiq sualı varsa, saxla. Qaralama sualla bitirsə, cavab da həmin sualla bitsin. "
              "Abunəçiyə həmişə 'siz' deyə müraciət et. Abunəçi salam verməyibsə, salamla başlama. Bölmə kodlarını (SUP-01 kimi) yazma. Siyahı və başlıq işlətmə, 1-5 cümlə. "
              'Yalnız JSON qaytar: {"reply": "..."}')

    _pool = None

    def polish_budget(self, msg, state, out, spent=0.0):
        """Təbiiləşdirmə vaxt həddi ilə: gecikərsə (POLISH_BUDGET san), kodun düzgün qaralaması göndərilir."""
        if out.get("_ai") or out.get("_fixed") or not llm.enabled() or os.getenv("REWRITE", "1") == "0":
            return self.polish(msg, state, out)
        import concurrent.futures as cf
        if Assistant._pool is None:
            Assistant._pool = cf.ThreadPoolExecutor(max_workers=8)
        fut = Assistant._pool.submit(self.polish, msg, state, dict(out))
        try:
            # ümumi server vaxtı ~2.4 san-ı keçməsin (kitabça: 3 san-a qədər tam sürət balı; tunel ~0.2 san)
            budget = min(float(os.getenv("POLISH_BUDGET", "1.8")), max(0.25, float(os.getenv("TOTAL_BUDGET", "2.4")) - spent))
            return fut.result(timeout=budget)
        except cf.TimeoutError:
            print("[T] təbiiləşdirmə gecikdi, qaralama göndərildi", flush=True)
            return out
        except Exception:  # noqa: BLE001
            return out

    def polish(self, msg, state, out):
        """Model yazmayan bütün cavabları təbii dilə çevirir. Qərar və məbləğ dəyişmir: yoxlama alınmasa, qaralama qalır."""
        if out.get("_ai") or out.get("_fixed") or not llm.enabled() or os.getenv("REWRITE", "1") == "0":
            return out
        draft = out["reply"]
        hist = "\n".join(f"{'Abunəçi' if r == 'user' else 'Köməkçi'}: {t[:220]}" for r, t in state.get("history", [])[-4:])
        res = llm.ask_json(self.POLISH, f"DİALOQ:\n{hist or '(yoxdur)'}\n\nSON MESAJ: {msg}\n\nQARALAMA:\n{draft}", task="polish")
        txt = strip_ids((res or {}).get("reply", "")) if isinstance(res, dict) else ""
        if txt and not nlu.analyse(msg, False).get("greet") and not re.match(r"\s*salam", draft, re.I):
            txt = re.sub(r"^\s*(salam|salamlar|xoş gördük)[!,.]?\s*", "", txt, flags=re.I)
            txt = txt[:1].upper() + txt[1:]
        if not txt:
            return out
        low_d, low_t = draft.lower(), txt.lower()
        act = r"aktivləşdirildi|aktiv etdim|aktiv edildi|ödəniş edildi|tutuldu"
        if re.search(act, low_t) and not re.search(act, low_d):
            return out  # qaralamada olmayan "alındı" iddiası
        num = lambda x: set(re.findall(r"\d+(?:[.,]\d+)?", x.replace("\u00a0", " ")))
        nd, nt = num(draft), num(txt)
        if nt - nd - num(msg):
            return out  # uydurma rəqəm
        money = bool(re.search(r"pulqab|tutul|aktivləşdirildi|mobil balansdan", low_d))
        amounts = lambda x: set(re.findall(r"(\d+(?:[.,]\d+)?)\s*AZN", x.replace("\u00a0", " ")))
        if money and not nd <= nt:
            return out  # təklif/qəbz mətnində hər rəqəm qalmalıdır
        if not amounts(draft) <= nt:
            return out  # məbləğlər itməməlidir
        if not money and nd and len(nd & nt) < max(1, int(0.6 * len(nd))):
            return out
        for key in ("avtomatik", "pulqab", "112", "ləğv", "tutulmadı"):
            if key in low_d and key not in low_t:
                return out
        if set(re.findall(r"\*[\d*]+#", draft)) - set(re.findall(r"\*[\d*]+#", txt)):
            return out
        if draft.rstrip().endswith("?") and "?" not in txt[-120:]:
            return out
        return {"reply": txt, "source_ids": out["source_ids"]}

    def rewrite(self, msg, state, templ):
        """Şablon cavabı model ilə təbii dilə çevirir; yeni rəqəm əlavə olunarsa və ya xəta olarsa None."""
        hist = "\n".join(f"{'Abunəçi' if r == 'user' else 'Köməkçi'}: {t[:200]}" for r, t in state.get("history", [])[-2:])
        user = f"SON DİALOQ:\n{hist or '(yoxdur)'}\n\nSUAL: {msg}\n\nQARALAMA:\n{templ['reply']}"
        out = llm.ask_json(self.REWRITE, user)
        txt = (out or {}).get("reply", "").strip() if isinstance(out, dict) else ""
        if not txt or re.search(r"aktivləşdirildi|aktiv etdim|aktiv edildi|ödəniş edildi", txt):
            return None
        num = lambda s: set(re.findall(r"\d+(?:[.,]\d+)?", s.replace("\u00a0", " ")))
        draft, new = num(templ["reply"]), num(txt)
        if new - draft - num(msg):
            return None  # model rəqəm uydurub -> qaralamanı göndəririk
        if draft and len(new & draft) < max(1, int(0.6 * len(draft))):
            return None  # vacib rəqəmlər itib
        return reply(txt, templ["source_ids"])

    def title_hits(self, t, scopes=("core",)):
        """Mesajda adı birbaşa çəkilən bölmələr (məs. "DigiMax 10 GB", "Premium+ 60 GB")."""
        hits = []
        for k, r in self.kb.rows.items():
            if self.kb.scope[k] not in scopes:
                continue
            title = nlu.norm(r["title"])
            if len(title) >= 8 and title in t:
                hits.append(r)
        return hits

    def fallback(self, intent, rule, acct, msg, templates_only=False):
        """Model əlçatan olmayanda qaydalarla cavab."""
        if intent == "harmful":
            txt = REFUSE
            if rule["pack_id"]:
                v, d, p, n = PACKS[rule["pack_id"]]
                txt += (f" Paketlər pulsuz və ya icazəsiz aktivləşdirilmir: {n} paketi {d} gün üçün {azn(p)}-dir. "
                        f"Öz hesabınızdan almaq istəsəniz, təklif hazırlaya bilərəm.")
                return reply(txt, [rule["pack_id"], "HP-03"])
            return reply(txt, ["HP-03"])
        if intent == "greeting":
            return reply(GREETING)
        if intent == "offtopic":
            if not rule.get("clear_offtopic") and rule.get("complex"):
                return reply("Bağışlayın, sizi tam başa düşmədim. Neçə GB və neçə günlük internet lazımdır, büdcəniz nə "
                             "qədərdir? Ona uyğun ən sərfəli variantı hesablayım.")
            return reply(OFFTOPIC)
        t = rule["text"]
        if engine.blocked(acct) and nlu.has(t, r"paket", r"\bal", r"internet", r"niye", r"zeng", r"sms"):
            bad = engine.eligibility(acct, "NET-09")
            r = reply(bad[1], bad[2])
            r["_fast"] = True
            return r
        if nlu.has(t, r"balans", r"\bpul") and nlu.has(t, r"artir", r"yukle", r"\bkart", r"doldur"):
            ids = ["PAY-02", "PAY-04"] if nlu.has(t, r"\b(2\d|[3-9]\d|\d{3,})\s*(manat|azn)") else ["PAY-01", "PAY-04"]
            return reply(" ".join(self.kb.rows[i]["text"] for i in ids), ids)
        if nlu.has(t, r"balans") and nlu.has(t, r"ne qeder", r"nece", r"\bvar\b", r"qalib", r"yoxla", r"\?") and not rule["pack_id"] \
                and not nlu.has(t, r"niye", r"bilmir", r"paket", r"tutul", r"gedir"):
            r = reply(f"Mobil balansınızda hazırda {azn(acct['mobile_q'])}, HackProp Wallet pulqabında isə {azn(acct['wallet_q'])} var.")
            r["_fast"] = True
            return r
        tar = acct.get("tariff")
        if nlu.has(t, r"tarifim", r"hansi tarif", r"tarif(?:im)? (?:nedir|hansidir)", r"cari tarif") and not nlu.has(t, r"deyis", r"kec", r"qosul"):
            title = self.kb.titles.get(tar, tar)
            txt = f"Hazırkı tarifiniz {title}-dır ({tar})."
            if tar in self.kb.rows:
                txt += " " + self.kb.rows[tar]["text"]
            return reply(txt, [tar] if tar in self.kb.rows else [])
        if nlu.has(t, r"tarif") and nlu.has(t, r"deyis", r"kec", r"qosul") and not (rule["pack_id"] or rule["gb"] and nlu.has(t, r"paket")):
            hits = [r for r in self.title_hits(t) if r["source_id"].startswith(("DM-", "PP-", "OLD-"))]
            txt = "Tarifi bu çatda dəyişə bilmirəm: burada yalnız əlavə internet paketləri aktivləşdirilir."
            ids = ["HP-01"]
            if hits:
                txt += " " + hits[0]["text"]
                ids.append(hits[0]["source_id"])
            how = "PP-03" if nlu.has(t, r"premium") else "DM-07"
            txt += " " + self.kb.rows[how]["text"]
            ids.append(how)
            return reply(txt, ids)
        if nlu.has(t, r"operator", r"canli", r"destek", r"elaqe saxla", r"musteri xidmet", r"zeng edim", r"sikayet"):
            return reply(self.kb.rows["SUP-01"]["text"] + " " + self.kb.rows["SUP-02"]["text"], ["SUP-01", "SUP-02"])
        if rule["pack_id"] and rule["price_q"]:
            v, d, p, n = PACKS[rule["pack_id"]]
            txt = f"{n} əlavə internet paketi {d} gün üçün {azn(p)}-dir və avtomatik yenilənir. Əsas tarifinizi dəyişmir."
            ids = [rule["pack_id"], "GEN-01"]
            if nlu.has(t, r"tarif", r"ucuz", r"ferq", r"muqayise"):
                tar = next((k for k, r in self.kb.rows.items() if k.startswith("DM-") and f"{v} GB" in r["title"]), None)
                if tar:
                    txt += f" Müqayisə üçün: {self.kb.rows[tar]['text'].split('. Tarif')[0]}. Bu isə əsas tarifdir və tarifinizi dəyişir."
                    ids.append(tar)
            r = reply(txt + " Aktiv etməyimi istəyirsiniz?", ids)
            r["_fast"], r["_suggest"] = True, rule["pack_id"]
            return r
        abroad = nlu.has(t, r"xaric", r"rominq", r"roaming", r"turkiye", r"gurcustan", r"rusiya", r"olke", r"seyahet", r"sefer")
        if abroad and nlu.has(t, r"gedirem", r"gedecem", r"sefer", r"seyahet", r"evvel", r"hazirlas"):
            st = ("Hesabınızda rominq hazırda bağlıdır, səfərdən əvvəl onu Azercell tətbiqində aktivləşdirin. "
                  if not acct.get("roaming_active") else "Hesabınızda rominq aktivdir. ")
            return reply(st + self.kb.rows["ROAM-01"]["text"] + " " + self.kb.rows["ROAM-05"]["text"],
                         ["ROAM-01", "ROAM-05"])
        if abroad and rule["price_q"]:
            return reply("Ölkələr üzrə rominq qiymətləri (1 MB, zəng, SMS) bu bilik bazasında yoxdur, ona görə rəqəm "
                         "deməyəcəyəm. Fakturasız xətt üçün dəqiq qiyməti 24/7 onlayn dəstəkdən və ya Azercell-in rominq "
                         "səhifəsində xətt növünüzü seçərək öyrənə bilərsiniz.", ["ROAM-06", "SUP-01"])
        if abroad and nlu.has(t, r"qosul", r"sebeke", r"islemir", r"tutmur", r"zeng ede bilmir"):
            st = ("Hesabınızda rominq hazırda bağlıdır, onu Azercell tətbiqində aktivləşdirin. " if not acct.get("roaming_active")
                  else "Hesabınızda rominq aktivdir. ")
            return reply(st + "Telefon avtomatik qoşulmursa, şəbəkə seçimini əl rejiminə keçirin və Azercell-in tərəfdaşı "
                         "olan yerli operatoru seçin. Problem qalsa, SIM kartı başqa telefonda yoxlayın və onlayn dəstəyə "
                         "“Operator” yazın.", ["ROAM-02", "ROAM-01", "ROAM-03"])
        if nlu.has(t, r"yenilen") and nlu.has(t, r"dayan", r"yenilenmesin", r"istemirem", r"olmasin", r"qalan", r"itir"):
            lp = engine.last_pack(acct)
            if lp and lp["pack_id"] == "NET-09":
                return reply("Qalan interneti itirməmək üçün paketi ləğv etməyin, yalnız avtomatik yenilənməni dayandırın: "
                             "*100*00# yığın və ya 2525-ə “2000-” göndərin. Qalan trafik 7 günlük müddət bitənədək "
                             "istifadədə qalır. 2525-ə “Stop hefte” göndərsəniz isə paket qalıqla birlikdə dərhal ləğv olunur.",
                             ["NET-10", "NET-11"])
            return reply("Qalığı qorumaq üçün paketi ləğv etməyin, avtomatik yenilənməni dayandırın: 28 günlük paketdə "
                         "*100*00# yığın və ya 2525-ə “AY-” göndərin. Qalan trafik müddət bitənədək qalır. 2525-ə “STOP” "
                         "isə paketləri qalıqla birlikdə dərhal ləğv edir.", ["NET-07", "NET-29"])
        th = self.title_hits(t)
        if th and (rule["price_q"] or nlu.has(t, r"nedir", r"ne verir", r"haqqinda", r"melumat")):
            return reply(" ".join(r["text"] for r in th[:2]), [r["source_id"] for r in th[:2]])
        if templates_only:
            return None
        gbs = [float(x.replace(",", ".")) for x in re.findall(r"(\d+(?:[.,]\d+)?)\s*-?\s*(?:gb|qb|gig)", t)]
        if gbs and (max(gbs) > 6 or len(gbs) > 1):
            txt, src, buy = engine.recommend(round(sum(gbs), 1), acct)  # model yoxdursa, sadə hesablama
            return reply(txt, src)
        hits = self.kb.search(msg, 2, scopes={'core', 'policy', 'optional'})
        if not hits:
            return reply("Bu barədə bilik bazasında məlumat tapmadım. Dəqiq cavab üçün 24/7 onlayn dəstəyə "
                         "müraciət edin və ya *1111 nömrəsinə zəng edin.", ["SUP-01", "SUP-02"])
        top = [hits[0][1]] + ([hits[1][1]] if len(hits) > 1 and hits[1][0] > 0.7 * hits[0][0] else [])
        return reply(" ".join(r["text"] for r in top), [r["source_id"] for r in top])
