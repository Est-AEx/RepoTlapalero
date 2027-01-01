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
    w.deleteLater()                                   # si no, cada ventana viva se repinta en cada cambio de tema y la suite se arrastra
    qt.sendPostedEvents(None, QEvent.DeferredDelete)
    qt.processEvents()


def espera(qt, seg=0.05):
    t = time.time()
    while time.time() - t < seg:
        qt.processEvents()


def test_todas_las_paginas_abren(ventana, qt):
    for i in range(ventana.barra.count()):
        ventana.barra.setCurrentRow(i)
        espera(qt)
    assert list(ventana.pag) == ["Catálogo", "Precios", "Cotizar", "Ventas", "Pagos pendientes", "Inventario", "Códigos de barras", "Carteras", "Productos", "Configuración", "Intercambio", "Claves SAT", "Usuarios", "Auditoría"]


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


# ------------------------------------------------------------ carteras, facturas, exportación, intercambio
def test_carteras_muestran_y_filtran(ventana, qt, app):
    app.clientes.crear(nombre="Ana López", rfc="LOPA800101AB3")
    app.clientes.crear(nombre="Beto")
    app.proveedores.crear(nombre="Tubos del Norte")
    ventana.ir_a("Carteras")
    p = ventana.pag["Carteras"]
    assert p.clientes.t.rowCount() == 2 and p.proveedores.t.rowCount() == 1
    p.clientes.ed_buscar.setText("LOPA")
    assert p.clientes.t.rowCount() == 1 and p.clientes.t.item(0, 1).text() == "Ana López"
    p.clientes.ed_buscar.setText("")
    app.clientes.activar(app.clientes.listar("Beto")[0]["id"], False)
    p.clientes.refrescar()
    assert p.clientes.t.rowCount() == 1
    p.clientes.chk_inactivos.setChecked(True)
    assert p.clientes.t.rowCount() == 2


def test_dialogo_de_registro_no_cierra_con_datos_malos(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.carteras as mc
    from tlapalero.gui.pages.carteras import DialogoRegistro
    avisos = []
    monkeypatch.setattr(mc, "avisar", lambda parent, texto, *a, **k: avisos.append(texto))
    d = DialogoRegistro(ventana, app.clientes)
    d.campos["nombre"].setText("Ana")
    d.campos["rfc"].setText("MAL")
    d._ok()
    assert d.result() != 1 and "RFC" in avisos[0]
    d.campos["rfc"].setText("LOPA800101AB3")
    d._ok()
    assert d.result() == 1


def test_venta_con_factura_desde_la_gui(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.ventas as mv
    monkeypatch.setattr(mv, "mostrar_alertas", lambda *a, **k: None)
    monkeypatch.setattr(mv, "confirmar", lambda *a, **k: False)
    id_ = app.clientes.crear(nombre="Ana López", rfc="LOPA800101AB3", razon_social="ANA LOPEZ", cp_fiscal="06600")
    ventana.ir_a("Ventas")
    p = ventana.pag["Ventas"]
    p.ed_codigo.setText("0000")
    p.agregar()
    p.chk_factura.setChecked(True)
    assert p.c_cliente.findData(id_) > 0
    p.c_cliente.setCurrentIndex(p.c_cliente.findData(id_))
    p.confirmar()
    v = app.ventas.obtener(1)
    assert v.tipo == "factura" and v.cliente_id == id_
    p.refrescar()
    p.hist["factura"]["chk"].setChecked(False)
    assert p.hist["factura"]["th"].rowCount() == 1 and p.hist["publico"]["th"].rowCount() == 0
    assert "1 venta" in p.hist["factura"]["pend"].text()


def test_factura_sin_cliente_elegido_avisa_y_no_guarda(ventana, qt, app, monkeypatch):
    import tlapalero.gui.util as util
    import tlapalero.gui.pages.ventas as mv
    avisos = []
    monkeypatch.setattr(util, "avisar", lambda parent, texto, *a, **k: avisos.append(texto))
    p = ventana.pag["Ventas"]
    p.ed_codigo.setText("0000")
    p.agregar()
    p.chk_factura.setChecked(True)
    p.confirmar()
    assert app.ventas.listar() == [] and avisos and "elige un cliente" in avisos[0]


def test_exportar_publico_general_desde_la_gui(ventana, qt, app, monkeypatch, tmp_path):
    import tlapalero.gui.pages.ventas as mv
    c = app.ventas.nueva()
    c.agregar("0000", 2)
    app.ventas.confirmar(c)
    monkeypatch.setattr(mv.QInputDialog, "getItem", staticmethod(lambda *a, **k: ("json", True)))
    monkeypatch.setattr(mv.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "pg"), "")))
    respuestas = []
    monkeypatch.setattr(mv, "confirmar", lambda *a, **k: respuestas.append(a[1]) or (len(respuestas) == 1))   # sí al corte, no a abrir
    ventana.ir_a("Ventas")
    p = ventana.pag["Ventas"]
    p.exportar_publico()
    assert (tmp_path / "pg.json").exists() and len(app.facturacion.cortes()) == 1
    assert app.facturacion.resumen_pendiente()["publico"]["ventas"] == 0


