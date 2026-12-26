"""API del servidor: sesiones por token, lista de cambios y canal de eventos en tiempo real.

Seguridad
---------
* El tráfico debe ir cifrado por la red privada (VPN) o por HTTPS; este módulo no inventa su propio cifrado.
* Los tokens viven solo en memoria: reiniciar el servidor cierra todas las sesiones (los clientes vuelven a iniciar sesión).
* Una sesión se revoca sola si el usuario se desactiva. Límite de intentos de acceso por dirección y bloqueo de cuenta.
* Cada petición usa SU sesión (``app.como``); nunca la sesión global del programa de escritorio.
"""
from __future__ import annotations

import asyncio
import ipaddress
import secrets
import shutil
import threading
import time
from collections import defaultdict, deque
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from fastapi import Depends, FastAPI, Header, HTTPException, Request, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from ..core.usuarios import ErrorAuth, Sesion

VERSION = "0.1-servidor"
TTL_SESION = 12 * 3600                     # una jornada; se renueva con cada uso
INTENTOS_POR_DIRECCION = 10                # fallos de acceso permitidos por dirección en la ventana
VENTANA_INTENTOS = 300                     # segundos
LATIDO = 15.0                              # segundos entre latidos del canal en tiempo real


class Sesiones:
    """Tokens de sesión en memoria."""

    def __init__(self, app, ttl: int = TTL_SESION):
        self.app, self.ttl = app, ttl
        self._d: dict[str, tuple[Sesion, float]] = {}
        self._lock = threading.Lock()

    def crear(self, sesion: Sesion) -> str:
        token = secrets.token_urlsafe(32)
        with self._lock:
            self._d[token] = (sesion, time.monotonic() + self.ttl)
        return token

    def obtener(self, token: Optional[str]) -> Optional[Sesion]:
        if not token:
            return None
        with self._lock:
            item = self._d.get(token)
            if item is None:
                return None
            sesion, expira = item
            if expira < time.monotonic():
                del self._d[token]
                return None
        fila = self.app.negocio.uno("SELECT activo FROM usuarios WHERE id=?", (sesion.usuario_id,))
        if fila is None or not fila["activo"]:                     # desactivado: se revoca al instante
            self.cerrar(token)
            return None
        with self._lock:
            if token in self._d:
                self._d[token] = (sesion, time.monotonic() + self.ttl)   # renueva (ventana deslizante)
        return sesion

    def cerrar(self, token: str) -> None:
        with self._lock:
            self._d.pop(token, None)

    def activas(self) -> int:
        with self._lock:
            ahora = time.monotonic()
            return sum(1 for _, e in self._d.values() if e >= ahora)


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
            q = self._f[ip]
            self._purgar(q)
            return len(q) >= self.maximo

    def fallo(self, ip: str) -> None:
        with self._lock:
            self._f[ip].append(time.monotonic())

    def exito(self, ip: str) -> None:
        with self._lock:
            self._f.pop(ip, None)


class LoginIn(BaseModel):
    usuario: str
    clave: str


class CambioClaveIn(BaseModel):
    actual: str
    nueva: str


def es_loopback(host: str) -> bool:
    try:
        return ipaddress.ip_address(host).is_loopback
    except ValueError:
        return host.lower() == "localhost"


def comprobar_arranque(app, host: str, permitir_todas: bool = False) -> list[str]:
    """Motivos por los que NO se debe abrir el servidor a la red (lista vacía = todo bien)."""
    if es_loopback(host):
        return []
    problemas = []
    if host in ("0.0.0.0", "::") and not permitir_todas:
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
              cerrar_al_apagar: bool = False) -> FastAPI:
    from contextlib import asynccontextmanager

    @asynccontextmanager
    async def ciclo(_api):
        yield
        if cerrar_al_apagar:
            app.cerrar()

    api = FastAPI(title="Tlapalería — servidor", version=VERSION, docs_url=None, redoc_url=None, openapi_url=None, lifespan=ciclo)
    sesiones, freno = Sesiones(app, ttl_sesion), LimiteAcceso()
    api.state.sesiones, api.state.app = sesiones, app
    conectados = {"ws": 0}

    def sesion_actual(authorization: Optional[str] = Header(None)) -> tuple[Sesion, str]:
        token = authorization[7:].strip() if authorization and authorization.lower().startswith("bearer ") else None
        s = sesiones.obtener(token)
        if s is None:
            raise HTTPException(401, "Sesión no válida o vencida: inicia sesión de nuevo", headers={"WWW-Authenticate": "Bearer"})
        return s, token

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
        return {"token": sesiones.crear(s), **_info_sesion(s), "ultimo_cambio": app.auditoria.ultimo_id(), "vigencia_s": sesiones.ttl}

    @api.delete("/sesion")
    def cerrar_sesion(ctx=Depends(sesion_actual)):
        s, token = ctx
        with app.como(s):
            app.usuarios.logout()
        sesiones.cerrar(token)
        return {"ok": True}

    @api.get("/yo")
    def yo(ctx=Depends(sesion_actual)):
        return {**_info_sesion(ctx[0]), "ultimo_cambio": app.auditoria.ultimo_id()}

    @api.post("/sesion/clave")
    def cambiar_clave(datos: CambioClaveIn, ctx=Depends(sesion_actual)):
        s, _ = ctx
        try:
            with app.como(s):
                app.usuarios.cambiar_clave(datos.actual, datos.nueva)
        except ErrorAuth as e:
            raise HTTPException(400, str(e))
        return {"ok": True, **_info_sesion(s)}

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
                "sesiones_activas": sesiones.activas(), "canales_en_vivo": conectados["ws"],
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
