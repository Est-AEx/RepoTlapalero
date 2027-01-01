"""Robustez del servidor: sesiones que sobreviven al reinicio, memoria de arranque, revisión al encender e iniciador."""
import json
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from fastapi.testclient import TestClient

from tlapalero.servidor import estado, iniciar
from tlapalero.servidor.web import Sesiones, crear_app

CLAVE = "clave-segura-1"


@pytest.fixture
def con_root(app):
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.logout()
    return app


def test_la_sesion_sobrevive_a_reiniciar_el_servidor(con_root):
    app = con_root
    with TestClient(crear_app(app, intervalo_eventos=0.02), client=("127.0.0.1", 50000)) as c:
        token = c.post("/sesion", json={"usuario": "dueno", "clave": CLAVE}).json()["token"]
    # «apagón»: se crea un servidor nuevo sobre la misma base; el token anterior debe seguir sirviendo
    with TestClient(crear_app(app, intervalo_eventos=0.02), client=("127.0.0.1", 50000)) as c2:
        r = c2.get("/yo", headers={"Authorization": f"Bearer {token}"})
        assert r.status_code == 200 and r.json()["usuario"] == "dueno"
        assert c2.app.state.sesiones.recuperadas >= 1
        assert c2.delete("/sesion", headers={"Authorization": f"Bearer {token}"}).status_code in (200, 204)
    with TestClient(crear_app(app, intervalo_eventos=0.02), client=("127.0.0.1", 50000)) as c3:
        assert c3.get("/yo", headers={"Authorization": f"Bearer {token}"}).status_code == 401      # cerrada de verdad


def test_en_la_base_solo_queda_el_hash_del_token(con_root):
    app = con_root
    with TestClient(crear_app(app, intervalo_eventos=0.02), client=("127.0.0.1", 50000)) as c:
        token = c.post("/sesion", json={"usuario": "dueno", "clave": CLAVE}).json()["token"]
        filas = app.negocio.consultar("SELECT * FROM sesiones_servidor")
        assert len(filas) == 1 and token not in json.dumps([dict(f) for f in filas])


def test_sesion_vencida_o_usuario_desactivado_no_se_recupera(con_root):
    app = con_root
    app.usuarios.login("dueno", CLAVE)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    s = Sesiones(app, ttl=3600)
    ana = app.negocio.uno("SELECT id FROM usuarios WHERE usuario='ana'")["id"]
    from tlapalero.core.usuarios import Sesion
    t_viejo = s.crear(Sesion(ana, "ana", "usuario", "x"))
    app.negocio.ejecutar("UPDATE sesiones_servidor SET expira=? ", (time.time() - 5,))
    assert Sesiones(app).obtener(t_viejo) is None
    t = s.crear(Sesion(ana, "ana", "usuario", "x"))
    app.negocio.ejecutar("UPDATE usuarios SET activo=0 WHERE id=?", (ana,))
    assert Sesiones(app).obtener(t) is None


def test_estado_recuerda_como_arranco_y_detecta_apagon(tmp_path):
    assert estado.registrar_inicio(tmp_path, modo="local", escuchar="192.168.1.50", puerto=8765, red_privada="100.64.0.0/10", version="v") == {}
    ahora = estado.leer(tmp_path)
    assert ahora["cierre_limpio"] is False and ahora["escuchar"] == "192.168.1.50" and ahora["arranques"] == 1
    previo = estado.registrar_inicio(tmp_path, modo="red-privada", escuchar="0.0.0.0", puerto=8765, red_privada="100.64.0.0/10", version="v")
    assert previo["cierre_limpio"] is False                     # el anterior nunca se cerró: hubo apagón
    estado.registrar_cierre(tmp_path)
    assert estado.leer(tmp_path)["cierre_limpio"] is True and estado.leer(tmp_path)["arranques"] == 2


def test_archivo_de_estado_danado_no_tumba_el_arranque(tmp_path):
    (tmp_path / estado.ARCHIVO).write_text("{no es json", encoding="utf-8")
    assert estado.leer(tmp_path) == {}


