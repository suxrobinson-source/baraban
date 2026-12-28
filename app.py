"""Avtosug'urta aksiyasi: forma, sovg'a qutisi va mijozlar ro'yxati."""
import csv
import hmac
import io
import json
import os
import re
import secrets
import threading
import time
import urllib.request
from collections import defaultdict, deque
from datetime import datetime, timedelta, timezone

from flask import Flask, Response, jsonify, redirect, render_template, request
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

# Sovg'a chiptalari. 100% chegirma ketma-ket har 10 ishtirokchidan bittasiga tasodifiy
# chiqadi; qolganlar 20% chegirma, vaucher va aromatdan qolgan soniga mos ehtimol bilan oladi.
# Son oshirilsa, keyingi ishga tushishda yetishmagan chiptalar qo'shiladi (kamaytirish ta'sir qilmaydi).
FREE_EVERY = 10
PRIZES = {
    "discount20": {"title": "20% chegirma", "count": 50},
    "voucher": {"title": "35 000 so‘mlik vaucher", "count": 50},
    "aroma": {"title": "Avtomobil aromati", "count": 100},
    "free": {"title": "100% chegirma", "count": 3},
}
TASHKENT = timezone(timedelta(hours=5))
PLATE = re.compile(r"\d{2}(?:[A-Z]\d{3}[A-Z]{2}|\d{3}[A-Z]{3})")
# Avtoraqam boshidagi shu va undan kichik kodlar (01-10) aksiyada qatnashmaydi.
EXCLUDED_UP_TO = 10
CYRILLIC = str.maketrans("АВЕКМНОРСТУХ", "ABEKMHOPCTYX")
CODE_CHARS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"

# static/logo.svg yoki static/logo.png qo'yilsa, nom o'rnida logotip chiqadi.
LOGO = next((n for n in ("logo.svg", "logo.png")
             if os.path.exists(os.path.join(os.path.dirname(__file__), "static", n))), None)

SCHEMA = """
CREATE TABLE IF NOT EXISTS entries (
    id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    phone TEXT NOT NULL UNIQUE,
    plate TEXT NOT NULL UNIQUE,
    insurance_end DATE,
    code TEXT NOT NULL UNIQUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    redeemed_at TIMESTAMPTZ
);
ALTER TABLE entries ADD COLUMN IF NOT EXISTS insurance_note TEXT;
ALTER TABLE entries ADD COLUMN IF NOT EXISTS notified_at TIMESTAMPTZ;
CREATE TABLE IF NOT EXISTS tickets (
    id INT PRIMARY KEY,
    prize TEXT NOT NULL,
    entry_id BIGINT UNIQUE REFERENCES entries(id) ON DELETE RESTRICT
);
"""

app = Flask(__name__)
app.config["MAX_CONTENT_LENGTH"] = 16 * 1024

pool = ConnectionPool(
    os.environ["DATABASE_URL"],
    min_size=1,
    max_size=8,
    kwargs={"row_factory": dict_row},
    check=ConnectionPool.check_connection,
    open=True,
)


def init_db():
    with pool.connection() as db:
        db.execute("SELECT pg_advisory_xact_lock(73)")
        db.execute(SCHEMA)
        have = {r["prize"]: r["n"] for r in db.execute(
            "SELECT prize, count(*) AS n FROM tickets GROUP BY prize")}
        names = [k for k, p in PRIZES.items() for _ in range(p["count"] - have.get(k, 0))]
        first = db.execute("SELECT coalesce(max(id), 0) + 1 AS id FROM tickets").fetchone()["id"]
        with db.cursor() as cur:
            cur.executemany("INSERT INTO tickets (id, prize) VALUES (%s, %s)",
                            list(enumerate(names, first)))


init_db()


