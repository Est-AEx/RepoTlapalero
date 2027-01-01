"""API del servidor: sesiones por token, lista de cambios y canal de eventos en tiempo real.

Seguridad
---------
* El tráfico debe ir cifrado por la red privada (VPN) o por HTTPS; este módulo no inventa su propio cifrado.
* Las sesiones se guardan (solo el hash del token) en la base: reiniciar el servidor NO cierra la sesión de nadie.
* Una sesión se revoca sola si el usuario se desactiva. Sin límite de intentos de acceso (los fallos quedan en la auditoría).
* Cada petición usa SU sesión (``app.como``); nunca la sesión global del programa de escritorio.
"""
from __future__ import annotations

import asyncio
import ipaddress
import re
import json
import hashlib
import secrets
import shutil
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi.responses import JSONResponse
from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from ..core.inventario import ErrorNotaRequerida
from .errores import http_nota_requerida
from ..core.usuarios import ErrorAuth, Sesion
from ..storage.negocio_store import ahora

VERSION = "0.1-servidor"
TTL_SESION = 12 * 3600                     # una jornada; se renueva con cada uso
INTENTOS_POR_DIRECCION = None              # None = sin límite (decisión del dueño); los fallos siguen en la auditoría
VENTANA_INTENTOS = 300                     # segundos
LATIDO = 15.0                              # segundos entre latidos del canal en tiempo real


class Sesiones:
    """Tokens de sesión. Viven en memoria y TAMBIÉN en la base (solo el hash del token), así que un reinicio o un apagón del
    servidor no obliga a todos a volver a iniciar sesión; los vencidos o de usuarios desactivados se descartan al usarse."""

    def __init__(self, app, ttl: int = TTL_SESION):
        self.app, self.ttl = app, ttl
        self._d: dict[str, tuple[Sesion, float]] = {}      # token → (sesión, expira en hora del reloj)
        self._lock = threading.Lock()
        self.recuperadas = 0
        self._purgar_vencidas()

    @staticmethod
    def _hash(token: str) -> str:
        return hashlib.sha256(token.encode()).hexdigest()

    def _purgar_vencidas(self) -> None:
        try:
            self.app.negocio.ejecutar("DELETE FROM sesiones_servidor WHERE expira<?", (time.time(),))
            self.recuperadas = self.app.negocio.uno("SELECT COUNT(*) AS n FROM sesiones_servidor")["n"]
        except Exception:                                  # la persistencia es un extra: si falla, se sigue en memoria
            pass

    def _guardar(self, token: str, sesion: Sesion, expira: float) -> None:
        try:
            self.app.negocio.ejecutar("INSERT OR REPLACE INTO sesiones_servidor(token_hash, usuario_id, inicio, expira) VALUES(?,?,?,?)",
                                      (self._hash(token), sesion.usuario_id, sesion.inicio, expira))
        except Exception:
            pass

    def crear(self, sesion: Sesion) -> str:
        token = secrets.token_urlsafe(32)
        expira = time.time() + self.ttl
        with self._lock:
            self._d[token] = (sesion, expira)
        self._guardar(token, sesion, expira)
        return token

    def _recuperar(self, token: str) -> Optional[tuple[Sesion, float]]:
        """Sesión que sobrevivió a un reinicio: se reconstruye desde la base con los datos ACTUALES del usuario."""
        try:
            f = self.app.negocio.uno("SELECT s.usuario_id, s.inicio, s.expira, u.usuario, u.rol, u.activo, u.debe_cambiar_clave, "
                                     "u.clave_provisional FROM sesiones_servidor s JOIN usuarios u ON u.id=s.usuario_id "
                                     "WHERE s.token_hash=?", (self._hash(token),))
        except Exception:
            return None
        if f is None or f["expira"] < time.time() or not f["activo"]:
            return None
        return Sesion(f["usuario_id"], f["usuario"], f["rol"], f["inicio"], bool(f["debe_cambiar_clave"]), bool(f["clave_provisional"])), f["expira"]

    def obtener(self, token: Optional[str]) -> Optional[Sesion]:
        if not token:
            return None
        with self._lock:
            item = self._d.get(token)
        if item is None:
            item = self._recuperar(token)
            if item is None:
                self.cerrar(token)
                return None
        sesion, expira = item
        if expira < time.time():
            self.cerrar(token)
            return None
        fila = self.app.negocio.uno("SELECT activo FROM usuarios WHERE id=?", (sesion.usuario_id,))
        if fila is None or not fila["activo"]:                     # desactivado: se revoca al instante
            self.cerrar(token)
            return None
        nueva = time.time() + self.ttl
        with self._lock:
            self._d[token] = (sesion, nueva)                       # renueva (ventana deslizante)
        if nueva - expira > 60:                                    # a la base solo cada minuto, para no escribir en cada petición
            self._guardar(token, sesion, nueva)
        return sesion

    def cerrar(self, token: str) -> None:
        with self._lock:
            self._d.pop(token, None)
        try:
            self.app.negocio.ejecutar("DELETE FROM sesiones_servidor WHERE token_hash=?", (self._hash(token),))
        except Exception:
            pass

    def activas(self) -> int:
        try:
            return self.app.negocio.uno("SELECT COUNT(*) AS n FROM sesiones_servidor WHERE expira>=?", (time.time(),))["n"]
        except Exception:
            with self._lock:
                return sum(1 for _, e in self._d.values() if e >= time.time())


