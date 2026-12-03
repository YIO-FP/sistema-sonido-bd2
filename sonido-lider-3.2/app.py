import os
import secrets
import psycopg2
from datetime import date, datetime, timedelta
from decimal import Decimal

from dotenv import load_dotenv
from flask import Flask, Response, abort, jsonify, render_template, request, url_for

import cotizacion as cz
import db
import proforma

load_dotenv()
app = Flask(__name__)
app.json.sort_keys = False
app.config["MAX_CONTENT_LENGTH"] = 40 * 1024 * 1024  # subida de varias fotos a la vez
app.config["PERMANENT_SESSION_LIFETIME"] = timedelta(hours=8)
app.config["SESSION_COOKIE_HTTPONLY"] = True
app.config["SESSION_COOKIE_SAMESITE"] = "Lax"
app.config["SESSION_COOKIE_SECURE"] = os.getenv("PRODUCCION") == "1"  # solo con HTTPS

# Detrás de un proxy (Render, Nginx) la IP real del visitante llega en X-Forwarded-For. Sin esto, el
# bloqueo por intentos fallidos contaría la IP del proxy y bloquearía a todos. Solo se confía en el
# encabezado si hay proxy: en local o LAN un visitante podría falsificarlo.
_saltos = int(os.getenv("PROXY_SALTOS", "1" if os.getenv("PRODUCCION") == "1" else "0"))
if _saltos > 0:
    from werkzeug.middleware.proxy_fix import ProxyFix
    app.wsgi_app = ProxyFix(app.wsgi_app, x_for=_saltos, x_proto=1)


def _clave_secreta():
    """SECRET_KEY del entorno; si no existe, se genera una vez y se guarda en data/ (fuera de git)."""
    if os.getenv("SECRET_KEY"):
        return os.environ["SECRET_KEY"]
    db.DATA_DIR.mkdir(parents=True, exist_ok=True)
    archivo = db.DATA_DIR / "secret.key"
    if not archivo.exists():
        archivo.write_text(secrets.token_hex(32))
        try:
            archivo.chmod(0o600)
        except OSError:
            pass
    return archivo.read_text().strip()


app.secret_key = _clave_secreta()
app.teardown_appcontext(db.cerrar_db)
db.iniciar_bd()  # migra y siembra la primera vez (idempotente)

from admin import admin_bp  # noqa: E402  (necesita app/db listos)

app.register_blueprint(admin_bp)


@app.after_request
def cabeceras(resp):
    resp.headers.setdefault("X-Content-Type-Options", "nosniff")
    resp.headers.setdefault("X-Frame-Options", "DENY")
    resp.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
    return resp


@app.errorhandler(psycopg2.Error)
def error_bd(exc):
    app.logger.exception("Error de base de datos")
    return jsonify(error="No se pudo consultar la base de datos.", codigo=type(exc).__name__), 500


@app.errorhandler(413)
def demasiado_grande(_e):
    return jsonify(error="El archivo es demasiado grande."), 413


def filas(cur):
    return [dict(f) for f in cur.fetchall()]


# ------------------------------------------------------------------ páginas
@app.get("/")
def index():
    con = db.get_db()
    fotos = filas(con.execute("""SELECT g.id_foto, g.id_imagen, g.titulo, g.descripcion, i.ancho, i.alto
        FROM galeria g JOIN imagenes i USING (id_imagen) WHERE g.activa = 1 ORDER BY g.orden, g.id_foto"""))
    for f in fotos:
        r = f["ancho"] / f["alto"]
        f["forma"] = "ancha" if r > 1.5 else "alta" if r < 0.8 else "normal"
    return render_template("index.html", fotos=fotos, cfg=db.config())


@app.get("/tienda")
def tienda():
    return render_template("tienda.html", cfg=db.config(), no_incluidos=dict(
        titulo=cz.TITULO_NO_INCLUIDOS, intro=cz.TEXTO_NO_INCLUIDOS, lista=cz.LISTA_NO_INCLUIDOS,
        aparte=cz.TEXTO_COTIZACION_APARTE, pago=cz.TEXTO_PAGO), montaje=cz.MONTAJE)


