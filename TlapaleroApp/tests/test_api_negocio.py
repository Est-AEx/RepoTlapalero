"""API de negocio completa (la que usa la app móvil): catálogo, precios, ventas, inventario, carteras, SAT, facturación, root."""
import io
import zipfile

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from tests.test_servidor import CLAVE, CLAVE_ANA, entrar, srv  # noqa: F401


@pytest.fixture
def sesiones(srv):
    srv.app_.negocio.set_meta("iva_tasa", "0.16")                # valores reales del negocio
    srv.app_.negocio.set_meta("descuento_efectivo", "0.08")
    return entrar(srv)["h"], entrar(srv, "ana", CLAVE_ANA)["h"]


def _precio(srv, h, codigo="0000", precio=100.0):
    r = srv.put(f"/precios/{codigo}", headers=h, json={"precio": precio})
    assert r.status_code == 200, r.text


def test_catalogo_navegable_y_busqueda(srv, sesiones):
    h, _ = sesiones
    mats = srv.get("/catalogo/materiales", headers=h).json()
    assert mats[0]["clave"] == "0" and "n_codigos" in mats[0] and "sin_precio" in mats[0]
    subs = srv.get("/catalogo/subtipos", params={"material": "A"}, headers=h).json()
    assert subs and subs[0]["clave"] == "00" and subs[0]["nombre"]
    med = srv.get("/catalogo/medidas", params={"material": "A", "subtipo": "00"}, headers=h).json()
    assert med and med[0]["texto"]
    pag = srv.get("/productos", params={"material": "A", "limite": 5}, headers=h).json()
    assert len(pag["filas"]) == 5 and pag["total"] > 5 and "existencia" in pag["filas"][0]
    assert srv.get("/productos", params={"material": "A", "limite": 5, "offset": 5}, headers=h).json()["filas"][0]["codigo"] \
        != pag["filas"][0]["codigo"]
    d = srv.get("/productos/0000", headers=h).json()
    assert d["codigo"] == "0000" and d["sat"]["clave_prod_serv"] and d["existencia"] is None
    assert srv.get("/productos/ZZZZZZ", headers=h).status_code == 400
    b = srv.get("/buscar", params={"texto": "0000"}, headers=h).json()
    assert b["tipo"] == "interno" and b["coincidencias"][0]["codigo"] == "0000"
    t = srv.get("/buscar", params={"texto": "TRAMO"}, headers=h).json()
    assert t["tipo"] == "texto" and len(t["coincidencias"]) > 3


def test_precios_individual_masivo_y_deshacer(srv, sesiones):
    h, _ = sesiones
    _precio(srv, h, "0000", 100)
    _precio(srv, h, "0001", 200)
    prop = srv.post("/precios/propuesta", headers=h, json={"codigos": ["0000", "0001"], "modo": "pct", "valor": 10}).json()
    assert {p["codigo"]: p["nuevo"] for p in prop} == {"0000": 110.0, "0001": 220.0}
    sid = "precios-0001-aaaa"
    cuerpo = {"cambios": [{"codigo": p["codigo"], "nuevo": p["nuevo"]} for p in prop], "solicitud_id": sid}
    assert srv.post("/precios/aplicar", headers=h, json=cuerpo).json()["cambiados"] == 2
    assert srv.post("/precios/aplicar", headers=h, json=cuerpo).json()["repetida"] is True
    assert srv.app_.catalogo.obtener_precio("0000") == 110.0
    assert srv.post("/precios/deshacer", headers=h).json()["revertidos"] == 2
    assert srv.app_.catalogo.obtener_precio("0000") == 100.0
    assert srv.post("/precios/propuesta", headers=h, json={"codigos": ["0000"], "modo": "raro", "valor": 1}).status_code == 400


