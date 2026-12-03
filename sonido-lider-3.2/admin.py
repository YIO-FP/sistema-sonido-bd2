"""Panel administrativo privado (/admin): login, roles, CSRF, fotos, equipos, paquetes, cotizaciones."""
import hmac
import secrets
import psycopg2
import time
from datetime import date, timedelta
from decimal import Decimal, InvalidOperation
from functools import wraps
from urllib.parse import quote

from flask import (Blueprint, Response, abort, flash, g, redirect, render_template, request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

import cotizacion as cz
import db
import proforma
from imagenes import ImagenInvalida, procesar

admin_bp = Blueprint("admin", __name__, url_prefix="/admin")

ESTADOS = {"pendiente": "Nueva", "en_revision": "En revisión", "cotizada": "Cotizada",
           "aprobada": "Aprobada", "rechazada": "Rechazada", "finalizada": "Finalizada"}
HASH_FALSO = generate_password_hash("sin-usuario")  # iguala el tiempo de respuesta si el usuario no existe
MAX_INTENTOS, VENTANA = 5, 15 * 60
SQL_PENDIENTES = """(SELECT COUNT(*) FROM cotizacion_conceptos k WHERE k.id_cotizacion = c.id_cotizacion
    AND k.incluido = 1 AND k.monto IS NULL)"""


# ------------------------------------------------------------------ seguridad
def csrf_token():
    if "csrf" not in session:
        session["csrf"] = secrets.token_hex(16)
    return session["csrf"]


@admin_bp.app_context_processor
def _ctx():
    return dict(csrf_token=csrf_token, ESTADOS=ESTADOS)


@admin_bp.before_request
def _proteger():
    g.usuario = None
    if request.method == "POST":
        enviado = request.form.get("csrf", "")
        if not hmac.compare_digest(enviado, session.get("csrf", "x")):
            abort(400, "Sesión expirada. Recarga la página e inténtalo de nuevo.")
    publica = request.endpoint in ("admin.login",)
    if not publica:
        if not session.get("uid"):
            return redirect(url_for("admin.login", next=request.path))
        g.usuario = db.get_db().execute(
            "SELECT id_usuario, usuario, rol FROM usuarios WHERE id_usuario = ? AND activo = 1",
            (session["uid"],)).fetchone()
        if not g.usuario:
            session.clear()
            return redirect(url_for("admin.login"))


@admin_bp.after_request
def _cabeceras(resp):
    resp.headers["Cache-Control"] = "no-store"
    resp.headers["X-Robots-Tag"] = "noindex, nofollow"
    if request.endpoint == "admin.cotizacion_pdf":
        return resp
    resp.headers["Content-Security-Policy"] = (
        "default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline' https://fonts.googleapis.com; "
        "font-src https://fonts.gstatic.com; script-src 'self'; form-action 'self'; frame-ancestors 'none'")
    return resp


def solo_admin(fn):
    @wraps(fn)
    def envoltura(*a, **k):
        if g.usuario["rol"] != "admin":
            abort(403)
        return fn(*a, **k)
    return envoltura


@admin_bp.errorhandler(400)
@admin_bp.errorhandler(403)
def _err(e):
    if g.get("usuario"):
        return render_template("admin/error.html", mensaje=e.description, codigo=e.code), e.code
    from markupsafe import escape  # sin sesión: página mínima, sin menú
    return (f'<!doctype html><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">'
            f'<body style="font-family:sans-serif;background:#07040d;color:#f3eefc;padding:32px"><h1>No se pudo completar</h1>'
            f'<p>{escape(e.description)}</p><p><a style="color:#ff6fbf" href="{url_for("admin.login")}">Ir a ingresar</a></p>', e.code)


# ------------------------------------------------------------------ utilidades
def dinero(texto, defecto=None):
    try:
        v = Decimal(str(texto).strip().replace(",", "."))
        if v < 0:
            raise InvalidOperation
        return float(v.quantize(Decimal("0.01")))
    except (InvalidOperation, ValueError):
        return defecto


def entero(texto, minimo=0, defecto=None):
    try:
        v = int(str(texto).strip())
        return v if v >= minimo else defecto
    except ValueError:
        return defecto


def guardar_imagen(archivo):
    """Procesa un archivo subido y devuelve id_imagen, o None si no se envió nada."""
    if not archivo or not archivo.filename:
        return None
    try:
        grande, mini, ancho, alto = procesar(archivo.read())
    except ImagenInvalida as e:
        flash(f"{archivo.filename}: {e}", "error")
        return None
    return db.get_db().execute("INSERT INTO imagenes (datos, miniatura, ancho, alto) VALUES (?,?,?,?)",
                               (grande, mini, ancho, alto)).lastrowid


def limpiar_imagenes():
    db.get_db().execute("""DELETE FROM imagenes WHERE id_imagen NOT IN (
        SELECT id_imagen FROM galeria UNION SELECT id_imagen FROM items WHERE id_imagen IS NOT NULL
        UNION SELECT id_imagen FROM paquetes WHERE id_imagen IS NOT NULL)""")


def volver(destino, **kw):
    return redirect(url_for(destino, **kw))


# ------------------------------------------------------------------ acceso
@admin_bp.route("/login", methods=["GET", "POST"])
def login():
    con = db.get_db()
    if request.method == "POST":
        ip = request.remote_addr or "?"
        ahora = time.time()
        con.execute("DELETE FROM intentos_login WHERE fecha < ?", (ahora - VENTANA,))
        fallos = con.execute("SELECT COUNT(*) FROM intentos_login WHERE ip = ?", (ip,)).fetchone()[0]
        if fallos >= MAX_INTENTOS:
            con.commit()
            flash("Demasiados intentos. Espera 15 minutos.", "error")
            return render_template("admin/login.html"), 429
        u = con.execute("SELECT * FROM usuarios WHERE usuario = ? AND activo = 1",
                        (request.form.get("usuario", "").strip().lower(),)).fetchone()
        ok = check_password_hash(u["clave_hash"] if u else HASH_FALSO, request.form.get("clave", ""))
        if u and ok:
            con.execute("DELETE FROM intentos_login WHERE ip = ?", (ip,))
            con.commit()
            session.clear()
            session["uid"] = u["id_usuario"]
            session.permanent = True
            destino = request.args.get("next", "")
            return redirect(destino if destino.startswith("/admin") and not destino.startswith("//") else url_for("admin.inicio"))
        con.execute("INSERT INTO intentos_login (ip, fecha) VALUES (?, ?)", (ip, ahora))
        con.commit()
        flash("Usuario o contraseña incorrectos.", "error")
    return render_template("admin/login.html")


@admin_bp.post("/salir")
def salir():
    session.clear()
    return volver("admin.login")


# ------------------------------------------------------------------ dashboard
@admin_bp.get("/")
def inicio():
    con = db.get_db()
    hoy = date.today().isoformat()
    n = lambda sql, *p: con.execute(sql, p).fetchone()[0]
    datos = dict(
        total=n("SELECT COUNT(*) FROM eventos_cotizaciones"),
        nuevas=n("SELECT COUNT(*) FROM eventos_cotizaciones WHERE estado = 'pendiente'"),
        reservas=n("SELECT COUNT(*) FROM eventos_cotizaciones WHERE estado = 'aprobada' AND fecha_evento >= ?", hoy),
        equipos=n("SELECT COUNT(*) FROM items WHERE activo = 1"),
       unidades=n("SELECT COALESCE(SUM(GREATEST(stock_disponible - stock_danado, 0)),0) FROM items WHERE activo = 1"),
        danados=n("SELECT COALESCE(SUM(stock_danado),0) FROM items"),
        fotos=n("SELECT COUNT(*) FROM galeria WHERE activa = 1"),
    )
    proximos = con.execute("""SELECT c.id_cotizacion, c.fecha_evento, c.direccion_evento, c.tipo_evento, cl.nombre_completo
        FROM eventos_cotizaciones c JOIN clientes cl USING (id_cliente)
        WHERE c.estado = 'aprobada' AND c.fecha_evento >= ? ORDER BY c.fecha_evento LIMIT 6""", (hoy,)).fetchall()
    recientes = con.execute(f"""SELECT c.id_cotizacion, c.fecha_solicitud, c.estado, c.total_estimado, cl.nombre_completo,
        {SQL_PENDIENTES} AS pendientes
        FROM eventos_cotizaciones c JOIN clientes cl USING (id_cliente) ORDER BY c.id_cotizacion DESC LIMIT 6""").fetchall()
    return render_template("admin/inicio.html", d=datos, proximos=proximos, recientes=recientes, pag="inicio")


# ------------------------------------------------------------------ fotos
@admin_bp.get("/fotos")
def fotos():
    lista = db.get_db().execute("""SELECT g.*, i.ancho, i.alto FROM galeria g JOIN imagenes i USING (id_imagen)
        ORDER BY g.orden, g.id_foto""").fetchall()
    return render_template("admin/fotos.html", fotos=lista, pag="fotos")


@admin_bp.post("/fotos/subir")
def fotos_subir():
    con = db.get_db()
    orden = con.execute("SELECT COALESCE(MAX(orden),0) FROM galeria").fetchone()[0]
    subidas = 0
    for archivo in request.files.getlist("fotos"):
        id_img = guardar_imagen(archivo)
        if id_img:
            orden += 1
            titulo = request.form.get("titulo", "").strip()[:100]
            con.execute("INSERT INTO galeria (id_imagen, titulo, orden) VALUES (?,?,?)", (id_img, titulo, orden))
            subidas += 1
    con.commit()
    if subidas:
        flash(f"{subidas} foto(s) publicadas en la galería.", "ok")
    return volver("admin.fotos")


@admin_bp.post("/fotos/<int:id_foto>/guardar")
def fotos_guardar(id_foto):
    con = db.get_db()
    con.execute("UPDATE galeria SET titulo = ?, descripcion = ?, activa = ? WHERE id_foto = ?",
                (request.form.get("titulo", "").strip()[:100], request.form.get("descripcion", "").strip()[:300],
                 1 if request.form.get("activa") else 0, id_foto))
    con.commit()
    flash("Foto actualizada.", "ok")
    return volver("admin.fotos")


@admin_bp.post("/fotos/<int:id_foto>/mover")
def fotos_mover(id_foto):
    con = db.get_db()
    ids = [f["id_foto"] for f in con.execute("SELECT id_foto FROM galeria ORDER BY orden, id_foto")]
    if id_foto in ids:
        i = ids.index(id_foto)
        j = i - 1 if request.form.get("dir") == "arriba" else i + 1
        if 0 <= j < len(ids):
            ids[i], ids[j] = ids[j], ids[i]
        con.executemany("UPDATE galeria SET orden = ? WHERE id_foto = ?", [(k + 1, v) for k, v in enumerate(ids)])
        con.commit()
    return volver("admin.fotos")


@admin_bp.post("/fotos/<int:id_foto>/eliminar")
def fotos_eliminar(id_foto):
    con = db.get_db()
    con.execute("DELETE FROM galeria WHERE id_foto = ?", (id_foto,))
    limpiar_imagenes()
    con.commit()
    flash("Foto eliminada.", "ok")
    return volver("admin.fotos")


# ------------------------------------------------------------------ equipos
@admin_bp.get("/equipos")
def equipos():
    con = db.get_db()
    cats = con.execute("SELECT * FROM categorias ORDER BY id_categoria").fetchall()
    items = con.execute("""SELECT i.*, c.nombre AS categoria FROM items i JOIN categorias c USING (id_categoria)
        ORDER BY c.id_categoria, i.nombre""").fetchall()
    return render_template("admin/equipos.html", cats=cats, items=items, pag="equipos")


def _leer_equipo():
    f = request.form
    nombre = f.get("nombre", "").strip()[:120]
    precio = dinero(f.get("precio_unitario"))
    stock = entero(f.get("stock_disponible"))
    danado = entero(f.get("stock_danado", "0"))
    cat = entero(f.get("id_categoria"), 1)
    if not nombre or precio is None or stock is None or danado is None or cat is None:
        flash("Revisa nombre, precio, cantidades y categoría.", "error")
        return None
    if danado > stock:
        flash("Los equipos dañados no pueden superar la cantidad total.", "error")
        return None
    return dict(nombre=nombre, descripcion=f.get("descripcion", "").strip()[:500], precio=precio,
                stock=stock, danado=danado, cat=cat, activo=1 if f.get("activo") else 0)


@admin_bp.post("/equipos/nuevo")
def equipos_nuevo():
    e = _leer_equipo()
    if e:
        con = db.get_db()
        img = guardar_imagen(request.files.get("foto"))
        con.execute("""INSERT INTO items (id_categoria, nombre, descripcion, precio_unitario, stock_disponible,
            stock_danado, activo, id_imagen) VALUES (?,?,?,?,?,?,?,?)""",
                    (e["cat"], e["nombre"], e["descripcion"], e["precio"], e["stock"], e["danado"], e["activo"], img))
        con.commit()
        flash("Equipo registrado.", "ok")
    return volver("admin.equipos")


@admin_bp.post("/equipos/<int:id_item>/guardar")
def equipos_guardar(id_item):
    e = _leer_equipo()
    if e:
        con = db.get_db()
        img = guardar_imagen(request.files.get("foto"))
        con.execute("""UPDATE items SET id_categoria=?, nombre=?, descripcion=?, precio_unitario=?, stock_disponible=?,
            stock_danado=?, activo=?, id_imagen=COALESCE(?, id_imagen) WHERE id_item=?""",
                    (e["cat"], e["nombre"], e["descripcion"], e["precio"], e["stock"], e["danado"], e["activo"], img, id_item))
        if request.form.get("quitar_foto") and not img:
            con.execute("UPDATE items SET id_imagen = NULL WHERE id_item = ?", (id_item,))
        limpiar_imagenes()
        con.commit()
        flash("Equipo guardado.", "ok")
    return volver("admin.equipos")


@admin_bp.post("/equipos/<int:id_item>/eliminar")
def equipos_eliminar(id_item):
    con = db.get_db()
    usado = con.execute("""SELECT (SELECT COUNT(*) FROM cotizacion_detalles WHERE id_item = ?) +
        (SELECT COUNT(*) FROM paquete_detalles WHERE id_item = ?)""", (id_item, id_item)).fetchone()[0]
    if usado:
        con.execute("UPDATE items SET activo = 0 WHERE id_item = ?", (id_item,))
        flash("El equipo está en paquetes o cotizaciones, así que se ocultó en lugar de borrarse.", "ok")
    else:
        con.execute("DELETE FROM items WHERE id_item = ?", (id_item,))
        limpiar_imagenes()
        flash("Equipo eliminado.", "ok")
    con.commit()
    return volver("admin.equipos")


@admin_bp.get("/categorias")
def categorias():
    con = db.get_db()
    lista = con.execute("""SELECT c.id_categoria, c.nombre, COUNT(i.id_item) AS equipos
        FROM categorias c LEFT JOIN items i ON i.id_categoria = c.id_categoria
        GROUP BY c.id_categoria, c.nombre ORDER BY c.nombre""").fetchall()
    return render_template("admin/categorias.html", categorias=lista, pag="categorias")


@admin_bp.post("/categorias/nueva")
@solo_admin
def categorias_nueva():
    nombre = request.form.get("nombre", "").strip()[:60]
    if not nombre:
        flash("Escribe el nombre de la categoría.", "error")
        return volver("admin.categorias")
    try:
        db.get_db().execute("INSERT INTO categorias (nombre) VALUES (?)", (nombre,))
        db.get_db().commit()
        flash("Categoría creada.", "ok")
    except psycopg2.IntegrityError:
        db.get_db().rollback()
        flash("Ya existe una categoría con ese nombre.", "error")
    return volver("admin.categorias")


@admin_bp.post("/categorias/<int:id_categoria>/guardar")
@solo_admin
def categorias_guardar(id_categoria):
    nombre = request.form.get("nombre", "").strip()[:60]
    if not nombre:
        flash("El nombre no puede estar vacío.", "error")
        return volver("admin.categorias")
    try:
        cur = db.get_db().execute("UPDATE categorias SET nombre = ? WHERE id_categoria = ?",
                                  (nombre, id_categoria))
        if cur.rowcount == 0:
            abort(404)
        db.get_db().commit()
        flash("Categoría actualizada.", "ok")
    except psycopg2.IntegrityError:
        db.get_db().rollback()
        flash("Ya existe otra categoría con ese nombre.", "error")
    return volver("admin.categorias")


@admin_bp.post("/categorias/<int:id_categoria>/eliminar")
@solo_admin
def categorias_eliminar(id_categoria):
    con = db.get_db()
    cantidad = con.execute("SELECT COUNT(*) FROM items WHERE id_categoria = ?", (id_categoria,)).fetchone()[0]
    if cantidad:
        flash(f"No se puede eliminar: esta categoría tiene {cantidad} equipo(s) asociado(s). Reasigna esos equipos primero.", "error")
        return volver("admin.categorias")
    cur = con.execute("DELETE FROM categorias WHERE id_categoria = ?", (id_categoria,))
    if cur.rowcount == 0:
        abort(404)
    con.commit()
    flash("Categoría eliminada.", "ok")
    return volver("admin.categorias")


@admin_bp.get("/buscar")
def buscar():
    q = request.args.get("q", "").strip()[:100]
    resultados = []
    if q:
        patron = f"%{q}%"
        con = db.get_db()
        consultas = [
            ("Equipo", "SELECT id_item AS id, nombre AS titulo, 'Equipo' AS tipo, COALESCE(descripcion,'') AS detalle, '/admin/equipos' AS enlace FROM items WHERE nombre ILIKE ? OR COALESCE(descripcion,'') ILIKE ? ORDER BY nombre LIMIT 30", (patron, patron)),
            ("Categoría", "SELECT id_categoria AS id, nombre AS titulo, 'Categoría' AS tipo, '' AS detalle, '/admin/categorias' AS enlace FROM categorias WHERE nombre ILIKE ? ORDER BY nombre LIMIT 30", (patron,)),
            ("Paquete", "SELECT id_paquete AS id, nombre AS titulo, 'Paquete' AS tipo, COALESCE(descripcion,'') AS detalle, '/admin/paquetes' AS enlace FROM paquetes WHERE nombre ILIKE ? OR COALESCE(descripcion,'') ILIKE ? ORDER BY nombre LIMIT 30", (patron, patron)),
            ("Cliente", "SELECT id_cliente AS id, nombre_completo AS titulo, 'Cliente' AS tipo, COALESCE(telefono,'') AS detalle, '/admin/cotizaciones' AS enlace FROM clientes WHERE nombre_completo ILIKE ? OR telefono ILIKE ? ORDER BY nombre_completo LIMIT 30", (patron, patron)),
            ("Cotización", "SELECT c.id_cotizacion AS id, ('Solicitud #' || c.id_cotizacion::text) AS titulo, 'Cotización' AS tipo, COALESCE(cl.nombre_completo,'') || ' · ' || COALESCE(c.estado,'') AS detalle, '/admin/cotizaciones/' || c.id_cotizacion::text AS enlace FROM eventos_cotizaciones c JOIN clientes cl ON cl.id_cliente = c.id_cliente WHERE cl.nombre_completo ILIKE ? OR COALESCE(c.estado,'') ILIKE ? ORDER BY c.id_cotizacion DESC LIMIT 30", (patron, patron)),
        ]
        for _, sql, params in consultas:
            try:
                resultados.extend(con.execute(sql, params).fetchall())
            except Exception:
                # No interrumpir la búsqueda completa si una tabla/campo opcional no está disponible.
                con.rollback()
        if g.usuario["rol"] == "admin":
            try:
                resultados.extend(con.execute("""SELECT u.id_usuario AS id, u.usuario AS titulo,
                    'Usuario' AS tipo, u.rol AS detalle, '/admin/usuarios' AS enlace
                    FROM usuarios u WHERE u.usuario ILIKE ? ORDER BY u.usuario LIMIT 20""", (patron,)).fetchall())
            except Exception:
                con.rollback()
    return render_template("admin/buscar.html", q=q, resultados=resultados, pag="buscar")


# ------------------------------------------------------------------ paquetes
@admin_bp.get("/paquetes")
def paquetes():
    lista = db.get_db().execute("""SELECT p.*, (SELECT COUNT(*) FROM paquete_detalles WHERE id_paquete = p.id_paquete) AS n
        FROM paquetes p ORDER BY id_paquete""").fetchall()
    return render_template("admin/paquetes.html", paquetes=lista, pag="paquetes")


@admin_bp.post("/paquetes/nuevo")
def paquetes_nuevo():
    nombre = request.form.get("nombre", "").strip()[:100]
    if not nombre:
        flash("Escribe el nombre del paquete.", "error")
        return volver("admin.paquetes")
    con = db.get_db()
    pid = con.execute("INSERT INTO paquetes (nombre, activo) VALUES (?, 0)", (nombre,)).lastrowid
    con.commit()
    flash("Paquete creado (oculto hasta que lo actives). Agrega sus equipos.", "ok")
    return volver("admin.paquete", id_paquete=pid)


@admin_bp.get("/paquetes/<int:id_paquete>")
def paquete(id_paquete):
    con = db.get_db()
    p = con.execute("SELECT * FROM paquetes WHERE id_paquete = ?", (id_paquete,)).fetchone() or abort(404)
    det = con.execute("""SELECT pd.cantidad, i.id_item, i.nombre, i.precio_unitario FROM paquete_detalles pd
        JOIN items i USING (id_item) WHERE pd.id_paquete = ? ORDER BY i.nombre""", (id_paquete,)).fetchall()
    libres = con.execute("""SELECT id_item, nombre FROM items WHERE activo = 1 AND id_item NOT IN
        (SELECT id_item FROM paquete_detalles WHERE id_paquete = ?) ORDER BY nombre""", (id_paquete,)).fetchall()
    suma = sum(Decimal(str(d["precio_unitario"])) * d["cantidad"] for d in det)
    return render_template("admin/paquete.html", p=p, det=det, libres=libres, suma=suma, pag="paquetes")


@admin_bp.post("/paquetes/<int:id_paquete>/guardar")
def paquete_guardar(id_paquete):
    f = request.form
    precio = dinero(f.get("precio_base"))
    nombre = f.get("nombre", "").strip()[:100]
    if precio is None or not nombre:
        flash("Revisa el nombre y el precio.", "error")
        return volver("admin.paquete", id_paquete=id_paquete)
    con = db.get_db()
    img = guardar_imagen(request.files.get("foto"))
    con.execute("UPDATE paquetes SET nombre=?, descripcion=?, precio_base=?, activo=?, id_imagen=COALESCE(?, id_imagen) WHERE id_paquete=?",
                (nombre, f.get("descripcion", "").strip()[:600], precio, 1 if f.get("activo") else 0, img, id_paquete))
    for clave, valor in f.items():  # cantidades: cant_<id_item>
        if clave.startswith("cant_"):
            c = entero(valor, 0)
            idi = entero(clave[5:], 1)
            if c is None or idi is None:
                continue
            if c == 0:
                con.execute("DELETE FROM paquete_detalles WHERE id_paquete=? AND id_item=?", (id_paquete, idi))
            else:
                con.execute("UPDATE paquete_detalles SET cantidad=? WHERE id_paquete=? AND id_item=?", (c, id_paquete, idi))
    nuevo, cant = entero(f.get("nuevo_item", ""), 1), entero(f.get("nueva_cantidad", "1"), 1)
    if nuevo and cant:
        con.execute("""INSERT INTO paquete_detalles (id_paquete, id_item, cantidad) VALUES (?,?,?)
            ON CONFLICT (id_paquete, id_item) DO UPDATE SET cantidad = EXCLUDED.cantidad""", (id_paquete, nuevo, cant))
    limpiar_imagenes()
    con.commit()
    flash("Paquete guardado.", "ok")
    return volver("admin.paquete", id_paquete=id_paquete)


@admin_bp.post("/paquetes/<int:id_paquete>/eliminar")
def paquete_eliminar(id_paquete):
    con = db.get_db()
    con.execute("DELETE FROM paquetes WHERE id_paquete = ?", (id_paquete,))
    limpiar_imagenes()
    con.commit()
    flash("Paquete eliminado.", "ok")
    return volver("admin.paquetes")


# ------------------------------------------------------------------ cotizaciones
@admin_bp.get("/cotizaciones")
def cotizaciones():
    estado = request.args.get("estado", "")
    sql = f"""SELECT c.*, cl.nombre_completo, cl.telefono, {SQL_PENDIENTES} AS pendientes
        FROM eventos_cotizaciones c JOIN clientes cl USING (id_cliente)"""
    args = ()
    if estado in ESTADOS:
        sql += " WHERE c.estado = ?"
        args = (estado,)
    lista = db.get_db().execute(sql + " ORDER BY c.id_cotizacion DESC LIMIT 300", args).fetchall()
    return render_template("admin/cotizaciones.html", lista=lista, estado=estado, pag="cotizaciones")


def _enlace_proforma(c):
    return url_for("proforma_publica", token=c["token"], _external=True) if c.get("token") else ""


@admin_bp.get("/cotizaciones/<int:id_cot>")
def cotizacion(id_cot):
    con = db.get_db()
    c = cz.cargar(con, id_cot) or abort(404)
    hist = con.execute("SELECT * FROM historial_cotizacion WHERE id_cotizacion = ? ORDER BY id DESC", (id_cot,)).fetchall()
    tarifas = con.execute("SELECT * FROM tarifas WHERE activa = 1 ORDER BY tipo, km_desde, nombre").fetchall()
    servicios = con.execute("SELECT * FROM servicios_adicionales WHERE activo = 1 ORDER BY nombre").fetchall()
    tel = "".join(ch for ch in c["telefono"] if ch.isdigit())
    tel = tel if len(tel) > 8 else "591" + tel  # móviles de Bolivia: anteponer código de país
    enlace = _enlace_proforma(c)
    if c["completa"]:
        msg = (f"Hola {c['nombre_completo']}, te enviamos la proforma #{id_cot} de Sonido Líder para el {c['fecha_evento']}. "
               f"Total general cotizado: {proforma.bs(c['totales']['general'])}.")
    else:
        msg = (f"Hola {c['nombre_completo']}, te escribimos de Sonido Líder por tu solicitud #{id_cot} para el {c['fecha_evento']}. "
               f"Estamos calculando {cz.resumen_pendientes(c)} según la ubicación de tu evento y te avisamos el costo.")
    if enlace:
        msg += f" Puedes ver tu proforma en PDF aquí: {enlace}"
    return render_template("admin/cotizacion.html", c=c,
                           hist=hist, tarifas=tarifas, servicios=servicios, TIPOS=cz.TIPOS, MONTAJE=cz.MONTAJE,
                           bs=proforma.bs, enlace=enlace, pendientes_txt=cz.resumen_pendientes(c), pag="cotizaciones",
                           wa=f"https://wa.me/{tel}?text={quote(msg)}")


@admin_bp.get("/cotizaciones/<int:id_cot>/proforma.pdf")
def cotizacion_pdf(id_cot):
    """Vista previa de la proforma tal como la verá el cliente (con los costos confirmados hasta ahora)."""
    q = cz.cargar(db.get_db(), id_cot) or abort(404)
    resp = Response(proforma.generar(q, db.config()), mimetype="application/pdf")
    resp.headers["Content-Disposition"] = f'inline; filename="proforma-sonido-lider-{id_cot}.pdf"'
    return resp


def _historial(con, id_cot, texto):
    con.execute("INSERT INTO historial_cotizacion (id_cotizacion, usuario, detalle) VALUES (?,?,?)",
                (id_cot, g.usuario["usuario"], texto))


def _cambiar_estado(con, id_cot, estado, texto):
    """Procedimiento almacenado: cambia el estado y registra el historial en la misma transacción.
    El trigger trg_validar_estado rechaza «cotizada»/«aprobada» si quedan costos por cotizar."""
    con.execute("CALL sp_cambiar_estado(?, ?, ?, ?)", (id_cot, estado, g.usuario["usuario"], texto))


def _fmt_monto(m):
    return "por cotizar" if m is None else f"Bs {float(m):.2f}"


def _revisar_cierre(con, id_cot):
    """Recalcula el total y, si quedó algún costo pendiente, reabre una cotización que figuraba como cerrada."""
    q = cz.recalcular(con, id_cot)
    if q["pendientes"] and q["estado"] in ("cotizada", "aprobada"):
        _cambiar_estado(con, id_cot, "en_revision",
                        "Estado: vuelve a «En revisión» porque hay costos pendientes de confirmar")
        flash("Hay costos por cotizar: la cotización volvió a «En revisión» y no es un precio final.", "error")
    return q


def _guardar_monto(texto):
    """Devuelve (ok, valor). Vacío = «por cotizar» (None); 0 = sin costo adicional."""
    texto = (texto or "").strip()
    if not texto:
        return True, None
    v = dinero(texto)
    return (v is not None), v


@admin_bp.post("/cotizaciones/<int:id_cot>/conceptos/guardar")
def conceptos_guardar(id_cot):
    con = db.get_db()
    con.execute("SELECT 1 FROM eventos_cotizaciones WHERE id_cotizacion = ?", (id_cot,)).fetchone() or abort(404)
    actuales = con.execute("SELECT * FROM cotizacion_conceptos WHERE id_cotizacion = ?", (id_cot,)).fetchall()
    cambios = []
    for k in actuales:
        i = k["id_concepto"]
        desc = request.form.get(f"desc_{i}", "").strip()[:200]
        ok, monto = _guardar_monto(request.form.get(f"monto_{i}"))
        if not desc or not ok:
            flash("Revisa las descripciones y los montos (usa números, por ejemplo 150 o 150,50).", "error")
            return volver("admin.cotizacion", id_cot=id_cot)
        nota = request.form.get(f"nota_{i}", "").strip()[:300]
        inc = 1 if request.form.get(f"inc_{i}") else 0
        con.execute("UPDATE cotizacion_conceptos SET descripcion=?, monto=?, nota=?, incluido=? WHERE id_concepto=?",
                    (desc, monto, nota, inc, i))
        antes = (k["monto"] if k["monto"] is None else round(float(k["monto"]), 2), k["incluido"], k["nota"])
        if antes != (monto, inc, nota):
            estado = "incluido" if inc else "excluido"
            cambios.append(f"{cz.TIPOS[k['tipo']]}: {_fmt_monto(monto)} ({estado})")
    for texto in cambios:
        _historial(con, id_cot, texto)
    _revisar_cierre(con, id_cot)
    con.commit()
    flash("Costos actualizados. Revisa el total antes de enviar la proforma.", "ok")
    return volver("admin.cotizacion", id_cot=id_cot)


@admin_bp.post("/cotizaciones/<int:id_cot>/conceptos/agregar")
def conceptos_agregar(id_cot):
    con = db.get_db()
    con.execute("SELECT 1 FROM eventos_cotizaciones WHERE id_cotizacion = ?", (id_cot,)).fetchone() or abort(404)
    origen = request.form.get("origen", "")
    if origen:  # tarifa o servicio registrado: t:<id> / s:<id>
        clase, _, ident = origen.partition(":")
        idn = entero(ident, 1)
        if clase == "t" and idn:
            r = con.execute("SELECT * FROM tarifas WHERE id_tarifa = ? AND activa = 1", (idn,)).fetchone()
            tipo, desc, monto = (r["tipo"], r["nombre"], r["monto"]) if r else (None, None, None)
        elif clase == "s" and idn:
            r = con.execute("SELECT * FROM servicios_adicionales WHERE id_servicio = ? AND activo = 1", (idn,)).fetchone()
            tipo, desc, monto = ("otro", r["nombre"], r["precio"]) if r else (None, None, None)
        else:
            r = tipo = desc = monto = None
        if not r:
            flash("Esa tarifa o servicio ya no está disponible.", "error")
            return volver("admin.cotizacion", id_cot=id_cot)
        nota = ""
    else:
        tipo = request.form.get("tipo", "")
        desc = request.form.get("descripcion", "").strip()[:200]
        ok, monto = _guardar_monto(request.form.get("monto"))
        nota = request.form.get("nota", "").strip()[:300]
        if tipo not in cz.TIPOS or not desc or not ok:
            flash("Elige el tipo, escribe la descripción y revisa el monto.", "error")
            return volver("admin.cotizacion", id_cot=id_cot)
    con.execute("INSERT INTO cotizacion_conceptos (id_cotizacion, tipo, descripcion, monto, incluido, nota) VALUES (?,?,?,?,1,?)",
                (id_cot, tipo, desc, monto, nota))
    _historial(con, id_cot, f"Concepto agregado · {cz.TIPOS[tipo]}: {desc} ({_fmt_monto(monto)})")
    _revisar_cierre(con, id_cot)
    con.commit()
    flash("Concepto agregado.", "ok")
    return volver("admin.cotizacion", id_cot=id_cot)


@admin_bp.post("/cotizaciones/<int:id_cot>/conceptos/<int:id_concepto>/eliminar")
def conceptos_eliminar(id_cot, id_concepto):
    con = db.get_db()
    k = con.execute("SELECT * FROM cotizacion_conceptos WHERE id_concepto = ? AND id_cotizacion = ?",
                    (id_concepto, id_cot)).fetchone() or abort(404)
    con.execute("DELETE FROM cotizacion_conceptos WHERE id_concepto = ?", (id_concepto,))
    _historial(con, id_cot, f"Concepto eliminado · {cz.TIPOS[k['tipo']]}: {k['descripcion']}")
    _revisar_cierre(con, id_cot)
    con.commit()
    flash("Concepto eliminado.", "ok")
    return volver("admin.cotizacion", id_cot=id_cot)


@admin_bp.post("/cotizaciones/<int:id_cot>/guardar")
def cotizacion_guardar(id_cot):
    con = db.get_db()
    c = con.execute("SELECT estado FROM eventos_cotizaciones WHERE id_cotizacion = ?", (id_cot,)).fetchone() or abort(404)
    estado = request.form.get("estado", "")
    if estado not in ESTADOS:
        flash("Revisa el estado.", "error")
        return volver("admin.cotizacion", id_cot=id_cot)
    if estado in ("cotizada", "aprobada") and cz.contar_pendientes(con, id_cot):
        flash("No se puede marcar como «Cotizada» o «Aprobada» mientras haya costos por cotizar. "
              "Registra el monto (o excluye el concepto) y vuelve a intentarlo.", "error")
        return volver("admin.cotizacion", id_cot=id_cot)
    if estado != c["estado"]:
        _cambiar_estado(con, id_cot, estado, f"Estado: {ESTADOS[c['estado']]} → {ESTADOS[estado]}")
    con.execute("UPDATE eventos_cotizaciones SET notas_admin=? WHERE id_cotizacion=?",
                (request.form.get("notas_admin", "").strip()[:2000], id_cot))
    if request.form.get("nota", "").strip():
        _historial(con, id_cot, "Nota: " + request.form["nota"].strip()[:500])
    con.commit()
    flash("Cotización actualizada.", "ok")
    return volver("admin.cotizacion", id_cot=id_cot)


# ------------------------------------------------------------------ tarifas y servicios adicionales
@admin_bp.get("/tarifas")
def tarifas():
    con = db.get_db()
    return render_template("admin/tarifas.html", pag="tarifas", TIPOS=cz.TIPOS,
                           tarifas=con.execute("SELECT * FROM tarifas ORDER BY tipo, km_desde, nombre").fetchall(),
                           servicios=con.execute("SELECT * FROM servicios_adicionales ORDER BY nombre").fetchall())


def _km(texto):
    texto = (texto or "").strip()
    if not texto:
        return True, None
    v = dinero(texto)
    return (v is not None), v


@admin_bp.post("/tarifas/guardar")
def tarifas_guardar():
    f, con = request.form, db.get_db()
    ident = entero(f.get("id_tarifa", ""), 1)
    tipo, nombre, monto = f.get("tipo", ""), f.get("nombre", "").strip()[:120], dinero(f.get("monto"))
    ok1, desde = _km(f.get("km_desde"))
    ok2, hasta = _km(f.get("km_hasta"))
    if tipo not in ("transporte", "instalacion") or not nombre or monto is None or not (ok1 and ok2):
        flash("Revisa el tipo, el nombre, el monto y los kilómetros.", "error")
        return volver("admin.tarifas")
    if desde is not None and hasta is not None and hasta < desde:
        flash("«Hasta km» no puede ser menor que «Desde km».", "error")
        return volver("admin.tarifas")
    activa = 1 if f.get("activa") else 0
    if ident:
        con.execute("UPDATE tarifas SET tipo=?, nombre=?, km_desde=?, km_hasta=?, monto=?, activa=? WHERE id_tarifa=?",
                    (tipo, nombre, desde, hasta, monto, activa, ident))
    else:
        con.execute("INSERT INTO tarifas (tipo, nombre, km_desde, km_hasta, monto, activa) VALUES (?,?,?,?,?,?)",
                    (tipo, nombre, desde, hasta, monto, 1))
    con.commit()
    flash("Tarifa guardada.", "ok")
    return volver("admin.tarifas")


@admin_bp.post("/tarifas/<int:ident>/eliminar")
def tarifas_eliminar(ident):
    db.get_db().execute("DELETE FROM tarifas WHERE id_tarifa = ?", (ident,))
    db.get_db().commit()
    flash("Tarifa eliminada.", "ok")
    return volver("admin.tarifas")


@admin_bp.post("/servicios/guardar")
def servicios_guardar():
    f, con = request.form, db.get_db()
    ident = entero(f.get("id_servicio", ""), 1)
    nombre, precio = f.get("nombre", "").strip()[:120], dinero(f.get("precio"))
    if not nombre or precio is None:
        flash("Escribe el nombre y un precio válido.", "error")
        return volver("admin.tarifas")
    desc, activo = f.get("descripcion", "").strip()[:300], 1 if f.get("activo") else 0
    if ident:
        con.execute("UPDATE servicios_adicionales SET nombre=?, descripcion=?, precio=?, activo=? WHERE id_servicio=?",
                    (nombre, desc, precio, activo, ident))
    else:
        con.execute("INSERT INTO servicios_adicionales (nombre, descripcion, precio, activo) VALUES (?,?,?,1)",
                    (nombre, desc, precio))
    con.commit()
    flash("Servicio guardado.", "ok")
    return volver("admin.tarifas")


@admin_bp.post("/servicios/<int:ident>/eliminar")
def servicios_eliminar(ident):
    db.get_db().execute("DELETE FROM servicios_adicionales WHERE id_servicio = ?", (ident,))
    db.get_db().commit()
    flash("Servicio eliminado.", "ok")
    return volver("admin.tarifas")


# ------------------------------------------------------------------ ajustes y usuarios (solo admin)
@admin_bp.route("/ajustes", methods=["GET", "POST"])
@solo_admin
def ajustes():
    con = db.get_db()
    if request.method == "POST":
        for clave in db.CONFIG_INICIAL:
            valor = request.form.get(clave, "").strip()[:200]
            if clave in ("facebook", "instagram") and valor and not valor.startswith("https://"):
                flash(f"El enlace de {clave} debe empezar con https://", "error")
                return volver("admin.ajustes")
            if clave == "whatsapp":
                valor = "".join(ch for ch in valor if ch.isdigit())
            con.execute("INSERT INTO configuracion (clave, valor) VALUES (?,?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (clave, valor))
        con.commit()
        flash("Datos de contacto guardados.", "ok")
        return volver("admin.ajustes")
    return render_template("admin/ajustes.html", cfg=db.config(), pag="ajustes")


@admin_bp.route("/usuarios", methods=["GET", "POST"])
@solo_admin
def usuarios():
    con = db.get_db()
    if request.method == "POST":
        accion = request.form.get("accion")
        nombre = request.form.get("usuario", "").strip().lower()[:40]
        if accion == "crear":
            clave = request.form.get("clave", "")
            if not nombre or len(clave) < 10 or request.form.get("rol") not in ("admin", "operador"):
                flash("Usuario obligatorio y contraseña de mínimo 10 caracteres.", "error")
            else:
                try:
                    con.execute("INSERT INTO usuarios (usuario, clave_hash, rol) VALUES (?,?,?)",
                                (nombre, generate_password_hash(clave), request.form["rol"]))
                    con.commit()
                    flash("Usuario creado.", "ok")
                except psycopg2.IntegrityError:
                    con.rollback()
                    flash("Ese usuario ya existe.", "error")
        elif accion == "alternar":
            uid = entero(request.form.get("id"), 1)
            if uid == g.usuario["id_usuario"]:
                flash("No puedes desactivar tu propio usuario.", "error")
            elif uid:
                con.execute("UPDATE usuarios SET activo = 1 - activo WHERE id_usuario = ?", (uid,))
                con.commit()
        return volver("admin.usuarios")
    lista = con.execute("SELECT * FROM usuarios ORDER BY id_usuario").fetchall()
    return render_template("admin/usuarios.html", lista=lista, pag="usuarios")
