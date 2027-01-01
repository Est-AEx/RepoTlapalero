"""Sugerencias de stock: cuánto conviene tener de cada producto según lo que de verdad se ha vendido.

No es una red neuronal (los productos de una tlapalería se venden poco y de forma irregular; con tan pocos datos por
producto un modelo así aprende ruido). Es la estadística clásica de inventarios, que se puede explicar con una frase:

* **Demanda semanal**: promedio de piezas vendidas por semana, dando más peso a lo reciente (vida media de 13 semanas).
  Las semanas en que el producto estuvo agotado se descartan: ahí no se vendió porque no había, no porque nadie lo quisiera.
* **Mínimo sugerido** (cuándo pedir) = lo que se vende mientras el proveedor entrega + un margen de seguridad que crece
  con lo irregular que sea la venta y con el nivel de servicio elegido (90 % por omisión).
* **Gran venta** (cuánto tener por si cae un pedido grande) = mínimo + lo que mide una venta grande típica (el 95 % de
  las ventas es menor), y nunca menos que una semana excepcionalmente buena. Opcionalmente se topa por dinero.
* Si hay pocos datos (menos de 4 ventas o 4 semanas de historia) NO se sugiere nada y se conserva el mínimo manual.

Todo se calcula al momento con el historial completo (milisegundos): no hay modelo guardado que «reentrenar», así que
siempre refleja las ventas más recientes. Nunca cambia nada solo: ``aceptar`` aplica lo que el usuario apruebe.
"""
from __future__ import annotations

import math
import statistics
from datetime import datetime, timedelta
from typing import Iterable, Optional

VENTANA_DIAS = 180            # historial que se mira
VIDA_MEDIA_SEMANAS = 13       # una semana de hace 13 semanas pesa la mitad que la de ahora
MIN_VENTAS = 4                # menos de esto = sin datos suficientes
MIN_SEMANAS = 4
MIN_ENTREGAS_PRODUCTO = 2     # pedidos recibidos necesarios para fiarse del tiempo de entrega de ese producto
MIN_ENTREGAS_GENERAL = 3
ENTREGA_POR_OMISION = 7       # días, si nunca se ha recibido un pedido de ese producto
SERVICIOS = {0.80: 0.84, 0.90: 1.28, 0.95: 1.645, 0.98: 2.05}      # nivel de servicio -> z
SERVICIO_POR_OMISION = 0.90
_FMT = "%Y-%m-%d %H:%M:%S"


def _fecha(texto: str) -> datetime:
    return datetime.strptime(texto[:19], _FMT)


def _percentil(valores: list[float], p: float) -> float:
    """Percentil por rango más cercano (sin interpolar: con pocos datos es lo más honesto)."""
    if not valores:
        return 0.0
    v = sorted(valores)
    return v[min(len(v) - 1, max(0, math.ceil(p * len(v)) - 1))]


def _techo(x: float) -> int:
    return int(math.ceil(round(x, 9)))


