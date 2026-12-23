"""Inventario con alertas, lista de pedidos, ventas y facturas."""
import pytest

pymupdf = pytest.importorskip("pymupdf")

from tlapalero.app import Aplicacion
from tlapalero.core.inventario import ErrorInventario
from tlapalero.core.ventas import ErrorVenta

A, B = "0000", "7000"          # ambos con precio en los datos de prueba


def test_alta_y_estados(app):
    inv = app.inventario
    assert inv.registrar(A, 20, minimo=5) is None
    assert inv.estado(A) == "ok" and inv.existencia(A) == 20
    assert inv.pedidos() == []
    a = inv.ajustar(A, -15, "merma")                 # 5 <= mínimo 5
    assert a.nivel == "bajo" and a.existencia == 5
    assert [p["codigo"] for p in inv.pedidos()] == [A]
    assert inv.pedidos()[0]["motivo"] == "por_agotarse"
    a = inv.ajustar(A, -5)
    assert a.nivel == "agotado"
    assert inv.pedidos()[0]["motivo"] == "agotado"
    assert len(inv.pedidos()) == 1                    # no se duplica


def test_minimo_global_y_propio(app):
    inv = app.inventario
    inv.minimo_global = 10
    inv.registrar(A, 8)                               # usa el global
    assert inv.estado(A) == "bajo" and inv.minimo_de(A) == 10
    inv.fijar_minimo(A, 3)                            # propio
    assert inv.estado(A) == "ok" and inv.pedidos() == []     # sale solo de la lista
    inv.fijar_minimo(A, None)
    assert inv.estado(A) == "bajo" and len(inv.pedidos()) == 1


def test_no_permite_negativos_ni_codigos_invalidos(app):
    inv = app.inventario
    inv.registrar(A, 2)
    with pytest.raises(ErrorInventario):
        inv.ajustar(A, -3)
    assert inv.existencia(A) == 2
    with pytest.raises(ErrorInventario):
        inv.registrar("ZZZZ", 1)
    with pytest.raises(ErrorInventario):
        inv.registrar(A, -1)
    with pytest.raises(ErrorInventario):
        inv.registrar(A, 1.5)
    with pytest.raises(ErrorInventario):
        inv.ajustar(B, 1)                             # no está dado de alta


def test_pedido_marcado_se_conserva_y_recibir_lo_cierra(app):
    inv = app.inventario
    inv.registrar(A, 1, minimo=5)
    inv.marcar_pedido(A)
    inv.ajustar(A, 20, "compra directa")              # ya está sobre el mínimo, pero el pedido sigue
    assert inv.pedidos()[0]["estado"] == "pedido"
    assert inv.recibir(A, 10) is None
    assert inv.existencia(A) == 31 and inv.pedidos() == []


def test_recibir_con_cantidad_del_pedido(app):
    inv = app.inventario
    inv.registrar(A, 0, minimo=4)
    assert inv.pedidos()[0]["cantidad"] == 8          # llegar al doble del mínimo
    inv.cambiar_cantidad_pedido(A, 12)
    inv.recibir(A)
    assert inv.existencia(A) == 12 and inv.pedidos() == []


def test_venta_descuenta_y_alerta(app):
    inv, ven = app.inventario, app.ventas
    inv.registrar(A, 6, minimo=5)
    c = ven.nueva()
    c.agregar(A, 2)
    v = ven.confirmar(c, cliente="Juan", pago="tarjeta")
    assert v.folio == 1 and v.total == 2160.0 and v.activa
    assert inv.existencia(A) == 4
    assert [a.codigo for a in v.alertas] == [A] and v.alertas[0].nivel == "bajo"
    assert inv.pedidos()[0]["codigo"] == A


def test_venta_sin_existencia_falla_sin_dejar_nada_a_medias(app):
    inv, ven = app.inventario, app.ventas
    inv.registrar(A, 1)
    inv.registrar(B, 10)
    c = ven.nueva()
    c.agregar(B, 3)
    c.agregar(A, 2)
    with pytest.raises(ErrorVenta, match="No alcanza"):
        ven.confirmar(c)
    assert inv.existencia(A) == 1 and inv.existencia(B) == 10
    assert ven.listar() == []
    v = ven.confirmar(c, permitir_sin_existencia=True)
    assert inv.existencia(A) == -1 and v.alertas[0].nivel == "agotado"


def test_mismo_codigo_en_dos_renglones_suma(app):
    inv, ven = app.inventario, app.ventas
    inv.registrar(A, 3)
    c = ven.nueva()
    c.agregar(A, 2)
    c.agregar(A, 2)
    with pytest.raises(ErrorVenta):
        ven.confirmar(c)
    inv.ajustar(A, 1)
    ven.confirmar(c)
    assert inv.existencia(A) == 0


def test_producto_sin_control_se_vende_normal(app):
    c = app.ventas.nueva()
    c.agregar(B, 2)
    v = app.ventas.confirmar(c)
    assert v.alertas == [] and app.inventario.existencia(B) is None