def test_venta_efectivo_con_descuento_idempotente_y_ticket(srv, sesiones):
    h, ana = sesiones
    _precio(srv, h, "0000", 100)
    srv.put("/inventario/0000", headers=h, json={"existencia": 10, "minimo": 3, "fijar_minimo": True})
    items = [{"codigo": "0000", "cantidad": 2}]
    calc = srv.post("/cotizaciones/calcular", headers=h, json={"items": items, "pago": "efectivo"}).json()
    assert (calc["bruto"], calc["descuento"], calc["total"]) == (200.0, 16.0, 184.0)     # 8 % en efectivo
    assert srv.post("/cotizaciones/calcular", headers=h, json={"items": items, "pago": "tarjeta"}).json()["total"] == 200.0
    cuerpo = {"items": items, "pago": "efectivo", "solicitud_id": "venta-0001-zzzz"}
    v1 = srv.post("/ventas", headers=ana, json=cuerpo).json()
    v2 = srv.post("/ventas", headers=ana, json=cuerpo).json()                   # reintento por mala señal
    assert v1["venta"]["total"] == 184.0 and v1["repetida"] is False and v2["repetida"] is True
    assert srv.app_.inventario.existencia("0000") == 8                           # descontó UNA vez
    folio = v1["venta"]["folio"]
    assert srv.get(f"/ventas/{folio}", headers=h).json()["items"][0]["cantidad"] == 2
    assert len(srv.get("/ventas", headers=h).json()) == 1
    assert srv.get("/ventas/resumen", headers=h).json()["total"] == 184.0
    txt = srv.get(f"/ventas/{folio}/ticket", params={"ancho": 58}, headers=h)
    assert txt.status_code == 200 and "184.00" in txt.text
    assert v1["venta"]["atendio"] == "ana" and "Le atendio: ana" in txt.text             # la atendió ana aunque lo pida el root
    pdf = srv.get(f"/ventas/{folio}/ticket", params={"formato": "pdf"}, headers=h)
    assert pdf.content[:4] == b"%PDF"
    assert srv.get(f"/ventas/{folio}/nota.pdf", headers=h).content[:4] == b"%PDF"
    assert srv.post(f"/ventas/{folio}/cancelar", headers=h, json={"motivo": "prueba"}).json()["estado"] == "cancelada"
    assert srv.app_.inventario.existencia("0000") == 10                          # regresó al inventario
    ct = srv.post("/cotizaciones/pdf", headers=h, json={"items": items})
    assert ct.content[:4] == b"%PDF"


def test_errores_de_venta_son_400_y_sin_sesion_401(srv, sesiones):
    h, _ = sesiones
    srv.app_.servicio_precios.store.set("0000", 0.0, "prueba")
    r = srv.post("/ventas", headers=h, json={"items": [{"codigo": "0000", "cantidad": 1}]})
    assert r.status_code == 400 and "precio" in r.json()["detail"]
    assert srv.post("/ventas", headers=h, json={"items": [{"codigo": "NOEXISTE", "cantidad": 1}]}).status_code == 400
    assert srv.post("/ventas", json={"items": []}).status_code == 401


def test_inventario_ajustes_alertas_y_pedidos(srv, sesiones):
    h, _ = sesiones
    srv.put("/inventario/0000", headers=h, json={"existencia": 4, "minimo": 5, "fijar_minimo": True})
    assert srv.get("/inventario/alertas", headers=h).json()[0]["codigo"] == "0000"
    assert [x["codigo"] for x in srv.get("/inventario", params={"solo_alertas": True}, headers=h).json()] == ["0000"]
    a = srv.post("/inventario/0000/ajuste", headers=h, json={"delta": -4, "motivo": "merma", "solicitud_id": "ajuste-0001-xx"})
    assert a.json()["existencia"] == 0
    assert srv.post("/inventario/0000/ajuste", headers=h, json={"delta": -4, "solicitud_id": "ajuste-0001-xx"}).json()["repetida"] is True
    assert srv.app_.inventario.existencia("0000") == 0
    assert srv.post("/inventario/0000/ajuste", headers=h, json={"delta": -1}).status_code == 400      # no deja en negativo
    ped = srv.get("/inventario/pedidos", headers=h).json()
    assert ped and ped[0]["codigo"] == "0000"
    assert srv.post("/inventario/pedidos/0000/marcar", headers=h, json={"hecho": True}).status_code == 200
    assert srv.get("/inventario/pedidos", params={"estado": "pedido"}, headers=h).json()[0]["codigo"] == "0000"
    assert srv.put("/inventario/pedidos/0000/cantidad", headers=h, json={"cantidad": 9}).status_code == 200
    assert srv.post("/inventario/0000/recibir", headers=h, json={"cantidad": 9}).json()["existencia"] == 9
    assert len(srv.get("/inventario/0000/movimientos", headers=h).json()) >= 3
    assert srv.put("/inventario/minimo-global", headers=h, json={"valor": 2}).json()["minimo_global"] == 2
    assert srv.delete("/inventario/0000", headers=h).status_code == 200
    assert srv.app_.inventario.existencia("0000") is None


