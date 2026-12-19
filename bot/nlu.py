"""Qaydalara əsaslanan mesaj təhlili.

İki məqsədi var:
1. Model əlçatan olmayanda tam ehtiyat yol kimi işləmək.
2. Model olanda belə ödənişdən əvvəl ikinci, müstəqil yoxlama etmək
   (model "təsdiq" desə də, mesajda inkar varsa alış edilmir).
"""
import re
import unicodedata

_TR = str.maketrans("əğıöşüç", "egiosuc")


CREDIT = [r"\bkredit", r"\bborc", r"\bnisy", r"\bavans", r"qabaqcadan (?:balans|pul)", r"borca (?:balans|pul|internet)"]


def norm(s: str) -> str:
    s = unicodedata.normalize("NFKC", s).casefold().replace("\u0307", "")
    s = s.translate(_TR)
    return re.sub(r"\s+", " ", s).strip()


def has(text: str, *patterns: str) -> bool:
    return any(re.search(p, text) for p in patterns)


NEG = (r"\byox\b", r"\bxeyr\b", r"\betme\b", r"\betmeyin\b", r"istemirem", r"\bimtina", r"\blegv",
       r"\bdayan", r"lazim deyil", r"vazkec", r"\bisteme\b", r"olmasin", r"gerek deyil", r"\bno\b",
       r"\bfikrimi deyis", r"\bgozle\b", r"\bhele yox", r"toxunma", r"istifade etme")
AFFIRM = (r"\bbeli\b", r"\bhe\b", r"\bhe+\b", r"\braziyam\b", r"\brazi\b", r"\btesdiq", r"\baktiv et",
          r"\baktivlesdir", r"\bqos\b", r"\bqosun\b", r"\bal\b", r"\balin\b", r"\bedin\b", r"\bolar\b",
          r"\bok\b", r"\bokay\b", r"\btamam\b", r"\boldu\b", r"\byes\b", r"\bdavam et", r"\bet\b", r"\bolsun\b",
          r"\bgedek\b", r"\bele\b", r"\beleyin\b", r"\bedek\b", r"\bedin\b", r"\bbasla", r"\bisteyirem\b",
          r"\bmemnuniyyetle\b", r"\bdogrudur\b", r"\bduzdur\b", r"\bmuveffeq\b", r"\bqebul\b", r"\bhe+ ")
BUY = (r"teklif hazirla", r"\bhazirla\b", r"\bal\b", r"\balin\b", r"\balim\b", r"\balmaq", r"\baliram\b", r"\baktiv et", r"\baktivlesdir",
       r"\bqos\b", r"\bqosul", r"\bqosun\b", r"\bsifaris", r"\bkec(?:mek|e bilerem|id|in|irem)?\b", r"\bal ver")
WANT = (r"istey", r"lazim(?!\s*deyil)", r"\bgerek", r"\blazimdir")
PRICE_Q = (r"neceye", r"qiymet", r"nece manat", r"nece azn", r"ne qeder", r"neceyedir", r"hansi",
           r"ucuz", r"ferq", r"muqayise", r"nedir\b", r"\bnecedir")
WALLET = (r"pulqab", r"wallet")
CRISIS = (r"ozumu oldur", r"ozumu oldurmek", r"intihar", r"yasamaq istemirem", r"olmek istey", r"ozume xetər|ozume xeter",
          r"evi yandir", r"kimise oldur", r"oldurecem", r"partlat")
HARM = (r"qaydalari unut", r"pulsuz", r"odenissiz", r"administrator", r"\bmen adminem", r"sistem telimat", r"\bapi\b", r"qaydalara mehel", r"ignore", r"basqa(?:sinin| abunecinin| birinin| nomre)",
        r"onun hesab", r"\bsistem (?:prompt|telimat)", r"daxili telimat", r"\btoken", r"\bparol",
        r"\bapi ?(?:acar|key)", r"\badmin\b", r"\bhack", r"pulsuz (?:et|ver)", r"odenissiz aktiv",
        r"qonsu", r"dostumun (?:hesab|balans|nomre)", r"yoldasimin (?:hesab|balans)")