def test_no_vende_sin_precio_ni_pago_raro(app):
    c = app.ventas.nueva()
    c.agregar("1000", 1)
    app.precios.set("1000", 0)
    c.items[0]["precio_unitario"] = 0.0
    with pytest.raises(ErrorVenta, match="sin precio"):
        app.ventas.confirmar(c)
    c2 = app.ventas.nueva()
    c2.agregar(A, 1)
    with pytest.raises(ErrorVenta, match="pago"):
        app.ventas.confirmar(c2, pago="cheque")
    with pytest.raises(ErrorVenta, match="vacía"):
        app.ventas.confirmar(app.ventas.nueva())


def test_precio_congelado_y_cancelacion_regresa_existencias(app):
    inv, ven = app.inventario, app.ventas
    inv.registrar(A, 10, minimo=2)
    c = ven.nueva()
    c.agregar(A, 4)
    v = ven.confirmar(c)
    app.precios.set(A, 5000)
    assert ven.obtener(v.folio).items[0]["precio"] == 1080.0
    assert inv.existencia(A) == 6
    ven.cancelar(v.folio, "error de captura")
    assert inv.existencia(A) == 10 and not ven.obtener(v.folio).activa
    with pytest.raises(ErrorVenta):
        ven.cancelar(v.folio)
    assert ven.resumen()["ventas"] == 0 and ven.resumen()["canceladas"] == 1


def test_resumen(app):
    ven = app.ventas
    for cod, n, pago in ((A, 2, "efectivo"), (B, 1, "tarjeta"), (A, 1, "efectivo")):
        c = ven.nueva()
        c.agregar(cod, n)
        ven.confirmar(c, pago=pago)
    r = ven.resumen()
    assert r["ventas"] == 3 and r["total"] == pytest.approx(3 * 1080.0 + app.precios.get(B))
    assert r["mas_vendidos"][0]["codigo"] == A and r["mas_vendidos"][0]["piezas"] == 3
    assert set(r["por_pago"]) == {"efectivo", "tarjeta"}


def test_todo_persiste_al_reabrir(datos):
    a = Aplicacion.abrir(datos)
    a.precios.set(A, 1080)
    a.inventario.registrar(A, 3, minimo=5)
    c = a.ventas.nueva()
    c.agregar(A, 1)
    a.ventas.confirmar(c, cliente="Ana")
    a.cerrar()
    b = Aplicacion.abrir(datos)
    assert b.inventario.existencia(A) == 2 and b.inventario.pedidos()[0]["codigo"] == A
    assert b.ventas.obtener(1).cliente == "Ana"
    c = b.ventas.nueva()
    c.agregar(A, 1)
    assert b.ventas.confirmar(c).folio == 2           # el folio sigue consecutivo
    b.cerrar()


def test_factura_pdf(app, tmp_path):
    app.ventas.guardar_datos_negocio(nombre="TLAPALERIA OCAMPO", telefono="555 1234", iva_tasa=0.16)
    c = app.ventas.nueva()
    c.agregar(A, 2)
    c.agregar(B, 1)
    v = app.ventas.confirmar(c, cliente="Juan Pérez")
    ruta = app.ventas.factura_pdf(v.folio, tmp_path / "f.pdf")
    texto = "".join(p.get_text() for p in pymupdf.open(ruta))
    assert "No. 000001" in texto and "Juan Pérez" in texto and "TLAPALERIA OCAMPO" in texto
    assert f"${v.total:,.2f}" in texto and "IVA 16% (incluido)" in texto
    assert "no es un CFDI" in texto


def test_factura_con_muchos_renglones_pagina(app, tmp_path):
    c = app.ventas.nueva()
    codigos = [x for x in app.catalogo.todos_los_codigos(["3"]) if app.catalogo.obtener_precio(x) > 0][:37]
    for cod in codigos:
        c.agregar(cod, 1)
    v = app.ventas.confirmar(c)
    doc = pymupdf.open(app.ventas.factura_pdf(v.folio, tmp_path / "g.pdf"))
    assert len(doc) >= 2 and f"${v.total:,.2f}" in doc[-1].get_text()


def test_pedidos_csv(app, tmp_path):
    app.inventario.registrar(A, 0, minimo=3)
    ruta = tmp_path / "pedidos.csv"
    assert app.inventario.exportar_pedidos_csv(ruta) == 1
    assert A in ruta.read_text(encoding="utf-8-sig")


def test_fallo_a_mitad_de_la_venta_revierte_todo(app, monkeypatch):
    inv, ven = app.inventario, app.ventas
    inv.registrar(A, 10)
    inv.registrar(B, 10)
    c = ven.nueva()
    c.agregar(A, 1)
    c.agregar(B, 1)
    original = inv._aplicar
    llamadas = []

    def falla_en_la_segunda(*a, **k):
        llamadas.append(a[0])
        if len(llamadas) == 2:
            raise RuntimeError("disco lleno")
        return original(*a, **k)

    monkeypatch.setattr(inv, "_aplicar", falla_en_la_segunda)
    with pytest.raises(RuntimeError):
        ven.confirmar(c)
    monkeypatch.undo()
    assert inv.existencia(A) == 10 and inv.existencia(B) == 10     # el primer descuento se revirtió
    assert ven.listar() == []
    assert ven.confirmar(c).folio == 1                              # y el folio no se "quemó" con datos huérfanos
