"""Carteras de clientes y de proveedores (altas, cambios, búsqueda, importar y exportar).

* Clientes: además de los datos de contacto guardan los **datos fiscales** que pide una factura
  (RFC, razón social, régimen fiscal, uso de CFDI y código postal fiscal).
* Proveedores: contacto y condiciones de pago.
* Nada se borra: «desactivar» oculta el registro pero conserva el historial (las ventas guardan
  una copia de los datos fiscales del cliente al momento de vender).
* Importar acepta CSV, JSON o Excel; reconoce a un registro existente por RFC (o, sin RFC, por nombre).
  Con ``simular=True`` solo informa qué pasaría, sin escribir nada.
"""
from __future__ import annotations

import csv
import json
import re
import unicodedata
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, Optional

from ..storage.negocio_store import ahora

RFC_GENERICOS = ("XAXX010101000", "XEXX010101000")      # público en general nacional / extranjero
_RFC_FISICA = re.compile(r"^[A-ZÑ&]{4}\d{6}[A-Z0-9]{3}$")
_RFC_MORAL = re.compile(r"^[A-ZÑ&]{3}\d{6}[A-Z0-9]{3}$")


ETIQUETAS = {"nombre": "Nombre", "rfc": "RFC", "razon_social": "Razón social (como en la constancia fiscal)",
             "regimen_fiscal": "Régimen fiscal (clave, ej. 612)", "uso_cfdi": "Uso de CFDI (clave, ej. G03)",
             "cp_fiscal": "Código postal fiscal", "email": "Correo", "telefono": "Teléfono", "direccion": "Dirección",
             "notas": "Notas", "contacto": "Persona de contacto", "condiciones": "Condiciones de pago"}


class ErrorCartera(ValueError):
    pass


def validar_rfc(rfc: str) -> bool:
    """Solo valida el FORMATO (12 o 13 caracteres); no consulta al SAT."""
    rfc = (rfc or "").strip().upper()
    return bool(_RFC_FISICA.match(rfc) or _RFC_MORAL.match(rfc))


@dataclass
class ResultadoImportacion:
    creados: int = 0
    actualizados: int = 0
    omitidos: int = 0
    errores: list[tuple[int, str]] = field(default_factory=list)     # (número de fila, motivo)
    simulado: bool = False

    @property
    def texto(self) -> str:
        t = (f"{'SIMULACIÓN: ' if self.simulado else ''}{self.creados} nuevos, {self.actualizados} actualizados, "
             f"{self.omitidos} sin cambios, {len(self.errores)} con error")
        return t


def _sin_acentos(t: str) -> str:
    return "".join(c for c in unicodedata.normalize("NFD", t) if unicodedata.category(c) != "Mn")


