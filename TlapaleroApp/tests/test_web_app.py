"""Web app para iPhone/navegador: la sirve el propio servidor y usa la misma API que la app nativa."""
import re
import shutil
import subprocess
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from tlapalero.servidor import web_estatica
from tlapalero.servidor.web import crear_app

CARPETA = Path(web_estatica.CARPETA)


@pytest.fixture
def c(app):
    app.usuarios.crear_root("dueno", "clave-segura-1")
    app.usuarios.logout()
    with TestClient(crear_app(app, intervalo_eventos=0.02), client=("192.168.1.30", 40000)) as cli:
        yield cli


def test_sirve_la_web_app_sin_iniciar_sesion(c):
    assert c.get("/app", follow_redirects=False).status_code in (301, 302, 307, 308)
    r = c.get("/app/")
    assert r.status_code == 200 and "text/html" in r.headers["content-type"]
    assert "apple-mobile-web-app-capable" in r.text and "/app/manifest.webmanifest" in r.text
    assert "javascript" in c.get("/app/app.js").headers["content-type"]
    assert c.get("/app/estilos.css").status_code == 200
    m = c.get("/app/manifest.webmanifest")
    assert m.status_code == 200 and m.json()["display"] == "standalone" and m.json()["start_url"] == "/app/"


def test_iconos_son_png_reales_y_no_se_puede_salir_de_la_carpeta(c):
    for n in ("icono-180.png", "icono-192.png"):
        r = c.get("/app/" + n)
        assert r.status_code == 200 and r.content[:8] == b"\x89PNG\r\n\x1a\n" and r.headers["content-type"] == "image/png"
    for malo in ("../web.py", "..%2Fweb.py", "app.py", "iconos_web.py", "%2e%2e/web.py"):
        assert c.get("/app/" + malo).status_code in (404, 422), malo


def test_la_web_app_no_agrega_pngs_al_repositorio():
    # los .png/.jpg del repositorio van a Git LFS y un parche no puede llevarlos
    assert not [p for p in CARPETA.rglob("*") if p.suffix.lower() in (".png", ".jpg", ".jpeg")]


def test_el_javascript_tiene_sintaxis_valida():
    node = shutil.which("node")
    if not node:
        pytest.skip("no hay node")
    r = subprocess.run([node, "--check", str(CARPETA / "app.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stderr


def test_las_rutas_que_usa_la_web_app_existen_en_el_servidor(c):
    js = (CARPETA / "app.js").read_text(encoding="utf-8")
    rutas = {m for m in re.findall(r'api\("(?:GET|POST|PUT|DELETE)", "(/[a-z\-/]+)', js)}
    assert {"/sesion", "/yo", "/buscar", "/cotizaciones/calcular", "/ventas", "/inventario", "/sesion/clave", "/inventario/sugerencias/aceptar"} <= rutas
    existentes = {r.path for r in c.app.routes}
    for ruta in rutas:
        base = ruta.rstrip("/")
        assert any(e == base or e.startswith(base + "/") for e in existentes), ruta


def test_flujo_completo_con_la_misma_api(c):
    h = {"Authorization": "Bearer " + c.post("/sesion", json={"usuario": "dueno", "clave": "clave-segura-1"}).json()["token"]}
    assert c.get("/yo", headers=h).json()["puede_vender"] is True
    assert c.get("/inventario", headers=h).status_code == 200
    assert c.get("/buscar", params={"texto": "tubo"}, headers=h).status_code == 200