def test_codigos_de_fabricante_y_alarma_de_duplicado(srv, sesiones):
    h, _ = sesiones
    r = srv.post("/codigos-externos", headers=h, json={"codigo": "7501206600016", "descripcion": "Tubo Truper", "marca": "Truper"})
    assert r.status_code == 200
    g = r.json()["gtin"]
    assert srv.post("/codigos-externos", headers=h, json={"codigo": "7501206600016", "descripcion": "OTRA COSA"}).status_code == 400
    assert srv.put(f"/codigos-externos/{g}/vinculo", headers=h, json={"codigo_interno": "0000"}).status_code == 200
    b = srv.get("/buscar", params={"texto": "7501206600016"}, headers=h).json()
    assert b["tipo"] == "externo" and b["coincidencias"][0]["codigo"] == "0000"
    lista = srv.get("/codigos-externos", headers=h).json()
    assert lista["total"] == 1 and lista["filas"][0]["codigo_interno"] == "0000"
    sim = srv.post("/codigos-externos/importar", headers=h, json={"filas": [{"codigo": "7501206600016", "descripcion": "CAMBIADA"}],
                                                                  "simular": True})
    assert sim.status_code == 200
    assert srv.delete(f"/codigos-externos/{g}/vinculo", headers=h).status_code == 200
    assert srv.delete(f"/codigos-externos/{g}", headers=h).status_code == 200


def test_carteras_sat_y_negocio(srv, sesiones):
    h, _ = sesiones
    cid = srv.post("/carteras/clientes", headers=h, json={"nombre": "Constructora Uno", "rfc": "XAXX010101000", "razon_social": "CONSTRUCTORA UNO SA",
                                                          "cp_fiscal": "01000", "regimen_fiscal": "601", "uso_cfdi": "G03"}).json()["id"]
    cli = srv.get(f"/carteras/clientes/{cid}", headers=h).json()
    assert cli["nombre"] == "Constructora Uno" and "falta_para_factura" in cli
    assert srv.put(f"/carteras/clientes/{cid}", headers=h, json={"telefono": "5550001111"}).json()["telefono"] == "5550001111"
    assert srv.get("/carteras/clientes", params={"buscar": "constructora"}, headers=h).json()[0]["id"] == cid
    assert srv.put(f"/carteras/clientes/{cid}/activo", headers=h, json={"activo": False}).status_code == 200
    assert srv.get("/carteras/clientes", headers=h).json() == []
    assert srv.get("/carteras/clientes", params={"inactivos": True}, headers=h).json()
    assert srv.post("/carteras/proveedores", headers=h, json={"nombre": "Truper"}).status_code == 200
    assert srv.get("/carteras/enemigos", headers=h).status_code == 404
    cat = srv.get("/sat/catalogos", headers=h).json()
    assert any(r["clave"] == "601" for r in cat["regimenes"]) and any(u["clave"] == "G03" for u in cat["usos_cfdi"])
    assert srv.get("/sat/resumen", headers=h).json()["cobertura"]
    assert srv.put("/sat/ajustes", headers=h, json={"alcance": "producto", "ref": "0000", "clave": "40141922"}).status_code == 200
    assert srv.get("/sat/clave/0000", headers=h).json()["origen"] != "sugerida"
    assert srv.delete("/sat/ajustes/producto/0000", headers=h).status_code == 200
    n = srv.put("/negocio", headers=h, json={"nombre_programa": "TlapOS Centro", "ticket_ancho": 58}).json()
    assert n["nombre_programa"] == "TlapOS Centro" and srv.get("/negocio", headers=h).json()["ticket_ancho"] == 58


