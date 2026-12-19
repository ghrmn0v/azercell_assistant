# T16 · HackProp abunəçi köməkçisi

Fakturasız xətt abunəçiləri üçün Azərbaycan dilində çat köməkçisi: paket seçimi və alışı, ödənişin mobil balans / HackProp Wallet arasında bölünməsi, balans, xətt, rominq və dəstək sualları.

## İşə salma

Ən asan yol: `BASLAT.bat` (Windows), `./start.sh` (Mac/Linux) və ya `python run.py [--tunnel|--check]`.
`run.py` bunları özü edir:
- `.env` yoxdursa, yaradır;
- köhnə serverlər 8080/8765 portlarını tutubsa, onları bağlayır;
- hesab xidmətini və köməkçini başladır, `/health` cavab verənə qədər gözləyir;
- `--tunnel` ilə HTTPS ünvanı açır və onu `submission/T16.txt` faylına yazır;
- bir proses düşsə, xəbər verir.

Əl ilə də işə salmaq olar: `python service.py` və `python app.py --port 8080`.

## Platforma arxitekturası

Audit jurnalı, hadisələr və outbox, prioritet növbələri, keş, monitorinq (`/metrics`) və testlər üçün: [ARXITEKTURA.md](ARXITEKTURA.md). Testlər: `python tests_platform.py`.

## Konfiqurasiya (.env)

| Dəyişən | Mənası |
|---|---|
| `HP_URL` | `/chat`-in istifadə etdiyi hesab xidməti (təşkilatçının ünvanı) |
| `UI_SERVICE_URL` | Çat interfeysi üçün məşq xidməti (standart `http://127.0.0.1:8765`) |
| `GEMINI_API_KEY`, `GEMINI_MODEL` | Əsas model: `gemini-3.5-flash-lite`, `reasoning_effort=none`, temperature 0 |
| `OPENAI_API_KEY`, `OPENAI_BASE_URL`, `LLM_MODEL`, `LLM_FALLBACK` | Ehtiyat: OpenAI-uyğun vasitəçi (Responses API), model `gpt-6.1-sol` |
| `LLM_TIMEOUT` | Model üçün vaxt həddi (standart 15 san); keçsə qaydalarla cavab |
| `REWRITE` | `0` — bilik bazası cavablarını modellə təbii dilə çevirməni söndürür |

Model mənbələri sıra ilə sınanır; hamısı düşsə, köməkçi qaydalar və bilik bazası axtarışı ilə cavab verir.

## Arxitektura

```
POST /chat
 ├─ İdempotentlik: (session_id, request_id) → SQLite-dakı hazır cavab (təkrar sorğu ikinci ödəniş yaratmır)
 ├─ Sessiya kilidi + yaddaş (slotlar, gözləyən təklif, son dialoq) SQLite-da
 ├─ GET /account (token yalnız HTTP başlığında; modelə, jurnala, cavaba getmir)
 ├─ Qaydalar (bot/nlu.py): sadə və birmənalı hallar — alış, təsdiq, imtina, qiymət, balans, bağlı xətt, təhlükəsizlik
 ├─ Model (bot/llm.py): mürəkkəb suallar — tövsiyə, hesablama, kontekst; ehtiyacı (need_gb_28) çıxarır
 ├─ Qərar mühərriki (bot/engine.py): paket uyğunluğu, 95% qaydası, ödəniş bölgüsü, tövsiyə hesablaması
 └─ source_ids yalnız bilik bazasında olan kodlar
```

