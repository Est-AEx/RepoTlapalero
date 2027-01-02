"""Nota de venta en formato ticket para impresoras térmicas.

Los dos anchos de papel más comunes:

* **58 mm** → ~32 caracteres por línea. Cada renglón ocupa dos líneas (descripción / cantidad × precio … importe).
* **80 mm** → ~48 caracteres por línea. Renglón en columnas (cant · descripción · P.unit · importe).

La misma lista de líneas se usa para el PDF (página del ancho exacto del rollo y alto según el contenido)
y para el texto plano (``.txt``), que será la base cuando se mande directo a la impresora (ESC/POS).
No es un comprobante fiscal.
"""
from __future__ import annotations

import os
import textwrap
from datetime import datetime
from pathlib import Path
from typing import Optional

from reportlab.lib.units import mm
from reportlab.pdfgen import canvas

COLUMNAS = {58: 32, 80: 48}
FUENTE, FUENTE_NEGRITA, TAM, INTERLINEADO, MARGEN = "Courier", "Courier-Bold", 7.0, 8.6, 3.0 * mm

Linea = tuple[str, bool]            # (texto, negrita)


def _centrar(t: str, w: int) -> list[Linea]:
    return [(l.center(w).rstrip(), False) for l in (textwrap.wrap(t, w) or [""])]


def lineas_extra(venta, acentos: bool = False) -> tuple[list[str], list[str]]:
    """(líneas de encabezado, líneas de pie) con quién atendió, el subrogado, la entrega a domicilio y el estado del pago, si aplican.

    ``acentos``: el ticket de impresora térmica va sin acentos; la nota en hoja carta sí los lleva."""
    enc, pie = [], []
    if getattr(venta, "atendio", ""):
        enc.append(f"{'Le atendió' if acentos else 'Le atendio'}: {venta.atendio}")
    if getattr(venta, "subrogado", ""):
        enc.append(f"Subrogado: {venta.subrogado}")
    if getattr(venta, "entrega", "mostrador") == "domicilio":
        d = venta.direccion_entrega or {}
        enc.append("ENVIO A DOMICILIO: " + (d.get("direccion", "") or "(sin direccion)"))
        if d.get("referencia"):
            enc.append("Ref.: " + d["referencia"])
    if getattr(venta, "estado_pago", "pagado") != "pagado":
        etiqueta = {"a_cuenta": "A CUENTA", "contra_entrega": "PAGO CONTRA ENTREGA", "pago_posterior": "PAGO POSTERIOR"}.get(venta.estado_pago, venta.estado_pago)
        pie.append(etiqueta)
        pie.append(f"Pagado: ${venta.pagado:,.2f}")
        pie.append(f"SALDO PENDIENTE: ${venta.saldo:,.2f}")
        if venta.fecha_promesa:
            pie.append(f"Fecha prometida de pago: {venta.fecha_promesa}")
    return enc, pie


def _par(izq: str, der: str, w: int) -> str:
    izq = izq[: max(w - len(der) - 1, 0)]
    return izq + " " * max(w - len(izq) - len(der), 1) + der


def _dinero(x: float) -> str:
    return f"${x:,.2f}"


def _qty(n) -> str:
    return f"{n:g}" if isinstance(n, float) else str(n)


