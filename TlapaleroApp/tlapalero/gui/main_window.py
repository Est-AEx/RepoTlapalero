"""Ventana principal: barra lateral + páginas + deshacer global."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication
from PySide6.QtWidgets import (QApplication, QFrame, QScrollArea, QHBoxLayout, QLabel, QListWidget, QListWidgetItem, QMainWindow, QPushButton,
                               QStackedWidget, QVBoxLayout, QWidget)

from .pages.ajustes import PaginaAjustes
from .pages.catalogo import PaginaCatalogo
from .pages.carteras import PaginaCarteras
from .pages.codigos import PaginaCodigos
from .pages.cotizar import PaginaCotizar
from .pages.intercambio import PaginaIntercambio
from .pages.usuarios import PaginaAuditoria, PaginaUsuarios
from .pages.inventario import PaginaInventario
from .pages.precios import PaginaPrecios
from .pages.pagos import PaginaPagos
from .pages.productos import PaginaProductos
from .pages.sat import PaginaSAT
from .pages.ventas import PaginaVentas
from . import apariencia
from .util import avisar



class VentanaPrincipal(QMainWindow):
    def __init__(self, app):
        super().__init__()
        self.app = app
        apariencia.aplicar(QApplication.instance(), app.prefs)           # tema, letra y márgenes de ESTA computadora
        self.setWindowTitle(f"{app.nombre_programa} — Catálogo")
        pantalla = QGuiApplication.primaryScreen()
        if pantalla is not None:                                          # siempre abre CUADRADA y centrada
            zona = pantalla.availableGeometry()
            lado = apariencia.lado_inicial(zona)
            self.resize(lado, lado)
            self.move(zona.x() + (zona.width() - lado) // 2, zona.y() + (zona.height() - lado) // 2)
        else:
            self.resize(900, 900)

        central = QWidget()
        self.setCentralWidget(central)
        raiz = QHBoxLayout(central)
        raiz.setContentsMargins(0, 0, 0, 0)
        raiz.setSpacing(0)

        izq = QWidget()
        izq.setFixedWidth(190)
        izq.setObjectName("panelIzq")
        lv = QVBoxLayout(izq)
        lv.setContentsMargins(0, 0, 0, 0)
        self.lbl_logo = QLabel()                      # logo del negocio (lo sube el root); oculto si no hay
        self.lbl_logo.setAlignment(Qt.AlignCenter)
        lv.addWidget(self.lbl_logo)
        self.lbl_titulo = QLabel(f"  {app.nombre_programa}")
        self.lbl_titulo.setObjectName("tituloApp")
        lv.addWidget(self.lbl_titulo)
        self.pintar_logo()
        self.barra = QListWidget()
        self.barra.setObjectName("barra")
        lv.addWidget(self.barra, 1)
        self.btn_deshacer = QPushButton("↶  Deshacer cambio")
        self.btn_deshacer.setObjectName("deshacer")
        self.btn_deshacer.clicked.connect(self.deshacer)
        lv.addWidget(self.btn_deshacer)
        raiz.addWidget(izq)

        self.paginas = QStackedWidget()
        raiz.addWidget(self.paginas, 1)
        self.pag = {}
        for clase in (PaginaCatalogo, PaginaPrecios, PaginaCotizar, PaginaVentas, PaginaPagos, PaginaInventario, PaginaCodigos, PaginaCarteras,
                      PaginaProductos, PaginaAjustes, PaginaIntercambio, PaginaSAT, PaginaUsuarios, PaginaAuditoria):
            p = clase(app)
            self.pag[clase.titulo] = p
            # cada página va en un área con desplazamiento: una página ancha ya no obliga a la ventana a ser más grande que la pantalla
            area = QScrollArea()
            area.setWidgetResizable(True)
            area.setFrameShape(QFrame.NoFrame)
            area.setWidget(p)
            self.paginas.addWidget(area)
            self.barra.addItem(QListWidgetItem(clase.titulo))
        for p in self.pag.values():
            apariencia.aplicar_margen(p)
            apariencia.ajustar_etiquetas(p)
        self.setMinimumSize(620, 520)
        self.barra.currentRowChanged.connect(self._cambiar)
        self.barra.setCurrentRow(0)

        app.suscribir(self._catalogo_cambio)
        self.reiniciar = False                      # True al cerrar sesión: el arranque vuelve a pedir el login
        self.lbl_sesion = QLabel()
        self.statusBar().addPermanentWidget(self.lbl_sesion)
        con = getattr(app, "conexion", None)
        self.statusBar().showMessage(f"Conectado al servidor {con.cliente.base}   •   Los cambios se guardan en el servidor" if con else
                                     f"Datos en: {app.rutas.datos}   •   Los cambios se guardan automáticamente")
        self.actualizar_sesion()
        self._actualizar_deshacer()

    # ------------------------------------------------------------------ navegación
    def _cambiar(self, fila: int) -> None:
        if fila >= 0:
            self.paginas.setCurrentIndex(fila)
            pagina = self._pagina_actual()
            if hasattr(pagina, "refrescar"):
                pagina.refrescar()

    def _pagina_actual(self):
        """La página visible (cada una vive dentro de un área con desplazamiento)."""
        area = self.paginas.currentWidget()
        return area.widget() if isinstance(area, QScrollArea) else area

    def actualizar_sesion(self) -> None:
        """Muestra quién tiene la sesión y oculta lo que solo ve el root."""
        u, s = self.app.usuarios, self.app.sesion
        self.lbl_sesion.setText("Sin usuarios (modo abierto)   " if not u.requiere_login else
                                f"👤 {s.usuario if s else '—'}{' (root)' if s and s.es_root else ''}"
                                f"{'  ⚠ contraseña provisional: cámbiala' if s and s.clave_provisional else ''}   ")
        self.lbl_sesion.setStyleSheet(f"color:{apariencia.tema_actual().texto_aviso};font-weight:bold;"
                                      if s and s.clave_provisional else "")
        for p in self.pag.values():
            if hasattr(p, "actualizar_permisos"):
                p.actualizar_permisos()
        ver_audit = (not u.requiere_login) or bool(s and s.es_root)
        for i in range(self.barra.count()):
            if self.barra.item(i).text() == "Auditoría":
                self.barra.item(i).setHidden(not ver_audit)

    def pintar_logo(self) -> None:
        """Logo del negocio arriba del nombre; si no hay logo (o no se puede leer) no ocupa lugar."""
        from PySide6.QtGui import QPixmap
        ruta = self.app.logo()
        pm = QPixmap(ruta) if ruta else QPixmap()
        if pm.isNull():
            self.lbl_logo.clear()
            self.lbl_logo.setVisible(False)
            return
        self.lbl_logo.setPixmap(pm.scaled(170, 70, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.lbl_logo.setVisible(True)

    def aplicar_apariencia(self) -> None:
        """Vuelve a aplicar tema, letra, márgenes y nombre del programa (tras cambiarlos en Configuración)."""
        apariencia.aplicar(QApplication.instance(), self.app.prefs)
        nombre = self.app.nombre_programa
        self.setWindowTitle(f"{nombre} — Catálogo")
        self.lbl_titulo.setText(f"  {nombre}")
        self.pintar_logo()
        for p in self.pag.values():
            apariencia.aplicar_margen(p)
        self.actualizar_sesion()
        self.refrescar_todo()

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
        actual = self._pagina_actual()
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
