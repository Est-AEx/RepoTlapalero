"""Página: generar catálogos y listas de precios en PDF."""
from __future__ import annotations


from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QFileDialog, QGroupBox, QHBoxLayout, QLabel, QLineEdit,
                               QListWidgetItem, QMessageBox, QPlainTextEdit, QProgressBar, QPushButton, QRadioButton, QVBoxLayout,
                               QWidget)

from ..util import abrir_ruta, avisar, lista_con_checks, claves_marcadas, marcar_todo, seguro
from ..workers import GenerarPDF


class PaginaCatalogo(QWidget):
    titulo = "Catálogo"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.worker = None
        self.ultimo_pdf = None

        raiz = QVBoxLayout(self)
        raiz.addWidget(QLabel("<h2>Generar catálogo o lista de precios</h2>"))

        caja = QGroupBox("1. ¿Qué documento quieres?")
        h = QVBoxLayout(caja)
        self.r_normal = QRadioButton("Catálogo normal — 3 × 6 por página, con fotos y códigos de barras")
        self.r_simple = QRadioButton("Catálogo simplificado — 6 × 12 por página, código grande y colores por medida")
        self.r_lista = QRadioButton("Lista de precios — 6 × 12 por página")
        self.r_normal.setChecked(True)
        self.grupo = QButtonGroup(self)
        for r in (self.r_normal, self.r_simple, self.r_lista):
            self.grupo.addButton(r)
            h.addWidget(r)
            r.toggled.connect(self._actualizar_opciones)
        raiz.addWidget(caja)

        caja2 = QGroupBox("2. Materiales a incluir")
        v = QVBoxLayout(caja2)
        barra = QHBoxLayout()
        b1, b2 = QPushButton("Marcar todos"), QPushButton("Quitar todos")
        b1.clicked.connect(lambda: marcar_todo(self.lista, True))
        b2.clicked.connect(lambda: marcar_todo(self.lista, False))
        barra.addWidget(b1)
        barra.addWidget(b2)
        barra.addStretch()
        self.lbl_codigos = QLabel()
        barra.addWidget(self.lbl_codigos)
        v.addLayout(barra)
        self.lista = lista_con_checks([])
        self.lista.setMinimumHeight(170)
        self.lista.itemChanged.connect(lambda _i: self._actualizar_conteo())
        v.addWidget(self.lista)
        raiz.addWidget(caja2, 1)

        caja3 = QGroupBox("3. Opciones y archivo")
        g = QVBoxLayout(caja3)
        self.chk_precios = QCheckBox("Mostrar precios (si se desmarca, solo aparece el símbolo $ para escribirlos a mano)")
        self.chk_precios.setChecked(True)
        g.addWidget(self.chk_precios)
        fila = QHBoxLayout()
        fila.addWidget(QLabel("Guardar como:"))
        self.ed_salida = QLineEdit()
        self.ed_salida.setPlaceholderText("(automático en la carpeta de salidas)")
        fila.addWidget(self.ed_salida, 1)
        bex = QPushButton("Examinar…")
        bex.clicked.connect(self._examinar)
        fila.addWidget(bex)
        g.addLayout(fila)
        raiz.addWidget(caja3)

        fila = QHBoxLayout()
        self.btn_generar = QPushButton("Generar PDF")
        self.btn_generar.setObjectName("primario")
        self.btn_generar.clicked.connect(self.generar)
        self.btn_cancelar = QPushButton("Cancelar")
        self.btn_cancelar.setEnabled(False)
        self.btn_cancelar.clicked.connect(self._cancelar)
        self.btn_abrir = QPushButton("Abrir PDF")
        self.btn_abrir.setEnabled(False)
        self.btn_abrir.clicked.connect(lambda: abrir_ruta(self.ultimo_pdf))
        self.btn_carpeta = QPushButton("Abrir carpeta")
        self.btn_carpeta.clicked.connect(lambda: abrir_ruta(self.app.rutas.salidas))
        for b in (self.btn_generar, self.btn_cancelar, self.btn_abrir, self.btn_carpeta):
            fila.addWidget(b)
        fila.addStretch()
        raiz.addLayout(fila)
        self.barra = QProgressBar()
        self.barra.setTextVisible(True)
        raiz.addWidget(self.barra)
        self.log = QPlainTextEdit()
        self.log.setReadOnly(True)
        self.log.setMaximumHeight(90)
        raiz.addWidget(self.log)
        self.refrescar()

    # ------------------------------------------------------------------ estado
    def refrescar(self) -> None:
        """Recarga la lista de materiales conservando lo marcado; los materiales nuevos aparecen marcados."""
        marcados = set(claves_marcadas(self.lista))
        conocidos = {self.lista.item(i).data(Qt.UserRole) for i in range(self.lista.count())}
        self.lista.blockSignals(True)
        self.lista.clear()
        for m in self.app.gestion.listar_materiales():
            it = QListWidgetItem(f"{m['clave']}  —  {m['nombre']}   ({m['n_codigos']} códigos)")
            it.setData(Qt.UserRole, m["clave"])
            it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            nuevo = m["clave"] not in conocidos
            it.setCheckState(Qt.Checked if (nuevo or m["clave"] in marcados) else Qt.Unchecked)
            self.lista.addItem(it)
        self.lista.blockSignals(False)
        self._actualizar_opciones()
        self._actualizar_conteo()

    def formato(self) -> str:
        return "simplificado" if self.r_simple.isChecked() else "lista" if self.r_lista.isChecked() else "normal"

    def _actualizar_opciones(self) -> None:
        self.chk_precios.setEnabled(self.formato() != "simplificado")

    def _materiales(self):
        marcados = claves_marcadas(self.lista)
        if len(marcados) == self.lista.count():
            return None, ""
        return marcados, "_".join(marcados) if len(marcados) <= 6 else f"{len(marcados)}_materiales"

    def _actualizar_conteo(self) -> None:
        mats, _ = self._materiales()
        n = sum(1 for _ in self.app.catalogo.todos_los_codigos(mats)) if (mats is None or mats) else 0
        self.lbl_codigos.setText(f"<b>{n}</b> códigos seleccionados")
        self.btn_generar.setEnabled(n > 0 and self.worker is None)

    @seguro
    def _examinar(self) -> None:
        mats, etiqueta = self._materiales()
        base = self.app.nombre_salida(self.formato(), etiqueta, self.chk_precios.isChecked())
        ruta, _ = QFileDialog.getSaveFileName(self, "Guardar PDF como", str(base), "PDF (*.pdf)")
        if ruta:
            self.ed_salida.setText(ruta)

    # --------------------------------------------------------------- generación
    @seguro
    def generar(self) -> None:
        mats, etiqueta = self._materiales()
        salida = self.ed_salida.text().strip() or None
        self.log.clear()
        self.barra.setValue(0)
        self.btn_generar.setEnabled(False)
        self.btn_cancelar.setEnabled(True)
        self.btn_abrir.setEnabled(False)
        self.window().bloquear_navegacion(True)
        self.worker = GenerarPDF(self.app, self.formato(), materiales=mats, etiqueta=etiqueta,
                                 mostrar_precios=self.chk_precios.isChecked(), salida=salida)
        self.worker.progreso.connect(lambda h, t: (self.barra.setMaximum(max(t, 1)), self.barra.setValue(h)))
        self.worker.mensaje.connect(self.log.appendPlainText)
        self.worker.terminado.connect(self._terminado)
        self.worker.fallo.connect(self._fallo)
        self.worker.cancelado.connect(self._cancelado)
        self.worker.finished.connect(self._limpiar)
        self.worker.start()

    def _cancelar(self) -> None:
        if self.worker:
            self.worker.cancelar()
            self.btn_cancelar.setEnabled(False)
            self.log.appendPlainText("Cancelando…")

    def _terminado(self, ruta: str) -> None:
        self.ultimo_pdf = ruta
        self.barra.setValue(self.barra.maximum())
        self.log.appendPlainText(f"✓ PDF generado: {ruta}")
        self.btn_abrir.setEnabled(True)

    def _fallo(self, texto: str) -> None:
        self.log.appendPlainText(f"✗ {texto}")
        avisar(self, texto, "No se pudo generar el PDF", QMessageBox.Warning)

    def _cancelado(self) -> None:
        self.log.appendPlainText("Generación cancelada.")

    def _limpiar(self) -> None:
        self.worker = None
        self.btn_cancelar.setEnabled(False)
        self.window().bloquear_navegacion(False)
        self._actualizar_conteo()
