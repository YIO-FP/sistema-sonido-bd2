"""Importa datos desde data/sonido_lider.db a PostgreSQL.
Ejecutar solo después de crear el esquema PostgreSQL y con respaldo de ambos motores.
No sobrescribe filas: exige tablas destino vacías para evitar duplicados.
"""
import os
import sqlite3
from pathlib import Path
import psycopg2
from psycopg2.extras import execute_values

BASE = Path(__file__).resolve().parent
SQLITE_PATH = Path(os.getenv("SQLITE_DB_PATH", BASE / "data" / "sonido_lider.db"))
DATABASE_URL = os.getenv("DATABASE_URL")
if not SQLITE_PATH.exists():
    raise SystemExit(f"No existe la base SQLite: {SQLITE_PATH}")
if not DATABASE_URL:
    raise SystemExit("Configura DATABASE_URL antes de ejecutar la migración.")

TABLES = [
    "categorias", "imagenes", "clientes", "items", "paquetes", "paquete_detalles",
    "eventos_cotizaciones", "cotizacion_detalles", "historial_cotizacion", "galeria",
    "usuarios", "intentos_login", "configuracion", "cotizacion_paquetes",
    "cotizacion_conceptos", "tarifas", "servicios_adicionales"
]
src = sqlite3.connect(SQLITE_PATH)
src.row_factory = sqlite3.Row
dst = psycopg2.connect(DATABASE_URL)
try:
    with dst:
        with dst.cursor() as cur:
            for table in TABLES:
                cur.execute(f'SELECT COUNT(*) FROM "{table}"')
                if cur.fetchone()[0]:
                    raise SystemExit(f"La tabla PostgreSQL {table} no está vacía. Deteniendo para evitar duplicados.")
            for table in TABLES:
                rows = src.execute(f'SELECT * FROM "{table}"').fetchall()
                if not rows:
                    continue
                with dst.cursor() as cur:
                    cur.execute("SELECT column_name FROM information_schema.columns WHERE table_name = %s", (table,))
                    destino = {r[0] for r in cur.fetchall()}
                # v3.2 eliminó columnas sin uso (id_paquete_base, notas): solo se copian las que existen.
                cols = [c for c in rows[0].keys() if c in destino]
                # Horas vacías de SQLite ('') pasan a NULL en las columnas TIME.
                rows = [{c: (None if c in ("hora_inicio", "hora_fin") and r[c] == "" else r[c]) for c in cols}
                        for r in rows]
                col_sql = ", ".join(f'"{c}"' for c in cols)
                placeholders = ", ".join(["%s"] * len(cols))
                sql = f'INSERT INTO "{table}" ({col_sql}) VALUES ({placeholders})'
                with dst.cursor() as cur:
                    cur.executemany(sql, [tuple(r[c] for c in cols) for r in rows])
            # Reajustar secuencias SERIAL/BIGSERIAL a los IDs importados.
            for table, col in [
                ("categorias","id_categoria"),("imagenes","id_imagen"),("clientes","id_cliente"),
                ("items","id_item"),("paquetes","id_paquete"),("eventos_cotizaciones","id_cotizacion"),
                ("historial_cotizacion","id"),("galeria","id_foto"),("usuarios","id_usuario"),
                ("intentos_login","id"),("cotizacion_paquetes","id"),("cotizacion_conceptos","id_concepto"),
                ("tarifas","id_tarifa"),("servicios_adicionales","id_servicio")
            ]:
                with dst.cursor() as cur:
                    cur.execute(
                        "SELECT setval(pg_get_serial_sequence(%s,%s), "
                        "GREATEST(COALESCE((SELECT MAX(" + col + f') FROM "{table}"), 1), 1), '
                        f'EXISTS (SELECT 1 FROM "{table}"))',
                        (table, col)
                    )
    print("Migración de datos SQLite a PostgreSQL completada.")
except Exception:
    dst.rollback()
    raise
finally:
    src.close()
    dst.close()
