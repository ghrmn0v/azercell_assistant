"""HackProp server: POST /chat (yoxlama üçün) + çat interfeysi (GET /, POST /ui/send).

İşə salma:  HP_URL=http://127.0.0.1:8765 ANTHROPIC_API_KEY=... python app.py --port 8080
"""
import argparse
import json
import os
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from bot import envload  # noqa: F401  .env -> HP_URL, açar
from hp_client import BASE, request
from bot.assistant import Assistant
from bot import llm, voice, platform, events
import base64
import ui_api

WEB = Path(__file__).resolve().parent / "web" / "index.html"
FIELDS = ("session_id", "request_id", "message", "account_token")


def make_handler(bot, ui_enabled, ui_bot=None):
    ui_bot = ui_bot or bot  # çat interfeysi lokal məşq xidmətinə, /chat isə HP_URL-ə qoşulur
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *_):
            pass

        def send_json(self, code, obj):
            body = json.dumps(obj, ensure_ascii=False, allow_nan=False).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.send_header("Cache-Control", "no-store")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            try:
                self.wfile.write(body)
            except (ConnectionError, TimeoutError):
                pass

        def read_json(self):
            size = int(self.headers.get("Content-Length", -1))
            limit = 3_000_000 if self.path == "/ui/stt" else 65536  # səs faylı (~45 san) üçün daha böyük hədd
            if not 0 < size <= limit:
                raise ValueError("size")
            return json.loads(self.rfile.read(size).decode("utf-8"))

        def do_OPTIONS(self):
            self.send_response(204)
            self.send_header("Access-Control-Allow-Origin", "*")
            self.send_header("Access-Control-Allow-Headers", "Content-Type")
            self.send_header("Access-Control-Allow-Methods", "POST, GET, OPTIONS")
            self.send_header("Content-Length", "0")
            self.end_headers()

        def do_GET(self):
            if self.path.split("?")[0].rstrip("/") == "/chat":  # brauzerdə açılanda 404 əvəzinə izah; cavab yalnız POST ilə
                return self.send_json(200, {"ok": True, "endpoint": "POST /chat",
                                            "body": {"session_id": "...", "request_id": "...", "message": "...", "account_token": "..."},
                                            "returns": {"reply": "...", "source_ids": []}})
            if self.path in ("/health", "/healthz"):
                return self.send_json(200, {"ok": True, "llm": llm.enabled(), "sources": llm.describe(), "last_used": llm.PROVIDER,
                                            "last_errors": llm.LAST_ERROR, "voice": voice.describe(), "platform": platform.health()})
            if self.path == "/metrics":  # monitorinq: gecikmə, xəta, keş, növbə, model; sir yoxdur
                return self.send_json(200, {**platform.metrics.snapshot(), "queue": platform.worker.qsize(),
                                            "platform": platform.health()})
            if ui_enabled and self.path == "/ui/analytics":
                return self.send_json(200, platform.analytics_rollup())
            if ui_enabled and self.path.startswith("/ui/audit"):  # əməkdaş üçün izlənəbilənlik (sirlər gizlədilib)
                from urllib.parse import parse_qs, urlsplit
                cid = (parse_qs(urlsplit(self.path).query).get("sid") or [None])[0]
                return self.send_json(200, platform.audit_query(cid, 100))
            path = self.path.split("?")[0]
            if ui_enabled and (path in ("/", "/index.html") or path.startswith(("/js/", "/css/"))):
                rel = "index.html" if path in ("/", "/index.html") else path.lstrip("/")
                f = (WEB.parent / rel).resolve()
                if WEB.parent.resolve() not in f.parents or not f.is_file():
                    return self.send_json(404, {"error": "not_found"})
                body = f.read_bytes()
                ctype = {".html": "text/html", ".js": "text/javascript", ".css": "text/css"}.get(f.suffix, "application/octet-stream")
                self.send_response(200)
                self.send_header("Content-Type", ctype + "; charset=utf-8")
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-cache")
                self.end_headers()
                return self.wfile.write(body)
            if ui_enabled and path == "/ui/kb":
                return self.send_json(200, ui_api.kb_list(ui_bot, self.path))
            if ui_enabled and path == "/ui/sessions":
                return self.send_json(200, ui_api.sessions(ui_bot))
            if ui_enabled and path == "/ui/session":
                from urllib.parse import parse_qs, urlsplit
                sid = (parse_qs(urlsplit(self.path).query).get("sid") or [""])[0]
                return self.send_json(200, ui_api.session_info(ui_bot, sid))
            if ui_enabled and path == "/ui/queue":
                from urllib.parse import parse_qs, urlsplit
                sid = (parse_qs(urlsplit(self.path).query).get("sid") or [""])[0]
                return self.send_json(200, ui_api.queue_status(ui_bot, sid))
            self.send_json(404, {"error": "not_found"})

        def do_POST(self):
            try:
                msg = self.read_json()
            except (ValueError, TypeError, RecursionError):
                return self.send_json(400, {"error": "bad_json"})
            if self.path == "/chat":
                if not isinstance(msg, dict) or not all(isinstance(msg.get(k), str) and msg[k].strip() for k in FIELDS):
                    return self.send_json(400, {"error": "bad_body"})
                t0 = time.monotonic()
                out = bot.answer({k: msg[k] for k in FIELDS})
                platform.metrics.observe("api./chat", (time.monotonic() - t0) * 1000)
                platform.metrics.inc("api./chat")
                return self.send_json(200, out)
            if ui_enabled and self.path in ("/ui/send", "/ui/stt", "/ui/tts"):
                ip = self.headers.get("CF-Connecting-IP") or self.headers.get("X-Forwarded-For", "").split(",")[0] or self.client_address[0]
                lim = 40 if self.path == "/ui/send" else 20
                if platform.rate_limited(f"{self.path}:{ip}", limit=lim, window=60):  # yalnız interfeys; /chat-ə tətbiq olunmur
                    return self.send_json(429, {"error": "rate_limited", "retry_after_s": 60})
            if self.path == "/ui/send" and ui_enabled:
                return self.ui_send(msg)
            if self.path == "/ui/stt" and ui_enabled:
                b64, mime = str(msg.get("audio", "")), str(msg.get("mime", "audio/wav"))
                text, err, via = None, None, None
                if voice.enabled():
                    try:
                        text, err = voice.stt(base64.b64decode(b64), mime)
                        via = "elevenlabs"
                    except (ValueError, TypeError):
                        text, err = None, "bad_audio"
                if text is None:  # ElevenLabs yoxdur və ya alınmadı -> Gemini
                    text, err = llm.transcribe(b64, mime)
                    via = "gemini"
                return self.send_json(200 if text is not None else 503, {"text": text or "", "error": err, "via": via})
            if self.path == "/ui/tts" and ui_enabled:
                audio, err = voice.tts(str(msg.get("text", ""))[:2000])
                if audio is None:
                    return self.send_json(503, {"error": err})
                return self.send_json(200, {"audio": base64.b64encode(audio).decode("ascii"), "mime": "audio/mpeg"})
            if self.path == "/ui/session" and ui_enabled:
                return self.send_json(*ui_api.new_session(ui_bot, msg))
            if self.path == "/ui/copilot" and ui_enabled:
                return self.send_json(*ui_api.copilot(ui_bot, msg))
            if self.path == "/ui/customer" and ui_enabled:
                return self.send_json(*ui_api.customer_message(ui_bot, msg))
            if self.path == "/ui/handoff" and ui_enabled:
                return self.send_json(*ui_api.handoff(ui_bot, msg))
            if self.path == "/ui/queue/next" and ui_enabled:
                return self.send_json(*ui_api.queue_next(ui_bot, msg))
            if self.path == "/ui/ticket" and ui_enabled:
                return self.send_json(*ui_api.ticket(ui_bot, msg))
            if self.path == "/ui/agent" and ui_enabled:
                return self.send_json(*ui_api.update_session(ui_bot, msg))
            if self.path == "/ui/summary" and ui_enabled:
                return self.ui_summary(msg)
            self.send_json(404, {"error": "not_found"})

        def ui_send(self, msg):
            """Məşq rejimi: hesab xidmətindən yeni giriş kodu alıb eyni köməkçini işlədir. Token brauzerə getmir."""
            text = str(msg.get("message", "")).strip()[:1000]
            if not text:
                return self.send_json(400, {"error": "empty"})
            data = {"message": text}
            if msg.get("session_id"):
                data["session_id"] = msg["session_id"]
            else:
                data["fixture"] = msg.get("fixture") or "split"
            code, turn = request(ui_bot.base + "/practice/turn", data)
            if code != 200:
                return self.send_json(502, {"error": "practice_service", "detail": turn})
            t0 = time.monotonic()
            out = ui_bot.answer(turn)
            ms = int((time.monotonic() - t0) * 1000)
            _, rep = request(ui_bot.base + "/practice/report", {"session_id": turn["session_id"]})
            sources = [{"id": s, "title": ui_bot.kb.rows[s]["title"], "text": ui_bot.kb.rows[s]["text"]} for s in out["source_ids"]]
            st = ui_bot.store.load(turn["session_id"])
            self.send_json(200, {"session_id": turn["session_id"], "reply": out["reply"], "sources": sources,
                                 "ms": ms, "state": (rep or {}).get("state"), "purchases": (rep or {}).get("purchases"),
                                 "pending": st.get("pending"), "events": st.get("events", []),
                                 "via": "model" if ms > 700 else "qaydalar"})

        def ui_summary(self, msg):
            """Operatora göndərmək üçün qısa xülasə (HP-08): heç nə uydurulmur, yalnız söhbət və hesab."""
            sid = str(msg.get("session_id") or "")
            if not sid:
                return self.send_json(400, {"error": "no_session"})
            st = ui_bot.store.load(sid)
            _, rep = request(ui_bot.base + "/practice/report", {"session_id": sid})
            a = (rep or {}).get("state") or {}
            from bot.engine import azn, PACKS
            hist = st.get("history", [])
            asks = [t for r, t in hist if r == "user"][-3:]
            lines = ["Müraciət xülasəsi (HackProp köməkçisi)"]
            if a:
                packs = ", ".join(f"{PACKS.get(p['pack_id'], (0, 0, 0, p['pack_id']))[3]} ({p.get('used_pct', 0)}%)"
                                  for p in a.get("packs", [])) or "yoxdur"
                lines.append(f"• Hesab: tarif {a.get('tariff')}, xətt {'aktiv' if a.get('line_status') == 'active' else 'birtərəfli bağlı'}, "
                             f"rominq {'aktiv' if a.get('roaming_active') else 'bağlı'}, mobil {azn(a.get('mobile_q', 0))}, "
                             f"pulqabı {azn(a.get('wallet_q', 0))}, əlavə paketlər: {packs}")
            if asks:
                lines.append("• Abunəçinin son müraciətləri: " + " | ".join(f"“{x[:120]}”" for x in asks))
            evs = [e for e in st.get("events", []) if e["kind"] in ("paid", "rejected", "recovered", "cancel")]
            if evs:
                lines.append("• Əməliyyatlar: " + "; ".join(f"{e['t']} {e['text']}" for e in evs[-4:]))
            p = st.get("pending")
            if p:
                lines.append(f"• Gözləyən təklif: {PACKS[p['pack_id']][3]} (təsdiqlənməyib, pul tutulmayıb)")
            lines.append("• Qeyd: sorğu nömrəsi yaradılmayıb; abunəçi onlayn dəstəkdə “Operator” yazaraq və ya *1111 ilə müraciət edə bilər.")
            self.send_json(200, {"summary": "\n".join(lines)})
    return H


