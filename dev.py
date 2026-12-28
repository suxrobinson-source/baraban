"""Kompyuterda sinash: vaqtinchalik PostgreSQL bilan http://localhost:5000"""
import os
from pathlib import Path

import pixeltable_pgserver as pgserver
from waitress import serve

db = pgserver.get_server(Path(os.environ.get("PGDATA_DIR", Path(__file__).parent / ".pgdata")))
os.environ["DATABASE_URL"] = db.get_uri()
os.environ.setdefault("ADMIN_PASSWORD", "sinov")

from app import app  # noqa: E402

serve(app, host="127.0.0.1", port=5000, threads=8)
