"""Escritorio CONECTADO al servidor: el mismo programa, pero los datos y las operaciones viven en el servidor.

Cómo funciona (y qué NO hace):
* ``conectar()`` arma una ``Aplicacion`` normal sobre una carpeta-copia local (``<datos>/conectado/<servidor>/``) y cambia sus servicios
  de escritura por ``ProxyServicio``, que mandan cada operación a ``POST /rpc``. Permisos, auditoría y reglas son los del servidor.
* El catálogo y los precios se LEEN de una copia local que se vuelve a bajar cuando el servidor dice que cambió (``sincronizar``).
  Esa copia nunca se escribe hacia atrás.
* Lo que necesita archivos (importar/exportar, PDF, respaldos) o vender todavía no está en este modo: avisa con un mensaje claro
  en vez de tocar la copia por error.
Solo usa la biblioteca estándar (urllib): el programa de escritorio empaquetado no lleva FastAPI ni httpx.
"""
from __future__ import annotations

import base64
import json
import os
import re
import socket
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any, Optional
from urllib.parse import quote, urlparse

from .imagenes import BibliotecaImagenes
from .inventario import ErrorNotaRequerida
from .rpc_permitido import ARCHIVOS, ATRIBUTOS, MAX_ARCHIVO, PERMITIDO
from .usuarios import ErrorAuth, Sesion


class ErrorServidor(ErrorAuth):
    """No se pudo hablar con el servidor, o no permite esto desde aquí. (Hereda de ErrorAuth para que el inicio de sesión lo
    muestre en línea sin cerrar el diálogo.)"""


class SesionVencida(ErrorServidor):
    pass


class Dato(dict):
    """Resultado del servidor: un dict que también se lee como atributo (``fila.codigo``), como las dataclasses del modo local."""

    def __getattr__(self, nombre: str) -> Any:
        try:
            return self[nombre]
        except KeyError:
            raise AttributeError(nombre) from None


def _dato(x: Any) -> Any:
    if isinstance(x, dict):
        return Dato({k: _dato(v) for k, v in x.items()})
    if isinstance(x, list):
        return [_dato(v) for v in x]
    return x


# Nombres de operaciones que solo LEEN: no hace falta revisar si cambió la copia local después de llamarlas.
_LECTURAS = re.compile(r"^(listar|get_|resumen|existencia|descripcion|buscar|contar|mapa_|minimo_de|nota_de|pedidos|ordenes|orden$|log$|"
                       r"filas|codigos_alcance|sin_precio|cortes|sugerencias|ajustes|clave_para|cobertura|proponer_|es_material_libre|"
                       r"materiales_libres|subtipos_libres|siguiente_|recordatorios|texto_|usuarios_registrados|verificar|resolver|"
                       r"datos_negocio|obtener)")


def _a_json(o):
    """Fechas y rutas que el escritorio manda como argumento: el servidor las entiende como texto (AAAA-MM-DD…)."""
    import datetime as _dt
    if isinstance(o, (_dt.datetime, _dt.date)):
        return o.isoformat(sep=" ") if isinstance(o, _dt.datetime) else o.isoformat()
    if isinstance(o, (set, frozenset, tuple)):
        return list(o)
    if isinstance(o, Path):
        return str(o)
    raise TypeError(f"No se puede enviar {type(o).__name__} al servidor")


