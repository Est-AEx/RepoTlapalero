"""Página: existencias con mínimo, alertas y lista de pedidos."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QCompleter, QDialog, QDialogButtonBox, QFileDialog, QFormLayout,
                               QHBoxLayout, QInputDialog, QLabel, QLineEdit, QPushButton, QSpinBox, QTabWidget,
                               QVBoxLayout, QWidget)

from ..util import DERECHA, abrir_ruta, avisar, celda, confirmar, con_nota, fila_seleccionada, pintar, seguro, tabla
from ..escaneo import mostrar_mensaje, pitar
from .alertas import mostrar_alertas
from .codigos import DialogoCodigo
from .pedidos import TabIngresoPedidos, TabPedidosRealizados
from .sugerencias import TabSugerencias



class DialogoAlta(QDialog):
    """Dar de alta un producto en el inventario o registrar un conteo."""

    def __init__(self, parent, app, codigo: str = ""):
        super().__init__(parent)
        self.app = app
        self.setWindowTitle("Alta de producto / conteo")
        self.resize(460, 220)
        v = QVBoxLayout(self)
        form = QFormLayout()
        self.ed_codigo = QLineEdit(codigo)
        self.ed_codigo.setPlaceholderText("Código (4 caracteres) o parte del nombre…")
        cat = app.catalogo
        comp = QCompleter([f"{c}  —  {cat.generar_clave_mostrar(c)}" for c in cat.todos_los_codigos()], self)
        comp.setCaseSensitivity(Qt.CaseInsensitive)
        comp.setFilterMode(Qt.MatchContains)
        self.ed_codigo.setCompleter(comp)
        self.existencia = QSpinBox()
        self.existencia.setRange(0, 10_000_000)
        self.propio = QCheckBox("Mínimo propio (si no, usa el global)")
        self.minimo = QSpinBox()
        self.minimo.setRange(0, 10_000_000)
        self.minimo.setEnabled(False)
        self.propio.toggled.connect(self.minimo.setEnabled)
        form.addRow("Producto:", self.ed_codigo)
        form.addRow("Existencia contada:", self.existencia)
        form.addRow(self.propio, self.minimo)
        v.addLayout(form)
        v.addWidget(QLabel(f"<i>Mínimo global actual: {app.inventario.minimo_global}</i>"))
        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        v.addWidget(bb)
        self.ed_codigo.editingFinished.connect(self._cargar_actual)
        if codigo:
            self._cargar_actual()

    def _codigo(self) -> str:
        t = self.ed_codigo.text().strip()
        return t.split()[0].upper() if t else ""

    def _cargar_actual(self) -> None:
        inv, c = self.app.inventario, self._codigo()
        if c and inv.controlado(c):
            self.existencia.setValue(inv.existencia(c))
            fila = next((f for f in inv.listar(c) if f["codigo"] == c), None)
            if fila and fila["minimo_propio"]:
                self.propio.setChecked(True)
                self.minimo.setValue(fila["minimo"])

    def resultado(self):
        return self._codigo(), self.existencia.value(), (self.minimo.value() if self.propio.isChecked() else None)


class PaginaInventario(QWidget):
    titulo = "Inventario"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.inv = app.inventario
        raiz = QVBoxLayout(self)
        raiz.addWidget(QLabel("<h2>Inventario y pedidos</h2>"))
        self.pestanas = QTabWidget()
        raiz.addWidget(self.pestanas, 1)
        self.pestanas.addTab(self._tab_existencias(), "Existencias")
        self.tab_pedidos = self._tab_pedidos()
        self.pestanas.addTab(self.tab_pedidos, "Lista de pedidos")
        self.tab_realizados = TabPedidosRealizados(app, self.refrescar)
        self.pestanas.addTab(self.tab_realizados, "Pedidos realizados")
        self.tab_ingreso = TabIngresoPedidos(app, self.refrescar)
        self.pestanas.addTab(self.tab_ingreso, "Ingreso de pedidos")
        self.tab_sugerencias = TabSugerencias(app, self.refrescar)
        self.pestanas.addTab(self.tab_sugerencias, "Sugerencias de stock")
        self.pestanas.currentChanged.connect(lambda _i: self.refrescar())
        self.refrescar()

    # ---------------------------------------------------------- existencias
    def _tab_existencias(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        esc = QHBoxLayout()
        self.ed_escaneo = QLineEdit()
        self.ed_escaneo.setPlaceholderText("Escanea un producto: cada lectura suma +1 al inventario…")
        self.ed_escaneo.returnPressed.connect(self.escanear)
        esc.addWidget(QLabel("<b>Escanear (+1):</b>"))
        esc.addWidget(self.ed_escaneo, 1)
        v.addLayout(esc)
        self.lbl_escaneo = QLabel()
        self.lbl_escaneo.setWordWrap(True)
        v.addWidget(self.lbl_escaneo)
        f = QHBoxLayout()
        self.ed_buscar = QLineEdit()
        self.ed_buscar.setPlaceholderText("Filtrar por código (prefijo)…")
        self.ed_buscar.textChanged.connect(lambda *_: self._pintar_existencias())
        self.chk_alertas = QCheckBox("Solo agotados / por agotarse")
        self.chk_alertas.toggled.connect(lambda *_: self._pintar_existencias())
        f.addWidget(self.ed_buscar, 1)
        f.addWidget(self.chk_alertas)
        self.lbl_global = QLabel()
        f.addWidget(self.lbl_global)
        b_glob = QPushButton("Mínimo global…")
        b_glob.clicked.connect(self.minimo_global)
        f.addWidget(b_glob)
        v.addLayout(f)
        self.t = tabla(["Código", "Producto", "Existencia", "Mínimo", "Estado", "Nota de producto"])
        self.t.setColumnWidth(0, 80)
        self.t.setColumnWidth(1, 330)
        self.t.setColumnWidth(5, 260)
        v.addWidget(self.t, 1)
        b = QHBoxLayout()
        for texto, fn, primario in (("Dar de alta / contar…", self.alta, True), ("Entrada o salida…", self.ajuste, False),
                                    ("Cambiar mínimo…", self.minimo_producto, False),
                                    ("Editar nota…", self.editar_nota, False),
                                    ("Dejar de controlar", self.quitar, False)):
            btn = QPushButton(texto)
            if primario:
                btn.setObjectName("primario")
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        v.addWidget(QLabel("<i>Solo los productos dados de alta se controlan: los demás se pueden vender sin existencias. "
                           "Un asterisco (*) en el mínimo indica que es propio del producto.</i>"))
        return w

    def _pintar_existencias(self) -> None:
        filas = self.inv.listar(self.ed_buscar.text().strip(), self.chk_alertas.isChecked())
        self.t.setRowCount(len(filas))
        etiqueta = {"agotado": "AGOTADO", "bajo": "por agotarse", "ok": "ok"}
        for i, f in enumerate(filas):
            celdas = [celda(f["codigo"], dato=f["codigo"]), celda(f["descripcion"]), celda(f["existencia"], DERECHA),
                      celda(f"{f['minimo']}{'*' if f['minimo_propio'] else ''}", DERECHA), celda(etiqueta[f["nivel"]]),
                      celda(f["nota"])]
            for j, c in enumerate(celdas):
                if f["nivel"] in ("agotado", "bajo"):
                    pintar(c, f["nivel"])
                self.t.setItem(i, j, c)
        self.lbl_global.setText(f"Mínimo global: <b>{self.inv.minimo_global}</b>")

    def _codigo_seleccionado(self) -> str | None:
        fila = fila_seleccionada(self.t)
        return self.t.item(fila, 0).data(Qt.UserRole) if fila is not None else None

    @seguro
    def escanear(self) -> None:
        texto = self.ed_escaneo.text().strip()
        if not texto:
            return
        r = con_nota(self, self.app, lambda n: self.inv.escanear(texto, nota=next(iter(n.values()), "")))
        self.ed_escaneo.clear()
        if r is None:
            return
        if r["ok"]:
            mostrar_mensaje(self.lbl_escaneo, "ok", f"✓ +{r['cantidad']}  {r['descripcion']} ({r['codigo']}):  {r['antes'] or 0} → {r['despues']}"
                            + ("   [producto dado de alta en el inventario]" if r["nuevo"] else ""))
            return self.refrescar()
        pitar()
        mostrar_mensaje(self.lbl_escaneo, "aviso" if r["motivo"] == "sin_vincular" else "error", "✗ " + (r["mensaje"] or r["motivo"]))
        if r["motivo"] == "sin_vincular" and confirmar(self, f"«{r['descripcion']}» está en la biblioteca pero sin vincular. ¿Vincularlo ahora a un producto del catálogo?"):
            interno, ok = QInputDialog.getText(self, "Vincular", "Código del catálogo al que equivale (4 caracteres):")
            if ok and interno.strip():
                self.app.codigos_externos.vincular(texto, interno.strip().split()[0])
                self.ed_escaneo.setText(texto)
                self.escanear()
        elif r["motivo"] == "desconocido" and r["gtin"] and confirmar(self, "Ese código no está en la biblioteca. ¿Agregarlo ahora?"):
            d = DialogoCodigo(self, self.app, texto)
            if d.exec() == QDialog.Accepted:
                from ..escaneo import alarma_duplicado
                from ...core.codigos_externos import AlarmaCodigoDuplicado
                try:
                    self.app.codigos_externos.agregar(**d.datos(), fuente="inventario")
                except AlarmaCodigoDuplicado as e:
                    return alarma_duplicado(self, e)
                self.ed_escaneo.setText(texto)
                self.escanear()

    @seguro
    def alta(self) -> None:
        d = DialogoAlta(self, self.app, self._codigo_seleccionado() or "")
        if d.exec() == QDialog.Accepted:
            codigo, existencia, minimo = d.resultado()
            alerta = con_nota(self, self.app, lambda n: self.inv.registrar(codigo, existencia, minimo, nota=n.get(codigo, "")))
            self.refrescar()
            mostrar_alertas(self, [alerta] if alerta else [])

    @seguro
    def ajuste(self) -> None:
        codigo = self._codigo_seleccionado()
        if not codigo:
            return avisar(self, "Selecciona un producto de la tabla.")
        delta, ok = QInputDialog.getInt(self, "Entrada o salida",
                                        f"{codigo} — existencia actual {self.inv.existencia(codigo)}.\n"
                                        "Piezas (positivo = entrada, negativo = salida):", 1, -1_000_000, 1_000_000)
        if not ok or delta == 0:
            return
        motivo, ok = QInputDialog.getText(self, "Motivo", "Motivo del movimiento:", text="ajuste")
        if not ok:
            return
        alerta = con_nota(self, self.app, lambda n: self.inv.ajustar(codigo, delta, motivo.strip() or "ajuste", nota=n.get(codigo, "")))
        self.refrescar()
        mostrar_alertas(self, [alerta] if alerta else [])

    @seguro
    def editar_nota(self) -> None:
        codigo = self._codigo_seleccionado()
        if not codigo:
            return avisar(self, "Selecciona un producto de la tabla.")
        texto, ok = QInputDialog.getText(self, "Nota de producto", f"{codigo} — nota (vacía = borrarla):", text=self.inv.nota_de(codigo))
        if ok:
            self.inv.fijar_nota(codigo, texto)
            self.refrescar()

    @seguro
    def minimo_producto(self) -> None:
        codigo = self._codigo_seleccionado()
        if not codigo:
            return avisar(self, "Selecciona un producto de la tabla.")
        actual = self.inv.minimo_de(codigo)
        n, ok = QInputDialog.getInt(self, "Mínimo del producto", f"Mínimo para {codigo}:", actual, 0, 10_000_000)
        if ok:
            alerta = self.inv.fijar_minimo(codigo, n)
            self.refrescar()
            mostrar_alertas(self, [alerta] if alerta else [])

    @seguro
    def minimo_global(self) -> None:
        n, ok = QInputDialog.getInt(self, "Mínimo global", "Mínimo que usan los productos sin mínimo propio:",
                                    self.inv.minimo_global, 0, 10_000_000)
        if ok:
            self.inv.fijar_minimo_global(n)
            self.refrescar()

    @seguro
    def quitar(self) -> None:
        codigo = self._codigo_seleccionado()
        if codigo and confirmar(self, f"¿Dejar de controlar la existencia de {codigo}? (se conserva su historial)"):
            self.inv.quitar(codigo)
            self.refrescar()

    # -------------------------------------------------------------- pedidos
    def _tab_pedidos(self) -> QWidget:
        w = QWidget()
        v = QVBoxLayout(w)
        self.lbl_pedidos = QLabel()
        v.addWidget(self.lbl_pedidos)
        self.tp = tabla(["Código", "Producto", "Existencia", "Mínimo", "Pedir", "Motivo", "Estado"], editable=True)
        self.tp.setColumnWidth(0, 80)
        self.tp.setColumnWidth(1, 330)
        self.tp.itemChanged.connect(self._cantidad_editada)
        v.addWidget(self.tp, 1)
        b = QHBoxLayout()
        for texto, fn in (("Marcar como pedido / pendiente", self.alternar_pedido), ("Recibir mercancía…", self.recibir),
                          ("Quitar de la lista", self.quitar_pedido), ("Exportar CSV…", self.exportar)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        v.addWidget(QLabel("<i>Doble clic en «Pedir» para cambiar la cantidad. Un producto sale solo de la lista cuando "
                           "su existencia vuelve a superar el mínimo (salvo los ya marcados como pedidos: se cierran al recibirlos).</i>"))
        self._cargando = False
        return w

    def _pintar_pedidos(self) -> None:
        filas = self.inv.pedidos()
        self._cargando = True
        self.tp.setRowCount(len(filas))
        for i, p in enumerate(filas):
            rol = "agotado" if p["motivo"] == "agotado" else "bajo"
            celdas = [celda(p["codigo"], dato=p["codigo"]), celda(p["descripcion"]), celda(p["existencia"], DERECHA),
                      celda(p["minimo"], DERECHA), celda(p["cantidad"], DERECHA, editable=True),
                      celda("AGOTADO" if p["motivo"] == "agotado" else "por agotarse"),
                      celda("YA PEDIDO" if p["estado"] == "pedido" else "pendiente")]
            for j, c in enumerate(celdas):
                if p["estado"] != "pedido":
                    pintar(c, rol)
                self.tp.setItem(i, j, c)
        self._cargando = False
        pend = sum(1 for p in filas if p["estado"] == "pendiente")
        self.lbl_pedidos.setText(f"<b>{len(filas)}</b> producto(s) en la lista — <b>{pend}</b> pendiente(s) de pedir")

    def _codigo_pedido(self) -> str | None:
        fila = fila_seleccionada(self.tp)
        return self.tp.item(fila, 0).data(Qt.UserRole) if fila is not None else None

    def _cantidad_editada(self, item) -> None:
        if self._cargando or item.column() != 4:
            return
        codigo = self.tp.item(item.row(), 0).data(Qt.UserRole)
        try:
            self.inv.cambiar_cantidad_pedido(codigo, int(item.text()))
        except ValueError as e:
            avisar(self, str(e))
        self._pintar_pedidos()

    @seguro
    def alternar_pedido(self) -> None:
        codigo = self._codigo_pedido()
        if not codigo:
            return avisar(self, "Selecciona un producto de la lista.")
        ya = next(p for p in self.inv.pedidos() if p["codigo"] == codigo)["estado"] == "pedido"
        self.inv.marcar_pedido(codigo, not ya)
        self._pintar_pedidos()

    @seguro
    def recibir(self) -> None:
        codigo = self._codigo_pedido()
        if not codigo:
            return avisar(self, "Selecciona un producto de la lista.")
        sugerida = next(p for p in self.inv.pedidos() if p["codigo"] == codigo)["cantidad"]
        n, ok = QInputDialog.getInt(self, "Recibir mercancía", f"Piezas recibidas de {codigo}:", sugerida, 1, 10_000_000)
        if ok:
            alerta = con_nota(self, self.app, lambda nt: self.inv.recibir(codigo, n, nota=nt.get(codigo, "")))
            self.refrescar()
            mostrar_alertas(self, [alerta] if alerta else [], "Aún por debajo del mínimo")

    @seguro
    def quitar_pedido(self) -> None:
        codigo = self._codigo_pedido()
        if codigo and confirmar(self, f"¿Quitar {codigo} de la lista de pedidos?"):
            self.inv.quitar_pedido(codigo)
            self._pintar_pedidos()

    @seguro
    def exportar(self) -> None:
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar pedidos", str(self.app.rutas.salidas / "pedidos.csv"),
                                              "CSV (*.csv)")
        if ruta:
            n = self.inv.exportar_pedidos_csv(ruta)
            if confirmar(self, f"{n} productos exportados. ¿Abrir el archivo?"):
                abrir_ruta(ruta)

    # ------------------------------------------------------------ general
    def mostrar_pestana(self, cual: str) -> None:
        self.pestanas.setCurrentIndex(1 if cual == "pedidos" else 0)

    def refrescar(self) -> None:
        self._pintar_existencias()
        self._pintar_pedidos()
        if hasattr(self, "tab_ingreso"):
            self.tab_realizados.refrescar()
            self.tab_ingreso.refrescar()
            if self.pestanas.currentWidget() is self.tab_sugerencias:          # solo se calcula cuando se está viendo
                self.tab_sugerencias.refrescar()
