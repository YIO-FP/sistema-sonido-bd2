"""Cotizaciones: el precio de los equipos va SIEMPRE separado del transporte, la instalación y otros servicios.

Regla central: un concepto con monto vacío (NULL) está «por cotizar» y NO se suma al total.
Mientras exista algún concepto incluido y sin monto, la cotización es PARCIAL y nunca se presenta como precio final.
"""
from decimal import Decimal

TITULO_NO_INCLUIDOS = "TRANSPORTE E INSTALACIÓN NO INCLUIDOS"

TEXTO_NO_INCLUIDOS = ("Los precios publicados corresponden a los equipos y servicios seleccionados y "
                      "no incluyen automáticamente:")

LISTA_NO_INCLUIDOS = [
    "Transporte de los equipos.",
    "Traslado del personal técnico.",
    "Costo de ida hasta el lugar del evento.",
    "Montaje y desmontaje.",
    "Instalación y colocación de los equipos.",
]

TEXTO_COTIZACION_APARTE = ("Estos conceptos se cotizan según la ubicación del evento, la distancia, las condiciones "
                           "de acceso y los requerimientos del servicio. Si Sonido Líder ofrece alguno sin costo "
                           "adicional o con una tarifa especial, se indicará expresamente en la cotización.")

TEXTO_CONDICIONES = (
    "Los precios detallados en esta proforma no incluyen costos de transporte, traslado hasta el lugar del evento, "
    "montaje, desmontaje ni instalación de equipos, salvo que estos conceptos estén expresamente incluidos en la "
    "cotización. Los costos adicionales se calcularán de acuerdo con la ubicación y los requerimientos del servicio, "
    "y serán comunicados al cliente antes de confirmar la contratación."
)

TEXTO_PAGO = ("El pago se coordina después de enviar la proforma y de que Sonido Líder revise la solicitud. "
              "No se realizan pagos en la tienda virtual.")

TIPOS = {"transporte": "Transporte y traslado", "instalacion": "Instalación y montaje", "otro": "Otros servicios"}
MONTAJE = {"si": "Sí, necesito montaje e instalación", "no": "No, no necesito montaje ni instalación",
           "consultar": "Aún no lo sé, quiero que me asesoren"}

DESC_TRANSPORTE = "Transporte de equipos, traslado del personal técnico e ida hasta el lugar del evento"
DESC_INSTALACION = "Montaje, desmontaje, instalación y colocación de los equipos"


def D(valor):
    return Decimal(str(valor if valor is not None else 0))


def _filas(cur):
    return [dict(f) for f in cur.fetchall()]


def conceptos_iniciales(montaje):
    """Conceptos que se abren solos al recibir una solicitud: todos «por cotizar», sin inventar precios."""
    out = [("transporte", DESC_TRANSPORTE)]
    if montaje in ("si", "consultar"):
        out.append(("instalacion", DESC_INSTALACION))
    return out


def cargar(con, id_cot):
    """Devuelve la cotización completa con sus totales desglosados, o None si no existe."""
    c = con.execute("""SELECT c.*, cl.nombre_completo, cl.telefono FROM eventos_cotizaciones c
        JOIN clientes cl USING (id_cliente) WHERE c.id_cotizacion = ?""", (id_cot,)).fetchone()
    if not c:
        return None
    q = dict(c)
    # date/time/timestamp de PostgreSQL a texto, para plantillas, PDF y mensaje de WhatsApp
    q["fecha_evento"] = q["fecha_evento"].isoformat()
    q["fecha_solicitud"] = q["fecha_solicitud"].strftime("%Y-%m-%d %H:%M")
    for k in ("hora_inicio", "hora_fin"):
        q[k] = q[k].strftime("%H:%M") if q[k] else ""
    q["equipos"] = _filas(con.execute("""SELECT d.id_item, d.cantidad, d.precio_unitario, i.nombre
        FROM cotizacion_detalles d JOIN items i USING (id_item) WHERE d.id_cotizacion = ? ORDER BY i.nombre""", (id_cot,)))
    q["paquetes"] = _filas(con.execute(
        "SELECT * FROM cotizacion_paquetes WHERE id_cotizacion = ? ORDER BY id", (id_cot,)))
    q["conceptos"] = _filas(con.execute("""SELECT * FROM cotizacion_conceptos WHERE id_cotizacion = ?
        ORDER BY CASE tipo WHEN 'transporte' THEN 1 WHEN 'instalacion' THEN 2 ELSE 3 END, id_concepto""", (id_cot,)))
    for it in q["equipos"]:
        it["subtotal"] = D(it["precio_unitario"]) * it["cantidad"]
    for p in q["paquetes"]:
        p["subtotal"] = D(p["precio_unitario"]) * p["cantidad"]
    t = {"equipos": sum((x["subtotal"] for x in q["equipos"] + q["paquetes"]), Decimal("0")),
         "transporte": Decimal("0"), "instalacion": Decimal("0"), "otro": Decimal("0")}
    pendientes = []
    for k in q["conceptos"]:
        k["pendiente"] = bool(k["incluido"]) and k["monto"] is None
        k["suma"] = bool(k["incluido"]) and k["monto"] is not None
        if k["pendiente"]:
            pendientes.append(k)
        elif k["suma"]:
            t[k["tipo"]] += D(k["monto"])
    t["general"] = t["equipos"] + t["transporte"] + t["instalacion"] + t["otro"]
    q["totales"] = t
    q["pendientes"] = pendientes
    q["completa"] = not pendientes  # solo entonces el total puede presentarse como cotización cerrada
    return q


def recalcular(con, id_cot):
    """Devuelve la cotización con sus totales. total_estimado ya lo actualizaron los triggers
    trg_total_* de la base de datos (función fn_total_cotizacion) al cambiar equipos o conceptos."""
    return cargar(con, id_cot)


def contar_pendientes(con, id_cot):
    return con.execute("""SELECT COUNT(*) FROM cotizacion_conceptos
        WHERE id_cotizacion = ? AND incluido = 1 AND monto IS NULL""", (id_cot,)).fetchone()[0]


def resumen_pendientes(q):
    """Texto corto de lo que falta por cotizar, p. ej. «transporte e instalación»."""
    corto = {"transporte": "transporte", "instalacion": "instalación", "otro": "otros servicios"}
    nombres = []
    for k in q["pendientes"]:
        if corto[k["tipo"]] not in nombres:
            nombres.append(corto[k["tipo"]])
    if len(nombres) <= 1:
        return "".join(nombres)
    union = " e " if nombres[-1].startswith("i") else " y "
    return ", ".join(nombres[:-1]) + union + nombres[-1]
