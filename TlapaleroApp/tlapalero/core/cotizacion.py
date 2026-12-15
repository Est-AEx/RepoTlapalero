"""Cotizaciones (individual y masiva) en PDF y JSON.

Un solo dibujador de tabla sirve para ambos formatos; las diferencias (columnas y posiciones) están
en ``_FORMATOS`` y reproducen exactamente el diseño del prototipo.
"""
from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any, Optional, Sequence

from reportlab.lib.pagesizes import letter
from reportlab.pdfgen import canvas

PIE = "TLAPALERIA OCAMPO - Cotización generada automáticamente"


@dataclass
class Cotizacion:
    """Lista de productos con cantidades. Los precios se leen del catálogo al agregar cada ítem."""
    catalogo: Any
    material: Optional[str] = None          # solo para cotizaciones masivas
    items: list[dict] = field(default_factory=list)

    @property
    def total(self) -> float:
        return sum(i["subtotal"] for i in self.items)

    def agregar(self, codigo: str, cantidad: int) -> dict:
        codigo = codigo.strip().upper()
        if not self.catalogo.es_codigo_valido(codigo):
            raise ValueError(f"Código inválido: {codigo}")
        if cantidad <= 0:
            raise ValueError("La cantidad debe ser mayor a 0")
        precio = self.catalogo.obtener_precio(codigo)
        mat = codigo[0]
        item = {
            "codigo": codigo,
            "clave_mostrar": self.catalogo.generar_clave_mostrar(codigo),
            "clave_registro": self.catalogo.generar_clave_registro(codigo),
            "codigo_numerico": self.catalogo.obtener_codigo_numerico_con_prefijo(codigo),
            "medida": codigo[3],
            "medida_legible": self.catalogo.obtener_medida_legible(mat, codigo[3]),
            "cantidad": cantidad,
            "precio_unitario": precio,
            "subtotal": cantidad * precio,
        }
        self.items.append(item)
        return item

    def quitar(self, indice: int) -> None:
        del self.items[indice]

    # ---------------------------------------------------- selección masiva
    def codigos_masivos(self, material: str, medidas: Sequence[str]) -> list[str]:
        """Códigos válidos de un material para las medidas pedidas (como la cotización masiva del prototipo)."""
        cat = self.catalogo
        if material not in cat.DIC_CATEGORIA:
            raise ValueError(f"Material '{material}' no existe")
        disponibles = cat.RESTRICCIONES_MATERIAL.get(material, [])
        malas = [m for m in medidas if m not in disponibles]
        if malas:
            raise ValueError(f"Medidas no disponibles para el material {material}: {', '.join(malas)}")
        codigos = []
        for subtipo in sorted(cat.RESTRICCIONES_MATERIAL_SUBTIPO.get(material, [])):
            for medida in medidas:
                codigo = f"{material}{subtipo}{medida}"
                if cat.es_codigo_valido(codigo) and medida in cat.RESTRICCIONES_SUBTIPO.get(subtipo, []):
                    codigos.append(codigo)
        return codigos

    def parsear_medidas(self, material: str, texto: str) -> list[str]:
        """Entiende '0', '0-5' o '0,2,5' contra las medidas permitidas del material."""
        disponibles = sorted(self.catalogo.RESTRICCIONES_MATERIAL.get(material, []))
        texto = texto.strip().upper()
        if not disponibles:
            raise ValueError(f"No hay medidas configuradas para el material {material}")
        if "-" in texto:
            partes = [p.strip() for p in texto.split("-")]
            if len(partes) != 2 or partes[0] not in disponibles or partes[1] not in disponibles:
                raise ValueError("Rango de medidas inválido")
            i, f = sorted((disponibles.index(partes[0]), disponibles.index(partes[1])))
            return disponibles[i:f + 1]
        if "," in texto:
            lista = [m.strip() for m in texto.split(",")]
            for m in lista:
                if m not in disponibles:
                    raise ValueError(f"Medida '{m}' no disponible para este material")
            return sorted(lista)
        if texto in disponibles:
            return [texto]
        raise ValueError(f"Medida '{texto}' no disponible para este material")

    def agregar_masivo(self, material: str, medidas: Sequence[str], cantidad: int,
                       omitir_sin_precio: bool = True) -> int:
        """Misma cantidad para todos los códigos (como la opción 2 del prototipo, que omite los sin precio)."""
        if cantidad <= 0:
            raise ValueError("La cantidad debe ser mayor a 0")
        n = 0
        for codigo in self.codigos_masivos(material, medidas):
            if omitir_sin_precio and self.catalogo.obtener_precio(codigo) <= 0:
                continue
            self.agregar(codigo, cantidad)
            n += 1
        return n

    # ----------------------------------------------------------- salidas
    def a_json(self, ruta: str | os.PathLike) -> str:
        datos: dict[str, Any] = {"fecha": datetime.now().strftime("%Y-%m-%d %H:%M:%S")}
        if self.material:
            datos["material"] = self.material
            datos["material_nombre"] = self.catalogo.DIC_CATEGORIA_MOSTRAR.get(self.material, self.material)
        datos.update({"total": self.total, "items": self.items, "total_items": len(self.items)})
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=2, ensure_ascii=False)
        return str(ruta)

    def a_pdf(self, ruta: str | os.PathLike, logo: Optional[str] = None) -> str:
        if not self.items:
            raise ValueError("No hay ítems para cotizar")
        masiva = self.material is not None
        subtitulo = None
        if masiva:
            nombre = self.catalogo.DIC_CATEGORIA_MOSTRAR.get(self.material, self.material)
            subtitulo = f"Material: {nombre}"
        Path(ruta).parent.mkdir(parents=True, exist_ok=True)
        _pdf_tabla(str(ruta), self.items, self.total, masiva, subtitulo, logo)
        return str(ruta)


