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
CREATE TABLE IF NOT EXISTS clientes (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre        TEXT NOT NULL,
    rfc           TEXT NOT NULL DEFAULT '',
    razon_social  TEXT NOT NULL DEFAULT '',
    regimen_fiscal TEXT NOT NULL DEFAULT '',
    uso_cfdi      TEXT NOT NULL DEFAULT '',
    cp_fiscal     TEXT NOT NULL DEFAULT '',
    email         TEXT NOT NULL DEFAULT '',
    telefono      TEXT NOT NULL DEFAULT '',
    direccion     TEXT NOT NULL DEFAULT '',
    notas         TEXT NOT NULL DEFAULT '',
    activo        INTEGER NOT NULL DEFAULT 1,
    creado        TEXT NOT NULL,
    actualizado   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS proveedores (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre        TEXT NOT NULL,
    rfc           TEXT NOT NULL DEFAULT '',
    contacto      TEXT NOT NULL DEFAULT '',
    telefono      TEXT NOT NULL DEFAULT '',
    email         TEXT NOT NULL DEFAULT '',
    direccion     TEXT NOT NULL DEFAULT '',
    condiciones   TEXT NOT NULL DEFAULT '',
    notas         TEXT NOT NULL DEFAULT '',
    activo        INTEGER NOT NULL DEFAULT 1,
    creado        TEXT NOT NULL,
    actualizado   TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS usuarios (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    usuario            TEXT NOT NULL UNIQUE COLLATE NOCASE,
    clave_hash         TEXT NOT NULL,
    rol                TEXT NOT NULL DEFAULT 'usuario',      -- 'root' | 'usuario'
    activo             INTEGER NOT NULL DEFAULT 1,
    creado             TEXT NOT NULL,
    ultimo_acceso      TEXT,
    intentos_fallidos  INTEGER NOT NULL DEFAULT 0,
    bloqueado_hasta    TEXT,
    debe_cambiar_clave INTEGER NOT NULL DEFAULT 0
);
CREATE UNIQUE INDEX IF NOT EXISTS un_solo_root ON usuarios(rol) WHERE rol='root';
CREATE TABLE IF NOT EXISTS auditoria (        -- solo se AGREGA: nunca se edita ni se borra
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha_utc   TEXT NOT NULL,
    usuario_id  INTEGER,
    usuario     TEXT NOT NULL,
    instancia   TEXT NOT NULL DEFAULT '',
    accion      TEXT NOT NULL,
    entidad     TEXT NOT NULL DEFAULT '',
    entidad_id  TEXT NOT NULL DEFAULT '',
    antes       TEXT,
    despues     TEXT,
    detalle     TEXT NOT NULL DEFAULT '',
    hash_prev   TEXT NOT NULL,
    hash        TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_aud_fecha ON auditoria(fecha_utc);
CREATE INDEX IF NOT EXISTS idx_aud_usuario ON auditoria(usuario_id);
CREATE INDEX IF NOT EXISTS idx_aud_accion ON auditoria(accion);
CREATE TABLE IF NOT EXISTS sat_claves (       -- ajustes del usuario a las claves SAT sugeridas
    alcance  TEXT NOT NULL,                  -- 'material' | 'producto'
    ref      TEXT NOT NULL,                  -- 1.er carácter del código, o el código completo
    clave    TEXT NOT NULL,                  -- ClaveProdServ (8 dígitos)
    unidad   TEXT NOT NULL DEFAULT '',       -- ClaveUnidad opcional (si vacío, se calcula)
    PRIMARY KEY (alcance, ref)
) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS cortes (          -- cortes de «público general» ya exportados para facturar
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha       TEXT NOT NULL,
    desde       TEXT NOT NULL,
    hasta       TEXT NOT NULL,
    ventas      INTEGER NOT NULL,
    total       REAL NOT NULL,
    archivo     TEXT NOT NULL DEFAULT ''
);
"""

VERSION_ESQUEMA = 4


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
        self._con.execute("PRAGMA synchronous=FULL")
        self._con.executescript(_ESQUEMA)
        self._migrar()

    def _migrar(self) -> None:
        """Actualiza bases creadas con versiones anteriores sin perder datos."""
        version = int(self.get_meta("esquema", "1"))
        if version < 2:
            columnas = {f["name"] for f in self.consultar("PRAGMA table_info(ventas)")}
            nuevas = (("tipo", "TEXT NOT NULL DEFAULT 'publico'"),   # 'publico' | 'factura'
                      ("cliente_id", "INTEGER"),
                      ("cliente_json", "TEXT"),                       # datos fiscales congelados al vender
                      ("corte_id", "INTEGER"),                        # corte de público general que la incluyó
                      ("exportada_en", "TEXT"))                       # cuándo se exportó para facturar
            for nombre, ddl in nuevas:
                if nombre not in columnas:
                    self.ejecutar(f"ALTER TABLE ventas ADD COLUMN {nombre} {ddl}")
            self.ejecutar("CREATE INDEX IF NOT EXISTS idx_ventas_tipo ON ventas(tipo, estado)")
            self.set_meta("esquema", "2")
        if version < 3:                      # usuarios y auditoría: las tablas las crea _ESQUEMA
            self.set_meta("esquema", "3")
        if version < 4:                      # contraseña provisional, descuento en efectivo, claves SAT
            for tabla, col, ddl in (("usuarios", "clave_provisional", "INTEGER NOT NULL DEFAULT 0"),
                                    ("ventas", "descuento", "REAL NOT NULL DEFAULT 0"),
                                    ("venta_items", "descuento", "REAL NOT NULL DEFAULT 0")):
                if col not in {f["name"] for f in self.consultar(f"PRAGMA table_info({tabla})")}:
                    self.ejecutar(f"ALTER TABLE {tabla} ADD COLUMN {col} {ddl}")
            self.set_meta("esquema", "4")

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
