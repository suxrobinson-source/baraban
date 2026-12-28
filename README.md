# Avtosug'urta sovg'a qutisi

Mijoz 3D qutini ochadi, telefon va avtoraqamini kiritadi, sovg'asini ko'radi va kodni rasmga saqlaydi. Jami 203 ta chipta bor:
50 ta 20% chegirma, 50 ta 35 000 so'mlik vaucher, 100 ta aromat, 3 ta 100% chegirma. Sovg'ani server tanlaydi:
100% chegirma har 10 ishtirokchidan bittasiga chiqadi (`FREE_EVERY`).
01-10 bilan boshlanadigan avtoraqamlar qatnashmaydi (`EXCLUDED_UP_TO`).

- Sayt: `/`
- Mijozlar ro'yxati: `/admin` (login: istalgan so'z, parol: `ADMIN_PASSWORD`)

## Sozlamalar (Heroku → Settings → Config Vars)

| Nomi | Ma'nosi |
|---|---|
| `DATABASE_URL` | Heroku Postgres qo'shilganda o'zi paydo bo'ladi |
| `ADMIN_PASSWORD` | Admin paroli, uzun va takrorlanmas bo'lsin |
| `BRAND_NAME` | Biznesingiz nomi |
| `CONTACT_PHONE` | Aloqa raqami, masalan `+998 90 123 45 67` |
| `TELEGRAM_BOT_TOKEN` | @BotFather bergan token. Kodga yozmang, repozitoriy ochiq |
| `TELEGRAM_CHAT_ID` | Yangi mijozlar haqida xabar boradigan Telegram ID (raqam). Avval botda Start bosing |

## Brend

- Logotip: `static/logo.svg` yoki `static/logo.png`
- Ranglar: `static/style.css` boshidagi `:root` qatori

## Heroku'da ishga tushirish

1. dashboard.heroku.com → New → Create new app.
2. Resources → Add-ons → Heroku Postgres.
3. Settings → Config Vars: yuqoridagi qiymatlarni kiriting.
4. Deploy → GitHub → repozitoriyni ulang → Deploy Branch (`main`).
5. Resources bo'limida `web` yoqilganini tekshiring. Bitta dyno ishlating.

Sovg'alar soni (`app.py`, `PRIZES`) oshirilsa, qayta deploydan keyin yetishmagani qo'shiladi.
Reklamadan oldin saytni sinasangiz, sinov yozuvi ham bitta sovg'ani band qiladi. Uni bo'shatish:

```sql
BEGIN;
UPDATE tickets SET entry_id = NULL WHERE entry_id = (SELECT id FROM entries WHERE phone = '998901234567');
DELETE FROM entries WHERE phone = '998901234567';
COMMIT;
```

## Kompyuterda sinash

```
pip install -r requirements-dev.txt
python dev.py
python tests/test_app.py
```
