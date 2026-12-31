"""Usuarios, contraseñas, sesión y permisos (fase 1 del diseño multiusuario).

Reglas
------
* Mientras NO exista ningún usuario, la aplicación funciona como siempre (sin login). Al crear el usuario
  **root** se activa el modo multiusuario: hace falta iniciar sesión.
* Hay un único root (lo garantiza un índice único en la base). Los demás usuarios tienen todas las funciones
  de trabajo; el root además administra usuarios, ve la auditoría y hace las tareas marcadas como «solo root»
  (ver ``auditoria.INSTRUMENTADOS``).
* Contraseñas con ``scrypt`` (sal aleatoria por usuario); nunca se guardan ni se registran en claro.
  Bloqueo temporal tras varios intentos fallidos; el mensaje de error no revela si el usuario existe.
* LIMITE HONESTO: en esta fase los permisos los aplica la propia aplicación. No son una barrera contra quien
  pueda abrir directamente el archivo ``negocio.db``; la protección real llega con el servidor (fase 3).
"""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import re
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Optional

# Cuenta de arranque PROVISIONAL, solo para empezar a usar el programa: se crea únicamente con la orden explícita
# ``python run_cli.py sembrar-root-provisional`` y solo si todavía no hay usuarios. Debe cambiarse cuanto antes.
ROOT_PROVISIONAL = ("root", "12345")
MIN_CLAVE = 8
MAX_INTENTOS = 5
BLOQUEO_MINUTOS = 5
_USUARIO_OK = re.compile(r"^[A-Za-z0-9_.\-]{3,32}$")
_SCRYPT = dict(n=2 ** 14, r=8, p=1, dklen=32)


class ErrorAuth(ValueError):
    """Inicio de sesión fallido, sin sesión, o sin permiso."""


@dataclass
class Sesion:
    usuario_id: int
    usuario: str
    rol: str
    inicio: str
    debe_cambiar_clave: bool = False
    clave_provisional: bool = False

    @property
    def es_root(self) -> bool:
        return self.rol == "root"


def utc_ahora() -> datetime:
    return datetime.now(timezone.utc)


def utc_texto(dt: Optional[datetime] = None) -> str:
    return (dt or utc_ahora()).strftime("%Y-%m-%d %H:%M:%S")