class LimiteAcceso:
    """Frena la adivinanza de contraseñas desde una misma dirección."""

    def __init__(self, maximo: int = INTENTOS_POR_DIRECCION, ventana: int = VENTANA_INTENTOS):
        self.maximo, self.ventana = maximo, ventana
        self._f: dict[str, deque] = defaultdict(deque)
        self._lock = threading.Lock()

    def _purgar(self, q: deque) -> None:
        corte = time.monotonic() - self.ventana
        while q and q[0] < corte:
            q.popleft()

    def bloqueado(self, ip: str) -> bool:
        with self._lock:
            if self.maximo is None:
                return False
            q = self._f[ip]
            self._purgar(q)
            return len(q) >= self.maximo

    def fallo(self, ip: str) -> None:
        if self.maximo is None:
            return
        with self._lock:
            self._f[ip].append(time.monotonic())

    def exito(self, ip: str) -> None:
        with self._lock:
            self._f.pop(ip, None)


class LoginIn(BaseModel):
    usuario: str
    clave: str


class EscaneoIn(BaseModel):
    codigo: str
    solicitud_id: str            # llave de idempotencia: la app móvil genera una nueva por cada lectura y la repite SOLO al reintentar
    cantidad: int = 1
    nota: str = ""               # nota de producto (se pide si el producto es nuevo o estaba agotado)


class LineaIn(BaseModel):
    codigo: str
    cantidad: int = 1


class LlegadaIn(BaseModel):
    solicitud_id: str
    orden_id: int | None = None          # None = ingreso sin pedido
    lineas: list[LineaIn]
    notas: dict[str, str] = {}   # {código: nota de producto} de los productos nuevos o agotados que entran
    nota: str = ""


class OrdenIn(BaseModel):
    lineas: list[LineaIn] | None = None  # None = convertir la lista de pedidos pendientes
    proveedor_id: int | None = None
    nota: str = ""


class CambioClaveIn(BaseModel):
    actual: str
    nueva: str


MODOS = ("local", "red-privada")
RED_PRIVADA_POR_OMISION = "100.64.0.0/10"          # rango que usa Tailscale; con WireGuard pon el tuyo (p. ej. 10.8.0.0/24)

# Lo ÚNICO que se puede ESCRIBIR desde la red privada (los GET de consulta siempre se permiten): cotizar y mover inventario.
_REMOTO_PERMITIDO = re.compile(
    r"^/(sesion(/clave)?|cotizaciones/(calcular|pdf)|inventario(/.*)?|recepciones|pedidos(/.*)?|codigos-externos(/.*)?|imagenes/(indice|producto/[^/]+))$")
MENSAJE_SIN_VENTAS = ("Desde la red privada no se pueden hacer ventas ni cambios de precios, facturas o usuarios: "
                      "solo cotizar y mover el inventario. Hazlo desde el local.")


