import json
import shutil
import sqlite3
import threading
import zipfile
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from tlapalero.app import Aplicacion
from tlapalero import respaldo as rp

A, B = "0000", "7000"
CLAVE = "clave-segura-1"


@pytest.fixture
def datos_vivos(datos):
    """Una instalación con usuarios, ventas, clientes y auditoría (la app se cierra para que los archivos queden en disco)."""
    a = Aplicacion.abrir(datos)
    import tests.conftest as cf
    cf._sembrar_precios_de_data(a)
    a.usuarios.crear_root("dueno", CLAVE)
    a.inventario.registrar(A, 50, minimo=5)
    a.clientes.crear(nombre="Ana", rfc="LOPA800101AB3", razon_social="ANA", cp_fiscal="06600")
    for i in range(5):
        c = a.ventas.nueva()
        c.agregar(A, 1)
        a.ventas.confirmar(c, pago="efectivo")
    a.cerrar()
    return datos


def test_crear_y_verificar(datos_vivos, tmp_path):
    f = rp.crear_respaldo(datos_vivos, tmp_path / "resp")
    assert f.name.startswith("respaldo_") and f.suffix == ".zip" and not list((tmp_path / "resp").glob(".tmp*"))
    r = rp.verificar_respaldo(f)
    assert r["ok"], r["problemas"]
    m = r["manifiesto"]
    assert m["ventas"] == 5 and m["esquema"] == "10" and m["ultimo_cambio"] > 5 and not m["con_imagenes"]
    assert {"negocio.db", "tlapalero.db", "config.json"} <= set(m["archivos"])


def test_restaurar_en_otra_carpeta_y_seguir_trabajando(datos_vivos, tmp_path):
    f = rp.crear_respaldo(datos_vivos, tmp_path / "resp")
    nuevo = tmp_path / "otra_pc"
    assert rp.restaurar_respaldo(f, nuevo) is None
    a = Aplicacion.abrir(nuevo)
    try:
        assert len(a.ventas.listar()) == 5 and a.inventario.existencia(A) == 45
        assert a.precios.get(A) == 1080.0 and a.clientes.listar()[0]["nombre"] == "Ana"
        a.usuarios.login("dueno", CLAVE)
        assert a.auditoria.verificar()[0]                                   # la cadena de auditoría sigue íntegra
        c = a.ventas.nueva()
        c.agregar(A, 1)
        assert a.ventas.confirmar(c).folio == 6                             # y el folio continúa
    finally:
        a.cerrar()


def test_no_pisa_datos_existentes_sin_forzar(datos_vivos, tmp_path):
    f = rp.crear_respaldo(datos_vivos, tmp_path / "resp")
    with pytest.raises(rp.ErrorRespaldo, match="ya tiene datos"):
        rp.restaurar_respaldo(f, datos_vivos)
    apartados = rp.restaurar_respaldo(f, datos_vivos, forzar=True)
    assert apartados and (apartados / "negocio.db").exists()               # lo anterior se aparta, no se borra
    assert rp.verificar_respaldo(f)["ok"]


def test_detecta_un_zip_alterado(datos_vivos, tmp_path):
    f = rp.crear_respaldo(datos_vivos, tmp_path / "resp")
    malo = tmp_path / "malo.zip"
    with zipfile.ZipFile(f) as z, zipfile.ZipFile(malo, "w") as w:
        for n in z.namelist():
            datos = z.read(n)
            w.writestr(n, datos[:-20] + b"X" * 20 if n == "config.json" else datos)
    r = rp.verificar_respaldo(malo)
    assert not r["ok"] and any("config.json" in p and "suma de control" in p for p in r["problemas"])
    with pytest.raises(rp.ErrorRespaldo, match="NO pasa la verificación"):
        rp.restaurar_respaldo(malo, tmp_path / "x")
    assert not (tmp_path / "x" / "negocio.db").exists()


