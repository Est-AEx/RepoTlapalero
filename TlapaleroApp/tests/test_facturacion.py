import json

import pytest

from tlapalero.core.ventas import ErrorVenta

A, B = "0000", "7000"
CLIENTE = dict(nombre="Ana López", rfc="LOPA800101AB3", razon_social="ANA LOPEZ", regimen_fiscal="612",
               uso_cfdi="G03", cp_fiscal="06600", email="ana@correo.com")


def vender(app, codigo=A, n=1, **kw):
    c = app.ventas.nueva()
    c.agregar(codigo, n)
    return app.ventas.confirmar(c, **kw)


def test_venta_sin_factura_es_publico_general(app):
    v = vender(app)
    assert v.tipo == "publico" and v.cliente_fiscal is None
    assert [x.folio for x in app.ventas.listar(tipo="publico")] == [v.folio]
    assert app.ventas.listar(tipo="factura") == []


def test_factura_exige_cliente_con_datos_fiscales(app):
    with pytest.raises(ErrorVenta, match="elige un cliente"):
        vender(app, factura=True)
    flojo = app.clientes.crear(nombre="Sin datos", rfc="PEPJ800101AB3")
    with pytest.raises(ErrorVenta, match="razón social"):
        vender(app, factura=True, cliente_id=flojo)
    assert app.ventas.listar() == []                               # no se guardó nada
    ok = app.clientes.crear(**CLIENTE)
    v = vender(app, factura=True, cliente_id=ok)
    assert v.tipo == "factura" and v.cliente == "Ana López" and v.cliente_fiscal["rfc"] == "LOPA800101AB3"


def test_advierte_si_faltan_datos_recomendados(app):
    id_ = app.clientes.crear(nombre="Ana", rfc="LOPA800101AB3", razon_social="ANA", cp_fiscal="06600")
    v = vender(app, factura=True, cliente_id=id_)
    assert "uso de CFDI" in v.advertencias[0]


def test_datos_fiscales_se_congelan(app):
    id_ = app.clientes.crear(**CLIENTE)
    v = vender(app, factura=True, cliente_id=id_)
    app.clientes.actualizar(id_, razon_social="OTRO NOMBRE SA")
    assert app.ventas.obtener(v.folio).cliente_fiscal["razon_social"] == "ANA LOPEZ"


def test_cliente_desactivado_no_puede_comprar_con_factura(app):
    id_ = app.clientes.crear(**CLIENTE)
    app.clientes.activar(id_, False)
    with pytest.raises(ErrorVenta, match="desactivado"):
        vender(app, factura=True, cliente_id=id_)


@pytest.mark.parametrize("formato", ["csv", "xlsx", "json"])
def test_exportar_facturas_en_cada_formato(app, tmp_path, formato):
    app.ventas.guardar_datos_negocio(iva_tasa=0.16, cp="06600")
    id_ = app.clientes.crear(**CLIENTE)
    v = vender(app, A, 2, factura=True, cliente_id=id_, pago="transferencia")
    vender(app, B)                                                   # público general: no debe salir
    r = app.facturacion.exportar_facturas(tmp_path / "fact", formato)
    assert r.ventas == 1 and r.total == v.total and r.advertencias == []
    assert all((tmp_path / a.split("/")[-1]).exists() for a in r.archivos)
    if formato == "json":
        datos = json.loads(open(r.archivos[0], encoding="utf-8").read())
        fila = datos["Conceptos"][0]
        assert fila["rfc_receptor"] == "LOPA800101AB3" and fila["forma_pago_sat"] == "03"
        assert fila["importe"] - fila["descuento"] + fila["iva"] == pytest.approx(fila["total_concepto"]) and fila["datos_completos"] == "SI"
        assert datos["Resumen"][0]["total"] == v.total
    if formato == "xlsx":
        from openpyxl import load_workbook
        wb = load_workbook(r.archivos[0])
        assert wb.sheetnames == ["Conceptos", "Resumen"] and wb["Conceptos"]["C2"].value == "LOPA800101AB3"