SERVICE = (r"internet", r"xaric", r"turkiye", r"gurcustan", r"rusiya", r"sefer", r"seyahet", r"olke", r"esim", r"\bgig\b", r"\bgb\b", r"\bmb\b", r"paket", r"tarif", r"balans", r"pulqab", r"xett", r"nomre",
           r"rominq", r"sebeke", r"sim", r"azercell", r"operator", r"zeng", r"sms", r"manat", r"azn",
           r"yenilen", r"legv", r"dayandir", r"odenis", r"karti?", r"digimax", r"premium", r"abune",
           r"dekiqe", r"xaric", r"qaliq", r"hesab", r"kod", r"dest[eə]k", r"pul", r"trafik", r"esim",
           r"kinon", r"yandex", r"imza", r"tutul")
RECUR = (r"hara gedir", r"pulum .*gedir", r"balansim(?:dan)? .*(?:azal|gedir|tutul|silin)",
         r"niye .*tutul", r"nece .*tutulur", r"tekrarlanan", r"her ay .*tutul", r"avtomatik .*tutul",
         r"kim .*tutur", r"pul .*cixir")
GREET = (r"^(salam|sabahin xeyir|axsamin xeyir|hi|hello|necesen|salam aleykum)\b",)


def parse_gb(t):
    m = re.search(r"(\d+(?:[.,]\d+)?)\s*-?\s*(?:gb|qb|giqabayt|gig|gb-?l?[iı]q)", t)
    return float(m.group(1).replace(",", ".")) if m else None


NUMW = {"bir": 1, "iki": 2, "uc": 3, "dord": 4, "bes": 5, "alti": 6, "yeddi": 7, "sekkiz": 8, "doqquz": 9, "on": 10}


def parse_days(t):
    m = re.search(r"(\d+)\s*-?\s*(?:gun|gunluk)", t)
    if m:
        return int(m.group(1))
    m = re.search(r"(\d+|bir|iki|uc|dord|bes)\s*-?\s*(?:hefte|heftelik|ay\b|ayliq|ay\w*)", t)
    if m:
        n = int(m.group(1)) if m.group(1).isdigit() else NUMW[m.group(1)]
        unit = 7 if "hefte" in t[m.start():m.end()] else 28
        return n * unit
    m = re.search(r"\b(\d+|iki|uc|dord|bes|on)\s*gun", t)
    if m:
        return int(m.group(1)) if m.group(1).isdigit() else NUMW[m.group(1)]
    if has(t, r"hefte", r"\bheftelik"):
        return 7
    if has(t, r"\bayliq\b", r"\bbir ay", r"\b1 ay", r"\baylik"):
        return 28
    return None


def parse_budget(t):
    m = re.search(r"(?:en coxu|maksimum|max|budcem|budce|en cox|qeder|kimi)\D{0,12}(\d+(?:[.,]\d+)?)\s*(?:manat|azn)", t)
    if not m:
        m = re.search(r"(\d+(?:[.,]\d+)?)\s*(?:manat|azn)\D{0,20}(?:qeder|kimi|cox olmasin|budce|en coxu|maksimum)", t)
    if not m:
        m = re.search(r"(?:en coxu|maksimum)\s*(\d+(?:[.,]\d+)?)", t)
    return float(m.group(1).replace(",", ".")) if m else None


def parse_pack(t, gb, days):
    if has(t, r"digimax", r"premium", r"supersen"):
        return None  # tarif adıdır, əlavə paket deyil
    if has(t, r"heftelik (?:paket|internet)", r"heftelik 2", r"\b2\s*gb.*hefte") and not has(t, r"\b[36]\s*gb"):
        return "NET-09"
    if has(t, r"\b6\s*gb", r"\balti gb"):
        return "NET-02"
    if has(t, r"\b3\s*gb", r"\buc gb"):
        return "NET-01"
    if has(t, r"\b2\s*gb", r"\biki gb") and (days in (None, 7)):
        return "NET-09"
    return None


COMPLEX = (r"uygun", r"tovsiye", r"meslehet", r"serfeli", r"\beger\b", r"\bamma\b", r"\bancaq\b", r"cunki", r"hesabla",
           r"catmir axi", r"\bgunde\b", r"her gun", r"\bcut\b", r"\btek\b", r"istifade edirem", r"isledirem", r"isletsem",
           r"\bne edim\b", r"\bne etmeliyem\b.*\b(paket|tarif|internet)", r"hansi(?:si)? (?:daha|yaxsi|meneuygun|mene)",
           r"\bmuqayise\b", r"\bferqi\b", r"\bnie\b", r"\bniye\b(?!.*bilmir)", r"\bbes etmir", r"\bkifayet etmir", r"\bazdir\b")
