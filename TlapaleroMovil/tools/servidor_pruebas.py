"""Levanta un servidor TlapOS REAL (uvicorn) con datos de ejemplo, para las pruebas de pantallas de la app Android.

Uso:  python tools/servidor_pruebas.py [puerto]     → imprime «LISTO http://127.0.0.1:PUERTO» y se queda sirviendo.
Datos: usuario root «dueno» / «clave-segura-1»; precios en 0000-0002; inventario 0000 (3, mínimo 5) y 0001 (10);
un proveedor, el pedido #1 abierto (5 de 0000 y 3 de 0001) y un cliente con datos fiscales."""
import pathlib
import sys
import tempfile
import threading
import time

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "TlapaleroApp"))
import uvicorn  # noqa: E402

from tlapalero.app import Aplicacion  # noqa: E402
from tlapalero.servidor.web import crear_app  # noqa: E402

puerto = int(sys.argv[1]) if len(sys.argv) > 1 else 8765
app = Aplicacion.abrir(tempfile.mkdtemp())
app.usuarios.crear_root("dueno", "clave-segura-1")
app.usuarios.crear("ana", "temporal-123")
app.negocio.set_meta("iva_tasa", "0.16")
app.negocio.set_meta("descuento_efectivo", "0.08")
s = app.usuarios.login("dueno", "clave-segura-1")
with app.como(s):
    for cod, pr in (("0000", 100.0), ("0001", 200.0), ("0002", 50.5)):
        app.servicio_precios.store.set(cod, pr, "ejemplo")
    app.inventario.registrar("0000", 3, 5, "alta de ejemplo")
    app.inventario.registrar("0001", 10, 2, "alta de ejemplo")
    pid = app.proveedores.crear(nombre="Truper Mayoreo", telefono="5551234567")
    app.recepciones.crear_orden([("0000", 5), ("0001", 3)], pid, "pedido de ejemplo")
    app.clientes.crear(nombre="Constructora Uno", rfc="XAXX010101000", razon_social="CONSTRUCTORA UNO", regimen_fiscal="601", uso_cfdi="G03", cp_fiscal="01000")
app.usuarios.logout()
config = uvicorn.Config(crear_app(app, intervalo_eventos=0.2), host="127.0.0.1", port=puerto, log_level="warning")
servidor = uvicorn.Server(config)
threading.Thread(target=servidor.run, daemon=True).start()
while not servidor.started:
    time.sleep(0.1)
print(f"LISTO http://127.0.0.1:{puerto}", flush=True)
while True:
    time.sleep(3600)
