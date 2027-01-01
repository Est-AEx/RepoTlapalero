"""Consola: inicio de sesión, usuarios y auditoría."""
from __future__ import annotations

from datetime import date

from ..core.carteras import ErrorCartera
from ..core.usuarios import ErrorAuth, a_local
from .io import Salida, SalirTodo


class MenuUsuarios:
    def __init__(self, menu):
        self.m, self.app, self.io = menu, menu.app, menu.io
        self.u = menu.app.usuarios

    def _seguro(self, fn) -> None:
        try:
            fn()
        except (ErrorAuth, ErrorCartera, ValueError, OSError) as e:
            self.io.decir(f"\n   ✗ {e}")
            self.io.pausa()

    # ------------------------------------------------------------- inicio de sesión
    def autenticar(self) -> bool:
        """Pide usuario y contraseña si hay usuarios creados. Devuelve False si no se pudo entrar."""
        if not self.u.requiere_login:
            return True
        self.io.titulo("INICIAR SESIÓN")
        while True:                                   # sin límite de intentos: Enter vacío en el usuario sale
            try:
                usuario = self.io.preguntar("Usuario (Enter vacío = salir)")
                if not usuario:
                    return False
                self.u.login(usuario, self.io.clave("Contraseña"))
            except ErrorAuth as e:
                self.io.decir(f"   ✗ {e}")
                continue
            if self.app.sesion.debe_cambiar_clave:
                self.io.decir("\n  Es tu primer acceso (o te restablecieron la contraseña): elige una nueva.")
                if not self._forzar_cambio():
                    self.u.logout()
                    return False
            self.io.decir(f"\n  Sesión iniciada: {self.app.sesion.usuario}"
                          f"{' (root)' if self.app.sesion.es_root else ''}")
            if self.app.sesion.clave_provisional:
                self.io.decir("  ⚠ Tu contraseña es PROVISIONAL y muy fácil de adivinar: cámbiala en 22 → Cambiar mi contraseña.")
            return True

    def _forzar_cambio(self) -> bool:
        for _ in range(3):
            try:
                actual = self.io.clave("Contraseña actual")
                nueva = self.io.clave("Contraseña nueva")
                if nueva != self.io.clave("Repite la contraseña nueva"):
                    raise ErrorAuth("Las contraseñas nuevas no coinciden")
                self.u.cambiar_clave(actual, nueva)
                self.io.decir("  ✓ Contraseña cambiada.")
                return True
            except ErrorAuth as e:
                self.io.decir(f"   ✗ {e}")
        return False

    # ------------------------------------------------------------------- menú
    def menu(self) -> None:
        opciones = []
        if not self.u.requiere_login:
            opciones.append(("Activar usuarios (crear el usuario root)", lambda: self._seguro(self.activar_modo)))
        else:
            opciones += [("Quién soy", self.quien), ("Cambiar mi contraseña", lambda: self._seguro(self.cambiar_mi_clave)),
                         ("Cerrar sesión y salir", self.cerrar_sesion)]
            if self.app.sesion and self.app.sesion.es_root:
                opciones += [("Usuarios (ver, crear, restablecer, activar/desactivar)", lambda: self._seguro(self.usuarios)),
                             ("Ver la auditoría (quién hizo qué)", lambda: self._seguro(self.ver_auditoria)),
                             ("Verificar que la auditoría no fue alterada", lambda: self._seguro(self.verificar)),
                             ("Exportar la auditoría", lambda: self._seguro(self.exportar))]
        self.io.menu("USUARIOS Y SEGURIDAD", opciones)

    def activar_modo(self) -> None:
        self.io.decir("  Al crear el usuario root se activa el modo multiusuario: desde ahora hará falta iniciar sesión,\n"
                      "  y cada cambio quedará registrado con su autor. El root puede después crear a los demás usuarios.")
        if not self.io.confirmar("¿Continuar?", False):
            return
        usuario = self.io.preguntar("Usuario root", "root")
        clave = self.io.clave("Contraseña (mínimo 8 caracteres)")
        if clave != self.io.clave("Repite la contraseña"):
            raise ErrorAuth("Las contraseñas no coinciden")
        self.u.crear_root(usuario, clave)
        self.io.decir(f"  ✓ Usuario root «{usuario}» creado y con sesión iniciada. ¡No olvides la contraseña!")
        self.io.pausa()

    def quien(self) -> None:
        s = self.app.sesion
        self.io.decir(f"  Usuario: {s.usuario}   Rol: {s.rol}   Desde: {a_local(s.inicio)}")
        self.io.pausa()

    def cambiar_mi_clave(self) -> None:
        if self._forzar_cambio():
            self.io.pausa()

    def cerrar_sesion(self) -> None:
        self.u.logout()
        self.io.decir("  Sesión cerrada.")
        raise SalirTodo()

    # --------------------------------------------------------- solo root
    def usuarios(self) -> None:
        def ver():
            filas = self.u.listar()
            self.m._tabla([[f["id"], f["usuario"], f["rol"], "sí" if f["activo"] else "NO", a_local(f["ultimo_acceso"] or ""),
                            "sí" if f["debe_cambiar_clave"] else ""] for f in filas],
                          ["ID", "Usuario", "Rol", "Activo", "Último acceso", "Debe cambiar clave"])
            self.io.pausa()

        def crear():
            usuario = self.io.preguntar("Nombre de usuario nuevo", obligatorio=True)
            self.u.crear(usuario, self.io.clave("Contraseña temporal (mínimo 8)"))
            self.io.decir("  ✓ Creado. Deberá cambiar su contraseña al entrar la primera vez.")
            self.io.pausa()

        def restablecer():
            id_ = int(self.io.numero("ID del usuario", minimo=1, entero=True))
            self.u.restablecer_clave(id_, self.io.clave("Nueva contraseña temporal"))
            self.io.decir("  ✓ Contraseña restablecida (y cuenta desbloqueada).")
            self.io.pausa()

        def activar():
            id_ = int(self.io.numero("ID del usuario", minimo=1, entero=True))
            self.u.activar(id_, self.io.confirmar("¿Activarlo? (n = desactivarlo)", True))
            self.io.decir("  ✓ Listo.")
            self.io.pausa()

        self.io.menu("USUARIOS", [("Ver usuarios", lambda: self._seguro(ver)), ("Crear usuario", lambda: self._seguro(crear)),
                                  ("Restablecer contraseña", lambda: self._seguro(restablecer)),
                                  ("Activar / desactivar", lambda: self._seguro(activar))])

    def _filtros(self) -> dict:
        self.io.decir("  Filtros (Enter = sin filtro). Las fechas se interpretan como AAAA-MM-DD (UTC).")
        return dict(usuario=self.io.preguntar("Usuario"), accion=self.io.preguntar("Acción (contiene, ej. ventas o inventario)"),
                    desde=self.io.preguntar("Desde"), hasta=self.io.preguntar("Hasta"))

    def ver_auditoria(self) -> None:
        filas = self.app.auditoria.listar(limite=40, **self._filtros())
        self.io.titulo("AUDITORÍA (lo más reciente primero)")
        if not filas:
            self.io.decir("  Sin registros.")
            return self.io.pausa()
        self.m._tabla([[f["id"], a_local(f["fecha_utc"]), f["usuario"], f["accion"], f["entidad_id"][:14], f["detalle"][:40]]
                       for f in filas], ["ID", "Fecha", "Usuario", "Acción", "Sobre", "Detalle"])
        n = self.io.preguntar("ID para ver el antes/después (Enter = salir)")
        if n.isdigit():
            f = next((x for x in filas if x["id"] == int(n)), None)
            if f:
                self.io.decir(f"\n  Antes:   {f['antes']}\n  Después: {f['despues']}\n  Instancia: {f['instancia']}")
        self.io.pausa()

    def verificar(self) -> None:
        ok, mala, n = self.app.auditoria.verificar()
        self.io.decir(f"  ✓ Auditoría íntegra ({n} registros revisados)." if ok else
                      f"  ⚠ ¡ALTERADA! El primer registro que no cuadra es el {mala} (de {n} revisados).")
        self.io.pausa()

    def exportar(self) -> None:
        ruta = self.io.preguntar("Archivo de salida (.csv, .xlsx, .json)", str(self.app.rutas.salidas / f"auditoria_{date.today():%Y%m%d}.xlsx"))
        self.io.decir(f"  ✓ {self.app.auditoria.exportar(ruta, **self._filtros())} registros en {ruta}")
        self.io.pausa()


