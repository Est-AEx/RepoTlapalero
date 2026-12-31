"""La carpeta de datos cuando el programa corre desde el instalador (PyInstaller)."""
import sys
from pathlib import Path

from tlapalero import paths


def test_desde_codigo_usa_data_junto_al_codigo(monkeypatch):
    monkeypatch.delenv("TLAPALERO_DATOS", raising=False)
    monkeypatch.delattr(sys, "frozen", raising=False)
    assert paths.datos_por_omision() == paths.RAIZ_APP / "data"


def test_empaquetado_usa_carpeta_del_usuario(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    monkeypatch.setenv("LOCALAPPDATA", str(tmp_path))
    monkeypatch.delenv("TLAPALERO_DATOS", raising=False)
    esperado = (tmp_path / "TlapOS" / "data").resolve()
    assert paths.resolver_rutas().datos == esperado


def test_variable_de_entorno_tiene_prioridad_aun_empaquetado(monkeypatch, tmp_path):
    monkeypatch.setattr(sys, "frozen", True, raising=False)
    monkeypatch.setenv("TLAPALERO_DATOS", str(tmp_path / "otra"))
    assert paths.resolver_rutas().datos == (tmp_path / "otra").resolve()
