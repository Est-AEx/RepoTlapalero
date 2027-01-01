import json
import sys
from pathlib import Path

import pytest

RAIZ = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(RAIZ))

from tlapalero.app import Aplicacion  # noqa: E402
from tlapalero.paths import PROTOTIPO  # noqa: E402

GOLDEN = json.loads((Path(__file__).parent / "golden" / "prototipo.json").read_text(encoding="utf-8"))


@pytest.fixture
def datos(tmp_path):
    return tmp_path / "datos"


def _sembrar_precios_de_data(a):
    """Sin prototipo, usa los precios guardados en TlapaleroApp/data para que las pruebas tengan datos reales."""
    import sqlite3
    origen = RAIZ / "data" / "tlapalero.db"
    if a.precios.contar() or not origen.exists():
        return
    con = sqlite3.connect(origen)
    try:
        filas = dict(con.execute("SELECT codigo, precio FROM precios"))
    finally:
        con.close()
    a.precios.reemplazar_todo(filas, origen="pruebas")


@pytest.fixture(autouse=True)
def _sin_notas_obligatorias(monkeypatch, request):
    """Las pruebas viejas dan de alta productos sin nota; la regla se prueba en test_notas_producto.py."""
    if "notas_obligatorias" not in request.keywords:
        from tlapalero.core import inventario
        monkeypatch.setattr(inventario, "EXIGIR_NOTAS_POR_OMISION", False)


@pytest.fixture
def app(datos):
    """Aplicación nueva en una carpeta temporal (importa la config y los precios del prototipo si existe)."""
    a = Aplicacion.abrir(datos)
    _sembrar_precios_de_data(a)
    a.negocio.set_meta("iva_tasa", "0")                 # los valores reales del negocio (16 % / 8 %) se prueban en test_descuento.py
    a.negocio.set_meta("descuento_efectivo", "0")
    yield a
    a.cerrar()


@pytest.fixture
def golden():
    return GOLDEN


tiene_prototipo = (PROTOTIPO / "precios.json").exists()
sin_prototipo = pytest.mark.skipif(not tiene_prototipo, reason="paridad con el prototipo: BarCodeProyect ya no está en el repo")


def pytest_configure(config):
    config.addinivalue_line("markers", "notas_obligatorias: deja activa la regla de la nota de producto")
