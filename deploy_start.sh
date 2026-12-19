#!/usr/bin/env sh
# Bulud (Railway / Render / Docker) başlatma: UI sınaq xidməti daxildə 8765-də, əsas server $PORT-da.
# /chat təşkilatçıların HP_URL xidmətindən istifadə edir; UI demo hesabları daxili sınaq xidmətindən.
set -e
cd "$(dirname "$0")"
python service.py --port 8765 > /tmp/service.log 2>&1 &
sleep 1
export UI_SERVICE_URL="${UI_SERVICE_URL:-http://127.0.0.1:8765}"
exec python app.py --host 0.0.0.0 --port "${PORT:-8080}"