- **Pul və razılıq yalnız kodda.** Model "təsdiq" desə də, mesajda inkar varsa alış yoxdur. Təklif `{quote_request_id, pack, version, mobile_q, wallet_q}` kimi saxlanır; imtina, yeni şərt və ya hesab dəyişikliyi onu silir.
- **Xətadan bərpa:** `activation_rejected` → pul tutulmadı + yeni təklif; `503`/bağlantı kəsilməsi → `GET /account`, `last_receipt.quote_request_id` yoxlanılır, yeni ödəniş edilmir; `409` → köhnə təklif silinir.
- **Model rəqəm uydura bilməz:** model təbii dildə yenidən yazanda yeni rəqəm görünərsə, dəqiq qaralama göndərilir. Tövsiyələrdəki qiymətləri kod hesablayır.
- **Böhran mesajları** (özünəzərər, zorakılıq) üçün modelsiz sabit cavab və 112.

## İnterfeys: iki mühitli platforma (`GET /`)

**Müştəri portalı:** Ana səhifə (balans, tarif, aktiv paketlər, ağıllı müşahidələr) · Paketlərim · Paketləri araşdır (kataloq, filtr, sıralama, tövsiyə, ən çox 3 paketin müqayisəsi, ətraflı) · İstifadə statistikası (cari istehlak, 8 həftəlik pul axını) · Əməliyyatlar (qəbzlər, ödəniş bölgüsü) · AI köməkçi (zəngin cavablar, təsdiq kartı, STT, səsli rejim) · Dəstək (müraciət → əməkdaş paneli) · Ayarlar.

**Əməkdaş paneli:** Gələnlər / təyin olunan / gözləyən / həll olunmuş · söhbət xətti (müştəri, AI, əməkdaş, sistem hadisələri, daxili qeydlər) · müştəri konteksti · AI Copilot (xülasə, cavab təklifi — avtomatik göndərilmir, növbəti addım, bilik bazası) · Müştərilər · Bilik bazası · Analitika · Ayarlar.

Real: hesab, paketlər, alışlar, qəbzlər, portal söhbətləri, bilik bazası. Demo (işarələnib): müştəri adları/nömrələri, 3 nümunə söhbət, analitika trendi. İstifadə tarixçəsi sınaq hesabında olmadığı üçün göstərilmir. UI API-ləri: `ui_api.py`, fayllar: `web/`.

## Əlavə funksiyalar (interfeys)

1. **Pul axını proqnozu** — növbəti 8 həftədə avtomatik yenilənmələr və balansın nə vaxt çatmayacağı (TAR-05, NET-26).
2. **Tarif, yoxsa paket?** — 28 günlük ehtiyaca görə “tarif + əlavə paket” ilə tarif keçidinin müqayisəsi.
3. **Razılıq izi** — təklif → razılıq → `/activate` → qəbz / bərpa addımları vaxt ilə.
4. **Operatora xülasə** — HP-08-ə uyğun, köçürülə bilən qısa müraciət.
5. Alışdan sonra **çek**, USSD kodlarının seçilməsi, mənbə kodlarının mətni, səsli giriş.

## Fayllar

| Fayl | Nə edir |
|---|---|
| `app.py` | HTTP server: `/chat`, `/health`, interfeys (`/`, `/ui/send`, `/ui/summary`) |
| `bot/assistant.py` | Dialoq, yaddaş, alış, bərpa, şablonlar, hadisə jurnalı |
| `bot/engine.py` | Paket kataloqu, uyğunluq, ödəniş bölgüsü, tövsiyə hesablaması |
| `bot/nlu.py` | Qaydalarla niyyət təhlili (ehtiyat yol və təhlükəsizlik yoxlaması) |
| `bot/llm.py` | Model mənbələri (Gemini, OpenAI-uyğun, Anthropic), sistem promptu |
| `bot/envload.py` | `.env` oxuyucu |
| `web/index.html` | Çat interfeysi |
| `tests_extra.py` | Açıq nümunələrdən kənar 20 ssenari |

## İstifadə olunan hazır işlər

Təşkilatçıların başlanğıc paketi (`service.py`, `hp_client.py`, `check_public.py`, bilik bazası). Şriftlər: Google Fonts (Unbounded, IBM Plex). Kodun hazırlanmasında süni intellekt köməkçisindən istifadə olunub.
