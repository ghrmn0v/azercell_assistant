# T16 · Platforma arxitekturası (audit, hadisələr, növbələr, keş, monitorinq)

## Qərar: Redis / Celery / PostgreSQL niyə yoxdur
Server tək Python prosesidir, xarici paket istifadə etmir, Windows noutbukda Cloudflare tuneli ilə işləyir və 19 dekabr
22:00-dan sonra dəyişdirilə bilməz. Yeni servislər (Redis, Celery işçisi, PostgreSQL) quraşdırmaq işləyən təhvili riskə
atardı. Spesifikasiyadakı **məsuliyyətlər** eyni qalaraq standart kitabxana + SQLite ilə həyata keçirilib
(`bot/platform.py`). Hər hissə ayrı sinifdir: istehsalda adapterlə Redis/Celery/Postgres-ə keçmək olar, çağıran kod dəyişmir.

| Spesifikasiya | Bu layihədə | İstehsalda əvəzi |
|---|---|---|
| PostgreSQL (davamlı tarixçə) | `assistant_state.sqlite3`, `ui_state.sqlite3` (söhbət, təklif, hadisələr), `platform.sqlite3` (audit, outbox, dead-letter) | PostgreSQL + Alembic |
| Redis sessiya / keş | Sessiya vəziyyəti SQLite-da (server yenidən başlasa da itmir); `platform.cache` TTL + versiya keşi | Redis |
| Celery prioritet növbələri | `platform.worker`: high / normal / low, retry + eksponensial gecikmə, 3 cəhddən sonra dead-letter | Celery + Redis broker |
| Event-driven + outbox | `platform.emit` → `outbox` cədvəli → idempotent istehlakçılar (`consumed` cədvəli), yenidən başlayanda `replay_pending` | eyni pattern, Celery işçiləri |
| Audit | `audit_log` (yalnız əlavə: UPDATE/DELETE trigger ilə qadağan), `redact()` sirləri silir | ayrıca audit DB / SIEM |
| Monitorinq | `GET /metrics`, `GET /health` (platform bölməsi), server logunda `[T]` vaxtları | Prometheus / OpenTelemetry |

## Kritik əməliyyatlar sinxron qalır
`GET /account` və `POST /activate` istifadəçi sorğusu içində, sinxron gedir. `PackageActivated` hadisəsi yalnız hesab
xidməti qəbzi qaytarandan **sonra** yaranır; növbəyə düşmüş iş heç vaxt "uğurlu alış" sayılmır. `/activate` təkrar
cəhd etmir və açıq saxlanan bağlantı hovuzundan istifadə etmir (təkrar ödəniş riski yoxdur). Təkrar `request_id`
əvvəlki cavabı qaytarır (`replies` cədvəli), hadisə `event_id` = qəbz nömrəsi olduğundan ikinci dəfə yazılmır.

## Hadisələr (version 1)
`QuoteCreated`, `QuoteCancelled`, `PackageActivated`, `ActivationFailed`, `SupportHandoffRequested`,
`SupportTicketCreated`, `ConversationAssigned`, `ConversationResolved`, `KnowledgeUpdated`.
`PackageActivated` istehlakçıları: audit, analitika (aktivləşmə sayı, gəlir qəpiklə), sessiya keşinin təmizlənməsi.
`KnowledgeUpdated` bilik bazası keşini etibarsız edir.

## CAG + RAG
* **CAG:** əsas bilik bazası (95 bölmə + 8 qayda) modelin sabit sistem təlimatındadır; Gemini eyni prefiksi öz keşi ilə təkrar istifadə edir.
* **RAG:** konkret sual üçün BM25 axtarışı (əlavə 58 bölmə daxil); nəticələr `kb` keşində saxlanır.
* **Dinamik məlumat** (balans, paketlər, xətt statusu) heç vaxt keşlənmir: hər növbədə hesab xidmətindən oxunur.
* **Pul hesabı** həmişə kodda, tam qəpiklə (`engine.split`); model məbləğ hesablamır.

