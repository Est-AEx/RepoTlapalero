"""Los PDFs nuevos deben tener las mismas páginas y el mismo texto que los del prototipo."""
import datetime as _dt
import hashlib
import json
from pathlib import Path

import pytest

from tests.conftest import sin_prototipo

pymupdf = pytest.importorskip("pymupdf")

from tlapalero.app import Cancelado  # noqa: E402
from tlapalero.core.pdf import catalogo as m_cat, lista_precios as m_lista, simplificado as m_simple  # noqa: E402
import tlapalero.core.cotizacion as m_cot  # noqa: E402

GOLD = json.loads((Path(__file__).parent / "golden" / "pdf_prototipo.json").read_text(encoding="utf-8"))
MUESTRA = GOLD["codigos_muestra"]


class FechaFija(_dt.datetime):
    @classmethod
    def now(cls, tz=None):
        return cls(2026, 12, 14, 10, 0, 0)


@pytest.fixture(autouse=True)
def reloj_fijo(monkeypatch):
    for m in (m_cat, m_simple, m_lista, m_cot):
        monkeypatch.setattr(m, "datetime", FechaFija)


def huellas(ruta):
    return [hashlib.sha1(p.get_text().encode()).hexdigest() for p in pymupdf.open(ruta)]


def generar(app, tmp_path, clase, nombre, **kw):
    app.imagenes.refrescar()
    g = clase(app.catalogo, app.barcodes, app.imagenes, str(tmp_path / f"{nombre}.pdf"), **kw)
    assert g.generar(MUESTRA)
    return tmp_path / f"{nombre}.pdf"


@sin_prototipo
@pytest.mark.parametrize("nombre,clase,kw", [
    ("catalogo", m_cat.GeneradorCatalogo, dict(mostrar_precios=True)),
    ("catalogo_sinprecio", m_cat.GeneradorCatalogo, dict(mostrar_precios=False)),
    ("simplificado", m_simple.GeneradorCatalogoSimplificado, dict()),
    ("lista", m_lista.GeneradorListaPrecios, dict(mostrar_precios=True)),
    ("lista_sinprecio", m_lista.GeneradorListaPrecios, dict(mostrar_precios=False)),
])
def test_pdf_igual_al_del_prototipo(app, tmp_path, nombre, clase, kw):
    ruta = generar(app, tmp_path, clase, nombre, **kw)
    assert huellas(ruta) == GOLD["paginas"][nombre]


@sin_prototipo
def test_cotizaciones_iguales_al_prototipo(app, tmp_path):
    for nombre, material in (("cotizacion", None), ("cotizacion_masiva", "3")):
        c = app.nueva_cotizacion(material)
        for i, cod in enumerate(MUESTRA[:25]):
            c.agregar(cod, i % 4 + 1)
        c.a_pdf(tmp_path / f"{nombre}.pdf")
        assert huellas(tmp_path / f"{nombre}.pdf") == GOLD["paginas"][nombre]


def test_cancelar_no_deja_archivos(app, tmp_path):
    destino = tmp_path / "cancelado.pdf"
    g = m_lista.GeneradorListaPrecios(app.catalogo, app.barcodes, app.imagenes, str(destino), cancelado=lambda: True)
    with pytest.raises(Cancelado):
        g.generar(MUESTRA)
    assert not destino.exists() and not list(tmp_path.glob("*.parcial"))


def test_progreso_llega_al_final(app, tmp_path):
    avances = []
    g = m_lista.GeneradorListaPrecios(app.catalogo, app.barcodes, app.imagenes, str(tmp_path / "x.pdf"),
                                      al_progreso=lambda h, t: avances.append((h, t)))
    g.generar(MUESTRA)
    assert avances and avances[-1][0] == avances[-1][1] == len(MUESTRA)


def test_generar_desde_la_aplicacion(app, tmp_path):
    ruta = app.generar_pdf("simplificado", materiales=["0"], salida=tmp_path / "s.pdf")
    assert Path(ruta).exists() and pymupdf.open(ruta).page_count >= 1
    with pytest.raises(ValueError):
        app.generar_pdf("lista", materiales=["NO"], salida=tmp_path / "n.pdf")


def test_un_material_nuevo_aparece_en_el_catalogo(app, tmp_path):
    k = app.gestion.crear_material("TST", "MATERIAL QUE ACABO DE CREAR", medidas=["0", "1"], subtipos=["00"])
    ruta = app.generar_pdf("lista", materiales=[k], salida=tmp_path / "nuevo.pdf")
    texto = "".join(p.get_text() for p in pymupdf.open(ruta))
    assert "MATERIAL QUE ACABO DE CREAR" in texto.upper() or "TST" in texto.upper()
