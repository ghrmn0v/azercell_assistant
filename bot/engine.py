"""Deterministik qərar mühərriki: paket seçimi, uyğunluq, ödəniş bölgüsü və şablonlar.

Pul ilə bağlı hər rəqəm burada hesablanır, modeldə yox.
"""

PACKS = {  # pack_id: (GB, gün, qiymət qəpik, ad)
    "NET-09": (2, 7, 400, "Həftəlik 2 GB"),
    "NET-01": (3, 28, 900, "3 GB"),
    "NET-02": (6, 28, 1200, "6 GB"),
}


def azn(q: int) -> str:
    q = int(q)
    sign = "-" if q < 0 else ""
    q = abs(q)
    return f"{sign}{q // 100},{q % 100:02d} AZN"


def split(acct: dict, price: int):
    m = min(acct["mobile_q"], price)
    return m, price - m


def blocked(acct: dict) -> bool:
    return acct.get("line_status") != "active" or bool(acct.get("outgoing_blocked"))


def last_pack(acct):
    packs = acct.get("packs") or []
    return packs[-1] if packs else None


def choose_pack(gb=None, days=None, pack_id=None):
    """Abunəçinin şərtinə uyğun ən ucuz simulyator paketi. (pack_id, səbəb)"""
    if pack_id in PACKS:
        return pack_id, None
    cands = []
    for pid, (vol, d, price, _) in PACKS.items():
        if gb is not None and vol < gb:
            continue
        if days is not None and d != days:
            continue
        cands.append((price, pid))
    if not cands:
        return None, "no_match"
    return min(cands)[1], None


def eligibility(acct, pid):
    """None -> alış mümkündür; əks halda (kod, cavab, mənbələr)."""
    vol, days, price, name = PACKS[pid]
    if blocked(acct):
        return ("blocked",
                "Xəttiniz birtərəfli bağlıdır. Belə xətdə balansda pul olsa belə internet paketi, tarif və digər "
                "ödənişli xidmətləri aktivləşdirmək olmur. Aktiv statusu bərpa etmək üçün xəttə ən azı 1 AZN "
                "yükləyin, sonra statusu Azercell tətbiqində “SIM ayarları” bölməsindən yoxlayın. Problem qalsa, "
                "24/7 işləyən onlayn dəstəyə yazın və ya *1111 nömrəsinə zəng edin.",
                ["LINE-03", "LINE-04", "HP-04", "SUP-01"])
    lp = last_pack(acct)
    if lp and lp.get("pack_id") in PACKS:
        cur_vol = PACKS[lp["pack_id"]][0]
        used = lp.get("used_pct", 0)
        if cur_vol > vol and used < 95:
            return ("usage_below_95",
                    f"Hazırkı {PACKS[lp['pack_id']][3]} paketinizdən daha kiçik {name} paketinə keçmək üçün cari "
                    f"paketin ən azı 95%-i istifadə olunmalıdır. Hazırda {used}% istifadə edilib, ona görə bu alış "
                    f"indi mümkün deyil. Daha böyük paketə bu hədd tətbiq edilmir.",
                    ["NET-24", "HP-04"])
    total = acct["mobile_q"] + acct["wallet_q"]
    if total < price:
        return ("insufficient",
                f"{name} paketi {days} gün üçün {azn(price)}-dir, amma hesabınızda cəmi {azn(total)} var "
                f"(mobil {azn(acct['mobile_q'])} + pulqabı {azn(acct['wallet_q'])}). {azn(price - total)} çatmır, "
                f"ona görə heç bir ödəniş etmədim, hesabınız olduğu kimi qalır.",
                [pid, "HP-05"])
    return None


def quote_text(acct, pid, wallet_ok=None):
    vol, days, price, name = PACKS[pid]
    m, w = split(acct, price)
    head = (f"{name} paketi {days} gün üçün {azn(price)}-dir və hər {days} gündən bir avtomatik yenilənir. "
            f"Əsas tarifinizə toxunulmur, paket ona əlavə olunur.")
    src = [pid, "GEN-01", "HP-06"]
    if m == 0:
        body = (f"\nMobil balansınız boşdur, ona görə {azn(w)} HackProp Wallet pulqabından tutulacaq. "
                f"Pulqabından yalnız bu alış üçün istifadə olunur.\nRazısınızsa, aktiv edim?")
        src.append("HP-05")
    elif w == 0:
        body = f"\nÖdənişin hamısı ({azn(price)}) mobil balansdan olacaq, pulqabına toxunmuram.\nRazısınızsa, aktiv edim?"
    else:
        body = (f"\nMobil balansdan {azn(m)} tutulacaq, çatmayan {azn(w)} isə HackProp Wallet pulqabından. "
                f"Pulqabından yalnız bu alış üçün istifadə olunur.\nBu bölgü ilə aktiv edim?")
        src.append("HP-05")
    return head + body, src, m, w


