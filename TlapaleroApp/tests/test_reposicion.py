"""Sugerencias de stock: mínimo y «gran venta» calculados con las ventas reales (con ventas simuladas)."""
from datetime import datetime, timedelta

import pytest

from tlapalero.core.inventario import ErrorInventario
from tlapalero.core.reposicion import MIN_VENTAS

HOY = datetime(2026, 12, 31, 12, 0, 0)
A, B = "0000", "0001"
F = "%Y-%m-%d %H:%M:%S"
_ref = [HOY]                      # «hoy» de los datos simulados (las pruebas de pantalla usan la fecha real)


def alta(app, codigo, existencia=50, hace_dias=140, minimo=None):
    app.inventario.registrar(codigo, existencia, minimo, nota="x")
    app.negocio.ejecutar("UPDATE movimientos SET fecha=? WHERE codigo=?", ((_ref[0] - timedelta(days=hace_dias)).strftime(F), codigo))


def vende(app, codigo, hace_dias, cantidad, precio=10.0):
    fecha = (_ref[0] - timedelta(days=hace_dias)).strftime(F)
    cur = app.negocio.ejecutar("INSERT INTO ventas(fecha, total) VALUES(?,?)", (fecha, cantidad * precio))
    app.negocio.ejecutar("INSERT INTO venta_items(folio, codigo, descripcion, cantidad, precio, subtotal) VALUES(?,?,?,?,?,?)",
                         (cur.lastrowid, codigo, "x", cantidad, precio, cantidad * precio))


def constante(app, codigo, semanas=20, por_semana=2, cada=1):
    """``por_semana`` piezas cada semana (una venta por semana)."""
    for k in range(semanas):
        vende(app, codigo, 3 + 7 * k, por_semana)


def sug(app, codigo=A):
    return app.reposicion.sugerencia(codigo, hoy=HOY)


def test_pocos_datos_no_sugiere_y_conserva_el_minimo(app):
    alta(app, A, minimo=3)
    vende(app, A, 10, 5)
    vende(app, A, 20, 5)
    r = sug(app)
    assert r["estado"] == "sin_datos" and r["minimo_sugerido"] is None and "insuficientes" in r["razon"]
    assert app.reposicion.aceptar(hoy=HOY) == []
    assert app.inventario.minimo_de(A) == 3


def test_producto_sin_ventas_ni_historial(app):
    app.inventario.registrar(A, 5, nota="x")
    assert sug(app)["estado"] == "sin_datos"


def test_venta_constante_da_un_minimo_razonable_y_gran_venta_mayor(app):
    alta(app, A)
    constante(app, A, semanas=20, por_semana=2)
    r = sug(app)
    assert r["estado"] in ("subir", "bajar") and r["demanda_semanal"] == pytest.approx(2.0, abs=0.05)
    assert r["entrega_dias"] == 7 and 2 <= r["minimo_sugerido"] <= 3          # 2/semana x 1 semana de entrega (+ margen ~0)
    assert r["gran_venta"] > r["minimo_sugerido"] and r["confianza"] in ("media", "alta")
    assert "por semana" in r["razon"]


def test_mas_venta_mas_minimo(app):
    alta(app, A)
    alta(app, B)
    constante(app, A, por_semana=2)
    constante(app, B, por_semana=10)
    assert sug(app, B)["minimo_sugerido"] > sug(app, A)["minimo_sugerido"]


def test_el_tiempo_de_entrega_real_sube_el_minimo(app):
    alta(app, A)
    constante(app, A, por_semana=7)
    base = sug(app)["minimo_sugerido"]
    def pedido(n, pidio, llego):
        app.negocio.ejecutar("INSERT INTO ordenes_compra(fecha, proveedor) VALUES(?,?)", ((HOY - timedelta(days=pidio)).strftime(F), "Truper"))
        app.negocio.ejecutar("INSERT INTO recepciones(fecha, orden_id) VALUES(?,?)", ((HOY - timedelta(days=llego)).strftime(F), n))
        app.negocio.ejecutar("INSERT INTO recepcion_items(recepcion_id, codigo, cantidad) VALUES(?,?,10)", (n, A))
    pedido(1, 60, 46)
    assert sug(app)["entrega_dias"] == 7                     # un solo pedido no basta para fiarse
    pedido(2, 40, 26)
    r = sug(app)
    assert r["entrega_dias"] == 14 and r["minimo_sugerido"] > base


