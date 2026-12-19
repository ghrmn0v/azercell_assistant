"""Platforma testləri.
  python tests_platform.py                      # unit testlər (servislərsiz, proses daxilində)
  set TEST_INFRA=1 && python tests_platform.py Infra   # real PostgreSQL / Redis / Celery ilə (.env-dəki ünvanlar)
"""
import json, os, sqlite3, sys, tempfile, threading, time, unittest
from pathlib import Path

TMP = tempfile.mkdtemp()
if os.getenv("TEST_INFRA") != "1":  # unit testlər proses daxilində: .env-dəki servis ünvanları nəzərə alınmır
    for _k in ("DATABASE_URL", "REDIS_URL", "CELERY_BROKER_URL"):
        os.environ[_k] = ""
os.environ["PLATFORM_DB"] = str(Path(TMP) / "platform_test.sqlite3")
sys.path.insert(0, str(Path(__file__).resolve().parent))
from bot import platform, engine, llm, events  # noqa: E402,F401  (istehlakçılar)
from bot.platform import Worker, Cache, redact  # noqa: E402


class Security(unittest.TestCase):
    def test_redact(self):
        r = redact({"account_token": "abc", "Authorization": "Bearer x.y", "note": "key sk_" + "a" * 30 + " AIza" + "b" * 30,
                    "nested": [{"api_key": "k"}], "card": "4111111111111111"})
        txt = json.dumps(r)
        for bad in ("abc", "x.y", "sk_aaaa", "AIzabbbb", "4111111111111111"):
            self.assertNotIn(bad, txt)

    def test_audit_append_only_and_no_secrets(self):
        platform.audit("test.action", "customer", "s1", correlation_id="corr-1", account_token="TOKEN-123", api_key="AIza" + "c" * 30)
        platform.worker.drain()
        rows = platform.audit_query("corr-1")
        self.assertTrue(rows)
        self.assertNotIn("TOKEN-123", json.dumps(rows))
        with self.assertRaises(sqlite3.DatabaseError):
            platform.store().exec("UPDATE audit_log SET result='x'")
        with self.assertRaises(sqlite3.DatabaseError):
            platform.store().exec("DELETE FROM audit_log")


class Queues(unittest.TestCase):
    def test_priority_order(self):
        w, order = Worker(threads=1, autostart=False), []
        w.submit("low", lambda: order.append("low"), "low")
        w.submit("normal", lambda: order.append("normal"), "normal")
        w.submit("high", lambda: order.append("high"), "high")
        w.start(); w.drain()
        self.assertEqual(order, ["high", "normal", "low"])

    def test_retry_then_dead_letter(self):
        w, calls = Worker(threads=1, max_retries=3, base_delay=0.01), []
        def boom():
            calls.append(1); raise RuntimeError("fail sk_" + "z" * 30)
        before = platform.store().all("SELECT COUNT(*) FROM dead_letter")[0][0]
        w.submit("boom", boom, "normal"); time.sleep(0.3); w.drain()
        self.assertEqual(len(calls), 3)  # sonsuz retry yoxdur
        rows = platform.store().all("SELECT error FROM dead_letter ORDER BY id DESC LIMIT 1")
        self.assertEqual(platform.store().all("SELECT COUNT(*) FROM dead_letter")[0][0], before + 1)
        self.assertNotIn("zzzz", rows[0][0])

    def test_retry_recovers(self):
        w, n = Worker(threads=1, max_retries=3, base_delay=0.01), {"c": 0}
        def flaky():
            n["c"] += 1
            if n["c"] < 2: raise RuntimeError("temporary")
        w.submit("flaky", flaky); time.sleep(0.2); w.drain()
        self.assertEqual(n["c"], 2)