class RateLimit:
    """Bitta jarayon uchun yetarli bo'lgan oddiy cheklov."""

    def __init__(self, limit, seconds):
        self.limit, self.seconds = limit, seconds
        self.hits = defaultdict(deque)
        self.lock = threading.Lock()

    def blocked(self, key, add=True):
        now = time.monotonic()
        with self.lock:
            if len(self.hits) > 10000:
                self.hits = defaultdict(deque, {
                    k: q for k, q in self.hits.items() if q and q[-1] > now - self.seconds})
            q = self.hits[key]
            while q and q[0] <= now - self.seconds:
                q.popleft()
            if len(q) >= self.limit:
                return True
            if add:
                q.append(now)
            return False


# Mobil operatorlarda ko'p odam bitta IP orqali chiqadi, shuning uchun chegara keng.
spin_limit = RateLimit(30, 600)
login_limit = RateLimit(10, 900)


def client_ip():
    # Heroku haqiqiy IP manzilni ro'yxat oxiriga qo'shadi.
    return request.headers.get("X-Forwarded-For", request.remote_addr or "").split(",")[-1].strip()


@app.before_request
def force_https():
    if request.headers.get("X-Forwarded-Proto") == "http":
        return redirect(request.url.replace("http://", "https://", 1), 301)


@app.after_request
def headers(res):
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; frame-ancestors 'none'; "
        "base-uri 'none'; form-action 'self'")
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Referrer-Policy"] = "same-origin"
    if not request.path.startswith("/static/"):
        res.headers["Cache-Control"] = "no-store"
    return res


def remaining():
    with pool.connection() as db:
        rows = db.execute("SELECT prize, count(*) AS n FROM tickets "
                          "WHERE entry_id IS NULL GROUP BY prize").fetchall()
    left = {r["prize"]: r["n"] for r in rows}
    return {k: left.get(k, 0) for k in PRIZES}


def parse_date(text):
    for fmt in ("%d.%m.%Y", "%d/%m/%Y", "%d-%m-%Y", "%Y-%m-%d", "%d.%m.%y"):
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            pass
    return None


def clean(data):
    """Formani tekshiradi: (qiymatlar, xatolar)."""
    errors = {}
    phone = re.sub(r"\D", "", str(data.get("phone") or ""))
    if len(phone) == 9:
        phone = "998" + phone
    if not re.fullmatch(r"998\d{9}", phone, re.ASCII):
        errors["phone"] = "Telefon raqamini to‘liq kiriting: 90 123 45 67"

    plate = re.sub(r"[\s-]", "", str(data.get("plate") or "")).upper().translate(CYRILLIC)
    if not PLATE.fullmatch(plate) or not plate.isascii():
        errors["plate"] = "Avtoraqamni to‘liq kiriting: 30 A 123 BC yoki 30 123 ABC"
    elif int(plate[:2]) <= EXCLUDED_UP_TO:
        errors["plate"] = "01 dan 10 gacha boshlanadigan avtoraqamlar bu aksiyada ishtirok etmaydi."

    # Mijoz muddatni o'z so'zi bilan yozadi; aniq sana bo'lsa, saralash uchun alohida ham saqlanadi.
    note, end = None, None
    if data.get("uninsured") is not True:
        note = " ".join(str(data.get("insurance_end") or "").replace("\0", "").split())[:100]
        end = parse_date(note)
    return {"phone": phone, "plate": plate, "insurance_end": end, "insurance_note": note}, errors


class SoldOut(Exception):
    pass


def free_turn(db):
    """Shu ishtirokchiga 100% chegirma tushadimi: 10 talik guruhda har kimning imkoni 1/10."""
    given = db.execute("SELECT count(*) AS n FROM tickets WHERE entry_id IS NOT NULL").fetchone()["n"]
    place = given % FREE_EVERY
    group = db.execute("SELECT prize FROM tickets WHERE entry_id IS NOT NULL "
                       "ORDER BY entry_id DESC LIMIT %s", (place,)).fetchall()
    if any(r["prize"] == "free" for r in group):
        return False
    return secrets.randbelow(FREE_EVERY - place) == 0


