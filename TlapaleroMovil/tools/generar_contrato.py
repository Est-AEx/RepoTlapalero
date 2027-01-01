"""Graba respuestas REALES del servidor Python en app/src/test/resources/contrato/*.json.
Las pruebas de Kotlin las leen para comprobar que los modelos de la app entienden exactamente lo que manda el servidor."""
import json
import pathlib
import sys
import tempfile

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "TlapaleroApp"))
from fastapi.testclient import TestClient  # noqa: E402

from tlapalero.app import Aplicacion  # noqa: E402
from tlapalero.servidor.web import crear_app  # noqa: E402

DESTINO = RAIZ / "TlapaleroMovil/app/src/test/resources/contrato"
DESTINO.mkdir(parents=True, exist_ok=True)
for f in DESTINO.glob("*.json"):
    f.unlink()

app = Aplicacion.abrir(tempfile.mkdtemp())
app.usuarios.crear_root("dueno", "clave-segura-1")
app.usuarios.crear("ana", "temporal-123")
app.negocio.set_meta("iva_tasa", "0.16")
app.negocio.set_meta("descuento_efectivo", "0.08")
app.usuarios.logout()

c = TestClient(crear_app(app, intervalo_eventos=0.05), client=("127.0.0.1", 50000))


def guardar(nombre, r):
    assert r.status_code < 500, (nombre, r.text)
    cuerpo = r.json() if "json" in r.headers.get("content-type", "") else {"_texto": r.text[:2000]}
    (DESTINO / f"{nombre}.json").write_text(json.dumps({"status": r.status_code, "cuerpo": cuerpo}, ensure_ascii=False, indent=1), encoding="utf-8")
    return cuerpo


r = c.post("/sesion", json={"usuario": "dueno", "clave": "clave-segura-1"})
login = guardar("login", r)
H = {"Authorization": f"Bearer {login['token']}"}
guardar("login_mal", c.post("/sesion", json={"usuario": "dueno", "clave": "mala-mala-1"}))
guardar("yo", c.get("/yo", headers=H))
g = lambda n, ruta, **kw: guardar(n, c.get(ruta, headers=H, **kw))
p = lambda n, ruta, js=None: guardar(n, c.post(ruta, headers=H, json=js or {}))
u = lambda n, ruta, js: guardar(n, c.put(ruta, headers=H, json=js))

for cod, pr in (("0000", 100.0), ("0001", 200.0), ("0002", 50.5)):
    c.put(f"/precios/{cod}", headers=H, json={"precio": pr})
# producto nuevo sin nota → 409 «nota_requerida» (la app abre el diálogo y repite con la nota)
guardar("nota_requerida", c.put("/inventario/0000", headers=H, json={"existencia": 4, "minimo": 5, "fijar_minimo": True}))
u("inventario_control", "/inventario/0000", {"existencia": 4, "minimo": 5, "fijar_minimo": True, "nota": "Pedido por Juan, caja A del mueble B"})
c.put("/inventario/0001", headers=H, json={"existencia": 10, "minimo": 2, "fijar_minimo": True, "nota": "Estante 3"})
u("nota_fijar", "/inventario/0001/nota", {"nota": "Estante 3, fondo"})
g("materiales", "/catalogo/materiales")
g("subtipos", "/catalogo/subtipos", params={"material": "0"})
g("medidas", "/catalogo/medidas", params={"material": "0", "subtipo": "00"})
g("productos", "/productos", params={"material": "0", "limite": 5})
g("producto", "/productos/0000")
g("buscar_interno", "/buscar", params={"texto": "0001"})
g("buscar_texto", "/buscar", params={"texto": "TRAMO", "limite": 3})
g("buscar_invalido", "/buscar", params={"texto": "zzz!"})
p("precios_propuesta", "/precios/propuesta", {"codigos": ["0000", "0001"], "modo": "pct", "valor": 10})
p("precios_aplicar", "/precios/aplicar", {"cambios": [{"codigo": "0002", "nuevo": 55.0}], "solicitud_id": "contrato-precios-1"})
u("precio_fijar", "/precios/0002", {"precio": 60.0})
p("cotizar", "/cotizaciones/calcular", {"items": [{"codigo": "0000", "cantidad": 2}, {"codigo": "0001", "cantidad": 1}], "pago": "efectivo"})
cid = guardar("cartera_crear", c.post("/carteras/clientes", headers=H, json={"nombre": "Constructora Uno", "rfc": "XAXX010101000", "razon_social": "CONSTRUCTORA UNO",
                                                                         "cp_fiscal": "01000", "regimen_fiscal": "601", "uso_cfdi": "G03"}))["id"]