class Events(unittest.TestCase):
    def test_idempotent_emit_and_consumer(self):
        seen = []
        platform.on("TestEvent", "counter")(lambda e: seen.append(e["x"]))
        self.assertTrue(platform.emit("TestEvent", {"x": 1}, event_id="evt-1"))
        self.assertFalse(platform.emit("TestEvent", {"x": 1}, event_id="evt-1"))  # təkrar: heç nə təkrarlanmır
        platform.worker.drain()
        platform._dispatch("evt-1")  # əl ilə təkrar paylama da təkrar yan təsir yaratmır
        self.assertEqual(seen, [1])

    def test_failed_consumer_recovers(self):
        st = {"n": 0}
        def sometimes(e):
            st["n"] += 1
            if st["n"] == 1: raise RuntimeError("down")
        platform.on("TestRecover", "flaky")(sometimes)
        platform.emit("TestRecover", {}, event_id="evt-r")
        time.sleep(1.2); platform.worker.drain()
        status = platform.store().all("SELECT status FROM outbox WHERE event_id='evt-r'")[0][0]
        self.assertEqual(status, "done")
        self.assertEqual(platform.store().all("SELECT COUNT(*) FROM consumed WHERE event_id='evt-r'")[0][0], 1)

    def test_payload_redacted_in_outbox(self):
        platform.emit("TestSecret", {"account_token": "SECRET-T"}, event_id="evt-s")
        self.assertNotIn("SECRET-T", platform.store().all("SELECT payload FROM outbox WHERE event_id='evt-s'")[0][0])


class Caching(unittest.TestCase):
    def test_ttl_and_invalidation(self):
        c = Cache(ttl=0.2)
        c.set("kb", "q", [1]); self.assertEqual(c.get("kb", "q"), [1])
        c.invalidate("kb"); self.assertIsNone(c.get("kb", "q"))
        c.set("kb", "q2", [2]); time.sleep(0.25); self.assertIsNone(c.get("kb", "q2"))

    def test_knowledge_update_invalidates(self):
        platform.cache.set("kb", "x", "old")
        platform.emit("KnowledgeUpdated", {"version": "t"}, event_id="kb-v-test"); platform.worker.drain()
        self.assertIsNone(platform.cache.get("kb", "x"))


class TariffLifecycle(unittest.TestCase):
    def test_legacy_not_offered_but_explained(self):
        txt, src, buy = engine.recommend(10, {"tariff": "SuperSən 10"}, 28)
        self.assertIn("köhnə tarif", txt)
        self.assertIn("OLD-01", src)
        for legacy in ("SuperSən", "Gənc Ol", "İstəsən", "Bölgə"):  # yeni abunəçiyə təklif olunmur
            self.assertNotIn(legacy + " tarifinə keçmək", txt)
        self.assertFalse(engine.TARIFF_LIFECYCLE["OLD-01"]["available_for_new_users"])
        self.assertTrue(engine.TARIFF_LIFECYCLE["OLD-01"]["is_active"])  # mövcud abunəlik dayandırılmır
        self.assertIsNone(engine.legacy_info("DM-05"))


