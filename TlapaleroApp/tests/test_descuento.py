"""IVA 16 % incluido, descuento de 8 % en efectivo, claves SAT, factura global y root provisional."""
import json
from datetime import date

import pytest

from tlapalero.app import Aplicacion
from tlapalero.core import sat
from tlapalero.core.carteras import CarteraClientes, ErrorCartera
from tlapalero.core.usuarios import ErrorAuth, ROOT_PROVISIONAL

pymupdf = pytest.importorskip("pymupdf")
A, B, CODO, CABLE_ROLLO, CONDUIT = "0000", "7000", "4044", "9940", "A000"


@pytest.fixture
def negocio(app):
    """La app de pruebas parte sin IVA ni descuento; aquí se activan los valores reales del negocio."""
    app.ventas.guardar_datos_negocio(iva_tasa=0.16, descuento_efectivo=0.08, cp="06600")
    for codigo, precio in ((CODO, 95.5), (CABLE_ROLLO, 1250.0), (CONDUIT, 210.0)):     # estos códigos no traen precio de muestra
        app.precios.set(codigo, precio)
    return app


def vender(app, codigo=A, n=1, **kw):
    c = app.ventas.nueva()
    c.agregar(codigo, n)
    return app.ventas.confirmar(c, **kw)


def test_valores_por_defecto_del_negocio(tmp_path):
    a = Aplicacion.abrir(tmp_path / "nueva")
    try:
        d = a.ventas.datos_negocio()
        assert d["iva_tasa"] == 0.16 and d["descuento_efectivo"] == 0.08
    finally:
        a.cerrar()


def test_descuento_solo_en_efectivo(negocio):
    ef = vender(negocio, A, 2, pago="efectivo")
    assert (ef.bruto, ef.descuento, ef.total) == (2160.0, 172.8, 1987.2)
    for pago in ("tarjeta", "tarjeta_debito", "transferencia", "otro"):
        v = vender(negocio, A, 2, pago=pago)
        assert (v.descuento, v.total) == (0.0, 2160.0), pago


def test_calcular_coincide_con_confirmar_y_redondea_por_renglon(negocio):
    c = negocio.ventas.nueva()
    for cod, n in ((A, 3), (B, 1), (CODO, 7)):
        c.agregar(cod, n)
    previa = negocio.ventas.calcular(c, "efectivo")
    v = negocio.ventas.confirmar(c, pago="efectivo")
    assert previa["total"] == v.total and previa["descuento"] == v.descuento and previa["tasa"] == 0.08
    assert v.descuento == pytest.approx(sum(i["descuento"] for i in v.items))
    assert all(i["descuento"] == round(i["subtotal"] * 0.08, 2) for i in v.items)
    assert v.total == pytest.approx(sum(i["subtotal"] - i["descuento"] for i in v.items))
    assert negocio.ventas.calcular(c, "tarjeta")["descuento"] == 0


def test_resumen_suma_los_descuentos_y_cancelar_funciona(negocio):
    v1 = vender(negocio, A, 1, pago="efectivo")
    vender(negocio, A, 1, pago="tarjeta")
    r = negocio.ventas.resumen()
    assert r["descuentos"] == v1.descuento and r["total"] == pytest.approx(v1.total + 1080.0)
    negocio.ventas.cancelar(v1.folio)
    assert negocio.ventas.resumen()["descuentos"] == 0


def test_configuracion_del_descuento_se_valida(negocio):
    from tlapalero.core.ventas import ErrorVenta
    with pytest.raises(ErrorVenta, match="entre 0 y 1"):
        negocio.ventas.guardar_datos_negocio(descuento_efectivo=1.5)
    negocio.ventas.guardar_datos_negocio(descuento_efectivo=0)
    assert vender(negocio, A, 1, pago="efectivo").descuento == 0


@pytest.mark.parametrize("ancho", [58, 80])
def test_ticket_muestra_el_descuento(negocio, tmp_path, ancho):
    from tlapalero.core.ticket import COLUMNAS, lineas_ticket
    v = vender(negocio, A, 2, pago="efectivo")
    lineas = [t for t, _ in lineas_ticket(v, negocio.ventas.datos_negocio(), ancho)]
    texto = "\n".join(lineas)
    assert "Desc. efectivo 8%" in texto and "-$172.80" in texto and "$1,987.20" in texto and "IVA 16% (incl.)" in texto
    assert max(len(l) for l in lineas) <= COLUMNAS[ancho]


