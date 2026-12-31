"""Ayudas de interfaz para escanear códigos de barras y para la ALARMA de códigos duplicados."""
from __future__ import annotations

from typing import Optional

from PySide6.QtWidgets import QApplication, QMessageBox

from ..core.codigos_externos import AlarmaCodigoDuplicado
from . import apariencia


def mostrar_mensaje(etiqueta, rol: str, texto: str) -> None:
    """Muestra un mensaje en una etiqueta con los colores (fondo y texto) del rol: ok, aviso, error…"""
    fondo, tinta = apariencia.tema_actual().rol(rol)
    etiqueta.setStyleSheet(f"background:{fondo}; color:{tinta}; padding:8px; border-radius:4px; font-weight:bold;")
    etiqueta.setText(texto)


def pitar() -> None:
    QApplication.beep()


def _caja_alarma(parent, titulo: str, texto: str, detalle: str = "") -> None:
    """Ventana de alarma con los colores de «error» del tema (fondo y texto juntos) y aviso sonoro."""
    pitar()
    fondo, tinta = apariencia.tema_actual().rol("error")
    caja = QMessageBox(QMessageBox.Critical, titulo, texto, QMessageBox.Ok, parent)
    if detalle:
        caja.setDetailedText(detalle)
    caja.setStyleSheet(f"QMessageBox {{ background: {fondo}; }} QMessageBox QLabel {{ color: {tinta}; font-weight: bold; }}")
    caja.exec()


def alarma_duplicado(parent, exc: AlarmaCodigoDuplicado) -> None:
    e = exc.existente
    detalle = (f"Código: {e['codigo']}\nDescripción: {e['descripcion']}\nMarca: {e['marca'] or '—'}\nReferencia: {e['referencia'] or '—'}\n"
               f"Vinculado a: {e['codigo_interno'] or '— (sin vincular)'}\nFuente: {e['fuente'] or '—'}\nRegistrado: {e['creado']}")
    _caja_alarma(parent, "¡ALARMA: código de barras duplicado!", str(exc) + "\n\nNo se guardó nada.", detalle)


def alarma_conflictos(parent, conflictos: list[dict]) -> None:
    lineas = [f"• {c['codigo']}: {c['motivo']}  (existente: «{c['existente'].get('descripcion', '')}» / nuevo: «{c['nuevo'].get('descripcion', '')}»)"
              for c in conflictos[:40]]
    if len(conflictos) > 40:
        lineas.append(f"… y {len(conflictos) - 40} más")
    _caja_alarma(parent, "¡ALARMA: códigos en conflicto!",
                 f"{len(conflictos)} código(s) de la base ya existen con datos distintos o se repiten dentro del archivo.\n"
                 "Esos códigos NO se guardaron; revísalos antes de volver a importar.", "\n".join(lineas))


def codigo_desde_texto(parent, app, texto: str) -> Optional[str]:
    """Convierte lo escrito/escaneado en un código del catálogo. Entiende «CÓDIGO — nombre» (del autocompletado), códigos del
    catálogo y códigos de barras de fabricante vinculados. Si no se puede, avisa (con pitido) y devuelve ``None``."""
    from .util import avisar
    primero = texto.split()[0] if texto.split() else ""
    solo_digitos = primero.replace("-", "").isdigit() and len(primero) >= 7
    if not solo_digitos:
        return primero.upper()                      # comportamiento de siempre: el código del catálogo
    r = app.codigos_externos.resolver(primero)
    if r.reconocido:
        return r.codigo_interno
    pitar()
    if r.tipo == "externo_sin_vincular":
        avisar(parent, f"Código reconocido: «{r.descripcion}»{' (' + r.marca + ')' if r.marca else ''}, pero todavía no está vinculado a un "
                       "producto del catálogo. Vincúlalo en la página «Códigos de barras».", "Código sin vincular")
    else:
        avisar(parent, r.mensaje or "Código no reconocido", "Código no reconocido")
    return None