def test_las_semanas_agotado_no_cuentan_como_demanda_baja(app):
    alta(app, A)
    constante(app, A, semanas=20, por_semana=4)
    normal = sug(app)["demanda_semanal"]
    # se agotó durante 6 semanas (de la 8 a la 14 hacia atrás): sin ventas ahí
    app.negocio.ejecutar("DELETE FROM venta_items WHERE folio IN (SELECT folio FROM ventas WHERE fecha<? AND fecha>?)",
                         ((HOY - timedelta(days=56)).strftime(F), (HOY - timedelta(days=100)).strftime(F)))
    app.negocio.ejecutar("INSERT INTO movimientos(fecha, codigo, delta, resultante, motivo) VALUES(?,?,?,?,?)",
                         ((HOY - timedelta(days=100)).strftime(F), A, -50, 0, "venta"))
    app.negocio.ejecutar("INSERT INTO movimientos(fecha, codigo, delta, resultante, motivo) VALUES(?,?,?,?,?)",
                         ((HOY - timedelta(days=55)).strftime(F), A, 60, 60, "ingreso"))
    r = sug(app)
    assert "semana(s) con faltante" in r["razon"]
    assert r["demanda_semanal"] == pytest.approx(normal, rel=0.15)           # no se diluye con los ceros del faltante


def test_siempre_agotado_no_inventa_nada(app):
    alta(app, A, existencia=0)
    app.negocio.ejecutar("UPDATE movimientos SET resultante=0")
    for k in range(6):
        vende(app, A, 3 + 20 * k, 1)
    r = sug(app)
    assert r["estado"] == "sin_datos"


def test_tope_por_dinero_limita_la_gran_venta_sin_bajar_del_minimo(app):
    alta(app, A)
    constante(app, A, por_semana=5)
    vende(app, A, 8, 40, precio=10.0)                      # una venta grande ocasional
    libre = sug(app)
    app.reposicion.fijar_ajustes(tope_dinero=300)         # a $10 la pieza: 30 piezas
    r = sug(app)
    assert r["gran_venta"] <= max(30, r["minimo_sugerido"]) and (r["topado"] or libre["gran_venta"] <= 30)
    assert r["gran_venta"] >= r["minimo_sugerido"]
    with pytest.raises(ValueError):
        app.reposicion.fijar_ajustes(tope_dinero=-1)
    with pytest.raises(ValueError):
        app.reposicion.fijar_ajustes(servicio=0.5)


def test_se_recalcula_con_cada_venta_nueva_sin_modelo_guardado(app):
    alta(app, A)
    constante(app, A, por_semana=2)
    antes = sug(app)
    for k in range(6):
        vende(app, A, 1 + k, 12)                           # semana reciente muy fuerte
    despues = sug(app)
    assert despues["demanda_semanal"] > antes["demanda_semanal"] and despues["minimo_sugerido"] > antes["minimo_sugerido"]


def test_aceptar_aplica_minimo_y_gran_venta_audita_y_alimenta_los_pedidos(app):
    alta(app, A, existencia=1)
    constante(app, A, por_semana=3)
    r = sug(app)
    assert app.reposicion.aceptar([A], hoy=HOY) == [A]
    fila = app.inventario.listar(A)[0]
    assert fila["minimo"] == r["minimo_sugerido"] and fila["minimo_propio"] and fila["gran_venta"] == r["gran_venta"]
    assert sug(app)["estado"] == "igual"
    pedido = next(p for p in app.inventario.pedidos() if p["codigo"] == A)
    assert pedido["cantidad"] == r["gran_venta"] - 1                         # pide hasta la «gran venta»
    assert any(e["accion"] == "inventario.plan" for e in app.auditoria.listar(limite=20))
    assert app.reposicion.aceptar(hoy=HOY) == []                              # ya no hay cambios


def test_aceptar_solo_las_de_confianza_alta(app):
    alta(app, A, hace_dias=60)
    for k in range(8):
        vende(app, A, 3 + 7 * k, 2)                        # 8 ventas en 8 semanas: confianza baja
    assert sug(app)["confianza"] == "baja"
    assert app.reposicion.aceptar(solo_confianza="alta", hoy=HOY) == []
    assert app.reposicion.aceptar(solo_confianza="baja", hoy=HOY) == [A]


def test_fijar_plan_valida_y_se_puede_quitar(app):
    app.inventario.registrar(A, 5, 2, nota="x")
    with pytest.raises(ErrorInventario):
        app.inventario.fijar_plan(A, 4, 4)                 # la gran venta debe superar al mínimo
    with pytest.raises(ErrorInventario):
        app.inventario.fijar_plan("9999", 1, 5)            # no está en el inventario
    app.inventario.fijar_plan(A, 2, 9)
    assert app.inventario.listar(A)[0]["gran_venta"] == 9
    app.inventario.fijar_plan(A, None, None)
    f = app.inventario.listar(A)[0]
    assert f["gran_venta"] is None and not f["minimo_propio"]


