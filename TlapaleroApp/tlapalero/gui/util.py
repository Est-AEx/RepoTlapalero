"""Utilidades comunes de la GUI."""
from __future__ import annotations

import functools
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable, Optional

from PySide6.QtCore import QModelIndex, QPoint, QRect, QSize, Qt, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QFont
from PySide6.QtWidgets import (QLayout, QAbstractItemView, QListWidget, QListWidgetItem, QMessageBox, QTableWidget,
                               QTableWidgetItem, QWidget)

from ..core.gestion import ErrorGestion
from ..core.precios import ErrorPrecios

ERRORES = (ErrorGestion, ErrorPrecios, ValueError)


def con_nota(parent: QWidget, app, llamar: Callable[[dict], object]):
    """Ejecuta ``llamar(notas)``; si entra un producto nuevo o agotado y falta su NOTA DE PRODUCTO, la pide en una ventanita
    por cada producto (obligatoria, una sola vez) y repite. Devuelve ``None`` si el usuario cancela."""
    from PySide6.QtWidgets import QInputDialog
    from ..core.inventario import ErrorNotaRequerida
    try:
        return llamar({})
    except ErrorNotaRequerida as e:
        notas = {}
        for c in e.codigos:
            while True:
                texto, ok = QInputDialog.getText(
                    parent, "Nota de producto",
                    f"{app.inventario.descripcion(c)} ({c}) entra al inventario nuevo o agotado.\n"
                    "Anota algo importante (p. ej. «pedido por Juan, guardado en la caja A del mueble B»):")
                if not ok:
                    return None
                if texto.strip():
                    notas[c] = texto.strip()
                    break
                avisar(parent, "La nota de producto es obligatoria. Escribe aunque sea «sin novedad».", "Falta la nota")
        return llamar(notas)


def avisar(parent: QWidget, texto: str, titulo: str = "Aviso", icono=QMessageBox.Information) -> None:
    caja = QMessageBox(icono, titulo, texto, QMessageBox.Ok, parent)
    caja.exec()


def confirmar(parent: QWidget, texto: str, titulo: str = "Confirmar") -> bool:
    r = QMessageBox.question(parent, titulo, texto, QMessageBox.Yes | QMessageBox.No, QMessageBox.No)
    return r == QMessageBox.Yes


def seguro(fn: Callable) -> Callable:
    """Muestra los errores de validación en un cuadro de diálogo en vez de cerrar la aplicación."""
    @functools.wraps(fn)
    def envuelto(self, *a, **k):
        try:
            return fn(self, *a, **k)
        except ERRORES as e:
            avisar(self, str(e), "No se pudo completar", QMessageBox.Warning)
        return None
    return envuelto


def dinero(valor: float) -> str:
    return f"{valor:,.2f}" if valor else ""


def parse_dinero(texto: str) -> float:
    t = texto.strip().replace("$", "").replace(",", "")
    if not t:
        return 0.0
    try:
        return float(t)
    except ValueError:
        raise ValueError(f"'{texto}' no es un precio válido")


def es_wsl() -> bool:
    try:
        return "microsoft" in Path("/proc/version").read_text().lower()
    except OSError:
        return False


def abrir_ruta(ruta: str | os.PathLike) -> None:
    """Abre un archivo o carpeta con el programa predeterminado (también funciona desde WSL)."""
    ruta = str(ruta)
    if es_wsl():
        try:
            win = subprocess.run(["wslpath", "-w", ruta], capture_output=True, text=True, check=True).stdout.strip()
            subprocess.Popen(["explorer.exe", win])
            return
        except (OSError, subprocess.CalledProcessError):
            pass
    QDesktopServices.openUrl(QUrl.fromLocalFile(ruta))


def lista_con_checks(items: Iterable[tuple[str, str]], marcados: Iterable[str] = ()) -> QListWidget:
    """Lista con casillas. ``items`` = (clave, texto)."""
    marcados = set(marcados)
    lw = QListWidget()
    lw.setSelectionMode(QAbstractItemView.NoSelection)
    for clave, texto in items:
        it = QListWidgetItem(texto)
        it.setData(Qt.UserRole, clave)
        it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if clave in marcados else Qt.Unchecked)
        lw.addItem(it)
    return lw


def claves_marcadas(lw: QListWidget) -> list[str]:
    return [lw.item(i).data(Qt.UserRole) for i in range(lw.count()) if lw.item(i).checkState() == Qt.Checked]


def marcar_todo(lw: QListWidget, estado: bool) -> None:
    for i in range(lw.count()):
        lw.item(i).setCheckState(Qt.Checked if estado else Qt.Unchecked)


class TablaPlana(QTableWidget):
    """Tabla que SÍ se puede des-seleccionar: clic en un espacio vacío, clic otra vez en la fila elegida, o tecla Esc."""

    def _quitar_seleccion(self) -> None:
        self.clearSelection()
        self.setCurrentCell(-1, -1)

    def mousePressEvent(self, ev):
        if ev.button() == Qt.LeftButton:
            idx = self.indexAt(ev.position().toPoint())
            if not idx.isValid():
                self._quitar_seleccion()
                ev.accept()
                return
            if (ev.modifiers() == Qt.NoModifier and self.selectionMode() == QAbstractItemView.SingleSelection
                    and self.selectionModel().isRowSelected(idx.row(), QModelIndex())
                    and self.state() != QAbstractItemView.EditingState):
                self._quitar_seleccion()
                ev.accept()
                return
        super().mousePressEvent(ev)

    def keyPressEvent(self, ev):
        if ev.key() == Qt.Key_Escape and self.state() != QAbstractItemView.EditingState:
            self._quitar_seleccion()
            ev.accept()
            return
        super().keyPressEvent(ev)


