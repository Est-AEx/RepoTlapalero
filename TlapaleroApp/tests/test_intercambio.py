import json
import zipfile

import pytest

from tlapalero.app import Aplicacion
from tlapalero.core.intercambio import ErrorIntercambio

A, B = "0000", "7000"


def _poblar(app):
    app.inventario.registrar(A, 3, minimo=5)
    app.inventario.registrar(B, 40)
    app.inventario.minimo_global = 8
    app.clientes.crear(nombre="Ana", rfc="LOPA800101AB3", razon_social="ANA", cp_fiscal="06600")
    app.clientes.crear(nombre="Viejo", telefono="1")
    app.clientes.activar(app.clientes.listar("Viejo")[0]["id"], False)
    app.proveedores.crear(nombre="Tubos del Norte")
    app.ventas.guardar_datos_negocio(nombre="MI TLAPALERIA", iva_tasa=0.16, ticket_ancho=58)
    c = app.ventas.nueva()
    c.agregar(B, 2)
    app.ventas.confirmar(c)
    c = app.ventas.nueva()
    c.agregar(A, 1)
    app.ventas.confirmar(c, factura=True, cliente_id=app.clientes.listar("Ana")[0]["id"])
    app.facturacion.exportar_publico_general(app.rutas.salidas / "x", "csv", marcar_corte=True)


def test_paquete_completo_ida_y_vuelta(app, tmp_path):
    _poblar(app)
    ruta = tmp_path / "paquete.zip"
    m = app.intercambio.exportar(ruta)
    assert m["secciones"]["ventas"] == 2 and m["secciones"]["clientes"] == 2 and m["secciones"]["inventario"] == 2
    assert {"manifest.json", "datos/ventas.json", "datos/config.json"} <= set(zipfile.ZipFile(ruta).namelist())

    nuevo = Aplicacion.abrir(tmp_path / "otra_pc")
    try:
        res = nuevo.intercambio.importar(ruta)
        assert "_respaldo" in res and all("OMITIDA" not in v for k, v in res.items())
        assert nuevo.inventario.existencia(A) == 2 and nuevo.inventario.minimo_global == 8     # 3 menos 1 vendida
        assert nuevo.inventario.minimo_de(A) == 5 and nuevo.inventario.pedidos()[0]["codigo"] == A
        assert [c["nombre"] for c in nuevo.clientes.listar(incluir_inactivos=True)] == ["Ana", "Viejo"]
        assert nuevo.clientes.listar() and len(nuevo.clientes.listar()) == 1            # "Viejo" sigue inactivo
        assert nuevo.proveedores.listar()[0]["nombre"] == "Tubos del Norte"
        assert nuevo.ventas.datos_negocio()["nombre"] == "MI TLAPALERIA" and nuevo.ventas.datos_negocio()["ticket_ancho"] == 58
        assert [v.folio for v in nuevo.ventas.listar()] == [2, 1]
        assert nuevo.ventas.obtener(2).cliente_fiscal["rfc"] == "LOPA800101AB3"
        assert nuevo.precios.get(A) == app.precios.get(A)
        # lo que ya estaba en un corte sigue "ya facturado" tras restaurar
        assert nuevo.facturacion.resumen_pendiente()["publico"]["ventas"] == 0
        # y el folio sigue consecutivo
        c = nuevo.ventas.nueva()
        c.agregar(B, 1)
        assert nuevo.ventas.confirmar(c).folio == 3
    finally:
        nuevo.cerrar()


def test_secciones_a_la_carta(app, tmp_path):
    _poblar(app)
    ruta = tmp_path / "solo.zip"
    assert set(app.intercambio.exportar(ruta, ["clientes", "negocio"])["secciones"]) == {"clientes", "negocio"}
    with pytest.raises(ErrorIntercambio, match="desconocida"):
        app.intercambio.exportar(ruta, ["nada"])


def test_simulacion_no_cambia_nada_ni_respalda(app, tmp_path):
    _poblar(app)
    ruta = tmp_path / "p.zip"
    app.intercambio.exportar(ruta)
    app.inventario.ajustar(B, 5)
    antes = app.inventario.existencia(B)
    res = app.intercambio.importar(ruta, ["inventario"], simular=True)
    assert "_respaldo" not in res and app.inventario.existencia(B) == antes
    assert not list(app.rutas.respaldos.glob("antes_de_importar_*"))


def test_importar_hace_respaldo_previo_y_se_puede_volver(app, tmp_path):
    _poblar(app)
    ruta = tmp_path / "p.zip"
    app.intercambio.exportar(ruta)
    app.inventario.ajustar(B, 5)                                     # 38 -> 43
    res = app.intercambio.importar(ruta, ["inventario"])
    assert app.inventario.existencia(B) == 38
    assert app.intercambio.leer_manifiesto(res["_respaldo"])["secciones"]["inventario"] == 2


def test_ventas_no_se_importan_encima_de_otras(app, tmp_path):
    _poblar(app)
    ruta = tmp_path / "p.zip"
    app.intercambio.exportar(ruta, ["ventas"])
    res = app.intercambio.importar(ruta)
    assert res["ventas"].startswith("OMITIDA") and len(app.ventas.listar()) == 2


def test_importar_config_es_deshacible_y_valida(app, tmp_path):
    ruta = tmp_path / "c.zip"
    app.intercambio.exportar(ruta, ["config"])
    original = json.dumps(app.config, sort_keys=True)
    app.gestion.crear_material("TST", "PRUEBA")
    assert json.dumps(app.config, sort_keys=True) != original
    app.intercambio.importar(ruta, ["config"])
    assert json.dumps(app.config, sort_keys=True) == original
    assert app.puede_deshacer()
    # paquete con una configuración rara
    mala = tmp_path / "mala.zip"
    with zipfile.ZipFile(mala, "w") as z:
        z.writestr("manifest.json", json.dumps({"aplicacion": "TlapaleroApp", "formato_version": 1, "secciones": {"config": 1}}))
        z.writestr("datos/config.json", json.dumps({"hola": 1}))
    assert app.intercambio.importar(mala)["config"].startswith("OMITIDA")


def test_archivos_invalidos(app, tmp_path):
    (tmp_path / "x.zip").write_text("no soy un zip")
    with pytest.raises(ErrorIntercambio):
        app.intercambio.importar(tmp_path / "x.zip")
    otro = tmp_path / "otro.zip"
    with zipfile.ZipFile(otro, "w") as z:
        z.writestr("manifest.json", json.dumps({"aplicacion": "OtraCosa"}))
    with pytest.raises(ErrorIntercambio, match="no es un paquete"):
        app.intercambio.importar(otro)
    futuro = tmp_path / "futuro.zip"
    with zipfile.ZipFile(futuro, "w") as z:
        z.writestr("manifest.json", json.dumps({"aplicacion": "TlapaleroApp", "formato_version": 99, "secciones": {}}))
    with pytest.raises(ErrorIntercambio, match="más nueva"):
        app.intercambio.importar(futuro)
