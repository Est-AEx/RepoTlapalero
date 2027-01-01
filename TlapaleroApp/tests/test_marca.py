"""Fase 1: datos del negocio y logo SOLO para el root; los demás usuarios los ven pero no los cambian."""
import base64
import io

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("httpx")
from PIL import Image

from tests.test_servidor import CLAVE_ANA, entrar, srv  # noqa: F401


def _png(w=300, h=120, color=(200, 30, 30, 255)) -> bytes:
    b = io.BytesIO()
    Image.new("RGBA", (w, h), color).save(b, "PNG")
    return b.getvalue()


def _b64(datos: bytes) -> dict:
    return {"imagen_base64": base64.b64encode(datos).decode()}


@pytest.fixture
def raiz_y_ana(srv):
    return entrar(srv)["h"], entrar(srv, "ana", CLAVE_ANA)["h"]


def test_solo_el_root_cambia_los_datos_del_negocio(srv, raiz_y_ana):
    root, ana = raiz_y_ana
    assert srv.put("/negocio", headers=ana, json={"nombre": "Mío"}).status_code == 403
    assert srv.put("/negocio", headers=ana, json={"descuento_efectivo": 0.5}).status_code == 403
    assert srv.put("/negocio", headers=ana, json={"nombre_programa": "X"}).status_code == 403
    assert srv.put("/negocio", headers=root, json={"nombre": "Ferretería Lupita"}).status_code == 200
    n = srv.get("/negocio", headers=ana).json()                       # los demás sí lo ven
    assert n["nombre"] == "Ferretería Lupita" and n["logo_version"] == ""


def test_logo_solo_root_lo_sube_y_todos_lo_ven(srv, raiz_y_ana):
    root, ana = raiz_y_ana
    assert srv.get("/negocio/logo", headers=ana).status_code == 404
    assert srv.put("/negocio/logo", headers=ana, json=_b64(_png())).status_code == 403
    r = srv.put("/negocio/logo", headers=root, json=_b64(_png(2000, 800)))
    assert r.status_code == 200 and r.json()["logo_version"]
    v = r.json()["logo_version"]
    g = srv.get("/negocio/logo", headers=ana)
    assert g.status_code == 200 and g.headers["content-type"] == "image/png"
    im = Image.open(io.BytesIO(g.content))
    assert max(im.size) == 600 and im.size == (600, 240)              # se normaliza y conserva la proporción
    assert srv.get("/negocio", headers=ana).json()["logo_version"] == v
    # otro logo => otra versión; quitar => 404 y versión vacía
    v2 = srv.put("/negocio/logo", headers=root, json=_b64(_png(color=(0, 0, 200, 255)))).json()["logo_version"]
    assert v2 and v2 != v
    assert srv.delete("/negocio/logo", headers=ana).status_code == 403
    assert srv.delete("/negocio/logo", headers=root).json()["logo_version"] == ""
    assert srv.get("/negocio/logo", headers=ana).status_code == 404


def test_logo_rechaza_basura_y_queda_auditado(srv, raiz_y_ana):
    root, _ = raiz_y_ana
    assert srv.put("/negocio/logo", headers=root, json=_b64(b"esto no es una imagen")).status_code == 400
    assert srv.put("/negocio/logo", headers=root, json={"imagen_base64": ""}).status_code == 400
    assert srv.put("/negocio/logo", headers=root, json=_b64(b"x" * (7 * 1024 * 1024))).status_code == 400
    assert srv.put("/negocio/logo", headers=root, json=_b64(_png())).status_code == 200
    acciones = [f["accion"] for f in srv.app_.auditoria.db.consultar("SELECT accion FROM auditoria")]
    assert "negocio.logo" in acciones


def test_ticket_pdf_lleva_el_logo_arriba(srv, raiz_y_ana, tmp_path):
    root, _ = raiz_y_ana
    app = srv.app_
    from tlapalero.core.ticket import _medidas_logo
    assert _medidas_logo(None, 80) is None and _medidas_logo(str(tmp_path / "no.png"), 80) is None
    p = tmp_path / "l.png"
    p.write_bytes(_png(600, 240))
    w, h = _medidas_logo(str(p), 80)
    assert h <= 22.0 * 2.8347 + 0.01 and w <= 72 * 2.8347 + 0.01 and abs(w / h - 2.5) < 0.01
    w58, h58 = _medidas_logo(str(p), 58)
    assert w58 <= 50 * 2.8347 + 0.01 and h58 < h
