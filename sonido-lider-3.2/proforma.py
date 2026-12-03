"""Proforma en PDF (reportlab, gratuito). Separa equipos, transporte, instalación y otros servicios."""
from datetime import date
from io import BytesIO

from reportlab.lib import colors
from reportlab.lib.enums import TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

import cotizacion as cz

ROSA = colors.HexColor("#d4146e")
OSCURO = colors.HexColor("#1a1130")
GRIS = colors.HexColor("#5b5470")
LINEA = colors.HexColor("#d9d4e6")
FONDO = colors.HexColor("#f4f1fa")
AVISO = colors.HexColor("#fff4d6")
AVISO_BORDE = colors.HexColor("#e0a800")


def bs(valor):
    """Bs 1.234,50 (formato boliviano)."""
    s = f"{float(valor):,.2f}"
    return "Bs " + s.replace(",", "X").replace(".", ",").replace("X", ".")


def _esc(texto):
    return (str(texto or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;"))


def _estilos():
    base = getSampleStyleSheet()["Normal"]
    n = ParagraphStyle("n", parent=base, fontName="Helvetica", fontSize=9, leading=12, textColor=OSCURO)
    return {
        "n": n,
        "peq": ParagraphStyle("peq", parent=n, fontSize=8, leading=10.5, textColor=GRIS),
        "b": ParagraphStyle("b", parent=n, fontName="Helvetica-Bold"),
        "der": ParagraphStyle("der", parent=n, alignment=TA_RIGHT),
        "derb": ParagraphStyle("derb", parent=n, alignment=TA_RIGHT, fontName="Helvetica-Bold"),
        "h": ParagraphStyle("h", parent=n, fontName="Helvetica-Bold", fontSize=11, leading=14, textColor=ROSA,
                            spaceBefore=10, spaceAfter=4),
        "marca": ParagraphStyle("marca", parent=n, fontName="Helvetica-Bold", fontSize=22, leading=24),
        "tit": ParagraphStyle("tit", parent=n, fontName="Helvetica-Bold", fontSize=15, leading=18, alignment=TA_RIGHT),
        "aviso_t": ParagraphStyle("aviso_t", parent=n, fontName="Helvetica-Bold", fontSize=10, leading=13),
    }


def _tabla(filas, anchos, cabecera=True):
    t = Table(filas, colWidths=anchos, repeatRows=1 if cabecera else 0)
    estilo = [("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINEA),
              ("TOPPADDING", (0, 0), (-1, -1), 4), ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
              ("LEFTPADDING", (0, 0), (-1, -1), 4), ("RIGHTPADDING", (0, 0), (-1, -1), 4)]
    if cabecera:
        estilo += [("BACKGROUND", (0, 0), (-1, 0), OSCURO), ("TEXTCOLOR", (0, 0), (-1, 0), colors.white)]
    t.setStyle(TableStyle(estilo))
    return t


def _monto_concepto(k, s):
    if not k["incluido"]:
        return Paragraph("No incluido en esta cotización", s["peq"])
    if k["monto"] is None:
        return Paragraph("<b>Por cotizar</b>", s["der"])
    if float(k["monto"]) == 0:
        return Paragraph("<b>Sin costo adicional</b>", s["der"])
    return Paragraph(bs(k["monto"]), s["der"])


def _seccion_conceptos(q, tipo, titulo, vacio, s, ancho):
    ks = [k for k in q["conceptos"] if k["tipo"] == tipo]
    out = [Paragraph(titulo, s["h"])]
    if not ks:
        out.append(Paragraph(vacio, s["peq"]))
        return out
    filas = [[Paragraph("<font color='white'><b>Concepto</b></font>", s["n"]),
              Paragraph("<font color='white'><b>Monto</b></font>", s["der"])]]
    for k in ks:
        desc = f"{_esc(k['descripcion'])}"
        if k["nota"]:
            desc += f"<br/><font size='8' color='#5b5470'>{_esc(k['nota'])}</font>"
        filas.append([Paragraph(desc, s["n"]), _monto_concepto(k, s)])
    out.append(_tabla(filas, [ancho - 48 * mm, 48 * mm]))
    return out


def generar(q, cfg):
    """q: resultado de cotizacion.cargar(); cfg: datos de contacto. Devuelve los bytes del PDF."""
    s = _estilos()
    buf = BytesIO()
    doc = SimpleDocTemplate(buf, pagesize=A4, leftMargin=16 * mm, rightMargin=16 * mm, topMargin=14 * mm,
                            bottomMargin=16 * mm, title=f"Proforma Sonido Líder #{q['id_cotizacion']}",
                            author="Sonido Líder")
    ancho = A4[0] - 32 * mm
    t = q["totales"]
    hist = []

    # ---- cabecera
    contacto = f"{_esc(cfg.get('ubicacion', ''))}<br/>Tel./WhatsApp: {_esc(cfg.get('telefono', ''))}"
    if cfg.get("email"):
        contacto += f" · {_esc(cfg['email'])}"
    cab = Table([[[Paragraph("SONIDO <font color='#d4146e'>LÍDER</font>", s["marca"]), Paragraph(contacto, s["peq"])],
                  [Paragraph(f"PROFORMA N.º {q['id_cotizacion']}", s["tit"]),
                   Paragraph(f"Emitida: {date.today().strftime('%d/%m/%Y')}", s["der"]),
                   Paragraph("Cotización " + ("completa" if q["completa"] else "PARCIAL (costos por confirmar)"),
                             s["derb"])]]], colWidths=[ancho * 0.55, ancho * 0.45])
    cab.setStyle(TableStyle([("VALIGN", (0, 0), (-1, -1), "TOP"), ("LINEBELOW", (0, 0), (-1, 0), 1.2, ROSA),
                             ("BOTTOMPADDING", (0, 0), (-1, -1), 8)]))
    hist += [cab, Spacer(1, 6)]

    # ---- datos del cliente y del evento
    horario = q["hora_inicio"] or "—"
    if q["hora_fin"]:
        horario += f" a {q['hora_fin']}"
    datos = [
        ("Cliente", q["nombre_completo"]), ("Teléfono / WhatsApp", q["telefono"]),
        ("Fecha del evento", q["fecha_evento"]), ("Horario", horario),
        ("Tipo de evento", q["tipo_evento"] or "—"),
        ("Dirección del evento", q["direccion_evento"]), ("Localidad o comunidad", q["localidad"] or "—"),
        ("Referencia del lugar", q["referencia_lugar"] or "—"),
        ("Montaje e instalación", cz.MONTAJE.get(q["montaje"], "—")),
    ]
    filas = [[Paragraph(f"<font color='#5b5470'>{a}</font>", s["n"]), Paragraph(_esc(b), s["n"])] for a, b in datos]
    td = Table(filas, colWidths=[40 * mm, ancho - 40 * mm])
    td.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), FONDO), ("VALIGN", (0, 0), (-1, -1), "TOP"),
                            ("TOPPADDING", (0, 0), (-1, -1), 2.5), ("BOTTOMPADDING", (0, 0), (-1, -1), 2.5)]))
    hist += [Paragraph("Datos del cliente y del evento", s["h"]), td]

    # ---- 1. equipos y paquetes
    hist.append(Paragraph("1. Precio de equipos y paquetes", s["h"]))
    filas = [[Paragraph(f"<font color='white'><b>{h}</b></font>", s["n"] if i == 0 else s["der"])
              for i, h in enumerate(["Descripción", "Cant.", "Precio unitario", "Subtotal"])]]
    for p in q["paquetes"]:
        desc = f"<b>{_esc(p['nombre'])}</b> (paquete)"
        if p["contenido"]:
            desc += f"<br/><font size='8' color='#5b5470'>Incluye: {_esc(p['contenido'])}</font>"
        filas.append([Paragraph(desc, s["n"]), Paragraph(str(p["cantidad"]), s["der"]),
                      Paragraph(bs(p["precio_unitario"]), s["der"]), Paragraph(bs(p["subtotal"]), s["der"])])
    for i in q["equipos"]:
        filas.append([Paragraph(_esc(i["nombre"]), s["n"]), Paragraph(str(i["cantidad"]), s["der"]),
                      Paragraph(bs(i["precio_unitario"]), s["der"]), Paragraph(bs(i["subtotal"]), s["der"])])
    filas.append([Paragraph("<b>Subtotal de equipos y paquetes</b>", s["n"]), "", "", Paragraph(bs(t["equipos"]), s["derb"])])
    te = _tabla(filas, [ancho - 86 * mm, 14 * mm, 36 * mm, 36 * mm])
    te.setStyle(TableStyle([("SPAN", (0, -1), (2, -1)), ("BACKGROUND", (0, -1), (-1, -1), FONDO)]))
    hist.append(te)

    # ---- 2, 3 y 4. conceptos aparte
    hist += _seccion_conceptos(q, "transporte", "2. Costo de transporte",
                               "Transporte y traslado: aún no incluido en esta cotización.", s, ancho)
    vacio_inst = ("No solicitado por el cliente." if q["montaje"] == "no"
                  else "Montaje e instalación: aún no incluidos en esta cotización.")
    hist += _seccion_conceptos(q, "instalacion", "3. Costo de instalación y montaje (cuando corresponda)",
                               vacio_inst, s, ancho)
    hist += _seccion_conceptos(q, "otro", "4. Otros servicios adicionales", "Sin servicios adicionales.", s, ancho)

    # ---- resumen

    def fila(etq, valor, negrita=False):
        st = s["derb"] if negrita else s["der"]
        return [Paragraph(f"<b>{etq}</b>" if negrita else etq, s["n"]), Paragraph(valor, st)]

    def valor_tipo(tipo, nombre):
        ks = [k for k in q["conceptos"] if k["tipo"] == tipo]
        if any(k["pendiente"] for k in ks):
            return "Por cotizar" + (f" (parcial {bs(t[tipo])})" if t[tipo] else "")
        if not ks:
            return "—"
        if all(not k["incluido"] for k in ks):
            return "No incluido"
        if t[tipo] == 0:
            return "Sin costo adicional"
        return bs(t[tipo])

    filas = [fila("Precio de equipos y paquetes", bs(t["equipos"])),
             fila("Costo de transporte", valor_tipo("transporte", "transporte")),
             fila("Costo de instalación y montaje", valor_tipo("instalacion", "instalación")),
             fila("Otros servicios adicionales", valor_tipo("otro", "otros")),
             fila("TOTAL GENERAL COTIZADO" if q["completa"] else "TOTAL GENERAL COTIZADO (parcial)",
                  bs(t["general"]), True)]
    tr = Table(filas, colWidths=[ancho - 62 * mm, 62 * mm])
    tr.setStyle(TableStyle([("LINEBELOW", (0, 0), (-1, -2), 0.4, LINEA), ("BACKGROUND", (0, -1), (-1, -1), FONDO),
                            ("LINEABOVE", (0, -1), (-1, -1), 1, ROSA), ("TOPPADDING", (0, 0), (-1, -1), 4),
                            ("BOTTOMPADDING", (0, 0), (-1, -1), 4), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
    bloque = [tr]
    if not q["completa"]:
        pend = cz.resumen_pendientes(q)
        aviso = Table([[Paragraph(
            f"<b>Esta no es una cotización final.</b> Falta cotizar: {pend}. Esos costos no están sumados en el total. "
            "Se calcularán según la ubicación del evento y se comunicarán antes de confirmar la contratación.",
            s["n"])]], colWidths=[ancho])
        aviso.setStyle(TableStyle([("BACKGROUND", (0, 0), (-1, -1), AVISO), ("BOX", (0, 0), (-1, -1), 0.8, AVISO_BORDE),
                                   ("TOPPADDING", (0, 0), (-1, -1), 6), ("BOTTOMPADDING", (0, 0), (-1, -1), 6),
                                   ("LEFTPADDING", (0, 0), (-1, -1), 8), ("RIGHTPADDING", (0, 0), (-1, -1), 8)]))
        bloque += [Spacer(1, 6), aviso]
    hist.append(KeepTogether([Paragraph("Resumen de la cotización", s["h"])] + bloque))

    # ---- transporte e instalación no incluidos + condiciones (obligatorio)
    no_inc = [Paragraph(cz.TITULO_NO_INCLUIDOS, s["aviso_t"]), Spacer(1, 3), Paragraph(cz.TEXTO_NO_INCLUIDOS, s["n"])]
    no_inc += [Paragraph(f"•&nbsp;&nbsp;{x}", s["n"]) for x in cz.LISTA_NO_INCLUIDOS]
    no_inc += [Spacer(1, 3), Paragraph(cz.TEXTO_COTIZACION_APARTE, s["peq"])]
    caja = Table([[no_inc]], colWidths=[ancho])
    caja.setStyle(TableStyle([("BOX", (0, 0), (-1, -1), 0.8, ROSA), ("TOPPADDING", (0, 0), (-1, -1), 7),
                              ("BOTTOMPADDING", (0, 0), (-1, -1), 7), ("LEFTPADDING", (0, 0), (-1, -1), 9),
                              ("RIGHTPADDING", (0, 0), (-1, -1), 9)]))
    hist += [Spacer(1, 8), KeepTogether([caja])]
    hist.append(KeepTogether([Paragraph("Condiciones del servicio", s["h"]),
                              Paragraph(cz.TEXTO_CONDICIONES, s["n"]), Spacer(1, 4),
                              Paragraph(cz.TEXTO_PAGO, s["n"]), Spacer(1, 4),
                              Paragraph("Los equipos están sujetos a disponibilidad para la fecha del evento.", s["peq"])]))
    if q.get("observaciones"):
        hist.append(Paragraph(f"<b>Observaciones del cliente:</b> {_esc(q['observaciones'])}", s["peq"]))

    def pie(canvas, d):
        canvas.saveState()
        canvas.setFont("Helvetica", 7.5)
        canvas.setFillColor(GRIS)
        canvas.drawString(16 * mm, 9 * mm, f"Sonido Líder · Proforma #{q['id_cotizacion']} · "
                                           f"{'Cotización completa' if q['completa'] else 'Cotización parcial, costos por confirmar'}")
        canvas.drawRightString(A4[0] - 16 * mm, 9 * mm, f"Página {d.page}")
        canvas.restoreState()

    doc.build(hist, onFirstPage=pie, onLaterPages=pie)
    return buf.getvalue()
