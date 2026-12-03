"""Respaldo PostgreSQL mediante pg_dump. Requiere tener pg_dump instalado."""
import os
import subprocess
from datetime import datetime
from pathlib import Path
from urllib.parse import urlparse

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
load_dotenv(BASE_DIR / ".env")
URL = os.getenv("DATABASE_URL", "").strip()
if not URL:
    raise SystemExit("Configura DATABASE_URL antes de crear el respaldo.")
if URL.startswith("postgres://"):
    URL = "postgresql://" + URL[len("postgres://"):]

carpeta = Path(os.getenv("BACKUP_DIR", BASE_DIR / "data" / "respaldos"))
carpeta.mkdir(parents=True, exist_ok=True)
archivo = carpeta / f"sonido_lider_{datetime.now():%Y%m%d_%H%M%S}.dump"

try:
    subprocess.run(
        ["pg_dump", "--format=custom", "--no-owner", "--no-acl", "--file", str(archivo), URL],
        check=True
    )
except FileNotFoundError:
    raise SystemExit("No se encontró pg_dump. Instala PostgreSQL Client Tools y verifica el PATH.")
except subprocess.CalledProcessError as exc:
    raise SystemExit(f"pg_dump terminó con error ({exc.returncode}). Revisa DATABASE_URL y permisos.")

respaldos = sorted(carpeta.glob("sonido_lider_*.dump"), key=lambda p: p.stat().st_mtime, reverse=True)
for viejo in respaldos[14:]:
    viejo.unlink()
print(f"Respaldo PostgreSQL creado: {archivo}")
print("Restauración: pg_restore --clean --if-exists --no-owner --dbname=DATABASE_URL archivo.dump")
