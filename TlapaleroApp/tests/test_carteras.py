import json

import pytest

from tlapalero.core.carteras import ErrorCartera, validar_rfc

COMPLETO = dict(nombre="Juan Pérez", rfc="PEPJ800101AB3", razon_social="JUAN PEREZ PEREZ", regimen_fiscal="612",
                uso_cfdi="G03", cp_fiscal="06600", email="juan@correo.com", telefono="555 111 2222")


def test_validar_rfc():
    assert validar_rfc("PEPJ800101AB3") and validar_rfc("ABC800101AB3") and validar_rfc("XAXX010101000")
    assert not validar_rfc("PEPJ8001AB3") and not validar_rfc("") and not validar_rfc("123456789012")


def test_crear_obtener_actualizar_y_buscar(app):
    c = app.clientes
    id_ = c.crear(**COMPLETO)
    assert c.obtener(id_)["razon_social"] == "JUAN PEREZ PEREZ"
    c.actualizar(id_, telefono="999")
    assert c.obtener(id_)["telefono"] == "999" and c.obtener(id_)["rfc"] == "PEPJ800101AB3"
    assert [x["id"] for x in c.listar("Juan")] == [id_]
    assert c.listar("PEPJ")[0]["id"] == id_


def test_validaciones(app):
    c = app.clientes
    with pytest.raises(ErrorCartera, match="nombre"):
        c.crear(nombre=" ")
    with pytest.raises(ErrorCartera, match="RFC"):
        c.crear(nombre="X", rfc="MAL")
    with pytest.raises(ErrorCartera, match="Correo"):
        c.crear(nombre="X", email="sin-arroba")
    with pytest.raises(ErrorCartera, match="postal"):
        c.crear(nombre="X", cp_fiscal="123")


def test_rfc_unico_pero_los_genericos_se_repiten(app):
    c = app.clientes
    c.crear(**COMPLETO)
    with pytest.raises(ErrorCartera, match="Ya existe"):
        c.crear(nombre="Otro", rfc="PEPJ800101AB3")
    c.crear(nombre="Público 1", rfc="XAXX010101000")
    c.crear(nombre="Público 2", rfc="XAXX010101000")           # los genéricos no cuentan como repetidos


def test_desactivar_oculta_y_reactivar_valida_rfc(app):
    c = app.clientes
    a = c.crear(**COMPLETO)
    c.activar(a, False)
    assert c.listar() == [] and len(c.listar(incluir_inactivos=True)) == 1
    c.crear(nombre="Nuevo dueño del RFC", rfc="PEPJ800101AB3")
    with pytest.raises(ErrorCartera, match="reactivar"):
        c.activar(a, True)


def test_faltantes_para_facturar(app):
    falta, rec = app.clientes.faltantes_factura({"nombre": "X", "rfc": "PEPJ800101AB3"})
    assert falta == ["razón social", "código postal fiscal"] and "uso de CFDI" in rec
    assert app.clientes.faltantes_factura(COMPLETO) == ([], [])


@pytest.mark.parametrize("ext", ["csv", "json", "xlsx"])
def test_exportar_e_importar_ida_y_vuelta(app, tmp_path, ext):
    app.clientes.crear(**COMPLETO)
    app.clientes.crear(nombre="Ana López", telefono="555")
    ruta = tmp_path / f"clientes.{ext}"
    assert app.clientes.exportar(ruta) == 2
    app.clientes.db.ejecutar("DELETE FROM clientes")
    r = app.clientes.importar(ruta)
    assert (r.creados, r.actualizados, r.errores) == (2, 0, [])
    assert {x["nombre"] for x in app.clientes.listar()} == {"Juan Pérez", "Ana López"}
    assert app.clientes.listar("PEPJ")[0]["cp_fiscal"] == "06600"


def test_importar_reporta_errores_y_actualiza_por_rfc(app, tmp_path):
    app.clientes.crear(**COMPLETO)
    ruta = tmp_path / "in.csv"
    ruta.write_text(
        "Nombre;RFC;Razón social;Código postal;Correo\n"
        "Juan P. nuevo nombre;pepj800101ab3;JUAN PEREZ PEREZ;06600;juan@correo.com\n"      # actualiza por RFC
        "Sin RFC válido;MALRFC;;;\n"                                                         # error
        "Ana;;;;ana@correo.com\n"                                                            # nuevo
        "Ana;;;;ana@correo.com\n", encoding="utf-8")                                         # repetido en archivo
    r = app.clientes.importar(ruta)
    assert (r.creados, r.actualizados) == (1, 1) and len(r.errores) == 2
    assert {f for f, _ in r.errores} == {3, 5}
    assert app.clientes.listar("PEPJ")[0]["nombre"] == "Juan P. nuevo nombre"


def test_simulacion_no_escribe(app, tmp_path):
    ruta = tmp_path / "in.json"
    ruta.write_text(json.dumps([{"nombre": "Nuevo"}]), encoding="utf-8")
    r = app.clientes.importar(ruta, simular=True)
    assert r.creados == 1 and r.simulado and app.clientes.listar() == []


def test_importar_csv_de_excel_en_cp1252(app, tmp_path):
    ruta = tmp_path / "excel.csv"
    ruta.write_bytes("nombre,telefono\nJosé Núñez,555\n".encode("cp1252"))
    assert app.clientes.importar(ruta).creados == 1
    assert app.clientes.listar()[0]["nombre"] == "José Núñez"


def test_proveedores_basico(app, tmp_path):
    p = app.proveedores
    id_ = p.crear(nombre="Tubos del Norte", rfc="TNO050505AB1", contacto="Luis", condiciones="Crédito 15 días")
    assert p.obtener(id_)["condiciones"] == "Crédito 15 días"
    ruta = tmp_path / "prov.xlsx"
    assert p.exportar(ruta) == 1
    assert p.importar(ruta).omitidos == 1                      # sin cambios


def test_formato_no_soportado(app, tmp_path):
    with pytest.raises(ErrorCartera, match="Formato"):
        app.clientes.exportar(tmp_path / "x.pdf")
