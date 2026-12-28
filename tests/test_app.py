import json
import os
import sys
import tempfile
import unittest
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import psycopg
from psycopg.conninfo import make_conninfo

sys.path.insert(0, str(Path(__file__).parent.parent))
# TEST_DATABASE_URL berilsa, tayyor server ishlatiladi (tezroq); har bir jarayon o'z bazasini ochadi.
server = None
ADMIN_URL = os.environ.get("TEST_DATABASE_URL")
if not ADMIN_URL:
    import pixeltable_pgserver as pgserver
    server = pgserver.get_server(Path(tempfile.mkdtemp()), cleanup_mode="delete")
    ADMIN_URL = server.get_uri()
DB_NAME = f"sinov_{os.getpid()}"
with psycopg.connect(ADMIN_URL, autocommit=True) as admin_db:
    admin_db.execute(f"CREATE DATABASE {DB_NAME}")
os.environ["DATABASE_URL"] = make_conninfo(ADMIN_URL, dbname=DB_NAME)
os.environ["ADMIN_PASSWORD"] = "test-parol"
import app as site  # noqa: E402


def tearDownModule():
    site.pool.close()
    with psycopg.connect(ADMIN_URL, autocommit=True) as db:
        db.execute(f"DROP DATABASE {DB_NAME} WITH (FORCE)")
    if server:
        server.cleanup()


def body(i, **extra):
    return {"phone": f"90{i:07d}", "plate": f"30A{i:03d}BC",
            "insurance_end": "2027-03-01", **extra}


def spin(data, ip="1"):
    return site.app.test_client().post("/api/spin", json=data, headers={"X-Forwarded-For": ip})


