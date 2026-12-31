"""Página: biblioteca de códigos de barras de fabricantes (independiente del catálogo propio)."""
from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QCompleter, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
                               QInputDialog, QLabel, QLineEdit, QPushButton, QVBoxLayout, QWidget, QComboBox)

from ...core.carteras import leer_tabla
from ...core.codigos_externos import AlarmaCodigoDuplicado, ErrorCodigoExterno, detectar_columnas
from .. import apariencia
from ..escaneo import alarma_conflictos, alarma_duplicado, pitar
from ..util import avisar, celda, celda_existencia, confirmar, fila_seleccionada, pintar, seguro, tabla

FILTRO = "Bases de datos (*.xlsx *.csv *.json)"


class DialogoCodigo(QDialog):
    def __init__(self, parent, app, codigo: str = ""):
        super().__init__(parent)
        self.setWindowTitle("Agregar código de barras externo")
        self.resize(520, 300)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.codigo, self.descripcion, self.marca, self.referencia = QLineEdit(codigo), QLineEdit(), QLineEdit(), QLineEdit()
        self.codigo.setPlaceholderText("Escanéalo o escríbelo (8, 12, 13 o 14 dígitos)")
        self.interno = QLineEdit()
        self.interno.setPlaceholderText("Opcional: código del catálogo al que equivale")
        cat = app.catalogo
        comp = QCompleter([f"{c}  —  {cat.generar_clave_mostrar(c)}" for c in cat.todos_los_codigos()], self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.interno.setCompleter(comp)
        for et, w in (("Código de barras:", self.codigo), ("Descripción:", self.descripcion), ("Marca:", self.marca),
                      ("Modelo / clave del fabricante:", self.referencia), ("Equivale a (catálogo):", self.interno)):
            form.addRow(et, w)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def datos(self) -> dict:
        return dict(codigo=self.codigo.text(), descripcion=self.descripcion.text(), marca=self.marca.text(),
                    referencia=self.referencia.text(), codigo_interno=self.interno.text().split()[0] if self.interno.text().strip() else "")


class DialogoMapeo(QDialog):
    """Si el archivo trae encabezados raros, el usuario indica qué columna es cuál."""

    def __init__(self, parent, encabezados: list[str]):
        super().__init__(parent)
        self.setWindowTitle("¿Qué columna es cuál?")
        v = QVBoxLayout(self)
        v.addWidget(QLabel("No pude reconocer las columnas solo. Indícalas (el código y la descripción son obligatorios):"))
        form = QFormLayout()
        previo = detectar_columnas(encabezados)
        self.combos: dict[str, QComboBox] = {}
        for campo, et in (("codigo", "Código de barras"), ("descripcion", "Descripción"), ("marca", "Marca"), ("referencia", "Modelo / clave")):
            c = QComboBox()
            c.addItem("(ninguna)", "")
            for h in encabezados:
                c.addItem(str(h), h)
            if campo in previo:
                c.setCurrentIndex(c.findData(previo[campo]))
            self.combos[campo] = c
            form.addRow(et + ":", c)
        v.addLayout(form)
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)

    def mapeo(self) -> dict:
        return {k: c.currentData() for k, c in self.combos.items() if c.currentData()}