def a_local(texto: str) -> str:
    """Convierte una fecha UTC guardada («AAAA-MM-DD HH:MM:SS») a la hora local para mostrarla."""
    try:
        return datetime.strptime(texto, "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc).astimezone().strftime("%d/%m/%Y %H:%M")
    except (TypeError, ValueError):
        return texto or ""


def hashear_clave(clave: str) -> str:
    sal = os.urandom(16)
    h = hashlib.scrypt(clave.encode("utf-8"), salt=sal, **_SCRYPT)
    return "scrypt${n}${r}${p}${}${}".format(base64.b64encode(sal).decode(), base64.b64encode(h).decode(),
                                              **{k: _SCRYPT[k] for k in "nrp"})


def verificar_clave(clave: str, almacenado: str) -> bool:
    try:
        _, n, r, p, sal, esperado = almacenado.split("$")
        h = hashlib.scrypt(clave.encode("utf-8"), salt=base64.b64decode(sal), n=int(n), r=int(r), p=int(p),
                           dklen=len(base64.b64decode(esperado)))
        return hmac.compare_digest(h, base64.b64decode(esperado))
    except (ValueError, TypeError):
        return False


_FALSO = None


def _hash_falso() -> str:
    """Hash de relleno: verificar un usuario inexistente tarda lo mismo que uno real."""
    global _FALSO
    if _FALSO is None:
        _FALSO = hashear_clave("relleno-sin-uso")
    return _FALSO


def validar_usuario(usuario: str) -> str:
    usuario = (usuario or "").strip()
    if not _USUARIO_OK.match(usuario):
        raise ErrorAuth("El usuario debe tener de 3 a 32 caracteres: letras, números, punto, guion o guion bajo")
    return usuario


def validar_clave(clave: str, usuario: str = "") -> None:
    if len(clave or "") < MIN_CLAVE:
        raise ErrorAuth(f"La contraseña debe tener al menos {MIN_CLAVE} caracteres")
    if usuario and clave.lower() == usuario.lower():
        raise ErrorAuth("La contraseña no puede ser igual al usuario")


class ServicioUsuarios:
    def __init__(self, app):
        self.app = app
        self.db = app.negocio

    # ----------------------------------------------------------------- estado
    @property
    def requiere_login(self) -> bool:
        return self.db.uno("SELECT 1 FROM usuarios LIMIT 1") is not None

    def hay_clave_provisional(self) -> bool:
        """¿Algún usuario sigue con su contraseña provisional? (el servidor de red NO debe arrancar así)."""
        return self.db.uno("SELECT 1 FROM usuarios WHERE clave_provisional=1 AND activo=1") is not None

    def sembrar_root_provisional(self) -> str:
        """Crea ``root`` con la contraseña provisional conocida. Solo con la orden explícita de consola y sin usuarios."""
        usuario, clave = ROOT_PROVISIONAL
        with self.db.transaccion():
            if self.requiere_login:
                raise ErrorAuth("Ya hay usuarios creados: no se puede sembrar el root provisional")
            cur = self.db.ejecutar("INSERT INTO usuarios(usuario, clave_hash, rol, creado, clave_provisional) "
                                   "VALUES(?,?, 'root', ?, 1)", (usuario, hashear_clave(clave), utc_texto()))
            self._aud("usuarios.activar", cur.lastrowid, f"root PROVISIONAL «{usuario}» creado; cambiar su contraseña cuanto antes",
                      actor=(None, "(consola local)"))
        return usuario

    def hay_root(self) -> bool:
        return self.db.uno("SELECT 1 FROM usuarios WHERE rol='root'") is not None

    def _aud(self, accion: str, entidad_id="", detalle="", antes=None, despues=None, actor=None) -> None:
        self.app.auditoria.registrar(accion, "usuario", str(entidad_id), antes, despues, detalle, actor=actor)

    # ------------------------------------------------------------- alta de root
    def crear_root(self, usuario: str, clave: str) -> Sesion:
        """Activa el modo multiusuario creando al root. Solo se puede si aún no hay usuarios."""
        usuario = validar_usuario(usuario)
        validar_clave(clave, usuario)
        with self.db.transaccion():
            if self.requiere_login:
                raise ErrorAuth("Ya hay usuarios creados")
            cur = self.db.ejecutar(
                "INSERT INTO usuarios(usuario, clave_hash, rol, creado) VALUES(?,?, 'root', ?)",
                (usuario, hashear_clave(clave), utc_texto()))
            self.app.sesion = Sesion(cur.lastrowid, usuario, "root", utc_texto())
            self._aud("usuarios.activar", cur.lastrowid, f"se creó el usuario root «{usuario}»; modo multiusuario activado")
        return self.app.sesion

    # ------------------------------------------------------------- administrar
    def crear(self, usuario: str, clave: str) -> int:
        """Solo root. El usuario deberá cambiar su contraseña en su primer inicio de sesión."""
        self.app.exigir("crear usuarios", solo_root=True)
        usuario = validar_usuario(usuario)
        validar_clave(clave, usuario)
        with self.db.transaccion():
            if self.db.uno("SELECT 1 FROM usuarios WHERE usuario=? COLLATE NOCASE", (usuario,)):
                raise ErrorAuth(f"Ya existe el usuario {usuario}")
            cur = self.db.ejecutar(
                "INSERT INTO usuarios(usuario, clave_hash, rol, creado, debe_cambiar_clave) VALUES(?,?, 'usuario', ?, 1)",
                (usuario, hashear_clave(clave), utc_texto()))
            self._aud("usuarios.crear", cur.lastrowid, f"se creó el usuario «{usuario}»")
        return cur.lastrowid

    def _obtener(self, id_: int) -> dict:
        f = self.db.uno("SELECT * FROM usuarios WHERE id=?", (id_,))
        if f is None:
            raise ErrorAuth(f"No existe el usuario {id_}")
        return dict(f)

    def listar(self) -> list[dict]:
        if self.requiere_login:
            self.app.exigir("ver los usuarios", solo_root=True)
        return [{k: f[k] for k in ("id", "usuario", "rol", "activo", "creado", "ultimo_acceso",
                                   "debe_cambiar_clave", "bloqueado_hasta", "clave_provisional")}
                for f in self.db.consultar("SELECT * FROM usuarios ORDER BY (rol='root') DESC, usuario COLLATE NOCASE")]

    def restablecer_clave(self, id_: int, nueva: str) -> None:
        """Solo root. Si es la de otro usuario, deberá cambiarla al entrar. También quita bloqueos."""
        self.app.exigir("restablecer contraseñas", solo_root=True)
        u = self._obtener(id_)
        validar_clave(nueva, u["usuario"])
        propio = self.app.sesion is not None and self.app.sesion.usuario_id == id_
        with self.db.transaccion():
            self.db.ejecutar("UPDATE usuarios SET clave_hash=?, debe_cambiar_clave=?, intentos_fallidos=0, "
                             "bloqueado_hasta=NULL, clave_provisional=0 WHERE id=?",
                             (hashear_clave(nueva), 0 if propio else 1, id_))
            self._aud("usuarios.restablecer_clave", id_, f"contraseña restablecida a «{u['usuario']}»")

    def activar(self, id_: int, activo: bool) -> None:
        self.app.exigir("activar o desactivar usuarios", solo_root=True)
        u = self._obtener(id_)
        if u["rol"] == "root" and not activo:
            raise ErrorAuth("El usuario root no se puede desactivar")
        with self.db.transaccion():
            self.db.ejecutar("UPDATE usuarios SET activo=? WHERE id=?", (1 if activo else 0, id_))
            self._aud("usuarios.activar" if activo else "usuarios.desactivar", id_, f"«{u['usuario']}»")

    def restablecer_root_local(self, nueva: str) -> str:
        """Recuperación de emergencia si se olvidó la contraseña del root. NO exige sesión: solo debe poder llamarse
        desde la consola de la propia computadora (``python run_cli.py restablecer-root``). Quien tenga acceso al
        equipo ya podría editar los archivos, así que esto no abre un hueco nuevo; sí queda en la auditoría."""
        f = self.db.uno("SELECT * FROM usuarios WHERE rol='root'")
        if f is None:
            raise ErrorAuth("Todavía no hay usuario root")
        validar_clave(nueva, f["usuario"])
        with self.db.transaccion():
            self.db.ejecutar("UPDATE usuarios SET clave_hash=?, debe_cambiar_clave=1, intentos_fallidos=0, bloqueado_hasta=NULL, "
                             "clave_provisional=0 WHERE id=?", (hashear_clave(nueva), f["id"]))
            self._aud("auth.restablecer_root_local", f["id"], f"contraseña de «{f['usuario']}» restablecida desde la consola local",
                      actor=(None, "(consola local)"))
        return f["usuario"]

    def reiniciar_todos_local(self) -> list[str]:
        """Recuperación TOTAL de emergencia: borra TODOS los usuarios (root incluido) para volver a crear el root desde
        cero. NO exige sesión: solo debe llamarse desde la consola de la propia computadora
        (``python run_cli.py reiniciar-usuarios``). No toca inventario, ventas, precios ni la auditoría (que sigue
        encadenada y registra este reinicio). Devuelve los nombres de los usuarios eliminados."""
        with self.db.transaccion():
            filas = self.db.consultar("SELECT id, usuario, rol FROM usuarios ORDER BY id")
            if not filas:
                raise ErrorAuth("Todavía no hay usuarios creados: no hay nada que reiniciar")
            nombres = [f["usuario"] for f in filas]
            self._aud("auth.reiniciar_usuarios", "", f"se eliminaron {len(nombres)} usuario(s) desde la consola local: "
                      + ", ".join(nombres), antes={"usuarios": nombres}, actor=(None, "(consola local)"))
            self.db.ejecutar("DELETE FROM usuarios")
        self.app.sesion = None
        return nombres

    # ------------------------------------------------------------------ sesión
    def login(self, usuario: str, clave: str) -> Sesion:
        usuario = (usuario or "").strip()
        f = self.db.uno("SELECT * FROM usuarios WHERE usuario=? COLLATE NOCASE", (usuario,))
        ahora = utc_texto()
        if f is not None and f["bloqueado_hasta"] and f["bloqueado_hasta"] > ahora:
            falta = max(1, int((datetime.strptime(f["bloqueado_hasta"], "%Y-%m-%d %H:%M:%S").replace(tzinfo=timezone.utc)
                                - utc_ahora()).total_seconds() // 60) + 1)
            self._aud("auth.login_bloqueado", f["id"], f"intento con la cuenta bloqueada «{usuario}»",
                      actor=(None, "(sin sesión)"))
            raise ErrorAuth(f"Cuenta bloqueada temporalmente por intentos fallidos. Intenta de nuevo en {falta} min.")
        ok = verificar_clave(clave or "", f["clave_hash"] if f is not None else _hash_falso())
        if f is None or not ok or not f["activo"]:
            if f is not None:
                intentos = f["intentos_fallidos"] + 1
                bloqueo = utc_texto(utc_ahora() + timedelta(minutes=BLOQUEO_MINUTOS)) if intentos >= MAX_INTENTOS else None
                self.db.ejecutar("UPDATE usuarios SET intentos_fallidos=?, bloqueado_hasta=? WHERE id=?",
                                 (0 if bloqueo else intentos, bloqueo, f["id"]))
            self._aud("auth.login_fallido", f["id"] if f is not None else "",
                      f"usuario «{usuario[:40]}»" + ("" if f is None or f["activo"] else " (desactivado)"),
                      actor=(None, "(sin sesión)"))
            raise ErrorAuth("Usuario o contraseña incorrectos")
        self.db.ejecutar("UPDATE usuarios SET intentos_fallidos=0, bloqueado_hasta=NULL, ultimo_acceso=? WHERE id=?",
                         (ahora, f["id"]))
        self.app.sesion = Sesion(f["id"], f["usuario"], f["rol"], ahora, bool(f["debe_cambiar_clave"]),
                                 bool(f["clave_provisional"]))
        self._aud("auth.login", f["id"], "inicio de sesión")
        return self.app.sesion

    def logout(self) -> None:
        s = self.app.sesion
        if s is not None:
            self._aud("auth.logout", s.usuario_id, "cierre de sesión")
        self.app.sesion = None

    def cambiar_clave(self, actual: str, nueva: str) -> None:
        """El usuario con sesión cambia SU contraseña."""
        s = self.app.sesion
        if s is None:
            raise ErrorAuth("Inicia sesión para cambiar tu contraseña")
        f = self._obtener(s.usuario_id)
        if not verificar_clave(actual or "", f["clave_hash"]):
            raise ErrorAuth("La contraseña actual no es correcta")
        validar_clave(nueva, f["usuario"])
        if nueva == actual:
            raise ErrorAuth("La contraseña nueva debe ser distinta de la actual")
        with self.db.transaccion():
            self.db.ejecutar("UPDATE usuarios SET clave_hash=?, debe_cambiar_clave=0, clave_provisional=0 WHERE id=?",
                             (hashear_clave(nueva), s.usuario_id))
            s.debe_cambiar_clave = False
            s.clave_provisional = False
            self._aud("usuarios.cambiar_clave", s.usuario_id, "cambió su propia contraseña")
