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


@pytest.fixture
def app(datos):
    """Aplicación nueva en una carpeta temporal (importa la config y los precios del prototipo)."""
    a = Aplicacion.abrir(datos)
    yield a
    a.cerrar()


@pytest.fixture
def golden():
    return GOLDEN


tiene_prototipo = (PROTOTIPO / "precios.json").exists()