def success_text(pid, receipt, acct):
    vol, days, price, name = PACKS[pid]
    return (f"Hazırdır, {name} paketi aktivləşdirildi! Mobil balansdan {azn(receipt['paid_mobile_q'])}, pulqabından "
            f"{azn(receipt['paid_wallet_q'])} tutuldu. İndi mobil balansınızda {azn(acct['mobile_q'])}, pulqabında "
            f"{azn(acct['wallet_q'])} qalıb. Tarifiniz eyni qalır, paket hər {days} gündən bir avtomatik yenilənəcək. "
            f"Təsdiq SMS-i gələndən sonra internetdən istifadə edə bilərsiniz.",
            [pid, "HP-07", "NET-27"])


def account_summary(acct, kb_titles):
    """Modelə ötürülən hesab xülasəsi (token yoxdur)."""
    lp = acct.get("packs") or []
    packs = ", ".join(f"{p['pack_id']} ({PACKS.get(p['pack_id'], (0, 0, 0, p['pack_id']))[3]}, istifadə {p.get('used_pct', 0)}%, "
                      f"avtomatik yenilənmə {'var' if p.get('auto_renew') else 'yoxdur'})" for p in lp) or "yoxdur"
    t = acct.get("tariff", "")
    return (f"Tarif: {t} ({kb_titles.get(t, 'naməlum')}); xətt: "
            f"{'birtərəfli bağlı' if blocked(acct) else 'aktiv'}; rominq: {'aktiv' if acct.get('roaming_active') else 'bağlı'}; "
            f"mobil balans: {azn(acct['mobile_q'])}; pulqabı: {azn(acct['wallet_q'])}; əlavə paketlər: {packs}.")


def recurring_text(acct):
    """'Pulum hara gedir?' funksiyasının hesabdan oxunan hissəsi."""
    packs = acct.get("packs") or []
    lines, src = [], []
    renewing = [p for p in packs if p.get("auto_renew")]
    if renewing:
        for p in renewing:
            spec = PACKS.get(p["pack_id"])
            if spec:
                lines.append(f"• {spec[3]} əlavə paketi hər {spec[1]} gündən bir {azn(spec[2])} tutur "
                             f"(indiyədək {p.get('used_pct', 0)}% istifadə olunub).")
                src.append(p["pack_id"])
        others = [p for p in packs if not p.get("auto_renew")]
        if others:
            lines.append("• " + ", ".join(PACKS.get(p["pack_id"], (0, 0, 0, p["pack_id"]))[3] for p in others) +
                         " paketi müddəti bitəndə yenilənməyəcək: birdən çox paket olanda yalnız sonuncu alınan yenilənir.")
            src.append("NET-25")
        stop = ("Yenilənməni dayandırsanız, qalan trafik müddət bitənədək qalır. Həftəlik paket üçün *100*00# və ya "
                "2525-ə “2000-”, 28 günlük paket üçün *100*00# və ya 2525-ə “AY-”. Dərhal ləğv isə qalığı da silir.")
        src += ["NET-07", "NET-10", "GEN-02"]
    else:
        lines.append("• Hesabınızda avtomatik yenilənən əlavə internet paketi yoxdur.")
        stop = ""
    t = acct.get("tariff")
    lines.append(f"• Əsas tarifiniz ({t}) də öz müddətinə uyğun yenilənir; onu dayandırmaq üçün başqa tarifə keçmək lazımdır.")
    src.append("GEN-02")
    tail = ("Bunlardan başqa tutulma görürsünüzsə, gələn SMS-dəki xidmətin adını və ya qısa nömrəni yazın, "
            "üçüncü tərəf abunəliyini müəyyənləşdirib ləğv qaydasını deyim.")
    text = "Hesabınızda təkrarlanan tutulmalar:\n" + "\n".join(lines)
    if stop:
        text += "\n" + stop
    text += "\n" + tail
    return text, list(dict.fromkeys(src))