def draw(entry):
    """Ishtirokchini yozadi va chipta beradi; ikkalasi bitta tranzaksiyada."""
    code = "YY-" + "".join(secrets.choice(CODE_CHARS) for _ in range(6))
    with pool.connection() as db:
        # Navbat: 10 talik guruhni to'g'ri sanash uchun chiptalar birma-bir beriladi.
        db.execute("SELECT pg_advisory_xact_lock(74)")
        row = db.execute(
            "INSERT INTO entries (phone, plate, insurance_end, insurance_note, code) "
            "VALUES (%(phone)s, %(plate)s, %(insurance_end)s, %(insurance_note)s, %(code)s) "
            "ON CONFLICT DO NOTHING RETURNING id", {**entry, "code": code}).fetchone()
        if not row:
            return db.execute(
                "SELECT t.prize, e.code FROM entries e JOIN tickets t ON t.entry_id = e.id "
                "WHERE e.phone = %(phone)s AND e.plate = %(plate)s", entry).fetchone()
        ticket = db.execute(
            "UPDATE tickets SET entry_id = %s WHERE id = ("
            "  SELECT id FROM tickets WHERE entry_id IS NULL "
            "  ORDER BY (prize = 'free') = %s DESC, random() LIMIT 1"
            ") RETURNING prize", (row["id"], free_turn(db))).fetchone()
        if not ticket:
            raise SoldOut  # tranzaksiya bekor bo'ladi, ma'lumot saqlanmaydi
        return {"prize": ticket["prize"], "code": code}


@app.get("/")
def index():
    return render_template(
        "index.html", prizes=PRIZES, left=remaining(), logo=LOGO,
        brand=os.environ.get("BRAND_NAME", "TEXNOSET"),
        contact=os.environ.get("CONTACT_PHONE", ""))


@app.post("/api/spin")
def spin():
    if spin_limit.blocked(client_ip()):
        return jsonify(error="Urinishlar ko‘payib ketdi. 10 daqiqadan keyin qayta urinib ko‘ring."), 429
    data = request.get_json(silent=True)
    if not isinstance(data, dict):
        return jsonify(error="Ma’lumot noto‘g‘ri yuborildi."), 400
    entry, errors = clean(data)
    if errors:
        return jsonify(errors=errors), 422
    try:
        result = draw(entry)
    except SoldOut:
        return jsonify(error="Barcha sovg‘alar tarqatib bo‘lindi.", sold_out=True), 410
    if not result:
        return jsonify(error="Bu telefon yoki avtoraqam bilan allaqachon ishtirok etilgan."), 409
    new_lead.set()
    return jsonify(prize=result["prize"], title=PRIZES[result["prize"]]["title"], code=result["code"])


def admin_denied():
    password = os.environ.get("ADMIN_PASSWORD", "")
    if not password:
        return Response("ADMIN_PASSWORD sozlanmagan", 503)
    if login_limit.blocked(client_ip(), add=False):
        return Response("Urinishlar ko'p. Keyinroq kiring.", 429)
    auth = request.authorization
    given = (auth.password or "") if auth and auth.type == "basic" else ""
    if hmac.compare_digest(given.encode(), password.encode()):
        return None
    if auth:
        login_limit.blocked(client_ip())
    return Response("Parol kerak", 401, {"WWW-Authenticate": 'Basic realm="Admin"'})


def leads():
    with pool.connection() as db:
        return db.execute(
            "SELECT e.*, t.prize, e.created_at AT TIME ZONE 'Asia/Tashkent' AS created_local "
            "FROM entries e JOIN tickets t ON t.entry_id = e.id "
            "ORDER BY e.insurance_end NULLS FIRST, e.id").fetchall()


@app.get("/admin")
def admin():
    return admin_denied() or render_template(
        "admin.html", rows=leads(), ends=ends, prizes=PRIZES, left=remaining())


def ends(row):
    """Bo'sh matn: mijoz yozmagan; NULL: hozir sug'urtasi yo'q."""
    if row["insurance_note"] == "":
        return "yozmagan"
    return row["insurance_note"] or row["insurance_end"] or "sug'urtasi yo'q"