## Tarif həyat dövrü
`engine.TARIFF_LIFECYCLE`: tarif mövcudluğu (`available_for_new_users`) abunəliyin aktivliyindən (`is_active`) ayrıdır.
Köhnə tariflər (OLD-01..07: SuperSən, Premium, İstəsən, Gənc Ol, Bölgə, Sadə 8 ...) yeni abunəçiyə təklif olunmur;
abunəçinin cari tarifi köhnədirsə, köməkçi onu izah edir ("istifadəyə davam edə bilərsiniz, keçsəniz geri qayıtmaq olmur").

## Model marşrutu
Bütün model adları `bot/llm.py::_backends()` daxilində. `LLM_ROUTE_<TASK>` (məs. `LLM_ROUTE_POLISH=gemini`) tapşırıq üzrə
mənbə sırasını dəyişir. Gecikmə (`llm.<mənbə>.<tapşırıq>`), xəta sayı və token istifadəsi `/metrics`-də görünür.

## Audit
Yazılır: söhbət növbəsi (gecikmə, mənbə kodları), təklif, imtina, aktivləşmə / rədd, operator növbəsi, təyinat, cavab,
daxili qeyd, həll. Yazılmır: account_token, API açarları, Authorization başlığı, kart nömrəsi, mesajın tam mətni.
Baxış: `GET /ui/audit?sid=<session_id>`.

## Testlər
```
python tests_platform.py     # 14 test: sirlər, audit, növbə prioriteti, retry/dead-letter, idempotent hadisələr,
                             # keş TTL/etibarsızlaşdırma, tarif həyat dövrü, razılıq, təkrarsız ödəniş, token modelə getmir
python check_public.py --url http://127.0.0.1:8080/chat   # 18 ictimai yoxlama
python tests_extra.py        # 28 əlavə ssenari
```

## Məhdudiyyətlər
* Tək proses: bir neçə server nüsxəsi üçün Redis (keş, kilid) və Postgres lazım olardı.
* Əməkdaş girişi (autentifikasiya) yoxdur: interfeys sınaq mühitidir; `/chat` bundan asılı deyil.
* Fon işçisi proses daxilindədir; server dayansa, outbox-dakı göndərilməmiş hadisələr növbəti başlanğıcda paylanır.

## Real infrastruktur (PostgreSQL + Redis + Celery)

| Komponent | Nə edir | Yoxdursa |
|---|---|---|
| PostgreSQL 17 (portativ, `tools\pgdata`) | audit_log (yalnız əlavə, DELETE/UPDATE trigger ilə bloklanır), outbox, consumed, dead_letter, conversation_messages, tariffs, transactions, analytics_rollup; versiyalı miqrasiya v1–v2 (`schema_migrations`), dağıdıcı dəyişiklik yoxdur | SQLite |
| Redis 5 (portativ, `tools\redis`) | CAG/RAG keşi (`hp:cache:<ns>:<ver>:<sha1>`, versiya ilə ləğv), paylaşılan metriklər, UI rate-limit, Celery brokeri | yaddaşda keş/limit |
| Celery 5.7 | növbələr high / normal / low; `hp.dispatch_event`, `hp.write_audit`, `hp.archive_message`, `hp.analytics_rollup` (beat, 300 s); autoretry + backoff, 3 cəhddən sonra dead_letter | lokal prioritet işçi |

Pul əməliyyatı (`/activate`) heç vaxt növbəyə qoyulmur: sinxron, bir dəfə, təkrar `request_id` ikinci ödəniş yaratmır. Növbə yalnız ondan sonrakı audit, arxiv, analitika üçündür.

Başlatma sırası (Windows): `13_SERVISLER_BASLAT.bat` → `4_SERVERI_YENILE.bat`. İşçiləri yeniləmək: `16_ISCILERI_YENILE.bat`. Vəziyyət: `GET /health` → `platform`.

Qeyd: Windows Redis 5.0 Celery-nin uzaqdan idarə kanalını dəstəkləmir, ona görə `worker_enable_remote_control=False`; işçinin işlədiyi növbə uzunluğu (backlog = 0) ilə yoxlanır.
