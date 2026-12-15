"""Primera ejecución: deja la carpeta de datos lista.

* config.json  <- config_data.json del prototipo (si existe) o la configuración inicial incluida en la app.
* precios      <- precios.json del prototipo (si existe), una sola vez.

El prototipo NUNCA se modifica: solo se lee.
"""
from __future__ import annotations

import json
from pathlib import Path

from ..paths import PROTOTIPO, Rutas

CONFIG_INICIAL = Path(__file__).resolve().parent.parent / "recursos" / "config_inicial.json"


def config_inicial(prototipo: Path = PROTOTIPO) -> dict:
    origen = prototipo / "config_data.json"
    if not origen.exists():
        origen = CONFIG_INICIAL
    with open(origen, "r", encoding="utf-8") as f:
        return json.load(f)


def inicializar_datos(rutas: Rutas, config_store, price_store, prototipo: Path = PROTOTIPO) -> dict:
    """Crea lo que falte. Devuelve un resumen de lo que se importó (vacío si ya estaba todo)."""
    resumen: dict = {}
    if not config_store.existe():
        config_store.guardar(config_inicial(prototipo), forzar_respaldo=False)
        resumen["config"] = "importada del prototipo" if (prototipo / "config_data.json").exists() else "configuración inicial"
    if price_store.get_meta("precios_inicializados") is None:
        precios_json = prototipo / "precios.json"
        if precios_json.exists() and price_store.contar() == 0:
            resumen["precios"] = price_store.importar_json(precios_json, origen="prototipo")
        price_store.set_meta("precios_inicializados", "1")
    return resumen


def exportar_formato_prototipo(config: dict, price_store, destino: Path) -> dict:
    """Escribe config_data.json y precios.json con el formato del prototipo (para volver atrás si hace falta)."""
    destino = Path(destino)
    destino.mkdir(parents=True, exist_ok=True)
    with open(destino / "config_data.json", "w", encoding="utf-8") as f:
        json.dump(config, f, indent=2, ensure_ascii=False)
    n = price_store.exportar_json(destino / "precios.json")
    return {"carpeta": str(destino), "codigos": n}
