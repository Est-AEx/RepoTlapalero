"""Cómo trabaja este programa de escritorio: con sus propios datos («local») o conectado al servidor del negocio.

La elección se guarda en ``<datos>/conexion.json`` (una por computadora) y se puede cambiar desde la pantalla de inicio de sesión.
"""
from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QLabel, QLineEdit, QRadioButton, QVBoxLayout, QPushButton)

from ..core.remoto import ClienteServidor, ErrorServidor, normalizar_url


def leer(datos: Path) -> Optional[dict]:
    try:
        d = json.loads((Path(datos) / "conexion.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if d.get("modo") == "servidor" and d.get("servidor"):
        return {"modo": "servidor", "servidor": str(d["servidor"])}
    if d.get("modo") == "local":
        return {"modo": "local"}
    return None


def guardar(datos: Path, conf: dict) -> None:
    Path(datos).mkdir(parents=True, exist_ok=True)
    (Path(datos) / "conexion.json").write_text(json.dumps(conf, ensure_ascii=False, indent=2), encoding="utf-8")


def probar(url: str) -> str:
    """Texto con el resultado de hablar con el servidor (para el botón «Probar»)."""
    try:
        c = ClienteServidor(url, tiempo=6)
        r = c.pedir("GET", "/salud")
    except ErrorServidor as e:
        return "✗ " + str(e)
    except Exception as e:  # noqa: BLE001
        return f"✗ Respuesta inesperada: {e}"
    return f"✓ Servidor encontrado (versión {r.get('version', '?')})" if isinstance(r, dict) and r.get("estado") == "ok" \
        else "✗ Esa dirección responde, pero no es un servidor TlapOS"


class DialogoConexion(QDialog):
    def __init__(self, parent=None, actual: Optional[dict] = None):
        super().__init__(parent)
        self.setWindowTitle("¿Cómo quieres trabajar?")
        self.resize(460, 280)
        v = QVBoxLayout(self)
        self.r_srv = QRadioButton("Conectarme al servidor del negocio (recomendado: todos ven los mismos datos)")
        self.r_local = QRadioButton("Trabajar solo en esta computadora (sus propios datos)")
        self.url = QLineEdit((actual or {}).get("servidor", ""))
        self.url.setPlaceholderText("Dirección del servidor, por ejemplo 192.168.1.4")
        self.estado = QLabel()
        self.estado.setWordWrap(True)
        b = QPushButton("Probar conexión")
        b.clicked.connect(lambda: self.estado.setText(probar(self.url.text()) if self.url.text().strip() else "Escribe la dirección."))
        for w in (self.r_srv, self.url, b, self.estado, self.r_local):
            v.addWidget(w)
        (self.r_local if (actual or {}).get("modo") == "local" else self.r_srv).setChecked(True)
        self.r_srv.toggled.connect(lambda on: (self.url.setEnabled(on), b.setEnabled(on)))
        self.url.setEnabled(self.r_srv.isChecked())
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._ok)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def _ok(self) -> None:
        if self.r_srv.isChecked():
            try:
                normalizar_url(self.url.text())
            except ErrorServidor as e:
                self.estado.setText("✗ " + str(e))
                return
        self.accept()

    def resultado(self) -> dict:
        if self.r_srv.isChecked():
            return {"modo": "servidor", "servidor": normalizar_url(self.url.text())}
        return {"modo": "local"}