g("cartera_lista", "/carteras/clientes")
g("cartera_uno", f"/carteras/clientes/{cid}")
c.post("/carteras/proveedores", headers=H, json={"nombre": "Truper Mayoreo", "telefono": "5551234567"})
g("proveedores_lista", "/carteras/proveedores")
g("proveedores_simple", "/proveedores")
p("venta", "/ventas", {"items": [{"codigo": "0000", "cantidad": 1}], "pago": "efectivo", "solicitud_id": "contrato-venta-001"})
p("venta_factura", "/ventas", {"items": [{"codigo": "0001", "cantidad": 2}], "pago": "tarjeta", "factura": True, "cliente_id": cid})
p("venta_error", "/ventas", {"items": [{"codigo": "NOEXISTE", "cantidad": 1}]})
g("ventas_lista", "/ventas")
g("venta_detalle", "/ventas/1")
g("ventas_resumen", "/ventas/resumen")
g("ticket_txt", "/ventas/1/ticket", params={"ancho": 58})
g("inventario_lista", "/inventario")
g("inventario_alertas", "/inventario/alertas")
g("inventario_pedidos", "/inventario/pedidos")
g("inventario_movimientos", "/inventario/0000/movimientos")
p("inventario_ajuste", "/inventario/0001/ajuste", {"delta": -1, "motivo": "merma"})
p("escaneo", "/inventario/escanear", {"codigo": "0002", "solicitud_id": "contrato-escaneo-1", "nota": "Llegó suelto, bodega"})
g("resolver", "/codigos/resolver", params={"texto": "0001"})
oid = p("pedido_crear", "/pedidos", {"lineas": [{"codigo": "0000", "cantidad": 5}, {"codigo": "0001", "cantidad": 3}], "proveedor_id": 1})["id"]
g("pedidos_lista", "/pedidos")
p("recepcion", "/recepciones", {"solicitud_id": "contrato-recepcion-1", "orden_id": oid, "lineas": [{"codigo": "0000", "cantidad": 7}]})
g("pedido_detalle", f"/pedidos/{oid}")
g("recordatorios", "/pedidos/recordatorios")
guardar("externo_nuevo", c.post("/codigos-externos", headers=H, json={"codigo": "7501206600016", "descripcion": "Tubo Truper", "marca": "Truper"}))
g("externos_lista", "/codigos-externos")
g("sat_catalogos", "/sat/catalogos")
g("sat_resumen", "/sat/resumen")
g("sat_clave", "/sat/clave/0000")
g("facturacion_pendiente", "/facturacion/pendiente")
g("negocio", "/negocio")
g("usuarios", "/usuarios")
g("auditoria", "/auditoria", params={"limite": 5})
g("auditoria_verificar", "/auditoria/verificar")

# --- sugerencias de stock: 20 semanas de ventas simuladas del producto 0001 (se siembran directo en la base, con fechas pasadas)
from datetime import datetime, timedelta
_F = "%Y-%m-%d %H:%M:%S"
_hoy = datetime.now()
app.negocio.ejecutar("UPDATE movimientos SET fecha=? WHERE codigo='0001'", ((_hoy - timedelta(days=140)).strftime(_F),))
for _k in range(20):
    _cur = app.negocio.ejecutar("INSERT INTO ventas(fecha, total) VALUES(?,?)", ((_hoy - timedelta(days=3 + 7 * _k)).strftime(_F), 400.0))
    app.negocio.ejecutar("INSERT INTO venta_items(folio, codigo, descripcion, cantidad, precio, subtotal) VALUES(?,?,?,?,?,?)",
                         (_cur.lastrowid, "0001", "x", 2, 200.0, 400.0))
g("sugerencias", "/inventario/sugerencias", params={"solo_cambios": True})
p("sugerencias_aceptar", "/inventario/sugerencias/aceptar", {"codigos": ["0001"]})
print("grabados", len(list(DESTINO.glob('*.json'))), "archivos en", DESTINO)