def test_pedido_ya_editado_a_mano_no_se_pisa(app):
    app.inventario.registrar(A, 1, 3, nota="x")           # bajo mínimo: ya hay pedido pendiente
    app.inventario.cambiar_cantidad_pedido(A, 77)
    app.inventario.fijar_plan(A, 3, 20)
    assert next(p for p in app.inventario.pedidos() if p["codigo"] == A)["cantidad"] == 77


def test_minimo_de_ventas_constante():
    assert MIN_VENTAS == 4


# ------------------------------------------------------------------ API
def _cliente(app, ip="192.168.1.30", modo="local"):
    from fastapi.testclient import TestClient
    from tlapalero.servidor.web import crear_app
    return TestClient(crear_app(app, intervalo_eventos=0.02, modo=modo), client=(ip, 40000))


def _entrar(c):
    return {"Authorization": "Bearer " + c.post("/sesion", json={"usuario": "dueno", "clave": "clave-segura-1"}).json()["token"]}


def test_api_sugerencias_y_aceptar(app):
    alta(app, A)
    constante(app, A, por_semana=3)
    app.usuarios.crear_root("dueno", "clave-segura-1")
    app.usuarios.logout()
    with _cliente(app) as c:
        h = _entrar(c)
        r = c.get("/inventario/sugerencias", headers=h)
        assert r.status_code == 200
        cuerpo = r.json()
        assert cuerpo["ajustes"]["servicio"] == 0.9 and cuerpo["sugerencias"][0]["codigo"] == A
        assert c.get("/inventario/sugerencias", params={"solo_cambios": True}, headers=h).json()["sugerencias"]
        assert c.post("/inventario/sugerencias/aceptar", headers=h, json={"solo_confianza": "nada"}).status_code == 400
        assert c.put("/inventario/sugerencias/ajustes", headers=h, json={"servicio": 0.5}).status_code == 400
        assert c.put("/inventario/sugerencias/ajustes", headers=h, json={"servicio": 0.95}).json()["servicio"] == 0.95
        assert c.post("/inventario/sugerencias/aceptar", headers=h, json={"codigos": [A]}).json()["aceptadas"] == [A]
        inv = c.get("/inventario", headers=h).json()[0]
        assert inv["gran_venta"] and inv["minimo_propio"]
        assert c.get("/inventario/sugerencias", params={"solo_cambios": True}, headers=h).json()["sugerencias"] == []
        assert c.get("/inventario/sugerencias").status_code == 401


def test_api_sugerencias_desde_la_vpn_se_permiten_como_inventario(app):
    app.usuarios.crear_root("dueno", "clave-segura-1")
    app.usuarios.logout()
    with _cliente(app, "100.90.1.2", "red-privada") as c:
        h = _entrar(c)
        assert c.get("/inventario/sugerencias", headers=h).status_code == 200
        assert c.post("/inventario/sugerencias/aceptar", headers=h, json={}).status_code == 200


# ------------------------------------------------------------------ consola y pantalla
def _consola(*respuestas):
    from tlapalero.cli.io import Consola
    it = iter(respuestas)
    salida = []
    return Consola(entrada=lambda p: next(it), salida=salida.append), salida


def test_consola_muestra_acepta_y_explica(app):
    from tlapalero.cli.menus import MenuPrincipal
    _ref[0] = datetime.now()
    try:
        alta(app, A)
        constante(app, A, por_semana=3)
        io, salida = _consola("3", A, "", "1", "", "0")                  # ver por qué → pausa; aceptar media/alta → pausa; volver
        MenuPrincipal(app, io).negocio._sugerencias()
        texto = "\n".join(map(str, salida))
        assert "SUGERENCIAS DE STOCK" in texto and "por semana" in texto
        assert app.inventario.listar(A)[0]["gran_venta"]
    finally:
        _ref[0] = HOY


def test_pantalla_sugerencias_muestra_y_acepta(app):
    import os
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from tlapalero.gui.pages.inventario import PaginaInventario
    qt = QApplication.instance() or QApplication([])
    _ref[0] = datetime.now()
    try:
        alta(app, A)
        constante(app, A, por_semana=3)
        p = PaginaInventario(app)
        p.pestanas.setCurrentWidget(p.tab_sugerencias)
        p.refrescar()
        t = p.tab_sugerencias
        assert t.t.rowCount() == 1 and t.t.item(0, 0).text() == A
        t.t.selectRow(0)
        qt.processEvents()
        assert "por semana" in t.razon.text()
        t.aceptar_una()
        assert app.inventario.listar(A)[0]["gran_venta"]
        assert t.t.rowCount() == 0                                       # ya no queda nada por cambiar
        p.deleteLater()
    finally:
        _ref[0] = HOY