# Bilik bazasından kataloq (tövsiyə hesablaması üçün): id, ad, GB, gün, qəpik, kod
CATALOG_PACKS = [("NET-09", "Həftəlik 2 GB", 2, 7, 400, "*100*2000#"), ("NET-01", "3 GB", 3, 28, 900, "*100*3#"),
                 ("NET-02", "6 GB", 6, 28, 1200, "*100*6#"), ("NET-03", "12 GB", 12, 28, 1900, "*100*12#"),
                 ("NET-04", "30 GB", 30, 28, 2900, "*100*30#"), ("NET-05", "56 GB", 56, 28, 3900, "*100*56#")]
CATALOG_TARIFFS = [("DM-02", "DigiMax Həftəlik", 1, 7, 400, "*750*4*201#"), ("DM-03", "DigiMax 3 GB", 3, 14, 800, "*750*4*203#"),
                   ("DM-04", "DigiMax 5 GB", 5, 28, 1200, "*750*4*205#"), ("DM-05", "DigiMax 10 GB", 10, 28, 1800, "*750*4*210#"),
                   ("DM-06", "DigiMax 25 GB", 25, 28, 3000, "*750*4*225#"), ("PP-01", "Premium+ 60 GB", 60, 28, 6000, "*750*4*160#"),
                   ("PP-02", "Premium+ 100 GB", 100, 28, 9000, "*750*4*1100#")]


# Tarif həyat dövrü: köhnə tariflər bilik bazasında qalır (OLD-01..07), yeni abunəçiyə təklif olunmur, mövcud
# abunəçi istifadəni davam etdirir. Tarif mövcudluğu (available_for_new_users) abunəliyin aktivliyindən ayrıdır.
TARIFF_LIFECYCLE = {t[0]: {"available_for_new_users": True, "is_active": True} for t in CATALOG_TARIFFS}
LEGACY_TARIFFS = {  # açar söz (normallaşdırılmış) -> bilik bazası bölməsi
    "supersen": "OLD-01", "premium": "OLD-04", "istesen": "OLD-05", "sade": "OLD-05", "gencol": "OLD-06",
    "gencsim": "OLD-06", "azercellim": "OLD-01", "bolge": "OLD-07"}
for _code in set(LEGACY_TARIFFS.values()):
    TARIFF_LIFECYCLE[_code] = {"available_for_new_users": False, "is_active": True}


def legacy_info(tariff):
    """Abunəçinin cari tarifi köhnədirsə: (izah, mənbə). Yeni qoşulma bağlıdır, amma mövcud abunəlik davam edir."""
    if not tariff or tariff in dict((t[0], t) for t in CATALOG_TARIFFS) or str(tariff).startswith("PP-"):
        return None
    norm = str(tariff).casefold().translate(str.maketrans("əğıöşüçi̇", "egiosuci ")).replace(" ", "").replace("-", "").replace("_", "")
    src = next((v for k, v in LEGACY_TARIFFS.items() if k in norm), None)
    if not src:
        return None
    return (f"Cari tarifiniz ({tariff}) yeni qoşulmaya bağlı köhnə tarifdir: siz ondan istifadəyə davam edə bilərsiniz, "
            f"amma başqa tarifə keçsəniz, geri qayıtmaq mümkün olmayacaq.", src)


def _per28(gb, days, q):
    k = 28 // days
    return gb * k, q * k


