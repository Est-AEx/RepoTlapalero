"""Ventana principal: barra lateral + páginas + deshacer global."""
from __future__ import annotations

from PySide6.QtWidgets import (QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .pages.ajustes import PaginaAjustes
from .pages.catalogo import PaginaCatalogo
from .pages.carteras import PaginaCarteras
from .pages.cotizar import PaginaCotizar
from .pages.intercambio import PaginaIntercambio
from .pages.usuarios import PaginaAuditoria, PaginaUsuarios
from .pages.inventario import PaginaInventario
from .pages.precios import PaginaPrecios
from .pages.productos import PaginaProductos
from .pages.sat import PaginaSAT
from .pages.ventas import PaginaVentas
from .util import avisar

ESTILO = """
QMainWindow, QWidget { font-size: 13px; }
QListWidget#barra { background: #20324a; color: #dfe8f3; border: none; font-size: 15px; outline: 0; }
QListWidget#barra::item { padding: 14px 18px; }
QListWidget#barra::item:selected { background: #2f4d73; color: white; border-left: 4px solid #f2b134; }
QListWidget#barra:disabled { color: #8fa0b5; }
QPushButton { padding: 6px 14px; }
QPushButton#primario { background: #2f6fba; color: white; font-weight: bold; border: 1px solid #25588f; border-radius: 4px; padding: 7px 18px; }
QPushButton#primario:disabled { background: #9db6d4; border-color: #9db6d4; }
QLabel#total { font-size: 16px; font-weight: bold; }
QHeaderView::section { background: #e6ebf2; padding: 5px; border: none; border-right: 1px solid #cfd6e0; font-weight: bold; }
QTableWidget { gridline-color: #e1e5ea; }
"""


class VentanaPrincipal(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        self.setWindowTitle("Tlapalería — Catálogo")
        self.resize(1180, 760)
        self.setStyleSheet(ESTILO)

        central = QWidget()
        self.setCentralWidget(central)
        raiz = QHBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        izq = QWidget()
        izq.setFixedWidth(190)
        izq.setStyleSheet("background:#20324a;")
        lv = QVBoxLayout(izq)
        lv.setContentsMargins(0, 0, 0, 0)
        titulo = QLabel("  TLAPALERÍA")
        titulo.setStyleSheet("color:#f2b134; font-size:16px; font-weight:bold; padding:18px 0 10px 8px;")
        lv.addWidget(titulo)
        self.barra = QListWidget()
        self.barra.setObjectName("barra")
        lv.addWidget(self.barra, 1)
        self.btn_deshacer = QPushButton("↶  Deshacer cambio")
        self.btn_deshacer.setStyleSheet("margin:10px; background:#3a5578; color:white; border:none; padding:9px;")
        self.btn_deshacer.clicked.connect(self.deshacer)
        lv.addWidget(self.btn_deshacer)
        raiz.addWidget(izq)

        self.paginas = QStackedWidget()
        raiz.addWidget(self.paginas, 1)
        self.pag = {}
        for clase in (PaginaCatalogo, PaginaPrecios, PaginaCotizar, PaginaVentas, PaginaInventario, PaginaCarteras,
                      PaginaProductos, PaginaAjustes, PaginaIntercambio, PaginaSAT, PaginaUsuarios, PaginaAuditoria):
            p = clase(app)
            self.pag[clase.titulo] = p
            self.paginas.addWidget(p)
            self.barra.addItem(QListWidgetItem(clase.titulo))
        self.barra.currentRowChanged.connect(self._cambiar)
        self.barra.setCurrentRow(0)

        app.suscribir(self._catalogo_cambio)
        self.reiniciar = False                      # True al cerrar sesión: el arranque vuelve a pedir el login
        self.lbl_sesion = QLabel()
        self.statusBar().addPermanentWidget(self.lbl_sesion)
        self.statusBar().showMessage(f"Datos en: {app.rutas.datos}   •   Los cambios se guardan automáticamente")
        self.actualizar_sesion()
        self._actualizar_deshacer()

    # ------------------------------------------------------------------ navegación
    def _cambiar(self, fila: int) -> None:
        if fila >= 0:
            self.paginas.setCurrentIndex(fila)
            pagina = self.paginas.currentWidget()
            if hasattr(pagina, "refrescar"):
                pagina.refrescar()

    def actualizar_sesion(self) -> None:
        """Muestra quién tiene la sesión y oculta lo que solo ve el root."""
        u, s = self.app.usuarios, self.app.sesion
        self.lbl_sesion.setText("Sin usuarios (modo abierto)   " if not u.requiere_login else
                                f"👤 {s.usuario if s else '—'}{' (root)' if s and s.es_root else ''}"
                                f"{'  ⚠ contraseña provisional: cámbiala' if s and s.clave_provisional else ''}   ")
        self.lbl_sesion.setStyleSheet("color:#b26a00;font-weight:bold;" if s and s.clave_provisional else "")
        ver_audit = (not u.requiere_login) or bool(s and s.es_root)
        for i in range(self.barra.count()):
            if self.barra.item(i).text() == "Auditoría":
                self.barra.item(i).setHidden(not ver_audit)

    def cerrar_sesion(self) -> None:
        self.app.usuarios.logout()
        self.reiniciar = True
        self.close()

    def refrescar_todo(self) -> None:
        for pagina in self.pag.values():
            if hasattr(pagina, "refrescar"):
                pagina.refrescar()

    def ir_a(self, titulo: str, pestana: str = "") -> None:
        """Salta a una página por su título (y opcionalmente a una de sus pestañas)."""
        for i in range(self.barra.count()):
            if self.barra.item(i).text() == titulo:
                self.barra.setCurrentRow(i)
                break
        pagina = self.pag.get(titulo)
        if pestana and hasattr(pagina, "mostrar_pestana"):
            pagina.mostrar_pestana(pestana)

    def bloquear_navegacion(self, bloquear: bool) -> None:
        """Mientras se genera un PDF no se permite editar el catálogo."""
        self.barra.setEnabled(not bloquear)
        self.btn_deshacer.setEnabled(not bloquear and self.app.puede_deshacer())

    # -------------------------------------------------------------------- cambios
    def _catalogo_cambio(self, descripcion: str) -> None:
        """El catálogo o los precios cambiaron: refresca las páginas que muestran esos datos."""
        actual = self.paginas.currentWidget()
        if hasattr(actual, "refrescar") and descripcion != "precios":
            actual.refrescar()
        self._actualizar_deshacer()
        self.statusBar().showMessage(f"Guardado: {descripcion}", 4000)

    def _actualizar_deshacer(self) -> None:
        self.btn_deshacer.setEnabled(self.app.puede_deshacer())

    def deshacer(self) -> None:
        d = self.app.deshacer()
        if d is None:
            avisar(self, "No hay cambios al catálogo por deshacer en esta sesión.\n"
                         "(Los cambios de precios se deshacen desde la pestaña Precios.)")
        self._actualizar_deshacer()

    def closeEvent(self, ev) -> None:
        try:
            self.app.cerrar()
        finally:
            super().closeEvent(ev)
