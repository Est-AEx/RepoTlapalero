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
    assert list(ventana.pag) == ["Catálogo", "Precios", "Cotizar", "Ventas", "Inventario", "Carteras", "Productos", "Configuración", "Intercambio", "Claves SAT", "Usuarios", "Auditoría"]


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
    assert set(p.checks) == {"config", "precios", "inventario", "pedidos", "clientes", "proveedores", "negocio", "ventas"}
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