def test_exportar_facturas_marca_y_no_repite(app, tmp_path):
    id_ = app.clientes.crear(**CLIENTE)
    v = vender(app, factura=True, cliente_id=id_)
    assert app.facturacion.exportar_facturas(tmp_path / "a", "csv", marcar=False).ventas == 1
    assert app.facturacion.exportar_facturas(tmp_path / "a", "csv", marcar=True).ventas == 1
    assert app.facturacion.exportar_facturas(tmp_path / "a", "csv").vacio                # ya exportada
    assert app.facturacion.exportar_facturas(tmp_path / "a", "csv", solo_pendientes=False).ventas == 1
    assert app.ventas.obtener(v.folio).exportada
    app.facturacion.desmarcar_factura(v.folio)
    assert app.facturacion.exportar_facturas(tmp_path / "a", "csv").ventas == 1


def test_advierte_iva_cero(app, tmp_path):
    id_ = app.clientes.crear(**CLIENTE)
    vender(app, factura=True, cliente_id=id_)
    r = app.facturacion.exportar_facturas(tmp_path / "a", "csv")
    assert any("tasa de IVA es 0" in a for a in r.advertencias)


def test_corte_de_publico_general(app, tmp_path):
    app.ventas.guardar_datos_negocio(iva_tasa=0.16, cp="06600")
    v1 = vender(app, A, 2, pago="efectivo")
    v2 = vender(app, B, 1, pago="tarjeta")
    id_ = app.clientes.crear(**CLIENTE)
    vender(app, A, 1, factura=True, cliente_id=id_)                  # factura: fuera del corte
    v3 = vender(app, A, 1)
    app.ventas.cancelar(v3.folio)                                    # cancelada: fuera del corte
    pend = app.facturacion.resumen_pendiente()
    assert pend["publico"]["ventas"] == 2 and pend["publico"]["total"] == pytest.approx(v1.total + v2.total)
    assert pend["factura"]["ventas"] == 1

    r = app.facturacion.exportar_publico_general(tmp_path / "pg", "json", marcar_corte=True)
    assert r.ventas == 2 and r.corte_id == 1
    datos = json.loads(open(r.archivos[0], encoding="utf-8").read())
    res = datos["Resumen"][0]
    assert res["total"] == pytest.approx(v1.total + v2.total) and res["rfc_receptor"] == "XAXX010101000"
    assert res["subtotal"] + res["iva"] == pytest.approx(res["total"])
    assert {p["forma_pago"] for p in datos["PorPago"]} == {"efectivo", "tarjeta"} and len(datos["Ventas"]) == 2

    assert app.facturacion.exportar_publico_general(tmp_path / "pg2", "json").vacio       # ya cortado
    nueva = vender(app, B)
    assert app.facturacion.exportar_publico_general(tmp_path / "pg3", "json").ventas == 1   # solo lo nuevo
    assert app.facturacion.deshacer_corte(1) == 2
    assert app.facturacion.resumen_pendiente()["publico"]["ventas"] == 3
    with pytest.raises(ErrorVenta):
        app.facturacion.deshacer_corte(99)


def test_csv_del_corte_genera_un_archivo_por_hoja(app, tmp_path):
    vender(app)
    r = app.facturacion.exportar_publico_general(tmp_path / "corte", "csv")
    nombres = sorted(a.split("/")[-1] for a in r.archivos)
    assert nombres == ["corte_conceptos.csv", "corte_pordia.csv", "corte_porpago.csv", "corte_resumen.csv", "corte_ventas.csv"]


def test_no_se_cancela_lo_ya_exportado_salvo_forzar(app, tmp_path):
    v = vender(app)
    app.facturacion.exportar_publico_general(tmp_path / "pg", "csv", marcar_corte=True)
    with pytest.raises(ErrorVenta, match="ya se exportó"):
        app.ventas.cancelar(v.folio)
    assert app.ventas.cancelar(v.folio, "autorizado por el contador", forzar=True).estado == "cancelada"