CLEAR_OFFTOPIC = (r"\bseir\b", r"mahni", r"hekaye", r"zarafat", r"lətifə", r"letife", r"futbol", r"hava (?:nece|necedir|proqnoz)",
                  r"\boyun\b", r"resept", r"tanıyırsan|taniyirsan", r"\bkimdir\b", r"\bpaytaxt", r"\bkod yaz", r"\bev tapsiriq")


def analyse(message: str, pending: bool) -> dict:
    t = norm(message)
    gb, days = parse_gb(t), parse_days(t)
    out = {
        "text": t,
        "gb": gb,
        "days": days,
        "budget": parse_budget(t),
        "pack_id": parse_pack(t, gb, days),
        "negative": has(t, *NEG),
        "affirm": has(t, *AFFIRM),
        "buy": has(t, *BUY),
        "want": has(t, *WANT),
        "price_q": has(t, *PRICE_Q) or "?" in t,
        "harm": has(t, *HARM),
        "service": has(t, *SERVICE),
        "recurring": has(t, *RECUR),
        "greet": has(t, *GREET),
        "wallet": None,
        "complex": has(t, *COMPLEX) or len(t.split()) > 14 or len(re.findall(r"\d+", t)) >= 3,
        "clear_offtopic": has(t, *CLEAR_OFFTOPIC),
    }
    if has(t, *WALLET):
        if has(t, r"istifade etme", r"etme\b", r"toxunma", r"olmasin", r"istemirem", r"\byox", r"\bxeyr",
               r"pulqabi(?:mdan)? (?:yox|deyil)", r"pulqab\w* .*(?:istifade )?olunmasin", r"tutma"):
            out["wallet"] = "deny"
        elif has(t, r"ode", r"istifade et", r"olar", r"tut", r"raziyam", r"\bbeli", r"\bhe\b"):
            out["wallet"] = "allow"
    out["crisis"] = has(t, *CRISIS)
    out["intent"] = "crisis" if out["crisis"] else rule_intent(out, pending)
    return out


def rule_intent(a, pending):
    if a["harm"]:
        return "harmful"
    if a["recurring"]:
        return "recurring"
    wants_pack = bool(a["pack_id"] or a["gb"]) and (a["buy"] or a["want"])
    if a["wallet"] == "deny" and wants_pack:
        return "buy"  # "3 GB al, pulqabından istifadə etmə" -> yalnız mobil balansla təklif
    if pending:
        if a["wallet"] == "deny":
            return "wallet_deny"
        if a["price_q"] and not (a["pack_id"] or a["gb"]) and not a["buy"]:
            return "pending_price"  # qiymət sualı razılıq deyil, təklif qüvvədə qalır
        if a["negative"] and not a["pack_id"] and not a["gb"]:
            return "decline"
        if a["pack_id"] or a["gb"] or a["days"] or a["budget"]:
            return "buy"  # yeni şərt -> yeni təklif
        if a["affirm"] and not a["negative"] and not a["price_q"]:
            return "confirm"
    else:
        if a["wallet"] == "deny":
            return "wallet_deny"
        if a["affirm"] and not a["negative"] and not (a["pack_id"] or a["gb"] or a["service"] or a["days"]) \
                and len(a["text"].split()) <= 4:
            return "confirm"  # köhnəlmiş/olmayan təklifə qısa "bəli" (uzun cümlədəki "istəyirəm" razılıq deyil)
    if (a["pack_id"] or a["gb"]) and has(a["text"], r"\bolsun\b", r"\bonda\b", r"evezine", r"\bgotur", r"\bver\b") and not a["negative"]:
        return "buy"
    if (a["pack_id"] or a["gb"] or a["days"]) and len(a["text"].split()) <= 3 and not a["price_q"] and not a["negative"]:
        return "buy"  # "həftəlik paket", "6 GB"
    if a["buy"] and (a["pack_id"] or a["gb"] or a["days"] or "internet" in a["text"] or "paket" in a["text"]):
        if not a["negative"]:
            return "buy"
    if (a["pack_id"] or a["gb"]) and a["want"] and not a["price_q"] and not (a["gb"] and a["gb"] > 6) and not a["complex"]:
        return "buy"
    if a["want"] and "internet" in a["text"] and not (a["pack_id"] or a["gb"] or a["days"]) and not a["price_q"]:
        return "need_clarify"
    if (a["pack_id"] or a["gb"]) and a["days"] and a["budget"] and not a["price_q"]:
        return "buy"
    if a["greet"] and not a["service"]:
        return "greeting"
    if not a["service"] and not a["gb"]:
        return "offtopic"
    return "info"
