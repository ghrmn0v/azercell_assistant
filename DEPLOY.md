# Deploy (T16 · AsisCell)

Server yalnız Python standart kitabxanası ilə işləyir. PostgreSQL/Redis/Celery istəyə bağlıdır: `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL` verilməsə SQLite və daxili növbə işləyir.

## Mühit dəyişənləri (açarları yalnız hostinq panelində yazın, git-ə qoymayın)
| Dəyişən | Məcburi | Qeyd |
|---|---|---|
| `HP_URL` | bəli | `https://related-chair-salvaging.ngrok-free.dev/` (qiymətləndirmə rejimi) |
| `GEMINI_API_KEY` | tövsiyə | təbii cavab, STT |
| `ELEVENLABS_API_KEY` | xeyr | səs |
| `OPENAI_API_KEY` | xeyr | ehtiyat model |
| `DATABASE_URL`, `REDIS_URL`, `CELERY_BROKER_URL` | xeyr | idarə olunan PostgreSQL / Redis |

## Railway (tövsiyə: yatmır)
1. railway.com → New Project → Deploy from GitHub repo → `ghrmn0v/azercell_assistant`.
2. Variables → yuxarıdakı dəyişənlər.
3. Settings → Networking → Generate Domain.
4. Yoxlama: `https://<domen>/health` → `"ok": true`; `/chat` POST.

## Render
`render.yaml` hazırdır (Blueprint). Pulsuz plan yatır və ilk sorğu 20 saniyəlik limitə sığmaya bilər.

## Docker (istənilən server)
```
docker build -t asiscell .
docker run -p 8080:8080 -e HP_URL=... -e GEMINI_API_KEY=... asiscell
```
