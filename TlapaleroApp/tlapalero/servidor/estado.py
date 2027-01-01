"""Memoria del servidor entre arranques y revisión de salud al encender.

El servidor apunta en ``estado-servidor.json`` (junto a los datos) cómo arrancó: modo, dirección, puerto, red privada, cuándo, y si
la vez anterior se cerró bien. Con eso:

* ``tlapos-iniciar`` puede ofrecer «arrancar igual que la última vez»;
* al encender se detecta un apagón o apagado forzado y se revisa la base (integridad, bitácora, disco, reloj) y, si hace falta,
  se hace un respaldo de seguridad ANTES de aceptar conexiones.
"""
from __future__ import annotations

import json
import os
import shutil
import sqlite3
import time
from datetime import datetime
from pathlib import Path
from typing import Optional

ARCHIVO = "estado-servidor.json"
DISCO_AVISO_MB = 500
DISCO_CRITICO_MB = 20
RESPALDO_VIEJO_HORAS = 20


def ruta_estado(datos) -> Path:
    return Path(datos) / ARCHIVO


def leer(datos) -> dict:
    try:
        d = json.loads(ruta_estado(datos).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def guardar(datos, estado: dict) -> None:
    """Escritura atómica: o queda el archivo viejo o el nuevo completo (un apagón a medias no lo corrompe)."""
    ruta = ruta_estado(datos)
    ruta.parent.mkdir(parents=True, exist_ok=True)
    tmp = ruta.with_name(ruta.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(estado, f, ensure_ascii=False, indent=1)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, ruta)


def registrar_inicio(datos, *, modo: str, escuchar: str, puerto: int, red_privada: str, version: str) -> dict:
    """Anota el arranque actual (con ``cierre_limpio`` en falso hasta que se apague bien). Devuelve el estado ANTERIOR."""
    previo = leer(datos)
    nuevo = {"modo": modo, "escuchar": escuchar, "puerto": puerto, "red_privada": red_privada, "version": version,
             "ultimo_inicio": datetime.now().isoformat(timespec="seconds"), "ultimo_inicio_epoch": time.time(),
             "cierre_limpio": False, "arranques": int(previo.get("arranques", 0)) + 1,
             "ultimo_cierre": previo.get("ultimo_cierre")}
    guardar(datos, nuevo)
    return previo


def registrar_cierre(datos) -> None:
    d = leer(datos)
    if d:
        d["cierre_limpio"] = True
        d["ultimo_cierre"] = datetime.now().isoformat(timespec="seconds")
        guardar(datos, d)


def revision_de_arranque(app, previo: dict, carpeta_respaldos: Optional[Path] = None, *, respaldar: bool = True) -> list[tuple[str, str]]:
    """Lista de ``(nivel, mensaje)`` con nivel 'ok' | 'aviso' | 'error'. Un 'error' significa que NO se debe abrir el servidor."""
    out: list[tuple[str, str]] = []
    datos = Path(app.rutas.datos)
    sucio = bool(previo) and previo.get("cierre_limpio") is False
    if sucio:
        out.append(("aviso", "La vez anterior el servidor NO se cerró limpiamente (apagón o apagado forzado). Se revisa la base antes de abrir."))

    try:                                                       # 1) integridad de la base
        r = app.negocio.consultar("PRAGMA integrity_check")
        txt = "; ".join(str(x[0]) for x in r)
        if txt.strip().lower() == "ok":
            out.append(("ok", "Base de datos íntegra."))
        else:
            out.append(("error", f"La base de datos está dañada ({txt[:200]}). Restaura el último respaldo (menú de respaldos del programa)."))
    except sqlite3.Error as e:
        out.append(("error", f"No se pudo revisar la base de datos: {e}"))

    try:                                                       # 2) la bitácora no se alteró
        from ..respaldo import _cadena_auditoria_ok
        ok, id_malo, n = _cadena_auditoria_ok(Path(app.rutas.db_negocio))
        out.append(("ok", f"Bitácora íntegra ({n} registros).") if ok else
                   ("aviso", f"La bitácora de auditoría tiene una inconsistencia en el registro {id_malo}."))
    except Exception:
        pass

    try:                                                       # 3) pasar lo pendiente del WAL al archivo principal
        app.negocio.ejecutar("PRAGMA wal_checkpoint(TRUNCATE)")
    except sqlite3.Error:
        pass

    try:                                                       # 4) disco
        libre_mb = shutil.disk_usage(datos).free / 1e6
        if libre_mb < DISCO_CRITICO_MB:
            out.append(("error", f"Casi no queda espacio en disco ({libre_mb:.0f} MB): una venta podría no guardarse. Libera espacio."))
        elif libre_mb < DISCO_AVISO_MB:
            out.append(("aviso", f"Queda poco espacio en disco ({libre_mb:.0f} MB)."))
    except OSError:
        pass

    ahora = time.time()                                        # 5) reloj (si la hora está mal, las fechas de las ventas también)
    ult = previo.get("ultimo_inicio_epoch") if previo else None
    if datetime.now().year < 2024 or (isinstance(ult, (int, float)) and ahora < ult - 300):
        out.append(("aviso", "El reloj de esta computadora parece atrasado: las fechas de ventas y bitácora saldrían mal. Revisa la hora."))

    if respaldar and carpeta_respaldos:                        # 6) respaldo de seguridad si el último ya es viejo o hubo apagón
        try:
            from ..respaldo import crear_respaldo, ultimo_respaldo
            u = ultimo_respaldo(Path(carpeta_respaldos))
            viejo = u is None or (ahora - u[1]) / 3600 > RESPALDO_VIEJO_HORAS
            if sucio or viejo:
                f = crear_respaldo(datos, Path(carpeta_respaldos))
                out.append(("ok", f"Respaldo de seguridad creado al encender: {f.name}"))
        except Exception as e:                                 # un respaldo fallido avisa, pero no impide trabajar
            out.append(("aviso", f"No se pudo hacer el respaldo de seguridad al encender: {e}"))
    return out
