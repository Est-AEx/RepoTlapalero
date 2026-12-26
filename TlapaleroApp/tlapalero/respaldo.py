"""Respaldos consistentes, verificables y restaurables.

* ``crear``: copia las bases con la API de respaldo de SQLite (correcta aunque el servidor esté vendiendo en ese instante),
  agrega ``config.json`` (y, si se pide, las imágenes) y empaqueta todo en un .zip con ``manifest.json`` (SHA-256 de cada archivo).
  Puede dejar copias idénticas en otras ubicaciones (disco USB, carpeta sincronizada…) y comprueba que quedaron bien.
* ``verificar``: revisa las sumas de control, la integridad de las bases y que la cadena de auditoría no esté alterada.
* ``restaurar``: verifica primero; no pisa datos existentes salvo ``--forzar`` (y entonces los aparta en ``anterior_*``, no los borra).
* ``limpiar``: conserva el más reciente de cada día (14), semana (8) y mes (12), y borra el resto.

Un respaldo que nunca se ha restaurado no es un respaldo: prueba ``restaurar`` en otra carpeta cada mes.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import sqlite3
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Iterable, Optional

PREFIJO = "respaldo_"
BASES = ("negocio.db", "tlapalero.db")
FORMATO = 1


class ErrorRespaldo(RuntimeError):
    pass


def _sha256(ruta: Path) -> str:
    h = hashlib.sha256()
    with open(ruta, "rb") as f:
        for bloque in iter(lambda: f.read(1 << 20), b""):
            h.update(bloque)
    return h.hexdigest()


def _copiar_base(origen: Path, destino: Path) -> None:
    """Copia consistente de una base SQLite en uso (queda como un solo archivo, sin -wal)."""
    src = sqlite3.connect(origen, timeout=30)
    try:
        dst = sqlite3.connect(destino)
        try:
            src.backup(dst)
            dst.execute("PRAGMA journal_mode=DELETE")
        finally:
            dst.close()
    finally:
        src.close()


def _fsync(ruta: Path) -> None:
    fd = os.open(ruta, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def crear_respaldo(datos: Path, destino: Path, *, con_imagenes: bool = False, extra: Iterable[Path] = (),
                   ahora: Optional[datetime] = None) -> Path:
    datos, destino = Path(datos), Path(destino)
    if not (datos / "negocio.db").exists() and not (datos / "tlapalero.db").exists():
        raise ErrorRespaldo(f"No hay datos que respaldar en {datos}")
    destino.mkdir(parents=True, exist_ok=True)
    ahora = ahora or datetime.now()
    nombre = f"{PREFIJO}{ahora:%Y%m%d_%H%M%S}.zip"
    with tempfile.TemporaryDirectory(dir=destino, prefix=".tmp_") as tmp:
        tmp = Path(tmp)
        archivos: dict[str, Path] = {}
        for b in BASES:
            if (datos / b).exists():
                _copiar_base(datos / b, tmp / b)
                archivos[b] = tmp / b
        if (datos / "config.json").exists():
            shutil.copy2(datos / "config.json", tmp / "config.json")
            archivos["config.json"] = tmp / "config.json"
        if con_imagenes and (datos / "imagenes").is_dir():
            for f in sorted((datos / "imagenes").rglob("*")):
                if f.is_file():
                    archivos["imagenes/" + f.relative_to(datos / "imagenes").as_posix()] = f
        info = {"aplicacion": "TlapaleroApp", "formato": FORMATO, "creado_local": ahora.strftime("%Y-%m-%d %H:%M:%S"),
                "con_imagenes": con_imagenes, "archivos": {n: {"sha256": _sha256(p), "bytes": p.stat().st_size} for n, p in archivos.items()}}
        if "negocio.db" in archivos:
            con = sqlite3.connect(archivos["negocio.db"])
            try:
                info["esquema"] = (con.execute("SELECT valor FROM meta WHERE clave='esquema'").fetchone() or [None])[0]
                info["ultimo_cambio"] = con.execute("SELECT COALESCE(MAX(id),0) FROM auditoria").fetchone()[0]
                info["ventas"] = con.execute("SELECT COUNT(*) FROM ventas").fetchone()[0]
            finally:
                con.close()
        zip_tmp = destino / (nombre + ".tmp")
        with zipfile.ZipFile(zip_tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(info, ensure_ascii=False, indent=1))
            for n, p in archivos.items():
                z.write(p, n)
    _fsync(zip_tmp)
    os.chmod(zip_tmp, 0o640)                                  # contiene hashes de contraseñas y datos de clientes: no es de todos
    final = destino / nombre
    zip_tmp.replace(final)                                    # aparece completo o no aparece
    fallos = []
    for d in map(Path, extra):
        try:
            d.mkdir(parents=True, exist_ok=True)
            copia = d / nombre
            shutil.copy2(final, copia)
            os.chmod(copia, 0o640)
            _fsync(copia)
            if _sha256(copia) != _sha256(final):
                fallos.append(f"{d}: la copia no coincide")
        except OSError as e:
            fallos.append(f"{d}: {e}")
    if fallos:
        raise ErrorRespaldo("Respaldo creado en " + str(final) + " pero falló una copia extra: " + "; ".join(fallos))
    return final


def _cadena_auditoria_ok(ruta_db: Path) -> tuple[bool, Optional[int], int]:
    from .core.auditoria import Auditoria
    con = sqlite3.connect(ruta_db)
    con.row_factory = sqlite3.Row
    try:
        prev, n = "0" * 64, 0
        for f in con.execute("SELECT * FROM auditoria ORDER BY id"):
            n += 1
            esperado = Auditoria._hash(prev, [f["fecha_utc"], f["usuario_id"], f["usuario"], f["instancia"], f["accion"], f["entidad"],
                                              f["entidad_id"], f["antes"], f["despues"], f["detalle"]])
            if f["hash_prev"] != prev or f["hash"] != esperado:
                return False, f["id"], n
            prev = f["hash"]
        return True, None, n
    finally:
        con.close()


def verificar_respaldo(ruta: Path) -> dict:
    """{'ok': bool, 'problemas': [...], 'manifiesto': {...}}"""
    ruta, problemas, manifiesto = Path(ruta), [], {}
    try:
        with zipfile.ZipFile(ruta) as z:
            malo = z.testzip()
            if malo:
                problemas.append(f"archivo dañado dentro del zip: {malo}")
            manifiesto = json.loads(z.read("manifest.json"))
            if manifiesto.get("aplicacion") != "TlapaleroApp":
                problemas.append("no es un respaldo de TlapaleroApp")
            with tempfile.TemporaryDirectory() as tmp:
                tmp = Path(tmp)
                for nombre, meta in manifiesto.get("archivos", {}).items():
                    if nombre not in z.namelist():
                        problemas.append(f"falta {nombre}")
                        continue
                    z.extract(nombre, tmp)
                    if _sha256(tmp / nombre) != meta["sha256"]:
                        problemas.append(f"{nombre}: la suma de control no coincide (alterado o dañado)")
                for b in BASES:
                    if (tmp / b).exists():
                        con = sqlite3.connect(tmp / b)
                        try:
                            r = con.execute("PRAGMA integrity_check").fetchone()[0]
                        finally:
                            con.close()
                        if r != "ok":
                            problemas.append(f"{b}: integridad de la base: {r}")
                if (tmp / "negocio.db").exists():
                    ok, mala, n = _cadena_auditoria_ok(tmp / "negocio.db")
                    if not ok:
                        problemas.append(f"la auditoría está alterada (primer registro que no cuadra: {mala} de {n})")
    except (zipfile.BadZipFile, KeyError, json.JSONDecodeError, FileNotFoundError, sqlite3.Error) as e:
        problemas.append(f"no se pudo leer el respaldo: {e}")
    return {"ok": not problemas, "problemas": problemas, "manifiesto": manifiesto}


def restaurar_respaldo(ruta: Path, datos: Path, forzar: bool = False) -> Optional[Path]:
    """Devuelve la carpeta donde se apartaron los datos anteriores (si los había y se forzó)."""
    ruta, datos = Path(ruta), Path(datos)
    v = verificar_respaldo(ruta)
    if not v["ok"]:
        raise ErrorRespaldo("El respaldo NO pasa la verificación; no se restaura: " + "; ".join(v["problemas"]))
    existentes = [n for n in (*BASES, "config.json") if (datos / n).exists()]
    apartados = None
    if existentes:
        if not forzar:
            raise ErrorRespaldo(f"{datos} ya tiene datos ({', '.join(existentes)}). Usa otra carpeta o --forzar "
                                "(los datos actuales se apartan, no se borran). Detén el servidor antes.")
        apartados = datos / f"anterior_{datetime.now():%Y%m%d_%H%M%S}"
        apartados.mkdir(parents=True)
        for n in (*BASES, "config.json", *(b + s for b in BASES for s in ("-wal", "-shm"))):
            if (datos / n).exists():
                shutil.move(str(datos / n), apartados / n)
    datos.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(ruta) as z:
        for n in v["manifiesto"]["archivos"]:
            z.extract(n, datos)
    return apartados


def _fecha_de(p: Path) -> Optional[datetime]:
    try:
        return datetime.strptime(p.stem[len(PREFIJO):], "%Y%m%d_%H%M%S")
    except ValueError:
        return None


def listar_respaldos(destino: Path) -> list[tuple[datetime, Path]]:
    return sorted(((f, p) for p in Path(destino).glob(PREFIJO + "*.zip") if (f := _fecha_de(p))), reverse=True)


def ultimo_respaldo(destino: Path) -> Optional[tuple[Path, float]]:
    r = listar_respaldos(destino)
    return (r[0][1], r[0][1].stat().st_mtime) if r else None


def aplicar_retencion(destino: Path, diarios: int = 14, semanales: int = 8, mensuales: int = 12,
                      ahora: Optional[datetime] = None, simular: bool = False) -> list[Path]:
    """Conserva el más reciente de cada día/semana/mes dentro de su ventana (y siempre el último). Devuelve lo borrado."""
    ahora = ahora or datetime.now()
    items = listar_respaldos(destino)                         # más recientes primero
    conservar: set[Path] = {items[0][1]} if items else set()
    dias, semanas, meses = set(), set(), set()
    for f, p in items:
        edad = (ahora.date() - f.date()).days
        if edad < diarios and f.date() not in dias:
            dias.add(f.date())
            conservar.add(p)
        if edad < semanales * 7 and f.isocalendar()[:2] not in semanas:
            semanas.add(f.isocalendar()[:2])
            conservar.add(p)
        if edad < mensuales * 31 and (f.year, f.month) not in meses:
            meses.add((f.year, f.month))
            conservar.add(p)
    borrar = [p for _, p in items if p not in conservar]
    if not simular:
        for p in borrar:
            p.unlink()
    return borrar


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="tlapalero.respaldo", description="Respaldos de la tlapalería")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("crear")
    c.add_argument("--datos", default=os.environ.get("TLAPALERO_DATOS"))
    c.add_argument("--destino", default=os.environ.get("TLAPALERO_RESPALDOS"))
    c.add_argument("--extra", action="append", default=[], help="copia idéntica en otra carpeta (USB, nube sincronizada…); se puede repetir")
    c.add_argument("--con-imagenes", action="store_true")
    v = sub.add_parser("verificar")
    v.add_argument("archivo")
    r = sub.add_parser("restaurar")
    r.add_argument("archivo")
    r.add_argument("--datos", required=True)
    r.add_argument("--forzar", action="store_true")
    l = sub.add_parser("limpiar")
    l.add_argument("--destino", default=os.environ.get("TLAPALERO_RESPALDOS"))
    l.add_argument("--simular", action="store_true")
    a = ap.parse_args(argv)
    try:
        if a.cmd == "crear":
            from .paths import resolver_rutas
            datos = resolver_rutas(a.datos).datos
            extras = list(a.extra) + [x for x in os.environ.get("TLAPALERO_RESPALDO_EXTRA", "").split(":") if x]
            f = crear_respaldo(datos, Path(a.destino or datos / "respaldos"), con_imagenes=a.con_imagenes, extra=map(Path, extras))
            rep = verificar_respaldo(f)
            print(f"{'✓' if rep['ok'] else '✗'} {f}  ({f.stat().st_size / 1e6:.1f} MB; cambios hasta {rep['manifiesto'].get('ultimo_cambio')}, "
                  f"{rep['manifiesto'].get('ventas')} ventas)")
            for p in rep["problemas"]:
                print("  ✗", p)
            return 0 if rep["ok"] else 1
        if a.cmd == "verificar":
            rep = verificar_respaldo(Path(a.archivo))
            print("✓ Respaldo íntegro" if rep["ok"] else "✗ Respaldo con problemas:")
            for p in rep["problemas"]:
                print("  •", p)
            return 0 if rep["ok"] else 1
        if a.cmd == "restaurar":
            apartados = restaurar_respaldo(Path(a.archivo), Path(a.datos), a.forzar)
            print(f"✓ Restaurado en {a.datos}" + (f". Lo anterior quedó en {apartados}" if apartados else ""))
            return 0
        if a.cmd == "limpiar":
            borrados = aplicar_retencion(Path(a.destino), simular=a.simular)
            print(f"{'Se borrarían' if a.simular else 'Borrados'} {len(borrados)} respaldo(s) antiguos")
            return 0
    except ErrorRespaldo as e:
        print(f"✗ {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
