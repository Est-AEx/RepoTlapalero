"""Fases 4 a 6: crédito y direcciones de clientes, subrogados, envío a domicilio, pagos diferidos y pendientes, reexportar facturas."""
import pytest

from tlapalero.core.carteras import ErrorCartera
from tlapalero.core.pagos import ErrorPago
from tlapalero.core.ventas import ErrorCreditoRevision, ErrorVenta

A = "0000"


def vender(app, n=1, **kw):
    c = app.ventas.nueva()
    c.agregar(A, n)
    kw.setdefault("pago", "tarjeta")
    return app.ventas.confirmar(c, **kw)


@pytest.fixture
def cliente(app):
    return app.clientes.crear(nombre="Don Luis", telefono="555")


# --------------------------------------------------------------------------- Fase 4
def test_credito_empieza_no_habilitado_y_solo_cambia_con_cambiar_credito(app, cliente):
    assert app.clientes.obtener(cliente)["credito"] == "no_habilitado"
    app.clientes.actualizar(cliente, nombre="Don Luis G", credito="habilitado")         # «credito» no se edita por aquí
    assert app.clientes.obtener(cliente)["credito"] == "no_habilitado"
    r = app.clientes.cambiar_credito(cliente, "habilitado", "paga puntual")
    assert r["credito"] == "habilitado" and r["credito_nota"] == "paga puntual"
    with pytest.raises(ErrorCartera):
        app.clientes.cambiar_credito(cliente, "inventado")


def test_hasta_tres_direcciones_con_mapa(app, cliente):
    for i in range(3):
        app.clientes.agregar_direccion(cliente, f"Calle {i} #10", etiqueta=f"Obra {i}", lat=19.43 + i / 100, lng=-99.13)
    with pytest.raises(ErrorCartera, match="hasta 3"):
        app.clientes.agregar_direccion(cliente, "Otra")
    dirs = app.clientes.direcciones(cliente)
    assert len(dirs) == 3 and "google.com/maps" in dirs[0]["mapa"] and "19.43" in dirs[0]["mapa"]
    app.clientes.quitar_direccion(dirs[0]["id"])                                       # libera un lugar
    nueva = app.clientes.agregar_direccion(cliente, "Sin coordenadas 5")
    assert "query=Sin%20coordenadas" in app.clientes.direccion(nueva)["mapa"]
    with pytest.raises(ErrorCartera):
        app.clientes.agregar_direccion(cliente, "x", lat=200, lng=0)                   # coordenada imposible
    with pytest.raises(ErrorCartera):
        app.clientes.actualizar_direccion(dirs[1]["id"], lat=19.4, lng=None)           # lat sin lng


def test_subrogados_por_cliente(app, cliente):
    s = app.clientes.agregar_subrogado(cliente, "Pedro (maestro de obra)")
    with pytest.raises(ErrorCartera, match="ya es subrogado"):
        app.clientes.agregar_subrogado(cliente, "pedro (maestro de obra)")
    assert [x["nombre"] for x in app.clientes.subrogados(cliente)] == ["Pedro (maestro de obra)"]
    app.clientes.quitar_subrogado(s)
    assert app.clientes.subrogados(cliente) == []
    assert app.clientes.ficha(cliente)["direcciones"] == []


def test_subrogado_y_domicilio_salen_en_ticket_y_nota(app, cliente, tmp_path):
    d = app.clientes.agregar_direccion(cliente, "Av. Reforma 100, Col. Centro", referencia="portón verde")
    s = app.clientes.agregar_subrogado(cliente, "Pedro")
    v = vender(app, cliente_id=cliente, entrega="domicilio", direccion_id=d, subrogado_id=s)
    assert v.subrogado == "Pedro" and v.direccion_entrega["direccion"].startswith("Av. Reforma")
    txt = open(app.ventas.ticket(v.folio, 80, "txt", tmp_path / "t.txt"), encoding="utf-8").read()
    assert "Subrogado: Pedro" in txt and "ENVIO A DOMICILIO: Av. Reforma 100" in txt and "portón verde" in txt
    app.clientes.quitar_direccion(d)                                                     # la venta conserva su copia
    assert app.ventas.obtener(v.folio).direccion_entrega["direccion"].startswith("Av. Reforma")
    assert open(app.ventas.nota_pdf(v.folio, tmp_path / "n.pdf"), "rb").read(4) == b"%PDF"