def main():
    p = argparse.ArgumentParser()
    p.add_argument("--port", type=int, default=int(os.getenv("PORT", "8080")))
    p.add_argument("--host", default=os.getenv("HOST", "127.0.0.1"))
    p.add_argument("--service", default=BASE)
    p.add_argument("--no-ui", action="store_true")
    p.add_argument("--check-llm", action="store_true", help="Model açarını bir sorğu ilə yoxla")
    a = p.parse_args()
    if a.check_llm:
        from bot.assistant import KB
        kb = KB()
        user = ("HESAB: Tarif: DM-05; xətt: aktiv; rominq: aktiv; mobil balans: 6,00 AZN; pulqabı: 5,00 AZN; əlavə paketlər: yoxdur.\n"
                "YADDAŞ (əvvəlki şərtlər): {}\nGÖZLƏYƏN TƏKLİF: yoxdur\nSON DİALOQ:\n(yoxdur)\n\n"
                "YENİ MESAJ: Tarifimi dəyişmədən 28 günə ən azı 3 GB internet istəyirəm. Ən ucuzu hansıdır?")
        q = "Tarifimi dəyişmədən 28 günə ən azı 3 GB internet istəyirəm. Ən ucuzu hansıdır?"
        picked = [r for _, r in kb.search(q, 12, scopes={'core'})] + [r for k, r in kb.rows.items() if k.startswith("HP-")]
        compact = "\n".join(f"[{r['source_id']}] {r['title']}: {r['text']}" for r in picked)
        ok, info = llm.selftest(llm.build_system(compact), user)
        print(info)
        raise SystemExit(0 if ok else 1)
    bot = Assistant(a.service.rstrip("/"))
    ui_base = os.getenv("UI_SERVICE_URL", "http://127.0.0.1:8765").rstrip("/")
    ui_bot = bot if ui_base == bot.base else Assistant(ui_base, db_path=os.path.join(os.getenv("STATE_DIR") or str(Path(__file__).resolve().parent), "ui_state.sqlite3"))

    class S(ThreadingHTTPServer):
        request_queue_size = 128
        daemon_threads = True
        allow_reuse_address = os.name != "nt"  # Windows-da eyni portu iki server tutmasın

        def server_bind(self):
            import socket
            if os.name == "nt" and hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
                self.socket.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
            super().server_bind()
    try:
        srv_obj = S((a.host, a.port), make_handler(bot, not a.no_ui, ui_bot))
    except OSError:
        raise SystemExit(f"XƏTA: {a.port} portu artıq istifadə olunur. Köhnə server hələ işləyir: "
                         f"bütün köhnə python terminallarını bağlayın (VS Code-da zibil qutusu işarəsi) və yenidən başladın.")
    def warm():
        """Bağlantıları qabaqcadan açıb isti saxlayır: ilk sorğu da sürətli olsun (TLS əl sıxışması gözlənməsin)."""
        import threading
        from bot import keepalive

        def loop():
            while True:
                try:
                    if bot.base.startswith("https://"):
                        keepalive.request("GET", bot.base + "/account", {"ngrok-skip-browser-warning": "1",
                                          "User-Agent": "hackprop-assistant/1.0", "Accept": "application/json"}, None, 8)
                except OSError:
                    pass
                gk = os.getenv("GEMINI_API_KEY", "")
                if gk:
                    try:
                        keepalive.request("GET", "https://generativelanguage.googleapis.com/v1beta/openai/models",
                                          {"Authorization": "Bearer " + gk, "User-Agent": "hackprop-assistant/1.0"}, None, 8,
                                          limit=2_000_000)
                    except OSError:
                        pass
                time.sleep(40)
        threading.Thread(target=loop, daemon=True).start()

    events.start()  # fon işçisi + outbox-da qalan hadisələrin yenidən paylanması
    warm()
    with srv_obj as srv:
        print(f"POST http://{a.host}:{srv.server_port}/chat  | UI http://{a.host}:{srv.server_port}/  | "
              f"LLM: {llm.describe() if llm.enabled() else 'söndürülüb (qaydalar)'} | /chat HP_URL: {bot.base} | UI: {ui_bot.base}", flush=True)
        try:
            srv.serve_forever()
        except KeyboardInterrupt:
            pass


if __name__ == "__main__":
    main()