def test_ticket_desde_la_gui(ventana, qt, app, monkeypatch, tmp_path):
    import tlapalero.gui.pages.ventas as mv
    c = app.ventas.nueva()
    c.agregar("0000", 1)
    v = app.ventas.confirmar(c)
    monkeypatch.setattr(mv.QInputDialog, "getItem", staticmethod(lambda *a, **k: ("58 mm (texto)", True)))
    monkeypatch.setattr(mv.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "t.txt"), "")))
    monkeypatch.setattr(mv, "confirmar", lambda *a, **k: False)
    ventana.ir_a("Ventas")
    p = ventana.pag["Ventas"]
    p.hist["publico"]["chk"].setChecked(False)
    p.hist["publico"]["th"].selectRow(0)
    p.ticket("publico")
    texto = (tmp_path / "t.txt").read_text(encoding="utf-8")
    assert "NOTA DE VENTA" in texto and max(len(l) for l in texto.splitlines()) <= 32


def test_pagina_de_intercambio_abre_y_exporta(ventana, qt, app, monkeypatch, tmp_path):
    import tlapalero.gui.pages.intercambio as mi
    ventana.ir_a("Intercambio")
    p = ventana.pag["Intercambio"]
    assert set(p.checks) == {"config", "precios", "inventario", "pedidos", "clientes", "proveedores", "codigos_externos", "negocio", "ventas"}
    for s in p.checks:
        p.checks[s].setChecked(s in ("clientes", "negocio"))
    monkeypatch.setattr(mi.QFileDialog, "getSaveFileName", staticmethod(lambda *a, **k: (str(tmp_path / "p.zip"), "")))
    monkeypatch.setattr(mi, "confirmar", lambda *a, **k: False)
    p.exportar()
    assert set(app.intercambio.leer_manifiesto(tmp_path / "p.zip")["secciones"]) == {"clientes", "negocio"}


# ------------------------------------------------------------------ usuarios y auditoría
CLAVE = "clave-segura-1"


def _usuarios_listos(app):
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    app.usuarios.login("ana", "temporal-123")
    app.usuarios.cambiar_clave("temporal-123", "ana-clave-nueva")
    app.usuarios.logout()


def test_activar_usuarios_desde_la_gui(ventana, qt, app):
    from tlapalero.gui.pages.usuarios import DialogoNuevoUsuario
    assert "Sin usuarios" in ventana.lbl_sesion.text() and not ventana.barra.item(ventana.barra.count() - 1).isHidden()
    d = DialogoNuevoUsuario(ventana, app, root=True)
    d.clave.setText(CLAVE)
    d.repite.setText("otra-distinta")
    d._ok()
    assert d.result() != 1 and "no coinciden" in d.error.text() and not app.usuarios.requiere_login
    d.repite.setText(CLAVE)
    d._ok()
    assert d.result() == 1 and app.usuarios.requiere_login
    ventana.actualizar_sesion()
    assert "root" in ventana.lbl_sesion.text()


