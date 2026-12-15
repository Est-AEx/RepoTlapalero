"""Página: configuración general, colores, códigos especiales, respaldos."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout,
                               QWidget, QDialogButtonBox, QInputDialog, QListWidget)

from ...core.gestion import CLAVES_COLOR
from ...storage.migrar import exportar_formato_prototipo
from ..util import abrir_ruta, avisar, celda, confirmar, fila_seleccionada, seguro, tabla

NOMBRES_COLOR = {
    "fondo": "Fondo de la celda", "texto": "Texto", "texto_claro": "Texto claro", "encabezado": "Encabezado",
    "barra": "Barra", "borde": "Borde", "pie": "Pie", "titulo": "Título", "subtitulo": "Subtítulo",
    "linea_separadora": "Línea separadora", "numero_pagina": "Número de página", "pie_pagina": "Pie de página",
    "fondo_pagina": "Fondo de página",
}


def _qcolor(rgb) -> QColor:
    return QColor.fromRgbF(*[max(0.0, min(1.0, float(x))) for x in rgb[:3]])


class TabGeneral(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        v = QVBoxLayout(self)
        f = QFormLayout()
        self.ed_prefijo = QLineEdit()
        self.sp_cols, self.sp_filas = QSpinBox(), QSpinBox()
        for s in (self.sp_cols, self.sp_filas):
            s.setRange(1, 12)
        self.m = {k: QDoubleSpinBox() for k in ("izquierdo", "superior", "derecho", "inferior")}
        for s in self.m.values():
            s.setRange(0, 200)
        f.addRow("Prefijo del código numérico:", self.ed_prefijo)
        f.addRow("Códigos por fila (catálogo normal):", self.sp_cols)
        f.addRow("Filas por página (catálogo normal):", self.sp_filas)
        for k, s in self.m.items():
            f.addRow(f"Margen {k}:", s)
        v.addLayout(f)
        b = QPushButton("Guardar cambios")
        b.setObjectName("primario")
        b.clicked.connect(self.guardar)
        v.addWidget(b, 0, Qt.AlignLeft)
        v.addStretch()
        v.addWidget(QLabel("<i>El catálogo simplificado y la lista de precios usan siempre 6 × 12 por página.</i>"))

    def refrescar(self) -> None:
        c = self.app.catalogo
        self.ed_prefijo.setText(c.PREFIJO_CODIGO_NUMERICO)
        self.sp_cols.setValue(int(c.CODIGOS_POR_FILA))
        self.sp_filas.setValue(int(c.CODIGOS_POR_COLUMNA))
        for k, v in zip(self.m, (c.MARGEN_IZQUIERDO, c.MARGEN_SUPERIOR, c.MARGEN_DERECHO, c.MARGEN_INFERIOR)):
            self.m[k].setValue(float(v))

    @seguro
    def guardar(self) -> None:
        g = self.app.gestion
        with self.app.modificar("configuración general"):
            g.set_prefijo(self.ed_prefijo.text())
            g.set_dimensiones(self.sp_cols.value(), self.sp_filas.value())
            g.set_margenes(*[self.m[k].value() for k in ("izquierdo", "superior", "derecho", "inferior")])
        avisar(self, "Configuración guardada.")


class TabColores(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        v = QVBoxLayout(self)
        f = QHBoxLayout()
        self.c_mat = QComboBox()
        self.c_mat.currentIndexChanged.connect(self._pintar)
        f.addWidget(QLabel("Material:"))
        f.addWidget(self.c_mat, 1)
        b1, b2 = QPushButton("Copiar colores de otro material…"), QPushButton("Restablecer")
        b1.clicked.connect(self.copiar)
        b2.clicked.connect(self.restablecer)
        f.addWidget(b1)
        f.addWidget(b2)
        v.addLayout(f)
        self.t = tabla(["Elemento", "Color"])
        self.t.setColumnWidth(0, 220)
        self.t.doubleClicked.connect(self.cambiar)
        v.addWidget(self.t, 1)
        v.addWidget(QLabel("<i>Haz doble clic en un elemento para elegir su color.</i>"))

    def refrescar(self) -> None:
        actual = self.c_mat.currentData()
        self.c_mat.blockSignals(True)
        self.c_mat.clear()
        for m in self.app.gestion.listar_materiales():
            self.c_mat.addItem(f"{m['clave']} — {m['nombre']}", m["clave"])
        self.c_mat.setCurrentIndex(max(self.c_mat.findData(actual), 0))
        self.c_mat.blockSignals(False)
        self._pintar()

    def _pintar(self) -> None:
        col = self.app.gestion.get_colores(self.c_mat.currentData() or "")
        self.t.setRowCount(len(CLAVES_COLOR))
        for i, k in enumerate(CLAVES_COLOR):
            rgb = col.get(k)
            self.t.setItem(i, 0, celda(NOMBRES_COLOR.get(k, k), dato=k))
            it = celda("" if rgb is None else "    " + "  ".join(f"{x:.2f}" for x in rgb[:3]))
            if rgb is not None:
                q = _qcolor(rgb)
                it.setBackground(q)
                it.setForeground(QColor("white") if q.lightness() < 128 else QColor("black"))
            self.t.setItem(i, 1, it)

    @seguro
    def cambiar(self, *_a) -> None:
        f = fila_seleccionada(self.t)
        mat = self.c_mat.currentData()
        if f is None or not mat:
            return
        clave = self.t.item(f, 0).data(Qt.UserRole)
        actual = self.app.gestion.get_colores(mat).get(clave, [0.5, 0.5, 0.5])
        q = QColorDialog.getColor(_qcolor(actual), self, f"Color: {NOMBRES_COLOR.get(clave, clave)}")
        if q.isValid():
            self.app.gestion.set_color(mat, clave, [q.redF(), q.greenF(), q.blueF()])

    @seguro
    def copiar(self) -> None:
        mat = self.c_mat.currentData()
        otros = [m for m in self.app.catalogo.materiales() if m != mat]
        op, ok = QInputDialog.getItem(self, "Copiar colores", "Copiar desde el material:", otros, 0, False)
        if ok:
            self.app.gestion.copiar_colores(op, mat)

    @seguro
    def restablecer(self) -> None:
        if confirmar(self, "¿Restablecer los colores de este material a los predeterminados?"):
            self.app.gestion.restablecer_colores(self.c_mat.currentData())


class DialogoAgregado(QDialog):
    def __init__(self, parent, app, base: dict | None = None):
        super().__init__(parent)
        b = base or {}
        self.setWindowTitle("Código especial")
        f = QFormLayout(self)
        self.c_mat = QComboBox()
        for m in app.gestion.listar_materiales():
            self.c_mat.addItem(f"{m['clave']} — {m['nombre']}", m["clave"])
        self.c_mat.setCurrentIndex(max(self.c_mat.findData(b.get("material")), 0))
        self.ed_sub = QLineEdit(b.get("subtipo_despues", ""))
        self.ed_sub.setPlaceholderText("Aparece después de este subtipo (2 caracteres)")
        self.ed_cod = QLineEdit(b.get("codigo_barras_venta", ""))
        self.ed_desc = QLineEdit(b.get("descripcion", ""))
        self.ed_img = QLineEdit(b.get("nombre_imagen", ""))
        self.ed_img.setPlaceholderText("Nombre de la foto, sin extensión (carpeta AGREGADOS/<material>)")
        f.addRow("Material:", self.c_mat)
        f.addRow("Después del subtipo:", self.ed_sub)
        f.addRow("Código de barras de venta:", self.ed_cod)
        f.addRow("Descripción:", self.ed_desc)
        f.addRow("Imagen:", self.ed_img)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        f.addRow(bb)

    def datos(self) -> dict:
        return dict(material=self.c_mat.currentData(), subtipo_despues=self.ed_sub.text(),
                    codigo_barras_venta=self.ed_cod.text(), descripcion=self.ed_desc.text(), nombre_imagen=self.ed_img.text())


class TabEspeciales(QWidget):
    """Códigos agregados y códigos a evitar."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<b>Códigos especiales agregados</b> (productos con código de barras propio)"))
        self.t = tabla(["Material", "Después del subtipo", "Código de barras", "Descripción", "Imagen"])
        v.addWidget(self.t, 1)
        h = QHBoxLayout()
        for texto, fn in (("Agregar…", self.agregar), ("Editar…", self.editar), ("Eliminar", self.eliminar)):
            b = QPushButton(texto)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch()
        v.addLayout(h)
        v.addWidget(QLabel("<b>Códigos a evitar</b> (no aparecen en catálogos ni listas)"))
        h2 = QHBoxLayout()
        self.lw = QListWidget()
        self.lw.setMaximumHeight(110)
        h2.addWidget(self.lw, 1)
        col = QVBoxLayout()
        b1, b2 = QPushButton("Evitar un código…"), QPushButton("Volver a permitir")
        b1.clicked.connect(self.evitar)
        b2.clicked.connect(self.permitir)
        col.addWidget(b1)
        col.addWidget(b2)
        col.addStretch()
        h2.addLayout(col)
        v.addLayout(h2)

    def refrescar(self) -> None:
        ag = self.app.config.get("codigos_agregados", [])
        self.t.setRowCount(len(ag))
        for i, a in enumerate(ag):
            for c, k in enumerate(("material", "subtipo_despues", "codigo_barras_venta", "descripcion", "nombre_imagen")):
                self.t.setItem(i, c, celda(a.get(k, "")))
        self.lw.clear()
        for c in self.app.config.get("codigos_a_evitar", []):
            self.lw.addItem(f"{c} — {self.app.catalogo.generar_clave_mostrar(c)}")

    @seguro
    def agregar(self) -> None:
        d = DialogoAgregado(self, self.app)
        if d.exec() == QDialog.Accepted:
            self.app.gestion.agregar_codigo_agregado(**d.datos())

    @seguro
    def editar(self) -> None:
        f = fila_seleccionada(self.t)
        if f is None:
            return avisar(self, "Selecciona un código especial.")
        d = DialogoAgregado(self, self.app, self.app.config["codigos_agregados"][f])
        if d.exec() == QDialog.Accepted:
            self.app.gestion.editar_codigo_agregado(f, **d.datos())

    @seguro
    def eliminar(self) -> None:
        f = fila_seleccionada(self.t)
        if f is None:
            return avisar(self, "Selecciona un código especial.")
        if confirmar(self, "¿Eliminar este código especial?"):
            self.app.gestion.eliminar_codigo_agregado(f)

    @seguro
    def evitar(self) -> None:
        texto, ok = QInputDialog.getText(self, "Evitar código", "Código (4 caracteres):")
        if ok and texto.strip():
            self.app.gestion.evitar_codigo(texto)

    @seguro
    def permitir(self) -> None:
        it = self.lw.currentItem()
        if it:
            self.app.gestion.permitir_codigo(it.text().split()[0])


