"""Persistencia de inventario, lista de pedidos y ventas en SQLite (archivo ``negocio.db``).

Igual que los precios: cada operación se confirma al instante y las operaciones compuestas
(por ejemplo, confirmar una venta: folio + renglones + descuento de existencias) corren en UNA
transacción, de modo que o se aplica todo o no se aplica nada.

Esta capa solo sabe de tablas; las reglas (umbrales, alertas, validaciones) viven en ``core/``.
"""
from __future__ import annotations

import sqlite3
import threading
from contextlib import contextmanager
from datetime import datetime
from pathlib import Path
from typing import Any, Iterator, Sequence

_ESQUEMA = """
CREATE TABLE IF NOT EXISTS inventario (
    codigo      TEXT PRIMARY KEY,
    existencia  INTEGER NOT NULL,
    minimo      INTEGER                      -- NULL = usar el mínimo global
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS movimientos (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha       TEXT NOT NULL,
    codigo      TEXT NOT NULL,
    delta       INTEGER NOT NULL,
    resultante  INTEGER NOT NULL,
    motivo      TEXT NOT NULL,
    referencia  TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_mov_codigo ON movimientos(codigo);
CREATE TABLE IF NOT EXISTS pedidos (
    codigo      TEXT PRIMARY KEY,
    motivo      TEXT NOT NULL,               -- 'agotado' | 'por_agotarse'
    existencia  INTEGER NOT NULL,            -- existencia cuando se agregó / última evaluación
    minimo      INTEGER NOT NULL,
    cantidad    INTEGER NOT NULL,            -- cantidad sugerida a pedir (editable)
    estado      TEXT NOT NULL DEFAULT 'pendiente',   -- 'pendiente' | 'pedido'
    fecha       TEXT NOT NULL
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ventas (
    folio       INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha       TEXT NOT NULL,
    total       REAL NOT NULL,
    cliente     TEXT NOT NULL DEFAULT '',
    pago        TEXT NOT NULL DEFAULT 'efectivo',
    nota        TEXT NOT NULL DEFAULT '',
    estado      TEXT NOT NULL DEFAULT 'activa',      -- 'activa' | 'cancelada'
    cancelada_en TEXT,
    motivo_cancelacion TEXT
);
CREATE INDEX IF NOT EXISTS idx_ventas_fecha ON ventas(fecha);
CREATE TABLE IF NOT EXISTS venta_items (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    folio       INTEGER NOT NULL REFERENCES ventas(folio),
    codigo      TEXT NOT NULL,
    descripcion TEXT NOT NULL,
    cantidad    INTEGER NOT NULL,
    precio      REAL NOT NULL,
    subtotal    REAL NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_items_folio ON venta_items(folio);
CREATE TABLE IF NOT EXISTS meta (
    clave TEXT PRIMARY KEY,
    valor TEXT NOT NULL
);
"""


def ahora() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class NegocioStore:
    def __init__(self, ruta: Path):
        self.ruta = Path(ruta)
        self.ruta.parent.mkdir(parents=True, exist_ok=True)
        self._lock = threading.RLock()
        self._prof = 0
        self._con = sqlite3.connect(self.ruta, check_same_thread=False, isolation_level=None)
        self._con.row_factory = sqlite3.Row
        self._con.execute("PRAGMA journal_mode=WAL")
        self._con.execute("PRAGMA synchronous=NORMAL")
        self._con.executescript(_ESQUEMA)

    def cerrar(self) -> None:
        with self._lock:
            self._con.close()

    # ------------------------------------------------------------ transacciones
    @contextmanager
    def transaccion(self) -> Iterator[None]:
        """Agrupa escrituras: se confirman juntas o se revierten juntas. Admite anidamiento."""
        with self._lock:
            self._prof += 1
            if self._prof == 1:
                self._con.execute("BEGIN IMMEDIATE")
            try:
                yield
            except BaseException:
                if self._prof == 1:
                    self._con.execute("ROLLBACK")
                raise
            else:
                if self._prof == 1:
                    self._con.execute("COMMIT")
            finally:
                self._prof -= 1

    def ejecutar(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            return self._con.execute(sql, params)

    def consultar(self, sql: str, params: Sequence[Any] = ()) -> list[sqlite3.Row]:
        with self._lock:
            return self._con.execute(sql, params).fetchall()

    def uno(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Row | None:
        with self._lock:
            return self._con.execute(sql, params).fetchone()

    # --------------------------------------------------------------------- meta
    def get_meta(self, clave: str, defecto: str | None = None) -> str | None:
        fila = self.uno("SELECT valor FROM meta WHERE clave=?", (clave,))
        return fila["valor"] if fila else defecto

    def set_meta(self, clave: str, valor: str) -> None:
        self.ejecutar("INSERT INTO meta(clave, valor) VALUES(?,?) "
                      "ON CONFLICT(clave) DO UPDATE SET valor=excluded.valor", (clave, str(valor)))
