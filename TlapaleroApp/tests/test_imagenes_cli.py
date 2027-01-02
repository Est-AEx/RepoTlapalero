"""Revisión de la carpeta de fotos antes de subirla al servidor (las fotos no viven en el repositorio)."""
import subprocess
import sys
from pathlib import Path

import pytest

from tlapalero import imagenes_cli


@pytest.fixture
def datos(app):
    return app.rutas.datos


def _foto(ruta: Path, peso: int = 10):
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ruta.write_bytes(b"x" * peso)


def test_reconoce_lo_que_el_servidor_reconoce_y_senala_el_resto(tmp_path, datos):
    f = tmp_path / "fotos"
    _foto(f / "C-REG" / "C-REG60.jpg")
    _foto(f / "C-REG" / "C-REG60.png")                 # repetida: el mismo subtipo
    _foto(f / "C-REG" / "notas.txt")
    _foto(f / "C-REG" / "C-REG__.jpg")                 # «__» no es subtipo
    _foto(f / "XX" / "algo.jpg")
    _foto(f / "suelto.jpg")
    _foto(f / "AGREGADOS" / "C-REG" / "especial.png")
    r = imagenes_cli.revisar(f, datos)
    assert r["reconocidas"] == 1 and r["agregadas"] == 1 and r["materiales"] == {"C-REG": 1}
    texto = "\n".join(r["problemas"])
    for esperado in ("notas.txt", "C-REG__.jpg", "XX/", "suelto.jpg", "repetida"):
        assert esperado in texto, esperado
    assert len(r["problemas"]) == 5


def test_carpeta_limpia_sale_con_cero_y_con_problemas_sale_con_uno(tmp_path, datos):
    buena = tmp_path / "buena"
    _foto(buena / "C-REG" / "C-REG60.jpg")
    mala = tmp_path / "mala"
    _foto(mala / "suelto.jpg")
    cmd = [sys.executable, "-m", "tlapalero.imagenes_cli", "revisar"]
    assert subprocess.run(cmd + [str(buena), "--datos", str(datos)], capture_output=True).returncode == 0
    assert subprocess.run(cmd + [str(mala), "--datos", str(datos)], capture_output=True).returncode == 1
    assert subprocess.run(cmd + [str(tmp_path / "no_existe"), "--datos", str(datos)], capture_output=True).returncode == 2


def test_no_modifica_la_carpeta_revisada(tmp_path, datos):
    f = tmp_path / "fotos"
    _foto(f / "C-REG" / "C-REG60.jpg")
    antes = sorted(p.relative_to(f).as_posix() for p in f.rglob("*"))
    imagenes_cli.revisar(f, datos)
    assert sorted(p.relative_to(f).as_posix() for p in f.rglob("*")) == antes


def test_el_script_de_subida_esta_en_el_repositorio_y_las_fotos_no():
    raiz = Path(imagenes_cli.__file__).resolve().parents[1]
    assert (raiz / "herramientas" / "subir-imagenes.ps1").is_file()
    assert "data/imagenes/" in (raiz / ".gitignore").read_text(encoding="utf-8")