def redes_privadas(texto) -> list:
    """«100.64.0.0/10, 10.8.0.0/24» → lista de redes. Acepta también una lista ya hecha."""
    partes = texto if isinstance(texto, (list, tuple)) else str(texto or RED_PRIVADA_POR_OMISION).replace(";", ",").split(",")
    return [ipaddress.ip_network(p.strip(), strict=False) for p in partes if str(p).strip()]


def origen_de(ip: str, redes: list) -> str:
    """'remoto' (viene por la red privada/VPN), 'local' (esta computadora o la red del negocio) o 'fuera' (internet: se rechaza)."""
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return "fuera"
    if a.version == 6 and a.ipv4_mapped:
        a = a.ipv4_mapped
    if any(a in r for r in redes):
        return "remoto"
    if a.is_loopback or a.is_private or a.is_link_local:
        return "local"
    return "fuera"


def remoto_puede(metodo: str, ruta: str) -> bool:
    if metodo in ("GET", "HEAD", "OPTIONS"):
        return True
    return bool(_REMOTO_PERMITIDO.match(ruta.rstrip("/") or "/"))


def es_loopback(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.lower() == "localhost"


def comprobar_arranque(app, host: str, permitir_todas: bool = False, modo: str = "local") -> list[str]:
    """Motivos por los que NO se debe abrir el servidor a la red (lista vacía = todo bien)."""
    if es_loopback(host):
        return []
    problemas = []
    if modo not in MODOS:
        problemas.append(f"Modo desconocido «{modo}»: usa 'local' o 'red-privada'.")
    # En modo red-privada el servidor atiende la red del local Y la VPN a la vez, así que necesita escuchar en todas las interfaces;
    # es seguro porque cada petición se clasifica por su origen y las de internet se rechazan (más el cortafuegos).
    if host in ("0.0.0.0", "::") and not permitir_todas and modo != "red-privada":
        problemas.append("Escuchar en TODAS las interfaces expone el servidor a cualquier red. Usa la dirección de la red privada "
                         "(p. ej. la de Tailscale/WireGuard) o confirma con --permitir-todas-las-interfaces.")
    if not app.usuarios.requiere_login:
        problemas.append("Todavía no hay usuarios: sin login cualquiera podría hacer todo. Crea el root primero "
                         "(menú 22 de la consola o `run_cli.py sembrar-root-provisional` y cámbiale la contraseña).")
    elif app.usuarios.hay_clave_provisional():
        problemas.append("Hay un usuario con contraseña PROVISIONAL (p. ej. root/12345): cámbiala antes de abrir el servidor a la red.")
    return problemas


def _info_sesion(s: Sesion) -> dict:
    return {"usuario": s.usuario, "rol": s.rol, "debe_cambiar_clave": s.debe_cambiar_clave,
            "clave_provisional": s.clave_provisional}


def crear_app(app, *, ttl_sesion: int = TTL_SESION, intervalo_eventos: float = 0.2, carpeta_respaldos: Optional[Path] = None,
              cerrar_al_apagar: bool = False, modo: str = "local", red_privada=None) -> FastAPI:
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def ciclo(_api):
        yield
        if cerrar_al_apagar:
            app.cerrar()
            try:
                from . import estado as _estado
                _estado.registrar_cierre(app.rutas.datos)         # apagado ordenado: el próximo arranque sabrá que no hubo apagón
            except Exception:
                pass

    api = FastAPI(title="Tlapalería — servidor", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None, lifespan=ciclo)
    if modo not in MODOS:
        raise ValueError(f"modo: {' o '.join(MODOS)}")
    redes = redes_privadas(red_privada)
    sesiones, freno = Sesiones(app, ttl_sesion), LimiteAcceso()
    api.state.sesiones, api.state.app = sesiones, app
    try:
        app.imagenes.crear_estructura()                      # carpetas de fotos por material (si faltan)
    except OSError:
        pass
    conectados = {"ws": 0}

    def sesion_actual(authorization: Optional[str] = Header(None)) -> tuple[Sesion, str]:
        token = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else None
        s = sesiones.obtener(token)
        if s is None:
            raise HTTPException(401, "Sesión no válida o vencida: inicia sesión de nuevo", headers={"WWW-Authenticate": "Bearer"})
        return s, token

    def origen(req: Request) -> str:
        return origen_de(req.client.host if req.client else "?", redes)

    @api.middleware("http")
    async def control_de_origen(req: Request, siguiente):
        o = origen(req)
        if o == "fuera":
            return JSONResponse({"detail": "Este servidor solo atiende la red del negocio y su red privada."}, status_code=403)
        if o == "remoto":
            if modo == "local":
                return JSONResponse({"detail": "Este servidor está en modo local: solo atiende la red del negocio."}, status_code=403)
            if not remoto_puede(req.method, req.url.path):
                return JSONResponse({"detail": MENSAJE_SIN_VENTAS}, status_code=403)
        return await siguiente(req)

    def info_origen(req: Request) -> dict:
        o = origen(req)
        return {"origen": o, "modo": modo, "puede_vender": o != "remoto"}

    def ip_de(req: Request) -> str:
        return req.client.host if req.client else "?"

    # ------------------------------------------------------------------ público
    @api.get("/salud")
    def salud():
        return {"estado": "ok", "version": VERSION, "hora_utc": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M:%S")}

    # ------------------------------------------------------------------ sesión
    @api.post("/sesion")
    def iniciar_sesion(datos: LoginIn, req: Request):
        ip = ip_de(req)
        if freno.bloqueado(ip):
            raise HTTPException(429, "Demasiados intentos desde esta dirección: espera unos minutos")
        try:
            with app.como(None):
                s = app.usuarios.login(datos.usuario, datos.clave)
        except ErrorAuth as e:
            freno.fallo(ip)
            raise HTTPException(401, str(e))
        freno.exito(ip)
        return {"token": sesiones.crear(s), **_info_sesion(s), "ultimo_cambio": app.auditoria.ultimo_id(), "vigencia_s": sesiones.ttl,
                **info_origen(req)}

    @api.delete("/sesion")
    def cerrar_sesion(ctx=Depends(sesion_actual)):
        s, token = ctx
        with app.como(s):
            app.usuarios.logout()
        sesiones.cerrar(token)
        return {"ok": True}

    @api.get("/yo")
    def yo(req: Request, ctx=Depends(sesion_actual)):
        return {**_info_sesion(ctx[0]), "ultimo_cambio": app.auditoria.ultimo_id(), **info_origen(req)}

    @api.post("/sesion/clave")
    def cambiar_clave(datos: CambioClaveIn, req: Request, ctx=Depends(sesion_actual)):
        s, _ = ctx
        try:
            with app.como(s):
                app.usuarios.cambiar_clave(datos.actual, datos.nueva)
        except ErrorAuth as e:
            raise HTTPException(400, str(e))
        return {"ok": True, **_info_sesion(s), **info_origen(req)}

    # ------------------------------------------------------------ escaneo de inventario
    @api.get("/codigos/resolver")
    def resolver(texto: str, ctx=Depends(sesion_actual)):
        """¿Qué producto es este código? No cambia nada (la app móvil lo usa para mostrar el producto antes de sumar)."""
        r = app.codigos_externos.resolver(texto)
        return {"tipo": r.tipo, "reconocido": r.reconocido, "codigo": r.codigo_interno, "descripcion": r.descripcion,
                "marca": r.marca, "gtin": r.gtin, "mensaje": r.mensaje}

    @api.post("/inventario/escanear")
    def escanear(datos: EscaneoIn, ctx=Depends(sesion_actual)):
        """Cada escaneo suma +1 (o ``cantidad``) al inventario. Repetir la MISMA ``solicitud_id`` devuelve la respuesta
        anterior (``repetida: true``) sin volver a sumar: sirve cuando se pierde la respuesta por mala señal."""
        s, _ = ctx
        sid = datos.solicitud_id.strip()
        if not (8 <= len(sid) <= 64 and sid.replace("-", "").replace("_", "").isalnum()):
            raise HTTPException(422, "solicitud_id: de 8 a 64 caracteres (letras, números, guiones)")
        try:
            with app.como(s), app.negocio.transaccion():          # la suma y el registro de la solicitud se guardan juntos
                previo = app.negocio.uno("SELECT usuario_id, respuesta FROM solicitudes WHERE id=?", (sid,))
                if previo is not None:
                    if previo["usuario_id"] != s.usuario_id:
                        raise HTTPException(409, "Esa solicitud_id ya fue usada por otro usuario")
                    return {**json.loads(previo["respuesta"]), "repetida": True}
                res = app.inventario.escanear(datos.codigo, datos.cantidad, nota=datos.nota)
                app.negocio.ejecutar("INSERT INTO solicitudes(id, usuario_id, creada, respuesta) VALUES(?,?,?,?)",
                                     (sid, s.usuario_id, ahora(), json.dumps(res)))
                app.negocio.ejecutar("DELETE FROM solicitudes WHERE creada < datetime('now', 'localtime', '-7 days')")
                return {**res, "repetida": False}
        except ErrorAuth as e:
            raise HTTPException(403, str(e))
        except ErrorNotaRequerida as e:
            raise http_nota_requerida(e, app)
        except ValueError as e:
            raise HTTPException(400, str(e))

    # ------------------------------------------------- pedidos a proveedores e ingreso con cotejo
    @api.get("/proveedores")
    def proveedores(ctx=Depends(sesion_actual)):
        return [{"id": p["id"], "nombre": p["nombre"]} for p in app.proveedores.listar()]

    @api.get("/pedidos")
    def pedidos_realizados(estado: str | None = None, pendientes: bool = False, ctx=Depends(sesion_actual)):
        return app.recepciones.ordenes(estado, solo_pendientes=pendientes)

    @api.get("/pedidos/recordatorios")
    def recordatorios(ctx=Depends(sesion_actual)):
        return app.recepciones.recordatorios()

    @api.get("/pedidos/{oid}")
    def pedido(oid: int, ctx=Depends(sesion_actual)):
        try:
            return {**app.recepciones.orden(oid), "log": app.recepciones.log(oid)}
        except ValueError as e:
            raise HTTPException(404, str(e))

    @api.post("/pedidos")
    def crear_pedido(datos: OrdenIn, ctx=Depends(sesion_actual)):
        s, _ = ctx
        try:
            with app.como(s):
                if datos.lineas is None:
                    oid = app.recepciones.orden_desde_lista(datos.proveedor_id, nota=datos.nota)
                else:
                    oid = app.recepciones.crear_orden([(x.codigo, x.cantidad) for x in datos.lineas], datos.proveedor_id, datos.nota)
            return app.recepciones.orden(oid)
        except ErrorAuth as e:
            raise HTTPException(403, str(e))
        except ErrorNotaRequerida as e:
            raise http_nota_requerida(e, app)
        except ValueError as e:
            raise HTTPException(400, str(e))

    @api.post("/recepciones")
    def recepcion(datos: LlegadaIn, ctx=Depends(sesion_actual)):
        """Registra una llegada completa (todos los renglones o ninguno). ``solicitud_id`` evita sumar dos veces si se reintenta."""
        s, _ = ctx
        sid = datos.solicitud_id.strip()
        if not (8 <= len(sid) <= 64 and sid.replace("-", "").replace("_", "").isalnum()):
            raise HTTPException(422, "solicitud_id: de 8 a 64 caracteres (letras, números, guiones)")
        try:
            with app.como(s), app.negocio.transaccion():
                previo = app.negocio.uno("SELECT usuario_id, respuesta FROM solicitudes WHERE id=?", (sid,))
                if previo is not None:
                    if previo["usuario_id"] != s.usuario_id:
                        raise HTTPException(409, "Esa solicitud_id ya fue usada por otro usuario")
                    return {**json.loads(previo["respuesta"]), "repetida": True}
                res = app.recepciones.registrar_llegada([(x.codigo, x.cantidad) for x in datos.lineas], datos.orden_id, datos.nota, datos.notas)
                app.negocio.ejecutar("INSERT INTO solicitudes(id, usuario_id, creada, respuesta) VALUES(?,?,?,?)",
                                     (sid, s.usuario_id, ahora(), json.dumps(res)))
                return {**res, "repetida": False}
        except ErrorAuth as e:
            raise HTTPException(403, str(e))
        except ErrorNotaRequerida as e:
            raise http_nota_requerida(e, app)
        except ValueError as e:
            raise HTTPException(400, str(e))

    # ------------------------------------------------------- web app (iPhone / navegador)
    from .web_estatica import registrar as _registrar_web_app
    _registrar_web_app(api)

    from .rutas_negocio import registrar as _registrar_negocio
    _registrar_negocio(api, app, sesion_actual)

    # ----------------------------------------------------------------- cambios
    @api.get("/cambios")
    def cambios(desde: int = 0, limite: int = 500, ctx=Depends(sesion_actual)):
        """Para ponerse al día: lo que cambió después del número ``desde``. Si ``completo`` es falso, pedir de nuevo desde ``hasta``."""
        return app.auditoria.cambios(max(desde, 0), max(1, min(limite, 2000)))

    @api.get("/estado")
    def estado(ctx=Depends(sesion_actual)):
        s, _ = ctx
        if not s.es_root:
            raise HTTPException(403, "Solo el usuario root puede ver el estado del servidor")
        info = {"version": VERSION, "esquema": app.negocio.get_meta("esquema"), "ultimo_cambio": app.auditoria.ultimo_id(),
                "sesiones_activas": sesiones.activas(), "sesiones_recuperadas": sesiones.recuperadas, "canales_en_vivo": conectados["ws"],
                "clave_provisional": app.usuarios.hay_clave_provisional()}
        try:
            libre = shutil.disk_usage(app.rutas.datos).free
            info["disco_libre_mb"] = round(libre / 1e6)
        except OSError:
            pass
        if carpeta_respaldos and Path(carpeta_respaldos).is_dir():
            from ..respaldo import ultimo_respaldo
            u = ultimo_respaldo(Path(carpeta_respaldos))
            info["respaldo"] = ({"archivo": u[0].name, "antiguedad_horas": round((time.time() - u[1]) / 3600, 1)} if u else
                                {"archivo": None, "antiguedad_horas": None})
        return info

    # ------------------------------------------------------- tiempo real (WebSocket)
    @api.websocket("/eventos")
    async def eventos(ws: WebSocket):
        """Primer mensaje del cliente: {"token": "...", "desde": N}. Luego el servidor empuja cada cambio nuevo."""
        o = origen_de(ws.client.host if ws.client else "?", redes)
        if o == "fuera" or (o == "remoto" and modo == "local"):
            await ws.close(code=4403)
            return
        await ws.accept()
        token = None
        try:
            inicio = await asyncio.wait_for(ws.receive_json(), timeout=5)
            token = inicio.get("token")
            if sesiones.obtener(token) is None:
                await ws.send_json({"tipo": "error", "mensaje": "sesión no válida"})
                await ws.close(code=4401)
                return
            ultimo, ultimo_latido = int(inicio.get("desde", 0)), time.monotonic()
            conectados["ws"] += 1
            try:
                while True:
                    if sesiones.obtener(token) is None:
                        await ws.send_json({"tipo": "sesion_vencida"})
                        await ws.close(code=4401)
                        return
                    lote = await asyncio.to_thread(app.auditoria.cambios, ultimo, 500)
                    if lote["eventos"]:
                        await ws.send_json({"tipo": "cambios", **lote})
                        ultimo_latido = time.monotonic()
                    ultimo = lote["hasta"]                       # avanza aunque lo nuevo no sea visible (accesos, usuarios)
                    if not lote["eventos"] and time.monotonic() - ultimo_latido >= LATIDO:
                        await ws.send_json({"tipo": "latido", "hasta": lote["hasta"]})
                        ultimo_latido = time.monotonic()
                    await asyncio.sleep(intervalo_eventos)
            finally:
                conectados["ws"] -= 1
        except (WebSocketDisconnect, asyncio.TimeoutError, RuntimeError):
            pass

    return api
