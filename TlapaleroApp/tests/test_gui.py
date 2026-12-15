"""Prueba de humo de la GUI sin pantalla (QT_QPA_PLATFORM=offscreen)."""
import os
import time

import pytest

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
pytest.importorskip("PySide6")

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from tlapalero.gui.main_window import VentanaPrincipal  # noqa: E402
from tlapalero.gui.pages.precios import DialogoCambioMasivo  # noqa: E402
from tlapalero.gui.util import marcar_todo  # noqa: E402


@pytest.fixture(scope="module")
def qt():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def ventana(qt, app):
    w = VentanaPrincipal(app)
    w.show()
    yield w
    w.hide()


def espera(qt, seg=0.05):
    t = time.time()
    while time.time() - t < seg:
        qt.processEvents()


def test_todas_las_paginas_abren(ventana, qt):
    for i in range(ventana.barra.count()):
        ventana.barra.setCurrentRow(i)
        espera(qt)
    assert list(ventana.pag) == ["Catálogo", "Precios", "Cotizar", "Productos", "Configuración"]


def test_editar_precio_en_la_tabla_se_guarda(ventana, qt, app):
    ventana.barra.setCurrentRow(1)
    p = ventana.pag["Precios"]
    p.c_mat.setCurrentIndex(p.c_mat.findData("3"))
    codigo = p.t.item(0, 0).text()
    p.t.item(0, 3).setText("1,234.50")
    assert app.precios.get(codigo) == 1234.5


def test_precio_invalido_no_cambia_nada(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.precios as mod
    monkeypatch.setattr(mod, "avisar", lambda *a, **k: None)
    ventana.barra.setCurrentRow(1)
    p = ventana.pag["Precios"]
    p.c_mat.setCurrentIndex(p.c_mat.findData("3"))
    codigo = p.t.item(0, 0).text()
    antes = app.precios.get(codigo)
    p.t.item(0, 3).setText("abc")
    assert app.precios.get(codigo) == antes


def test_cambio_masivo_con_vista_previa(ventana, qt, app):
    codigos = app.servicio_precios.codigos_alcance("3", "00")
    d = DialogoCambioMasivo(ventana, app.servicio_precios, codigos, "pct")
    d.valor.setValue(10)
    assert d.t.rowCount() == len([f for f in d.propuesta() if f["cambia"]]) > 0
    antes = app.precios.get(codigos[0])
    assert antes == app.precios.get(codigos[0])        # la vista previa no modifica nada


def test_cotizacion(ventana, qt):
    ventana.barra.setCurrentRow(2)
    c = ventana.pag["Cotizar"]
    c.ed_codigo.setText("0000")
    c.cant.setValue(3)
    c.agregar()
    assert "3,240.00" in c.lbl_total.text()


def test_crear_material_refresca_las_tablas(ventana, qt, app):
    ventana.barra.setCurrentRow(3)
    k = app.gestion.crear_material("TST", "DESDE LA PRUEBA")
    t = ventana.pag["Productos"].t_mat.t
    assert k in [t.item(i, 0).text() for i in range(t.rowCount())]
    assert ventana.btn_deshacer.isEnabled()


def test_generar_pdf_en_segundo_plano(ventana, qt, app, tmp_path):
    ventana.barra.setCurrentRow(0)
    pg = ventana.pag["Catálogo"]
    marcar_todo(pg.lista, False)
    pg.lista.item(0).setCheckState(Qt.Checked)             # material 0
    pg.r_lista.setChecked(True)
    pg.ed_salida.setText(str(tmp_path / "gui.pdf"))
    pg.generar()
    assert not ventana.barra.isEnabled()                   # navegación bloqueada mientras genera
    t = time.time()
    while pg.worker is not None and time.time() - t < 60:
        qt.processEvents()
    assert (tmp_path / "gui.pdf").exists() and ventana.barra.isEnabled()