# --------------------------------------------------------------------------- Fase 5
def test_domicilio_exige_cliente_y_su_direccion(app, cliente):
    with pytest.raises(ErrorVenta, match="elige un cliente"):
        vender(app, entrega="domicilio")
    with pytest.raises(ErrorVenta, match="dirección de entrega"):
        vender(app, cliente_id=cliente, entrega="domicilio")
    otro = app.clientes.crear(nombre="Otro")
    d_otro = app.clientes.agregar_direccion(otro, "Calle ajena 1")
    with pytest.raises(ErrorVenta, match="no es una dirección activa"):
        vender(app, cliente_id=cliente, entrega="domicilio", direccion_id=d_otro)
    assert app.ventas.listar() == []                                                     # nada quedó a medias


def test_credito_no_habilitado_no_permite_deber_pero_si_contra_entrega(app, cliente):
    d = app.clientes.agregar_direccion(cliente, "Calle 1")
    with pytest.raises(ErrorVenta, match="no tiene el crédito habilitado"):
        vender(app, cliente_id=cliente, estado_pago="a_cuenta", anticipo=10, fecha_promesa="2099-01-01")
    v = vender(app, cliente_id=cliente, entrega="domicilio", direccion_id=d, estado_pago="contra_entrega")
    assert v.estado_pago == "contra_entrega" and v.saldo == v.total and v.pendiente_de_pago
    with pytest.raises(ErrorVenta, match="solo aplica a envíos"):
        vender(app, cliente_id=cliente, estado_pago="contra_entrega")


def test_a_cuenta_con_anticipo_abonos_y_liquidacion(app, cliente):
    app.clientes.cambiar_credito(cliente, "habilitado")
    with pytest.raises(ErrorVenta, match="anticipo mayor a 0"):
        vender(app, cliente_id=cliente, estado_pago="a_cuenta", fecha_promesa="2099-01-01")
    with pytest.raises(ErrorVenta, match="fecha aproximada"):
        vender(app, cliente_id=cliente, estado_pago="a_cuenta", anticipo=5)
    with pytest.raises(ErrorVenta, match="fecha no válida|Fecha no válida"):
        vender(app, cliente_id=cliente, estado_pago="a_cuenta", anticipo=5, fecha_promesa="mañana")
    v = vender(app, 3, cliente_id=cliente, estado_pago="a_cuenta", anticipo=5, fecha_promesa="2099-01-01")
    assert v.pagado == 5 and v.saldo == round(v.total - 5, 2) and v.fecha_promesa == "2099-01-01"

    v = app.ventas.registrar_pago(v.folio, 10, "efectivo")
    assert v.saldo == round(v.total - 15, 2) and v.estado_pago == "a_cuenta"
    with pytest.raises(ErrorVenta, match="mayor que el saldo"):
        app.ventas.registrar_pago(v.folio, v.saldo + 1)
    v = app.ventas.registrar_pago(v.folio, v.saldo)
    assert v.estado_pago == "pagado" and v.saldo == 0 and not v.pendiente_de_pago
    with pytest.raises(ErrorVenta, match="no tiene saldo"):
        app.ventas.registrar_pago(v.folio, 1)


def test_credito_a_revision_pide_confirmacion(app, cliente):
    app.clientes.cambiar_credito(cliente, "a_revision")
    with pytest.raises(ErrorCreditoRevision, match="CRÉDITO A REVISIÓN"):
        vender(app, cliente_id=cliente, estado_pago="pago_posterior", fecha_promesa="2099-01-01")
    assert app.ventas.listar() == []
    v = vender(app, cliente_id=cliente, estado_pago="pago_posterior", fecha_promesa="2099-01-01", confirmar_credito=True)
    assert any("Crédito a revisión" in a for a in v.advertencias) and v.saldo == v.total


def test_venta_pagada_no_cambia_nada_respecto_a_antes(app):
    v = vender(app)
    assert v.estado_pago == "pagado" and v.saldo == 0 and v.pagos == [] and v.entrega == "mostrador"
    assert app.pagos.deudas_clientes()["registros"] == []


def test_inventario_y_alertas_funcionan_con_pagos_diferidos(app, cliente):
    app.clientes.cambiar_credito(cliente, "habilitado")
    app.inventario.registrar(A, 3, 2)
    v = vender(app, 2, cliente_id=cliente, estado_pago="pago_posterior", fecha_promesa="2099-01-01")
    assert app.inventario.existencia(A) == 1 and any(a.codigo == A for a in v.alertas)     # bajó el inventario y avisó el mínimo
    app.ventas.cancelar(v.folio, "prueba")
    assert app.inventario.existencia(A) == 3
    assert app.pagos.deudas_clientes()["registros"] == []                                  # una venta cancelada ya no se cobra


