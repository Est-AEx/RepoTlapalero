"""Nota de venta en PDF tamaño carta.

IMPORTANTE: es un comprobante interno del negocio, **no un CFDI** ni un documento fiscal timbrado.
Si se configura una tasa de IVA, se desglosa suponiendo que los precios del catálogo ya lo incluyen
(el total pagado nunca cambia).
"""
from __future__ import annotations

import os
from datetime import datetime
from pathlib import Path
from typing import Optional

from .ticket import lineas_extra

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

_COLS = {"cant": 40, "codigo": 85, "desc": 150, "precio": 455, "importe": 532}   # x (pt) desde el borde izquierdo


def _recortar(pdf: canvas.Canvas, texto: str, fuente: str, tam: float, ancho: float) -> str:
    if pdf.stringWidth(texto, fuente, tam) <= ancho:
        return texto
    while texto and pdf.stringWidth(texto + "…", fuente, tam) > ancho:
        texto = texto[:-1]
    return texto + "..."


def generar_factura(venta, ruta: str, negocio: dict, logo: Optional[str] = None) -> str:
    Path(ruta).parent.mkdir(parents=True, exist_ok=True)
    pdf = canvas.Canvas(ruta, pagesize=letter)
    ancho, alto = letter
    mi, md, minf = 40, 40, 50

    def cabecera(primera: bool) -> float:
        y = alto - 45
        if primera:
            if logo and os.path.exists(logo):
                try:
                    pdf.drawImage(logo, mi, alto - 75, width=80, height=40, preserveAspectRatio=True, mask="auto")
                except Exception:  # noqa: BLE001 - un logo dañado no debe impedir la factura
                    pass
            pdf.setFont("Helvetica-Bold", 16)
            pdf.setFillColorRGB(0.15, 0.15, 0.15)
            pdf.drawRightString(ancho - md, y, negocio.get("nombre") or "TLAPALERIA")
            pdf.setFont("Helvetica", 9)
            y -= 14
            for linea in (negocio.get("direccion"), negocio.get("telefono") and f"Tel. {negocio['telefono']}",
                          negocio.get("rfc") and f"RFC {negocio['rfc']}"):
                if linea:
                    pdf.drawRightString(ancho - md, y, linea)
                    y -= 12
            y = min(y, alto - 85) - 8
            pdf.setFont("Helvetica-Bold", 14)
            pdf.drawString(mi, y, f"NOTA DE VENTA  No. {venta.folio_texto}")
            if not venta.activa:
                pdf.setFillColorRGB(0.75, 0, 0)
                pdf.drawRightString(ancho - md, y, "CANCELADA")
                pdf.setFillColorRGB(0.15, 0.15, 0.15)
            y -= 16
            pdf.setFont("Helvetica", 10)
            try:
                fecha = datetime.strptime(venta.fecha, "%Y-%m-%d %H:%M:%S").strftime("%d/%m/%Y %H:%M")
            except ValueError:
                fecha = venta.fecha
            pdf.drawString(mi, y, f"Fecha: {fecha}")
            pdf.drawString(mi + 200, y, f"Pago: {venta.pago}")
            y -= 14
            if venta.cliente:
                pdf.drawString(mi, y, f"Cliente: {venta.cliente}")
                y -= 14
            for linea in lineas_extra(venta, acentos=True)[0]:
                pdf.drawString(mi, y, _recortar(pdf, linea, "Helvetica", 10, ancho - mi - md))
                y -= 14
            if venta.nota:
                pdf.drawString(mi, y, _recortar(pdf, f"Nota: {venta.nota}", "Helvetica", 10, ancho - mi - md))
                y -= 14
            y -= 6
        pdf.setStrokeColorRGB(0.5, 0.5, 0.5)
        pdf.setLineWidth(0.5)
        pdf.line(mi, y, ancho - md, y)
        y -= 13
        pdf.setFont("Helvetica-Bold", 9)
        pdf.setFillColorRGB(0, 0, 0)
        pdf.drawString(_COLS["cant"], y, "Cant.")
        pdf.drawString(_COLS["codigo"], y, "Código")
        pdf.drawString(_COLS["desc"], y, "Descripción")
        pdf.drawRightString(_COLS["precio"], y, "P. unit.")
        pdf.drawRightString(_COLS["importe"], y, "Importe")
        pdf.line(mi, y - 4, ancho - md, y - 4)
        pdf.setFont("Helvetica", 9)
        pdf.setFillColorRGB(0.15, 0.15, 0.15)
        return y - 18

    y = cabecera(True)
    for it in venta.items:
        if y < minf + 70:
            pie(pdf, ancho, minf)
            pdf.showPage()
            y = cabecera(False)
        pdf.drawRightString(_COLS["cant"] + 24, y, str(it["cantidad"]))
        pdf.drawString(_COLS["codigo"], y, it["codigo"])
        pdf.drawString(_COLS["desc"], y, _recortar(pdf, it["descripcion"], "Helvetica", 9, _COLS["precio"] - _COLS["desc"] - 60))
        pdf.drawRightString(_COLS["precio"], y, f"${it['precio']:,.2f}")
        pdf.drawRightString(_COLS["importe"], y, f"${it['subtotal']:,.2f}")
        y -= 14

    if y < minf + 70:
        pie(pdf, ancho, minf)
        pdf.showPage()
        y = alto - 60
    y -= 4
    pdf.line(mi, y, ancho - md, y)
    y -= 16
    if getattr(venta, "descuento", 0) > 0:
        pdf.setFont("Helvetica", 10)
        pdf.drawRightString(_COLS["precio"], y, "Importe:")
        pdf.drawRightString(_COLS["importe"], y, f"${venta.bruto:,.2f}")
        y -= 14
        pdf.drawRightString(_COLS["precio"], y, f"Descuento ({venta.descuento / venta.bruto * 100:g}%, pago en efectivo):")
        pdf.drawRightString(_COLS["importe"], y, f"-${venta.descuento:,.2f}")
        y -= 16
    tasa = float(negocio.get("iva_tasa") or 0)
    if tasa > 0:
        base = round(venta.total / (1 + tasa), 2)
        pdf.setFont("Helvetica", 10)
        pdf.drawRightString(_COLS["precio"], y, "Subtotal:")
        pdf.drawRightString(_COLS["importe"], y, f"${base:,.2f}")
        y -= 14
        pdf.drawRightString(_COLS["precio"], y, f"IVA {tasa * 100:g}% (incluido):")
        pdf.drawRightString(_COLS["importe"], y, f"${venta.total - base:,.2f}")
        y -= 16
    pdf.setFont("Helvetica-Bold", 12)
    pdf.setFillColorRGB(0, 0, 0)
    pdf.drawRightString(_COLS["precio"], y, "TOTAL:")
    pdf.drawRightString(_COLS["importe"], y, f"${venta.total:,.2f}")
    extra_pie = lineas_extra(venta)[1]
    if extra_pie:
        y -= 20
        pdf.setFont("Helvetica-Bold", 10)
        for linea in extra_pie:
            pdf.drawRightString(_COLS["importe"], y, linea)
            y -= 14
    pie(pdf, ancho, minf)
    pdf.save()
    return ruta


def pie(pdf: canvas.Canvas, ancho: float, minf: float) -> None:
    pdf.setFont("Helvetica", 8)
    pdf.setFillColorRGB(0.5, 0.5, 0.5)
    pdf.drawCentredString(ancho / 2, minf - 15, "Nota de venta — comprobante interno, no es un CFDI")
    pdf.setFillColorRGB(0.15, 0.15, 0.15)