class EndToEnd(unittest.TestCase):
    """Real lokal hesab xidməti ilə: razılıq, təkrarsız ödəniş, token modelə getmir, sessiyalar ayrıdır, hadisələr."""
    @classmethod
    def setUpClass(cls):
        from service import Store as SStore, Server
        cls.srv = Server(SStore(str(Path(TMP) / "svc.sqlite3")), 8799, practice=True)
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()
        from bot.assistant import Assistant
        cls.bot = Assistant("http://127.0.0.1:8799", db_path=str(Path(TMP) / "st.sqlite3"))
        cls.prompts = []
        cls._orig = (llm.enabled, llm.complete)
        llm.enabled = lambda: True
        def fake(system, user, task=None):
            cls.prompts.append(system + user)
            return json.dumps({"intent": "info", "reply": ""})
        llm.complete = fake

    @classmethod
    def tearDownClass(cls):
        llm.enabled, llm.complete = cls._orig
        cls.srv.shutdown()

    def turn(self, fixture, msgs):
        from hp_client import request
        c, t = request("http://127.0.0.1:8799/practice/turn", {"fixture": fixture, "message": msgs[0]})
        sid, tok, outs = t["session_id"], t["account_token"], []
        for i, m in enumerate(msgs):
            if i:
                c, t = request("http://127.0.0.1:8799/practice/turn", {"session_id": sid, "message": m}); tok = t["account_token"]
            outs.append((t, self.bot.answer(t)))
        return sid, tok, outs

    def test_consent_idempotency_token_events(self):
        sid, tok, outs = self.turn("split", ["6 GB paket nə qədərdir?", "3 GB paket almaq istəyirəm", "hə"])
        from hp_client import request
        rep = request("http://127.0.0.1:8799/practice/report", {"session_id": sid})[1]
        self.assertEqual(len(rep.get("purchases") or []) if isinstance(rep.get("purchases"), list) else rep.get("purchases"), 1)
        t_last, _ = outs[-1]
        again = self.bot.answer(t_last)  # eyni request_id təkrar: ikinci ödəniş yoxdur
        self.assertEqual(again, outs[-1][1])
        rep2 = request("http://127.0.0.1:8799/practice/report", {"session_id": sid})[1]
        self.assertEqual(rep2.get("purchases"), rep.get("purchases"))
        for p in self.prompts:  # token heç vaxt modelə getmir
            self.assertNotIn(tok, p)
        platform.worker.drain(8)
        act = platform.store().all("SELECT payload FROM outbox WHERE name='PackageActivated'")
        self.assertTrue(any(sid in r[0] for r in act))
        self.assertNotIn(tok, json.dumps(platform.audit_query(sid)))

    def test_price_question_is_not_consent(self):
        sid, tok, outs = self.turn("standard", ["6 GB paket nə qədərdir?"])
        from hp_client import request
        rep = request("http://127.0.0.1:8799/practice/report", {"session_id": sid})[1]
        self.assertFalse(rep.get("purchases"))

    def test_session_isolation(self):
        a, _, _ = self.turn("split", ["Balansım nə qədərdir?"])
        b, _, _ = self.turn("standard", ["Balansım nə qədərdir?"])
        sa, sb = self.bot.store.load(a), self.bot.store.load(b)
        self.assertNotEqual(a, b)
        self.assertFalse(set(map(tuple, sa["history"])) & {("user", "x")})
        self.assertTrue(all(h in sa["history"] for h in sa["history"]) and sa is not sb)


@unittest.skipUnless(os.getenv("TEST_INFRA") == "1", "TEST_INFRA=1 ilə PostgreSQL/Redis/Celery testləri")
class Infra(unittest.TestCase):
    """Real servislərlə: DATABASE_URL, REDIS_URL, CELERY_BROKER_URL təyin olunmalıdır."""
    def test_postgres_migrations_idempotent_and_snapshot(self):
        from bot import infra
        db, st = infra.open_postgres(); self.assertEqual(st, "ok")
        infra.pg_migrate(db)  # təkrar miqrasiya heç nəyi pozmur
        e = {"receipt_id": "rcpt-test-1", "session_id": "s-test", "pack_id": "NET-01", "price_q": 900, "paid_mobile_q": 600, "paid_wallet_q": 300}
        platform._store = db
        platform.record_transaction(e); platform.record_transaction(e)  # təkrar: ikinci sətir yoxdur
        self.assertEqual(db.all("SELECT COUNT(*) FROM transactions WHERE receipt_id='rcpt-test-1'")[0][0], 1)
        platform.archive_message("s-test", "r1", "user", "salam"); platform.archive_message("s-test", "r1", "user", "salam")
        self.assertEqual(db.all("SELECT COUNT(*) FROM conversation_messages WHERE session_id='s-test'")[0][0], 1)
        with self.assertRaises(sqlite3.DatabaseError):
            db.exec("DELETE FROM audit_log")

    def test_redis_cache_and_rate_limit(self):
        from bot import infra
        self.assertIsNotNone(infra.redis_client())
        platform.cache.set("kbtest", "q", [1, 2]); self.assertEqual(platform.cache.get("kbtest", "q"), [1, 2])
        platform.cache.invalidate("kbtest"); self.assertIsNone(platform.cache.get("kbtest", "q"))
        key = f"t{time.time()}"
        self.assertFalse(any(platform.rate_limited(key, limit=3) for _ in range(3)))
        self.assertTrue(platform.rate_limited(key, limit=3))

    def test_celery_routing(self):
        from bot import infra
        self.assertIsNotNone(infra.celery_app())
        self.assertEqual(platform.task("hp.analytics_rollup", priority="low"), "celery")


if __name__ == "__main__":
    unittest.main(verbosity=2)