def test_facturacion_exporta_zip_y_resumen(srv, sesiones):
    h, _ = sesiones
    _precio(srv, h, "0000", 100)
    cid = srv.post("/carteras/clientes", headers=h, json={"nombre": "Cliente F", "rfc": "XAXX010101000", "razon_social": "CLIENTE F",
                                                          "cp_fiscal": "01000", "regimen_fiscal": "601", "uso_cfdi": "G03"}).json()["id"]
    assert srv.post("/ventas", headers=h, json={"items": [{"codigo": "0000", "cantidad": 1}], "pago": "tarjeta"}).status_code == 200
    r = srv.post("/ventas", headers=h, json={"items": [{"codigo": "0000", "cantidad": 2}], "pago": "tarjeta", "factura": True, "cliente_id": cid})
    assert r.status_code == 200, r.text
    pend = srv.get("/facturacion/pendiente", headers=h).json()
    assert pend["publico"]["ventas"] == 1 and pend["factura"]["ventas"] == 1
    for tipo in ("facturas", "publico"):
        z = srv.post("/facturacion/exportar", headers=h, json={"tipo": tipo, "formato": "csv"})
        assert z.status_code == 200 and z.headers["content-type"] == "application/zip", z.text
        assert zipfile.ZipFile(io.BytesIO(z.content)).namelist()
    assert srv.post("/facturacion/exportar", headers=h, json={"tipo": "raro"}).status_code == 400


def test_solo_root_ve_usuarios_y_auditoria(srv, sesiones):
    root, ana = sesiones
    assert srv.get("/usuarios", headers=ana).status_code == 403
    assert srv.get("/auditoria", headers=ana).status_code == 403
    assert srv.post("/usuarios", headers=ana, json={"usuario": "x", "clave": "clave-larga-1"}).status_code == 403
    assert {u["usuario"] for u in srv.get("/usuarios", headers=root).json()} >= {"dueno", "ana"}
    nuevo = srv.post("/usuarios", headers=root, json={"usuario": "luis", "clave": "clave-larga-1"}).json()["id"]
    assert srv.put(f"/usuarios/{nuevo}/activo", headers=root, json={"activo": False}).status_code == 200
    assert srv.put(f"/usuarios/{nuevo}/clave", headers=root, json={"nueva": "otra-clave-larga-2"}).status_code == 200
    a = srv.get("/auditoria", params={"accion": "usuarios"}, headers=root).json()
    assert a["registros"] and "dueno" in a["usuarios"]
    v = srv.get("/auditoria/verificar", headers=root).json()
    assert v["integra"] is True and v["registros"] > 0
    assert srv.get("/negocio", headers=ana).status_code == 200


def test_toda_la_api_de_negocio_exige_sesion(srv):
    for m, ruta in (("get", "/productos"), ("get", "/inventario"), ("get", "/ventas"), ("get", "/carteras/clientes"), ("get", "/negocio"),
                    ("get", "/sat/resumen"), ("get", "/usuarios"), ("get", "/auditoria"), ("post", "/ventas"), ("put", "/precios/0000")):
        assert getattr(srv, m)(ruta).status_code in (401, 422), ruta
    assert srv.get("/productos").status_code == 401


def test_cerrar_y_cancelar_pedido(srv, sesiones):
    h, _ = sesiones
    for cod in ("0000", "0001"):
        assert srv.put(f"/inventario/{cod}", headers=h, json={"existencia": 1}).status_code == 200
    o1 = srv.post("/pedidos", headers=h, json={"lineas": [{"codigo": "0000", "cantidad": 5}]}).json()
    o2 = srv.post("/pedidos", headers=h, json={"lineas": [{"codigo": "0001", "cantidad": 2}]}).json()
    # sin material recibido: se puede cancelar
    r = srv.post(f"/pedidos/{o1['id']}/cancelar", headers=h, json={"motivo": "ya no se necesita"})
    assert r.status_code == 200 and r.json()["estado"] == "cancelada"
    assert srv.post(f"/pedidos/{o1['id']}/cancelar", headers=h, json={}).status_code == 400   # ya no está abierto
    # con material recibido: no se cancela, se cierra aunque falte
    llegada = {"solicitud_id": "llegada-parcial-01", "orden_id": o2["id"], "lineas": [{"codigo": "0001", "cantidad": 1}]}
    assert srv.post("/recepciones", headers=h, json=llegada).status_code == 200
    assert srv.post(f"/pedidos/{o2['id']}/cancelar", headers=h, json={}).status_code == 400
    r = srv.post(f"/pedidos/{o2['id']}/cerrar", headers=h, json={"motivo": "el proveedor ya no surte"})
    assert r.status_code == 200 and r.json()["estado"] == "cerrada"
    assert srv.post("/pedidos/9999/cerrar", headers=h, json={}).status_code in (400, 404)
    assert srv.post(f"/pedidos/{o2['id']}/cerrar", headers={}, json={}).status_code == 401