class ClienteServidor:
    def __init__(self, url: str, tiempo: float = 25.0):
        self.base = normalizar_url(url)
        self.tiempo = tiempo
        self.token: Optional[str] = None

    # ------------------------------------------------------------------ transporte
    def pedir(self, metodo: str, ruta: str, cuerpo: Any = None, *, binario: bool = False):
        datos = None if cuerpo is None else json.dumps(cuerpo, default=_a_json).encode("utf-8")
        req = urllib.request.Request(self.base + ruta, data=datos, method=metodo)
        req.add_header("Content-Type", "application/json")
        if self.token:
            req.add_header("Authorization", "Bearer " + self.token)
        try:
            with urllib.request.urlopen(req, timeout=self.tiempo) as r:
                crudo = r.read()
        except urllib.error.HTTPError as e:
            self._error_http(e.code, e.read())
        except (urllib.error.URLError, socket.timeout, ConnectionError, OSError) as e:
            raise ErrorServidor(f"No se pudo conectar con el servidor ({self.base}). Revisa que esté encendido y que estés en la red "
                                f"del negocio. ({getattr(e, 'reason', e)})") from None
        if binario:
            return crudo
        return json.loads(crudo.decode("utf-8")) if crudo else None

    def _error_http(self, codigo: int, crudo: bytes):
        try:
            detalle = json.loads(crudo.decode("utf-8")).get("detail")
        except Exception:  # noqa: BLE001
            detalle = None
        texto = detalle if isinstance(detalle, str) else (detalle or {}).get("detalle") if isinstance(detalle, dict) else None
        texto = texto or f"El servidor respondió con el error {codigo}"
        if codigo == 401:
            if self.token:
                self.token = None
                raise SesionVencida("Tu sesión venció: inicia sesión de nuevo")
            raise ErrorAuth(texto)
        if codigo == 403:
            raise ErrorAuth(texto)
        if codigo == 404:
            raise KeyError(texto)
        if codigo == 409 and isinstance(detalle, dict) and detalle.get("codigo") == "nota_requerida":
            prods = detalle.get("productos", [])
            raise ErrorNotaRequerida([p["codigo"] for p in prods], {p["codigo"]: p.get("descripcion", "") for p in prods})
        if codigo == 429:
            raise ErrorServidor(texto)
        if codigo >= 500:
            raise ErrorServidor("El servidor tuvo un problema interno; avisa a quien lo administra.")
        raise ValueError(texto)

    # ------------------------------------------------------------------ sesión
    def entrar(self, usuario: str, clave: str) -> dict:
        self.token = None
        r = self.pedir("POST", "/sesion", {"usuario": usuario, "clave": clave})
        self.token = r["token"]
        return r

    def salir(self) -> None:
        if self.token:
            try:
                self.pedir("DELETE", "/sesion")
            except ErrorAuth:
                pass
            self.token = None

    # ------------------------------------------------------------------ operaciones
    def rpc(self, servicio: str, metodo: str, args=(), kwargs=None, solicitud_id: str = "") -> Any:
        r = self.pedir("POST", "/rpc", {"servicio": servicio, "metodo": metodo, "args": list(args), "kwargs": kwargs or {},
                                        "solicitud_id": solicitud_id})
        return _dato(r["resultado"] if "resultado" in r else r)

    def atributo(self, servicio: str, nombre: str) -> Any:
        return _dato(self.pedir("GET", f"/rpc/atributo/{quote(servicio)}/{quote(nombre)}")["resultado"])

    def version(self) -> str:
        return self.pedir("GET", "/sync/base/version")["version"]

    def bajar_base(self) -> dict:
        return self.pedir("GET", "/sync/base")


def normalizar_url(url: str) -> str:
    u = (url or "").strip().rstrip("/")
    if not u:
        raise ErrorServidor("Escribe la dirección del servidor (por ejemplo 192.168.1.4 o http://192.168.1.4:8765)")
    if "://" not in u:
        u = "http://" + u
    p = urlparse(u)
    if not p.hostname:
        raise ErrorServidor("La dirección del servidor no es válida")
    if p.port is None and p.scheme == "http":
        u = f"{p.scheme}://{p.hostname}:8765" + (p.path if p.path != "/" else "")
    return u.rstrip("/")


