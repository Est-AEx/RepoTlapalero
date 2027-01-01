"""Inventario con umbral mínimo, alertas y lista de pedidos.

Reglas
------
* El control de existencias es **opcional por producto**: solo los códigos dados de alta aquí se
  controlan. Un código sin alta se puede vender normalmente y no genera alertas.
* Cada producto tiene un mínimo propio o, si no, el **mínimo global** que define el usuario.
* Estado de un producto controlado:  ``agotado`` (existencia <= 0), ``bajo`` (<= mínimo, "por agotarse")
  u ``ok``.
* Cada vez que cambia una existencia se reevalúa el producto: si está agotado o bajo entra (o se
  actualiza) en la **lista de pedidos**; si se recuperó y el pedido seguía pendiente, sale solo.
  Un pedido ya marcado como «pedido» (ordenado al proveedor) se conserva hasta recibirlo.
* **Nota de producto** (``nota``): texto breve con algo importante («pedido por Juan, guardado en la caja A del
  mueble B»). Es **obligatoria una sola vez** cada vez que un producto entra al inventario siendo nuevo o estando
  agotado (existencia <= 0): al registrar, ajustar (+), escanear (+1), recibir o ingresar un pedido. Las entradas
  que son devoluciones de una venta cancelada no la piden. ``exigir_notas = False`` apaga la regla (pruebas).
* Sin lógica de pantalla: la consola y la GUI muestran las ``Alerta`` que devuelven estas funciones.
"""
from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
from typing import Optional

from ..storage.negocio_store import ahora

MINIMO_GLOBAL_DEFECTO = 5
EXIGIR_NOTAS_POR_OMISION = True      # regla de la nota de producto; las pruebas viejas la apagan (conftest)


class ErrorInventario(ValueError):
    pass


class ErrorNotaRequerida(ErrorInventario):
    """Entra al inventario un producto nuevo o agotado y falta su nota de producto. ``codigos`` dice cuáles."""

    def __init__(self, codigos: list[str], descripciones: Optional[dict[str, str]] = None):
        self.codigos = list(codigos)
        self.descripciones = descripciones or {}
        nombres = ", ".join(f"{c} ({self.descripciones[c]})" if self.descripciones.get(c) else c for c in self.codigos)
        super().__init__(f"Falta la nota de producto de: {nombres}. Anota algo importante (para quién es, dónde está "
                         "guardado…); se pide una sola vez al ingresar un producto nuevo o agotado.")


@dataclass(frozen=True)
class Alerta:
    codigo: str
    descripcion: str
    existencia: int
    minimo: int
    nivel: str                  # 'agotado' | 'bajo'
    cantidad_sugerida: int

    @property
    def texto(self) -> str:
        if self.nivel == "agotado":
            return f"{self.codigo} {self.descripcion}: AGOTADO (existencia {self.existencia})"
        return f"{self.codigo} {self.descripcion}: por agotarse ({self.existencia} de mínimo {self.minimo})"


def _entero(valor, nombre: str, minimo: Optional[int] = None) -> int:
    try:
        n = int(valor)
    except (TypeError, ValueError):
        raise ErrorInventario(f"{nombre} debe ser un número entero")
    if isinstance(valor, float) and valor != n:
        raise ErrorInventario(f"{nombre} debe ser un número entero")
    if minimo is not None and n < minimo:
        raise ErrorInventario(f"{nombre} debe ser mayor o igual a {minimo}")
    return n


