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
    minimo      INTEGER,                     -- NULL = usar el mínimo global
    nota        TEXT NOT NULL DEFAULT '',    -- nota de producto: dónde está guardado, para quién es, etc.
    gran_venta  INTEGER                      -- cuánto tener por si cae un pedido grande (NULL = el doble del mínimo)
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
CREATE TABLE IF NOT EXISTS ordenes_compra (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha         TEXT NOT NULL,
    proveedor_id  INTEGER,
    proveedor     TEXT NOT NULL DEFAULT '',          -- nombre al momento de pedir
    nota          TEXT NOT NULL DEFAULT '',
    estado        TEXT NOT NULL DEFAULT 'abierta',   -- 'abierta' | 'completa' | 'cerrada' | 'cancelada'
    con_faltante  INTEGER NOT NULL DEFAULT 0,        -- llegó algo pero falta material: recordar al proveedor
    cerrada_en    TEXT
);
CREATE TABLE IF NOT EXISTS orden_items (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    orden_id  INTEGER NOT NULL REFERENCES ordenes_compra(id),
    codigo    TEXT NOT NULL,
    pedida    INTEGER NOT NULL,                      -- 0 = llegó sin estar en el pedido
    recibida  INTEGER NOT NULL DEFAULT 0,
    UNIQUE(orden_id, codigo)
);
CREATE TABLE IF NOT EXISTS recepciones (
    id        INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha     TEXT NOT NULL,
    usuario   TEXT NOT NULL DEFAULT '',
    orden_id  INTEGER,                               -- NULL = ingreso sin pedido
    nota      TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS recepcion_items (
    recepcion_id  INTEGER NOT NULL REFERENCES recepciones(id),
    codigo        TEXT NOT NULL,
    cantidad      INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS orden_log (
    id            INTEGER PRIMARY KEY AUTOINCREMENT,
    fecha         TEXT NOT NULL,
    orden_id      INTEGER,
    recepcion_id  INTEGER,
    codigo        TEXT NOT NULL DEFAULT '',
    tipo          TEXT NOT NULL,   -- recibido | excedente | no_pedido | faltante | sin_pedido | pedido | cerrada | cancelada
    cantidad      INTEGER NOT NULL DEFAULT 0,
    detalle       TEXT NOT NULL DEFAULT ''
);
CREATE INDEX IF NOT EXISTS idx_log_orden ON orden_log(orden_id);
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
-- Sesiones del servidor: sobreviven a un reinicio (se guarda solo el hash del token, nunca el token).
-- Fase 4: direcciones (hasta 3 por cliente, con coordenadas para el mapa) y subrogados (a quién se le vende en nombre del cliente)
CREATE TABLE IF NOT EXISTS cliente_direcciones (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id  INTEGER NOT NULL REFERENCES clientes(id),
    etiqueta    TEXT NOT NULL DEFAULT '',
    direccion   TEXT NOT NULL,
    referencia  TEXT NOT NULL DEFAULT '',
    lat         REAL,
    lng         REAL,
    activo      INTEGER NOT NULL DEFAULT 1,
    creado      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_dir_cliente ON cliente_direcciones(cliente_id);
CREATE TABLE IF NOT EXISTS cliente_subrogados (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    cliente_id  INTEGER NOT NULL REFERENCES clientes(id),
    nombre      TEXT NOT NULL,
    telefono    TEXT NOT NULL DEFAULT '',
    notas       TEXT NOT NULL DEFAULT '',
    activo      INTEGER NOT NULL DEFAULT 1,
    creado      TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_sub_cliente ON cliente_subrogados(cliente_id);
-- Fase 5/6: pagos de ventas (anticipos, abonos, liquidación) y de pedidos a proveedores. Nunca se borran: se anulan.
CREATE TABLE IF NOT EXISTS pagos (
    id       INTEGER PRIMARY KEY AUTOINCREMENT,
    tipo     TEXT NOT NULL,                         -- 'venta' | 'orden'
    ref      INTEGER NOT NULL,                      -- folio de la venta o id del pedido
    monto    REAL NOT NULL,
    fecha    TEXT NOT NULL,
    metodo   TEXT NOT NULL DEFAULT '',
    nota     TEXT NOT NULL DEFAULT '',
    usuario  TEXT NOT NULL DEFAULT '',
    anulado  INTEGER NOT NULL DEFAULT 0
);
CREATE INDEX IF NOT EXISTS idx_pagos_ref ON pagos(tipo, ref);
CREATE TABLE IF NOT EXISTS sesiones_servidor (
    token_hash TEXT PRIMARY KEY,
    usuario_id INTEGER NOT NULL,
    inicio     TEXT NOT NULL,
    expira     REAL NOT NULL                                  -- segundos desde 1970 (hora del reloj)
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
CREATE TABLE IF NOT EXISTS codigos_externos (   -- biblioteca de códigos de barras de fabricantes (Truper, etc.)
    gtin           TEXT PRIMARY KEY,         -- forma canónica de 14 dígitos (EAN-8/UPC-A/EAN-13/GTIN-14 rellenados con ceros)
    codigo         TEXT NOT NULL,            -- como se imprime (8, 12, 13 o 14 dígitos)
    descripcion    TEXT NOT NULL,
    marca          TEXT NOT NULL DEFAULT '',
    referencia     TEXT NOT NULL DEFAULT '', -- modelo / clave del fabricante
    codigo_interno TEXT NOT NULL DEFAULT '', -- producto del catálogo al que equivale ('' = sin vincular)
    fuente         TEXT NOT NULL DEFAULT '',
    creado         TEXT NOT NULL,
    actualizado    TEXT NOT NULL
) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS idx_ext_interno ON codigos_externos(codigo_interno);
CREATE TABLE IF NOT EXISTS solicitudes (       -- llaves de idempotencia: repetir una petición no repite el efecto
    id         TEXT PRIMARY KEY,
    usuario_id INTEGER,
    creada     TEXT NOT NULL,
    respuesta  TEXT NOT NULL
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

VERSION_ESQUEMA = 6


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
        if version < 5:                      # códigos externos y solicitudes: las tablas las crea _ESQUEMA
            self.set_meta("esquema", "5")
        if version < 6:                      # pedidos realizados e ingreso con cotejo: las tablas las crea _ESQUEMA
            self.set_meta("esquema", "6")
        if version < 7:                      # nota de producto en el inventario
            if "nota" not in {f["name"] for f in self.consultar("PRAGMA table_info(inventario)")}:
                self.ejecutar("ALTER TABLE inventario ADD COLUMN nota TEXT NOT NULL DEFAULT ''")
            self.set_meta("esquema", "7")
        if version < 8:                      # sesiones persistentes: la tabla la crea _ESQUEMA
            self.set_meta("esquema", "8")
        if version < 9:                      # «gran venta» aprobada desde las sugerencias de stock
            if "gran_venta" not in {f["name"] for f in self.consultar("PRAGMA table_info(inventario)")}:
                self.ejecutar("ALTER TABLE inventario ADD COLUMN gran_venta INTEGER")
            self.set_meta("esquema", "9")
        if version < 10:                     # clientes con crédito, ventas a domicilio/con pago diferido, pedidos con costo, exportaciones
            for tabla, col, ddl in (
                    ("clientes", "credito", "TEXT NOT NULL DEFAULT 'no_habilitado'"),      # habilitado | no_habilitado | a_revision
                    ("clientes", "credito_nota", "TEXT NOT NULL DEFAULT ''"),
                    ("ventas", "entrega", "TEXT NOT NULL DEFAULT 'mostrador'"),            # mostrador | domicilio
                    ("ventas", "direccion_json", "TEXT"),
                    ("ventas", "estado_pago", "TEXT NOT NULL DEFAULT 'pagado'"),           # pagado | a_cuenta | contra_entrega | pago_posterior
                    ("ventas", "fecha_promesa", "TEXT"),
                    ("ventas", "subrogado", "TEXT NOT NULL DEFAULT ''"),
                    ("ventas", "exportaciones", "INTEGER NOT NULL DEFAULT 0"),
                    ("ordenes_compra", "costo_total", "REAL"),
                    ("ordenes_compra", "fecha_pago_aprox", "TEXT")):
                if col not in {f["name"] for f in self.consultar(f"PRAGMA table_info({tabla})")}:
                    self.ejecutar(f"ALTER TABLE {tabla} ADD COLUMN {col} {ddl}")
            if "exportada_en" in {f["name"] for f in self.consultar("PRAGMA table_info(ventas)")}:
                self.ejecutar("UPDATE ventas SET exportaciones=1 WHERE exportada_en IS NOT NULL AND exportaciones=0")
            self.set_meta("esquema", "10")
        if version < 11:                     # quién atendió la venta (sale en el ticket y en la nota)
            if "atendio" not in {f["name"] for f in self.consultar("PRAGMA table_info(ventas)")}:
                self.ejecutar("ALTER TABLE ventas ADD COLUMN atendio TEXT NOT NULL DEFAULT ''")
            self.set_meta("esquema", "11")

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
