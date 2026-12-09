"""Crea la base de datos vacía desde db/schema.sql y registra los usuarios iniciales.

Uso (desde la carpeta backend):
    python scripts/init_db.py              # crea las tablas si no existen
    python scripts/init_db.py --reiniciar  # borra la base y empieza de cero (base de datos en blanco)

La API hace lo mismo al arrancar. El primer modelo se entrena después de cargar el primer CSV.
"""
import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from app import config  # noqa: E402
from app.database import init_db  # noqa: E402

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--reiniciar", action="store_true", help="Borra la base de datos actual antes de crearla")
    args = ap.parse_args()
    if args.reiniciar and config.DATABASE_PATH.exists():
        config.DATABASE_PATH.unlink()
        print(f"Base de datos anterior eliminada: {config.DATABASE_PATH}")
    init_db()
    print(f"Base de datos lista (vacía, solo con los usuarios) en {config.DATABASE_PATH}")
