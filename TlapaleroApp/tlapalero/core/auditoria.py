"""Bitácora de auditoría: quién hizo qué y cuándo (y permisos por función).

* ``Auditoria.registrar`` agrega una fila a ``auditoria``. Cada fila guarda el hash de la anterior (cadena), de modo
  que alterar o borrar una fila vieja se detecta con ``verificar()``.
* ``instrumentar(app)`` envuelve los métodos que MODIFICAN datos. Cada envoltura: (1) exige sesión / rol si ya hay
  usuarios, (2) ejecuta el método y escribe la auditoría en la MISMA transacción (o quedan ambos, o ninguno) y
  (3) no registra nada si el método falla. Las importaciones masivas dejan UN solo registro resumen.
* Lo marcado ``root=True`` solo lo puede hacer el root (propuesta de permisos; se ajusta en ``INSTRUMENTADOS``).
"""
from __future__ import annotations

import functools
import hashlib
import json
import uuid
from pathlib import Path
from typing import Any, Callable, Optional

from .carteras import escribir_tabla
from .usuarios import ErrorAuth, utc_texto

COLUMNAS = ["id", "fecha_utc", "usuario", "instancia", "accion", "entidad", "entidad_id", "detalle", "antes", "despues"]


def _json(x) -> Optional[str]:
    return None if x is None else json.dumps(x, ensure_ascii=False, sort_keys=True, default=str)


