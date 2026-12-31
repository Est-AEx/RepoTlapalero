"""Biblioteca de códigos de barras EXTERNOS (de fabricantes: Truper, etc.).

Es independiente del catálogo propio y de los códigos que genera la aplicación. Su única función es:
* cargar bases de datos de fabricantes (CSV / Excel / JSON) y guardar códigos a mano,
* reconocer un código al escanearlo (``resolver``) y decir a qué producto del catálogo equivale,
* y **nunca aceptar dos veces el mismo código**: cualquier intento de guardar un código que ya existe levanta una
  ``AlarmaCodigoDuplicado`` (la interfaz la muestra con aviso sonoro). En una importación los conflictos no se guardan
  y se informan aparte.

Los códigos se comparan en forma canónica (GTIN de 14 dígitos), así que «012345678905» (UPC-A) y «0012345678905»
(EAN-13) son el mismo código. Se valida el dígito de control: una lectura o un dato con dígito incorrecto se rechaza.
"""
from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from ..storage.negocio_store import ahora
from .carteras import escribir_tabla, leer_tabla

LONGITUDES = (8, 12, 13, 14)


class ErrorCodigoExterno(ValueError):
    pass


class AlarmaCodigoDuplicado(ErrorCodigoExterno):
    """¡Ese código de barras ya existe! ``existente`` trae el registro que ya estaba guardado."""

    def __init__(self, mensaje: str, gtin: str, existente: dict, nuevo: Optional[dict] = None):
        super().__init__(mensaje)
        self.gtin, self.existente, self.nuevo = gtin, existente, nuevo or {}


# ------------------------------------------------------------------------------- códigos
def digito_control_ok(digitos: str) -> bool:
    """Dígito de control GTIN (módulo 10) válido para 8, 12, 13 o 14 dígitos."""
    if not digitos.isdigit() or len(digitos) not in LONGITUDES:
        return False
    cuerpo, dc = digitos[:-1], int(digitos[-1])
    suma = sum(int(d) * (3 if i % 2 == 0 else 1) for i, d in enumerate(reversed(cuerpo)))
    return (10 - suma % 10) % 10 == dc


def limpiar_codigo(texto) -> str:
    """Solo dígitos: quita espacios, guiones y el apóstrofo/decimal que dejan las hojas de cálculo (``7501206600141.0``)."""
    t = str(texto if texto is not None else "").strip()
    if re.fullmatch(r"\d+\.0+", t):
        t = t.split(".")[0]
    return re.sub(r"[\s\-'’]", "", t)


def normalizar_gtin(texto) -> str:
    """Devuelve el GTIN de 14 dígitos o levanta ``ErrorCodigoExterno``."""
    t = limpiar_codigo(texto)
    if not t.isdigit():
        raise ErrorCodigoExterno(f"«{texto}» no es un código de barras (solo lleva dígitos)")
    if len(t) not in LONGITUDES:
        raise ErrorCodigoExterno(f"«{t}» tiene {len(t)} dígitos: un código de barras tiene 8, 12, 13 o 14")
    if not digito_control_ok(t):
        raise ErrorCodigoExterno(f"«{t}»: el dígito de control no cuadra (lectura o captura incorrecta)")
    return t.zfill(14)


def es_gtin_valido(texto) -> bool:
    try:
        normalizar_gtin(texto)
        return True
    except ErrorCodigoExterno:
        return False


