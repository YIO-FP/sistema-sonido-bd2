"""Acceso PostgreSQL para Sonido Líder."""

import os
import re
from pathlib import Path

import psycopg2
from psycopg2.extras import DictCursor
from dotenv import load_dotenv
from flask import g

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "database"
# El archivo .env está en la carpeta superior
load_dotenv(BASE_DIR / ".env")

CONFIG_INICIAL = {
    "telefono": "73111132",
    "whatsapp": "59173111132",
    "email": "",
    "ubicacion": "Comarapa, Santa Cruz, Bolivia",
    "lema": "Hacemos vibrar cada evento",
    "facebook": "https://www.facebook.com/groups/1229129664597469",
    "instagram": "https://www.instagram.com/sonido_lider_73111132",
}
FOTOS_INICIALES = [
    ("premium.png", "Escenario con pantallas LED", "Montaje nocturno con torres, luces y pantallas con la marca Líder."),
    ("salon.jpg", "Evento social en salón", "Sonido, luces y pantallas para una celebración con mesas."),
    ("neon.png", "Show con el público", "Escenario con rótulos de neón y la pista llena."),
    ("mediano.png", "Escenario frente a la iglesia", "Montaje mediano en plaza, listo para el evento."),
    ("atardecer.png", "Montaje al atardecer", "Equipo armando torres de sonido e iluminación."),
]
FOTO_PAQUETE = {}

# INSERT ... lastrowid usados por el código heredado.
PK_BY_TABLE = {
    "clientes": "id_cliente", "eventos_cotizaciones": "id_cotizacion",
    "imagenes": "id_imagen", "items": "id_item", "paquetes": "id_paquete",
    "historial_cotizacion": "id", "galeria": "id_foto",
    "cotizacion_paquetes": "id", "cotizacion_conceptos": "id_concepto",
    "tarifas": "id_tarifa", "servicios_adicionales": "id_servicio",
    "usuarios": "id_usuario",
}

def _sql_pg(sql):
    sql = sql.strip()
    if re.match(r"BEGIN IMMEDIATE", sql, re.I):
        sql = re.sub(r"BEGIN IMMEDIATE", "BEGIN", sql, flags=re.I)
    sql = re.sub(r"\bINSERT\s+OR\s+IGNORE\s+INTO\b", "INSERT INTO", sql, flags=re.I)
    # The only OR REPLACE in V3 is the package-item junction table.
    sql = re.sub(
        r"INSERT\s+OR\s+REPLACE\s+INTO\s+paquete_detalles\s+VALUES\s*\(\s*\?\s*,\s*\?\s*,\s*\?\s*\)",
        "INSERT INTO paquete_detalles VALUES (?, ?, ?) ON CONFLICT (id_paquete, id_item) DO UPDATE SET cantidad = EXCLUDED.cantidad",
        sql, flags=re.I
    )
    sql = re.sub(
    r"\bMAX\s*\(\s*i\.stock_disponible\s*-\s*i\.stock_danado\s*,\s*0\s*\)",
    "GREATEST(i.stock_disponible - i.stock_danado, 0)", sql, flags=re.I
)
    sql = re.sub(
     r"\bMAX\s*\(\s*stock_disponible\s*-\s*stock_danado\s*,\s*0\s*\)",
    "GREATEST(stock_disponible - stock_danado, 0)", sql, flags=re.I
)

    sql = sql.replace("?", "%s")
    return sql

class CursorCompat:
    def __init__(self, cursor, lastrowid=None):
        self._cursor = cursor
        self.lastrowid = lastrowid
    def fetchone(self): return self._cursor.fetchone()
    def fetchall(self): return self._cursor.fetchall()
    def fetchmany(self, size=None): return self._cursor.fetchmany(size) if size else self._cursor.fetchmany()
    @property
    def rowcount(self): return self._cursor.rowcount
    @property
    def description(self): return self._cursor.description