def test_nota_carta_muestra_el_descuento(negocio, tmp_path):
    v = vender(negocio, A, 2, pago="efectivo")
    ruta = negocio.ventas.nota_pdf(v.folio, tmp_path / "n.pdf")
    texto = "".join(p.get_text() for p in pymupdf.open(ruta))
    assert "8%, pago en efectivo" in texto and "$1,987.20" in texto


def test_exportar_facturas_con_descuento_e_iva(negocio, tmp_path):
    id_ = negocio.clientes.crear(nombre="Ana", rfc="LOPA800101AB3", razon_social="ANA LOPEZ", regimen_fiscal="612",
                                 uso_cfdi="G03", cp_fiscal="06600")
    v = vender(negocio, A, 2, factura=True, cliente_id=id_, pago="efectivo")
    r = negocio.facturacion.exportar_facturas(tmp_path / "f", "json")
    datos = json.loads(open(r.archivos[0], encoding="utf-8").read())
    f = datos["Conceptos"][0]
    assert f["importe"] == pytest.approx(round(2160 / 1.16, 2))                 # antes del descuento, sin IVA
    assert f["importe"] - f["descuento"] == pytest.approx(f["base_iva"])         # base gravable
    assert f["base_iva"] + f["iva"] == pytest.approx(f["total_concepto"]) == pytest.approx(v.total)
    assert f["iva_tasa_o_cuota"] == "0.160000" and f["forma_pago_sat"] == "01" and f["metodo_pago"] == "PUE"
    assert f["clave_prod_serv"] == "40141922" and f["clave_unidad"] == "H87" and f["objeto_imp"] == "02"
    assert f["lugar_expedicion"] == "06600" and f["exportacion"] == "01"
    assert round(f["base_iva"] * 0.16, 2) == pytest.approx(f["iva"], abs=0.011)      # el IVA sale de la base descontada
    assert not any("SIN clave" in a for a in r.advertencias)


def test_corte_publico_general_con_datos_de_factura_global(negocio, tmp_path):
    vender(negocio, A, 2, pago="efectivo")
    vender(negocio, CODO, 3, pago="tarjeta")
    vender(negocio, CABLE_ROLLO, 1, pago="transferencia")
    r = negocio.facturacion.exportar_publico_general(tmp_path / "g", "json", marcar_corte=True)
    d = json.loads(open(r.archivos[0], encoding="utf-8").read())
    res = d["Resumen"][0]
    hoy = date.today()
    assert (res["rfc_receptor"], res["nombre_receptor"], res["regimen_fiscal_receptor"], res["uso_cfdi"]) == (
        "XAXX010101000", "PUBLICO EN GENERAL", "616", "S01")
    assert res["periodicidad"] == "01" and res["meses"] == f"{hoy.month:02d}" and res["anio"] == hoy.year
    assert res["cp_receptor_y_lugar_expedicion"] == "06600"
    assert res["importe"] - res["descuento"] == pytest.approx(res["subtotal"], abs=0.011)
    assert res["subtotal"] + res["iva"] == pytest.approx(res["total"], abs=0.011)
    claves = {c["clave_prod_serv"] for c in d["Conceptos"]}
    assert claves == {"40141922", "40141751", "26121600"}
    assert sum(c["total_concepto"] for c in d["Conceptos"]) == pytest.approx(res["total"], abs=0.011)
    assert sum(c["descuento"] for c in d["Conceptos"]) == pytest.approx(res["descuento"], abs=0.011)
    assert {p["forma_pago_sat"] for p in d["PorPago"]} == {"01", "04", "03"}
    assert len(d["Ventas"]) == 3 and sum(x["total"] for x in d["PorDia"]) == pytest.approx(res["total"])


