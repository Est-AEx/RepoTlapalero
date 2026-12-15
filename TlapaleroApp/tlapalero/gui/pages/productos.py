"""Página: materiales, subtipos (productos), medidas e imágenes."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QLabel,
                               QLineEdit, QPushButton, QSplitter, QTabWidget, QVBoxLayout, QWidget)

from ..util import (avisar, celda, claves_marcadas, confirmar, fila_seleccionada, lista_con_checks, marcar_todo,
                    seguro, tabla)


def _botones(dialogo: QDialog, texto_ok: str = "Guardar") -> QDialogButtonBox:
    bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
    bb.button(QDialogButtonBox.Ok).setText(texto_ok)
    bb.button(QDialogButtonBox.Cancel).setText("Cancelar")
    bb.accepted.connect(dialogo.accept)
    bb.rejected.connect(dialogo.reject)
    return bb


# =============================================================== diálogos
class DialogoMaterial(QDialog):
    def __init__(self, parent, app, material: dict | None = None):
        super().__init__(parent)
        self.app, self.material = app, material
        self.setWindowTitle("Editar material" if material else "Nuevo material")
        self.resize(440, 220)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_abrev = QLineEdit(material["abreviatura"] if material else "")
        self.ed_abrev.setPlaceholderText("Nombre corto; también es el nombre de su carpeta de fotos")
        self.ed_nombre = QLineEdit(material["nombre"] if material else "")
        self.ed_titulo = QLineEdit(material["titulo"] if material else "")
        self.ed_titulo.setPlaceholderText("(igual al nombre)")
        self.c_sistema = QComboBox()
        for s in app.config.get("medidas", {}):
            self.c_sistema.addItem(s)
        if material:
            self.c_sistema.setCurrentText(material["sistema_medidas"])
        form.addRow("Abreviatura:", self.ed_abrev)
        form.addRow("Nombre a mostrar:", self.ed_nombre)
        form.addRow("Título de página:", self.ed_titulo)
        form.addRow("Sistema de medidas:", self.c_sistema)
        v.addLayout(form)
        if not material:
            libre = app.gestion.siguiente_material_libre()
            v.addWidget(QLabel(f"Se le asignará la clave <b>{libre or '(ninguna libre)'}</b>. "
                               "Después elige sus subtipos y medidas con «Subtipos y medidas…»."))
        v.addWidget(_botones(self))

    def datos(self) -> dict:
        return dict(abreviatura=self.ed_abrev.text(), nombre=self.ed_nombre.text(),
                    titulo=self.ed_titulo.text() or None, sistema=self.c_sistema.currentText())


class DialogoRestriccionesMaterial(QDialog):
    """Qué medidas y qué subtipos (productos) tiene un material."""

    def __init__(self, parent, app, material: str):
        super().__init__(parent)
        self.app, self.material = app, material
        c = app.config
        self.setWindowTitle(f"Subtipos y medidas del material {material} — {c['dic_categoria_mostrar'].get(material, '')}")
        self.resize(760, 560)
        v = QVBoxLayout(self)
        h = QHBoxLayout()
        sistema = app.catalogo.obtener_sistema_medidas(material)
        medidas = c["medidas"].get(sistema, {})
        actuales_m = c.get("restricciones_material", {}).get(material, [])
        izq = QVBoxLayout()
        izq.addWidget(QLabel(f"<b>Medidas permitidas</b> (sistema «{sistema}»)"))
        self.l_med = lista_con_checks(
            [(k, f"{k} — {medidas['mostrar'].get(k, k)}") for k in sorted(medidas.get("numerico", {}))], actuales_m)
        izq.addWidget(self.l_med)
        bm = QHBoxLayout()
        a, b = QPushButton("Todas"), QPushButton("Ninguna")
        a.clicked.connect(lambda: marcar_todo(self.l_med, True))
        b.clicked.connect(lambda: marcar_todo(self.l_med, False))
        bm.addWidget(a)
        bm.addWidget(b)
        izq.addLayout(bm)
        der = QVBoxLayout()
        der.addWidget(QLabel("<b>Subtipos (productos) de este material</b>"))
        self.ed_filtro = QLineEdit()
        self.ed_filtro.setPlaceholderText("Filtrar…")
        der.addWidget(self.ed_filtro)
        actuales_s = c.get("restricciones_material_subtipo", {}).get(material, [])
        # en uso (de cualquier material) + los ya asignados a este
        en_uso = {s["clave"]: s for s in app.gestion.listar_subtipos() if s["materiales"] or s["medidas"]}
        items = [(k, f"{k} — {s['nombre']}") for k, s in sorted(en_uso.items())]
        self.l_sub = lista_con_checks(items, actuales_s)
        der.addWidget(self.l_sub)
        self.ed_filtro.textChanged.connect(self._filtrar)
        h.addLayout(izq, 1)
        h.addLayout(der, 2)
        v.addLayout(h)
        v.addWidget(QLabel("<i>¿Necesitas un producto que no está en la lista? Créalo primero en la pestaña Subtipos.</i>"))
        v.addWidget(_botones(self))

    def _filtrar(self, texto: str) -> None:
        t = texto.strip().lower()
        for i in range(self.l_sub.count()):
            self.l_sub.item(i).setHidden(bool(t) and t not in self.l_sub.item(i).text().lower())

    def resultado(self):
        return claves_marcadas(self.l_med), claves_marcadas(self.l_sub)


class DialogoSubtipo(QDialog):
    def __init__(self, parent, app, subtipo: dict | None = None):
        super().__init__(parent)
        self.app, self.subtipo = app, subtipo
        self.setWindowTitle("Editar subtipo" if subtipo else "Nuevo subtipo (producto)")
        self.resize(480, 560)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_abrev = QLineEdit(subtipo["abreviatura"] if subtipo else "")
        self.ed_nombre = QLineEdit(subtipo["nombre"] if subtipo else "")
        form.addRow("Abreviatura:", self.ed_abrev)
        form.addRow("Nombre a mostrar:", self.ed_nombre)
        v.addLayout(form)
        if not subtipo:
            libre = app.gestion.siguiente_subtipo_libre()
            v.addWidget(QLabel(f"Se le asignará la clave <b>{libre or '(ninguna libre)'}</b>."))
            v.addWidget(QLabel("Medidas en que existe:"))
            todas = {}
            for sis in app.config.get("medidas", {}).values():
                for k, mostrar in sis.get("mostrar", {}).items():
                    todas.setdefault(k, mostrar)
            self.l_med = lista_con_checks([(k, f"{k} — {todas[k]}") for k in sorted(todas)])
            v.addWidget(self.l_med, 1)
            v.addWidget(QLabel("Materiales donde se usa:"))
            self.l_mat = lista_con_checks([(m["clave"], f"{m['clave']} — {m['nombre']}")
                                           for m in app.gestion.listar_materiales()])
            v.addWidget(self.l_mat, 1)
        v.addWidget(_botones(self))

    def datos(self) -> dict:
        d = dict(abreviatura=self.ed_abrev.text(), nombre=self.ed_nombre.text())
        if not self.subtipo:
            d["medidas"] = claves_marcadas(self.l_med)
            d["materiales"] = claves_marcadas(self.l_mat)
        return d


class DialogoRestriccionesSubtipo(QDialog):
    def __init__(self, parent, app, subtipo: str):
        super().__init__(parent)
        self.app = app
        c = app.config
        self.setWindowTitle(f"Medidas y materiales del subtipo {subtipo} — {c['dic_subcategoria_mostrar'].get(subtipo, '')}")
        self.resize(620, 520)
        v = QVBoxLayout(self)
        h = QHBoxLayout()
        todas: dict[str, str] = {}
        for sis in c.get("medidas", {}).values():
            for k, mostrar in sis.get("mostrar", {}).items():
                todas.setdefault(k, mostrar)
        izq, der = QVBoxLayout(), QVBoxLayout()
        izq.addWidget(QLabel("<b>Medidas en que existe</b>"))
        self.l_med = lista_con_checks([(k, f"{k} — {todas[k]}") for k in sorted(todas)],
                                      c.get("restricciones_subtipo", {}).get(subtipo, []))
        izq.addWidget(self.l_med)
        der.addWidget(QLabel("<b>Materiales donde se usa</b>"))
        usados = [m for m, subs in c.get("restricciones_material_subtipo", {}).items() if subtipo in subs]
        self.l_mat = lista_con_checks([(m["clave"], f"{m['clave']} — {m['nombre']}")
                                       for m in app.gestion.listar_materiales()], usados)
        der.addWidget(self.l_mat)
        h.addLayout(izq)
        h.addLayout(der)
        v.addLayout(h)
        v.addWidget(_botones(self))

    def resultado(self):
        return claves_marcadas(self.l_med), claves_marcadas(self.l_mat)


# ============================================================ pestañas
class TabMateriales(QWidget):
    def __init__(self, app, padre):
        super().__init__()
        self.app, self.padre = app, padre
        v = QVBoxLayout(self)
        self.t = tabla(["Clave", "Abreviatura", "Nombre", "Medidas", "Subtipos", "Códigos", "Estado"])
        self.t.setColumnWidth(2, 220)
        v.addWidget(self.t, 1)
        h = QHBoxLayout()
        for texto, fn in (("Nuevo material…", self.nuevo), ("Editar…", self.editar),
                          ("Subtipos y medidas…", self.restricciones), ("Eliminar", self.eliminar)):
            b = QPushButton(texto)
            b.clicked.connect(fn)
            h.addWidget(b)
        h.addStretch()
        v.addLayout(h)
        self.t.doubleClicked.connect(self.restricciones)

    def refrescar(self) -> None:
        mats = self.app.gestion.listar_materiales()
        self.t.setRowCount(len(mats))
        for i, m in enumerate(mats):
            libre = self.app.gestion.es_material_libre(m["clave"])
            vals = [m["clave"], m["abreviatura"], m["nombre"], m["sistema_medidas"], m["n_subtipos"], m["n_codigos"],
                    "casilla libre" if libre else "en uso"]
            for c, val in enumerate(vals):
                self.t.setItem(i, c, celda(val, dato=m["clave"] if c == 0 else None))

    def _clave(self):
        f = fila_seleccionada(self.t)
        return self.t.item(f, 0).text() if f is not None else None

    @seguro
    def nuevo(self) -> None:
        dlg = DialogoMaterial(self, self.app)
        if dlg.exec() == QDialog.Accepted:
            d = dlg.datos()
            k = self.app.gestion.crear_material(d["abreviatura"], d["nombre"], d["titulo"], sistema_medidas=d["sistema"])
            self.padre.refrescar()
            self._seleccionar(k)
            if confirmar(self, f"Material «{k}» creado. ¿Elegir ahora sus subtipos y medidas?"):
                self.restricciones()

    def _seleccionar(self, clave: str) -> None:
        for i in range(self.t.rowCount()):
            if self.t.item(i, 0).text() == clave:
                self.t.selectRow(i)

    @seguro
    def editar(self) -> None:
        k = self._clave()
        if not k:
            return avisar(self, "Selecciona un material.")
        m = next(x for x in self.app.gestion.listar_materiales() if x["clave"] == k)
        dlg = DialogoMaterial(self, self.app, m)
        if dlg.exec() == QDialog.Accepted:
            d = dlg.datos()
            with self.app.modificar(f"editar material {k}"):
                self.app.gestion.editar_material(k, d["abreviatura"], d["nombre"], d["titulo"])
                self.app.gestion.asignar_sistema_a_material(k, d["sistema"])
            self.padre.refrescar()

    @seguro
    def restricciones(self, *_a) -> None:
        k = self._clave()
        if not k:
            return avisar(self, "Selecciona un material.")
        dlg = DialogoRestriccionesMaterial(self, self.app, k)
        if dlg.exec() == QDialog.Accepted:
            medidas, subtipos = dlg.resultado()
            with self.app.modificar(f"subtipos y medidas de {k}"):
                self.app.gestion.set_medidas_material(k, medidas)
                self.app.gestion.set_subtipos_material(k, subtipos)
            self.padre.refrescar()

    @seguro
    def eliminar(self) -> None:
        k = self._clave()
        if not k:
            return avisar(self, "Selecciona un material.")
        if confirmar(self, f"¿Eliminar el material {k} y todas sus configuraciones?\n"
                           "(Sus precios guardados no se borran.)"):
            self.app.gestion.eliminar_material(k)
            self.padre.refrescar()


class TabSubtipos(QWidget):
    def __init__(self, app, padre):
        super().__init__()
        self.app, self.padre = app, padre
        v = QVBoxLayout(self)
        f = QHBoxLayout()
        self.ed = QLineEdit()
        self.ed.setPlaceholderText("Buscar subtipo…")
        self.ed.textChanged.connect(self.refrescar)
        self.lbl = QLabel()
        f.addWidget(self.ed, 1)
        f.addWidget(self.lbl)
        v.addLayout(f)
        sp = QSplitter(Qt.Horizontal)
        self.t = tabla(["Clave", "Abreviatura", "Nombre", "Medidas", "Materiales"])
        self.t.setColumnWidth(2, 200)
        self.t.itemSelectionChanged.connect(self._mostrar_imagen)
        sp.addWidget(self.t)
        panel = QWidget()
        pv = QVBoxLayout(panel)
        pv.addWidget(QLabel("<b>Foto del producto</b>"))
        self.foto = QLabel("(selecciona un subtipo)")
        self.foto.setAlignment(Qt.AlignCenter)
        self.foto.setMinimumSize(220, 220)
        self.foto.setStyleSheet("border: 1px solid #bbb; background: #fafafa;")
        pv.addWidget(self.foto)
        self.c_mat_foto = QComboBox()
        self.c_mat_foto.currentIndexChanged.connect(self._pintar_foto)
        pv.addWidget(self.c_mat_foto)
        b = QPushButton("Cambiar foto…")
        b.clicked.connect(self.cambiar_foto)
        pv.addWidget(b)
        pv.addStretch()
        sp.addWidget(panel)
        sp.setStretchFactor(0, 3)
        v.addWidget(sp, 1)
        h = QHBoxLayout()
        for texto, fn in (("Nuevo subtipo…", self.nuevo), ("Editar nombre…", self.editar),
                          ("Medidas y materiales…", self.restricciones), ("Eliminar", self.eliminar)):
            bt = QPushButton(texto)
            bt.clicked.connect(fn)
            h.addWidget(bt)
        h.addStretch()
        v.addLayout(h)
        self.t.doubleClicked.connect(self.restricciones)

    def refrescar(self) -> None:
        texto = self.ed.text().strip().lower()
        subs = [s for s in self.app.gestion.listar_subtipos() if s["materiales"] or s["medidas"]]
        subs = [s for s in subs if not texto or texto in (s["clave"] + s["nombre"] + s["abreviatura"]).lower()]
        self.t.setRowCount(len(subs))
        for i, s in enumerate(subs):
            for c, val in enumerate([s["clave"], s["abreviatura"], s["nombre"], len(s["medidas"]), ",".join(s["materiales"])]):
                self.t.setItem(i, c, celda(val))
        self.lbl.setText(f"{len(subs)} en uso — {len(self.app.gestion.subtipos_libres())} casillas en blanco")

    def _clave(self):
        f = fila_seleccionada(self.t)
        return self.t.item(f, 0).text() if f is not None else None

    def _mostrar_imagen(self) -> None:
        k = self._clave()
        self.c_mat_foto.clear()
        if not k:
            return
        mats = [m for m, subs in self.app.config.get("restricciones_material_subtipo", {}).items() if k in subs]
        for m in mats:
            self.c_mat_foto.addItem(f"{m} — {self.app.config['dic_categoria_mostrar'].get(m, '')}", m)
        self._pintar_foto()

    def _pintar_foto(self) -> None:
        k, m = self._clave(), self.c_mat_foto.currentData()
        info = self.app.imagenes.obtener(m, k) if (k and m) else None
        if info:
            pix = QPixmap(info["ruta"])
            self.foto.setPixmap(pix.scaled(220, 220, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        else:
            self.foto.setPixmap(QPixmap())
            self.foto.setText("(sin foto)")

    @seguro
    def cambiar_foto(self) -> None:
        k, m = self._clave(), self.c_mat_foto.currentData()
        if not (k and m):
            return avisar(self, "Selecciona un subtipo que esté asignado a algún material.")
        ruta, _ = QFileDialog.getOpenFileName(self, "Elegir foto", "", "Imágenes (*.png *.jpg *.jpeg *.gif *.bmp *.tiff)")
        if ruta:
            self.app.imagenes.guardar_imagen(m, k, ruta)
            self._pintar_foto()

    @seguro
    def nuevo(self) -> None:
        dlg = DialogoSubtipo(self, self.app)
        if dlg.exec() == QDialog.Accepted:
            d = dlg.datos()
            k = self.app.gestion.crear_subtipo(d["abreviatura"], d["nombre"], medidas=d["medidas"], materiales=d["materiales"])
            self.padre.refrescar()
            avisar(self, f"Subtipo «{k}» creado.")

    @seguro
    def editar(self) -> None:
        k = self._clave()
        if not k:
            return avisar(self, "Selecciona un subtipo.")
        s = next(x for x in self.app.gestion.listar_subtipos() if x["clave"] == k)
        dlg = DialogoSubtipo(self, self.app, s)
        if dlg.exec() == QDialog.Accepted:
            d = dlg.datos()
            self.app.gestion.editar_subtipo(k, d["abreviatura"], d["nombre"])
            self.padre.refrescar()

    @seguro
    def restricciones(self, *_a) -> None:
        k = self._clave()
        if not k:
            return avisar(self, "Selecciona un subtipo.")
        dlg = DialogoRestriccionesSubtipo(self, self.app, k)
        if dlg.exec() == QDialog.Accepted:
            medidas, materiales = dlg.resultado()
            with self.app.modificar(f"medidas y materiales del subtipo {k}"):
                self.app.gestion.set_medidas_subtipo(k, medidas)
                for m in self.app.catalogo.materiales():
                    self.app.gestion.asignar_subtipo_a_material(m, k, m in materiales)
            self.padre.refrescar()

    @seguro
    def eliminar(self) -> None:
        k = self._clave()
        if not k:
            return avisar(self, "Selecciona un subtipo.")
        if confirmar(self, f"¿Eliminar el subtipo {k}? Dejará de aparecer en todos los materiales."):
            self.app.gestion.eliminar_subtipo(k)
            self.padre.refrescar()


class TabMedidas(QWidget):
    def __init__(self, app, padre):
        super().__init__()
        self.app, self.padre = app, padre
        v = QVBoxLayout(self)
        f = QHBoxLayout()
        self.c_sis = QComboBox()
        self.c_sis.currentIndexChanged.connect(self._tabla)
        f.addWidget(QLabel("Sistema de medidas:"))
        f.addWidget(self.c_sis)
        self.lbl = QLabel()
        f.addWidget(self.lbl, 1)
        b = QPushButton("Nuevo sistema…")
        b.clicked.connect(self.nuevo_sistema)
        b2 = QPushButton("Eliminar sistema")
        b2.clicked.connect(self.eliminar_sistema)
        f.addWidget(b)
        f.addWidget(b2)
        v.addLayout(f)
        self.t = tabla(["Clave", "Valor numérico", "Se muestra como"])
        self.t.setColumnWidth(1, 160)
        v.addWidget(self.t, 1)
        h = QHBoxLayout()
        for texto, fn in (("Agregar o editar medida…", self.set_medida), ("Eliminar medida", self.eliminar_medida)):
            bt = QPushButton(texto)
            bt.clicked.connect(fn)
            h.addWidget(bt)
        h.addStretch()
        v.addLayout(h)

    def refrescar(self) -> None:
        actual = self.c_sis.currentText()
        self.c_sis.blockSignals(True)
        self.c_sis.clear()
        for s in self.app.config.get("medidas", {}):
            self.c_sis.addItem(s)
        i = self.c_sis.findText(actual)
        self.c_sis.setCurrentIndex(max(i, 0))
        self.c_sis.blockSignals(False)
        self._tabla()

    def _tabla(self) -> None:
        s = self.c_sis.currentText()
        info = self.app.gestion.listar_sistemas_medidas().get(s, {"medidas": {}, "materiales": []})
        self.t.setRowCount(len(info["medidas"]))
        for i, (k, (num, mostrar)) in enumerate(info["medidas"].items()):
            for c, val in enumerate([k, num, mostrar]):
                self.t.setItem(i, c, celda(val))
        usado = ", ".join(info["materiales"])
        if s == "normal":
            usado = (usado + " y " if usado else "") + "todos los materiales sin sistema propio"
        self.lbl.setText(f"Usado por: {usado or 'ningún material'}")

    @seguro
    def nuevo_sistema(self) -> None:
        from PySide6.QtWidgets import QInputDialog
        n, ok = QInputDialog.getText(self, "Nuevo sistema de medidas", "Nombre:")
        if ok and n.strip():
            self.app.gestion.crear_sistema_medidas(n)
            self.padre.refrescar()
            self.c_sis.setCurrentText(n.strip().lower())

    @seguro
    def eliminar_sistema(self) -> None:
        s = self.c_sis.currentText()
        if confirmar(self, f"¿Eliminar el sistema «{s}»?"):
            self.app.gestion.eliminar_sistema_medidas(s)
            self.padre.refrescar()

    @seguro
    def set_medida(self) -> None:
        s = self.c_sis.currentText()
        d = QDialog(self)
        d.setWindowTitle("Medida")
        f = QFormLayout(d)
        ed_k, ed_n, ed_m = QLineEdit(), QLineEdit(), QLineEdit()
        row = fila_seleccionada(self.t)
        if row is not None:
            ed_k.setText(self.t.item(row, 0).text())
            ed_n.setText(self.t.item(row, 1).text())
            ed_m.setText(self.t.item(row, 2).text())
        f.addRow("Clave (1 carácter):", ed_k)
        f.addRow("Valor numérico:", ed_n)
        f.addRow("Se muestra como:", ed_m)
        f.addRow(_botones(d))
        if d.exec() == QDialog.Accepted:
            self.app.gestion.set_medida(s, ed_k.text(), ed_n.text(), ed_m.text() or ed_n.text())
            self.padre.refrescar()

    @seguro
    def eliminar_medida(self) -> None:
        row = fila_seleccionada(self.t)
        if row is None:
            return avisar(self, "Selecciona una medida.")
        k = self.t.item(row, 0).text()
        if confirmar(self, f"¿Eliminar la medida {k}? También se quitará de las medidas permitidas de los materiales."):
            self.app.gestion.eliminar_medida(self.c_sis.currentText(), k)
            self.padre.refrescar()


class PaginaProductos(QWidget):
    titulo = "Productos"

    def __init__(self, app):
        super().__init__()
        self.app = app
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<h2>Productos del catálogo</h2>"))
        self.tabs = QTabWidget()
        self.t_mat = TabMateriales(app, self)
        self.t_sub = TabSubtipos(app, self)
        self.t_med = TabMedidas(app, self)
        self.tabs.addTab(self.t_mat, "Materiales (secciones)")
        self.tabs.addTab(self.t_sub, "Subtipos (productos)")
        self.tabs.addTab(self.t_med, "Medidas")
        v.addWidget(self.tabs, 1)
        v.addWidget(QLabel("<i>Todo cambio se guarda al instante y puede deshacerse con el botón «Deshacer cambio» de la barra lateral.</i>"))
        self.refrescar()

    def refrescar(self) -> None:
        for t in (self.t_mat, self.t_sub, self.t_med):
            t.refrescar()