class Auditoria:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio
        self._instancia: Optional[str] = None

    @property
    def instancia(self) -> str:
        """Identificador de ESTA computadora/instalación (archivo local; en la nube cada instancia tendrá el suyo)."""
        if self._instancia is None:
            ruta = Path(self.app.rutas.datos) / "instancia.id"
            if not ruta.exists():
                ruta.write_text(uuid.uuid4().hex[:8], encoding="utf-8")
            self._instancia = ruta.read_text(encoding="utf-8").strip()
        return self._instancia

    @staticmethod
    def _hash(prev: str, campos: list) -> str:
        return hashlib.sha256((prev + json.dumps(campos, ensure_ascii=False, separators=(",", ":"))).encode("utf-8")).hexdigest()

    def registrar(self, accion: str, entidad: str = "", entidad_id: str = "", antes: Any = None, despues: Any = None,
                  detalle: str = "", actor: Optional[tuple] = None) -> int:
        s = self.app.sesion
        uid, nombre = actor if actor is not None else ((s.usuario_id, s.usuario) if s else (None, "(sin sesión)"))
        with self.db.transaccion():
            ult = self.db.uno("SELECT hash FROM auditoria ORDER BY id DESC LIMIT 1")
            prev = ult["hash"] if ult else "0" * 64
            fecha = utc_texto()
            a, d = _json(antes), _json(despues)
            h = self._hash(prev, [fecha, uid, nombre, self.instancia, accion, entidad, str(entidad_id), a, d, detalle])
            cur = self.db.ejecutar(
                "INSERT INTO auditoria(fecha_utc, usuario_id, usuario, instancia, accion, entidad, entidad_id, antes, despues, "
                "detalle, hash_prev, hash) VALUES(?,?,?,?,?,?,?,?,?,?,?,?)",
                (fecha, uid, nombre, self.instancia, accion, entidad, str(entidad_id), a, d, detalle, prev, h))
            return cur.lastrowid

    # ------------------------------------------------------------------ consulta (solo root)
    def listar(self, usuario: str = "", accion: str = "", entidad: str = "", desde: str = "", hasta: str = "",
               texto: str = "", limite: int = 500) -> list[dict]:
        """Fechas en UTC («AAAA-MM-DD»). ``accion`` y ``texto`` filtran por «contiene»."""
        self.app.exigir("ver la auditoría", solo_root=True)
        sql, p = "SELECT * FROM auditoria WHERE 1=1", []
        if usuario:
            sql += " AND usuario=? COLLATE NOCASE"
            p.append(usuario)
        if accion:
            sql += " AND accion LIKE ?"
            p.append(f"%{accion}%")
        if entidad:
            sql += " AND entidad=?"
            p.append(entidad)
        if desde:
            sql += " AND fecha_utc>=?"
            p.append(desde + " 00:00:00" if len(desde) == 10 else desde)
        if hasta:
            sql += " AND fecha_utc<=?"
            p.append(hasta + " 23:59:59" if len(hasta) == 10 else hasta)
        if texto:
            sql += " AND (detalle LIKE ? OR entidad_id LIKE ?)"
            p += [f"%{texto}%"] * 2
        sql += " ORDER BY id DESC LIMIT ?"
        return [dict(f) for f in self.db.consultar(sql, p + [limite])]

    def ultimo_id(self) -> int:
        f = self.db.uno("SELECT COALESCE(MAX(id), 0) m FROM auditoria")
        return f["m"]

    OCULTOS_EN_CAMBIOS = ("auth.", "usuarios.")          # accesos y gestión de usuarios: solo los ve el root en la auditoría

    def cambios(self, desde: int = 0, limite: int = 500) -> dict:
        """Cambios con id > ``desde`` para que los clientes se pongan al día. Lo puede pedir cualquier usuario con sesión, por
        eso trae solo lo mínimo (sin antes/después ni detalle) y NO incluye accesos ni gestión de usuarios.

        ``hasta`` es el punto hasta donde ya se revisó (aunque no todo fuera visible): el cliente sigue desde ahí.
        ``completo`` es False si había más de ``limite`` y hay que pedir de nuevo desde ``hasta``."""
        filas = self.db.consultar(
            "SELECT id, fecha_utc, usuario, accion, entidad, entidad_id FROM auditoria WHERE id>? ORDER BY id LIMIT ?",
            (int(desde), int(limite) + 1))
        completo = len(filas) <= limite
        filas = filas[:limite]
        visibles = [dict(f) for f in filas if not f["accion"].startswith(self.OCULTOS_EN_CAMBIOS)]
        return {"hasta": filas[-1]["id"] if filas else int(desde), "completo": completo, "eventos": visibles}

    def verificar(self) -> tuple[bool, Optional[int], int]:
        """Recalcula la cadena. Devuelve (íntegra, id de la primera fila alterada o None, filas revisadas)."""
        self.app.exigir("verificar la auditoría", solo_root=True)
        prev, n = "0" * 64, 0
        for f in self.db.consultar("SELECT * FROM auditoria ORDER BY id"):
            n += 1
            esperado = self._hash(prev, [f["fecha_utc"], f["usuario_id"], f["usuario"], f["instancia"], f["accion"],
                                         f["entidad"], f["entidad_id"], f["antes"], f["despues"], f["detalle"]])
            if f["hash_prev"] != prev or f["hash"] != esperado:
                return False, f["id"], n
            prev = f["hash"]
        return True, None, n

    def exportar(self, ruta, **filtros) -> int:
        filas = self.listar(limite=10_000_000, **filtros)[::-1]
        escribir_tabla(Path(ruta), [{c: f[c] for c in COLUMNAS} for f in filas], COLUMNAS, "Auditoria")
        return len(filas)

    def usuarios_registrados(self) -> list[str]:
        return [f["usuario"] for f in self.db.consultar("SELECT DISTINCT usuario FROM auditoria ORDER BY usuario COLLATE NOCASE")]


# ======================================================================= instrumentación
def _args(a, k) -> str:
    partes = [repr(x)[:50] for x in a] + [f"{n}={v!r}"[:50] for n, v in k.items()]
    return ", ".join(partes)[:300]


def _primero(a, k, _r=None) -> str:
    return str(a[0]) if a else ""


