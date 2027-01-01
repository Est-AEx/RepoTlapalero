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


# ------------------------------------------------- icono y paquetes (archivos presentes y coherentes)
EMP = paths.RAIZ_APP / "empaquetado"
DESP = paths.RAIZ_APP / "despliegue"


def test_los_iconos_no_son_png_porque_el_repo_los_manda_a_git_lfs():
    """Un parche no puede llevar objetos de Git LFS: los iconos nuevos deben ser .ico / .webp."""
    raiz = paths.RAIZ_APP.parent
    nuevos = [*(EMP / "icono").glob("*"), *(paths.RAIZ_APP / "tlapalero" / "recursos").glob("icono*"),
              *(raiz / "TlapaleroMovil" / "app" / "src" / "main" / "res").glob("mipmap-*/*")]
    assert nuevos and not [p for p in nuevos if p.suffix.lower() in (".png", ".jpg", ".jpeg")]


def test_el_icono_existe_en_todas_las_formas():
    from PIL import Image
    for ruta in (paths.recurso("icono.ico"), EMP / "icono" / "icono.ico"):
        assert 256 in {s[0] for s in Image.open(ruta).info.get("sizes", set())}
    movil = paths.RAIZ_APP.parent / "TlapaleroMovil" / "app" / "src" / "main"
    for d, px in (("mdpi", 48), ("hdpi", 72), ("xhdpi", 96), ("xxhdpi", 144), ("xxxhdpi", 192)):
        assert Image.open(movil / "res" / f"mipmap-{d}" / "ic_launcher.webp").size == (px, px)
    manifiesto = (movil / "AndroidManifest.xml").read_text(encoding="utf-8")
    assert '@mipmap/ic_launcher"' in manifiesto and "roundIcon" in manifiesto


def test_el_icono_va_en_los_instaladores_de_escritorio():
    spec = (EMP / "tlapos.spec").read_text(encoding="utf-8")
    assert spec.count("icon=ICONO") == 2
    iss = (EMP / "windows" / "tlapos.iss").read_text(encoding="utf-8")
    assert "SetupIconFile=..\\icono\\icono.ico" in iss and "UninstallDisplayIcon" in iss


def test_paquete_de_terminal_de_windows_esta_completo():
    d = EMP / "windows-terminal"
    for f in ("conectar.ps1", "configurar.ps1"):
        assert (d / f).read_bytes().startswith(b"\xef\xbb\xbf"), f"{f} debe ir en UTF-8 con BOM para que PowerShell 5.1 lea los acentos"
    nsi = (d / "tlapos-terminal.nsi").read_text(encoding="utf-8")
    assert "RequestExecutionLevel user" in nsi and "icono.ico" in nsi and "/SERVIDOR=" in nsi
    conectar = (d / "conectar.ps1").read_text(encoding="utf-8-sig")
    assert "ServerAliveInterval" in conectar and "terminal@" in conectar          # reconexión y usuario fijo
    assert "-eq 3" in conectar                                                     # código 3 = rechazada por el servidor: no reintenta


def test_el_servidor_instala_terminales_ssh_y_el_iniciador():
    sh = (DESP / "instalar_servidor.sh").read_text(encoding="utf-8")
    for clave in ("--arranque", "ForceCommand sudo -n -u tlapalero /opt/tlapalero/bin/tlapos-consola", "visudo -cf", "sshd -t",
                  "AllowTcpForwarding no", "PasswordAuthentication no", "Match all", "tlapos-iniciar"):
        assert clave in sh, clave
    for f in ("tlapos-consola", "tlapos-iniciar", "tlapos-agregar-terminal", "tlapos-terminales", "tlapos-aviso.sh"):
        assert (DESP / "bin" / f).is_file()
    assert "arranque.env" in (DESP / "tlapalero-servidor.service").read_text(encoding="utf-8")