def test_detecta_una_auditoria_manipulada_antes_del_respaldo(datos_vivos, tmp_path):
    con = sqlite3.connect(datos_vivos / "negocio.db")
    con.execute("UPDATE auditoria SET detalle='manipulado' WHERE id=3")
    con.commit()
    con.close()
    r = rp.verificar_respaldo(rp.crear_respaldo(datos_vivos, tmp_path / "resp"))
    assert not r["ok"] and any("auditoría está alterada" in p and "3" in p for p in r["problemas"])


def test_respaldo_mientras_se_vende(datos_vivos, tmp_path):
    """Una caja vende sin parar mientras se respalda: el respaldo debe salir consistente y completo hasta algún momento."""
    a = Aplicacion.abrir(datos_vivos)
    a.usuarios.login("dueno", CLAVE)
    a.inventario.ajustar(A, 1_000_000, "para la prueba")                    # que la caja simulada no se quede sin piezas
    detener, errores, vendidas = threading.Event(), [], [0]

    def cajera():
        try:
            while not detener.is_set():
                c = a.ventas.nueva()
                c.agregar(A, 1)
                a.ventas.confirmar(c, pago="efectivo")
                vendidas[0] += 1
        except Exception as e:  # noqa: BLE001
            errores.append(repr(e))
    h = threading.Thread(target=cajera)
    h.start()
    try:
        archivos = []
        for i in range(5):
            archivos.append(rp.crear_respaldo(datos_vivos, tmp_path / "resp", ahora=datetime.now() + timedelta(seconds=i)))
    finally:
        detener.set()
        h.join()
    assert not errores
    for f in archivos:
        r = rp.verificar_respaldo(f)
        assert r["ok"], r["problemas"]
    ventas = [rp.verificar_respaldo(f)["manifiesto"]["ventas"] for f in archivos]
    assert ventas == sorted(ventas) and ventas[-1] > 5                     # cada uno ve un instante coherente y creciente
    a.cerrar()


def test_copias_extra_identicas(datos_vivos, tmp_path):
    usb, nube = tmp_path / "usb", tmp_path / "nube"
    f = rp.crear_respaldo(datos_vivos, tmp_path / "resp", extra=[usb, nube])
    for d in (usb, nube):
        assert (d / f.name).read_bytes() == f.read_bytes()


def test_copia_extra_que_falla_se_avisa(datos_vivos, tmp_path):
    bloqueada = tmp_path / "archivo_no_carpeta"
    bloqueada.write_text("x")
    with pytest.raises(rp.ErrorRespaldo, match="falló una copia extra"):
        rp.crear_respaldo(datos_vivos, tmp_path / "resp", extra=[bloqueada / "sub"])
    assert list((tmp_path / "resp").glob("respaldo_*.zip"))                 # el respaldo principal sí quedó


def test_imagenes_opcionales(datos_vivos, tmp_path):
    (datos_vivos / "imagenes").mkdir(exist_ok=True)
    (datos_vivos / "imagenes" / "0000.png").write_bytes(b"png")
    assert "imagenes/0000.png" not in rp.crear_respaldo(datos_vivos, tmp_path / "a").read_bytes().decode("latin1")
    f = rp.crear_respaldo(datos_vivos, tmp_path / "b", con_imagenes=True)
    assert rp.verificar_respaldo(f)["ok"] and "imagenes/0000.png" in rp.verificar_respaldo(f)["manifiesto"]["archivos"]
    rp.restaurar_respaldo(f, tmp_path / "c")
    assert (tmp_path / "c" / "imagenes" / "0000.png").read_bytes() == b"png"


