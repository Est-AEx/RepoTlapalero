"""Modo del servidor: «local» (solo la red del negocio) o «red-privada» (además la VPN, pero sin ventas)."""
import pytest
from fastapi.testclient import TestClient

from tlapalero.servidor.web import comprobar_arranque, crear_app, origen_de, redes_privadas, remoto_puede

CLAVE = "clave-segura-1"
VPN = redes_privadas("100.64.0.0/10")


def test_origen_por_direccion():
    assert origen_de("127.0.0.1", VPN) == "local"
    assert origen_de("192.168.1.20", VPN) == "local"
    assert origen_de("10.0.0.7", VPN) == "local"
    assert origen_de("100.101.102.103", VPN) == "remoto"
    assert origen_de("::ffff:100.64.0.9", VPN) == "remoto"
    assert origen_de("8.8.8.8", VPN) == "fuera"
    assert origen_de("testclient", VPN) == "fuera"
    # con WireGuard la VPN suele ser un rango «privado»: la red de la VPN gana sobre «red local»
    assert origen_de("10.8.0.5", redes_privadas("10.8.0.0/24")) == "remoto"
    assert origen_de("10.0.0.5", redes_privadas("10.8.0.0/24")) == "local"
    with pytest.raises(ValueError):
        redes_privadas("no-es-una-red")


def test_lista_de_lo_que_se_puede_escribir_desde_la_vpn():
    for ok in (("POST", "/cotizaciones/calcular"), ("POST", "/cotizaciones/pdf"), ("POST", "/inventario/escanear"), ("PUT", "/inventario/0000"),
               ("POST", "/inventario/0000/ajuste"), ("POST", "/recepciones"), ("POST", "/pedidos"), ("POST", "/sesion"), ("DELETE", "/sesion"),
               ("POST", "/sesion/clave"), ("GET", "/ventas"), ("GET", "/productos")):
        assert remoto_puede(*ok), ok
    for no in (("POST", "/ventas"), ("POST", "/ventas/1/cancelar"), ("PUT", "/precios/0000"), ("POST", "/precios/aplicar"),
               ("POST", "/usuarios"), ("PUT", "/negocio"), ("POST", "/facturacion/exportar"), ("POST", "/carteras/clientes"), ("PUT", "/sat/ajustes")):
        assert not remoto_puede(*no), no


@pytest.fixture
def servidor(app):
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.logout()
    app.negocio.set_meta("iva_tasa", "0.16")
    app.negocio.set_meta("descuento_efectivo", "0.08")
    return app


def cliente(app, ip, modo):
    return TestClient(crear_app(app, intervalo_eventos=0.02, modo=modo), client=(ip, 40000))


def entrar(c):
    d = c.post("/sesion", json={"usuario": "dueno", "clave": CLAVE}).json()
    return {"Authorization": f"Bearer {d['token']}"}


def test_modo_local_solo_atiende_la_red_del_negocio(servidor):
    with cliente(servidor, "192.168.1.30", "local") as c:
        h = entrar(c)
        d = c.get("/yo", headers=h).json()
        assert d["origen"] == "local" and d["modo"] == "local" and d["puede_vender"] is True
    with cliente(servidor, "100.90.1.2", "local") as c:                       # llega por la VPN
        r = c.post("/sesion", json={"usuario": "dueno", "clave": CLAVE})
        assert r.status_code == 403 and "modo local" in r.json()["detail"]
        assert c.get("/salud").status_code == 403
    with cliente(servidor, "8.8.4.4", "local") as c:                          # internet
        assert c.get("/salud").status_code == 403


def test_modo_red_privada_la_vpn_cotiza_y_mueve_inventario_pero_no_vende(servidor):
    with cliente(servidor, "192.168.1.30", "red-privada") as local:
        h_local = entrar(local)
        assert local.put("/precios/0000", headers=h_local, json={"precio": 100.0}).status_code == 200
        assert local.put("/inventario/0000", headers=h_local, json={"existencia": 10}).status_code == 200
        venta = {"items": [{"codigo": "0000", "cantidad": 1}], "pago": "efectivo", "solicitud_id": "venta-local-0001"}
        assert local.post("/ventas", headers=h_local, json=venta).status_code == 200
    with cliente(servidor, "100.90.1.2", "red-privada") as vpn:
        h = entrar(vpn)
        d = vpn.get("/yo", headers=h).json()
        assert d["origen"] == "remoto" and d["puede_vender"] is False
        # sí: consultar, cotizar y mover inventario
        assert vpn.get("/productos/0000", headers=h).status_code == 200
        assert vpn.post("/cotizaciones/calcular", headers=h, json={"items": [{"codigo": "0000", "cantidad": 2}]}).status_code == 200
        assert vpn.post("/inventario/0000/ajuste", headers=h, json={"delta": 2, "motivo": "conteo", "solicitud_id": "ajuste-vpn-0001"}).status_code == 200
        assert vpn.post("/inventario/escanear", headers=h, json={"codigo": "0000", "solicitud_id": "escaneo-vpn-0001"}).status_code in (200, 400)
        # no: vender, cancelar, precios, usuarios, negocio
        assert vpn.post("/ventas", headers=h, json={**venta, "solicitud_id": "venta-vpn-0001"}).status_code == 403
        assert vpn.post("/ventas/1/cancelar", headers=h, json={"motivo": "x"}).status_code == 403
        assert vpn.put("/precios/0000", headers=h, json={"precio": 1.0}).status_code == 403
        assert vpn.post("/usuarios", headers=h, json={"usuario": "x", "clave": "abcdef"}).status_code == 403
        assert vpn.put("/negocio", headers=h, json={"nombre": "x"}).status_code == 403
        assert "solo cotizar" in vpn.post("/ventas", headers=h, json=venta).json()["detail"]
    with cliente(servidor, "8.8.4.4", "red-privada") as fuera:
        assert fuera.get("/salud").status_code == 403


