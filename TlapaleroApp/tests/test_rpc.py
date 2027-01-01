"""Puerta única /rpc del servidor (la usa el escritorio conectado): lista cerrada, permisos y auditoría del núcleo intactos."""
import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from tests.test_servidor import CLAVE_ANA, entrar, srv  # noqa: F401
from tlapalero.servidor.rutas_rpc import PERMITIDO

A = "0000"


@pytest.fixture
def h(srv):
    return entrar(srv)["h"], entrar(srv, "ana", CLAVE_ANA)["h"]


def llamar(srv, headers, servicio, metodo, *args, sid="", **kwargs):
    return srv.post("/rpc", headers=headers, json={"servicio": servicio, "metodo": metodo, "args": list(args),
                                                   "kwargs": kwargs, "solicitud_id": sid})


def test_exige_sesion(srv):
    assert srv.post("/rpc", json={"servicio": "gestion", "metodo": "resumen"}).status_code == 401


@pytest.mark.parametrize("servicio,metodo", [
    ("intercambio", "exportar"), ("intercambio", "importar"), ("servicio_precios", "importar_csv"),    # leen/escriben archivos del servidor
    ("usuarios", "login"), ("usuarios", "crear_root"), ("usuarios", "restablecer_root_local"),       # la sesión va por /sesion
    ("gestion", "__class__"), ("gestion", "_guardar"), ("app", "cerrar"), ("negocio", "ejecutar"), ("nada", "x"),
])
def test_lo_que_no_esta_en_la_lista_no_existe(srv, h, servicio, metodo):
    assert llamar(srv, h[0], servicio, metodo).status_code == 404


def test_ninguna_operacion_permitida_recibe_rutas_de_archivo():
    import inspect
    from tlapalero.app import Aplicacion
    from tlapalero.paths import resolver_rutas
    import tempfile
    app = Aplicacion.abrir(tempfile.mkdtemp())
    for serv, metodos in PERMITIDO.items():
        for m in metodos:
            f = getattr(getattr(app, serv), m)
            malos = [p for p in inspect.signature(f).parameters if p in ("ruta", "path", "carpeta", "destino", "base")
                     and (serv, m) != ("gestion", "copiar_colores")]      # ahí «destino» es un material, no una ruta
            assert not malos, f"{serv}.{m} recibe una ruta del cliente: {malos}"


def test_toda_operacion_permitida_existe_en_el_nucleo():
    from tlapalero.app import Aplicacion
    import tempfile
    app = Aplicacion.abrir(tempfile.mkdtemp())
    for serv, metodos in PERMITIDO.items():
        for m in metodos:
            assert callable(getattr(getattr(app, serv), m, None)), f"{serv}.{m}"


def test_lecturas_y_escrituras_de_inventario(srv, h):
    root, _ = h
    r = llamar(srv, root, "inventario", "registrar", A, 5, 2)
    assert r.status_code == 200, r.text
    filas = llamar(srv, root, "inventario", "listar").json()["resultado"]
    assert isinstance(filas, list) and any(f["codigo"] == A and f["existencia"] == 5 for f in filas)
    assert llamar(srv, root, "inventario", "existencia", A).json()["resultado"] == 5
    assert llamar(srv, root, "inventario", "ajustar", A, 3, motivo="prueba").status_code == 200
    assert llamar(srv, root, "inventario", "existencia", A).json()["resultado"] == 8
    assert llamar(srv, root, "inventario", "mapa_existencias").json()["resultado"][A] == 8


def test_dataclasses_y_tuplas_llegan_como_json(srv, h):
    root, _ = h
    ok, malo, total = llamar(srv, root, "auditoria", "verificar").json()["resultado"]
    assert ok is True and malo is None and total >= 1
    llamar(srv, root, "inventario", "registrar", A, 1)
    a = llamar(srv, root, "inventario", "fijar_minimo", A, 4).json()["resultado"]
    assert a is None or isinstance(a, dict)


