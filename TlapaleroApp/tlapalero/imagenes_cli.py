"""Revisa una carpeta de fotos ANTES de ponerla en el servidor (y la que ya está en el servidor).

    python -m tlapalero.imagenes_cli revisar CARPETA [--datos DIR]

No toca la base de datos ni las fotos: solo lee ``config.json`` (para conocer los materiales y subtipos) y recorre CARPETA con las
mismas reglas que usa el servidor: una subcarpeta por material (su nombre o su abreviatura), ``AGREGADOS/<material>/`` para los
códigos agregados, y el subtipo son los DOS últimos caracteres del nombre del archivo (``C-REG60.jpg`` → subtipo ``60``).
Sale con 0 si no hay problemas graves y con 1 si hay archivos que el servidor ignoraría o rechazaría.
"""
from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

from .core.catalogo import Catalogo
from .core.imagenes import EXTENSIONES, BibliotecaImagenes
from .paths import resolver_rutas
from .storage.config_store import ConfigStore


def revisar(carpeta: Path, datos=None) -> dict:
    """Devuelve ``{reconocidas, agregadas, problemas, materiales}``; ``problemas`` es una lista de textos."""
    carpeta = Path(carpeta)
    if not carpeta.is_dir():
        raise ValueError(f"No existe la carpeta: {carpeta}")
    rutas = resolver_rutas(datos)
    config = ConfigStore(rutas.config, rutas.respaldos).cargar()
    cat = Catalogo(config, None)
    lib = BibliotecaImagenes(cat, [carpeta], carpeta)
    problemas: list[str] = []
    materiales: dict[str, int] = {}
    reconocidas = 0
    agregadas = 0
    vistos: set[str] = set()
    tam_max = BibliotecaImagenes.TAM_MAX
    for sub in sorted(os.listdir(carpeta)):
        ruta_sub = carpeta / sub
        if not ruta_sub.is_dir():
            problemas.append(f"{sub}: archivo suelto en la raíz (debe ir dentro de la carpeta de su material)")
            continue
        if sub.upper() == "AGREGADOS":
            for mat in sorted(os.listdir(ruta_sub)):
                for f in sorted(os.listdir(ruta_sub / mat)) if (ruta_sub / mat).is_dir() else []:
                    p = ruta_sub / mat / f
                    if p.suffix.lower() not in EXTENSIONES:
                        problemas.append(f"AGREGADOS/{mat}/{f}: extensión no admitida")
                    elif p.stat().st_size > tam_max:
                        problemas.append(f"AGREGADOS/{mat}/{f}: pesa más de {tam_max // 1024 // 1024} MB (el servidor la rechaza al subirla)")
                    else:
                        agregadas += 1
            continue
        clave = lib._clave_material_de_carpeta(sub)
        if not clave:
            problemas.append(f"{sub}/: carpeta que no corresponde a ningún material (el servidor la ignora)")
            continue
        for f in sorted(os.listdir(ruta_sub)):
            p = ruta_sub / f
            base, ext = os.path.splitext(f)
            if not p.is_file():
                continue
            if ext.lower() not in EXTENSIONES or len(base) < 2:
                problemas.append(f"{sub}/{f}: extensión no admitida o nombre demasiado corto")
            elif not cat.es_subtipo_valido(base[-2:]):
                problemas.append(f"{sub}/{f}: «{base[-2:]}» no es un subtipo válido (los dos últimos caracteres del nombre)")
            elif p.stat().st_size > tam_max:
                problemas.append(f"{sub}/{f}: pesa más de {tam_max // 1024 // 1024} MB")
            elif (clave, base[-2:]) in vistos:
                problemas.append(f"{sub}/{f}: repetida (ya hay otra foto del mismo subtipo en ese material; se usa solo una)")
            else:
                vistos.add((clave, base[-2:]))
                reconocidas += 1
                materiales[clave] = materiales.get(clave, 0) + 1
    return {"reconocidas": reconocidas, "agregadas": agregadas, "problemas": problemas, "materiales": materiales}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tlapalero.imagenes_cli", description="Revisión de carpetas de fotos")
    sub = ap.add_subparsers(dest="cmd", required=True)
    r = sub.add_parser("revisar", help="Dice qué fotos reconocería el servidor y cuáles ignoraría")
    r.add_argument("carpeta")
    r.add_argument("--datos", default=None, help="Carpeta de datos (para leer config.json); por omisión TLAPALERO_DATOS")
    a = ap.parse_args(argv)
    try:
        res = revisar(Path(a.carpeta), a.datos)
    except ValueError as e:
        print(e, file=sys.stderr)
        return 2
    print(f"Fotos por subtipo reconocidas: {res['reconocidas']}   ·   fotos de códigos agregados: {res['agregadas']}")
    for m, n in sorted(res["materiales"].items()):
        print(f"  {m}: {n}")
    if res["problemas"]:
        print(f"\n{len(res['problemas'])} problema(s):")
        for p in res["problemas"][:200]:
            print("  - " + p)
        return 1
    print("Sin problemas.")
    return 0


if __name__ == "__main__":
    sys.exit(main())