# ---------------------------------------------------------------------------------------------- proxies
class ProxyServicio:
    """Hace pasar por el servidor las operaciones PERMITIDAS de un servicio; el resto avisa en vez de tocar la copia local."""

    def __init__(self, conexion: "Conexion", nombre: str, local=None):
        self._c, self._nombre, self._local = conexion, nombre, local      # ``local``: el servicio de la copia (solo para constantes)

    def __getattr__(self, metodo: str):
        if metodo.startswith("_"):
            raise AttributeError(metodo)
        if metodo in ATRIBUTOS.get(self._nombre, ()):
            return self._c.cliente.atributo(self._nombre, metodo)
        if (self._nombre, metodo) in ARCHIVOS:
            return self._con_archivo(metodo, ARCHIVOS[(self._nombre, metodo)])
        if metodo not in PERMITIDO.get(self._nombre, ()):
            const = getattr(self._local, metodo, None) if self._local is not None else None
            if const is not None and not callable(const):                 # etiquetas y constantes de clase (p. ej. ``cartera.etiqueta``)
                return const
            def no_disponible(*a, **k):
                raise ErrorServidor(f"«{self._nombre}.{metodo}» todavía no está disponible cuando trabajas conectado al servidor "
                                    "(los respaldos y el deshacer se hacen en el servidor).")
            return no_disponible
        escritura = not _LECTURAS.match(metodo)

        def llamar(*args, **kwargs):
            r = self._c.cliente.rpc(self._nombre, metodo, args, kwargs)
            if escritura:
                self._c.sincronizar(f"{self._nombre}.{metodo}")
            return r
        llamar.__name__ = metodo
        return llamar


    def _con_archivo(self, metodo: str, tipo: str):
        """Operaciones que leen o escriben un archivo: el archivo viaja por /rpc/archivo (la ruta es de ESTA computadora)."""
        nombre, c = self._nombre, self._c

        def llamar(ruta, *args, **kwargs):
            ruta = Path(ruta)
            cuerpo = {"servicio": nombre, "metodo": metodo, "args": list(args), "kwargs": kwargs, "nombre": ruta.name}
            if tipo == "entrada":
                datos = ruta.read_bytes()
                if len(datos) > MAX_ARCHIVO:
                    raise ValueError("El archivo es demasiado grande para mandarlo al servidor")
                cuerpo["archivo_base64"] = base64.b64encode(datos).decode()
            r = c.cliente.pedir("POST", "/rpc/archivo", cuerpo)
            if tipo == "salida":
                ruta.parent.mkdir(parents=True, exist_ok=True)
                for f in r["archivos"]:
                    (ruta.parent / Path(f["nombre"]).name).write_bytes(base64.b64decode(f["base64"]))
            res = _dato(r["resultado"])
            if isinstance(res, dict) and isinstance(res.get("archivos"), list):       # rutas del servidor -> rutas de aquí
                res["archivos"] = [str(ruta.parent / Path(x).name) for x in res["archivos"]]
            c.sincronizar(f"{nombre}.{metodo}")
            return res
        llamar.__name__ = metodo
        return llamar


class UsuariosRemotos(ProxyServicio):
    """Inicio y cierre de sesión por /sesion; el resto de usuarios por /rpc."""
    requiere_login = True                 # el servidor siempre tiene usuarios

    def login(self, usuario: str, clave: str) -> Sesion:
        c = self._c
        r = c.cliente.entrar(usuario.strip(), clave)
        s = Sesion(usuario_id=0, usuario=r["usuario"], rol=r["rol"], inicio="", debe_cambiar_clave=bool(r.get("debe_cambiar_clave")),
                   clave_provisional=bool(r.get("clave_provisional")))
        c.app.sesion = s
        if not s.debe_cambiar_clave:
            c.sincronizar("inicio de sesión", forzar=True)
        return s

    def logout(self) -> None:
        self._c.cliente.salir()
        self._c.app.sesion = None

    def cambiar_clave(self, actual: str, nueva: str) -> None:
        c = self._c
        try:
            r = c.cliente.pedir("POST", "/sesion/clave", {"actual": actual, "nueva": nueva})
        except KeyError as e:
            raise ErrorServidor(str(e)) from None
        except ValueError as e:                       # el servidor contesta 400 con el motivo
            raise ErrorAuth(str(e)) from None
        s = c.app.sesion
        if s is not None:
            s.debe_cambiar_clave = bool(r.get("debe_cambiar_clave", False))
            s.clave_provisional = bool(r.get("clave_provisional", False))
        c.sincronizar("contraseña cambiada", forzar=True)


