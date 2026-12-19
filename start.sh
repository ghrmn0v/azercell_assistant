#!/usr/bin/env sh
# Mac / Linux:  ./start.sh          (yerli)
#               ./start.sh --tunnel (internet ünvanı ilə)
cd "$(dirname "$0")"
PY=$(command -v python3 || command -v python)
[ -z "$PY" ] && { echo "Python 3 tapılmadı"; exit 1; }
exec "$PY" run.py "$@"
