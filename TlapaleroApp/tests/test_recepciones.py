"""Pedidos realizados e ingreso de mercancía con cotejo."""
import pytest

from tlapalero.core.recepciones import ErrorRecepcion


def _alta(app, *codigos, existencia=0):
    for c in codigos:
        app.inventario.registrar(c, existencia, 2)


def test_llegada_completa_cierra_el_pedido(app):
    _alta(app, "0000", "0001")
    oid = app.recepciones.crear_orden([("0000", 5), ("0001", 3)])
    r = app.recepciones.registrar_llegada([("0000", 5), ("0001", 3)], oid)
    assert r["completa"] is True and r["faltantes"] == [] and r["de_mas"] == []
    o = app.recepciones.orden(oid)
    assert o["estado"] == "completa" and o["etiqueta"] == "Completo"
    assert app.inventario.existencia("0000") == 5 and app.inventario.existencia("0001") == 3


def test_llegada_de_mas_se_suma_y_queda_en_el_log(app):
    _alta(app, "0000")
    oid = app.recepciones.crear_orden([("0000", 5)])
    r = app.recepciones.registrar_llegada([("0000", 7)], oid)
    assert app.inventario.existencia("0000") == 7                      # se agregan las 7
    assert r["completa"] is True and r["de_mas"][0]["de_mas"] == 2
    log = app.recepciones.log(oid)
    assert any(x["tipo"] == "excedente" and x["cantidad"] == 2 and "de más" in x["detalle"] for x in log)


def test_faltante_mantiene_el_pedido_con_etiqueta_y_recordatorio(app):
    _alta(app, "0000", "0001")
    pid = app.proveedores.crear(nombre="Truper Mayoreo", telefono="5551234567")
    oid = app.recepciones.crear_orden([("0000", 5), ("0001", 3)], proveedor_id=pid)
    r = app.recepciones.registrar_llegada([("0000", 5)], oid)         # no llegó 0001
    assert r["completa"] is False and r["faltantes"][0]["codigo"] == "0001" and r["faltantes"][0]["faltan"] == 3
    o = app.recepciones.orden(oid)
    assert o["estado"] == "abierta" and o["etiqueta"] == "FALTÓ MATERIAL" and o["faltan_total"] == 3
    rec = app.recepciones.recordatorios()
    assert len(rec) == 1 and rec[0]["proveedor"] == "Truper Mayoreo" and rec[0]["telefono"] == "5551234567"
    assert "3 × " in rec[0]["texto"] and "0001" in rec[0]["texto"]
    assert any(x["tipo"] == "faltante" for x in app.recepciones.log(oid))
    # se vuelve a abrir el pedido y llega lo que faltaba → se completa y desaparece el recordatorio
    r2 = app.recepciones.registrar_llegada([("0001", 3)], oid)
    assert r2["completa"] is True and app.recepciones.recordatorios() == []
    assert app.recepciones.orden(oid)["etiqueta"] == "Completo"


def test_llegada_parcial_acumula_hasta_completar(app):
    _alta(app, "0000")
    oid = app.recepciones.crear_orden([("0000", 10)])
    app.recepciones.registrar_llegada([("0000", 4)], oid)
    assert app.recepciones.orden(oid)["faltan_total"] == 6
    app.recepciones.registrar_llegada([("0000", 6)], oid)
    assert app.recepciones.orden(oid)["estado"] == "completa"
    assert app.inventario.existencia("0000") == 10


def test_lo_que_no_estaba_en_el_pedido_se_agrega_y_se_anota(app):
    _alta(app, "0000", "0001")
    oid = app.recepciones.crear_orden([("0000", 2)])
    r = app.recepciones.registrar_llegada([("0000", 2), ("0001", 4)], oid)
    assert r["completa"] is True and app.inventario.existencia("0001") == 4
    extra = [x for x in app.recepciones.log(oid) if x["tipo"] == "no_pedido"]
    assert len(extra) == 1 and extra[0]["codigo"] == "0001" and "NO estaban pedidos" in extra[0]["detalle"]
    assert any(x["no_pedido"] for x in app.recepciones.orden(oid)["renglones"])


def test_ingreso_sin_pedido_y_alta_automatica(app):
    r = app.recepciones.registrar_llegada([("0000", 3), ("0000", 2)])          # se juntan los renglones repetidos
    assert r["orden_id"] is None and r["completa"] is None and r["lineas"][0]["cantidad"] == 5
    assert app.inventario.existencia("0000") == 5                               # no estaba controlado: se da de alta
    assert app.recepciones.log()[0]["tipo"] == "sin_pedido"


def test_acepta_codigos_de_barras_de_fabricante_vinculados(app):
    app.codigos_externos.agregar("7501206600016", "Tubo de prueba", codigo_interno="0000")
    r = app.recepciones.registrar_llegada([("7501206600016", 2)])
    assert r["lineas"][0]["codigo"] == "0000" and app.inventario.existencia("0000") == 2


def test_todo_o_nada_si_un_renglon_es_invalido(app):
    _alta(app, "0000")
    with pytest.raises(ErrorRecepcion):
        app.recepciones.registrar_llegada([("0000", 3), ("999999999999", 1)])
    assert app.inventario.existencia("0000") == 0 and app.recepciones.log() == []


def test_pedido_desde_la_lista_de_pedidos_y_cierre_de_la_lista(app):
    app.inventario.registrar("0000", 0, 3)                                   # agotado → entra a la lista
    assert [p["codigo"] for p in app.inventario.pedidos()] == ["0000"]
    oid = app.recepciones.orden_desde_lista()
    assert app.inventario.pedidos()[0]["estado"] == "pedido"
    cantidad = app.recepciones.orden(oid)["renglones"][0]["pedida"]
    app.recepciones.registrar_llegada([("0000", cantidad)], oid)
    assert app.inventario.pedidos() == []                                   # ya salió del umbral


def test_cerrar_y_cancelar(app):
    _alta(app, "0000")
    o1 = app.recepciones.crear_orden([("0000", 5)])
    app.recepciones.cancelar_orden(o1, "ya no")
    assert app.recepciones.orden(o1)["etiqueta"] == "Cancelado"
    with pytest.raises(ErrorRecepcion):
        app.recepciones.registrar_llegada([("0000", 1)], o1)
    o2 = app.recepciones.crear_orden([("0000", 5)])
    app.recepciones.registrar_llegada([("0000", 1)], o2)
    with pytest.raises(ErrorRecepcion):
        app.recepciones.cancelar_orden(o2)
    app.recepciones.cerrar_orden(o2, "el proveedor ya no surte")
    assert app.recepciones.orden(o2)["etiqueta"] == "Cerrado con faltante" and app.recepciones.recordatorios() == []


def test_la_llegada_queda_en_la_auditoria_con_faltantes(app):
    _alta(app, "0000", "0001")
    oid = app.recepciones.crear_orden([("0000", 5), ("0001", 3)])
    app.recepciones.registrar_llegada([("0000", 7)], oid)
    reg = [a for a in app.auditoria.listar(limite=20) if a["accion"] == "pedidos.ingreso"]
    assert len(reg) == 1 and "FALTÓ" in reg[0]["detalle"] and "DE MÁS" in reg[0]["detalle"]