def tabla(columnas: list[str], editable: bool = False) -> QTableWidget:
    t = TablaPlana(0, len(columnas))
    t.setHorizontalHeaderLabels(columnas)
    t.setSelectionBehavior(QAbstractItemView.SelectRows)
    t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.setAlternatingRowColors(True)
    t.verticalHeader().setVisible(False)
    t.horizontalHeader().setStretchLastSection(True)
    if not editable:
        t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    return t


def celda(texto, alineacion=Qt.AlignLeft | Qt.AlignVCenter, editable: bool = False, dato=None) -> QTableWidgetItem:
    it = QTableWidgetItem(str(texto))
    it.setTextAlignment(alineacion)
    if not editable:
        it.setFlags(it.flags() & ~Qt.ItemIsEditable)
    if dato is not None:
        it.setData(Qt.UserRole, dato)
    return it


DERECHA = Qt.AlignRight | Qt.AlignVCenter


def pintar(item: QTableWidgetItem, rol: str) -> None:
    """Pinta una celda con un rol del tema actual (fondo Y texto juntos, para que siempre se lea). «tenue» = texto atenuado."""
    from .apariencia import tema_actual
    t = tema_actual()
    if rol == "tenue":
        item.setForeground(QColor(t.texto_suave))
        return
    fondo, texto = t.rol(rol)
    item.setBackground(QColor(fondo))
    item.setForeground(QColor(texto))


def limpiar(item: QTableWidgetItem) -> None:
    item.setData(Qt.BackgroundRole, None)
    item.setData(Qt.ForegroundRole, None)


def celda_existencia(existencia: Optional[int]) -> QTableWidgetItem:
    """Columna «En existencia»: cuántos hay en verde; ∅ en rojo si no hay; «—» en gris si el producto no se controla."""
    from .apariencia import sin_control_rojo, tema_actual
    t = tema_actual()
    if existencia is None:
        texto, color, tip = ("∅", t.stock_no, "Sin control de inventario") if sin_control_rojo() else ("—", t.stock_nd, "Sin control de inventario")
    elif existencia <= 0:
        texto, color, tip = "∅", t.stock_no, f"Existencia: {existencia}"
    else:
        texto, color, tip = str(existencia), t.stock_si, "En existencia"
    it = celda(texto, Qt.AlignCenter, dato=existencia)
    it.setForeground(QColor(color))
    f = QFont()
    f.setBold(True)
    it.setFont(f)
    it.setToolTip(tip)
    return it


def fila_seleccionada(t: QTableWidget) -> Optional[int]:
    filas = t.selectionModel().selectedRows()
    return filas[0].row() if filas else None


def resolver_proyecto() -> Path:
    return Path(sys.argv[0]).resolve().parent


class FlujoBotones(QLayout):
    """Fila de botones que PASA A LA SIGUIENTE LÍNEA cuando no caben (en vez de ensanchar la ventana)."""

    def __init__(self, parent=None, separacion: int = 8):
        super().__init__(parent)
        self._items: list = []
        self._sep = separacion

    def addItem(self, item):
        self._items.append(item)

    def addStretch(self, *_):          # compatibilidad con QHBoxLayout: aquí no hace falta
        pass

    def count(self):
        return len(self._items)

    def itemAt(self, i):
        return self._items[i] if 0 <= i < len(self._items) else None

    def takeAt(self, i):
        return self._items.pop(i) if 0 <= i < len(self._items) else None

    def expandingDirections(self):
        return Qt.Orientation(0)

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, ancho):
        return self._colocar(QRect(0, 0, ancho, 0), probar=True)

    def setGeometry(self, rect):
        super().setGeometry(rect)
        self._colocar(rect, probar=False)

    def sizeHint(self):
        return self.minimumSize()

    def minimumSize(self):
        m = self.contentsMargins()
        ancho = max((i.minimumSize().width() for i in self._items), default=0)
        alto = max((i.minimumSize().height() for i in self._items), default=0)
        return QSize(ancho + m.left() + m.right(), alto + m.top() + m.bottom())

    def _colocar(self, rect, probar: bool) -> int:
        m = self.contentsMargins()
        x0, y = rect.x() + m.left(), rect.y() + m.top()
        limite = rect.right() - m.right()
        x, alto_linea = x0, 0
        for it in self._items:
            w, h = it.sizeHint().width(), it.sizeHint().height()
            if x > x0 and x + w > limite:
                x, y, alto_linea = x0, y + alto_linea + self._sep, 0
            if not probar:
                it.setGeometry(QRect(QPoint(x, y), it.sizeHint()))
            x += w + self._sep
            alto_linea = max(alto_linea, h)
        return y + alto_linea - rect.y() + m.bottom()
