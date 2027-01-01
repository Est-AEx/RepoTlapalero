"""Persistencia de precios en SQLite.

Por qué SQLite y no un JSON:
  * El universo de códigos es de ~750 mil combinaciones; reescribir un JSON de
    13 MB en cada edición es lento y riesgoso.
  * Cada cambio se confirma (COMMIT) al instante: si se cierra la app o se va la
    luz, lo ya capturado sigue ahí.
  * Las ediciones masivas son una sola transacción (o se aplican todas o ninguna).

Convención: solo se guardan códigos con precio > 0. Un código sin fila vale 0.0
("sin precio"), igual que en el prototipo.

Historial: cada cambio queda en ``historial`` agrupado por lote, lo que permite
deshacer la última operación masiva.
"""
from __future__ import annotations

import json
import sqlite3
import threading
from datetime import datetime
from pathlib import Path
from typing import Iterable, Iterator, Mapping

ALFABETO = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
HEX = "0123456789ABCDEF"

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS precios (
    codigo TEXT PRIMARY KEY,
    precio REAL NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS historial (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    lote     INTEGER NOT NULL,
    codigo   TEXT NOT NULL,
    anterior REAL NOT NULL,
    nuevo    REAL NOT NULL,
    fecha    TEXT NOT NULL,
    origen   TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_historial_lote ON historial(lote);
CREATE INDEX IF NOT EXISTS idx_historial_codigo ON historial(codigo);
CREATE TABLE IF NOT EXISTS meta (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
"""


def _ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def universo_codigos() -> Iterator[str]:
    """Todas las combinaciones del esquema del prototipo (material 0-Z, subtipo 00-ZZ, medida 0-F)."""
    for m in ALFABETO:
        for a in ALFABETO:
            for b in ALFABETO:
                for med in HEX:
                    yield f"{m}{a}{b}{med}"


class PriceStore:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._con = sqlite3.connect(self.ruta, check_same_thread=False, isolation_level=None)
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA synchronous=FULL")
        self._con.executescript(_ESQUEMA)

    def cerrar(self) -> None:
        with self._lock:
            self._con.close()

    # ---------------------------------------------------------------- lectura
    def get(self, codigo: str) -> float:
        with self._lock:
            fila = self._con.execute("SELECT precio FROM precios WHERE codigo=?", (codigo,)).fetchone()
        return float(fila[0]) if fila else 0.0

    def get_muchos(self, codigos: Iterable[str]) -> dict[str, float]:
        codigos = list(codigos)
        salida: dict[str, float] = {}
        with self._lock:
            for i in range(0, len(codigos), 500):
                lote = codigos[i:i + 500]
                q = ",".join("?" * len(lote))
                for cod, precio in self._con.execute(
                        f"SELECT codigo, precio FROM precios WHERE codigo IN ({q})", lote):
                    salida[cod] = float(precio)
        return {c: salida.get(c, 0.0) for c in codigos}

    def items(self, prefijo: str = "") -> list[tuple[str, float]]:
        with self._lock:
            if prefijo:
                return [(c, float(p)) for c, p in self._con.execute(
                    "SELECT codigo, precio FROM precios WHERE codigo LIKE ? ORDER BY codigo",
                    (prefijo + "%",))]
            return [(c, float(p)) for c, p in self._con.execute(
                "SELECT codigo, precio FROM precios ORDER BY codigo")]

    def get_meta(self, clave: str):
        with self._lock:
            fila = self._con.execute("SELECT valor FROM meta WHERE clave=?", (clave,)).fetchone()
        return fila[0] if fila else None

    def set_meta(self, clave: str, valor: str) -> None:
        with self._lock:
            self._con.execute(
                "INSERT INTO meta(clave, valor) VALUES(?,?) ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor",
                (clave, valor))

    def copiar_exacto(self, items: Iterable[tuple[str, float]]) -> None:
        """Copia de lectura (escritorio conectado): deja EXACTAMENTE estos precios, sin tocar el historial."""
        with self._lock:
            self._con.execute("BEGIN")
            try:
                self._con.execute("DELETE FROM precios")
                self._con.executemany("INSERT INTO precios(codigo, precio) VALUES(?,?)", [(c, float(p)) for c, p in items])
                self._con.execute("COMMIT")
            except BaseException:
                self._con.execute("ROLLBACK")
                raise

    def version(self) -> str:
        """Cambia cada vez que cambia algún precio (última entrada del historial + cantidad de precios)."""
        with self._lock:
            ult = self._con.execute("SELECT COALESCE(MAX(id), 0) FROM historial").fetchone()[0]
            n = self._con.execute("SELECT COUNT(*) FROM precios").fetchone()[0]
        return f"{ult}.{n}"

    def contar(self) -> int:
        """Cantidad de códigos con precio > 0."""
        with self._lock:
            return self._con.execute("SELECT COUNT(*) FROM precios").fetchone()[0]

    # -------------------------------------------------------------- escritura
    def set(self, codigo: str, precio: float, origen: str = "manual") -> int:
        return self.set_muchos({codigo: precio}, origen)

    def set_muchos(self, cambios: Mapping[str, float], origen: str = "manual") -> int:
        """Aplica varios precios en UNA transacción y devuelve el id de lote (0 si no cambió nada)."""
        if not cambios:
            return 0
        for cod, p in cambios.items():
            if float(p) < 0:
                raise ValueError(f"Precio negativo para {cod}: {p}")
        with self._lock:
            actuales = self.get_muchos(cambios.keys())
            efectivos = {c: round(float(p), 2) for c, p in cambios.items()
                         if round(float(p), 2) != actuales[c]}
            if not efectivos:
                return 0
            lote = (self._con.execute("SELECT COALESCE(MAX(lote),0) FROM historial").fetchone()[0]) + 1
            fecha = _ahora()
            self._con.execute("BEGIN")
            try:
                for cod, nuevo in efectivos.items():
                    if nuevo == 0:
                        self._con.execute("DELETE FROM precios WHERE codigo=?", (cod,))
                    else:
                        self._con.execute(
                            "INSERT INTO precios(codigo, precio) VALUES(?,?) "
                            "ON CONFLICT(codigo) DO UPDATE SET precio=excluded.precio", (cod, nuevo))
                    self._con.execute(
                        "INSERT INTO historial(lote, codigo, anterior, nuevo, fecha, origen) VALUES(?,?,?,?,?,?)",
                        (lote, cod, actuales[cod], nuevo, fecha, origen))
                self._con.execute(
                    "INSERT INTO meta(clave, valor) VALUES('ultima_actualizacion', ?) "
                    "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (fecha,))
                self._con.execute("COMMIT")
            except BaseException:
                self._con.execute("ROLLBACK")
                raise
            return lote

    def ultimo_lote(self) -> int:
        with self._lock:
            return self._con.execute("SELECT COALESCE(MAX(lote),0) FROM historial").fetchone()[0]

    def deshacer_lote(self, lote: int | None = None) -> int:
        """Revierte un lote (por defecto el último que no sea ya una reversión). Devuelve filas revertidas."""
        with self._lock:
            if lote is None:
                fila = self._con.execute(
                    "SELECT MAX(lote) FROM historial "
                    "WHERE origen NOT LIKE 'deshacer:%' AND origen NOT LIKE 'deshecho:%'").fetchone()
                lote = fila[0]
            if not lote:
                return 0
            filas = self._con.execute(
                "SELECT codigo, anterior FROM historial "
                "WHERE lote=? AND origen NOT LIKE 'deshacer:%' AND origen NOT LIKE 'deshecho:%'",
                (lote,)).fetchall()
            if not filas:
                return 0
            self.set_muchos({c: a for c, a in filas}, origen=f"deshacer:{lote}")
            # marcar el lote original como revertido para no deshacerlo dos veces
            self._con.execute("UPDATE historial SET origen = 'deshecho:' || origen WHERE lote=?", (lote,))
            return len(filas)

    def historial_codigo(self, codigo: str, limite: int = 20) -> list[tuple[str, float, float, str]]:
        with self._lock:
            return [(f, float(a), float(n), o) for f, a, n, o in self._con.execute(
                "SELECT fecha, anterior, nuevo, origen FROM historial WHERE codigo=? "
                "ORDER BY id DESC LIMIT ?", (codigo, limite))]

    # --------------------------------------------------- importar / exportar
    def importar_json(self, ruta: Path, origen: str = "importar_json") -> int:
        """Importa un precios.json del prototipo (formato {"precios": {codigo: precio}})."""
        with open(ruta, "r", encoding="utf-8") as f:
            datos = json.load(f)
        precios = datos.get("precios", datos)
        return self.reemplazar_todo({str(c).upper(): float(p) for c, p in precios.items()}, origen)

    def reemplazar_todo(self, precios: Mapping[str, float], origen: str = "importar") -> int:
        """Carga masiva rápida (sin historial por código): solo guarda los > 0."""
        filas = [(c, round(float(p), 2)) for c, p in precios.items() if float(p) > 0]
        with self._lock:
            self._con.execute("BEGIN")
            try:
                self._con.execute("DELETE FROM precios")
                self._con.executemany("INSERT INTO precios(codigo, precio) VALUES(?,?)", filas)
                self._con.execute(
                    "INSERT INTO meta(clave, valor) VALUES('ultima_actualizacion', ?) "
                    "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (_ahora(),))
                self._con.execute(
                    "INSERT INTO meta(clave, valor) VALUES('origen_carga', ?) "
                    "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (origen,))
                self._con.execute("COMMIT")
            except BaseException:
                self._con.execute("ROLLBACK")
                raise
        return len(filas)

    def exportar_json(self, ruta: Path) -> int:
        """Escribe un precios.json COMPATIBLE con el prototipo (todos los códigos del universo, 0.0 si no hay precio)."""
        with self._lock:
            existentes = {c: float(p) for c, p in self._con.execute("SELECT codigo, precio FROM precios")}
            ult = self._con.execute("SELECT valor FROM meta WHERE clave='ultima_actualizacion'").fetchone()
        todos = {c: existentes.get(c, 0.0) for c in universo_codigos()}
        # códigos con precio fuera del universo estándar (por si el usuario creó algo especial)
        for c, p in existentes.items():
            todos.setdefault(c, p)
        datos = {
            "_metadata": {
                "version": "1.0",
                "ultima_actualizacion": ult[0] if ult else _ahora(),
                "total_codigos_con_precio": len(todos),
                "total_codigos": len(todos),
            },
            "precios": todos,
        }
        with open(ruta, "w", encoding="utf-8") as f:
            json.dump(datos, f, indent=2, ensure_ascii=False)
        return len(todos)

    def exportar_csv(self, ruta: Path) -> int:
        import csv
        filas = self.items()
        with open(ruta, "w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["codigo", "precio"])
            w.writerows(filas)
        return len(filas)

    def importar_csv(self, ruta: Path, origen: str = "importar_csv") -> tuple[int, list[str]]:
        """Lee CSV 'codigo,precio' (con o sin encabezado). Devuelve (aplicados, errores)."""
        import csv
        cambios: dict[str, float] = {}
        errores: list[str] = []
        with open(ruta, "r", encoding="utf-8-sig", newline="") as f:
            for n, fila in enumerate(csv.reader(f), start=1):
                if not fila or fila[0].strip().startswith("#"):
                    continue
                if n == 1 and fila[0].strip().lower() == "codigo":
                    continue
                try:
                    cod = fila[0].strip().upper()
                    precio = float(fila[1].strip().replace("$", "").replace(",", ""))
                    if len(cod) != 4:
                        raise ValueError("código debe tener 4 caracteres")
                    cambios[cod] = precio
                except (IndexError, ValueError) as e:
                    errores.append(f"línea {n}: {e}")
        if cambios:
            self.set_muchos(cambios, origen)
        return len(cambios), errores
