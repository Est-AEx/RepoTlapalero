import threading
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from tlapalero.servidor import web
from tlapalero.servidor.web import comprobar_arranque, crear_app

CLAVE, CLAVE_ANA = "clave-segura-1", "ana-clave-nueva"


@pytest.fixture
def srv(app):
    """Servidor con root «dueno» y usuario «ana» ya activos (la sesión global del programa queda sin iniciar)."""
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    app.usuarios.login("ana", "temporal-123")
    app.usuarios.cambiar_clave("temporal-123", CLAVE_ANA)
    app.usuarios.logout()
    with TestClient(crear_app(app, intervalo_eventos=0.02), client=("127.0.0.1", 50000)) as c:
        c.app_ = app
        yield c


def entrar(c, usuario="dueno", clave=CLAVE) -> dict:
    r = c.post("/sesion", json={"usuario": usuario, "clave": clave})
    assert r.status_code == 200, r.text
    d = r.json()
    d["h"] = {"Authorization": f"Bearer {d['token']}"}
    return d


def test_salud_es_publica_y_minima(srv):
    d = srv.get("/salud").json()
    assert d["estado"] == "ok" and set(d) == {"estado", "version", "hora_utc"}


def test_todo_lo_demas_exige_sesion(srv):
    for metodo, ruta in (("get", "/yo"), ("get", "/cambios"), ("get", "/estado"), ("delete", "/sesion")):
        assert getattr(srv, metodo)(ruta).status_code == 401, ruta
    assert srv.get("/yo", headers={"Authorization": "Bearer inventado"}).status_code == 401


def test_login_correcto_e_incorrecto(srv):
    malo = srv.post("/sesion", json={"usuario": "dueno", "clave": "mala-mala-1"})
    inexistente = srv.post("/sesion", json={"usuario": "fantasma", "clave": "mala-mala-1"})
    assert malo.status_code == inexistente.status_code == 401 and malo.json() == inexistente.json()     # no revela si existe
    d = entrar(srv)
    assert d["rol"] == "root" and d["ultimo_cambio"] > 0 and not d["clave_provisional"]
    assert srv.get("/yo", headers=d["h"]).json()["usuario"] == "dueno"


def test_la_cuenta_se_bloquea_y_tambien_por_el_servidor(srv):
    for _ in range(5):
        assert srv.post("/sesion", json={"usuario": "ana", "clave": "xxxxxxxx-1"}).status_code == 401
    r = srv.post("/sesion", json={"usuario": "ana", "clave": CLAVE_ANA})
    assert r.status_code == 401 and "bloqueada" in r.json()["detail"]


def test_limite_de_intentos_por_direccion(srv):
    for i in range(web.INTENTOS_POR_DIRECCION):
        assert srv.post("/sesion", json={"usuario": f"nadie{i}", "clave": "mala-mala-1"}).status_code == 401
    assert srv.post("/sesion", json={"usuario": "dueno", "clave": CLAVE}).status_code == 429


def test_dos_usuarios_a_la_vez_no_se_mezclan_y_la_sesion_global_no_se_toca(srv):
    app = srv.app_
    root, ana = entrar(srv), entrar(srv, "ana", CLAVE_ANA)
    assert srv.get("/yo", headers=root["h"]).json()["usuario"] == "dueno"
    assert srv.get("/yo", headers=ana["h"]).json()["usuario"] == "ana"
    assert app.sesion is None                                      # nada se filtró a la sesión global del programa
    assert srv.get("/estado", headers=root["h"]).status_code == 200
    assert srv.get("/estado", headers=ana["h"]).status_code == 403