class ConnectionCompat:
    def __init__(self, raw):
        self.raw = raw
    def execute(self, sql, params=None):
        original = sql.strip()
        translated = _sql_pg(original)
        match = re.match(r"INSERT\s+INTO\s+([a-zA-Z_][\w]*)", translated, re.I)
        lastrowid = None
        if match and not re.search(r"\bRETURNING\b", translated, re.I):
            table = match.group(1).lower()
            pk = PK_BY_TABLE.get(table)
            if pk:
                translated = translated.rstrip().rstrip(";") + f" RETURNING {pk}"
        cur = self.raw.cursor(cursor_factory=DictCursor)
        cur.execute(translated, params)
        if match and PK_BY_TABLE.get(match.group(1).lower()):
            row = cur.fetchone()
            if row is not None:
                lastrowid = row[0]
        return CursorCompat(cur, lastrowid)
    def executemany(self, sql, seq):
        cur = self.raw.cursor(cursor_factory=DictCursor)
        cur.executemany(_sql_pg(sql), seq)
        return CursorCompat(cur)
    def executescript(self, script):
        cur = self.raw.cursor(cursor_factory=DictCursor)
        cur.execute(script)
        return CursorCompat(cur)
    def commit(self): self.raw.commit()
    def rollback(self): self.raw.rollback()
    def close(self): self.raw.close()

def conectar():
    url = os.getenv("DATABASE_URL", "").strip()
    if not url:
        raise RuntimeError(
            "Falta DATABASE_URL. Configura una conexión PostgreSQL en el archivo .env "
            "o en las variables de entorno del servidor."
        )
    # Render/Railway y otros proveedores pueden entregar postgres:// heredado.
    if url.startswith("postgres://"):
        url = "postgresql://" + url[len("postgres://"):]
    raw = psycopg2.connect(url, connect_timeout=int(os.getenv("DB_CONNECT_TIMEOUT", "10")))
    raw.autocommit = False
    return ConnectionCompat(raw)

def get_db():
    if "db" not in g:
        g.db = conectar()
    return g.db

def cerrar_db(_exc=None):
    con = g.pop("db", None)
    if con is not None:
        con.close()

def config():
    filas = get_db().execute("SELECT clave, valor FROM configuracion").fetchall()
    datos = dict(CONFIG_INICIAL)
    datos.update({f["clave"]: f["valor"] for f in filas})
    return datos

def migrar(con):
    schema = (BASE_DIR / "database" / "schema_postgresql.sql").read_text(encoding="utf-8")
    con.executescript(schema)
    con.execute("""CREATE TABLE IF NOT EXISTS schema_migrations (
        version INTEGER PRIMARY KEY, aplicado_en TIMESTAMPTZ NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    con.execute("INSERT INTO schema_migrations (version) VALUES (1) ON CONFLICT (version) DO NOTHING")
    con.commit()

def sembrar(con):
    """Carga configuración, equipos, paquetes y fotos únicamente cuando faltan."""
    from imagenes import procesar
    for clave, valor in CONFIG_INICIAL.items():
        con.execute(
            "INSERT INTO configuracion (clave, valor) VALUES (?, ?) ON CONFLICT (clave) DO NOTHING",
            (clave, valor)
        )
    if con.execute("SELECT COUNT(*) FROM items").fetchone()[0] == 0:
        con.executescript((BASE_DIR / "database" / "datos_iniciales.sql").read_text(encoding="utf-8"))
    carpeta = BASE_DIR / "semilla" / "fotos"
    if con.execute("SELECT COUNT(*) FROM galeria").fetchone()[0] == 0 and carpeta.exists():
        for orden, (archivo, titulo, desc) in enumerate(FOTOS_INICIALES, start=1):
            ruta = carpeta / archivo
            if not ruta.exists():
                continue
            datos, mini, ancho, alto = procesar(ruta.read_bytes())
            cur = con.execute(
                "INSERT INTO imagenes (datos, miniatura, ancho, alto) VALUES (?,?,?,?)",
                (psycopg2.Binary(datos), psycopg2.Binary(mini), ancho, alto)
            )
            con.execute(
                "INSERT INTO galeria (id_imagen, titulo, descripcion, orden) VALUES (?,?,?,?)",
                (cur.lastrowid, titulo, desc, orden)
            )
    con.commit()

def iniciar_bd():
    con = conectar()
    try:
        migrar(con)
        sembrar(con)
    finally:
        con.close()