def cell(value):
    """Mijoz yozgan matn Excel'da formula bo'lib ishlab ketmasin."""
    text = str(value)
    return "'" + text if text[:1] in "=+-@" else text


@app.get("/admin/mijozlar.csv")
def export():
    denied = admin_denied()
    if denied:
        return denied
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";")
    writer.writerow(["Telefon", "Avtoraqam", "Sug'urta tugashi", "Sovg'a", "Kod", "Sana", "Berildi"])
    for r in leads():
        writer.writerow([r["phone"], r["plate"], cell(ends(r)),
                         PRIZES[r["prize"]]["title"], r["code"],
                         r["created_local"].strftime("%Y-%m-%d %H:%M"), "ha" if r["redeemed_at"] else ""])
    return Response("\ufeff" + out.getvalue(), mimetype="text/csv",
                    headers={"Content-Disposition": "attachment; filename=mijozlar.csv"})


@app.post("/admin/berildi/<int:entry_id>")
def redeem(entry_id):
    denied = admin_denied()
    if denied:
        return denied
    if request.headers.get("Sec-Fetch-Site") != "same-origin":
        return Response("Ruxsat yo'q", 403)
    with pool.connection() as db:
        db.execute("UPDATE entries SET redeemed_at = CASE WHEN redeemed_at IS NULL "
                   "THEN now() END WHERE id = %s", (entry_id,))
    return redirect("/admin", 303)


# Telegram: har bir yangi mijoz haqida egasiga xabar. Mijoz javobni kutib qolmasligi uchun
# alohida oqimda yuboriladi; yuborilmagani bazada belgilanmay qoladi va keyinroq qayta uriniladi.
new_lead = threading.Event()


def telegram_send(text):
    # Token manzil ichida, shuning uchun xatolar jurnaliga manzilni yozmaymiz.
    req = urllib.request.Request(
        f"https://api.telegram.org/bot{os.environ['TELEGRAM_BOT_TOKEN'].strip()}/sendMessage",
        data=json.dumps({"chat_id": os.environ["TELEGRAM_CHAT_ID"].strip(), "text": text}).encode(),
        headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=10):
        pass


def lead_text(row):
    return (f"Yangi mijoz №{row['id']}\n\n"
            f"Telefon: +{row['phone']}\n"
            f"Avtoraqam: {row['plate']}\n"
            f"Sug'urta tugashi: {ends(row)}\n"
            f"Sovg'a: {PRIZES[row['prize']]['title']}\n"
            f"Kod: {row['code']}\n"
            f"Vaqti: {row['created_local']:%d.%m.%Y %H:%M}")


def notify_next():
    """Navbatdagi bitta mijozni yuboradi; navbat bo'sh bo'lsa False."""
    with pool.connection() as db:
        row = db.execute(
            "SELECT e.*, t.prize, e.created_at AT TIME ZONE 'Asia/Tashkent' AS created_local "
            "FROM entries e JOIN tickets t ON t.entry_id = e.id WHERE e.notified_at IS NULL "
            "ORDER BY e.id LIMIT 1 FOR UPDATE OF e SKIP LOCKED").fetchone()
        if not row:
            return False
        telegram_send(lead_text(row))
        db.execute("UPDATE entries SET notified_at = now() WHERE id = %s", (row["id"],))
        return True


def notify_loop():
    while True:
        new_lead.wait(60)
        new_lead.clear()
        try:
            while notify_next():
                time.sleep(1)  # Telegram bitta chatga sekundiga 1 xabar tavsiya qiladi
        except Exception as e:
            print(f"Telegram xabari ketmadi: {type(e).__name__} {getattr(e, 'code', '')}", flush=True)
            time.sleep(30)


if os.environ.get("TELEGRAM_BOT_TOKEN") and os.environ.get("TELEGRAM_CHAT_ID"):
    threading.Thread(target=notify_loop, daemon=True).start()