def test_muchas_personas_entrando_a_la_vez(srv):
    resultados, errores = {}, []

    def persona(n):
        usuario, clave = ("dueno", CLAVE) if n % 2 == 0 else ("ana", CLAVE_ANA)
        try:
            with TestClient(srv.app, client=("127.0.0.1", 50000)) as c:
                d = entrar(c, usuario, clave)
                for _ in range(5):
                    assert c.get("/yo", headers=d["h"]).json()["usuario"] == usuario
                resultados[n] = usuario
        except Exception as e:  # noqa: BLE001
            errores.append(repr(e))
    hilos = [threading.Thread(target=persona, args=(i,)) for i in range(8)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert not errores and len(resultados) == 8 and srv.app_.sesion is None


def test_cerrar_sesion_revoca_el_token(srv):
    d = entrar(srv)
    assert srv.delete("/sesion", headers=d["h"]).status_code == 200
    assert srv.get("/yo", headers=d["h"]).status_code == 401
    app = srv.app_
    with app.como(app.usuarios.login("dueno", CLAVE)):
        assert app.auditoria.listar(accion="auth.logout")


def test_desactivar_a_un_usuario_cierra_su_sesion_al_instante(srv):
    app = srv.app_
    ana, root = entrar(srv, "ana", CLAVE_ANA), entrar(srv)
    assert srv.get("/yo", headers=ana["h"]).status_code == 200
    with app.como(app.usuarios.login("dueno", CLAVE)):                   # el root desactiva a ana
        ana_id = next(u["id"] for u in app.usuarios.listar() if u["usuario"] == "ana")
        app.usuarios.activar(ana_id, False)
    assert srv.get("/yo", headers=ana["h"]).status_code == 401
    assert srv.get("/yo", headers=root["h"]).status_code == 200


def test_el_token_vence(srv):
    srv.app.state.sesiones.ttl = -1
    d = entrar(srv)
    assert srv.get("/yo", headers=d["h"]).status_code == 401


def test_cambiar_clave_por_el_servidor(srv):
    app = srv.app_
    with app.como(app.usuarios.login("dueno", CLAVE)):
        app.usuarios.crear("beto", "temporal-123")
    beto = entrar(srv, "beto", "temporal-123")
    assert beto["debe_cambiar_clave"]
    assert srv.post("/sesion/clave", headers=beto["h"], json={"actual": "equivocada", "nueva": "beto-clave-1"}).status_code == 400
    r = srv.post("/sesion/clave", headers=beto["h"], json={"actual": "temporal-123", "nueva": "beto-clave-1"})
    assert r.status_code == 200 and r.json()["debe_cambiar_clave"] is False
    entrar(srv, "beto", "beto-clave-1")


def test_cambios_para_ponerse_al_dia(srv):
    app = srv.app_
    d = entrar(srv, "ana", CLAVE_ANA)
    base = srv.get("/cambios", headers=d["h"]).json()["hasta"]
    with app.como(app.usuarios.login("ana", CLAVE_ANA)):
        app.inventario.registrar("0000", 5)
        app.inventario.ajustar("0000", -2)
        app.clientes.crear(nombre="Ana")
    r = srv.get(f"/cambios?desde={base}", headers=d["h"]).json()
    acciones = [e["accion"] for e in r["eventos"]]
    assert acciones == ["inventario.registrar", "inventario.ajustar", "clientes.crear"] and r["completo"]      # sin auth.login
    assert set(r["eventos"][0]) == {"id", "fecha_utc", "usuario", "accion", "entidad", "entidad_id"}     # sin antes/después
    parcial = srv.get(f"/cambios?desde={base}&limite=3", headers=d["h"]).json()          # la página incluye el auth.login oculto
    assert len(parcial["eventos"]) == 2 and not parcial["completo"]
    resto = srv.get(f"/cambios?desde={parcial['hasta']}", headers=d["h"]).json()
    assert [e["accion"] for e in resto["eventos"]] == ["clientes.crear"] and resto["completo"]
    assert srv.get(f"/cambios?desde={r['hasta']}", headers=d["h"]).json()["eventos"] == []


# --------------------------------------------------------------- tiempo real
def test_canal_en_vivo_entrega_atrasados_y_nuevos(srv):
    app = srv.app_
    d = entrar(srv, "ana", CLAVE_ANA)
    base = d["ultimo_cambio"]
    with app.como(app.usuarios.login("ana", CLAVE_ANA)):
        app.inventario.registrar("0000", 5)                                         # ocurre ANTES de conectarse
    with srv.websocket_connect("/eventos") as ws:
        ws.send_json({"token": d["token"], "desde": base})
        atrasado = ws.receive_json()
        assert atrasado["tipo"] == "cambios" and atrasado["eventos"][0]["accion"] == "inventario.registrar"

        def otro_usuario():                                                           # alguien más cambia algo en vivo
            time.sleep(0.15)
            with app.como(app.usuarios.login("dueno", CLAVE)):
                app.clientes.crear(nombre="En vivo")
        h = threading.Thread(target=otro_usuario)
        h.start()
        nuevo = ws.receive_json()
        h.join()
        assert nuevo["tipo"] == "cambios" and nuevo["eventos"][0]["accion"] == "clientes.crear" and nuevo["eventos"][0]["usuario"] == "dueno"


def test_canal_en_vivo_rechaza_token_malo(srv):
    with srv.websocket_connect("/eventos") as ws:
        ws.send_json({"token": "inventado", "desde": 0})
        assert ws.receive_json()["tipo"] == "error"


def test_canal_en_vivo_manda_latidos(srv, monkeypatch):
    monkeypatch.setattr(web, "LATIDO", 0.1)
    d = entrar(srv)
    with srv.websocket_connect("/eventos") as ws:
        ws.send_json({"token": d["token"], "desde": d["ultimo_cambio"]})
        m = ws.receive_json()
        assert m["tipo"] == "latido" and m["hasta"] == d["ultimo_cambio"]


def test_canal_en_vivo_avisa_si_la_sesion_vence(srv):
    d = entrar(srv, "ana", CLAVE_ANA)
    with srv.websocket_connect("/eventos") as ws:
        ws.send_json({"token": d["token"], "desde": d["ultimo_cambio"]})
        srv.delete("/sesion", headers=d["h"])
        assert ws.receive_json()["tipo"] == "sesion_vencida"


# ------------------------------------------------------------ protecciones de arranque
def test_arranque_en_la_propia_maquina_siempre_se_permite(app):
    assert comprobar_arranque(app, "127.0.0.1") == [] and comprobar_arranque(app, "localhost") == []


def test_no_se_abre_a_la_red_sin_usuarios(app):
    assert any("no hay usuarios" in p.lower() for p in comprobar_arranque(app, "100.64.0.1"))


def test_no_se_abre_a_la_red_con_clave_provisional(app):
    app.usuarios.sembrar_root_provisional()
    assert any("PROVISIONAL" in p for p in comprobar_arranque(app, "100.64.0.1"))
    app.usuarios.login("root", "12345")
    app.usuarios.cambiar_clave("12345", "definitiva-clave-1")
    assert comprobar_arranque(app, "100.64.0.1") == []


def test_todas_las_interfaces_exigen_confirmacion(app):
    app.usuarios.crear_root("dueno", CLAVE)
    assert any("TODAS las interfaces" in p for p in comprobar_arranque(app, "0.0.0.0"))
    assert comprobar_arranque(app, "0.0.0.0", permitir_todas=True) == []


def test_el_comando_se_niega_a_arrancar_con_problemas(tmp_path, capsys):
    from tlapalero.servidor.__main__ import main
    assert main(["--datos", str(tmp_path / "d"), "--escuchar", "100.64.0.1"]) == 2
    assert "NO arranca" in capsys.readouterr().err


def test_los_accesos_y_usuarios_no_aparecen_en_el_aviso_de_cambios_pero_el_puntero_avanza(srv):
    app = srv.app_
    d = entrar(srv, "ana", CLAVE_ANA)
    base = srv.get("/cambios", headers=d["h"]).json()["hasta"]
    entrar(srv)                                                       # otro inicio de sesión: solo ruido
    r = srv.get(f"/cambios?desde={base}", headers=d["h"]).json()
    assert r["eventos"] == [] and r["hasta"] > base                   # no hay nada visible, pero ya se revisó hasta aquí


# ------------------------------------------------------- escaneo de inventario desde el celular
EAN13 = "5901234123457"


def _escaneo(c, d, codigo, sid, cantidad=1):
    return c.post("/inventario/escanear", headers=d["h"], json={"codigo": codigo, "solicitud_id": sid, "cantidad": cantidad})


def test_escanear_exige_sesion(srv):
    assert srv.post("/inventario/escanear", json={"codigo": "0000", "solicitud_id": "abcdefgh1"}).status_code == 401
    assert srv.get("/codigos/resolver?texto=0000").status_code == 401


def test_cada_escaneo_suma_uno_y_un_reintento_no_suma_dos_veces(srv):
    app = srv.app_
    with app.como(app.usuarios.login("dueno", CLAVE)):
        app.codigos_externos.agregar(EAN13, "Codo 90°", "Nacobre", codigo_interno="4044")
    d = entrar(srv, "ana", CLAVE_ANA)
    r1 = _escaneo(srv, d, EAN13, "movil-0001").json()
    assert r1["ok"] and r1["nuevo"] and r1["despues"] == 1 and r1["codigo"] == "4044" and not r1["repetida"]
    r2 = _escaneo(srv, d, EAN13, "movil-0002").json()
    assert r2["despues"] == 2
    reintento = _escaneo(srv, d, EAN13, "movil-0002").json()              # la respuesta se perdió y el celular reintenta
    assert reintento["repetida"] and reintento["despues"] == 2
    assert app.inventario.existencia("4044") == 2                           # NO 3
    with app.como(app.usuarios.login("dueno", CLAVE)):
        assert len([f for f in app.auditoria.listar(limite=300) if f["accion"] == "inventario.escaneo"]) == 2
        assert all(f["usuario"] == "ana" for f in app.auditoria.listar(accion="inventario.escaneo"))


def test_escaneos_de_codigos_que_no_se_reconocen_no_cambian_nada(srv):
    d = entrar(srv, "ana", CLAVE_ANA)
    for i, codigo in enumerate((EAN13, "5901234123458", "no es nada")):
        r = _escaneo(srv, d, codigo, f"movil-x{i:04d}")
        assert r.status_code == 200 and r.json()["ok"] is False and r.json()["motivo"] in ("desconocido", "invalido")
    assert srv.app_.inventario.mapa_existencias() == {}


def test_escaneo_valida_la_solicitud_y_la_cantidad(srv):
    d = entrar(srv, "ana", CLAVE_ANA)
    assert _escaneo(srv, d, "0000", "corta").status_code == 422
    assert _escaneo(srv, d, "0000", "con espacios raros!!").status_code == 422
    assert _escaneo(srv, d, "0000", "movil-0009", cantidad=0).status_code == 400


def test_una_solicitud_no_se_puede_reusar_por_otro_usuario(srv):
    a, b = entrar(srv, "ana", CLAVE_ANA), entrar(srv)
    assert _escaneo(srv, a, "0000", "movil-0100").status_code == 200
    assert _escaneo(srv, b, "0000", "movil-0100").status_code == 409


def test_veinte_celulares_escaneando_el_mismo_producto_no_pierden_cuentas(srv):
    app = srv.app_
    errores = []

    def celular(n):
        try:
            with TestClient(srv.app, client=("127.0.0.1", 50000)) as c:
                d = entrar(c, "ana", CLAVE_ANA)
                for k in range(3):
                    r = _escaneo(c, d, "0000", f"cel{n:02d}-lectura{k}")
                    assert r.status_code == 200 and r.json()["ok"], r.text
                _escaneo(c, d, "0000", f"cel{n:02d}-lectura2")                  # reintento de la última: no debe contar
        except Exception as e:  # noqa: BLE001
            errores.append(repr(e))
    hilos = [threading.Thread(target=celular, args=(i,)) for i in range(20)]
    [h.start() for h in hilos]
    [h.join() for h in hilos]
    assert not errores
    assert app.inventario.existencia("0000") == 60                              # 20 celulares × 3 lecturas, sin perder ni duplicar


def test_resolver_un_codigo_sin_cambiar_nada(srv):
    app = srv.app_
    with app.como(app.usuarios.login("dueno", CLAVE)):
        app.codigos_externos.agregar(EAN13, "Codo", "X", codigo_interno="4044")
    d = entrar(srv, "ana", CLAVE_ANA)
    r = srv.get(f"/codigos/resolver?texto={EAN13}", headers=d["h"]).json()
    assert r["reconocido"] and r["codigo"] == "4044" and r["tipo"] == "externo"
    assert srv.get("/codigos/resolver?texto=0000", headers=d["h"]).json()["tipo"] == "interno"
    assert srv.get("/codigos/resolver?texto=nada", headers=d["h"]).json()["reconocido"] is False
    assert app.inventario.mapa_existencias() == {}


# ------------------------------------------------------- pedidos e ingreso con cotejo
def test_pedido_y_recepcion_por_la_api_con_faltante_y_reintento(srv):
    d = entrar(srv, "ana", CLAVE_ANA)
    h = d["h"]
    app = srv.app_
    with app.como(app.usuarios.login("ana", CLAVE_ANA)):
        app.inventario.registrar("0000", 0, 2)
        app.inventario.registrar("0001", 0, 2)
        pid = app.proveedores.crear(nombre="Fabricante X")
    assert any(p["id"] == pid for p in srv.get("/proveedores", headers=h).json())
    o = srv.post("/pedidos", headers=h, json={"lineas": [{"codigo": "0000", "cantidad": 5}, {"codigo": "0001", "cantidad": 3}],
                                               "proveedor_id": pid}).json()
    cuerpo = {"solicitud_id": "recep-0001-abcd", "orden_id": o["id"], "lineas": [{"codigo": "0000", "cantidad": 6}]}
    r1 = srv.post("/recepciones", headers=h, json=cuerpo).json()
    assert r1["repetida"] is False and r1["completa"] is False and r1["faltantes"][0]["codigo"] == "0001"
    assert r1["de_mas"][0]["de_mas"] == 1
    r2 = srv.post("/recepciones", headers=h, json=cuerpo).json()              # reintento por mala señal: NO suma otra vez
    assert r2["repetida"] is True and srv.app_.inventario.existencia("0000") == 6
    rec = srv.get("/pedidos/recordatorios", headers=h).json()
    assert rec and rec[0]["proveedor"] == "Fabricante X"
    det = srv.get(f"/pedidos/{o['id']}", headers=h).json()
    assert det["etiqueta"] == "FALTÓ MATERIAL" and any(x["tipo"] == "excedente" for x in det["log"])
    srv.post("/recepciones", headers=h, json={"solicitud_id": "recep-0002-abcd", "orden_id": o["id"],
                                              "lineas": [{"codigo": "0001", "cantidad": 3}]})
    assert srv.get(f"/pedidos/{o['id']}", headers=h).json()["etiqueta"] == "Completo"


def test_recepcion_sin_pedido_y_errores_de_la_api(srv):
    h = entrar(srv, "ana", CLAVE_ANA)["h"]
    ok = srv.post("/recepciones", headers=h, json={"solicitud_id": "libre-0001-ab", "lineas": [{"codigo": "0000", "cantidad": 4}]})
    assert ok.status_code == 200 and srv.app_.inventario.existencia("0000") == 4
    assert srv.post("/recepciones", headers=h, json={"solicitud_id": "libre-0002-ab", "lineas": [{"codigo": "basura!", "cantidad": 1}]}).status_code == 400
    assert srv.post("/recepciones", headers=h, json={"solicitud_id": "x", "lineas": []}).status_code == 422
    assert srv.get("/pedidos/9999", headers=h).status_code == 404
    assert srv.get("/pedidos").status_code == 401