@app.get("/media/<int:id_imagen>")
def media(id_imagen):
    """Sirve una foto guardada en la base. ?m=1 devuelve la miniatura. Las fotos nunca cambian: caché largo."""
    campo = "miniatura" if request.args.get("m") else "datos"
    fila = db.get_db().execute(f"SELECT {campo} AS b FROM imagenes WHERE id_imagen = ?", (id_imagen,)).fetchone()
    if not fila:
        abort(404)
    resp = Response(fila["b"], mimetype="image/webp")
    resp.headers["Cache-Control"] = "public, max-age=31536000, immutable"
    return resp


@app.get("/health")
def health():
    """Diagnóstico mínimo, sin datos internos."""
    try:
        db.get_db().execute("SELECT 1").fetchone()
        return jsonify(app="ok", base_de_datos="conectada")
    except psycopg2.Error:
        return jsonify(app="ok", base_de_datos="sin conexión")


# ------------------------------------------------------------------ API pública
SQL_STOCK = "GREATEST(i.stock_disponible - i.stock_danado, 0)"


@app.get("/api/resumen")
def resumen():
    con = db.get_db()
    return jsonify(
        categorias=con.execute("SELECT COUNT(*) FROM categorias").fetchone()[0],
        items=con.execute("SELECT COUNT(*) FROM items WHERE activo = 1").fetchone()[0],
        unidades=con.execute(f"SELECT COALESCE(SUM({SQL_STOCK}),0) FROM items i WHERE activo = 1").fetchone()[0],
        paquetes=con.execute("SELECT COUNT(*) FROM paquetes WHERE activo = 1").fetchone()[0],
    )


@app.get("/api/catalogo")
def catalogo():
    con = db.get_db()
    categorias = filas(con.execute(f"""SELECT c.id_categoria, c.nombre,
        COUNT(i.id_item) AS total_items, COALESCE(SUM({SQL_STOCK}), 0) AS unidades_disponibles
        FROM categorias c LEFT JOIN items i ON i.id_categoria = c.id_categoria AND i.activo = 1
        GROUP BY c.id_categoria ORDER BY c.id_categoria"""))
    items = filas(con.execute(f"""SELECT i.id_item, i.id_categoria, c.nombre AS categoria, i.nombre,
        i.descripcion, i.precio_unitario, {SQL_STOCK} AS stock_disponible, i.id_imagen
        FROM items i JOIN categorias c USING (id_categoria) WHERE i.activo = 1
        ORDER BY c.id_categoria, i.nombre"""))
    for it in items:
        it["imagen"] = f"/media/{it['id_imagen']}?m=1" if it["id_imagen"] else None
    return jsonify(categorias=categorias, items=items)


@app.get("/api/paquetes")
def paquetes():
    con = db.get_db()
    out = filas(con.execute("""SELECT id_paquete, nombre, descripcion, precio_base, id_imagen
        FROM paquetes WHERE activo = 1 ORDER BY id_paquete"""))
    for p in out:
        p["imagen"] = f"/media/{p['id_imagen']}?m=1" if p["id_imagen"] else None
        p["items"] = filas(con.execute(f"""SELECT i.id_item, i.nombre, pd.cantidad,
            {SQL_STOCK} AS stock_disponible, i.precio_unitario
            FROM paquete_detalles pd JOIN items i USING (id_item) WHERE pd.id_paquete = ?
            ORDER BY i.nombre""", (p["id_paquete"],)))
        p["total_calculado"] = sum(Decimal(str(x["precio_unitario"])) * x["cantidad"] for x in p["items"])
        p["total_unidades"] = sum(x["cantidad"] for x in p["items"])
    return jsonify(out)


@app.get("/api/galeria")
def galeria():
    return jsonify(filas(db.get_db().execute("""SELECT g.id_foto, g.titulo, g.descripcion, g.id_imagen
        FROM galeria g WHERE g.activa = 1 ORDER BY g.orden, g.id_foto""")))


def _texto(d, clave, maximo):
    return str(d.get(clave, "") or "").strip()[:maximo]