def _inv(srv, a, k):
    codigo = (a[0] if a else k.get("codigo") or "").upper()
    fila = next((f for f in srv.listar(codigo) if f["codigo"] == codigo), None)
    return {"codigo": codigo, "existencia": fila["existencia"], "minimo": fila["minimo"],
            "minimo_propio": fila["minimo_propio"], "gran_venta": fila.get("gran_venta")} if fila else {"codigo": codigo, "controlado": False}


def _reg(srv, a, k):
    try:
        return srv.obtener(a[0])
    except ValueError:
        return None


def _entrega(res) -> str:
    return f"{res.ventas} venta(s) por ${res.total:,.2f} → " + ", ".join(Path(x).name for x in res.archivos)


# nombre del servicio en app -> método -> (acción, entidad, opciones)
# opciones: root (bool o función), eid, antes, despues, detalle, si (¿registrar?), agrupa (un solo registro resumen)
INSTRUMENTADOS: dict[str, dict[str, tuple[str, str, dict]]] = {
    "inventario": {
        "registrar": ("inventario.registrar", "inventario", dict(eid=_primero, antes=_inv, despues=lambda s, a, k, r: _inv(s, a, k))),
        "ajustar": ("inventario.ajustar", "inventario", dict(eid=_primero, antes=_inv, despues=lambda s, a, k, r: _inv(s, a, k))),
        "fijar_nota": ("inventario.nota", "inventario", dict(eid=_primero, detalle=lambda a, k, r: f"nota: {a[1] if len(a) > 1 else k.get('nota', '')}")),
        "fijar_minimo": ("inventario.minimo", "inventario", dict(eid=_primero, antes=_inv, despues=lambda s, a, k, r: _inv(s, a, k))),
        "fijar_plan": ("inventario.plan", "inventario", dict(eid=_primero, antes=_inv, despues=lambda s, a, k, r: _inv(s, a, k))),
        "fijar_minimo_global": ("inventario.minimo_global", "inventario", dict(eid=lambda a, k, r=None: "global")),
        "quitar": ("inventario.quitar", "inventario", dict(eid=_primero, antes=_inv)),
        "escanear": ("inventario.escaneo", "inventario", dict(
            agrupa=True, eid=lambda a, k, r: r["codigo"] or str(r["texto"]), si=lambda a, k, r: r["ok"],
            detalle=lambda a, k, r: f"+{r['cantidad']} por escaneo de {r['texto']} ({r['antes']} → {r['despues']})"
                                     + (" [alta nueva]" if r["nuevo"] else ""))),
        "recibir": ("inventario.recibir", "inventario", dict(eid=_primero, antes=_inv, despues=lambda s, a, k, r: _inv(s, a, k))),
        "cambiar_cantidad_pedido": ("pedidos.cantidad", "pedido", dict(eid=_primero)),
        "marcar_pedido": ("pedidos.marcar", "pedido", dict(eid=_primero)),
        "quitar_pedido": ("pedidos.quitar", "pedido", dict(eid=_primero)),
        "exportar_pedidos_csv": ("inventario.exportar_pedidos", "inventario", dict(eid=lambda a, k, r=None: "pedidos",
                                                                                   detalle=lambda a, k, r: f"{r} producto(s)")),
    },
    "ventas": {
        "confirmar": ("ventas.confirmar", "venta", dict(
            eid=lambda a, k, r: r.folio_texto,
            despues=lambda s, a, k, r: {"folio": r.folio, "tipo": r.tipo, "total": r.total, "pago": r.pago,
                                        "cliente_id": r.cliente_id, "renglones": [(i["codigo"], i["cantidad"]) for i in r.items]},
            detalle=lambda a, k, r: f"{'FACTURA' if r.tipo == 'factura' else 'público general'} ${r.total:,.2f}")),
        "cancelar": ("ventas.cancelar", "venta", dict(
            root=lambda a, k: bool(k.get("forzar")), eid=lambda a, k, r=None: f"{int(a[0]):06d}",
            detalle=lambda a, k, r: (f"FORZADA: " if k.get("forzar") else "") + (a[1] if len(a) > 1 else k.get("motivo", "")))),
        "guardar_datos_negocio": ("negocio.datos", "negocio", dict(root=True, eid=lambda a, k, r=None: "datos",
                                                                    despues=lambda s, a, k, r: s.datos_negocio())),
    },
    "facturacion": {
        "exportar_facturas": ("facturacion.exportar_facturas", "venta", dict(
            eid=lambda a, k, r=None: "facturas", si=lambda a, k, r: not r.vacio,
            detalle=lambda a, k, r: _entrega(r) + (" (marcadas)" if k.get("marcar") else ""))),
        "exportar_publico_general": ("facturacion.exportar_publico", "corte", dict(
            eid=lambda a, k, r=None: str(r.corte_id or "sin corte"), si=lambda a, k, r: not r.vacio,
            detalle=lambda a, k, r: _entrega(r) + (f" · corte {r.corte_id}" if r.corte_id else ""))),
        "deshacer_corte": ("facturacion.deshacer_corte", "corte", dict(
            root=True, eid=_primero, detalle=lambda a, k, r: f"{r} venta(s) liberadas")),
        "desmarcar_factura": ("facturacion.desmarcar", "venta", dict(root=True, eid=_primero)),
    },
    "intercambio": {
        "exportar": ("intercambio.exportar", "paquete", dict(
            eid=lambda a, k, r=None: Path(str(a[0])).name, detalle=lambda a, k, r: json.dumps(r["secciones"], ensure_ascii=False))),
        "importar": ("intercambio.importar", "paquete", dict(
            root=lambda a, k: not (k.get("simular") or (len(a) > 2 and a[2])), agrupa=True,
            eid=lambda a, k, r=None: Path(str(a[0])).name, si=lambda a, k, r: not (k.get("simular") or (len(a) > 2 and a[2])),
            detalle=lambda a, k, r: "; ".join(f"{s}: {t}" for s, t in r.items() if s != "_respaldo")[:900])),
    },
    "servicio_precios": {
        "aplicar": ("precios.aplicar", "precio", dict(eid=lambda a, k, r=None: "lote", detalle=lambda a, k, r: f"{r} precio(s) · {k.get('origen', 'manual')}")),
        "establecer": ("precios.establecer", "precio", dict(eid=_primero, detalle=lambda a, k, r: f"${a[1]}")),
        "deshacer": ("precios.deshacer", "precio", dict(eid=lambda a, k, r=None: "último cambio", detalle=lambda a, k, r: f"{r} precio(s) revertidos")),
        "importar_csv": ("precios.importar_csv", "precio", dict(eid=lambda a, k, r=None: Path(str(a[0])).name,
                                                                 detalle=lambda a, k, r: f"{r[0]} precio(s)")),
    },
}
for _nombre in ("clientes", "proveedores"):
    _ent = _nombre
    INSTRUMENTADOS[_nombre] = {
        "crear": (f"{_ent}.crear", _ent, dict(eid=lambda a, k, r: str(r), despues=lambda s, a, k, r: _reg(s, (r,), k))),
        "actualizar": (f"{_ent}.actualizar", _ent, dict(eid=_primero, antes=_reg, despues=lambda s, a, k, r: _reg(s, a, k))),
        "activar": (f"{_ent}.activar", _ent, dict(eid=_primero, antes=_reg, despues=lambda s, a, k, r: _reg(s, a, k))),
        "importar": (f"{_ent}.importar", _ent, dict(agrupa=True, eid=lambda a, k, r=None: Path(str(a[0])).name,
                                                    si=lambda a, k, r: not r.simulado, detalle=lambda a, k, r: r.texto)),
        "exportar": (f"{_ent}.exportar", _ent, dict(eid=lambda a, k, r=None: Path(str(a[0])).name,
                                                    detalle=lambda a, k, r: f"{r} registro(s)")),
    }