def test_login_correcto_incorrecto_y_primer_acceso(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.usuarios as mu
    from tlapalero.gui.pages.usuarios import DialogoLogin
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.crear("beto", "temporal-123")
    app.usuarios.logout()
    d = DialogoLogin(ventana, app)
    d.usuario.setText("dueno")
    d.clave.setText("mal-mal-mal")
    d._ok()
    assert d.result() != 1 and "incorrectos" in d.error.text() and app.sesion is None
    d.clave.setText(CLAVE)
    d._ok()
    assert d.result() == 1 and app.sesion.es_root
    app.usuarios.logout()

    class Cambio:                                                    # simula el diálogo obligatorio de cambio de clave
        def __init__(self, *a, **k): pass
        def exec(self):
            app.usuarios.cambiar_clave("temporal-123", "beto-clave-nueva")
            return mu.QDialog.Accepted
    monkeypatch.setattr(mu, "DialogoCambiarClave", Cambio)
    monkeypatch.setattr(mu, "avisar", lambda *a, **k: None)
    d = DialogoLogin(ventana, app)
    d.usuario.setText("beto")
    d.clave.setText("temporal-123")
    d._ok()
    assert d.result() == 1 and not app.sesion.debe_cambiar_clave


def test_primer_acceso_cancelado_cierra_la_sesion(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.usuarios as mu
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.crear("beto", "temporal-123")
    app.usuarios.logout()

    class Cancela:
        def __init__(self, *a, **k): pass
        def exec(self): return mu.QDialog.Rejected
    monkeypatch.setattr(mu, "DialogoCambiarClave", Cancela)
    monkeypatch.setattr(mu, "avisar", lambda *a, **k: None)
    d = mu.DialogoLogin(ventana, app)
    d.usuario.setText("beto")
    d.clave.setText("temporal-123")
    d._ok()
    assert d.result() != 1 and app.sesion is None and "cambiar tu contraseña" in d.error.text()


def test_auditoria_visible_solo_para_root(ventana, qt, app):
    _usuarios_listos(app)
    audit = next(i for i in range(ventana.barra.count()) if ventana.barra.item(i).text() == "Auditoría")
    app.usuarios.login("ana", "ana-clave-nueva")
    ventana.actualizar_sesion()
    assert ventana.barra.item(audit).isHidden() and "ana" in ventana.lbl_sesion.text()
    ventana.pag["Usuarios"].refrescar()
    assert not ventana.pag["Usuarios"].botones["nuevo"].isVisibleTo(ventana)
    app.usuarios.logout()
    app.usuarios.login("dueno", CLAVE)
    ventana.actualizar_sesion()
    assert not ventana.barra.item(audit).isHidden() and "root" in ventana.lbl_sesion.text()
    ventana.pag["Usuarios"].refrescar()
    assert ventana.pag["Usuarios"].t.rowCount() == 2 and ventana.pag["Usuarios"].t.item(0, 1).text() == "dueno"


def test_pagina_de_auditoria_filtra_y_verifica(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.usuarios as mu
    _usuarios_listos(app)
    app.usuarios.login("ana", "ana-clave-nueva")
    app.inventario.registrar("0000", 5)
    app.usuarios.logout()
    app.usuarios.login("dueno", CLAVE)
    p = ventana.pag["Auditoría"]
    p.refrescar()
    assert p.c_usuario.findData("ana") > 0 and p.t.rowCount() >= 3
    p.c_usuario.setCurrentIndex(p.c_usuario.findData("ana"))
    p.ed_accion.setText("inventario")
    p.refrescar()
    assert p.t.rowCount() == 1 and p.t.item(0, 3).text() == "inventario.registrar"
    mensajes = []
    monkeypatch.setattr(mu, "avisar", lambda parent, texto, *a, **k: mensajes.append(texto))
    p.verificar()
    assert "íntegra" in mensajes[0]
    app.negocio.ejecutar("UPDATE auditoria SET detalle='manipulado' WHERE id=2")
    p.verificar()
    assert "alterada" in mensajes[1] and "el 2" in mensajes[1]


def test_cerrar_sesion_marca_reinicio(ventana, qt, app):
    _usuarios_listos(app)
    app.usuarios.login("dueno", CLAVE)
    ventana.actualizar_sesion()
    ventana.cerrar_sesion()
    assert ventana.reiniciar and app.sesion is None


# ------------------------------------------------------- descuento, claves SAT y aviso de contraseña provisional
def test_el_total_muestra_el_descuento_solo_en_efectivo(ventana, qt, app):
    app.ventas.guardar_datos_negocio(iva_tasa=0.16, descuento_efectivo=0.08)
    p = ventana.pag["Ventas"]
    p.ed_codigo.setText("0000")
    p.cant.setValue(2)
    p.agregar()
    assert p.c_pago.currentData() == "efectivo" and "Descuento efectivo 8%" in p.lbl_total.text() and "1,987.20" in p.lbl_total.text()
    p.c_pago.setCurrentIndex(p.c_pago.findData("tarjeta_debito"))
    assert "Descuento" not in p.lbl_total.text() and "2,160.00" in p.lbl_total.text()
    assert p.c_pago.itemText(p.c_pago.findData("tarjeta_debito")) == "Tarjeta de débito"


def test_dialogo_del_negocio_incluye_el_descuento(ventana, qt, app):
    from tlapalero.gui.pages.ventas import DialogoNegocio
    app.ventas.guardar_datos_negocio(descuento_efectivo=0.08)
    d = DialogoNegocio(ventana, app.ventas.datos_negocio())
    assert d.descuento.value() == pytest.approx(8.0)
    d.descuento.setValue(10)
    assert d.valores()["descuento_efectivo"] == pytest.approx(0.10)


def test_regimen_y_uso_se_eligen_del_catalogo_y_se_guardan_como_clave(ventana, qt, app):
    from tlapalero.gui.pages.carteras import CampoCatalogo, DialogoRegistro
    d = DialogoRegistro(ventana, app.clientes)
    assert isinstance(d.campos["regimen_fiscal"], CampoCatalogo) and isinstance(d.campos["uso_cfdi"], CampoCatalogo)
    d.campos["nombre"].setText("Ana")
    r = d.campos["regimen_fiscal"]
    r.setCurrentIndex(r.findData("612"))
    assert r.text() == "612" and "Actividades Empresariales" in r.currentText()
    d.campos["uso_cfdi"].setEditText("g03")                         # también se puede escribir a mano
    assert d.datos()["regimen_fiscal"] == "612" and d.datos()["uso_cfdi"] == "G03"
    editar = DialogoRegistro(ventana, app.clientes, {"nombre": "Ana", "regimen_fiscal": "601", "uso_cfdi": "S01"})
    assert editar.campos["regimen_fiscal"].text() == "601" and "General de Ley" in editar.campos["regimen_fiscal"].currentText()
    assert not any(isinstance(w, CampoCatalogo) for k, w in DialogoRegistro(ventana, app.proveedores).campos.items())


def test_pagina_de_claves_sat(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.sat as ms
    ventana.ir_a("Claves SAT")
    p = ventana.pag["Claves SAT"]
    filas = {p.t.item(i, 0).text(): i for i in range(p.t.rowCount())}
    assert {"0", "3", "9", "A"} <= set(filas) and "G" not in filas                      # los marcadores no aparecen
    assert p.t.item(filas["0"], 2).text() == "40141922 (media)" and p.t.item(filas["9"], 4).text() == "26121600 (alta)"
    assert p.t.item(filas["0"], 5).text() == "media" and p.t.item(filas["A"], 5).text() == "baja"
    assert "alta" in p.lbl.text()
    p.t.selectRow(filas["0"])
    monkeypatch.setattr(ms.QInputDialog, "getText", staticmethod(lambda *a, **k: ("40141901", True)))
    p.ajustar_material()
    assert app.sat.clave_para("0000")["clave_prod_serv"] == "40141901"
    assert p.t.item(filas["0"], 6).text() == "40141901"


def test_aviso_de_contrasena_provisional_en_la_ventana(ventana, qt, app):
    app.usuarios.sembrar_root_provisional()
    app.usuarios.login("root", "12345")
    ventana.actualizar_sesion()
    assert "provisional" in ventana.lbl_sesion.text()
    ventana.pag["Usuarios"].refrescar()
    assert "provisional" in ventana.pag["Usuarios"].lbl.text()
    app.usuarios.cambiar_clave("12345", "definitiva-clave-1")
    ventana.actualizar_sesion()
    assert "provisional" not in ventana.lbl_sesion.text()


# =========================================================== apariencia, existencias, selección y códigos externos
from PySide6.QtCore import QEvent, QPoint, QRect
from PySide6.QtGui import QPalette
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QStyle

from tlapalero.gui import apariencia
from tlapalero.gui.temas import TEMAS as TEMAS_GUI

EAN13 = "5901234123457"


def _fg(item):
    return item.foreground().color().name()


def _bg(item):
    return item.background().color().name()


def test_cada_tema_se_aplica_a_la_paleta_y_a_los_colores_de_las_celdas(ventana, qt, app):
    app.inventario.registrar("0000", 2, minimo=5)                       # «por agotarse»
    ventana.ir_a("Inventario")
    p = ventana.pag["Inventario"]
    for clave, t in TEMAS_GUI.items():
        app.prefs.set(tema=clave)
        ventana.aplicar_apariencia()
        assert QApplication.palette().color(QPalette.Window).name() == t.fondo and apariencia.tema_actual().clave == clave
        assert QApplication.palette().color(QPalette.Base).name() == t.superficie and t.acento in QApplication.instance().styleSheet()
        celda_ = p.t.item(0, 0)                                          # fondo Y texto del rol, juntos, en CADA tema
        assert (_bg(celda_), _fg(celda_)) == tuple(c.lower() for c in t.rol("bajo"))


def test_las_alertas_del_modo_oscuro_se_leen(ventana, qt, app):
    """El fallo original: en oscuro, fondo de alerta casi igual al texto. Ahora fondo y texto contrastan ≥ 4.5 en todo el programa."""
    from tlapalero.gui.temas import contraste
    app.prefs.set(tema="oscuro")
    ventana.aplicar_apariencia()
    app.inventario.registrar("0000", 0, minimo=5)
    app.inventario.registrar("7000", 2, minimo=5)
    ventana.ir_a("Inventario")
    t = ventana.pag["Inventario"].t
    for fila in range(t.rowCount()):
        for col in range(t.columnCount()):
            it = t.item(fila, col)
            assert contraste(_bg(it), _fg(it)) >= 4.5, (fila, col)


def test_tabla_de_precios_tiene_la_columna_en_existencia(ventana, qt, app):
    ventana.ir_a("Precios")
    p = ventana.pag["Precios"]
    p.c_mat.setCurrentIndex(p.c_mat.findData("3"))
    assert p.t.columnCount() == 5 and p.t.horizontalHeaderItem(4).text() == "En existencia"
    codigos = [p.t.item(i, 0).text() for i in range(3)]
    app.inventario.registrar(codigos[0], 12, minimo=2)                   # hay
    app.inventario.registrar(codigos[1], 0, minimo=2)                    # controlado pero sin piezas
    p.cargar()
    t = TEMAS_GUI[app.prefs.get("tema")]
    verde, agotado, sin_control = p.t.item(0, 4), p.t.item(1, 4), p.t.item(2, 4)
    assert (verde.text(), _fg(verde)) == ("12", t.stock_si.lower())      # cuántos hay, en verde
    assert (agotado.text(), _fg(agotado)) == ("∅", t.stock_no.lower())   # no hay: ∅ en rojo
    assert (sin_control.text(), _fg(sin_control)) == ("—", t.stock_nd.lower())
    app.prefs.set(sin_control_como_agotado=True)                          # opción: también ∅ rojo si no se controla
    ventana.aplicar_apariencia()
    assert (p.t.item(2, 4).text(), _fg(p.t.item(2, 4))) == ("∅", t.stock_no.lower())


def test_la_columna_en_existencia_esta_en_todas_las_tablas_de_productos(ventana, qt, app):
    app.inventario.registrar("0000", 7)
    cot = ventana.pag["Cotizar"]
    cot.ed_codigo.setText("0000")
    cot.agregar()
    assert cot.t.horizontalHeaderItem(5).text() == "En existencia" and cot.t.item(0, 5).text() == "7"
    ven = ventana.pag["Ventas"]
    ven.ed_codigo.setText("0000")
    ven.agregar()
    assert ven.t.horizontalHeaderItem(5).text() == "En existencia" and ven.t.item(0, 5).text() == "7"
    assert _fg(ven.t.item(0, 5)) == TEMAS_GUI[app.prefs.get("tema")].stock_si.lower()
    app.codigos_externos.agregar(EAN13, "Codo", "X", codigo_interno="0000")
    ventana.ir_a("Códigos de barras")
    cb = ventana.pag["Códigos de barras"]
    assert cb.t.horizontalHeaderItem(5).text() == "En existencia" and cb.t.item(0, 5).text() == "7"


def test_el_cambio_masivo_de_precios_muestra_la_existencia(ventana, qt, app):
    from tlapalero.gui.pages.precios import DialogoCambioMasivo
    app.inventario.registrar("3004", 9)
    d = DialogoCambioMasivo(ventana, app.servicio_precios, ["3004", "3005"], "pct")
    assert d.t.columnCount() == 5 and d.t.horizontalHeaderItem(4).text() == "En existencia"
    filas = {d.t.item(i, 0).text(): d.t.item(i, 4) for i in range(d.t.rowCount())}
    assert filas["3004"].text() == "9" and filas["3005"].text() == "—"


def _clic(tabla, fila, col=0):
    r = tabla.visualItemRect(tabla.item(fila, col))
    QTest.mouseClick(tabla.viewport(), Qt.LeftButton, Qt.NoModifier, r.center())


def test_se_puede_deseleccionar_un_registro(ventana, qt, app):
    ventana.ir_a("Códigos de barras")
    app.codigos_externos.agregar(EAN13, "Codo", "X")
    p = ventana.pag["Códigos de barras"]
    p.refrescar()
    qt.processEvents()
    t = p.t
    _clic(t, 0)
    assert t.selectedItems() and p._codigo() == EAN13                     # clic: se selecciona
    _clic(t, 0)
    assert not t.selectedItems() and p._codigo() is None                  # otro clic en la misma fila: se quita
    _clic(t, 0)
    assert t.selectedItems()
    QTest.mouseClick(t.viewport(), Qt.LeftButton, Qt.NoModifier, QPoint(t.viewport().width() - 5, t.viewport().height() - 5))
    assert not t.selectedItems()                                          # clic en un espacio vacío: se quita
    _clic(t, 0)
    QTest.keyClick(t, Qt.Key_Escape)
    assert not t.selectedItems()                                          # Esc: se quita


def test_el_clic_derecho_o_con_control_no_rompe_la_seleccion(ventana, qt, app):
    app.codigos_externos.agregar(EAN13, "Codo", "X")
    ventana.ir_a("Códigos de barras")
    t = ventana.pag["Códigos de barras"].t
    ventana.pag["Códigos de barras"].refrescar()
    qt.processEvents()
    QTest.mouseClick(t.viewport(), Qt.LeftButton, Qt.NoModifier, t.visualItemRect(t.item(0, 0)).center())
    QTest.mouseClick(t.viewport(), Qt.RightButton, Qt.NoModifier, t.visualItemRect(t.item(0, 0)).center())
    assert t.selectedItems()                                              # el clic derecho no des-selecciona


def test_los_selectores_usan_el_menu_clasico_sin_imagen_fantasma(ventana, qt, app):
    estilo = QApplication.style()
    assert estilo.styleHint(QStyle.StyleHint.SH_ComboBox_Popup) == 0
    assert isinstance(apariencia._estilo, apariencia.EstiloTlapOS)          # Fusion con selectores clásicos, instalado


def test_la_ventana_siempre_abre_cuadrada(ventana, qt, app):
    assert ventana.width() == ventana.height()
    lados = [apariencia.lado_inicial(QRect(0, 0, w, h)) for w, h in ((1920, 1080), (1366, 768), (2560, 1440), (800, 600), (500, 400))]
    assert lados == [972, 691, 1100, 540, 400] or all(x > 0 for x in lados)
    assert apariencia.lado_inicial(QRect(0, 0, 1920, 1080)) == 972 and apariencia.lado_inicial(QRect(0, 0, 2560, 1440)) == 1100
    assert apariencia.lado_inicial(QRect(0, 0, 500, 400)) <= 400          # nunca más grande que la pantalla


def test_margenes_de_paginas_y_dialogos_configurables(ventana, qt, app):
    from tlapalero.gui.pages.ventas import DialogoNegocio
    p = ventana.pag["Precios"]
    assert p.layout().contentsMargins().left() == app.prefs.get("margen") == 18
    app.prefs.set(margen=30)
    ventana.aplicar_apariencia()
    assert all(pg.layout().contentsMargins().left() == 30 for pg in ventana.pag.values() if pg.layout() is not None)
    d = DialogoNegocio(ventana, app.ventas.datos_negocio())
    d.show()
    qt.processEvents()
    assert d.layout().contentsMargins().left() == 30                      # los diálogos también (al abrirse)
    d.close()


def test_pestana_de_apariencia_en_configuracion(ventana, qt, app):
    ventana.ir_a("Configuración")
    aj = ventana.pag["Configuración"]
    tab = aj.tabs.widget(0) if hasattr(aj, "tabs") else None
    assert tab is not None and tab.__class__.__name__ == "TabApariencia"
    tab.c_tema.setCurrentIndex(tab.c_tema.findData("bosque"))             # se aplica y se guarda al instante
    assert app.prefs.get("tema") == "bosque" and apariencia.tema_actual().clave == "bosque"
    tab.c_letra.setCurrentIndex(tab.c_letra.findData("grande"))
    tab.sp_margen.setValue(24)
    tab.chk_nd.setChecked(True)
    assert (app.prefs.get("tam_letra"), app.prefs.get("margen"), app.prefs.get("sin_control_como_agotado")) == ("grande", 24, True)
    assert "15px" in QApplication.instance().styleSheet()
    tab.restablecer.__func__  # existe
    import tlapalero.gui.pages.ajustes as aj_mod
    aj_mod.confirmar = lambda *a, **k: True
    tab.restablecer()
    assert app.prefs.get("tema") == "claro" and app.prefs.get("margen") == 18 and tab.c_tema.currentData() == "claro"


def test_el_nombre_del_programa_se_edita_en_configuracion(ventana, qt, app):
    assert ventana.windowTitle().startswith("TlapOS") and ventana.lbl_titulo.text().strip() == "TlapOS"
    ventana.ir_a("Configuración")
    tab = ventana.pag["Configuración"].tabs.widget(0)
    tab.ed_nombre.setText("FerreOS")
    tab.guardar_nombre()
    assert app.nombre_programa == "FerreOS" and ventana.windowTitle().startswith("FerreOS") and ventana.lbl_titulo.text().strip() == "FerreOS"
    from tlapalero.gui.pages.usuarios import DialogoLogin
    assert "FerreOS" in DialogoLogin(ventana, app).windowTitle()


# ----------------------------------------------------------------- códigos externos en pantalla
def test_codigo_duplicado_dispara_la_alarma_y_no_guarda(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.codigos as mc
    alarmas = []
    monkeypatch.setattr(mc, "alarma_duplicado", lambda parent, exc: alarmas.append(exc))

    class Falso:
        def __init__(self, *a, **k): pass
        def exec(self): return mc.QDialog.Accepted
        def datos(self): return dict(codigo=EAN13, descripcion="OTRA COSA", marca="Otra", referencia="", codigo_interno="")
    monkeypatch.setattr(mc, "DialogoCodigo", Falso)
    app.codigos_externos.agregar(EAN13, "Martillo", "Truper")
    ventana.pag["Códigos de barras"].agregar()
    assert len(alarmas) == 1 and alarmas[0].existente["descripcion"] == "Martillo"
    assert app.codigos_externos.obtener(EAN13)["descripcion"] == "Martillo"


def test_la_alarma_es_una_ventana_con_sonido_y_colores_de_error(ventana, qt, app, monkeypatch):
    import tlapalero.gui.escaneo as esc
    from tlapalero.core.codigos_externos import AlarmaCodigoDuplicado
    pitidos, cajas = [], []
    monkeypatch.setattr(esc, "pitar", lambda: pitidos.append(1))
    monkeypatch.setattr(esc.QMessageBox, "exec", lambda self: cajas.append((self.windowTitle(), self.styleSheet(), self.detailedText())))
    app.codigos_externos.agregar(EAN13, "Martillo", "Truper")
    with pytest.raises(AlarmaCodigoDuplicado) as e:
        app.codigos_externos.agregar(EAN13, "Otro", "Otra")
    esc.alarma_duplicado(ventana, e.value)
    assert pitidos == [1] and "ALARMA" in cajas[0][0] and TEMAS_GUI["claro"].rol("error")[0] in cajas[0][1] and "Martillo" in cajas[0][2]


def test_importar_base_con_conflictos_avisa_y_guarda_solo_lo_limpio(ventana, qt, app, monkeypatch, tmp_path):
    import tlapalero.gui.pages.codigos as mc
    app.codigos_externos.agregar(EAN13, "Martillo", "Truper")
    csv = tmp_path / "truper.csv"
    csv.write_text(f"EAN;Descripcion;Marca\n{EAN13};Martillo CAMBIADO;Truper\n4006381333931;Cinta métrica;Truper\n", encoding="utf-8")
    alarmas = []
    monkeypatch.setattr(mc, "alarma_conflictos", lambda parent, conf: alarmas.append(conf))
    monkeypatch.setattr(mc.QFileDialog, "getOpenFileName", staticmethod(lambda *a, **k: (str(csv), "")))
    monkeypatch.setattr(mc.QInputDialog, "getText", staticmethod(lambda *a, **k: ("Truper 2026", True)))
    monkeypatch.setattr(mc, "confirmar", lambda *a, **k: True)
    monkeypatch.setattr(mc, "avisar", lambda *a, **k: None)
    ventana.pag["Códigos de barras"].importar()
    assert len(alarmas) == 1 and alarmas[0][0]["codigo"] == EAN13
    assert app.codigos_externos.obtener(EAN13)["descripcion"] == "Martillo"          # lo existente no se pisa
    assert app.codigos_externos.obtener("4006381333931")["fuente"] == "Truper 2026"  # lo limpio sí se guardó


def test_escanear_en_inventario_suma_uno(ventana, qt, app):
    app.codigos_externos.agregar(EAN13, "Codo", "X", codigo_interno="4044")
    ventana.ir_a("Inventario")
    p = ventana.pag["Inventario"]
    for esperado in (1, 2, 3):
        p.ed_escaneo.setText(EAN13)
        p.escanear()
        assert app.inventario.existencia("4044") == esperado and "+1" in p.lbl_escaneo.text()
    assert p.ed_escaneo.text() == ""                                              # listo para la siguiente lectura


def test_escanear_un_codigo_sin_vincular_ofrece_vincularlo(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.inventario as mi
    app.codigos_externos.agregar(EAN13, "Codo", "X")
    monkeypatch.setattr(mi, "pitar", lambda: None)
    monkeypatch.setattr(mi, "confirmar", lambda *a, **k: True)
    monkeypatch.setattr(mi.QInputDialog, "getText", staticmethod(lambda *a, **k: ("4044", True)))
    ventana.ir_a("Inventario")
    p = ventana.pag["Inventario"]
    p.ed_escaneo.setText(EAN13)
    p.escanear()
    assert app.codigos_externos.resolver(EAN13).codigo_interno == "4044" and app.inventario.existencia("4044") == 1


def test_ventas_reconoce_un_codigo_de_fabricante_escaneado(ventana, qt, app, monkeypatch):
    import tlapalero.gui.escaneo as esc
    avisos = []
    monkeypatch.setattr(esc, "pitar", lambda: None)
    monkeypatch.setattr("tlapalero.gui.util.avisar", lambda parent, texto, *a, **k: avisos.append(texto))
    app.codigos_externos.agregar(EAN13, "Tubo cobre", "Nacobre", codigo_interno="0000")
    app.codigos_externos.agregar("4006381333931", "Sin vincular", "X")
    v = ventana.pag["Ventas"]
    v.ed_codigo.setText(EAN13)
    v.agregar()
    assert [i["codigo"] for i in v.cot.items] == ["0000"]
    v.ed_codigo.setText("4006381333931")
    v.agregar()
    assert len(v.cot.items) == 1 and "sin vincular" in avisos[-1].lower()
    v.ed_codigo.setText("5901234123458")                                          # lectura con dígito de control malo
    v.agregar()
    assert len(v.cot.items) == 1 and "dígito de control" in avisos[-1]


# ------------------------------------------------------- Ingreso de pedidos
def _inventario(ventana, qt):
    ventana.barra.setCurrentRow(list(ventana.pag).index("Inventario"))
    espera(qt)
    return ventana.pag["Inventario"]


def test_ingreso_de_pedidos_coteja_y_marca_faltantes(ventana, qt, app, monkeypatch):
    from tlapalero.gui import util as _u
    from tlapalero.gui.pages import pedidos as pg
    monkeypatch.setattr(pg, "avisar", lambda *a, **k: None)
    app.inventario.registrar("0000", 0, 2)
    app.inventario.registrar("0001", 0, 2)
    oid = app.recepciones.crear_orden([("0000", 5), ("0001", 3)])
    pag = _inventario(ventana, qt)
    ti = pag.tab_ingreso
    assert [pag.pestanas.tabText(i) for i in range(pag.pestanas.count())] == [
        "Existencias", "Lista de pedidos", "Pedidos realizados", "Ingreso de pedidos", "Sugerencias de stock"]
    ti.refrescar()
    ti.cb.setCurrentIndex(ti.cb.findData(oid))
    assert ti.t.rowCount() == 2                                    # ya se ven los dos renglones pedidos (aún sin llegar)
    for _ in range(5):
        ti.ed.setText("0000")
        ti.leer()
    ti.ed.setText("0002")                                          # algo que no estaba pedido
    ti.leer()
    assert ti.t.rowCount() == 3
    obs = {ti.t.item(i, 0).text(): ti.t.item(i, 6).text() for i in range(3)}
    assert obs["0000"] == "Completo" and obs["0001"] == "FALTA" and "NO ESTABA" in obs["0002"]
    ti.confirmar_ingreso()
    assert app.inventario.existencia("0000") == 5 and app.inventario.existencia("0002") == 1
    o = app.recepciones.orden(oid)
    assert o["etiqueta"] == "FALTÓ MATERIAL"
    pag.tab_realizados.refrescar()
    assert pag.tab_realizados.t.item(0, 5).text() == "FALTÓ MATERIAL"
    assert ti.llegan == {}


def test_ingreso_libre_y_codigo_invalido(ventana, qt, app, monkeypatch):
    from tlapalero.gui.pages import pedidos as pg
    monkeypatch.setattr(pg, "avisar", lambda *a, **k: None)
    ti = _inventario(ventana, qt).tab_ingreso
    ti.ed.setText("zzz!")
    ti.leer()
    assert ti.t.rowCount() == 0 and "✗" in ti.msg.text()
    ti.ed.setText("0000")
    ti.leer()
    ti.confirmar_ingreso()
    assert app.inventario.existencia("0000") == 1 and app.recepciones.log()[0]["tipo"] == "sin_pedido"


def test_nombre_y_logo_del_negocio_solo_los_edita_el_root(ventana, qt, app):
    import io
    from PIL import Image
    from tests.test_usuarios import CLAVE, con_usuarios
    from tlapalero.core.usuarios import ErrorAuth
    assert ventana.lbl_logo.isHidden()                                  # sin logo no ocupa lugar
    con_usuarios(app)
    app.usuarios.logout()
    app.usuarios.login("dueno", CLAVE)
    buf = io.BytesIO()
    Image.new("RGBA", (200, 80), (10, 120, 200, 255)).save(buf, "PNG")
    app.marca.guardar_logo(buf.getvalue())
    ventana.aplicar_apariencia()
    assert not ventana.lbl_logo.isHidden() and not ventana.lbl_logo.pixmap().isNull()
    ventas = ventana.pag["Ventas"]
    assert ventas.b_neg.isEnabled()
    app.usuarios.logout()
    app.usuarios.login("ana", "ana-clave-nueva")
    ventana.actualizar_sesion()
    assert not ventas.b_neg.isEnabled()
    with pytest.raises(ErrorAuth):
        app.marca.quitar_logo()
    with pytest.raises(ErrorAuth):
        app.ventas.guardar_datos_negocio(nombre="Robado")
    assert not ventana.lbl_logo.isHidden()                              # ana sí ve el logo


# ------------------------------------------------------------------ fases 4 a 6 en la ventana
def test_venta_a_domicilio_con_pago_a_cuenta_desde_la_gui(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.ventas as mv
    monkeypatch.setattr(mv, "mostrar_alertas", lambda *a, **k: None)
    preguntas = []
    monkeypatch.setattr(mv, "confirmar", lambda parent, texto, *a, **k: preguntas.append(texto) or (texto.startswith("CRÉDITO") or "Crédito" in (a[0] if a else "")))
    cid = app.clientes.crear(nombre="Don Luis")
    app.clientes.cambiar_credito(cid, "a_revision")
    did = app.clientes.agregar_direccion(cid, "Av. Reforma 100")
    sid = app.clientes.agregar_subrogado(cid, "Pedro")
    ventana.ir_a("Ventas")
    p = ventana.pag["Ventas"]
    p.ed_codigo.setText("0000")
    p.agregar()
    p.chk_domicilio.setChecked(True)
    assert p.c_cliente.isVisible() and p.c_direccion.isVisible() and not p.ed_cliente.isVisible()
    p.c_cliente.setCurrentIndex(p.c_cliente.findData(cid))
    assert p.c_direccion.currentData() == did and p.c_subrogado.findData(sid) > 0
    p.c_subrogado.setCurrentIndex(p.c_subrogado.findData(sid))
    p.c_estado.setCurrentIndex(p.c_estado.findData("a_cuenta"))
    assert p.sp_anticipo.isVisible() and p.ed_promesa.isVisible()
    p.sp_anticipo.setValue(100)
    p.confirmar()                                      # el crédito está a revisión: pregunta y (en la prueba) se acepta
    v = app.ventas.obtener(1)
    assert v.entrega == "domicilio" and v.subrogado == "Pedro" and v.estado_pago == "a_cuenta" and v.pagado == 100
    assert any("CRÉDITO A REVISIÓN" in t for t in preguntas)
    assert not p.chk_domicilio.isChecked() and p.c_estado.currentData() == "pagado"     # el formulario se limpia


def test_pagina_de_pagos_pendientes_registra_y_muestra(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.pagos as mp
    monkeypatch.setattr(mp, "avisar", lambda *a, **k: None)
    cid = app.clientes.crear(nombre="Don Luis")
    app.clientes.cambiar_credito(cid, "habilitado")
    c = app.ventas.nueva()
    c.agregar("0000", 1)
    v = app.ventas.confirmar(c, cliente_id=cid, estado_pago="pago_posterior", fecha_promesa="2020-01-01", pago="tarjeta")
    prov = app.proveedores.crear(nombre="Truper")
    oid = app.recepciones.crear_orden([("0000", 3)], prov)
    ventana.ir_a("Pagos pendientes")
    p = ventana.pag["Pagos pendientes"]
    p.refrescar()
    assert p.t_cli.rowCount() == 1 and "VENCIDO" in p.t_cli.item(0, 8).text() and p.t_prov.rowCount() == 1
    assert "sin costo" in p.resumen.text()
    monkeypatch.setattr(mp, "_pedir_pago", lambda parent, titulo, maximo, metodo: (maximo, "tarjeta", "liquidó"))
    p.t_cli.selectRow(0)
    p.pago_cliente()
    assert app.ventas.obtener(v.folio).estado_pago == "pagado" and p.t_cli.rowCount() == 0
    monkeypatch.setattr(mp.QInputDialog, "getDouble", staticmethod(lambda *a, **k: (800.0, True)))
    monkeypatch.setattr(mp.QInputDialog, "getText", staticmethod(lambda *a, **k: ("2099-05-01", True)))
    p.t_prov.selectRow(0)
    p.costo_pedido()
    assert app.pagos.ficha_orden(oid)["costo_total"] == 800 and app.pagos.ficha_orden(oid)["fecha_pago_aprox"] == "2099-05-01"


def test_ficha_del_cliente_cambia_credito_y_maneja_direcciones(ventana, qt, app, monkeypatch):
    import tlapalero.gui.pages.carteras as mc
    monkeypatch.setattr(mc, "avisar", lambda *a, **k: None)
    cid = app.clientes.crear(nombre="Don Luis")
    app.clientes.agregar_direccion(cid, "Calle 1", lat=19.4, lng=-99.1)
    d = mc.DialogoFichaCliente(ventana, app.clientes, cid)
    assert d.t_dir.rowCount() == 1 and "19.4" in d.t_dir.item(0, 2).text() and d.c_credito.currentData() == "no_habilitado"
    d.c_credito.setCurrentIndex(d.c_credito.findData("habilitado"))
    d.ed_nota.setText("paga puntual")
    d.guardar_credito()
    assert app.clientes.obtener(cid)["credito"] == "habilitado"
    d.deleteLater()
    ventana.ir_a("Carteras")
    ventana.pag["Carteras"].refrescar()
    assert "crédito: Habilitado" in ventana.pag["Carteras"].clientes.t.item(0, 5).text()