class MarcaRemota:
    """Logo del negocio: se baja del servidor a la copia local; subir/quitar (solo root) va al servidor."""

    def __init__(self, conexion: "Conexion"):
        self._c = conexion
        self._version = ""

    @property
    def _ruta(self) -> Path:
        return Path(self._c.app.rutas.datos) / "negocio" / "logo.png"

    def ruta_logo(self) -> Optional[str]:
        return str(self._ruta) if self._ruta.is_file() else None

    def logo_bytes(self) -> Optional[bytes]:
        return self._ruta.read_bytes() if self._ruta.is_file() else None

    def version(self) -> str:
        return self._version

    def actualizar(self, version: str) -> None:
        if version == self._version:
            return
        self._version = version
        if not version:
            self._ruta.unlink(missing_ok=True)
            return
        try:
            datos = self._c.cliente.pedir("GET", "/negocio/logo", binario=True)
        except (KeyError, ErrorServidor):
            return
        self._ruta.parent.mkdir(parents=True, exist_ok=True)
        self._ruta.write_bytes(datos)

    def guardar_logo(self, datos: bytes) -> str:
        import base64
        r = self._c.cliente.pedir("PUT", "/negocio/logo", {"imagen_base64": base64.b64encode(datos).decode()})
        self._c.sincronizar("logo", forzar=True)
        return r.get("logo_version", "")

    def quitar_logo(self) -> bool:
        tenia = bool(self._version)
        self._c.cliente.pedir("DELETE", "/negocio/logo")
        self._c.sincronizar("logo", forzar=True)
        return tenia


class VentasConectadas:
    """Historial, ventas, tickets y notas por el servidor; armar cotizaciones y calcular es local (usa la copia del catálogo)."""

    _LOCALES = {"nueva", "calcular"}

    def __init__(self, conexion: "Conexion", local):
        self._c, self._local = conexion, local
        self._remoto = ProxyServicio(conexion, "ventas")
        local.datos_negocio = lambda: dict(conexion.negocio)          # el descuento/IVA del cálculo local son los del servidor

    def datos_negocio(self) -> dict:
        return dict(self._c.negocio)

    def confirmar(self, cot, cliente: str = "", pago: str = "efectivo", nota: str = "", permitir_sin_existencia: bool = False,
                  factura: bool = False, cliente_id: Optional[int] = None, entrega: str = "mostrador", direccion_id: Optional[int] = None,
                  estado_pago: str = "pagado", anticipo: float = 0.0, metodo_anticipo: str = "", fecha_promesa=None,
                  subrogado_id: Optional[int] = None, confirmar_credito: bool = False):
        from .ventas import ErrorCreditoRevision, ErrorVenta
        if not cot.items:
            raise ErrorVenta("La venta está vacía")
        if not hasattr(cot, "_solicitud_id"):                       # un reintento de la MISMA venta no la repite
            import uuid
            cot._solicitud_id = uuid.uuid4().hex
        cuerpo = {"items": [{"codigo": i["codigo"], "cantidad": i["cantidad"]} for i in cot.items], "pago": pago, "cliente": cliente,
                  "cliente_id": cliente_id, "nota": nota, "factura": factura, "permitir_sin_existencia": permitir_sin_existencia,
                  "solicitud_id": cot._solicitud_id, "entrega": entrega, "direccion_id": direccion_id, "estado_pago": estado_pago,
                  "anticipo": anticipo, "metodo_anticipo": metodo_anticipo, "fecha_promesa": fecha_promesa,
                  "subrogado_id": subrogado_id, "confirmar_credito": confirmar_credito}
        try:
            r = self._c.cliente.pedir("POST", "/ventas", cuerpo)
        except ErrorAuth:
            raise
        except ValueError as e:                                      # el servidor explica el motivo (sin existencia, sin precio…)
            if str(e).startswith("CRÉDITO A REVISIÓN"):
                raise ErrorCreditoRevision(str(e)) from None
            raise ErrorVenta(str(e)) from None
        venta = _dato(r["venta"])
        venta["alertas"] = _dato(r.get("alertas", []))
        self._c.sincronizar("venta")
        return venta

    def ticket(self, folio: int, ancho: Optional[int] = None, formato: str = "pdf", ruta=None) -> str:
        ext = "txt" if formato == "txt" else "pdf"
        ancho = int(ancho or self.datos_negocio().get("ticket_ancho", 80))
        destino = Path(ruta) if ruta else Path(self._c.app.rutas.salidas) / f"ticket_{int(folio):06d}_{ancho}mm.{ext}"
        return self._bajar(f"/ventas/{int(folio)}/ticket?ancho={ancho}&formato={ext}", destino)

    def nota_pdf(self, folio: int, ruta=None) -> str:
        destino = Path(ruta) if ruta else Path(self._c.app.rutas.salidas) / f"nota_{int(folio):06d}.pdf"
        return self._bajar(f"/ventas/{int(folio)}/nota.pdf", destino)

    def _bajar(self, ruta_api: str, destino: Path) -> str:
        datos = self._c.cliente.pedir("GET", ruta_api, binario=True)
        destino.parent.mkdir(parents=True, exist_ok=True)
        destino.write_bytes(datos)
        return str(destino)

    def __getattr__(self, nombre: str):
        if nombre.startswith("_"):
            raise AttributeError(nombre)
        if nombre in self._LOCALES:
            return getattr(self._local, nombre)
        if nombre in PERMITIDO["ventas"]:
            return getattr(self._remoto, nombre)
        raise AttributeError(nombre)


