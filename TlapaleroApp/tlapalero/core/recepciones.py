"""Pedidos realizados a proveedores e ingreso de mercancía con cotejo.

Flujo:
* ``crear_orden`` / ``orden_desde_lista``: se registra lo que se pidió (por proveedor).
* ``registrar_llegada``: se captura lo que llegó (escaneando o tecleando). Si se indica un pedido, se coteja renglón por renglón:
    - llegó lo pedido → el renglón queda completo;
    - llegó MÁS de lo pedido → se suma todo al inventario y el registro (log) dice cuántas piezas de más llegaron;
    - llegó MENOS o nada de un renglón → el pedido sigue abierto con la etiqueta «faltó material» y se recuerda al proveedor
      hasta que se vuelva a registrar esa llegada;
    - llegó algo que NO estaba en el pedido → se suma igual y el log dice que llegó de más (``no_pedido``).
  Sin pedido (``orden_id=None``) simplemente se ingresa la mercancía (queda en el log como ingreso sin pedido).
Todo ocurre en una sola transacción: o se guarda completo o no se guarda nada."""
from __future__ import annotations

from typing import Iterable, Optional

from ..storage.negocio_store import ahora
from .inventario import ErrorInventario, _entero


class ErrorRecepcion(ErrorInventario):
    pass


