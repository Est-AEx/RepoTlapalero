"""Persistencia de la configuración (config.json).

Garantías:
  * Escritura atómica: se escribe a un archivo temporal, se hace fsync y se
    reemplaza con os.replace. Si el programa se cierra a la mitad, el archivo
    anterior queda intacto.
  * Respaldos con fecha en ``respaldos/`` (máximo ``max_respaldos``). Se crea uno
    al primer guardado de cada sesión y luego como mucho uno cada
    ``intervalo_respaldo`` segundos, para no llenar el disco con cada edición.
  * Si config.json está corrupto, se conserva una copia ``.corrupto`` y se
    carga el respaldo más reciente que sí sea JSON válido.
"""
from __future__ import annotations

import json
import os
import shutil
import tempfile
import threading
import time
from datetime import datetime
from pathlib import Path
from typing import Any


class ConfigStore:
    def __init__(self, ruta: Path, carpeta_respaldos: Path,
                 max_respaldos: int = 30, intervalo_respaldo: int = 600):
        self.ruta = Path(ruta)
        self.carpeta_respaldos = Path(carpeta_respaldos)
        self.max_respaldos = max_respaldos
        self.intervalo_respaldo = intervalo_respaldo
        self._lock = threading.RLock()
        self._ultimo_respaldo = 0.0

    # ------------------------------------------------------------------ carga
    def existe(self) -> bool:
        return self.ruta.exists()

    def cargar(self) -> dict[str, Any]:
        with self._lock:
            if not self.ruta.exists():
                return {}
            try:
                return self._leer(self.ruta)
            except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                corrupto = self.ruta.with_suffix(".json.corrupto")
                try:
                    shutil.copy2(self.ruta, corrupto)
                except OSError:
                    pass
                for resp in self.listar_respaldos():
                    try:
                        return self._leer(resp)
                    except (json.JSONDecodeError, UnicodeDecodeError, OSError):
                        continue
                raise

    @staticmethod
    def _leer(ruta: Path) -> dict[str, Any]:
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
        if not isinstance(datos, dict):
            raise json.JSONDecodeError("La raíz debe ser un objeto", "", 0)
        return datos

    # ---------------------------------------------------------------- guardar
    def guardar(self, config: dict[str, Any], forzar_respaldo: bool = False) -> None:
        with self._lock:
            self.ruta.parent.mkdir(parents=True, exist_ok=True)
            texto = json.dumps(config, indent=2, ensure_ascii=False)
            if self.ruta.exists():
                try:
                    if self.ruta.read_text(encoding="utf-8") == texto:
                        return                      # nada que guardar
                except OSError:
                    pass
                self._respaldar(forzar_respaldo)
            fd, tmp = tempfile.mkstemp(dir=self.ruta.parent, prefix=".config_", suffix=".tmp")
            try:
                with os.fdopen(fd, "w", encoding="utf-8") as f:
                    f.write(texto)
                    f.flush()
                    os.fsync(f.fileno())
                os.replace(tmp, self.ruta)
            except BaseException:
                try:
                    os.unlink(tmp)
                except OSError:
                    pass
                raise

    # --------------------------------------------------------------- respaldos
    def _respaldar(self, forzar: bool) -> None:
        ahora = time.time()
        if not forzar and self._ultimo_respaldo and (ahora - self._ultimo_respaldo) < self.intervalo_respaldo:
            return
        self.carpeta_respaldos.mkdir(parents=True, exist_ok=True)
        nombre = f"config_{datetime.now():%Y%m%d_%H%M%S}.json"
        destino = self.carpeta_respaldos / nombre
        n = 1
        while destino.exists():
            destino = self.carpeta_respaldos / f"config_{datetime.now():%Y%m%d_%H%M%S}_{n}.json"
            n += 1
        shutil.copy2(self.ruta, destino)
        self._ultimo_respaldo = ahora
        for viejo in self.listar_respaldos()[self.max_respaldos:]:
            try:
                viejo.unlink()
            except OSError:
                pass

    def listar_respaldos(self) -> list[Path]:
        """Respaldos de más reciente a más antiguo."""
        if not self.carpeta_respaldos.is_dir():
            return []
        return sorted(self.carpeta_respaldos.glob("config_*.json"), reverse=True)

    def restaurar(self, respaldo: Path) -> dict[str, Any]:
        """Restaura un respaldo (antes respalda el estado actual)."""
        with self._lock:
            datos = self._leer(Path(respaldo))
            self.guardar(datos, forzar_respaldo=True)
            return datos
