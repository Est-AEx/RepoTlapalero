"""Página: configuración general, colores, códigos especiales, respaldos."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QColorDialog, QComboBox, QDialog, QDoubleSpinBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QLabel, QLineEdit, QPushButton, QSpinBox, QTabWidget, QVBoxLayout,
                               QWidget, QDialogButtonBox, QInputDialog, QListWidget)

from ...core.gestion import CLAVES_COLOR
from ...storage.migrar import exportar_formato_prototipo
from ...core.preferencias import MARGEN_MAX, MARGEN_MIN, TAM_LETRA
from ..temas import TEMAS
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


NOMBRES_LETRA = {"pequena": "Pequeña", "normal": "Normal", "grande": "Grande", "muy_grande": "Muy grande"}


class TabApariencia(QWidget):
    """Tema de color, tamaño de letra, márgenes y nombre del programa. Lo visual es de ESTA computadora; el nombre es del negocio."""

    def __init__(self, app):
        super().__init__()
        self.app = app
        self._cargando = True
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.c_tema = QComboBox()
        for clave, t in TEMAS.items():
            self.c_tema.addItem(t.nombre, clave)
        self.muestras = QHBoxLayout()
        self.lbl_muestras: list[QLabel] = []
        for _ in range(7):
            m = QLabel()
            m.setFixedSize(34, 22)
            self.lbl_muestras.append(m)
            self.muestras.addWidget(m)
        self.muestras.addStretch(1)
        self.c_letra = QComboBox()
        for clave, nombre in NOMBRES_LETRA.items():
            self.c_letra.addItem(f"{nombre} ({TAM_LETRA[clave]} px)", clave)
        self.sp_margen = QSpinBox()
        self.sp_margen.setRange(MARGEN_MIN, MARGEN_MAX)
        self.sp_margen.setSuffix(" px")
        self.chk_nd = QCheckBox("Mostrar ∅ en rojo también en los productos que no llevan control de inventario (si no, se muestra «—»)")
        self.ed_nombre = QLineEdit()
        self.ed_nombre.setMaxLength(30)
        b_nombre = QPushButton("Guardar nombre")
        fila_nombre = QHBoxLayout()
        fila_nombre.addWidget(self.ed_nombre, 1)
        fila_nombre.addWidget(b_nombre)
        form.addRow("Tema de color:", self.c_tema)
        form.addRow("Colores del tema:", self.muestras)
        form.addRow("Tamaño de letra:", self.c_letra)
        form.addRow("Margen de las ventanas:", self.sp_margen)
        form.addRow("", self.chk_nd)
        form.addRow("Nombre del programa:", fila_nombre)
        self.lbl_logo = QLabel()
        self.b_logo = QPushButton("Elegir logo…")
        self.b_logo_quitar = QPushButton("Quitar logo")
        fila_logo = QHBoxLayout()
        fila_logo.addWidget(self.lbl_logo, 1)
        fila_logo.addWidget(self.b_logo)
        fila_logo.addWidget(self.b_logo_quitar)
        form.addRow("Logo del negocio:", fila_logo)
        self.lbl_permiso = QLabel("<i>El nombre, los datos, el descuento y el logo del negocio solo los cambia el root; "
                                  "aquí los ves como los dejó.</i>")
        form.addRow("", self.lbl_permiso)
        v.addLayout(form)
        b_rest = QPushButton("Restablecer la apariencia")
        v.addWidget(b_rest, 0, Qt.AlignLeft)
        v.addWidget(QLabel("<i>El tema, la letra y los márgenes se guardan solo en esta computadora y se aplican al instante. "
                           "El nombre del programa es del negocio: lo ven todos (por defecto «TlapOS»).</i>"))
        v.addStretch(1)
        self.c_tema.currentIndexChanged.connect(lambda *_: self._cambio())
        self.c_letra.currentIndexChanged.connect(lambda *_: self._cambio())
        self.sp_margen.valueChanged.connect(lambda *_: self._cambio())
        self.chk_nd.toggled.connect(lambda *_: self._cambio())
        b_nombre.clicked.connect(self.guardar_nombre)
        self.b_nombre = b_nombre
        self.b_logo.clicked.connect(self.elegir_logo)
        self.b_logo_quitar.clicked.connect(self.quitar_logo)
        self.ed_nombre.returnPressed.connect(self.guardar_nombre)
        b_rest.clicked.connect(self.restablecer)
        self.refrescar()

    def _muestras(self) -> None:
        t = TEMAS[self.c_tema.currentData()]
        colores = [(t.fondo, "fondo"), (t.superficie, "superficie"), (t.acento, "acento"), (t.barra, "barra lateral"),
                   (t.rol("ok")[0], "ok"), (t.rol("bajo")[0], "por agotarse"), (t.rol("agotado")[0], "agotado")]
        for lbl, (c, nombre) in zip(self.lbl_muestras, colores):
            lbl.setStyleSheet(f"background:{c}; border:1px solid {t.borde};")
            lbl.setToolTip(nombre)

    def refrescar(self) -> None:
        self._cargando = True
        pr = self.app.prefs
        self.c_tema.setCurrentIndex(self.c_tema.findData(pr.get("tema")))
        self.c_letra.setCurrentIndex(self.c_letra.findData(pr.get("tam_letra")))
        self.sp_margen.setValue(pr.get("margen"))
        self.chk_nd.setChecked(pr.get("sin_control_como_agotado"))
        self.ed_nombre.setText(self.app.nombre_programa)
        self._muestras()
        self._cargando = False
        self.actualizar_permisos()

    def _aplicar(self) -> None:
        ventana = self.window()
        if hasattr(ventana, "aplicar_apariencia"):
            ventana.aplicar_apariencia()

    def _cambio(self) -> None:
        if self._cargando:
            return
        self._muestras()
        try:
            self.app.prefs.set(tema=self.c_tema.currentData(), tam_letra=self.c_letra.currentData(), margen=self.sp_margen.value(),
                               sin_control_como_agotado=self.chk_nd.isChecked())
        except ValueError as e:
            return avisar(self, str(e))
        self._aplicar()

    def actualizar_permisos(self) -> None:
        """Nombre y logo: solo el root los edita; los demás los ven."""
        puede = self.app.puede_configurar_negocio
        for w in (self.ed_nombre, self.b_nombre, self.b_logo, self.b_logo_quitar):
            w.setEnabled(puede)
        self.lbl_permiso.setVisible(not puede)
        self.ed_nombre.setText(self.app.nombre_programa)
        ruta = self.app.logo()
        from PySide6.QtGui import QPixmap
        pm = QPixmap(ruta) if ruta else QPixmap()
        if pm.isNull():
            self.lbl_logo.setPixmap(QPixmap())
            self.lbl_logo.setText("(sin logo)")
        else:
            self.lbl_logo.setPixmap(pm.scaled(160, 60, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.b_logo_quitar.setEnabled(puede and bool(ruta))

    @seguro
    def elegir_logo(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Logo del negocio", "", "Imágenes (*.png *.jpg *.jpeg *.webp *.gif *.bmp)")
        if not ruta:
            return
        self.app.marca.guardar_logo(open(ruta, "rb").read())
        self._aplicar()
        self.actualizar_permisos()

    @seguro
    def quitar_logo(self) -> None:
        if confirmar(self, "¿Quitar el logo del negocio?"):
            self.app.marca.quitar_logo()
            self._aplicar()
            self.actualizar_permisos()

    @seguro
    def guardar_nombre(self) -> None:
        self.app.ventas.guardar_datos_negocio(nombre_programa=self.ed_nombre.text())
        self._aplicar()
        self.ed_nombre.setText(self.app.nombre_programa)

    def restablecer(self) -> None:
        if confirmar(self, "¿Volver al tema, letra y márgenes originales?"):
            self.app.prefs.restablecer()
            self.refrescar()
            self._aplicar()


class PaginaAjustes(QWidget):
    titulo = "Configuración"

    def __init__(self, app):
        super().__init__()
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<h2>Configuración</h2>"))
        self.tabs = QTabWidget()
        self.pestanas = [(TabApariencia(app), "Apariencia"), (TabGeneral(app), "General"), (TabColores(app), "Colores"),
                         (TabEspeciales(app), "Códigos especiales y evitados"), (TabDatos(app), "Datos y respaldos")]
        for w, n in self.pestanas:
            self.tabs.addTab(w, n)
        v.addWidget(self.tabs, 1)
        self.refrescar()

    def refrescar(self) -> None:
        for w, _ in self.pestanas:
            w.refrescar()