def restablecer_root_consola(app, io) -> int:
    """``python run_cli.py restablecer-root``: recupera el acceso del root desde la computadora del negocio."""
    if not app.usuarios.requiere_login:
        io.decir("Todavía no hay usuarios creados: no hay nada que restablecer.")
        return 1
    io.decir("RECUPERACIÓN DE EMERGENCIA: se cambiará la contraseña del usuario root.\n"
             "Solo funciona desde esta computadora, el cambio queda registrado en la auditoría y el root tendrá que elegir\n"
             "una contraseña nueva al entrar.")
    if io.preguntar("Escribe RESTABLECER para continuar") != "RESTABLECER":
        io.decir("Cancelado.")
        return 1
    try:
        clave = io.clave("Contraseña temporal (mínimo 8 caracteres)")
        if clave != io.clave("Repite la contraseña"):
            raise ErrorAuth("Las contraseñas no coinciden")
        usuario = app.usuarios.restablecer_root_local(clave)
    except ErrorAuth as e:
        io.decir(f"✗ {e}")
        return 1
    io.decir(f"✓ Listo. Entra como «{usuario}» con la contraseña temporal; el programa te pedirá elegir una nueva.")
    return 0


def reiniciar_usuarios_consola(app, io) -> int:
    """``python run_cli.py reiniciar-usuarios``: borra TODOS los usuarios (por si se perdió la contraseña del root y de
    todos los demás). Antes guarda una copia de la base en ``respaldos/``. Después el programa queda sin usuarios y sin
    login: se vuelve a crear el root en el menú 22 (o con ``sembrar-root-provisional``)."""
    import sqlite3
    from datetime import datetime
    if not app.usuarios.requiere_login:
        io.decir("Todavía no hay usuarios creados: no hay nada que reiniciar.")
        return 1
    io.decir("REINICIO DE USUARIOS (emergencia)\n"
             "Se borrarán TODOS los usuarios, el root incluido, y el programa quedará SIN usuarios y sin contraseña.\n"
             "NO se tocan inventario, ventas, precios ni la auditoría (el reinicio queda anotado en ella).\n"
             "Antes se guarda una copia de seguridad de la base. Solo funciona desde esta computadora.\n"
             "Si usas el servidor, reinícialo después para que cierre las sesiones abiertas.")
    if io.preguntar("Escribe BORRAR USUARIOS para continuar") != "BORRAR USUARIOS":
        io.decir("Cancelado.")
        return 1
    app.rutas.respaldos.mkdir(parents=True, exist_ok=True)
    copia = app.rutas.respaldos / f"negocio-antes-de-reiniciar-usuarios-{datetime.now():%Y%m%d-%H%M%S}.db"
    destino = sqlite3.connect(copia)
    try:
        app.negocio._con.backup(destino)                 # copia consistente aunque la base esté en uso
    finally:
        destino.close()
    try:
        nombres = app.usuarios.reiniciar_todos_local()
    except ErrorAuth as e:
        io.decir(f"✗ {e}")
        return 1
    io.decir(f"✓ Listo: se eliminaron {len(nombres)} usuario(s): {', '.join(nombres)}.\n"
             f"  Copia de seguridad previa: {copia}\n"
             "  Ahora crea el root de nuevo: abre el programa → menú 22 (Usuarios y seguridad) → Crear usuario root,\n"
             "  o con  python run_cli.py sembrar-root-provisional  (y cámbiale la contraseña enseguida).\n"
             "  GUARDA la contraseña nueva en un gestor de contraseñas o impresa bajo llave.")
    return 0
