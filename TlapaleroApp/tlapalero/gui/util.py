"""Utilidades comunes de la GUI."""
from __future__ import annotations

import functools
import os
import subprocess
import sys
from pathlib import Path
from typing import Callable, Iterable, Optional

from PySide6.QtCore import Qt, QUrl
from PySide6.QtGui import QDesktopServices
from PySide6.QtWidgets import (QAbstractItemView, QListWidget, QListWidgetItem, QMessageBox, QTableWidget,
                               QTableWidgetItem, QWidget)

from ..core.gestion import ErrorGestion
from ..core.precios import ErrorPrecios

ERRORES = (ErrorGestion, ErrorPrecios, ValueError)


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


def tabla(columnas: list[str], editable: bool = False) -> QTableWidget:
    t = QTableWidget(0, len(columnas))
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


def fila_seleccionada(t: QTableWidget) -> Optional[int]:
    filas = t.selectionModel().selectedRows()
    return filas[0].row() if filas else None


def resolver_proyecto() -> Path:
    return Path(sys.argv[0]).resolve().parent
