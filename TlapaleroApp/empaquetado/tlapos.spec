# -*- mode: python ; coding: utf-8 -*-
# Receta de PyInstaller: genera la carpeta  dist/TlapOS/  con dos programas:
#   TlapOS.exe           interfaz gráfica (sin ventana negra)
#   TlapOS-Consola.exe   versión de consola
# PyInstaller NO hace compilación cruzada: se ejecuta en el sistema de destino (Windows -> .exe, Ubuntu/Linux -> binarios ELF).
#   pyinstaller empaquetado/tlapos.spec      (lo llaman windows/construir.ps1 y linux/construir.sh)
import sys
from pathlib import Path

RAIZ = Path(SPECPATH).parent                      # .../TlapaleroApp
EXCLUIR = ["fastapi", "uvicorn", "starlette", "httpx", "pytest", "tests", "tkinter"]
ICONO = str(RAIZ / "empaquetado" / "icono" / "icono.ico") if sys.platform == "win32" else None   # .ico solo sirve en Windows
DATOS = [(str(RAIZ / "tlapalero" / "recursos"), "tlapalero/recursos")]

a_gui = Analysis([str(RAIZ / "run_gui.py")], pathex=[str(RAIZ)], datas=DATOS, excludes=EXCLUIR)
a_cli = Analysis([str(RAIZ / "run_cli.py")], pathex=[str(RAIZ)], datas=DATOS,
                 excludes=EXCLUIR + ["PySide6", "shiboken6"])
MERGE((a_gui, "run_gui", "TlapOS"), (a_cli, "run_cli", "TlapOS-Consola"))

exe_gui = EXE(PYZ(a_gui.pure), a_gui.scripts, [], exclude_binaries=True, name="TlapOS", console=False, icon=ICONO)
exe_cli = EXE(PYZ(a_cli.pure), a_cli.scripts, [], exclude_binaries=True, name="TlapOS-Consola", console=True, icon=ICONO)

coll = COLLECT(exe_gui, a_gui.binaries, a_gui.datas,
               exe_cli, a_cli.binaries, a_cli.datas,
               name="TlapOS")
