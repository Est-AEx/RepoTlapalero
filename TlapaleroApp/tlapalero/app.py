"""Punto de entrada común de la consola y la GUI.

``Aplicacion`` junta: rutas, persistencia (config + precios), el catálogo en memoria, las fábricas
de código de barras/imágenes y los servicios (gestión del catálogo, precios, generación de PDFs).

Guardado automático
-------------------
Toda modificación del catálogo pasa por ``with app.modificar("descripción"):``. Al salir del bloque sin
error, la configuración se guarda en disco (escritura atómica + respaldo). Si ocurre un error, la
configuración en memoria vuelve exactamente a como estaba. Los precios se confirman en SQLite en cada
operación. Por eso, cerrar la app en cualquier momento no pierde nada de lo ya hecho.
"""
from __future__ import annotations

import contextvars
import copy
import os
from collections import deque
from contextlib import contextmanager
from pathlib import Path
from typing import Callable, Iterable, Optional

from .core.barcodes import BarcodeFactory
from .core.catalogo import Catalogo
from .core.cotizacion import Cotizacion
from .core.imagenes import BibliotecaImagenes
from .core.pdf.base import Cancelado
from .core.pdf.catalogo import GeneradorCatalogo
from .core.pdf.lista_precios import GeneradorListaPrecios
from .core.pdf.simplificado import GeneradorCatalogoSimplificado
from .paths import PROTOTIPO, Rutas, resolver_rutas
from .storage.config_store import ConfigStore
from .storage.migrar import inicializar_datos
from .storage.negocio_store import NegocioStore
from .storage.price_store import PriceStore

__all__ = ["Aplicacion", "Cancelado", "FORMATOS_PDF"]

# formato -> (clase, nombre base, admite_precios_opcionales)
FORMATOS_PDF = {
    "normal": (GeneradorCatalogo, "catalogo"),
    "simplificado": (GeneradorCatalogoSimplificado, "catalogo_simplificado"),
    "lista": (GeneradorListaPrecios, "catalogoPrecios"),
}


_SIN = object()
# Sesión «de esta petición» (servidor con varios usuarios a la vez). Si no se activa con ``Aplicacion.como``, la sesión es la
# única del programa de escritorio / consola, como siempre.
_SESION_CTX: contextvars.ContextVar = contextvars.ContextVar("tlapalero_sesion", default=_SIN)


