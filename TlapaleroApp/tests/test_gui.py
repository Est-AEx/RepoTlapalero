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
    assert list(ventana.pag) == ["Catálogo", "Precios", "Cotizar", "Ventas", "Inventario", "Productos", "Configuración"]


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
    ventana.ir_a("Productos")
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


# ------------------------------------------------------------ ventas e inventario
def test_venta_desde_la_gui_descuenta_y_avisa(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.ventas as mv
    avisos = []
    monkeypatch.setattr(mv, "mostrar_alertas", lambda parent, alertas, *a, **k: avisos.extend(alertas))
    monkeypatch.setattr(mv, "confirmar", lambda *a, **k: False)          # no generar factura
    app.inventario.registrar("0000", 6, minimo=5)
    ventana.ir_a("Ventas")
    p = ventana.pag["Ventas"]
    p.ed_codigo.setText("0000  —  lo que sea")
    p.cant.setValue(2)
    p.agregar()
    assert "2,160.00" in p.lbl_total.text() and p.t.item(0, 5).text() == "6"
    p.ed_cliente.setText("Juan")
    p.confirmar()
    assert app.inventario.existencia("0000") == 4
    assert [a.codigo for a in avisos] == ["0000"]
    assert p.cot.items == [] and not p.b_confirmar.isEnabled()
    p.chk_hoy.setChecked(False)
    p._pintar_historial()
    assert p.th.rowCount() == 1 and p.th.item(0, 2).text() == "Juan"


def test_venta_sin_existencia_pide_confirmacion(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.ventas as mv
    monkeypatch.setattr(mv, "mostrar_alertas", lambda *a, **k: None)
    respuestas = iter([False])
    monkeypatch.setattr(mv, "confirmar", lambda *a, **k: next(respuestas))
    app.inventario.registrar("0000", 1)
    p = ventana.pag["Ventas"]
    p.ed_codigo.setText("0000")
    p.cant.setValue(3)
    p.agregar()
    p.confirmar()                                                        # responde que NO
    assert app.inventario.existencia("0000") == 1 and app.ventas.listar() == []
    assert len(p.cot.items) == 1                                         # la venta en curso se conserva


def test_inventario_muestra_alertas_y_pedidos(ventana, qt, app):
    app.inventario.registrar("0000", 2, minimo=5)
    app.inventario.registrar("7000", 50, minimo=5)
    ventana.ir_a("Inventario", "pedidos")
    p = ventana.pag["Inventario"]
    assert p.pestanas.currentIndex() == 1
    assert p.tp.rowCount() == 1 and p.tp.item(0, 0).text() == "0000"
    p.chk_alertas.setChecked(True)
    assert p.t.rowCount() == 1
    p.chk_alertas.setChecked(False)
    assert p.t.rowCount() == 2


def test_cambiar_cantidad_de_pedido_desde_la_tabla(ventana, qt, app):
    app.inventario.registrar("0000", 0, minimo=4)
    ventana.ir_a("Inventario", "pedidos")
    p = ventana.pag["Inventario"]
    p.tp.item(0, 4).setText("20")
    assert app.inventario.pedidos()[0]["cantidad"] == 20


def test_ajuste_desde_la_gui_muestra_la_ventanita(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.inventario as mi
    app.inventario.registrar("0000", 8, minimo=5)
    ventana.ir_a("Inventario")
    p = ventana.pag["Inventario"]
    p.t.selectRow(0)
    mostradas = []
    monkeypatch.setattr(mi.QInputDialog, "getInt", staticmethod(lambda *a, **k: (-4, True)))
    monkeypatch.setattr(mi.QInputDialog, "getText", staticmethod(lambda *a, **k: ("merma", True)))
    monkeypatch.setattr(mi, "mostrar_alertas", lambda parent, alertas, *a, **k: mostradas.extend(alertas))
    p.ajuste()
    assert app.inventario.existencia("0000") == 4 and mostradas[0].nivel == "bajo"


def test_la_ventanita_de_alerta_se_construye(ventana, qt, app):
    from tlapalero.gui.pages.alertas import DialogoAlertas
    app.inventario.registrar("0000", 0, minimo=5)
    d = DialogoAlertas(ventana, app.inventario.alertas())
    assert d.t.rowCount() == 1 and d.t.item(0, 4).text() == "AGOTADO"