class TabDatos(QWidget):
    def __init__(self, app):
        super().__init__()
        self.app = app
        v = QVBoxLayout(self)
        self.lbl = QLabel()
        self.lbl.setTextFormat(Qt.RichText)
        self.lbl.setWordWrap(True)
        v.addWidget(self.lbl)
        h = QHBoxLayout()
        for texto, fn in (("Abrir carpeta de datos", lambda: abrir_ruta(self.app.rutas.datos)),
                          ("Exportar al formato del prototipo…", self.exportar)):
            b = QPushButton(texto)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch()
        v.addLayout(h)
        v.addWidget(QLabel("<b>Respaldos de la configuración</b> (se crean solos al guardar cambios)"))
        self.lw = QListWidget()
        v.addWidget(self.lw, 1)
        b = QPushButton("Restaurar el respaldo seleccionado")
        b.clicked.connect(self.restaurar)
        v.addWidget(b, 0, Qt.AlignLeft)

    def refrescar(self) -> None:
        r = self.app.gestion.resumen()
        self.lbl.setText(
            f"<b>Carpeta de datos:</b> {self.app.rutas.datos}<br>"
            f"<b>Materiales:</b> {r['materiales']} &nbsp; <b>Subtipos:</b> {r['subtipos']} &nbsp; "
            f"<b>Códigos válidos:</b> {r['codigos_validos']} &nbsp; <b>Con precio:</b> {r['precios_capturados']}<br>"
            f"<b>Códigos a evitar:</b> {r['codigos_a_evitar']} &nbsp; <b>Especiales:</b> {r['codigos_agregados']} "
            f"&nbsp; <b>Página:</b> {r['pagina']}")
        self.lw.clear()
        for p in self.app.config_store.listar_respaldos()[:30]:
            self.lw.addItem(p.name)

    @seguro
    def exportar(self) -> None:
        d = QFileDialog.getExistingDirectory(self, "Carpeta de destino", str(self.app.rutas.salidas))
        if d:
            r = exportar_formato_prototipo(self.app.config, self.app.precios, d)
            avisar(self, f"Se escribieron config_data.json y precios.json ({r['codigos']} códigos) en:\n{r['carpeta']}")

    @seguro
    def restaurar(self) -> None:
        it = self.lw.currentItem()
        if not it:
            return avisar(self, "Selecciona un respaldo.")
        ruta = self.app.rutas.respaldos / it.text()
        if confirmar(self, f"¿Restaurar {it.text()}? El estado actual también se respalda."):
            self.app.restaurar_respaldo(ruta)


class PaginaAjustes(QWidget):
    titulo = "Configuración"

    def __init__(self, app):
        super().__init__()
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<h2>Configuración</h2>"))
        self.tabs = QTabWidget()
        self.pestanas = [(TabGeneral(app), "General"), (TabColores(app), "Colores"),
                         (TabEspeciales(app), "Códigos especiales y evitados"), (TabDatos(app), "Datos y respaldos")]
        for w, n in self.pestanas:
            self.tabs.addTab(w, n)
        v.addWidget(self.tabs, 1)
        self.refrescar()

    def refrescar(self) -> None:
        for w, _ in self.pestanas:
            w.refrescar()