class SiteTest(unittest.TestCase):
    def setUp(self):
        with site.pool.connection() as db:
            db.execute("TRUNCATE tickets, entries")
        site.init_db()
        site.spin_limit.hits.clear()
        site.login_limit.hits.clear()

    def test_concurrent_draw_gives_exact_prizes(self):
        with ThreadPoolExecutor(20) as ex:
            res = list(ex.map(lambda i: spin(body(i), str(i)), range(230)))
        self.assertEqual(Counter(r.status_code for r in res), {200: 203, 410: 27})
        self.assertEqual(Counter(r.json["prize"] for r in res if r.status_code == 200),
                         {"discount20": 50, "voucher": 50, "aroma": 100, "free": 3})
        self.assertEqual(len(site.leads()), 203)
        self.assertIn("tarqatib", site.app.test_client().get("/").text)

    def test_one_free_policy_in_every_10(self):
        for start in (0, 10, 20):
            prizes = [spin(body(i), str(i)).json["prize"] for i in range(start, start + 10)]
            self.assertEqual(prizes.count("free"), 1)
        self.assertEqual(site.remaining()["free"], 0)
        rest = [spin(body(i), str(i)).json["prize"] for i in range(30, 60)]
        self.assertNotIn("free", rest)

    def test_free_place_is_uniform(self):
        class Fake:
            def __init__(self, n): self.n = n
            def execute(self, sql, args=None): return self
            def fetchone(self): return {"n": self.n}
            def fetchall(self): return []
        hits = Counter(next(k for k in range(10) if site.free_turn(Fake(k))) for _ in range(6000))
        self.assertEqual(len(hits), 10)
        self.assertTrue(all(450 < n < 750 for n in hits.values()), hits)

    def test_one_spin_per_phone_and_plate(self):
        first = spin(body(1))
        self.assertEqual(spin(body(1)).json, first.json)
        self.assertEqual(spin(body(1, plate="30A999BC")).status_code, 409)
        self.assertEqual(spin(body(1, phone="901111111")).status_code, 409)
        self.assertEqual(sum(site.remaining().values()), 202)

    def test_same_person_double_click(self):
        with ThreadPoolExecutor(10) as ex:
            res = list(ex.map(lambda _: spin(body(1)), range(10)))
        self.assertEqual(len({r.json["code"] for r in res}), 1)

    def test_restart_adds_only_missing_tickets(self):
        spin(body(1))
        with site.pool.connection() as db:
            db.execute("DELETE FROM tickets WHERE id IN (SELECT id FROM tickets "
                       "WHERE prize = 'aroma' AND entry_id IS NULL LIMIT 80)")
        site.init_db()
        site.init_db()
        self.assertEqual(sum(site.remaining().values()), 202)
        self.assertEqual(len(site.leads()), 1)

    def test_validation(self):
        r = spin({"phone": "12", "plate": "XX", "insurance_end": "  "})
        self.assertEqual(r.status_code, 422)
        self.assertEqual(set(r.json["errors"]), {"phone", "plate"})
        self.assertEqual(spin([1]).status_code, 400)
        self.assertEqual(spin(body(2, plate="30 а 123 вс")).status_code, 200)
        self.assertEqual(spin(body(3, plate="30 123 abc", phone="+998 90 555 44 33",
                                   insurance_end="", uninsured=True)).status_code, 200)

    def test_plates_01_to_10_do_not_take_part(self):
        for i in range(1, 11):
            for plate in (f"{i:02d}A123BC", f"{i:02d} 123 ABC"):
                r = spin(body(i, plate=plate), plate)
                self.assertEqual((r.status_code, list(r.json["errors"])), (422, ["plate"]))
        self.assertEqual(sum(site.remaining().values()), 203)
        self.assertEqual(spin(body(1, plate="11A123BC")).status_code, 200)

    def test_free_text_insurance_end(self):
        for i, text in enumerate(["15.02.2027", "2 oydan keyin", "=1+1", "500000"], 1):
            self.assertEqual(spin(body(i, insurance_end=text)).status_code, 200)
        rows = {r["insurance_note"]: r["insurance_end"] for r in site.leads()}
        self.assertEqual(str(rows["15.02.2027"]), "2027-02-15")
        self.assertIsNone(rows["2 oydan keyin"])
        self.assertEqual(spin(body(5, insurance_end="")).status_code, 200)
        self.assertEqual(spin(body(6, uninsured=True)).status_code, 200)
        self.assertEqual({r["phone"][-1]: site.ends(r) for r in site.leads() if r["phone"][-1] in "56"},
                         {"5": "yozmagan", "6": "sug'urtasi yo'q"})
        out = site.app.test_client().get("/admin/mijozlar.csv", auth=("a", "test-parol")).text
        self.assertIn(";'=1+1;", out)

    def test_rate_limit(self):
        codes = [spin({}, "9").status_code for _ in range(31)]
        self.assertEqual(codes[-2:], [422, 429])

    def test_admin(self):
        c = site.app.test_client()
        self.assertEqual(c.get("/admin").status_code, 401)
        self.assertEqual(c.get("/admin/mijozlar.csv", auth=("a", "xato")).status_code, 401)
        spin(body(5))
        ok = ("admin", "test-parol")
        self.assertIn("30A005BC", c.get("/admin", auth=ok).text)
        self.assertIn("998900000005", c.get("/admin/mijozlar.csv", auth=ok).text)
        url = f"/admin/berildi/{site.leads()[0]['id']}"
        self.assertEqual(c.post(url, auth=ok).status_code, 403)
        self.assertEqual(c.post(url, auth=ok, headers={"Sec-Fetch-Site": "same-origin"}).status_code, 303)
        self.assertIsNotNone(site.leads()[0]["redeemed_at"])

    def test_telegram_sends_each_lead_once_and_retries(self):
        spin(body(1, insurance_end="fevral <b>"))
        spin(body(2))
        sent = []
        with patch.object(site, "telegram_send", side_effect=OSError):
            self.assertRaises(OSError, site.notify_next)
        with patch.object(site, "telegram_send", side_effect=sent.append):
            while site.notify_next():
                pass
        self.assertEqual(len(sent), 2)
        for part in ("+998900000001", "30A001BC", "fevral <b>", "YY-"):
            self.assertIn(part, sent[0])
        self.assertIn("+998900000002", sent[1])

    def test_telegram_request(self):
        env = {"TELEGRAM_BOT_TOKEN": "1:sinov", "TELEGRAM_CHAT_ID": "42"}
        with patch.dict(os.environ, env), patch("urllib.request.urlopen") as call:
            site.telegram_send("salom")
        req = call.call_args[0][0]
        self.assertEqual(req.full_url, "https://api.telegram.org/bot1:sinov/sendMessage")
        self.assertEqual(json.loads(req.data), {"chat_id": "42", "text": "salom"})

    def test_https_redirect(self):
        r = site.app.test_client().get("/", headers={"X-Forwarded-Proto": "http"})
        self.assertEqual((r.status_code, r.location), (301, "https://localhost/"))


if __name__ == "__main__":
    unittest.main()