def _hora(valor, obligatoria):
    valor = str(valor or "").strip()
    if not valor and not obligatoria:
        return None  # columna TIME: sin hora de fin se guarda NULL
    try:
        return datetime.strptime(valor, "%H:%M").strftime("%H:%M")
    except ValueError:
        raise ValueError("hora")


@app.post("/api/cotizar")
def cotizar():
    """Registra la solicitud en una sola transacción. Guarda SOLO el precio de equipos/paquetes; transporte e instalación quedan «por cotizar»."""
    d = request.get_json(silent=True) or {}
    nombre, telefono = _texto(d, "nombre_completo", 150), _texto(d, "telefono", 20)
    direccion, localidad = _texto(d, "direccion_evento", 255), _texto(d, "localidad", 120)
    referencia = _texto(d, "referencia_lugar", 255)
    tipo, obs = _texto(d, "tipo_evento", 80), _texto(d, "observaciones", 1000)
    montaje = _texto(d, "montaje", 10)
    detalle, lista_paq = d.get("items") or [], d.get("paquetes") or []
    if (not nombre or not telefono or not direccion or not localidad or not referencia
            or not d.get("fecha_evento") or not d.get("hora_inicio") or montaje not in cz.MONTAJE):
        return jsonify(error="Completa tus datos, la fecha y el horario, la ubicación del evento "
                             "(dirección, localidad y referencia) y si necesitas montaje e instalación."), 400
    if sum(ch.isdigit() for ch in telefono) < 7:
        return jsonify(error="Escribe un teléfono o WhatsApp válido."), 400
    if not isinstance(detalle, list) or not isinstance(lista_paq, list) or not (detalle or lista_paq):
        return jsonify(error="Agrega al menos un equipo o un paquete."), 400
    try:
        fecha = date.fromisoformat(str(d["fecha_evento"]))
        if fecha < date.today() - timedelta(days=1):  # tolera diferencia de zona horaria del servidor
            raise ValueError
        hora_ini, hora_fin = _hora(d.get("hora_inicio"), True), _hora(d.get("hora_fin"), False)
        pedido, paq = {}, {}
        for fila in detalle:
            i, c = int(fila["id_item"]), int(fila["cantidad"])
            if c < 1 or c > 10000:
                raise ValueError
            pedido[i] = pedido.get(i, 0) + c
        for fila in lista_paq:
            i, c = int(fila["id_paquete"]), int(fila["cantidad"])
            if c < 1 or c > 100:
                raise ValueError
            paq[i] = paq.get(i, 0) + c
    except (ValueError, TypeError, KeyError):
        return jsonify(error="La fecha, el horario o las cantidades no son válidos."), 400

    con = db.get_db()
    try:
        # psycopg2 abre la transacción solo; todo lo de abajo se confirma o se deshace junto (commit/rollback).
        # Paquetes: precio vigente y contenido. Sus equipos también consumen stock.
        info_paq, necesita = {}, dict(pedido)
        for pid, cant in paq.items():
            p = con.execute("SELECT id_paquete, nombre, precio_base FROM paquetes WHERE id_paquete = ? AND activo = 1",
                            (pid,)).fetchone()
            comp = filas(con.execute("""SELECT pd.id_item, pd.cantidad, i.nombre FROM paquete_detalles pd
                JOIN items i USING (id_item) WHERE pd.id_paquete = ? ORDER BY i.nombre""", (pid,)))
            if not p or not comp:
                con.rollback()
                return jsonify(error="Uno de los paquetes ya no está disponible."), 409
            info_paq[pid] = (p, comp)
            for x in comp:
                necesita[x["id_item"]] = necesita.get(x["id_item"], 0) + x["cantidad"] * cant
        marcas = ",".join("?" * len(necesita))

        # FOR UPDATE bloquea estas filas de items hasta el commit: dos solicitudes simultáneas
        # no leen el inventario a la vez. El stock se valida contra el inventario total;
        # la reserva por fecha (calendario) es trabajo futuro.
        inv = {f["id_item"]: f for f in con.execute(
            f"""SELECT id_item, nombre, precio_unitario,
                       GREATEST(stock_disponible - stock_danado, 0) AS libre
                FROM items
                WHERE activo = 1 AND id_item IN ({marcas})
                FOR UPDATE""", tuple(necesita)).fetchall()}
        if len(inv) != len(necesita):
            con.rollback()
            return jsonify(error="Uno o más equipos ya no están disponibles."), 409
        for i, c in necesita.items():
            if c > inv[i]["libre"]:
                con.rollback()
                return jsonify(error=f"Stock insuficiente de «{inv[i]['nombre']}» para tu selección."), 409
        cli = con.execute("SELECT id_cliente FROM clientes WHERE telefono = ? ORDER BY id_cliente LIMIT 1", (telefono,)).fetchone()
        if cli:
            id_cli = cli["id_cliente"]
            con.execute("UPDATE clientes SET nombre_completo = ? WHERE id_cliente = ?", (nombre, id_cli))
        else:
            id_cli = con.execute("INSERT INTO clientes (nombre_completo, telefono) VALUES (?, ?)", (nombre, telefono)).lastrowid
        token = secrets.token_urlsafe(16)
        id_cot = con.execute("""INSERT INTO eventos_cotizaciones
            (id_cliente, fecha_evento, direccion_evento, localidad, referencia_lugar, hora_inicio, hora_fin, montaje,
             tipo_evento, observaciones, total_estimado, token)
            VALUES (?,?,?,?,?,?,?,?,?,?,0,?)""",
                             (id_cli, fecha.isoformat(), direccion, localidad, referencia, hora_ini, hora_fin, montaje,
                              tipo, obs, token)).lastrowid
        con.executemany("INSERT INTO cotizacion_detalles VALUES (?,?,?,?)",
                        [(id_cot, i, c, inv[i]["precio_unitario"]) for i, c in pedido.items()])
        for pid, cant in paq.items():
            p, comp = info_paq[pid]
            contenido = ", ".join(f"{x['cantidad']} × {x['nombre']}" for x in comp)
            con.execute("""INSERT INTO cotizacion_paquetes (id_cotizacion, id_paquete, nombre, contenido, cantidad, precio_unitario)
                VALUES (?,?,?,?,?,?)""", (id_cot, pid, p["nombre"], contenido, cant, p["precio_base"]))
        # Transporte e instalación: se abren «por cotizar» (sin monto). No se suman hasta que el administrador los fije.
        for tipo_c, desc in cz.conceptos_iniciales(montaje):
            con.execute("INSERT INTO cotizacion_conceptos (id_cotizacion, tipo, descripcion, monto, incluido) VALUES (?,?,?,NULL,1)",
                        (id_cot, tipo_c, desc))
        con.execute("INSERT INTO historial_cotizacion (id_cotizacion, usuario, detalle) VALUES (?, 'cliente', 'Solicitud recibida desde la tienda')", (id_cot,))
        q = cz.recalcular(con, id_cot)
        con.commit()
    except psycopg2.Error:
        con.rollback()
        app.logger.exception("No se pudo guardar la cotización")
        return jsonify(error="No se pudo guardar la cotización."), 500
    t = q["totales"]
    return jsonify(id_cotizacion=id_cot, estado="pendiente", total_equipos=str(t["equipos"]),
                   total_general=str(t["general"]), completa=q["completa"], por_cotizar=cz.resumen_pendientes(q),
                   pdf_url=url_for("proforma_publica", token=token, _external=True)), 201


@app.get("/proforma/<token>.pdf")
def proforma_publica(token):
    """Descarga de la proforma con enlace privado (el token no se puede adivinar). Refleja siempre el estado actual."""
    fila = db.get_db().execute("SELECT id_cotizacion FROM eventos_cotizaciones WHERE token = ?", (token,)).fetchone()
    if not fila:
        abort(404)
    q = cz.cargar(db.get_db(), fila["id_cotizacion"])
    resp = Response(proforma.generar(q, db.config()), mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f'inline; filename="proforma-sonido-lider-{q["id_cotizacion"]}.pdf"'
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    return resp


if __name__ == "__main__":
    # HOST=0.0.0.0 permite entrar desde otros equipos de la misma red local (LAN)
    app.run(host=os.getenv("HOST", "127.0.0.1"), port=int(os.getenv("PORT", "5000")), debug=os.getenv("FLASK_DEBUG") == "1")