def test_los_permisos_y_la_auditoria_del_nucleo_siguen_valiendo(srv, h):
    root, ana = h
    assert llamar(srv, ana, "usuarios", "crear", "beto", "clave-larga-123").status_code == 403       # solo root
    assert llamar(srv, ana, "auditoria", "listar").status_code == 403
    assert llamar(srv, root, "inventario", "registrar", A, 1).status_code == 200
    reg = llamar(srv, root, "auditoria", "listar", accion="inventario.registrar").json()["resultado"]
    assert reg and reg[0]["usuario"] == "dueno"                                                      # quedó a nombre de quien llamó
    assert llamar(srv, ana, "inventario", "ajustar", A, 1).status_code == 200
    quien = llamar(srv, root, "auditoria", "listar", accion="inventario.ajustar").json()["resultado"]
    assert quien[0]["usuario"] == "ana"


def test_errores_se_traducen_y_argumentos_malos_no_tumban_el_servidor(srv, h):
    root, _ = h
    assert llamar(srv, root, "inventario", "registrar", "ZZZZZZ", 1).status_code == 400
    r = llamar(srv, root, "inventario", "registrar", A)                                                # falta la existencia
    assert r.status_code == 400 and "Argumentos" in r.json()["detail"]
    assert llamar(srv, root, "inventario", "existencia", A, cosa_rara=1).status_code == 400
    assert srv.post("/rpc", headers=root, json={"servicio": "inventario", "metodo": "existencia", "kwargs": {"_x": 1}}).status_code == 400


def test_la_misma_solicitud_no_repite_el_efecto(srv, h):
    root, _ = h
    llamar(srv, root, "inventario", "registrar", A, 10)
    a = llamar(srv, root, "inventario", "ajustar", A, 5, sid="ajuste-0001-xx").json()
    b = llamar(srv, root, "inventario", "ajustar", A, 5, sid="ajuste-0001-xx").json()
    assert a["repetida"] is False and b["repetida"] is True
    assert llamar(srv, root, "inventario", "existencia", A).json()["resultado"] == 15


def test_gestion_y_precios_por_rpc(srv, h):
    root, _ = h
    mats = llamar(srv, root, "gestion", "listar_materiales").json()["resultado"]
    assert mats and "clave" in mats[0]
    assert llamar(srv, root, "servicio_precios", "establecer", A, 123.5).status_code == 200
    assert srv.app_.catalogo.obtener_precio(A) == 123.5
    assert llamar(srv, root, "servicio_precios", "deshacer").json()["resultado"] >= 0


def test_desde_la_red_privada_no_se_permite_rpc(app):
    from fastapi.testclient import TestClient
    from tlapalero.servidor.web import crear_app
    from tests.test_servidor import CLAVE
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.logout()
    with TestClient(crear_app(app, intervalo_eventos=0.02, modo="red-privada"), client=("100.101.102.103", 40000)) as c:
        tok = c.post("/sesion", json={"usuario": "dueno", "clave": CLAVE}).json()["token"]
        r = c.post("/rpc", headers={"Authorization": f"Bearer {tok}"}, json={"servicio": "gestion", "metodo": "resumen"})
        assert r.status_code == 403


def test_copia_de_la_base_para_el_escritorio(srv, h):
    root, ana = h
    v0 = srv.get("/sync/base/version", headers=ana).json()["version"]
    base = srv.get("/sync/base", headers=ana).json()
    assert base["version"] == v0 and base["config"]["dic_categoria"] and isinstance(base["precios"], list)
    assert srv.get("/sync/base/version").status_code == 401
    llamar(srv, root, "servicio_precios", "establecer", A, 77.0)
    v1 = srv.get("/sync/base/version", headers=ana).json()["version"]
    assert v1 != v0
    assert [A, 77.0] in srv.get("/sync/base", headers=ana).json()["precios"]
    assert llamar(srv, root, "gestion", "set_prefijo", "2031").status_code == 200
    assert srv.get("/sync/base/version", headers=ana).json()["version"] != v1                 # un cambio de configuración también cambia la versión