def _sin_acentos(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", str(t)) if unicodedata.category(c) != "Mn")


def _col(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _sin_acentos(t).lower()).strip("_")


SINONIMOS = {
    "codigo": ("codigo_de_barras", "codigo_barras", "cod_barras", "codigobarras", "ean", "ean13", "ean_13", "upc", "gtin", "barcode",
               "bar_code", "cb", "codigo_ean", "codigo_upc", "codigo"),
    "descripcion": ("descripcion", "descripcion_del_producto", "nombre", "producto", "articulo", "description", "detalle", "nombre_producto"),
    "marca": ("marca", "fabricante", "brand"),
    "referencia": ("modelo", "clave", "referencia", "sku", "codigo_fabricante", "no_parte", "numero_de_parte"),
    "codigo_interno": ("codigo_interno", "codigo_tlapos", "interno", "codigo_catalogo"),
}


def detectar_columnas(encabezados: Iterable[str]) -> dict[str, str]:
    """{campo: encabezado original}. Prefiere el sinónimo más específico (p. ej. «código de barras» sobre «código»)."""
    por_norma = {_col(h): h for h in encabezados if str(h).strip()}
    out = {}
    for campo, sinonimos in SINONIMOS.items():
        for s in sinonimos:
            if s in por_norma:
                out[campo] = por_norma[s]
                break
    return out


@dataclass
class Resolucion:
    tipo: str                      # interno | externo | externo_sin_vincular | desconocido | invalido | vacio
    texto: str = ""
    codigo_interno: str = ""
    descripcion: str = ""
    marca: str = ""
    gtin: str = ""
    mensaje: str = ""

    @property
    def reconocido(self) -> bool:
        return self.tipo in ("interno", "externo")


@dataclass
class ResultadoExternos:
    nuevos: int = 0
    ya_existian: int = 0                                         # mismo código y mismos datos: sin cambios
    conflictos: list[dict] = field(default_factory=list)         # mismo código con datos distintos → NO se guardan
    invalidos: list[tuple[int, str]] = field(default_factory=list)
    corregidos: list[tuple[int, str, str]] = field(default_factory=list)   # (fila, original, corregido): cero inicial perdido
    simulado: bool = False

    @property
    def alarma(self) -> bool:
        return bool(self.conflictos)

    @property
    def texto(self) -> str:
        return (f"{'SIMULACIÓN: ' if self.simulado else ''}{self.nuevos} nuevos, {self.ya_existian} ya existían, "
                f"{len(self.conflictos)} CONFLICTOS, {len(self.invalidos)} inválidos"
                + (f", {len(self.corregidos)} con cero inicial recuperado" if self.corregidos else ""))


class CodigosExternos:
    CAMPOS = ("descripcion", "marca", "referencia", "codigo_interno")

    def __init__(self, app):
        self.app = app
        self.db = app.negocio

    # ------------------------------------------------------------------ utilidades
    def es_producto(self, codigo: str) -> bool:
        """¿Es un producto real del catálogo? Los materiales marcador (G-MAT … Z-MAT, «casillas libres») aceptan cualquier
        combinación de letras, así que NO cuentan: una lectura mala del escáner no debe sumar inventario a un código inventado."""
        codigo = (codigo or "").strip().upper()
        if not self.app.catalogo.es_codigo_valido(codigo):
            return False
        return self.app.config.get("dic_categoria_mostrar", {}).get(codigo[0]) != f"{codigo[0]}-MAT"

    def _interno_valido(self, codigo: str) -> str:
        codigo = (codigo or "").strip().upper()
        if codigo and not self.es_producto(codigo):
            raise ErrorCodigoExterno(f"{codigo} no es un código del catálogo")
        return codigo

    def _fila(self, gtin: str) -> Optional[dict]:
        f = self.db.uno("SELECT * FROM codigos_externos WHERE gtin=?", (gtin,))
        return dict(f) if f else None

    def _datos(self, descripcion, marca, referencia, codigo_interno) -> dict:
        d = {"descripcion": str(descripcion or "").strip(), "marca": str(marca or "").strip(),
             "referencia": str(referencia or "").strip(), "codigo_interno": self._interno_valido(codigo_interno)}
        if not d["descripcion"]:
            raise ErrorCodigoExterno("La descripción es obligatoria")
        return d

    def _choca_con_interno(self, codigo: str) -> None:
        if self.app.catalogo.es_codigo_valido(codigo.upper()):
            raise ErrorCodigoExterno(f"{codigo} coincide con un código interno del catálogo: no puede ser un código externo")

    # ------------------------------------------------------------------- altas y cambios
    def agregar(self, codigo, descripcion, marca="", codigo_interno="", fuente="manual", referencia="") -> str:
        gtin = normalizar_gtin(codigo)
        impreso = limpiar_codigo(codigo)
        self._choca_con_interno(impreso)
        datos = self._datos(descripcion, marca, referencia, codigo_interno)
        existente = self._fila(gtin)
        if existente:
            raise AlarmaCodigoDuplicado(
                f"¡CÓDIGO DUPLICADO! {impreso} ya está registrado como «{existente['descripcion']}»"
                + (f" ({existente['marca']})" if existente["marca"] else "")
                + (f", vinculado a {existente['codigo_interno']}" if existente["codigo_interno"] else "") + ".",
                gtin, existente, {"codigo": impreso, **datos})
        t = ahora()
        self.db.ejecutar(
            "INSERT INTO codigos_externos(gtin, codigo, descripcion, marca, referencia, codigo_interno, fuente, creado, actualizado) "
            "VALUES(?,?,?,?,?,?,?,?,?)", (gtin, impreso, datos["descripcion"], datos["marca"], datos["referencia"],
                                          datos["codigo_interno"], fuente, t, t))
        return gtin

    def obtener(self, codigo) -> Optional[dict]:
        try:
            return self._fila(normalizar_gtin(codigo))
        except ErrorCodigoExterno:
            return None

    def actualizar(self, codigo, **datos) -> None:
        gtin = normalizar_gtin(codigo)
        actual = self._fila(gtin)
        if actual is None:
            raise ErrorCodigoExterno(f"{limpiar_codigo(codigo)} no está en la biblioteca")
        d = self._datos(*(datos.get(k, actual[k]) for k in self.CAMPOS[:3]), datos.get("codigo_interno", actual["codigo_interno"]))
        self.db.ejecutar("UPDATE codigos_externos SET descripcion=?, marca=?, referencia=?, codigo_interno=?, actualizado=? WHERE gtin=?",
                         (d["descripcion"], d["marca"], d["referencia"], d["codigo_interno"], ahora(), gtin))

    def vincular(self, codigo, codigo_interno: str) -> None:
        if not (codigo_interno or "").strip():
            raise ErrorCodigoExterno("Indica el código del catálogo")
        self.actualizar(codigo, codigo_interno=codigo_interno)

    def desvincular(self, codigo) -> None:
        self.actualizar(codigo, codigo_interno="")

    def eliminar(self, codigo) -> None:
        gtin = normalizar_gtin(codigo)
        if self.db.ejecutar("DELETE FROM codigos_externos WHERE gtin=?", (gtin,)).rowcount == 0:
            raise ErrorCodigoExterno(f"{limpiar_codigo(codigo)} no está en la biblioteca")

    # ------------------------------------------------------------------------- consulta
    def buscar(self, texto: str = "", solo_sin_vincular: bool = False, limite: int = 1000) -> list[dict]:
        sql, p = "SELECT * FROM codigos_externos WHERE 1=1", []
        if texto.strip():
            like = f"%{texto.strip()}%"
            sql += " AND (codigo LIKE ? OR descripcion LIKE ? OR marca LIKE ? OR referencia LIKE ? OR codigo_interno LIKE ?)"
            p += [like] * 5
        if solo_sin_vincular:
            sql += " AND codigo_interno=''"
        sql += " ORDER BY marca COLLATE NOCASE, descripcion COLLATE NOCASE LIMIT ?"
        return [dict(f) for f in self.db.consultar(sql, p + [limite])]

    def contar(self) -> dict:
        t = self.db.uno("SELECT COUNT(*) n, COALESCE(SUM(codigo_interno<>''),0) v FROM codigos_externos")
        return {"total": t["n"], "vinculados": t["v"], "sin_vincular": t["n"] - t["v"]}

    def de_producto(self, codigo_interno: str) -> list[dict]:
        return [dict(f) for f in self.db.consultar("SELECT * FROM codigos_externos WHERE codigo_interno=? ORDER BY codigo",
                                                   (codigo_interno.upper(),))]

    def resolver(self, texto) -> Resolucion:
        """¿Qué es lo que se escaneó/escribió? (código interno del catálogo, código externo vinculado, etc.)"""
        t = str(texto or "").strip()
        if not t:
            return Resolucion("vacio", t, mensaje="No se leyó nada")
        cat = self.app.catalogo
        if self.es_producto(t):
            return Resolucion("interno", t, t.upper(), cat.generar_clave_mostrar(t.upper()))
        if not re.fullmatch(r"[\d\s\-]+(\.0+)?", t):
            return Resolucion("desconocido", t, mensaje=f"«{t}» no es un código del catálogo ni un código de barras")
        try:
            gtin = normalizar_gtin(t)
        except ErrorCodigoExterno as e:
            return Resolucion("invalido", t, mensaje=str(e))
        f = self._fila(gtin)
        if f is None:
            return Resolucion("desconocido", t, gtin=gtin, mensaje=f"El código {limpiar_codigo(t)} no está en la biblioteca")
        if not f["codigo_interno"]:
            return Resolucion("externo_sin_vincular", t, "", f["descripcion"], f["marca"], gtin,
                              "Código reconocido pero sin vincular a un producto del catálogo")
        return Resolucion("externo", t, f["codigo_interno"], cat.generar_clave_mostrar(f["codigo_interno"]), f["marca"], gtin)

    # ------------------------------------------------------------------ importar / exportar
    def importar(self, ruta, fuente: str = "", mapeo: Optional[dict] = None, simular: bool = False) -> ResultadoExternos:
        filas = leer_tabla(Path(ruta))
        return self.importar_filas(filas, fuente or Path(ruta).name, mapeo, simular)

    def importar_filas(self, filas: list[dict], fuente: str = "", mapeo: Optional[dict] = None,
                       simular: bool = False) -> ResultadoExternos:
        res = ResultadoExternos(simulado=simular)
        if not filas:
            return res
        cols = {**detectar_columnas(filas[0].keys()), **(mapeo or {})}
        if "codigo" not in cols or "descripcion" not in cols:
            raise ErrorCodigoExterno("No encontré las columnas del código de barras y de la descripción. Encabezados vistos: "
                                     + ", ".join(map(str, filas[0].keys())) + ". Indica el mapeo de columnas.")
        vistos: dict[str, tuple[int, dict]] = {}
        conflictos_gtin: set[str] = set()
        candidatos: list[tuple[int, str, str, dict]] = []
        for n, f in enumerate(filas, start=2):
            crudo = f.get(cols["codigo"])
            if not limpiar_codigo(crudo):
                continue
            original = limpiar_codigo(crudo)
            try:
                try:
                    gtin = normalizar_gtin(original)
                except ErrorCodigoExterno:
                    if len(original) in (7, 11) and original.isdigit() and digito_control_ok("0" + original):   # Excel quitó un cero inicial
                        gtin = normalizar_gtin("0" + original)
                        res.corregidos.append((n, original, "0" + original))
                        original = "0" + original
                    else:
                        raise
                self._choca_con_interno(original)
                datos = self._datos(f.get(cols["descripcion"]), f.get(cols.get("marca", "")), f.get(cols.get("referencia", "")),
                                    f.get(cols.get("codigo_interno", ""), ""))
            except ErrorCodigoExterno as e:
                res.invalidos.append((n, str(e)))
                continue
            if gtin in vistos:
                previo_n, previo = vistos[gtin]
                if previo != datos:
                    conflictos_gtin.add(gtin)
                    res.conflictos.append({"codigo": original, "motivo": f"aparece en las filas {previo_n} y {n} con datos distintos",
                                           "existente": previo, "nuevo": datos})
                continue
            vistos[gtin] = (n, datos)
            candidatos.append((n, gtin, original, datos))
        with self.db.transaccion():
            t = ahora()
            for n, gtin, original, datos in candidatos:
                if gtin in conflictos_gtin:
                    continue
                existente = self._fila(gtin)
                if existente is None:
                    if not simular:
                        self.db.ejecutar(
                            "INSERT INTO codigos_externos(gtin, codigo, descripcion, marca, referencia, codigo_interno, fuente, creado, actualizado) "
                            "VALUES(?,?,?,?,?,?,?,?,?)", (gtin, original, datos["descripcion"], datos["marca"], datos["referencia"],
                                                          datos["codigo_interno"], fuente, t, t))
                    res.nuevos += 1
                elif all(existente[k] == datos[k] for k in ("descripcion", "marca", "referencia")) and \
                        (not datos["codigo_interno"] or existente["codigo_interno"] == datos["codigo_interno"]):
                    res.ya_existian += 1
                else:
                    res.conflictos.append({"codigo": original, "motivo": "ya existe con datos distintos",
                                           "existente": {k: existente[k] for k in self.CAMPOS},
                                           "nuevo": datos})
        return res

    def exportar(self, ruta) -> int:
        filas = [{k: f[k] for k in ("codigo", "descripcion", "marca", "referencia", "codigo_interno", "fuente")} for f in self.buscar(limite=10_000_000)]
        escribir_tabla(Path(ruta), filas, ["codigo", "descripcion", "marca", "referencia", "codigo_interno", "fuente"], "Codigos")
        return len(filas)