class ServicioRecepciones:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio

    # ------------------------------------------------------------ utilidades
    @property
    def _usuario(self) -> str:
        s = self.app.sesion
        return s.usuario if s else ""

    def _log(self, tipo: str, orden_id, recepcion_id, codigo: str = "", cantidad: int = 0, detalle: str = "") -> None:
        self.db.ejecutar(
            "INSERT INTO orden_log(fecha, orden_id, recepcion_id, codigo, tipo, cantidad, detalle) VALUES(?,?,?,?,?,?,?)",
            (ahora(), orden_id, recepcion_id, codigo, tipo, cantidad, detalle))

    def _resolver(self, texto) -> str:
        """Código interno a partir de lo escrito o escaneado (acepta códigos de fabricante vinculados)."""
        r = self.app.codigos_externos.resolver(texto)
        if not r.reconocido:
            raise ErrorRecepcion(f"«{str(texto).strip()}»: {r.mensaje or 'código no reconocido'}")
        return r.codigo_interno

    def _juntar(self, lineas: Iterable) -> dict[str, int]:
        junto: dict[str, int] = {}
        for ln in lineas:
            texto, cant = (ln["codigo"], ln.get("cantidad", 1)) if isinstance(ln, dict) else ln
            cod = self._resolver(texto)
            junto[cod] = junto.get(cod, 0) + _entero(cant, f"La cantidad de {cod}", 1)
        if not junto:
            raise ErrorRecepcion("No hay renglones para registrar")
        return junto

    # --------------------------------------------------------------- pedidos
    def crear_orden(self, lineas: Iterable, proveedor_id: Optional[int] = None, nota: str = "") -> int:
        """``lineas``: [(código, cantidad)]. Los productos de la lista de pedidos quedan marcados como «pedido»."""
        junto = self._juntar(lineas)
        nombre = ""
        if proveedor_id is not None:
            nombre = self.app.proveedores.obtener(int(proveedor_id))["nombre"]
        with self.db.transaccion():
            cur = self.db.ejecutar("INSERT INTO ordenes_compra(fecha, proveedor_id, proveedor, nota) VALUES(?,?,?,?)",
                                   (ahora(), proveedor_id, nombre, (nota or "").strip()))
            oid = cur.lastrowid
            for cod, cant in junto.items():
                self.db.ejecutar("INSERT INTO orden_items(orden_id, codigo, pedida) VALUES(?,?,?)", (oid, cod, cant))
                self.db.ejecutar("UPDATE pedidos SET estado='pedido' WHERE codigo=?", (cod,))
            self._log("pedido", oid, None, "", sum(junto.values()), f"{len(junto)} producto(s) pedidos a {nombre or 'proveedor sin indicar'}")
        return oid

    def orden_desde_lista(self, proveedor_id: Optional[int] = None, codigos: Optional[Iterable[str]] = None, nota: str = "") -> int:
        """Convierte la lista de pedidos (agotados / por agotarse) en un pedido. Sin ``codigos`` toma todo lo pendiente."""
        filas = self.app.inventario.pedidos()
        if codigos is not None:
            quiero = {str(c).upper() for c in codigos}
            filas = [f for f in filas if f["codigo"] in quiero]
        else:
            filas = [f for f in filas if f["estado"] == "pendiente"]
        if not filas:
            raise ErrorRecepcion("No hay productos en la lista de pedidos para convertir en un pedido")
        return self.crear_orden([(f["codigo"], f["cantidad"]) for f in filas], proveedor_id, nota)

    def _renglones(self, oid: int) -> list[dict]:
        out = []
        for f in self.db.consultar("SELECT codigo, pedida, recibida FROM orden_items WHERE orden_id=? ORDER BY codigo", (oid,)):
            d = dict(f)
            d["faltan"] = max(d["pedida"] - d["recibida"], 0)
            d["de_mas"] = max(d["recibida"] - d["pedida"], 0)
            d["no_pedido"] = d["pedida"] == 0
            d["descripcion"] = self.app.inventario.descripcion(d["codigo"])
            out.append(d)
        return out

    @staticmethod
    def _etiqueta(estado: str, con_faltante: int, faltan: int) -> str:
        if estado == "cancelada":
            return "Cancelado"
        if estado == "cerrada":
            return "Cerrado con faltante"
        if estado == "completa":
            return "Completo"
        return "FALTÓ MATERIAL" if con_faltante and faltan else "Abierto"

    def orden(self, oid: int) -> dict:
        f = self.db.uno("SELECT * FROM ordenes_compra WHERE id=?", (oid,))
        if f is None:
            raise ErrorRecepcion(f"No existe el pedido {oid}")
        d = dict(f)
        d["renglones"] = self._renglones(oid)
        d["faltan_total"] = sum(r["faltan"] for r in d["renglones"])
        d["de_mas_total"] = sum(r["de_mas"] for r in d["renglones"])
        d["etiqueta"] = self._etiqueta(d["estado"], d["con_faltante"], d["faltan_total"])
        return d

    def ordenes(self, estado: Optional[str] = None, solo_pendientes: bool = False) -> list[dict]:
        """``solo_pendientes``: pedidos abiertos (con o sin faltante)."""
        sql, params = "SELECT id FROM ordenes_compra", ()
        if solo_pendientes:
            sql += " WHERE estado='abierta'"
        elif estado:
            sql += " WHERE estado=?"
            params = (estado,)
        sql += " ORDER BY id DESC"
        res = []
        for f in self.db.consultar(sql, params):
            d = self.orden(f["id"])
            d["lineas"] = len(d["renglones"])
            res.append(d)
        return res

    # --------------------------------------------------------------- llegada
    def registrar_llegada(self, lineas: Iterable, orden_id: Optional[int] = None, nota: str = "",
                          notas_producto: Optional[dict] = None) -> dict:
        """``notas_producto``: {código: nota de producto}. Se exige para cada producto nuevo o agotado que entra."""
        junto = self._juntar(lineas)
        inv = self.app.inventario
        notas_producto = {str(k).strip().upper(): v for k, v in (notas_producto or {}).items()}
        faltan = inv.faltan_notas(junto, notas_producto)
        if faltan:                                   # se piden todas juntas, antes de tocar nada
            raise inv._pedir_nota(faltan)
        with self.db.transaccion():
            orden = None
            if orden_id is not None:
                orden = self.db.uno("SELECT * FROM ordenes_compra WHERE id=?", (orden_id,))
                if orden is None:
                    raise ErrorRecepcion(f"No existe el pedido {orden_id}")
                if orden["estado"] == "cancelada":
                    raise ErrorRecepcion(f"El pedido {orden_id} está cancelado")
            rid = self.db.ejecutar("INSERT INTO recepciones(fecha, usuario, orden_id, nota) VALUES(?,?,?,?)",
                                   (ahora(), self._usuario, orden_id, (nota or "").strip())).lastrowid
            motivo = f"recepción de pedido #{orden_id}" if orden_id else "ingreso sin pedido"
            ref = f"recepción #{rid}"
            resultados, alertas = [], []
            for cod, cant in junto.items():
                antes = inv.existencia(cod)
                if antes is None:
                    alerta = inv.registrar(cod, cant, None, motivo, notas_producto.get(cod, ""), False)
                else:
                    alerta = inv._aplicar(cod, cant, motivo, ref, False, notas_producto.get(cod, ""), False)
                if alerta is None and self.db.uno("SELECT 1 FROM pedidos WHERE codigo=?", (cod,)):
                    self.db.ejecutar("DELETE FROM pedidos WHERE codigo=?", (cod,))     # ya salió del umbral: se cierra
                if alerta:
                    alertas.append(alerta)
                res = {"codigo": cod, "descripcion": inv.descripcion(cod), "cantidad": cant, "antes": antes,
                       "despues": inv.existencia(cod), "pedida": None, "recibida": None, "faltan": None, "de_mas": 0, "no_pedido": False}
                if orden is None:
                    self._log("sin_pedido", None, rid, cod, cant, "Ingreso sin pedido")
                else:
                    it = self.db.uno("SELECT id, pedida, recibida FROM orden_items WHERE orden_id=? AND codigo=?", (orden_id, cod))
                    if it is None:
                        self.db.ejecutar("INSERT INTO orden_items(orden_id, codigo, pedida, recibida) VALUES(?,?,0,?)", (orden_id, cod, cant))
                        pedida, antes_rec, nueva = 0, 0, cant
                    else:
                        pedida, antes_rec = it["pedida"], it["recibida"]
                        nueva = antes_rec + cant
                        self.db.ejecutar("UPDATE orden_items SET recibida=? WHERE id=?", (nueva, it["id"]))
                    de_mas_nuevo = max(nueva - pedida, 0) - max(antes_rec - pedida, 0)
                    self._log("recibido", orden_id, rid, cod, cant, f"Llegaron {cant} (acumulado {nueva} de {pedida})" if pedida else f"Llegaron {cant}")
                    if pedida == 0:
                        self._log("no_pedido", orden_id, rid, cod, cant, f"En el pedido #{orden_id} llegaron {cant} de {cod} que NO estaban pedidos")
                    elif de_mas_nuevo > 0:
                        self._log("excedente", orden_id, rid, cod, de_mas_nuevo,
                                  f"En el pedido #{orden_id} llegaron {de_mas_nuevo} de más de {cod} (pedidas {pedida}, recibidas {nueva})")
                    res.update(pedida=pedida, recibida=nueva, faltan=max(pedida - nueva, 0), de_mas=max(nueva - pedida, 0),
                               no_pedido=pedida == 0)
                resultados.append(res)
                self.db.ejecutar("INSERT INTO recepcion_items(recepcion_id, codigo, cantidad) VALUES(?,?,?)", (rid, cod, cant))
            faltantes, completa = [], None
            if orden is not None:
                faltantes = [r for r in self._renglones(orden_id) if r["faltan"] > 0]
                if faltantes:
                    self.db.ejecutar("UPDATE ordenes_compra SET con_faltante=1, estado='abierta', cerrada_en=NULL WHERE id=?", (orden_id,))
                    for r in faltantes:
                        self._log("faltante", orden_id, rid, r["codigo"], r["faltan"],
                                  f"Faltó material en el pedido #{orden_id}: {r['faltan']} de {r['codigo']} (pedidas {r['pedida']}, recibidas {r['recibida']})")
                    completa = False
                else:
                    self.db.ejecutar("UPDATE ordenes_compra SET estado='completa', cerrada_en=? WHERE id=?", (ahora(), orden_id))
                    completa = True
        return {"recepcion_id": rid, "orden_id": orden_id, "lineas": resultados, "completa": completa,
                "faltantes": [{"codigo": r["codigo"], "descripcion": r["descripcion"], "faltan": r["faltan"]} for r in faltantes],
                "de_mas": [x for x in resultados if x["de_mas"]], "alertas": [a.texto for a in alertas]}

    def cerrar_orden(self, orden_id: int, motivo: str = "") -> None:
        """Da el pedido por terminado aunque falte material (el proveedor ya no lo surtirá)."""
        with self.db.transaccion():
            o = self.orden(orden_id)
            if o["estado"] not in ("abierta",):
                raise ErrorRecepcion(f"El pedido {orden_id} ya está {o['etiqueta'].lower()}")
            self.db.ejecutar("UPDATE ordenes_compra SET estado='cerrada', cerrada_en=? WHERE id=?", (ahora(), orden_id))
            self._log("cerrada", orden_id, None, "", o["faltan_total"], f"Cerrado con {o['faltan_total']} pieza(s) faltantes. {motivo}".strip())

    def cancelar_orden(self, orden_id: int, motivo: str = "") -> None:
        with self.db.transaccion():
            o = self.orden(orden_id)
            if any(r["recibida"] for r in o["renglones"]):
                raise ErrorRecepcion("Ya llegó material de ese pedido: ciérralo en vez de cancelarlo")
            if o["estado"] != "abierta":
                raise ErrorRecepcion(f"El pedido {orden_id} ya está {o['etiqueta'].lower()}")
            self.db.ejecutar("UPDATE ordenes_compra SET estado='cancelada', cerrada_en=? WHERE id=?", (ahora(), orden_id))
            self._log("cancelada", orden_id, None, "", 0, motivo)

    # ------------------------------------------------------- recordatorios / log
    def recordatorios(self) -> list[dict]:
        """Pedidos abiertos que ya recibieron algo pero tienen material faltante: hay que recordarle al proveedor."""
        res = []
        for o in self.ordenes(solo_pendientes=True):
            if not (o["con_faltante"] and o["faltan_total"]):
                continue
            prov = self.app.proveedores.obtener(o["proveedor_id"]) if o["proveedor_id"] else {}
            res.append({"orden_id": o["id"], "proveedor": o["proveedor"] or "(sin proveedor)", "telefono": prov.get("telefono", ""),
                        "email": prov.get("email", ""), "desde": o["fecha"],
                        "faltantes": [{"codigo": r["codigo"], "descripcion": r["descripcion"], "faltan": r["faltan"]}
                                      for r in o["renglones"] if r["faltan"]],
                        "texto": self.texto_recordatorio(o["id"])})
        return res

    def texto_recordatorio(self, orden_id: int) -> str:
        o = self.orden(orden_id)
        rs = [r for r in o["renglones"] if r["faltan"]]
        if not rs:
            return ""
        lineas = [f"Hola{(' ' + o['proveedor']) if o['proveedor'] else ''}, del pedido del {o['fecha'][:10]} todavía nos falta surtir:"]
        lineas += [f"- {r['faltan']} × {r['descripcion']} ({r['codigo']})" for r in rs]
        lineas.append("¿Para cuándo nos lo pueden entregar? Gracias.")
        return "\n".join(lineas)

    def log(self, orden_id: Optional[int] = None, limite: int = 200) -> list[dict]:
        sql, params = "SELECT * FROM orden_log", []
        if orden_id is not None:
            sql += " WHERE orden_id=?"
            params.append(orden_id)
        sql += " ORDER BY id DESC LIMIT ?"
        return [dict(f) for f in self.db.consultar(sql, params + [limite])]