def test_retencion_diaria_semanal_mensual(tmp_path):
    ahora = datetime(2026, 12, 23, 12, 0)
    fechas = []
    for d in range(0, 400):                                                 # un respaldo por día durante más de un año
        fechas.append(ahora - timedelta(days=d, hours=1))
    fechas.append(ahora - timedelta(hours=2))                               # dos en el mismo día
    for f in fechas:
        (tmp_path / f"respaldo_{f:%Y%m%d_%H%M%S}.zip").write_bytes(b"x")
    (tmp_path / "otra_cosa.zip").write_bytes(b"x")                          # lo que no es respaldo no se toca
    rp.aplicar_retencion(tmp_path, ahora=ahora)
    quedan = [rp._fecha_de(p) for p in tmp_path.glob("respaldo_*.zip")]
    assert (tmp_path / "otra_cosa.zip").exists()
    ultimos14 = [f for f in quedan if (ahora.date() - f.date()).days < 14]
    assert len({f.date() for f in ultimos14}) == 14 and len(ultimos14) == 14           # uno por día, últimos 14 días
    assert any((ahora.date() - f.date()).days >= 60 for f in quedan)                    # quedan mensuales antiguos
    assert not any((ahora.date() - f.date()).days > 12 * 31 for f in quedan)            # y nada más allá de un año
    assert len(quedan) < 60                                                             # no se acumulan los 400
    assert max(quedan) >= ahora - timedelta(days=1)


def test_retencion_conserva_siempre_el_ultimo(tmp_path):
    f = datetime(2020, 1, 1, 3, 0)
    (tmp_path / f"respaldo_{f:%Y%m%d_%H%M%S}.zip").write_bytes(b"x")
    assert rp.aplicar_retencion(tmp_path, ahora=datetime(2026, 12, 23)) == []
    assert rp.ultimo_respaldo(tmp_path)[0].name.startswith("respaldo_2020")


def test_comandos_de_consola(datos_vivos, tmp_path, capsys, monkeypatch):
    destino, usb = tmp_path / "resp", tmp_path / "usb"
    assert rp.main(["crear", "--datos", str(datos_vivos), "--destino", str(destino), "--extra", str(usb)]) == 0
    f = next(destino.glob("respaldo_*.zip"))
    assert "✓" in capsys.readouterr().out and (usb / f.name).exists()
    assert rp.main(["verificar", str(f)]) == 0 and "íntegro" in capsys.readouterr().out
    assert rp.main(["restaurar", str(f), "--datos", str(tmp_path / "nueva")]) == 0
    assert rp.main(["restaurar", str(f), "--datos", str(tmp_path / "nueva")]) == 1             # no pisa
    assert "ya tiene datos" in capsys.readouterr().err
    assert rp.main(["limpiar", "--destino", str(destino), "--simular"]) == 0
    monkeypatch.setenv("TLAPALERO_RESPALDO_EXTRA", str(tmp_path / "usb2"))
    assert rp.main(["crear", "--datos", str(datos_vivos), "--destino", str(destino)]) == 0
    assert list((tmp_path / "usb2").glob("respaldo_*.zip"))


def test_sin_datos_no_hay_nada_que_respaldar(tmp_path):
    with pytest.raises(rp.ErrorRespaldo, match="No hay datos"):
        rp.crear_respaldo(tmp_path / "vacia", tmp_path / "resp")


def test_el_estado_del_servidor_informa_el_ultimo_respaldo(app):
    pytest.importorskip("fastapi")
    from fastapi.testclient import TestClient
    from tlapalero.servidor.web import crear_app
    import tempfile
    resp = Path(tempfile.mkdtemp())
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.logout()
    with TestClient(crear_app(app, carpeta_respaldos=resp), client=("127.0.0.1", 50000)) as c:
        tok = c.post("/sesion", json={"usuario": "dueno", "clave": CLAVE}).json()["token"]
        h = {"Authorization": f"Bearer {tok}"}
        assert c.get("/estado", headers=h).json()["respaldo"] == {"archivo": None, "antiguedad_horas": None}
        f = rp.crear_respaldo(app.rutas.datos, resp)
        r = c.get("/estado", headers=h).json()
        assert r["respaldo"]["archivo"] == f.name and r["respaldo"]["antiguedad_horas"] < 0.1
        assert r["esquema"] == "10" and r["clave_provisional"] is False and r["disco_libre_mb"] > 0


def test_los_respaldos_no_son_legibles_por_todos(datos_vivos, tmp_path):
    import os, stat
    f = rp.crear_respaldo(datos_vivos, tmp_path / "resp", extra=[tmp_path / "usb"])
    for ruta in (f, tmp_path / "usb" / f.name):
        assert stat.S_IMODE(os.stat(ruta).st_mode) == 0o640