class ServicioReposicion:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio

    # ------------------------------------------------------------- ajustes
    def _meta_num(self, clave: str, defecto: float) -> float:
        try:
            return float(self.db.get_meta(clave, str(defecto)))
        except (TypeError, ValueError):
            return defecto

    @property
    def servicio(self) -> float:
        v = self._meta_num("reposicion_servicio", SERVICIO_POR_OMISION)
        return min(SERVICIOS, key=lambda s: abs(s - v))

    @property
    def tope_dinero(self) -> float:
        return max(self._meta_num("reposicion_tope", 0.0), 0.0)

    @property
    def entrega_por_omision(self) -> int:
        return max(int(self._meta_num("reposicion_entrega_dias", ENTREGA_POR_OMISION)), 1)

    def ajustes(self) -> dict:
        return {"servicio": self.servicio, "tope_dinero": self.tope_dinero, "entrega_dias": self.entrega_por_omision,
                "ventana_dias": VENTANA_DIAS}

    def fijar_ajustes(self, servicio: Optional[float] = None, tope_dinero: Optional[float] = None,
                      entrega_dias: Optional[int] = None) -> dict:
        if servicio is not None:
            if servicio not in SERVICIOS:
                raise ValueError("El nivel de servicio debe ser 0.80, 0.90, 0.95 o 0.98")
            self.db.set_meta("reposicion_servicio", str(servicio))
        if tope_dinero is not None:
            if tope_dinero < 0:
                raise ValueError("El tope en pesos no puede ser negativo (0 = sin tope)")
            self.db.set_meta("reposicion_tope", str(float(tope_dinero)))
        if entrega_dias is not None:
            if int(entrega_dias) < 1:
                raise ValueError("Los días de entrega deben ser al menos 1")
            self.db.set_meta("reposicion_entrega_dias", str(int(entrega_dias)))
        return self.ajustes()

    # ------------------------------------------------------------- lectura de historial
    def _ventas(self, desde: datetime) -> dict[str, list[tuple[datetime, int, float]]]:
        filas = self.db.consultar(
            "SELECT i.codigo, v.fecha, i.cantidad, i.precio FROM venta_items i JOIN ventas v ON v.folio=i.folio "
            "WHERE v.estado='activa' AND v.fecha>=? AND i.cantidad>0 ORDER BY v.fecha", (desde.strftime(_FMT),))
        out: dict[str, list] = {}
        for f in filas:
            out.setdefault(f["codigo"], []).append((_fecha(f["fecha"]), f["cantidad"], f["precio"]))
        return out

    def _movimientos(self) -> dict[str, list[tuple[datetime, int]]]:
        out: dict[str, list] = {}
        for f in self.db.consultar("SELECT codigo, fecha, resultante FROM movimientos ORDER BY id"):
            out.setdefault(f["codigo"], []).append((_fecha(f["fecha"]), f["resultante"]))
        return out

    def _entregas(self) -> tuple[dict[str, int], Optional[int]]:
        """Días que tarda el proveedor: mediana por producto (con al menos 2 pedidos recibidos) y mediana general (al menos 3).

        Un solo pedido no basta para fiarse del tiempo de entrega: con menos datos se usa el valor por omisión."""
        filas = self.db.consultar(
            "SELECT ri.codigo, oc.id AS orden, oc.fecha AS pidio, MIN(r.fecha) AS llego "
            "FROM recepcion_items ri JOIN recepciones r ON r.id=ri.recepcion_id "
            "JOIN ordenes_compra oc ON oc.id=r.orden_id WHERE ri.cantidad>0 GROUP BY ri.codigo, oc.id")
        por: dict[str, list[int]] = {}
        todos: list[int] = []
        for f in filas:
            dias = max((_fecha(f["llego"]) - _fecha(f["pidio"])).days, 1)
            por.setdefault(f["codigo"], []).append(dias)
            todos.append(dias)
        return ({c: int(round(statistics.median(v))) for c, v in por.items() if len(v) >= MIN_ENTREGAS_PRODUCTO},
                int(round(statistics.median(todos))) if len(todos) >= MIN_ENTREGAS_GENERAL else None)

    @staticmethod
    def _semanas_con_faltante(mov: list, hoy: datetime, n_semanas: int) -> set[int]:
        """Semanas (0 = la más reciente) en que el producto estuvo agotado la mitad del tiempo o más."""
        intervalos = []
        for i, (t, resultante) in enumerate(mov):
            if resultante <= 0:
                fin = mov[i + 1][0] if i + 1 < len(mov) else hoy
                intervalos.append((t, fin))
        malas = set()
        for k in range(n_semanas):
            fin_s = hoy - timedelta(days=7 * k)
            ini_s = fin_s - timedelta(days=7)
            seg = sum(max((min(b, fin_s) - max(a, ini_s)).total_seconds(), 0) for a, b in intervalos)
            if seg >= 3.5 * 86400:
                malas.add(k)
        return malas

    # ------------------------------------------------------------- cálculo
    def sugerencias(self, solo_cambios: bool = False, prefijo: str = "", hoy: Optional[datetime] = None) -> list[dict]:
        hoy = hoy or datetime.now()
        ventana = hoy - timedelta(days=VENTANA_DIAS)
        ventas = self._ventas(ventana)
        movs = self._movimientos()
        entregas, entrega_general = self._entregas()
        z = SERVICIOS[self.servicio]
        tope = self.tope_dinero
        filas = self.db.consultar("SELECT codigo, existencia, minimo, gran_venta FROM inventario WHERE codigo LIKE ? ORDER BY codigo",
                                  (prefijo.upper() + "%",))
        out = []
        for f in filas:
            r = self._calcular(f, ventas.get(f["codigo"], []), movs.get(f["codigo"], []), entregas, entrega_general, z, tope, hoy, ventana)
            if solo_cambios and r["estado"] not in ("subir", "bajar"):
                continue
            out.append(r)
        orden = {"subir": 0, "bajar": 1, "igual": 2, "sin_datos": 3}
        out.sort(key=lambda r: (orden[r["estado"]], r["codigo"]))
        return out

    def sugerencia(self, codigo: str, hoy: Optional[datetime] = None) -> Optional[dict]:
        codigo = codigo.upper()
        return next((r for r in self.sugerencias(prefijo=codigo, hoy=hoy) if r["codigo"] == codigo), None)

    def _calcular(self, f, lineas, mov, entregas, entrega_general, z, tope, hoy, ventana) -> dict:
        codigo = f["codigo"]
        actual = f["minimo"] if f["minimo"] is not None else self.app.inventario.minimo_global
        base = {"codigo": codigo, "descripcion": self.app.inventario.descripcion(codigo), "existencia": f["existencia"],
                "minimo_actual": actual, "minimo_propio": f["minimo"] is not None, "gran_venta_actual": f["gran_venta"],
                "minimo_sugerido": None, "gran_venta": None, "demanda_semanal": 0.0, "entrega_dias": None,
                "ventas": len(lineas), "piezas": sum(c for _, c, _ in lineas), "semanas": 0, "confianza": "ninguna",
                "estado": "sin_datos", "topado": False, "razon": ""}
        # el historial del producto empieza con su primer movimiento o su primera venta (lo que ocurra antes)
        primeros = [t for t, _ in mov[:1]] + [t for t, _, _ in lineas[:1]]
        if not primeros:
            base["razon"] = "Sin ventas registradas: se conserva tu mínimo."
            return base
        desde = max(min(primeros), ventana)
        n_sem = int((hoy - desde).days // 7)
        base["semanas"] = n_sem
        if len(lineas) < MIN_VENTAS or n_sem < MIN_SEMANAS:
            base["razon"] = (f"Datos insuficientes ({len(lineas)} venta(s) en {n_sem} semana(s); se necesitan al menos "
                             f"{MIN_VENTAS} ventas y {MIN_SEMANAS} semanas): se conserva tu mínimo.")
            return base
        malas = self._semanas_con_faltante(mov, hoy, n_sem)
        semanal = [0] * n_sem
        for t, cant, _ in lineas:
            k = int((hoy - t).total_seconds() // (7 * 86400))
            if 0 <= k < n_sem:
                semanal[k] += cant
        buenas = [k for k in range(n_sem) if k not in malas]
        if len(buenas) < MIN_SEMANAS:
            base["razon"] = "Casi siempre estuvo agotado: no se puede saber cuánto se habría vendido. Se conserva tu mínimo."
            return base
        pesos = [0.5 ** (k / VIDA_MEDIA_SEMANAS) for k in buenas]
        sp = sum(pesos)
        media = sum(p * semanal[k] for p, k in zip(pesos, buenas)) / sp
        sigma = math.sqrt(sum(p * (semanal[k] - media) ** 2 for p, k in zip(pesos, buenas)) / sp)
        if codigo in entregas:
            entrega, fuente = entregas[codigo], "este producto"
        elif entrega_general is not None:
            entrega, fuente = entrega_general, "tus pedidos en general"
        else:
            entrega, fuente = self.entrega_por_omision, "valor por omisión"
        seguridad = z * sigma * math.sqrt(entrega / 7)
        minimo = max(_techo(media / 7 * entrega + seguridad), 1)
        por_venta = _percentil([c for _, c, _ in lineas], 0.95)
        gran = max(_techo(minimo + por_venta), _techo(_percentil([semanal[k] for k in buenas], 0.95)), minimo + 1)
        topado = False
        ultimo_precio = lineas[-1][2]
        if tope > 0 and ultimo_precio > 0:
            maximo = int(tope // ultimo_precio)
            if gran > maximo:
                gran, topado = max(maximo, minimo), True
        confianza = "alta" if len(buenas) >= 26 and len(lineas) >= 20 else "media" if len(buenas) >= 12 and len(lineas) >= 8 else "baja"
        iguales = minimo == actual and gran == f["gran_venta"]
        estado = "igual" if iguales else ("subir" if minimo > actual else "bajar" if minimo < actual else "subir")
        razon = (f"Se venden ~{media:.1f} por semana; el proveedor tarda ~{entrega} días ({fuente}); margen de seguridad "
                 f"{_techo(seguridad)}. Mínimo {minimo}. Una venta grande típica es de {_techo(por_venta)} → gran venta {gran}"
                 + (f" (topado a ${tope:,.0f} en mercancía)" if topado else "") + ".")
        if len(malas):
            razon += f" Se ignoraron {len(malas)} semana(s) con faltante."
        base.update(minimo_sugerido=minimo, gran_venta=gran, demanda_semanal=round(media, 2), entrega_dias=entrega,
                    semanas=len(buenas), confianza=confianza, estado=estado, topado=topado, razon=razon)
        return base

    # ------------------------------------------------------------- aplicar
    def aceptar(self, codigos: Optional[Iterable[str]] = None, solo_confianza: Optional[str] = None,
                hoy: Optional[datetime] = None) -> list[str]:
        """Aplica las sugerencias aprobadas (``codigos``; ``None`` = todas las que cambian). Devuelve los códigos cambiados.

        ``solo_confianza='media'`` aplica solo las de confianza media o alta; ``'alta'`` solo las de alta."""
        quiero = {c.upper() for c in codigos} if codigos is not None else None
        rango = {"baja": 0, "media": 1, "alta": 2}
        minimo_rango = rango.get(solo_confianza or "baja", 0)
        hechos = []
        with self.db.transaccion():
            for r in self.sugerencias(solo_cambios=True, hoy=hoy):
                if quiero is not None and r["codigo"] not in quiero:
                    continue
                if rango[r["confianza"]] < minimo_rango:
                    continue
                self.app.inventario.fijar_plan(r["codigo"], r["minimo_sugerido"], r["gran_venta"])
                hechos.append(r["codigo"])
        return hechos