def lineas_ticket(venta, negocio: dict, ancho_mm: int = 80) -> list[Linea]:
    if ancho_mm not in COLUMNAS:
        raise ValueError("El ancho del ticket es 58 u 80 (mm)")
    w = COLUMNAS[ancho_mm]
    sep, sep2 = "-" * w, "=" * w
    out: list[Linea] = []
    out += [(l, True) for l, _ in _centrar((negocio.get("nombre") or "TLAPALERIA").upper(), w)]
    for dato in (negocio.get("direccion"), negocio.get("telefono") and f"Tel. {negocio['telefono']}",
                 negocio.get("rfc") and f"RFC {negocio['rfc']}"):
        if dato:
            out += _centrar(dato, w)
    out += [(sep2, False)] + [(l, True) for l, _ in _centrar("NOTA DE VENTA", w)]
    if not venta.activa:
        out += [(l, True) for l, _ in _centrar("*** CANCELADA ***", w)]
    try:
        fecha = datetime.strptime(venta.fecha, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
    except ValueError:
        fecha = venta.fecha
    out.append((_par(f"Folio: {venta.folio_texto}", fecha, w) if ancho_mm == 80 else f"Folio: {venta.folio_texto}", False))
    if ancho_mm == 58:
        out.append((fecha, False))
    if venta.cliente:
        out += [(l, False) for l in textwrap.wrap(f"Cliente: {venta.cliente}", w)]
    out.append((f"Pago: {venta.pago}", False))
    for linea in lineas_extra(venta)[0]:
        out += [(l, False) for l in textwrap.wrap(linea, w)]
    out.append((sep, False))

    if ancho_mm == 80:
        w_desc = w - 4 - 1 - 1 - 9 - 1 - 10                      # 22
        out.append((f"{'CANT':<4} {'DESCRIPCION':<{w_desc}} {'P.UNIT':>9} {'IMPORTE':>10}", True))
        for it in venta.items:
            partes = textwrap.wrap(it["descripcion"], w_desc) or [""]
            out.append((f"{_qty(it['cantidad']):>4} {partes[0]:<{w_desc}} {_dinero(it['precio']):>9} "
                        f"{_dinero(it['subtotal']):>10}", False))
            out += [(f"{'':4} {p}", False) for p in partes[1:]]
    else:
        for it in venta.items:
            out += [(p, False) for p in (textwrap.wrap(it["descripcion"], w) or [""])]
            out.append((_par(f"{_qty(it['cantidad'])} x {_dinero(it['precio'])}", _dinero(it["subtotal"]), w), False))
    out.append((sep, False))

    piezas = sum(it["cantidad"] for it in venta.items)
    out.append((f"{len(venta.items)} renglon(es), {_qty(piezas)} pieza(s)", False))
    if getattr(venta, "descuento", 0) > 0:
        pct = round(venta.descuento / venta.bruto * 100, 2)
        out.append((_par("Importe", _dinero(venta.bruto), w), False))
        out.append((_par(f"Desc. efectivo {pct:g}%", "-" + _dinero(venta.descuento), w), False))
    tasa = float(negocio.get("iva_tasa") or 0)
    if tasa > 0:
        base = round(venta.total / (1 + tasa), 2)
        out.append((_par("Subtotal", _dinero(base), w), False))
        out.append((_par(f"IVA {tasa * 100:g}% (incl.)", _dinero(round(venta.total - base, 2)), w), False))
    out.append((_par("TOTAL", _dinero(venta.total), w), True))
    out.append((sep2, False))
    for linea in lineas_extra(venta)[1]:
        out += [(l, True) for l in textwrap.wrap(linea, w)]
    if lineas_extra(venta)[1]:
        out.append((sep2, False))
    if venta.tipo == "factura" and venta.cliente_fiscal:
        out += [(l, True) for l, _ in _centrar("FACTURA SOLICITADA", w)]
        out += _centrar(f"RFC {venta.cliente_fiscal.get('rfc', '')}", w)
        out += _centrar("Este ticket no es la factura", w)
    else:
        out += _centrar("Ticket no valido como factura", w)
    out += _centrar("Gracias por su compra", w)
    out += [("", False)] * 3                                         # margen para el corte
    return out


ALTO_LOGO_MM = {58: 16.0, 80: 22.0}          # alto máximo del logo arriba del ticket


def _medidas_logo(logo: Optional[str], ancho_mm: int) -> Optional[tuple[float, float]]:
    """(ancho, alto) en puntos con que cabe el logo arriba del ticket, o ``None`` si no hay logo utilizable."""
    if not logo or not os.path.exists(logo):
        return None
    try:
        from PIL import Image
        with Image.open(logo) as im:
            w, h = im.size
    except Exception:  # noqa: BLE001 - un logo dañado no debe impedir el ticket
        return None
    if not w or not h:
        return None
    alto = ALTO_LOGO_MM[ancho_mm] * mm
    ancho = alto * w / h
    tope = (ancho_mm - 8) * mm
    if ancho > tope:
        ancho, alto = tope, tope * h / w
    return ancho, alto


def generar_ticket(venta, ruta: str, negocio: dict, ancho_mm: int = 80, formato: str = "pdf", logo: Optional[str] = None) -> str:
    """``logo``: imagen que se pone HASTA ARRIBA del PDF. El ``.txt`` es texto puro para la impresora y no lleva imagen."""
    lineas = lineas_ticket(venta, negocio, ancho_mm)
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    if formato == "txt":
        Path(ruta).write_text("\n".join(t for t, _ in lineas) + "\n", encoding="utf-8")
        return ruta
    ancho = ancho_mm * mm
    medidas = _medidas_logo(logo, ancho_mm)
    extra = (medidas[1] + 2 * mm) if medidas else 0.0
    alto = len(lineas) * INTERLINEADO + 2 * MARGEN + extra
    pdf = canvas.Canvas(ruta, pagesize=(ancho, alto))
    y = alto - MARGEN - TAM
    if medidas:
        try:
            pdf.drawImage(logo, (ancho - medidas[0]) / 2, alto - MARGEN - medidas[1] + TAM * 0.6, width=medidas[0], height=medidas[1],
                          mask="auto")
            y -= extra
        except Exception:  # noqa: BLE001
            y -= extra                                      # no se pudo dibujar: el espacio queda en blanco, el ticket sale igual
    for texto, negrita in lineas:
        pdf.setFont(FUENTE_NEGRITA if negrita else FUENTE, TAM)
        pdf.drawString(MARGEN, y, texto)
        y -= INTERLINEADO
    pdf.save()
    return ruta