class Aplicacion:
    def __init__(self, rutas: Rutas, config_store: ConfigStore, precios: PriceStore, config: dict,
                 negocio: Optional[NegocioStore] = None):
        self.rutas = rutas
        self.negocio = negocio or NegocioStore(rutas.db_negocio)
        self.config_store = config_store
        self.precios = precios
        self.config = config
        self.catalogo = Catalogo(self.config, self.precios)
        self.barcodes = BarcodeFactory(self.catalogo)
        self.imagenes = BibliotecaImagenes(self.catalogo, rutas.raices_imagenes, rutas.imagenes)
        self._historial: deque = deque(maxlen=30)
        self._profundidad = 0
        self._observadores: list[Callable[[str], None]] = []
        # servicios (import tardío para evitar ciclos)
        from .core.gestion import Gestion
        from .core.precios import ServicioPrecios
        self.gestion = Gestion(self)
        self.servicio_precios = ServicioPrecios(self)
        from .core.inventario import ServicioInventario
        from .core.ventas import ServicioVentas
        self.inventario = ServicioInventario(self)
        self.ventas = ServicioVentas(self)
        from .core.reposicion import ServicioReposicion
        self.reposicion = ServicioReposicion(self)
        from .core.carteras import CarteraClientes, CarteraProveedores
        self.clientes = CarteraClientes(self)
        from .core.facturacion import ServicioFacturacion
        from .core.sat import ServicioSAT
        self.sat = ServicioSAT(self)
        self.facturacion = ServicioFacturacion(self)
        from .core.intercambio import Intercambio
        self.intercambio = Intercambio(self)
        self.proveedores = CarteraProveedores(self)
        from .core.recepciones import ServicioRecepciones
        self.recepciones = ServicioRecepciones(self)
        from .core.codigos_externos import CodigosExternos
        from .core.preferencias import Preferencias
        self.codigos_externos = CodigosExternos(self)
        from .core.marca import ServicioMarca
        self.marca = ServicioMarca(self)
        from .core.pagos import ServicioPagos
        self.pagos = ServicioPagos(self)
        self.prefs = Preferencias(self.rutas.datos / "preferencias.json")      # apariencia de ESTA computadora
        from .core.auditoria import Auditoria, instrumentar
        from .core.usuarios import ServicioUsuarios
        self.sesion = None                    # Sesion del usuario actual (None = sin iniciar / modo sin usuarios)
        self._audit_suprimido = 0             # >0 mientras una operación masiva deja un solo registro resumen
        self.auditoria = Auditoria(self)
        self.usuarios = ServicioUsuarios(self)
        instrumentar(self)

    # ------------------------------------------------------------ ciclo de vida
    @classmethod
    def abrir(cls, datos: str | os.PathLike | None = None, prototipo: Path = PROTOTIPO) -> "Aplicacion":
        rutas = resolver_rutas(datos).asegurar()
        cs = ConfigStore(rutas.config, rutas.respaldos)
        ps = PriceStore(rutas.db)
        resumen = inicializar_datos(rutas, cs, ps, prototipo)
        app = cls(rutas, cs, ps, cs.cargar())
        app.resumen_inicio = resumen
        return app

    def cerrar(self) -> None:
        self.config_store.guardar(self.config)
        self.precios.cerrar()
        self.negocio.cerrar()

    @property
    def nombre_programa(self) -> str:
        """Nombre que se muestra en ventanas y consola (editable en Configuración; por defecto «TlapOS»)."""
        return self.negocio.get_meta("nombre_programa", "TlapOS")

    @property
    def puede_configurar_negocio(self) -> bool:
        """¿Esta sesión puede cambiar nombre, datos, descuento y logo del negocio? Solo el root (o nadie si no hay usuarios)."""
        if not self.usuarios.requiere_login:
            return True
        return bool(self.sesion and self.sesion.es_root)

    # ----------------------------------------------------------------- sesión
    @property
    def sesion(self):
        """Sesión del usuario actual: la de la petición en curso (servidor) o la única del programa (escritorio)."""
        v = _SESION_CTX.get()
        return getattr(self, "_sesion_global", None) if v is _SIN else v

    @sesion.setter
    def sesion(self, valor) -> None:
        if _SESION_CTX.get() is not _SIN:        # dentro de ``como``: la sesión es de esta petición, nunca global
            _SESION_CTX.set(valor)
        else:
            self._sesion_global = valor

    @contextmanager
    def como(self, sesion):
        """Ejecuta un bloque con la sesión de UN usuario (una petición del servidor) sin tocar la sesión global."""
        token = _SESION_CTX.set(sesion)
        try:
            yield
        finally:
            _SESION_CTX.reset(token)

    # ---------------------------------------------------------------- permisos
    def exigir(self, accion: str = "", solo_root: bool = False) -> None:
        """Sin usuarios creados no se exige nada. Con usuarios: hace falta sesión (y ser root si ``solo_root``)."""
        from .core.usuarios import ErrorAuth
        if not self.usuarios.requiere_login:
            return
        s = self.sesion
        if s is None:
            raise ErrorAuth("Inicia sesión para continuar")
        if s.debe_cambiar_clave:
            raise ErrorAuth("Debes cambiar tu contraseña antes de continuar")
        if solo_root and not s.es_root:
            raise ErrorAuth(f"Solo el usuario root puede {accion or 'hacer esto'}")

    # ----------------------------------------------------------- modificaciones
    def suscribir(self, callback: Callable[[str], None]) -> None:
        """La GUI se suscribe para refrescar vistas cuando cambia el catálogo."""
        self._observadores.append(callback)

    def _notificar(self, descripcion: str) -> None:
        for cb in list(self._observadores):
            cb(descripcion)

    @contextmanager
    def modificar(self, descripcion: str = ""):
        """Agrupa cambios al catálogo: guarda al terminar, o revierte todo si hubo un error."""
        if self._profundidad == 0:
            self.exigir("modificar el catálogo")
        self._profundidad += 1
        snapshot = copy.deepcopy(self.config) if self._profundidad == 1 else None
        try:
            yield self.config
        except BaseException:
            if snapshot is not None:
                self._restaurar(snapshot)
            raise
        else:
            if self._profundidad == 1 and self.config != snapshot:
                self.config_store.guardar(self.config)
                self._historial.append((descripcion, snapshot))
                self.imagenes.refrescar()
                if hasattr(self, "auditoria") and self._audit_suprimido == 0:
                    self.auditoria.registrar("config.modificar", "config", "", None, None, descripcion)
                self._notificar(descripcion)
        finally:
            self._profundidad -= 1

    def _restaurar(self, snapshot: dict) -> None:
        self.config.clear()
        self.config.update(copy.deepcopy(snapshot))

    def puede_deshacer(self) -> bool:
        return bool(self._historial)

    def deshacer(self) -> Optional[str]:
        """Revierte el último cambio al catálogo hecho en esta sesión. Devuelve su descripción."""
        if not self._historial:
            return None
        descripcion, snapshot = self._historial.pop()
        self._restaurar(snapshot)
        self.config_store.guardar(self.config)
        self.imagenes.refrescar()
        self._notificar(f"deshacer: {descripcion}")
        return descripcion

    def restaurar_respaldo(self, ruta: Path) -> None:
        datos = self.config_store.restaurar(ruta)
        self._restaurar(datos)
        self._historial.clear()
        self.imagenes.refrescar()
        self._notificar("restaurar respaldo")

    # ---------------------------------------------------------------- generación
    def nombre_salida(self, formato: str, etiqueta: str = "", mostrar_precios: bool = True) -> Path:
        if formato == "lista":
            base = "catalogoPrecios" if mostrar_precios else "catalogoSinPrecios"
        else:
            base = FORMATOS_PDF[formato][1]
        nombre = f"{base}_{etiqueta}.pdf" if etiqueta else f"{base}.pdf"
        return self.rutas.salidas / nombre

    def codigos_para(self, materiales: Optional[Iterable[str]] = None) -> list[str]:
        codigos = list(self.catalogo.todos_los_codigos(materiales))
        if not codigos:
            raise ValueError("No hay códigos válidos para la selección")
        return codigos

    def generar_pdf(self, formato: str, *, materiales: Optional[Iterable[str]] = None, etiqueta: str = "",
                    mostrar_precios: bool = True, salida: str | os.PathLike | None = None,
                    al_log=None, al_progreso=None, cancelado=None) -> Path:
        """Genera un catálogo/lista en PDF y devuelve la ruta. Lanza Cancelado si se cancela."""
        if formato not in FORMATOS_PDF:
            raise ValueError(f"Formato desconocido: {formato}")
        clase = FORMATOS_PDF[formato][0]
        codigos = self.codigos_para(materiales)
        destino = Path(salida) if salida else self.nombre_salida(formato, etiqueta, mostrar_precios)
        kw = dict(al_log=al_log, al_progreso=al_progreso, cancelado=cancelado)
        if formato != "simplificado":
            kw["mostrar_precios"] = mostrar_precios
        self.imagenes.refrescar()
        generador = clase(self.catalogo, self.barcodes, self.imagenes, str(destino), **kw)
        if not generador.generar(codigos):
            raise RuntimeError("No se pudo generar el PDF")
        return destino

    # --------------------------------------------------------------- cotización
    def nueva_cotizacion(self, material: Optional[str] = None) -> Cotizacion:
        return Cotizacion(self.catalogo, material=material)

    def logo(self) -> Optional[str]:
        """Ruta del logo del negocio (subido por el root) o ``None``."""
        return self.marca.ruta_logo()