def _clave_columna(t: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", _sin_acentos(str(t)).lower()).strip("_")


class Cartera:
    tabla = ""
    etiqueta = ""
    campos: tuple[str, ...] = ()
    sinonimos: dict[str, str] = {}

    def __init__(self, app):
        self.app = app
        self.db = app.negocio

    # ------------------------------------------------------------ validación
    def _limpiar(self, datos: dict) -> dict:
        d = {k: ("" if datos.get(k) is None else str(datos.get(k)).strip()) for k in self.campos}
        if not d["nombre"]:
            raise ErrorCartera("El nombre es obligatorio")
        d["rfc"] = d["rfc"].upper().replace(" ", "")
        if d["rfc"] and not validar_rfc(d["rfc"]):
            raise ErrorCartera(f"RFC con formato inválido: {d['rfc']} (12 caracteres para moral, 13 para física)")
        if d.get("email") and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", d["email"]):
            raise ErrorCartera(f"Correo inválido: {d['email']}")
        if d.get("cp_fiscal") and not re.match(r"^\d{5}$", d["cp_fiscal"]):
            raise ErrorCartera(f"El código postal fiscal debe tener 5 dígitos: {d['cp_fiscal']}")
        return d

    def _rfc_repetido(self, rfc: str, excepto: Optional[int] = None) -> Optional[dict]:
        if not rfc or rfc in RFC_GENERICOS:
            return None
        f = self.db.uno(f"SELECT id, nombre FROM {self.tabla} WHERE rfc=? AND activo=1 AND id<>?", (rfc, excepto or -1))
        return dict(f) if f else None

    # ------------------------------------------------------------------ CRUD
    def crear(self, **datos) -> int:
        d = self._limpiar(datos)
        rep = self._rfc_repetido(d["rfc"])
        if rep:
            raise ErrorCartera(f"Ya existe {rep['nombre']} con el RFC {d['rfc']}")
        t = ahora()
        cols = list(self.campos) + ["creado", "actualizado"]
        cur = self.db.ejecutar(
            f"INSERT INTO {self.tabla}({','.join(cols)}) VALUES({','.join('?' * len(cols))})",
            [d[k] for k in self.campos] + [t, t])
        return cur.lastrowid

    def actualizar(self, id_: int, **datos) -> None:
        actual = self.obtener(id_)
        d = self._limpiar({**{k: actual[k] for k in self.campos}, **datos})
        rep = self._rfc_repetido(d["rfc"], id_)
        if rep:
            raise ErrorCartera(f"Ya existe {rep['nombre']} con el RFC {d['rfc']}")
        sets = ",".join(f"{k}=?" for k in self.campos)
        self.db.ejecutar(f"UPDATE {self.tabla} SET {sets}, actualizado=? WHERE id=?",
                         [d[k] for k in self.campos] + [ahora(), id_])

    def obtener(self, id_: int) -> dict:
        f = self.db.uno(f"SELECT * FROM {self.tabla} WHERE id=?", (id_,))
        if f is None:
            raise ErrorCartera(f"No existe el registro {id_} en {self.etiqueta}")
        return dict(f)

    def listar(self, buscar: str = "", incluir_inactivos: bool = False, limite: int = 1000) -> list[dict]:
        sql, params = f"SELECT * FROM {self.tabla} WHERE 1=1", []
        if not incluir_inactivos:
            sql += " AND activo=1"
        if buscar.strip():
            like = f"%{buscar.strip()}%"
            sql += " AND (nombre LIKE ? OR rfc LIKE ? OR telefono LIKE ? OR email LIKE ?)"
            params += [like] * 4
        sql += " ORDER BY nombre COLLATE NOCASE LIMIT ?"
        return [dict(f) for f in self.db.consultar(sql, params + [limite])]

    def activar(self, id_: int, activo: bool) -> None:
        self.obtener(id_)
        if activo:
            r = self.obtener(id_)
            rep = self._rfc_repetido(r["rfc"], id_)
            if rep:
                raise ErrorCartera(f"No se puede reactivar: {rep['nombre']} ya usa el RFC {r['rfc']}")
        self.db.ejecutar(f"UPDATE {self.tabla} SET activo=?, actualizado=? WHERE id=?", (1 if activo else 0, ahora(), id_))

    def contar(self) -> int:
        return self.db.uno(f"SELECT COUNT(*) n FROM {self.tabla} WHERE activo=1")["n"]

    # ----------------------------------------------------------- exportación
    def filas_exportables(self, incluir_inactivos: bool = False) -> list[dict]:
        return [{k: r[k] for k in self.campos} | ({"activo": "SI" if r["activo"] else "NO"} if incluir_inactivos else {})
                for r in self.listar(incluir_inactivos=incluir_inactivos, limite=10_000_000)]

    def exportar(self, ruta: str | Path, incluir_inactivos: bool = False) -> int:
        """Exporta según la extensión: .csv, .json o .xlsx."""
        filas = self.filas_exportables(incluir_inactivos)
        escribir_tabla(Path(ruta), filas, list(self.campos) + (["activo"] if incluir_inactivos else []), self.etiqueta)
        return len(filas)

    # ----------------------------------------------------------- importación
    def importar(self, ruta: str | Path, solo_nuevos: bool = False, simular: bool = False) -> ResultadoImportacion:
        return self.importar_filas(leer_tabla(Path(ruta)), solo_nuevos=solo_nuevos, simular=simular)

    def _normalizar_fila(self, fila: dict) -> dict:
        out = {}
        for k, v in fila.items():
            clave = _clave_columna(k)
            clave = self.sinonimos.get(clave, clave)
            if clave in self.campos or clave == "activo":
                out[clave] = v
        return out

    def _buscar_existente(self, d: dict) -> Optional[dict]:
        if d["rfc"] and d["rfc"] not in RFC_GENERICOS:
            f = self.db.uno(f"SELECT * FROM {self.tabla} WHERE rfc=?", (d["rfc"],))
            if f:
                return dict(f)
        f = self.db.uno(f"SELECT * FROM {self.tabla} WHERE nombre=? COLLATE NOCASE AND "
                        f"(rfc='' OR rfc=?)", (d["nombre"], d["rfc"]))
        return dict(f) if f else None

    def importar_filas(self, filas: Iterable[dict], solo_nuevos: bool = False,
                       simular: bool = False) -> ResultadoImportacion:
        res = ResultadoImportacion(simulado=simular)
        vistos: set[str] = set()
        with self.db.transaccion():
            for n, bruta in enumerate(filas, start=2):          # fila 1 = encabezados
                try:
                    fila = self._normalizar_fila(bruta)
                    if not any(str(v).strip() for v in fila.values() if v is not None):
                        continue
                    d = self._limpiar(fila)
                    llave = d["rfc"] or d["nombre"].lower()
                    if llave in vistos:
                        raise ErrorCartera(f"Repetido dentro del archivo: {d['rfc'] or d['nombre']}")
                    vistos.add(llave)
                    existente = self._buscar_existente(d)
                    if existente is None:
                        if not simular:
                            self.crear(**d)
                        res.creados += 1
                    elif solo_nuevos or all(str(existente[k]) == d[k] for k in self.campos):
                        res.omitidos += 1
                    else:
                        if not simular:
                            self.actualizar(existente["id"], **d)
                            if not existente["activo"]:
                                self.activar(existente["id"], True)
                        res.actualizados += 1
                except ErrorCartera as e:
                    res.errores.append((n, str(e)))
        return res


class CarteraClientes(Cartera):
    tabla, etiqueta = "clientes", "Clientes"
    campos = ("nombre", "rfc", "razon_social", "regimen_fiscal", "uso_cfdi", "cp_fiscal",
              "email", "telefono", "direccion", "notas")
    sinonimos = {"razon": "razon_social", "razon_social_": "razon_social", "regimen": "regimen_fiscal",
                 "uso": "uso_cfdi", "uso_de_cfdi": "uso_cfdi", "cp": "cp_fiscal", "codigo_postal": "cp_fiscal",
                 "c_p": "cp_fiscal", "correo": "email", "e_mail": "email", "tel": "telefono",
                 "domicilio": "direccion", "cliente": "nombre"}

    REQUERIDOS_FACTURA = (("rfc", "RFC"), ("razon_social", "razón social"), ("cp_fiscal", "código postal fiscal"))
    RECOMENDADOS_FACTURA = (("regimen_fiscal", "régimen fiscal"), ("uso_cfdi", "uso de CFDI"))

    def faltantes_factura(self, cliente: dict) -> tuple[list[str], list[str]]:
        """(obligatorios que faltan, recomendados que faltan) para poder facturarle."""
        falta = [e for k, e in self.REQUERIDOS_FACTURA if not str(cliente.get(k, "")).strip()]
        if cliente.get("rfc") in RFC_GENERICOS:
            falta = [f for f in falta if f != "razón social"]
        rec = [e for k, e in self.RECOMENDADOS_FACTURA if not str(cliente.get(k, "")).strip()]
        return falta, rec + self.avisos_catalogo(cliente)

    @staticmethod
    def avisos_catalogo(cliente: dict) -> list[str]:
        """Avisos (no errores) si el régimen o el uso de CFDI no cuadran con el catálogo del SAT que conocemos."""
        from .sat import REGIMENES, USOS_CFDI, uso_compatible
        reg, uso, rfc = (str(cliente.get(k, "")).strip().upper() for k in ("regimen_fiscal", "uso_cfdi", "rfc"))
        out = []
        if reg and reg not in REGIMENES:
            out.append(f"el régimen {reg} no está en el catálogo (verifícalo)")
        if uso and uso not in USOS_CFDI:
            out.append(f"el uso de CFDI {uso} no está en el catálogo (verifícalo)")
        if reg in REGIMENES and rfc and rfc not in RFC_GENERICOS:
            _, fisica, moral = REGIMENES[reg]
            if len(rfc) == 12 and not moral:
                out.append(f"el régimen {reg} es solo de persona física y el RFC es de persona moral")
            if len(rfc) == 13 and not fisica:
                out.append(f"el régimen {reg} es solo de persona moral y el RFC es de persona física")
        if reg in REGIMENES and uso in USOS_CFDI and uso_compatible(uso, reg, rfc) is False:
            out.append(f"el uso {uso} no corresponde al régimen {reg}")
        return out

    # ------------------------------------------------------------------ crédito
    ESTADOS_CREDITO = {"habilitado": "Habilitado", "no_habilitado": "No habilitado", "a_revision": "A revisión"}
    MAX_DIRECCIONES = 3

    def cambiar_credito(self, id_: int, estado: str, nota: str = "") -> dict:
        """El estado de crédito SOLO se cambia desde la cartera de clientes (aquí); las ventas únicamente lo consultan."""
        estado = (estado or "").strip().lower()
        if estado not in self.ESTADOS_CREDITO:
            raise ErrorCartera(f"Estado de crédito desconocido: {estado} (usa {', '.join(self.ESTADOS_CREDITO)})")
        self.obtener(id_)
        self.db.ejecutar("UPDATE clientes SET credito=?, credito_nota=?, actualizado=? WHERE id=?", (estado, (nota or "").strip(), ahora(), id_))
        return self.obtener(id_)

    # --------------------------------------------------------------- direcciones
    @staticmethod
    def enlace_mapa(d: dict) -> str:
        if d.get("lat") is not None and d.get("lng") is not None:
            return f"https://www.google.com/maps/search/?api=1&query={d['lat']},{d['lng']}"
        from urllib.parse import quote
        return "https://www.google.com/maps/search/?api=1&query=" + quote(str(d.get("direccion", "")))

    def _dir(self, f) -> dict:
        d = dict(f)
        d["mapa"] = self.enlace_mapa(d)
        return d

    @staticmethod
    def _coord(valor, minimo: float, maximo: float, nombre: str) -> Optional[float]:
        if valor is None or str(valor).strip() == "":
            return None
        try:
            v = float(valor)
        except (TypeError, ValueError):
            raise ErrorCartera(f"{nombre} no es un número: {valor}") from None
        if not minimo <= v <= maximo:
            raise ErrorCartera(f"{nombre} debe estar entre {minimo:g} y {maximo:g}")
        return round(v, 6)

    def direcciones(self, cliente_id: int, incluir_inactivas: bool = False) -> list[dict]:
        sql = "SELECT * FROM cliente_direcciones WHERE cliente_id=?" + ("" if incluir_inactivas else " AND activo=1") + " ORDER BY id"
        return [self._dir(f) for f in self.db.consultar(sql, (cliente_id,))]

    def direccion(self, dir_id: int) -> dict:
        f = self.db.uno("SELECT * FROM cliente_direcciones WHERE id=?", (dir_id,))
        if f is None:
            raise ErrorCartera(f"No existe la dirección {dir_id}")
        return self._dir(f)

    def agregar_direccion(self, cliente_id: int, direccion: str, etiqueta: str = "", referencia: str = "",
                          lat=None, lng=None) -> int:
        self.obtener(cliente_id)
        if not str(direccion or "").strip():
            raise ErrorCartera("Escribe la dirección")
        if len(self.direcciones(cliente_id)) >= self.MAX_DIRECCIONES:
            raise ErrorCartera(f"Un cliente puede tener hasta {self.MAX_DIRECCIONES} direcciones; quita o edita una")
        la, lo = self._coord(lat, -90, 90, "La latitud"), self._coord(lng, -180, 180, "La longitud")
        if (la is None) != (lo is None):
            raise ErrorCartera("Pon latitud y longitud juntas (o ninguna)")
        return self.db.ejecutar("INSERT INTO cliente_direcciones(cliente_id, etiqueta, direccion, referencia, lat, lng, creado) "
                                "VALUES(?,?,?,?,?,?,?)", (cliente_id, str(etiqueta or "").strip(), direccion.strip(),
                                                           str(referencia or "").strip(), la, lo, ahora())).lastrowid

    def actualizar_direccion(self, dir_id: int, **datos) -> dict:
        actual = self.direccion(dir_id)
        d = {k: datos.get(k, actual[k]) for k in ("etiqueta", "direccion", "referencia", "lat", "lng")}
        if not str(d["direccion"] or "").strip():
            raise ErrorCartera("Escribe la dirección")
        la, lo = self._coord(d["lat"], -90, 90, "La latitud"), self._coord(d["lng"], -180, 180, "La longitud")
        if (la is None) != (lo is None):
            raise ErrorCartera("Pon latitud y longitud juntas (o ninguna)")
        self.db.ejecutar("UPDATE cliente_direcciones SET etiqueta=?, direccion=?, referencia=?, lat=?, lng=? WHERE id=?",
                         (str(d["etiqueta"] or "").strip(), str(d["direccion"]).strip(), str(d["referencia"] or "").strip(), la, lo, dir_id))
        return self.direccion(dir_id)

    def quitar_direccion(self, dir_id: int) -> None:
        """Se oculta (las ventas a domicilio ya hechas conservan su copia de la dirección)."""
        self.direccion(dir_id)
        self.db.ejecutar("UPDATE cliente_direcciones SET activo=0 WHERE id=?", (dir_id,))

    # ---------------------------------------------------------------- subrogados
    def subrogados(self, cliente_id: int, incluir_inactivos: bool = False) -> list[dict]:
        sql = "SELECT * FROM cliente_subrogados WHERE cliente_id=?" + ("" if incluir_inactivos else " AND activo=1") + " ORDER BY nombre COLLATE NOCASE"
        return [dict(f) for f in self.db.consultar(sql, (cliente_id,))]

    def subrogado(self, sub_id: int) -> dict:
        f = self.db.uno("SELECT * FROM cliente_subrogados WHERE id=?", (sub_id,))
        if f is None:
            raise ErrorCartera(f"No existe el subrogado {sub_id}")
        return dict(f)

    def agregar_subrogado(self, cliente_id: int, nombre: str, telefono: str = "", notas: str = "") -> int:
        self.obtener(cliente_id)
        nombre = str(nombre or "").strip()
        if not nombre:
            raise ErrorCartera("El nombre del subrogado es obligatorio")
        if any(x["nombre"].casefold() == nombre.casefold() for x in self.subrogados(cliente_id)):
            raise ErrorCartera(f"{nombre} ya es subrogado de este cliente")
        return self.db.ejecutar("INSERT INTO cliente_subrogados(cliente_id, nombre, telefono, notas, creado) VALUES(?,?,?,?,?)",
                                (cliente_id, nombre, str(telefono or "").strip(), str(notas or "").strip(), ahora())).lastrowid

    def actualizar_subrogado(self, sub_id: int, **datos) -> dict:
        a = self.subrogado(sub_id)
        nombre = str(datos.get("nombre", a["nombre"]) or "").strip()
        if not nombre:
            raise ErrorCartera("El nombre del subrogado es obligatorio")
        self.db.ejecutar("UPDATE cliente_subrogados SET nombre=?, telefono=?, notas=? WHERE id=?",
                         (nombre, str(datos.get("telefono", a["telefono"]) or "").strip(), str(datos.get("notas", a["notas"]) or "").strip(), sub_id))
        return self.subrogado(sub_id)

    def quitar_subrogado(self, sub_id: int) -> None:
        self.subrogado(sub_id)
        self.db.ejecutar("UPDATE cliente_subrogados SET activo=0 WHERE id=?", (sub_id,))

    def ficha(self, id_: int) -> dict:
        """El cliente con su crédito, sus direcciones (con enlace al mapa) y sus subrogados."""
        return {**self.obtener(id_), "direcciones": self.direcciones(id_), "subrogados": self.subrogados(id_)}


class CarteraProveedores(Cartera):
    tabla, etiqueta = "proveedores", "Proveedores"
    campos = ("nombre", "rfc", "contacto", "telefono", "email", "direccion", "condiciones", "notas")
    sinonimos = {"proveedor": "nombre", "correo": "email", "e_mail": "email", "tel": "telefono",
                 "domicilio": "direccion", "credito": "condiciones", "condiciones_de_pago": "condiciones"}


# ------------------------------------------------------------------ archivos tabulares
def escribir_tabla(ruta: Path, filas: list[dict], columnas: list[str], hoja: str = "Datos") -> None:
    ruta.parent.mkdir(parents=True, exist_ok=True)
    ext = ruta.suffix.lower()
    if ext == ".json":
        ruta.write_text(json.dumps(filas, ensure_ascii=False, indent=2), encoding="utf-8")
    elif ext == ".xlsx":
        from openpyxl import Workbook
        wb = Workbook()
        ws = wb.active
        ws.title = hoja[:31]
        ws.append(columnas)
        for f in filas:
            ws.append([f.get(c, "") for c in columnas])
        for i, c in enumerate(columnas, start=1):
            ancho = max([len(str(c))] + [len(str(f.get(c, ""))) for f in filas]) + 2
            ws.column_dimensions[ws.cell(1, i).column_letter].width = min(ancho, 60)
        wb.save(ruta)
    elif ext in (".csv", ".txt", ""):
        with open(ruta, "w", encoding="utf-8-sig", newline="") as fh:
            w = csv.DictWriter(fh, fieldnames=columnas, extrasaction="ignore")
            w.writeheader()
            w.writerows(filas)
    else:
        raise ErrorCartera(f"Formato no soportado: {ext} (usa .csv, .json o .xlsx)")


def leer_tabla(ruta: Path) -> list[dict]:
    if not ruta.exists():
        raise ErrorCartera(f"No existe el archivo: {ruta}")
    ext = ruta.suffix.lower()
    if ext == ".json":
        datos = json.loads(ruta.read_text(encoding="utf-8-sig"))
        if isinstance(datos, dict):
            datos = next((v for v in datos.values() if isinstance(v, list)), None)
        if not isinstance(datos, list) or not all(isinstance(x, dict) for x in datos):
            raise ErrorCartera("El JSON debe ser una lista de objetos")
        return datos
    if ext == ".xlsx":
        from openpyxl import load_workbook
        ws = load_workbook(ruta, read_only=True, data_only=True).worksheets[0]
        filas = list(ws.iter_rows(values_only=True))
        if not filas:
            return []
        enc = [str(c) if c is not None else "" for c in filas[0]]
        return [dict(zip(enc, ["" if v is None else v for v in f])) for f in filas[1:]]
    if ext in (".csv", ".txt"):
        for codificacion in ("utf-8-sig", "cp1252"):
            try:
                texto = ruta.read_text(encoding=codificacion)
                break
            except UnicodeDecodeError:
                continue
        else:
            raise ErrorCartera("No se pudo leer el archivo (codificación desconocida)")
        muestra = texto[:2048]
        try:
            dialecto = csv.Sniffer().sniff(muestra, delimiters=",;\t")
        except csv.Error:
            dialecto = csv.excel
        return list(csv.DictReader(texto.splitlines(), dialect=dialecto))
    raise ErrorCartera(f"Formato no soportado: {ext} (usa .csv, .json o .xlsx)")