def test_revision_al_encender_avisa_del_apagon_y_respalda(con_root, tmp_path):
    previo = {"cierre_limpio": False, "ultimo_inicio_epoch": time.time() - 100}
    res = estado.revision_de_arranque(con_root, previo, tmp_path / "resp")
    textos = " | ".join(m for _, m in res)
    assert "NO se cerró limpiamente" in textos and "Base de datos íntegra" in textos and "Respaldo de seguridad creado" in textos
    assert not [1 for n, _ in res if n == "error"]
    assert len(list((tmp_path / "resp").glob("*.zip"))) == 1
    # una segunda revisión, con cierre limpio y respaldo reciente, no vuelve a respaldar
    res2 = estado.revision_de_arranque(con_root, {"cierre_limpio": True}, tmp_path / "resp")
    assert not any("Respaldo de seguridad" in m for _, m in res2)


def test_revision_detecta_reloj_atrasado(con_root):
    res = estado.revision_de_arranque(con_root, {"cierre_limpio": True, "ultimo_inicio_epoch": time.time() + 86400}, None)
    assert any("reloj" in m for n, m in res)


def respuestas(*r):
    it = iter(r)
    return lambda _="": next(it)


def test_iniciador_igual_que_la_ultima_vez(tmp_path):
    previo = {"modo": "red-privada", "escuchar": "0.0.0.0", "puerto": 8765, "red_privada": "10.8.0.0/24", "cierre_limpio": True}
    e = iniciar.elegir(previo, respuestas(""), lambda *a: None, ip="192.168.1.50")        # Enter = opción 1
    assert e == {"modo": "red-privada", "escuchar": "0.0.0.0", "puerto": 8765, "red_privada": "10.8.0.0/24"}


def test_iniciador_elegir_de_nuevo_y_validar_la_vpn(tmp_path):
    previo = {"modo": "red-privada", "escuchar": "0.0.0.0", "puerto": 9000, "red_privada": "10.8.0.0/24"}
    e = iniciar.elegir(previo, respuestas("2", "1", "192.168.1.50"), lambda *a: None, ip="192.168.1.7")
    assert e == {"modo": "local", "escuchar": "192.168.1.50", "puerto": 9000, "red_privada": "10.8.0.0/24"}
    e = iniciar.elegir(previo, respuestas("2", "2", "basura", "100.64.0.0/10"), lambda *a: None, ip="1.1.1.1")
    assert e["modo"] == "red-privada" and e["escuchar"] == "0.0.0.0" and e["red_privada"] == "100.64.0.0/10"


def test_iniciador_primera_vez_y_cancelar():
    e = iniciar.elegir({}, respuestas("", ""), lambda *a: None, ip="192.168.1.50")
    assert e["modo"] == "local" and e["escuchar"] == "192.168.1.50"
    assert iniciar.elegir({"modo": "local"}, respuestas("3"), lambda *a: None) is None


def test_iniciador_escribe_el_archivo_de_arranque(tmp_path):
    env = tmp_path / "arranque.env"
    datos = tmp_path / "datos"
    estado.registrar_inicio(datos, modo="local", escuchar="192.168.1.50", puerto=8765, red_privada="100.64.0.0/10", version="v")
    estado.registrar_cierre(datos)
    assert iniciar.main(["--datos", str(datos), "--env", str(env), "--sin-servicio", "--igual"], respuestas(), lambda *a: None) == 0
    d = iniciar.leer_env(env)
    assert d["TLAPALERO_MODO"] == "local" and d["TLAPALERO_ESCUCHAR"] == "192.168.1.50" and d["TLAPALERO_PUERTO"] == "8765"
    assert (env.stat().st_mode & 0o777) == 0o640


def test_iniciador_no_propone_127_0_0_1_como_direccion_del_local():
    previo = {"modo": "local", "escuchar": "127.0.0.1", "puerto": 8765, "red_privada": "100.64.0.0/10", "cierre_limpio": True}
    assert iniciar.elegir(previo, respuestas(""), lambda *a: None, ip="192.168.1.4")["escuchar"] == "192.168.1.4"      # «igual» corrige
    e = iniciar.elegir(previo, respuestas("2", "1", ""), lambda *a: None, ip="192.168.1.4")                          # Enter acepta la IP real
    assert e["escuchar"] == "192.168.1.4"