# --------------------------------------------------------------------------- Fase 6
def test_pendientes_de_clientes_con_fechas_y_vencidos(app, cliente):
    app.clientes.cambiar_credito(cliente, "habilitado")
    vencida = vender(app, cliente_id=cliente, estado_pago="pago_posterior", fecha_promesa="2020-01-01")
    futura = vender(app, cliente_id=cliente, estado_pago="a_cuenta", anticipo=5, fecha_promesa="2099-01-01")
    r = app.pagos.deudas_clientes()
    assert [x["folio"] for x in r["registros"]] == [vencida.folio, futura.folio]        # primero la que vence antes
    assert r["registros"][0]["vencido"] and not r["registros"][1]["vencido"]
    assert r["vencido"] == vencida.total and r["registros"][1]["pagos"][0]["monto"] == 5
    assert app.pagos.deudas_clientes(cliente_id=999)["registros"] == []
    app.ventas.actualizar_pendiente(vencida.folio, fecha_promesa="2099-06-01")          # corregir la fecha
    assert app.pagos.deudas_clientes()["vencido"] == 0


def test_anular_un_pago_reabre_el_saldo(app, cliente):
    app.clientes.cambiar_credito(cliente, "habilitado")
    v = vender(app, cliente_id=cliente, estado_pago="a_cuenta", anticipo=5, fecha_promesa="2099-01-01")
    v = app.ventas.registrar_pago(v.folio, v.saldo)
    assert v.estado_pago == "pagado"
    v = app.ventas.anular_pago(v.pagos[-1]["id"], "se equivocó")
    assert v.estado_pago == "a_cuenta" and v.saldo > 0 and len(v.pagos) == 1
    assert app.negocio.uno("SELECT COUNT(*) n FROM pagos")["n"] == 2                    # el pago anulado NO se borra


def test_pedidos_a_proveedores_con_pagos_parciales(app):
    prov = app.proveedores.crear(nombre="Truper")
    app.inventario.registrar(A, 0, 1)
    oid = app.recepciones.crear_orden([(A, 10)], prov)
    f = app.pagos.ficha_orden(oid)
    assert f["estado_pago"] == "sin_costo" and f["faltan"] == 10 and f["saldo"] is None
    with pytest.raises(ErrorPago, match="costo"):
        app.pagos.pagar_orden(oid, 100)
    app.pagos.fijar_costo(oid, 1000, "2099-02-01")
    f = app.pagos.pagar_orden(oid, 300, "transferencia", "anticipo")
    assert f["estado_pago"] == "parcial" and f["saldo"] == 700 and f["fecha_pago_aprox"] == "2099-02-01"
    app.recepciones.registrar_llegada([(A, 4)], orden_id=oid)
    f = app.pagos.ficha_orden(oid)
    assert f["recibido"] == 4 and f["faltan"] == 6 and len(f["fechas_recepcion"]) == 1 and f["fecha_pedido"]
    assert app.pagos.deudas_proveedores()["total"] == 700
    with pytest.raises(ErrorPago, match="mayor"):
        app.pagos.pagar_orden(oid, 701)
    f = app.pagos.pagar_orden(oid, 700)
    assert f["estado_pago"] == "pagado" and app.pagos.deudas_proveedores()["registros"] == []
    assert len(app.pagos.deudas_proveedores(solo_pendientes=False)["registros"]) == 1
    assert app.pagos.resumen()["proveedores_total"] == 0


def test_reexportar_facturas_sin_limite_con_marca_de_ya_exportada(app, tmp_path):
    cid = app.clientes.crear(nombre="Ana", rfc="LOPA800101AB3", razon_social="ANA LOPEZ", regimen_fiscal="612",
                             uso_cfdi="G03", cp_fiscal="06600", email="a@b.mx")
    app.clientes.cambiar_credito(cid, "habilitado")
    v = vender(app, cliente_id=cid, factura=True, estado_pago="a_cuenta", anticipo=5, fecha_promesa="2099-01-01")
    r1 = app.facturacion.exportar_facturas(tmp_path / "f1", "csv", marcar=True)
    assert r1.ventas == 1 and r1.reexportadas == 0 and r1.pendientes_pago[0]["folio"] == v.folio
    assert app.facturacion.exportar_facturas(tmp_path / "f2", "csv").vacio                 # ya no sale como «pendiente»
    for i in range(3):                                                                     # pero se puede reexportar cuantas veces haga falta
        r = app.facturacion.exportar_facturas(tmp_path / f"r{i}", "csv", solo_pendientes=False, marcar=True)
        assert r.ventas == 1 and r.reexportadas == 1
    texto = open(r.archivos[0], encoding="utf-8").read()
    assert "ya_exportada" in texto and "SI" in texto and "saldo_pendiente" in texto
    assert app.ventas.obtener(v.folio).exportaciones == 4
    # corregir el pago pendiente desde la exportación y volver a exportar
    app.ventas.registrar_pago(v.folio, app.ventas.obtener(v.folio).saldo)
    assert app.facturacion.exportar_facturas(tmp_path / "r9", "csv", solo_pendientes=False).pendientes_pago == []