INSTRUMENTADOS["clientes"].update({
    "cambiar_credito": ("clientes.credito", "clientes", dict(eid=_primero, detalle=lambda a, k, r: f"crédito: {r['credito']}"
                                                              + (f" ({r['credito_nota']})" if r.get("credito_nota") else ""))),
    "agregar_direccion": ("clientes.direccion_agregar", "clientes", dict(eid=_primero, detalle=lambda a, k, r: f"dirección {r}")),
    "actualizar_direccion": ("clientes.direccion_editar", "clientes", dict(eid=_primero, detalle=lambda a, k, r: f"dirección {r['id']}")),
    "quitar_direccion": ("clientes.direccion_quitar", "clientes", dict(eid=_primero)),
    "agregar_subrogado": ("clientes.subrogado_agregar", "clientes", dict(eid=_primero, detalle=lambda a, k, r: f"subrogado {r}")),
    "actualizar_subrogado": ("clientes.subrogado_editar", "clientes", dict(eid=_primero, detalle=lambda a, k, r: f"subrogado {r['id']}")),
    "quitar_subrogado": ("clientes.subrogado_quitar", "clientes", dict(eid=_primero)),
})
INSTRUMENTADOS["ventas"] = {**INSTRUMENTADOS.get("ventas", {}),
    "registrar_pago": ("ventas.pago", "venta", dict(eid=_primero, detalle=lambda a, k, r: f"${a[1] if len(a) > 1 else k.get('monto')} · saldo ${r.saldo:,.2f}")),
    "anular_pago": ("ventas.pago_anular", "venta", dict(root=True, eid=_primero)),
    "actualizar_pendiente": ("ventas.pendiente_editar", "venta", dict(eid=_primero, detalle=lambda a, k, r: f"promesa {r.fecha_promesa} · {r.estado_pago}")),
}
INSTRUMENTADOS["pagos"] = {
    "fijar_costo": ("pedidos.costo", "pedido", dict(eid=_primero, detalle=lambda a, k, r: f"costo ${r['costo_total']}")),
    "pagar_orden": ("pedidos.pago", "pedido", dict(eid=_primero, detalle=lambda a, k, r: f"${a[1] if len(a) > 1 else k.get('monto')} · {r['estado_pago']}")),
    "anular_pago_orden": ("pedidos.pago_anular", "pedido", dict(root=True, eid=_primero)),
}
INSTRUMENTADOS["recepciones"] = {
    "crear_orden": ("pedidos.crear", "pedido_proveedor", dict(eid=lambda a, k, r: f"#{r}", detalle=lambda a, k, r: f"pedido #{r}")),
    "orden_desde_lista": ("pedidos.crear", "pedido_proveedor", dict(eid=lambda a, k, r: f"#{r}", detalle=lambda a, k, r: f"pedido #{r} desde la lista de pedidos")),
    "registrar_llegada": ("pedidos.ingreso", "pedido_proveedor", dict(
        agrupa=True, eid=lambda a, k, r: f"#{r['orden_id']}" if r["orden_id"] else "sin pedido",
        detalle=lambda a, k, r: f"recepción #{r['recepcion_id']}: " + ", ".join(f"{x['codigo']} +{x['cantidad']}" for x in r["lineas"])[:600]
        + (f" · FALTÓ: " + ", ".join(f"{x['codigo']} {x['faltan']}" for x in r["faltantes"]) if r["faltantes"] else "")
        + (f" · DE MÁS: " + ", ".join(f"{x['codigo']} {x['de_mas']}" for x in r["de_mas"]) if r["de_mas"] else ""))),
    "cerrar_orden": ("pedidos.cerrar", "pedido_proveedor", dict(eid=lambda a, k, r=None: f"#{a[0]}")),
    "cancelar_orden": ("pedidos.cancelar", "pedido_proveedor", dict(eid=lambda a, k, r=None: f"#{a[0]}")),
}
INSTRUMENTADOS["codigos_externos"] = {
    "agregar": ("codigos_externos.agregar", "codigo_externo", dict(eid=lambda a, k, r: str(a[0]) if a else str(r),
                                                                    detalle=lambda a, k, r: f"{(a[1] if len(a) > 1 else k.get('descripcion', ''))[:60]}")),
    "actualizar": ("codigos_externos.actualizar", "codigo_externo", dict(eid=_primero)),
    "vincular": ("codigos_externos.vincular", "codigo_externo", dict(eid=_primero, detalle=lambda a, k, r: f"→ {a[1] if len(a) > 1 else ''}")),
    "desvincular": ("codigos_externos.desvincular", "codigo_externo", dict(eid=_primero)),
    "eliminar": ("codigos_externos.eliminar", "codigo_externo", dict(eid=_primero)),
    "importar": ("codigos_externos.importar", "codigo_externo", dict(agrupa=True, eid=lambda a, k, r=None: Path(str(a[0])).name,
                                                                      si=lambda a, k, r: not r.simulado, detalle=lambda a, k, r: r.texto)),
    "exportar": ("codigos_externos.exportar", "codigo_externo", dict(eid=lambda a, k, r=None: Path(str(a[0])).name,
                                                                      detalle=lambda a, k, r: f"{r} registro(s)")),
}
INSTRUMENTADOS["marca"] = {
    "guardar_logo": ("negocio.logo", "negocio", dict(root=True, eid=lambda a, k, r=None: "logo", detalle=lambda a, k, r: f"logo nuevo ({r})")),
    "quitar_logo": ("negocio.logo_quitar", "negocio", dict(root=True, eid=lambda a, k, r=None: "logo", si=lambda a, k, r: bool(r))),
}
INSTRUMENTADOS["imagenes"] = {
    "guardar_bytes": ("imagen.guardar", "imagen", dict(root=True, eid=lambda a, k, r=None: f"{a[0]}/{a[1]}", detalle=lambda a, k, r: str(r))),
    "guardar_agregada_bytes": ("imagen.guardar_agregada", "imagen", dict(root=True, eid=lambda a, k, r=None: f"{a[0]}/{a[1]}",
                                                                         detalle=lambda a, k, r: str(r))),
}
INSTRUMENTADOS["__app__"] = {
    "restaurar_respaldo": ("config.restaurar_respaldo", "config", dict(root=True, eid=lambda a, k, r=None: Path(str(a[0])).name)),
    "deshacer": ("config.deshacer", "config", dict(eid=lambda a, k, r=None: "último cambio", detalle=lambda a, k, r: str(r or ""))),
}