class ServicioInventario:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio
        self.exigir_notas = EXIGIR_NOTAS_POR_OMISION      # regla de la nota de producto (ver arriba)

    # ------------------------------------------------------------------- notas
    def necesita_nota(self, codigo: str) -> bool:
        """¿Una entrada de piezas de este producto exige nota? (es nuevo en el inventario o está agotado)"""
        f = self.db.uno("SELECT existencia FROM inventario WHERE codigo=?", (codigo.strip().upper(),))
        return f is None or f["existencia"] <= 0

    def nota_de(self, codigo: str) -> str:
        f = self.db.uno("SELECT nota FROM inventario WHERE codigo=?", (codigo.strip().upper(),))
        return f["nota"] if f else ""

    @staticmethod
    def _limpiar_nota(nota) -> str:
        return " ".join(str(nota or "").split())[:300]

    def fijar_nota(self, codigo: str, nota: str) -> None:
        """Cambia la nota de un producto controlado (se puede editar cuando se quiera; vacía la borra)."""
        codigo = self._codigo(codigo)
        cur = self.db.ejecutar("UPDATE inventario SET nota=? WHERE codigo=?", (self._limpiar_nota(nota), codigo))
        if cur.rowcount == 0:
            raise ErrorInventario(f"{codigo} no está en el inventario; dalo de alta primero")

    def _exigir(self, exigir_nota: Optional[bool]) -> bool:
        return self.exigir_notas if exigir_nota is None else exigir_nota

    def faltan_notas(self, entradas: dict[str, int], notas: Optional[dict] = None) -> list[str]:
        """De ``{código: piezas}`` que van a entrar, los que exigen nota y no la traen (para pedirlas todas juntas)."""
        notas = {k.strip().upper(): self._limpiar_nota(v) for k, v in (notas or {}).items()}
        if not self.exigir_notas:
            return []
        return [c for c, n in entradas.items() if n > 0 and self.necesita_nota(c) and not notas.get(c.strip().upper())]

    def _pedir_nota(self, codigos: list[str]) -> ErrorNotaRequerida:
        return ErrorNotaRequerida(codigos, {c: self.descripcion(c) for c in codigos})

    # ------------------------------------------------------------- utilidades
    def _codigo(self, codigo: str) -> str:
        codigo = (codigo or "").strip().upper()
        if not self.app.catalogo.es_codigo_valido(codigo):
            raise ErrorInventario(f"Código inválido: {codigo or '(vacío)'}")
        return codigo

    def descripcion(self, codigo: str) -> str:
        try:
            return self.app.catalogo.generar_clave_mostrar(codigo)
        except Exception:  # noqa: BLE001 - un nombre no calculable no debe romper el inventario
            return codigo

    # ----------------------------------------------------------------- mínimo
    @property
    def minimo_global(self) -> int:
        return int(self.db.get_meta("minimo_global", str(MINIMO_GLOBAL_DEFECTO)))

    @minimo_global.setter
    def minimo_global(self, valor: int) -> None:
        self.fijar_minimo_global(valor)

    def fijar_minimo_global(self, valor: int) -> None:
        """Define el mínimo que usan los productos sin mínimo propio y reevalúa todo el inventario."""
        with self.db.transaccion():
            self.db.set_meta("minimo_global", str(_entero(valor, "El mínimo global", 0)))
            self.reevaluar_todo()

    def _minimo_efectivo(self, fila) -> int:
        return fila["minimo"] if fila["minimo"] is not None else self.minimo_global

    # ---------------------------------------------------------------- lectura
    def controlado(self, codigo: str) -> bool:
        return self.db.uno("SELECT 1 FROM inventario WHERE codigo=?", (codigo.upper(),)) is not None

    def mapa_existencias(self) -> dict[str, int]:
        """{código: existencia} de todos los productos controlados, en una sola consulta (para las columnas «En existencia»)."""
        return {f["codigo"]: f["existencia"] for f in self.db.consultar("SELECT codigo, existencia FROM inventario")}

    def existencia(self, codigo: str) -> Optional[int]:
        fila = self.db.uno("SELECT existencia FROM inventario WHERE codigo=?", (codigo.upper(),))
        return fila["existencia"] if fila else None

    def minimo_de(self, codigo: str) -> Optional[int]:
        fila = self.db.uno("SELECT existencia, minimo FROM inventario WHERE codigo=?", (codigo.upper(),))
        return self._minimo_efectivo(fila) if fila else None

    @staticmethod
    def _nivel(existencia: int, minimo: int) -> str:
        if existencia <= 0:
            return "agotado"
        return "bajo" if existencia <= minimo else "ok"

    def estado(self, codigo: str) -> Optional[str]:
        fila = self.db.uno("SELECT existencia, minimo FROM inventario WHERE codigo=?", (codigo.upper(),))
        return self._nivel(fila["existencia"], self._minimo_efectivo(fila)) if fila else None

    def listar(self, prefijo: str = "", solo_alertas: bool = False) -> list[dict]:
        filas = self.db.consultar(
            "SELECT codigo, existencia, minimo, nota, gran_venta FROM inventario WHERE codigo LIKE ? ORDER BY codigo",
            (prefijo.upper() + "%",))
        out = []
        for f in filas:
            minimo = self._minimo_efectivo(f)
            nivel = self._nivel(f["existencia"], minimo)
            if solo_alertas and nivel == "ok":
                continue
            out.append({"codigo": f["codigo"], "descripcion": self.descripcion(f["codigo"]),
                        "existencia": f["existencia"], "minimo": minimo,
                        "minimo_propio": f["minimo"] is not None, "nivel": nivel, "nota": f["nota"],
                        "gran_venta": f["gran_venta"]})
        return out

    def alertas(self) -> list[Alerta]:
        return [self._alerta(d["codigo"], d["existencia"], d["minimo"], d["nivel"], d["gran_venta"])
                for d in self.listar(solo_alertas=True)]

    def _alerta(self, codigo: str, existencia: int, minimo: int, nivel: str, gran_venta: Optional[int] = None) -> Alerta:
        return Alerta(codigo, self.descripcion(codigo), existencia, minimo, nivel,
                      self._sugerir(existencia, minimo, gran_venta))

    @staticmethod
    def _sugerir(existencia: int, minimo: int, gran_venta: Optional[int] = None) -> int:
        """Pedir lo necesario para llegar a la «gran venta» aprobada; sin ella, al doble del mínimo (al menos 1)."""
        meta = gran_venta if gran_venta else 2 * minimo
        return max(meta - max(existencia, 0), 1)

    # ---------------------------------------------------------- alta y ajuste
    def registrar(self, codigo: str, existencia: int, minimo: Optional[int] = None,
                  motivo: str = "alta / conteo", nota: str = "", exigir_nota: Optional[bool] = None) -> Optional[Alerta]:
        """Da de alta el producto, o fija su existencia a un valor contado (conteo físico).

        Si el producto es nuevo o estaba agotado y ahora queda con piezas, exige ``nota`` (nota de producto)."""
        codigo = self._codigo(codigo)
        existencia = _entero(existencia, "La existencia", 0)
        if minimo is not None:
            minimo = _entero(minimo, "El mínimo", 0)
        nota = self._limpiar_nota(nota)
        with self.db.transaccion():
            fila = self.db.uno("SELECT existencia, minimo FROM inventario WHERE codigo=?", (codigo,))
            anterior = fila["existencia"] if fila else 0
            if existencia > 0 and (fila is None or anterior <= 0) and not nota and self._exigir(exigir_nota):
                raise self._pedir_nota([codigo])
            nuevo_min = minimo if minimo is not None else (fila["minimo"] if fila else None)
            self.db.ejecutar(
                "INSERT INTO inventario(codigo, existencia, minimo, nota) VALUES(?,?,?,?) "
                "ON CONFLICT(codigo) DO UPDATE SET existencia=excluded.existencia, minimo=excluded.minimo, "
                "nota=CASE WHEN excluded.nota<>'' THEN excluded.nota ELSE inventario.nota END",
                (codigo, existencia, nuevo_min, nota))
            if not fila or anterior != existencia:
                self._movimiento(codigo, existencia - anterior, existencia, motivo, "")
            return self._evaluar(codigo)

    def fijar_minimo(self, codigo: str, minimo: Optional[int]) -> Optional[Alerta]:
        """``None`` devuelve el producto al mínimo global."""
        codigo = self._codigo(codigo)
        if not self.controlado(codigo):
            raise ErrorInventario(f"{codigo} no está en el inventario; dalo de alta primero")
        if minimo is not None:
            minimo = _entero(minimo, "El mínimo", 0)
        with self.db.transaccion():
            self.db.ejecutar("UPDATE inventario SET minimo=? WHERE codigo=?", (minimo, codigo))
            return self._evaluar(codigo)

    def fijar_plan(self, codigo: str, minimo: Optional[int], gran_venta: Optional[int]) -> Optional[Alerta]:
        """Mínimo y «gran venta» (cuánto tener por si cae un pedido grande). ``None`` los devuelve a global / doble del mínimo."""
        codigo = self._codigo(codigo)
        if not self.controlado(codigo):
            raise ErrorInventario(f"{codigo} no está en el inventario; dalo de alta primero")
        if minimo is not None:
            minimo = _entero(minimo, "El mínimo", 0)
        if gran_venta is not None:
            gran_venta = _entero(gran_venta, "La gran venta", 1)
            if gran_venta <= (minimo if minimo is not None else self.minimo_de(codigo)):
                raise ErrorInventario("La gran venta debe ser mayor que el mínimo")
        with self.db.transaccion():
            antes = self.db.uno("SELECT existencia, minimo, gran_venta FROM inventario WHERE codigo=?", (codigo,))
            viejo = self._sugerir(antes["existencia"], self._minimo_efectivo(antes), antes["gran_venta"])
            self.db.ejecutar("UPDATE inventario SET minimo=?, gran_venta=? WHERE codigo=?", (minimo, gran_venta, codigo))
            al = self._evaluar(codigo)
            ped = self.db.uno("SELECT cantidad, estado FROM pedidos WHERE codigo=?", (codigo,))
            if ped is not None and ped["estado"] == "pendiente" and ped["cantidad"] == viejo:      # no pisar lo que editó el usuario
                nueva = self._sugerir(antes["existencia"], minimo if minimo is not None else self.minimo_global, gran_venta)
                self.db.ejecutar("UPDATE pedidos SET cantidad=? WHERE codigo=?", (nueva, codigo))
            return al

    def ajustar(self, codigo: str, delta: int, motivo: str = "ajuste", referencia: str = "",
                permitir_negativo: bool = False, nota: str = "", exigir_nota: Optional[bool] = None) -> Optional[Alerta]:
        """Suma (entrada) o resta (salida) piezas. Devuelve la alerta si quedó agotado o bajo.

        Una entrada (+) a un producto agotado exige ``nota`` de producto."""
        codigo = self._codigo(codigo)
        delta = _entero(delta, "El ajuste")
        if delta == 0:
            raise ErrorInventario("El ajuste no puede ser 0")
        with self.db.transaccion():
            return self._aplicar(codigo, delta, motivo, referencia, permitir_negativo, nota,
                                 self._exigir(exigir_nota) and delta > 0)

    def _aplicar(self, codigo: str, delta: int, motivo: str, referencia: str,
                 permitir_negativo: bool = False, nota: str = "", exigir_nota: bool = False) -> Optional[Alerta]:
        fila = self.db.uno("SELECT existencia FROM inventario WHERE codigo=?", (codigo,))
        if fila is None:
            raise ErrorInventario(f"{codigo} no está en el inventario; dalo de alta primero")
        nota = self._limpiar_nota(nota)
        if exigir_nota and delta > 0 and fila["existencia"] <= 0 and not nota:
            raise self._pedir_nota([codigo])
        nueva = fila["existencia"] + delta
        if nueva < 0 and not permitir_negativo:
            raise ErrorInventario(
                f"{codigo}: solo hay {fila['existencia']} en existencia y se piden {-delta}")
        if nota and delta > 0:
            self.db.ejecutar("UPDATE inventario SET existencia=?, nota=? WHERE codigo=?", (nueva, nota, codigo))
        else:
            self.db.ejecutar("UPDATE inventario SET existencia=? WHERE codigo=?", (nueva, codigo))
        self._movimiento(codigo, delta, nueva, motivo, referencia)
        return self._evaluar(codigo)

    def _movimiento(self, codigo, delta, resultante, motivo, referencia) -> None:
        self.db.ejecutar(
            "INSERT INTO movimientos(fecha, codigo, delta, resultante, motivo, referencia) VALUES(?,?,?,?,?,?)",
            (ahora(), codigo, delta, resultante, motivo, referencia))

    def escanear(self, texto, cantidad: int = 1, alta_automatica: bool = True, nota: str = "") -> dict:
        """Un escaneo = +``cantidad`` (por defecto 1) al inventario. Entiende códigos internos y códigos externos vinculados.

        Si el producto aún no se controla se da de alta con esa cantidad (``alta_automatica``). Si el código no se reconoce
        o no está vinculado a un producto del catálogo NO se cambia nada y el resultado dice por qué (``motivo``).
        Devuelve un diccionario sencillo (sirve igual para la pantalla, la consola y la app móvil)."""
        cantidad = _entero(cantidad, "La cantidad", 1)
        r = self.app.codigos_externos.resolver(texto)
        base = {"ok": False, "tipo": r.tipo, "texto": r.texto, "gtin": r.gtin, "descripcion": r.descripcion, "mensaje": r.mensaje,
                "codigo": r.codigo_interno, "marca": r.marca}
        if not r.reconocido:
            return {**base, "motivo": "sin_vincular" if r.tipo == "externo_sin_vincular" else r.tipo}
        codigo = r.codigo_interno
        with self.db.transaccion():
            antes = self.existencia(codigo)
            if antes is None:
                if not alta_automatica:
                    return {**base, "motivo": "sin_control"}
                alerta = self.registrar(codigo, cantidad, None, "alta por escaneo", nota)
            else:
                alerta = self._aplicar(codigo, cantidad, "escaneo", str(texto).strip(), False, nota, self.exigir_notas)
        return {**base, "ok": True, "motivo": "", "antes": antes, "despues": self.existencia(codigo), "nuevo": antes is None,
                "cantidad": cantidad, "alerta": alerta.texto if alerta else None}

    def quitar(self, codigo: str) -> None:
        """Deja de controlar el producto (borra su existencia, no su historial)."""
        codigo = self._codigo(codigo)
        with self.db.transaccion():
            self.db.ejecutar("DELETE FROM inventario WHERE codigo=?", (codigo,))
            self.db.ejecutar("DELETE FROM pedidos WHERE codigo=? AND estado='pendiente'", (codigo,))

    def movimientos(self, codigo: str, limite: int = 50) -> list[dict]:
        return [dict(f) for f in self.db.consultar(
            "SELECT fecha, delta, resultante, motivo, referencia FROM movimientos "
            "WHERE codigo=? ORDER BY id DESC LIMIT ?", (codigo.upper(), limite))]

    # ----------------------------------------------------- evaluación / pedidos
    def _evaluar(self, codigo: str) -> Optional[Alerta]:
        """Sincroniza la lista de pedidos con el estado actual. Devuelve la alerta si la hay."""
        fila = self.db.uno("SELECT existencia, minimo, gran_venta FROM inventario WHERE codigo=?", (codigo,))
        if fila is None:
            return None
        minimo = self._minimo_efectivo(fila)
        existencia = fila["existencia"]
        gran = fila["gran_venta"]
        nivel = self._nivel(existencia, minimo)
        pedido = self.db.uno("SELECT estado FROM pedidos WHERE codigo=?", (codigo,))
        if nivel == "ok":
            if pedido is not None and pedido["estado"] == "pendiente":
                self.db.ejecutar("DELETE FROM pedidos WHERE codigo=?", (codigo,))
            elif pedido is not None:
                self.db.ejecutar("UPDATE pedidos SET existencia=?, minimo=? WHERE codigo=?",
                                 (existencia, minimo, codigo))
            return None
        motivo = "agotado" if nivel == "agotado" else "por_agotarse"
        if pedido is None:
            self.db.ejecutar(
                "INSERT INTO pedidos(codigo, motivo, existencia, minimo, cantidad, estado, fecha) "
                "VALUES(?,?,?,?,?,'pendiente',?)",
                (codigo, motivo, existencia, minimo, self._sugerir(existencia, minimo, gran), ahora()))
        else:
            self.db.ejecutar("UPDATE pedidos SET motivo=?, existencia=?, minimo=? WHERE codigo=?",
                             (motivo, existencia, minimo, codigo))
        return self._alerta(codigo, existencia, minimo, nivel, gran)

    def reevaluar_todo(self) -> list[Alerta]:
        with self.db.transaccion():
            for f in self.db.consultar("SELECT codigo FROM inventario"):
                self._evaluar(f["codigo"])
        return self.alertas()

    def pedidos(self, estado: Optional[str] = None) -> list[dict]:
        sql = "SELECT codigo, motivo, existencia, minimo, cantidad, estado, fecha FROM pedidos"
        params: tuple = ()
        if estado:
            sql += " WHERE estado=?"
            params = (estado,)
        sql += " ORDER BY CASE motivo WHEN 'agotado' THEN 0 ELSE 1 END, codigo"
        return [dict(f, descripcion=self.descripcion(f["codigo"])) for f in self.db.consultar(sql, params)]

    def cambiar_cantidad_pedido(self, codigo: str, cantidad: int) -> None:
        cantidad = _entero(cantidad, "La cantidad a pedir", 1)
        cur = self.db.ejecutar("UPDATE pedidos SET cantidad=? WHERE codigo=?", (cantidad, codigo.upper()))
        if cur.rowcount == 0:
            raise ErrorInventario(f"{codigo.upper()} no está en la lista de pedidos")

    def marcar_pedido(self, codigo: str, hecho: bool = True) -> None:
        """Marca el producto como ya pedido al proveedor (o lo regresa a pendiente)."""
        cur = self.db.ejecutar("UPDATE pedidos SET estado=? WHERE codigo=?",
                               ("pedido" if hecho else "pendiente", codigo.upper()))
        if cur.rowcount == 0:
            raise ErrorInventario(f"{codigo.upper()} no está en la lista de pedidos")

    def quitar_pedido(self, codigo: str) -> None:
        self.db.ejecutar("DELETE FROM pedidos WHERE codigo=?", (codigo.upper(),))

    def recibir(self, codigo: str, cantidad: Optional[int] = None, nota: str = "") -> Optional[Alerta]:
        """Entrada de mercancía pedida. Sin cantidad usa la cantidad del pedido."""
        codigo = self._codigo(codigo)
        with self.db.transaccion():
            if cantidad is None:
                fila = self.db.uno("SELECT cantidad FROM pedidos WHERE codigo=?", (codigo,))
                if fila is None:
                    raise ErrorInventario(f"{codigo} no está en la lista de pedidos; indica la cantidad")
                cantidad = fila["cantidad"]
            cantidad = _entero(cantidad, "La cantidad recibida", 1)
            alerta = self._aplicar(codigo, cantidad, "recepción de pedido", "", False, nota, self.exigir_notas)
            if alerta is None:   # ya salió del umbral: el pedido (aunque estuviera 'pedido') se cierra
                self.db.ejecutar("DELETE FROM pedidos WHERE codigo=?", (codigo,))
            return alerta

    def exportar_pedidos_csv(self, ruta: str | Path) -> int:
        filas = self.pedidos()
        with open(ruta, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.writer(f)
            w.writerow(["codigo", "descripcion", "motivo", "existencia", "minimo", "cantidad_a_pedir", "estado"])
            for p in filas:
                w.writerow([p["codigo"], p["descripcion"], p["motivo"], p["existencia"], p["minimo"],
                            p["cantidad"], p["estado"]])
        return len(filas)
