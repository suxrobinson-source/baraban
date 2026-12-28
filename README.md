# Avtosug'urta barabani

Mijoz formani to'ldiradi, baraban aylanadi va sovg'a kodi chiqadi. Barabanda 73 ta chipta bor:
50 ta 20% chegirma, 20 ta aromat, 3 ta 100% chegirma. Sovg'ani server tanlaydi.

- Sayt: `/`
- Mijozlar ro'yxati: `/admin` (login: istalgan so'z, parol: `ADMIN_PASSWORD`)

## Sozlamalar (Heroku → Settings → Config Vars)

| Nomi | Ma'nosi |
|---|---|
| `DATABASE_URL` | Heroku Postgres qo'shilganda o'zi paydo bo'ladi |
| `ADMIN_PASSWORD` | Admin paroli, uzun va takrorlanmas bo'lsin |
| `BRAND_NAME` | Biznesingiz nomi |
| `CONTACT_PHONE` | Aloqa raqami, masalan `+998 90 123 45 67` |

## Heroku'da ishga tushirish

1. dashboard.heroku.com → New → Create new app.
2. Resources → Add-ons → Heroku Postgres.
3. Settings → Config Vars: yuqoridagi qiymatlarni kiriting.
4. Deploy → GitHub → repozitoriyni ulang → Deploy Branch (`main`).
5. Resources bo'limida `web` yoqilganini tekshiring. Bitta dyno ishlating.

Sovg'alar soni (`app.py`, `PRIZES`) faqat baza birinchi marta yaratilganda o'qiladi.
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