def _envolver(app, srv, nombre: str, accion: str, entidad: str, o: dict) -> Callable:
    original = getattr(srv, nombre)

    @functools.wraps(original)
    def envuelto(*a, **k):
        root = o.get("root", False)
        app.exigir(accion, root(a, k) if callable(root) else root)
        with app.negocio.transaccion():
            antes = o["antes"](srv, a, k) if "antes" in o else None
            agrupa = o.get("agrupa", False)
            if agrupa:
                app._audit_suprimido += 1
            try:
                res = original(*a, **k)
            finally:
                if agrupa:
                    app._audit_suprimido -= 1
            if app._audit_suprimido == 0 and o.get("si", lambda *_: True)(a, k, res):
                eid = o["eid"](a, k, res) if "eid" in o else _primero(a, k)
                despues = o["despues"](srv, a, k, res) if "despues" in o else None
                detalle = o["detalle"](a, k, res) if "detalle" in o else _args(a, k)
                app.auditoria.registrar(accion, entidad, eid, antes, despues, detalle)
            return res
    return envuelto


def instrumentar(app) -> None:
    for nombre, metodos in INSTRUMENTADOS.items():
        srv = app if nombre == "__app__" else getattr(app, nombre)
        for metodo, (accion, entidad, opciones) in metodos.items():
            setattr(srv, metodo, _envolver(app, srv, metodo, accion, entidad, opciones))