def test_intercambio_conserva_el_descuento(negocio, tmp_path):
    v = vender(negocio, A, 2, pago="efectivo")
    negocio.intercambio.exportar(tmp_path / "p.zip", ["ventas", "negocio"])
    nuevo = Aplicacion.abrir(tmp_path / "otra")
    try:
        nuevo.intercambio.importar(tmp_path / "p.zip", ["ventas", "negocio"])
        w = nuevo.ventas.obtener(v.folio)
        assert (w.descuento, w.total, w.bruto) == (v.descuento, v.total, v.bruto) and w.items[0]["descuento"] == v.descuento
        assert nuevo.ventas.datos_negocio()["descuento_efectivo"] == 0.08
    finally:
        nuevo.cerrar()


# ------------------------------------------------------------------- claves SAT
def test_claves_sat_sugeridas(app):
    esperado = {A: ("40141922", "media", "H87"), CODO: ("40141751", "alta", "H87"), "4200": ("40141700", "alta", "H87"),
                CABLE_ROLLO: ("26121600", "alta", "XRO"), "90H0": ("26121600", "alta", "MTR"), CONDUIT: ("39131720", "baja", "H87")}
    for codigo, (clave, conf, unidad) in esperado.items():
        k = app.sat.clave_para(codigo)
        assert (k["clave_prod_serv"], k["confianza"], k["clave_unidad"]) == (clave, conf, unidad), codigo
        assert len(k["clave_prod_serv"]) == 8 and k["objeto_imp"] == "02"


def test_ajustes_del_usuario_mandan_sobre_lo_sugerido(app):
    app.sat.fijar("material", "0", "40141901")
    assert app.sat.clave_para(A)["clave_prod_serv"] == "40141901" and app.sat.clave_para(A)["confianza"] == "usuario"
    app.sat.fijar("producto", A, "40141922", "MTR")
    k = app.sat.clave_para(A)
    assert (k["clave_prod_serv"], k["clave_unidad"], k["origen"]) == ("40141922", "MTR", "producto")
    app.sat.quitar("producto", A)
    app.sat.quitar("material", "0")
    assert app.sat.clave_para(A)["origen"] == "sugerida"
    for malo in ("1234567", "ABCDEFGH", "123456789"):
        with pytest.raises(ErrorCartera, match="8 dígitos"):
            app.sat.fijar("material", "0", malo)
    with pytest.raises(ErrorCartera):
        app.sat.fijar("material", "00", "40141922")


def test_cobertura_ignora_los_materiales_marcador(app):
    c = app.sat.cobertura()
    assert c.get("falta", 0) == 0 and c["alta"] > c["baja"] > 0 and c["media"] > 0


def test_exportar_avisa_de_claves_poco_fiables(negocio, tmp_path):
    id_ = negocio.clientes.crear(nombre="Ana", rfc="LOPA800101AB3", razon_social="ANA", regimen_fiscal="612", uso_cfdi="G03",
                                 cp_fiscal="06600")
    vender(negocio, CONDUIT, 1, factura=True, cliente_id=id_)
    r = negocio.facturacion.exportar_facturas(tmp_path / "f", "csv")
    assert any("confianza BAJA" in a for a in r.advertencias)


def test_informacion_global_sugerida():
    d = date
    assert sat.informacion_global(d(2026, 12, 5), d(2026, 12, 5))["periodicidad"] == "01"
    assert sat.informacion_global(d(2026, 12, 1), d(2026, 12, 7))["periodicidad"] == "02"
    assert sat.informacion_global(d(2026, 12, 1), d(2026, 12, 15))["periodicidad"] == "03"
    m = sat.informacion_global(d(2026, 12, 1), d(2026, 12, 31))
    assert (m["periodicidad"], m["meses"], m["anio"]) == ("04", "12", 2026)
    b = sat.informacion_global(d(2026, 3, 1), d(2026, 4, 30))
    assert (b["periodicidad"], b["meses"]) == ("05", "14")                       # mar-abr = 14
    assert sat.informacion_global(d(2026, 1, 1), d(2026, 6, 30))["advertencia"]