class PaginaCodigos(QWidget):
    titulo = "Códigos de barras"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.ce = app.codigos_externos
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<h2>Códigos de barras de fabricantes</h2>"))
        v.addWidget(QLabel("<i>Biblioteca independiente del catálogo: carga las bases de Truper y otras marcas, y el programa reconoce "
                           "cada producto al escanearlo. Un mismo código nunca se guarda dos veces: si hay conflicto suena la alarma.</i>"))
        f = QHBoxLayout()
        self.ed_escaneo = QLineEdit()
        self.ed_escaneo.setPlaceholderText("Escanea aquí un código de barras para ver si se reconoce…")
        self.ed_escaneo.returnPressed.connect(self.escanear)
        f.addWidget(QLabel("Probar un código:"))
        f.addWidget(self.ed_escaneo, 1)
        v.addLayout(f)
        self.lbl_resultado = QLabel()
        self.lbl_resultado.setWordWrap(True)
        v.addWidget(self.lbl_resultado)
        b = QHBoxLayout()
        self.ed_buscar = QLineEdit()
        self.ed_buscar.setPlaceholderText("Buscar por código, descripción, marca, modelo o producto…")
        self.ed_buscar.textChanged.connect(lambda *_: self.refrescar())
        self.chk_sin = QCheckBox("Solo sin vincular")
        self.chk_sin.toggled.connect(lambda *_: self.refrescar())
        b.addWidget(self.ed_buscar, 1)
        b.addWidget(self.chk_sin)
        v.addLayout(b)
        self.t = tabla(["Código de barras", "Marca", "Descripción", "Modelo", "Equivale a", "En existencia", "Fuente"])
        h = self.t.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(2, QHeaderView.Stretch)
        for col, ancho in ((0, 130), (1, 100), (3, 90), (4, 220), (5, 100), (6, 110)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            self.t.setColumnWidth(col, ancho)
        v.addWidget(self.t, 1)
        self.lbl_total = QLabel()
        v.addWidget(self.lbl_total)
        bb = QHBoxLayout()
        for texto, fn, prim in (("Agregar…", self.agregar, True), ("Importar base de datos…", self.importar, False),
                                ("Vincular a un producto…", self.vincular, False), ("Quitar vínculo", self.desvincular, False),
                                ("Eliminar", self.eliminar, False), ("Exportar…", self.exportar, False)):
            btn = QPushButton(texto)
            if prim:
                btn.setObjectName("primario")
            btn.clicked.connect(fn)
            bb.addWidget(btn)
        bb.addStretch(1)
        v.addLayout(bb)
        self.refrescar()

    # ------------------------------------------------------------------ tabla
    def refrescar(self) -> None:
        filas = self.ce.buscar(self.ed_buscar.text(), self.chk_sin.isChecked(), limite=2000)
        existencias = self.app.inventario.mapa_existencias()
        cat = self.app.catalogo
        self.t.setRowCount(len(filas))
        for i, f in enumerate(filas):
            interno = f["codigo_interno"]
            self.t.setItem(i, 0, celda(f["codigo"], dato=f["codigo"]))
            self.t.setItem(i, 1, celda(f["marca"]))
            self.t.setItem(i, 2, celda(f["descripcion"]))
            self.t.setItem(i, 3, celda(f["referencia"]))
            self.t.setItem(i, 4, celda(f"{interno}  {cat.generar_clave_mostrar(interno)}" if interno else "(sin vincular)"))
            self.t.setItem(i, 5, celda_existencia(existencias.get(interno)) if interno else celda("", Qt.AlignCenter))
            self.t.setItem(i, 6, celda(f["fuente"]))
            if not interno:
                pintar(self.t.item(i, 4), "aviso")
        c = self.ce.contar()
        self.lbl_total.setText(f"{c['total']} código(s) — {c['vinculados']} vinculados, {c['sin_vincular']} sin vincular")

    def _codigo(self):
        fila = fila_seleccionada(self.t)
        return self.t.item(fila, 0).data(Qt.UserRole) if fila is not None else None

    # ------------------------------------------------------------------ escaneo de prueba
    def _mostrar(self, rol: str, texto: str) -> None:
        fondo, tinta = apariencia.tema_actual().rol(rol)
        self.lbl_resultado.setStyleSheet(f"background:{fondo}; color:{tinta}; padding:8px; border-radius:4px; font-weight:bold;")
        self.lbl_resultado.setText(texto)

    @seguro
    def escanear(self) -> None:
        texto = self.ed_escaneo.text().strip()
        if not texto:
            return
        r = self.ce.resolver(texto)
        self.ed_escaneo.selectAll()
        if r.tipo in ("interno", "externo"):
            origen = "código del catálogo" if r.tipo == "interno" else f"código de {r.marca or 'fabricante'}"
            self._mostrar("ok", f"✓ Reconocido ({origen}): {r.descripcion}  →  {r.codigo_interno}")
        elif r.tipo == "externo_sin_vincular":
            pitar()
            self._mostrar("aviso", f"⚠ Reconocido: «{r.descripcion}» ({r.marca or 'sin marca'}), pero SIN vincular. Selecciónalo y usa «Vincular».")
            self.ed_buscar.setText(r.texto)
        else:
            pitar()
            self._mostrar("error", f"✗ {r.mensaje or 'Código no reconocido'}")
            if r.tipo == "desconocido" and r.gtin and confirmar(self, "El código no está en la biblioteca. ¿Agregarlo ahora?", "Código nuevo"):
                self.agregar(r.texto)

    # ------------------------------------------------------------------ altas y cambios
    def agregar(self, codigo: str = "") -> None:
        d = DialogoCodigo(self, self.app, codigo if isinstance(codigo, str) else "")
        if d.exec() != QDialog.Accepted:
            return
        try:
            self.ce.agregar(**d.datos(), fuente="manual")
        except AlarmaCodigoDuplicado as e:
            return alarma_duplicado(self, e)
        except ErrorCodigoExterno as e:
            pitar()
            return avisar(self, str(e), "No se pudo guardar")
        self.refrescar()

    @seguro
    def vincular(self) -> None:
        codigo = self._codigo()
        if not codigo:
            return avisar(self, "Selecciona un código de la tabla.")
        interno, ok = QInputDialog.getText(self, "Vincular", "Código del catálogo al que equivale (4 caracteres):")
        if ok and interno.strip():
            self.ce.vincular(codigo, interno.strip().split()[0])
            self.refrescar()

    @seguro
    def desvincular(self) -> None:
        codigo = self._codigo()
        if codigo:
            self.ce.desvincular(codigo)
            self.refrescar()

    @seguro
    def eliminar(self) -> None:
        codigo = self._codigo()
        if codigo and confirmar(self, f"¿Eliminar el código {codigo} de la biblioteca?"):
            self.ce.eliminar(codigo)
            self.refrescar()

    # ---------------------------------------------------------------- importar / exportar
    @seguro
    def importar(self) -> None:
        ruta, _ = QFileDialog.getOpenFileName(self, "Importar base de códigos de barras", "", FILTRO)
        if not ruta:
            return
        fuente, ok = QInputDialog.getText(self, "Origen", "¿De dónde es esta base? (por ejemplo «Truper 2026»):", text=Path(ruta).stem)
        if not ok:
            return
        mapeo = None
        try:
            previa = self.ce.importar(ruta, fuente, simular=True)
        except ErrorCodigoExterno:
            filas = leer_tabla(Path(ruta))
            if not filas:
                raise
            d = DialogoMapeo(self, [str(h) for h in filas[0].keys()])
            if d.exec() != QDialog.Accepted:
                return
            mapeo = d.mapeo()
            previa = self.ce.importar(ruta, fuente, mapeo=mapeo, simular=True)
        detalle = previa.texto
        if previa.invalidos:
            detalle += "\n\nInválidos (no se guardarán):\n" + "\n".join(f"  fila {n}: {m}" for n, m in previa.invalidos[:8])
        if previa.corregidos:
            detalle += f"\n\n{len(previa.corregidos)} código(s) recuperaron un cero inicial que la hoja de cálculo había quitado."
        if previa.alarma:
            alarma_conflictos(self, previa.conflictos)
        if not previa.nuevos:
            return avisar(self, detalle + "\n\nNo hay códigos nuevos que guardar.", "Importación")
        if confirmar(self, detalle + "\n\n¿Guardar los códigos nuevos?", "Importar"):
            self.ce.importar(ruta, fuente, mapeo=mapeo)
            self.refrescar()

    @seguro
    def exportar(self) -> None:
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar biblioteca", "codigos_externos.xlsx", "Excel (*.xlsx);;CSV (*.csv);;JSON (*.json)")
        if ruta:
            avisar(self, f"{self.ce.exportar(ruta)} códigos exportados.", "Exportar")