def _per(gb, pdays, q, period):
    """period gün üçün neçə dəfə almaq lazımdır (həftəlik paket 14 günə 2 dəfə)."""
    k = max(1, -(-period // pdays))
    return gb * k, q * k, k


def recommend(need_gb, acct, days=28):
    """Verilən müddət (gün) üçün ən sərfəli yollar (deterministik). (mətn, mənbələr, alına bilən paket və ya None)"""
    import itertools
    days = int(days or 28)
    days = 28 if days <= 0 or days > 60 else days
    cur = next((t for t in CATALOG_TARIFFS if t[0] == acct.get("tariff")), None)
    cur_gb = cur[2] * max(1, -(-days // cur[3])) if cur else 0  # tarifin həcmi bu müddətdə (qalıq dövrdən asılıdır)
    rest = max(0, round(need_gb - cur_gb, 1))
    lines, src, buy = [], [], None
    per = f"{days} gün" if days != 28 else "28 gün"
    leg = legacy_info(acct.get("tariff"))
    if leg:
        lines.append(leg[0])
        src.append(leg[1])
    head = f"{per} üçün təxminən {need_gb:g} GB lazımdır."
    if cur:
        head += (f" {cur[1]} tarifinizdə {cur_gb:g} GB var" + (" (dövr başlanğıcına görə qalıq az ola bilər)" if days < 28 else "")
                 + (f", deməli əlavə {rest:g} GB lazımdır." if rest else ", bu kifayət edir."))
        src.append(cur[0])
    if rest > 0:
        items = []
        for p in CATALOG_PACKS:
            g, q, k = _per(p[2], p[3], p[4], days)
            items.append((p[0], p[1], g, q, p[5], p[3], k))
        best = None
        for n in (1, 2, 3):
            for combo in itertools.combinations_with_replacement(items, n):
                gb, q = sum(c[2] for c in combo), sum(c[3] for c in combo)
                if gb >= rest and (best is None or (q, -gb) < (best[1], -best[0])):
                    best = (gb, q, combo)
        if best:
            gb, q, combo = best
            names = " + ".join((f"{c[1]} ({c[6]} həftə)" if c[6] > 1 and c[5] == 7 else f"{c[1]} ({c[6]} dəfə)" if c[6] > 1 else c[1]) for c in combo)
            codes = ", ".join(sorted({c[4] for c in combo}))
            lines.append(f"Ən sərfəli yol: tarifi saxlayıb {names} əlavə paketi götürmək. Cəmi {azn(q)}, {gb:g} GB əlavə internet "
                         f"(qoşulma: {codes}).")
            if any(c[5] > days for c in combo):
                lines.append("Qeyd: 28 günlük paket avtomatik yenilənir; lazım olmayanda müddət bitməzdən əvvəl söndürə bilərsiniz.")
            src += sorted({c[0] for c in combo}) + ["GEN-01"]
            if any(c[6] > 1 for c in combo):
                lines.append("Paketi bir dəfə qoşmaq kifayətdir: hər dövr avtomatik yenilənir. Səfər bitəndə söndürün ki, artıq ödəniş olmasın.")
            if len(combo) == 1 and combo[0][0] in PACKS:
                buy = combo[0][0]
            alt = min((i for i in items if i[2] >= rest and i[2] > gb and i[3] <= q + 300), key=lambda i: i[3], default=None)
            if alt:
                lines.append(f"Diqqət: cəmi {azn(alt[3] - q)} artıq ödəyib tək {alt[1]} paketi ilə {alt[2]:g} GB ala bilərsiniz ({azn(alt[3])}, {alt[4]}).")
                src.append(alt[0])
    if rest <= 0 and cur:
        lines.append("Yəni əlavə paket almağa ehtiyac yoxdur. Ehtiyat istəsəniz, ən ucuz yol Həftəlik 2 GB paketidir "
                     f"(7 gün, {azn(400)}, *100*2000#).")
        src += ["NET-09", "GEN-01"]
    tariffs = sorted((_per(t[2], t[3], t[4], days)[1], t) for t in CATALOG_TARIFFS
                     if t[0] != (cur[0] if cur else None) and _per(t[2], t[3], t[4], days)[0] >= need_gb) if days >= 21 else []
    if tariffs and (rest > 0 or not cur):
        q, t = tariffs[0]
        lines.append(f"Alternativ: {t[1]} tarifinə keçmək, {per} üçün {azn(q)}"
                     + f". Tarif keçidini bu çatda edə bilmirəm, kod: {t[5]}; keçiddə köhnə bonuslar silinir.")
        src += [t[0], "TAR-02"]
    if not buy and rest > 0:
        # ən sərfəli yol çatda alınmır: çatda alına bilən 3 paketdən ən uyğununu da təklif edək
        chat = [(pid, PACKS[pid]) for pid in ("NET-09", "NET-01", "NET-02")]
        cover = [(pid, p) for pid, p in chat if _per(p[0], p[1], p[2], days)[0] >= rest]
        pick = min(cover, key=lambda x: _per(x[1][0], x[1][1], x[1][2], days)[1]) if cover else \
            max(chat, key=lambda x: _per(x[1][0], x[1][1], x[1][2], days)[0])
        g, q, k = _per(pick[1][0], pick[1][1], pick[1][2], days)
        how = f"{k} həftə" if pick[1][1] == 7 and k > 1 else f"{pick[1][1]} gün"
        lines.append(f"Çatda elə indi aktivləşdirə biləcəyim variant: {pick[1][3]} paketi ({how}, {g:g} GB, {azn(q)})"
                     + ("." if g >= rest else f"; bu, ehtiyacın hamısını ödəmir, qalanı üçün yuxarıdakı kodu yığa bilərsiniz."))
        src.append(pick[0])
        buy = pick[0]
    if buy:
        lines.append(f"{PACKS[buy][3]} paketini elə buradan aktivləşdirə bilərəm. Təklif hazırlayım?")
    return head + "\n" + "\n".join(lines), list(dict.fromkeys(src)), buy