def test_compatibilidad_uso_regimen_y_avisos():
    assert sat.uso_compatible("G03", "601") is True and sat.uso_compatible("G03", "605") is False
    assert sat.uso_compatible("S01", "616") is True and sat.uso_compatible("CN01", "605") is True
    assert sat.uso_compatible("", "601") is None
    avisos = CarteraClientes.avisos_catalogo({"regimen_fiscal": "605", "uso_cfdi": "G03", "rfc": "LOPA800101AB3"})
    assert any("no corresponde al régimen" in a for a in avisos)
    assert any("persona moral" in a for a in CarteraClientes.avisos_catalogo(
        {"regimen_fiscal": "601", "uso_cfdi": "G03", "rfc": "LOPA800101AB3"}))
    assert any("no está en el catálogo" in a for a in CarteraClientes.avisos_catalogo({"regimen_fiscal": "999"}))
    assert CarteraClientes.avisos_catalogo({"regimen_fiscal": "612", "uso_cfdi": "G03", "rfc": "LOPA800101AB3"}) == []


def test_los_avisos_del_cliente_llegan_a_la_venta(negocio):
    id_ = negocio.clientes.crear(nombre="Ana", rfc="LOPA800101AB3", razon_social="ANA", regimen_fiscal="605", uso_cfdi="G03",
                                 cp_fiscal="06600")
    v = vender(negocio, A, 1, factura=True, cliente_id=id_)
    assert any("no corresponde al régimen" in a for a in v.advertencias)


# ------------------------------------------------------------ root provisional
def test_root_provisional_se_siembra_y_se_puede_usar(app):
    assert app.usuarios.sembrar_root_provisional() == "root"
    assert app.usuarios.requiere_login and app.sesion is None and app.usuarios.hay_clave_provisional()
    s = app.usuarios.login(*ROOT_PROVISIONAL)
    assert s.es_root and s.clave_provisional and not s.debe_cambiar_clave
    app.inventario.registrar(A, 3)                                           # se puede trabajar sin cambiarla
    fila = next(f for f in app.auditoria.listar() if "PROVISIONAL" in f["detalle"])
    assert fila["usuario"] == "(consola local)"


def test_cambiar_la_clave_quita_lo_provisional(app):
    app.usuarios.sembrar_root_provisional()
    app.usuarios.login(*ROOT_PROVISIONAL)
    app.usuarios.cambiar_clave("12345", "definitiva-clave-1")
    assert not app.sesion.clave_provisional and not app.usuarios.hay_clave_provisional()
    app.usuarios.logout()
    assert not app.usuarios.login("root", "definitiva-clave-1").clave_provisional
    with pytest.raises(ErrorAuth):
        app.usuarios.login("root", "12345")


def test_la_clave_debil_no_se_puede_crear_por_las_vias_normales(app):
    with pytest.raises(ErrorAuth, match="al menos 8"):
        app.usuarios.crear_root("root", "12345")
    app.usuarios.sembrar_root_provisional()
    with pytest.raises(ErrorAuth, match="Ya hay usuarios"):
        app.usuarios.sembrar_root_provisional()


def test_comando_de_consola_para_sembrar_el_root(tmp_path, capsys):
    from tlapalero.cli.__main__ import main
    assert main(["--datos", str(tmp_path / "d"), "sembrar-root-provisional"]) == 0
    assert "PROVISIONAL" in capsys.readouterr().out
    assert main(["--datos", str(tmp_path / "d"), "sembrar-root-provisional"]) == 1
    a = Aplicacion.abrir(tmp_path / "d")
    try:
        assert a.usuarios.login("root", "12345").es_root
    finally:
        a.cerrar()


def test_resumen_por_material_muestra_la_confianza_de_cada_pieza(app):
    filas = {f["material"]: f for f in app.sat.resumen_por_material()}
    assert (filas["0"]["confianza_tubo"], filas["0"]["confianza_codo"], filas["0"]["confianza_accesorio"]) == ("media", "alta", "alta")
    assert filas["0"]["confianza"] == "media" and filas["9"]["confianza"] == "alta" and filas["A"]["confianza"] == "baja"
    assert "G" not in filas


def test_las_bases_guardan_cada_cambio_a_disco_antes_de_confirmar(app):
    """synchronous=FULL (2): si se va la luz justo después de una venta, la venta no se pierde."""
    assert app.negocio.uno("PRAGMA synchronous")[0] == 2
    assert app.precios._con.execute("PRAGMA synchronous").fetchone()[0] == 2
    assert app.negocio.uno("PRAGMA journal_mode")[0] == "wal"