# --------------------------------------------------------------------------- dibujo
_FORMATOS = {
    False: dict(titulo="COTIZACION", y_linea=72, y_cols=90,
                x_cols=[0, 70, 160, 260, 340], etiquetas=["Código", "Clave Registro", "Código Numérico",
                                                          "Cant.", "Precio Unit.", "Subtotal"]),
    True: dict(titulo="COTIZACION MASIVA", y_linea=85, y_cols=105,
               x_cols=[0, 70, 160, 260, 330], etiquetas=["Código", "Descripción", "Medida",
                                                         "Cant.", "Precio Unit.", "Subtotal"]),
}


def _pdf_tabla(ruta: str, items: list[dict], total: float, masiva: bool,
               subtitulo: Optional[str], logo: Optional[str]) -> None:
    f = _FORMATOS[masiva]
    pdf = canvas.Canvas(ruta, pagesize=letter)
    ancho, alto = letter
    mi, md, minf = 40, 40, 40

    if logo and os.path.exists(logo):
        try:
            pdf.drawImage(logo, mi, alto - 60, width=80, height=40, preserveAspectRatio=True, mask="auto")
        except Exception:  # noqa: BLE001 - un logo dañado no debe impedir la cotización
            pass

    pdf.setFont("Helvetica-Bold", 18)
    pdf.setFillColorRGB(0.2, 0.2, 0.2)
    pdf.drawCentredString(ancho / 2, alto - 45, f["titulo"])
    if subtitulo:
        pdf.setFont("Helvetica", 12)
        pdf.drawCentredString(ancho / 2, alto - 62, subtitulo)
    pdf.setFont("Helvetica", 10)
    pdf.drawCentredString(ancho / 2, alto - (78 if masiva else 62), f"Fecha: {datetime.now():%d/%m/%Y %H:%M}")
    pdf.setStrokeColorRGB(0.5, 0.5, 0.5)
    pdf.setLineWidth(0.5)
    pdf.line(mi, alto - f["y_linea"], ancho - md, alto - f["y_linea"])

    col_x = [mi + dx for dx in f["x_cols"]] + [ancho - md - 80]

    def encabezado(y):
        pdf.setFont("Helvetica-Bold", 9)
        pdf.setFillColorRGB(0, 0, 0)
        for x, et in zip(col_x, f["etiquetas"]):
            pdf.drawString(x, y, et)
        pdf.line(mi, y - 3, ancho - md, y - 3)

    y = alto - f["y_cols"]
    encabezado(y)
    y -= 18
    pdf.setFont("Helvetica", 8)
    pdf.setFillColorRGB(0.2, 0.2, 0.2)

    for item in items:
        if y < minf + 40:
            pdf.showPage()
            y = alto - 40
            encabezado(y)
            y -= 18
            pdf.setFont("Helvetica", 8)
            pdf.setFillColorRGB(0.2, 0.2, 0.2)
        pdf.drawString(col_x[0], y, item["codigo"])
        if masiva:
            desc = item["clave_mostrar"][:25] + "..." if len(item["clave_mostrar"]) > 25 else item["clave_mostrar"]
            pdf.drawString(col_x[1], y, desc)
            pdf.drawString(col_x[2], y, item["medida_legible"])
        else:
            pdf.drawString(col_x[1], y, item["clave_registro"][:10])
            pdf.drawString(col_x[2], y, item["codigo_numerico"])
        pdf.drawRightString(col_x[3] + 15, y, str(item["cantidad"]))
        pdf.drawRightString(col_x[4] + 20, y, f"${item['precio_unitario']:.2f}")
        pdf.drawRightString(col_x[5] + 20, y, f"${item['subtotal']:.2f}")
        y -= 15

    y -= 5
    pdf.line(mi, y, ancho - md, y)
    y -= 15
    pdf.setFont("Helvetica-Bold", 12)
    pdf.setFillColorRGB(0, 0, 0)
    pdf.drawRightString(ancho - md - 50, y, "TOTAL:")
    pdf.drawRightString(ancho - md, y, f"${total:.2f}")
    pdf.setFont("Helvetica", 8)
    pdf.setFillColorRGB(0.5, 0.5, 0.5)
    pdf.drawCentredString(ancho / 2, minf, PIE)
    pdf.save()