class Conexion:
    """Une un ``ClienteServidor`` con la ``Aplicacion`` de la copia local y mantiene la copia al día."""

    def __init__(self, cliente: ClienteServidor, app):
        self.cliente, self.app = cliente, app
        self.negocio: dict = {}
        self._version = ""

    def sincronizar(self, motivo: str = "", forzar: bool = False) -> bool:
        """Baja la copia si el servidor dice que cambió. Devuelve True si la actualizó."""
        if self.cliente.token is None:
            return False
        v = None if forzar else self.cliente.version()
        if v is not None and v == self._version:
            return False
        b = self.cliente.bajar_base()
        app = self.app
        app.config.clear()
        app.config.update(b["config"])
        app.precios.copiar_exacto(b["precios"])
        self.negocio = b.get("negocio", {})
        app.marca.actualizar(self.negocio.get("logo_version", ""))
        self._version = b["version"]
        app.imagenes.refrescar()
        app._notificar(motivo or "sincronizado")
        return True


class ImagenesRemotas(BibliotecaImagenes):
    """Las fotos viven en el servidor; aquí solo se guarda una copia en caché de las que se han usado (se baja cada foto la primera vez)."""

    def __init__(self, conexion: "Conexion", catalogo, cache: Path):
        cache = Path(cache)
        cache.mkdir(parents=True, exist_ok=True)
        super().__init__(catalogo, [cache], cache)
        self._c, self._idx = conexion, None

    def refrescar(self) -> None:
        super().refrescar()
        self._idx = None

    def _indice(self) -> dict:
        if self._idx is None:
            try:
                self._idx = self._c.cliente.pedir("GET", "/imagenes/indice")
            except (ErrorAuth, KeyError, OSError):
                return {"version": "", "fotos": []}                   # sin sesión o sin red: no se guarda el fallo
        return self._idx

    def _bajar(self, ruta_api: str, nombre_local: str) -> Optional[str]:
        destino = self.carpeta_propia / nombre_local
        if destino.is_file():
            return str(destino)
        try:
            datos = self._c.cliente.pedir("GET", ruta_api, binario=True)
        except (ErrorAuth, KeyError, ValueError):
            return None
        for viejo in self.carpeta_propia.glob(destino.name.rsplit("~", 1)[0] + "~*"):
            viejo.unlink(missing_ok=True)                                # la versión anterior de esta misma foto
        tmp = destino.with_suffix(destino.suffix + ".tmp")
        tmp.write_bytes(datos)
        tmp.replace(destino)
        return str(destino)

    def obtener(self, material_codigo: str, subtipo_codigo: str):
        fotos = [f for f in self._indice()["fotos"] if f["tipo"] == "subtipo" and f["subtipo"] == subtipo_codigo]
        nombres = {self.cat.DIC_CATEGORIA_MOSTRAR.get(material_codigo, "").upper(),
                   self.cat.obtener_nombre_material_especial(material_codigo, subtipo_codigo).upper()}
        foto = next((f for n in nombres for f in fotos if f["material"].upper() == n), None)
        if foto is None:
            return None
        ext = os.path.splitext(foto["nombre"])[1].lower()
        ruta = self._bajar(f"/imagenes/subtipo/{material_codigo}/{subtipo_codigo}", f"{material_codigo}{subtipo_codigo}~{foto['mtime']}-{foto['bytes']}{ext}")
        return {"ruta": ruta, "nombre": foto["nombre"], "subtipo": subtipo_codigo} if ruta else None

    def buscar_agregada(self, material: str, nombre_imagen: str) -> Optional[str]:
        for f in self._indice()["fotos"]:
            if f["tipo"] == "agregada" and f["material"] == material and f["nombre"].startswith(nombre_imagen):
                stem, ext = os.path.splitext(f["nombre"])
                return self._bajar(f"/imagenes/agregada/{quote(material)}/{quote(stem)}", f"ag~{material}~{stem}~{f['mtime']}-{f['bytes']}{ext}".replace("/", "_"))
        return None

    def guardar_imagen(self, material_codigo: str, subtipo_codigo: str, origen) -> Path:
        datos = Path(origen).read_bytes()
        r = self._c.cliente.pedir("PUT", f"/imagenes/subtipo/{material_codigo}/{subtipo_codigo}",
                                  {"imagen_base64": base64.b64encode(datos).decode()})
        self.refrescar()
        info = self.obtener(material_codigo, subtipo_codigo)
        if not info:
            raise ValueError("La foto se subió pero no se pudo leer de vuelta")
        return Path(info["ruta"])

    def guardar_agregada(self, material: str, nombre_imagen: str, origen) -> str:
        datos = Path(origen).read_bytes()
        r = self._c.cliente.pedir("PUT", f"/imagenes/agregada/{quote(material)}/{quote(nombre_imagen)}",
                                  {"imagen_base64": base64.b64encode(datos).decode()})
        self.refrescar()
        return r["nombre"]