def test_el_canal_de_eventos_respeta_el_modo(servidor):
    from starlette.websockets import WebSocketDisconnect
    with cliente(servidor, "100.90.1.2", "local") as c:
        with pytest.raises(WebSocketDisconnect):
            with c.websocket_connect("/eventos"):
                pass
    with cliente(servidor, "100.90.1.2", "red-privada") as c:
        h = entrar(c)
        with c.websocket_connect("/eventos") as ws:
            ws.send_json({"token": h["Authorization"][7:], "desde": 0})
            assert ws.receive_json()["tipo"] in ("cambios", "latido", "error")


def test_arranque_valida_el_modo(servidor):
    assert comprobar_arranque(servidor, "127.0.0.1", False, "local") == []
    assert any("Modo desconocido" in p for p in comprobar_arranque(servidor, "192.168.1.5", False, "raro"))
    assert any("TODAS las interfaces" in p for p in comprobar_arranque(servidor, "0.0.0.0", False, "local"))
    # en red-privada se acepta 0.0.0.0 (atiende LAN y VPN); lo demás (usuarios, clave) se sigue exigiendo
    assert not any("TODAS las interfaces" in p for p in comprobar_arranque(servidor, "0.0.0.0", False, "red-privada"))


# ---------------------------------------------------------------- terminales por SSH
def test_terminal_decide_segun_origen_y_modo():
    from tlapalero.cli.terminal import decidir
    assert decidir(None, "local", "100.64.0.0/10") == ("local", "")                       # teclado del servidor
    assert decidir("192.168.1.20", "local", "100.64.0.0/10") == ("local", "")             # caja del local
    assert decidir("100.101.2.3", "red-privada", "100.64.0.0/10") == ("remoto", "")       # VPN en modo red-privada: limitada
    o, msg = decidir("100.101.2.3", "local", "100.64.0.0/10")                             # VPN en modo local: rechazada
    assert o == "remoto" and "MODO LOCAL" in msg
    o, msg = decidir("8.8.8.8", "red-privada", "100.64.0.0/10")
    assert o == "fuera" and "no permitida" in msg


def test_terminal_remota_solo_ofrece_consulta_cotizacion_e_inventario(app, monkeypatch):
    from tlapalero.cli.menus import MenuPrincipal, PERMITIDAS_REMOTO

    class Falsa:
        def __init__(self): self.titulos, self.opciones = [], []
        def menu(self, titulo, opciones, texto_salir=""): self.titulos.append(titulo); self.opciones = [o[0] for o in opciones]
        def decir(self, *a, **k): pass
        def titulo(self, *a, **k): pass
        def pausa(self, *a, **k): pass
    monkeypatch.setenv("TLAPALERO_ORIGEN", "remoto")
    io = Falsa()
    m = MenuPrincipal(app, io)
    m._menu_principal()
    assert set(io.opciones) == set(PERMITIDAS_REMOTO) and "VPN" in io.titulos[0]
    assert "Ventas y facturas" not in io.opciones and "Usuarios y seguridad" not in io.opciones
    monkeypatch.setenv("TLAPALERO_ORIGEN", "local")
    io2 = Falsa()
    MenuPrincipal(app, io2)._menu_principal()
    assert "Ventas y facturas" in io2.opciones


def test_comandos_de_emergencia_no_corren_desde_terminal_remota(tmp_path, monkeypatch, capsys):
    from tlapalero.cli.__main__ import main
    monkeypatch.setenv("TLAPALERO_ORIGEN", "remoto")
    assert main(["--datos", str(tmp_path), "reiniciar-usuarios"]) == 1
    assert "propia computadora del servidor" in capsys.readouterr().out