SERVICIOS_REMOTOS = ("gestion", "servicio_precios", "inventario", "recepciones", "codigos_externos", "sat", "facturacion",
                     "reposicion", "clientes", "proveedores", "auditoria", "intercambio", "pagos")


def carpeta_copia(datos: Path, url: str) -> Path:
    p = urlparse(normalizar_url(url))
    return Path(datos) / "conectado" / re.sub(r"[^A-Za-z0-9._-]", "_", f"{p.hostname}_{p.port}")


def conectar(url: str, datos: str | Path | None = None):
    """``Aplicacion`` de escritorio que trabaja contra el servidor ``url``. Falta iniciar sesión: ``app.usuarios.login(...)``."""
    from ..app import Aplicacion
    from ..paths import resolver_rutas
    from ..storage.config_store import ConfigStore
    from ..storage.price_store import PriceStore
    from .preferencias import Preferencias

    principal = resolver_rutas(datos).asegurar()
    rutas = resolver_rutas(carpeta_copia(principal.datos, url)).asegurar()
    cs = ConfigStore(rutas.config, rutas.respaldos)
    ps = PriceStore(rutas.db)
    app = Aplicacion(rutas, cs, ps, {})
    con = Conexion(ClienteServidor(url), app)
    app.conexion = con
    app.prefs = Preferencias(principal.datos / "preferencias.json")                  # la apariencia es de ESTA computadora
    for nombre in SERVICIOS_REMOTOS:
        setattr(app, nombre, ProxyServicio(con, nombre, getattr(app, nombre)))
    app.usuarios = UsuariosRemotos(con, "usuarios")
    app.marca = MarcaRemota(con)
    app.imagenes = ImagenesRemotas(con, app.catalogo, rutas.datos / "imagenes_servidor")
    app.ventas = VentasConectadas(con, app.ventas)
    app.puede_deshacer = lambda: False                                                # el deshacer del catálogo es del servidor
    app.deshacer = lambda: None
    return app
