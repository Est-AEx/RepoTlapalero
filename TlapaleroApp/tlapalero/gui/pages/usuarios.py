"""Inicio de sesión, usuarios y auditoría (GUI)."""
from __future__ import annotations

import json
from datetime import date, timedelta

from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView,
                               QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton, QVBoxLayout, QWidget)

from ...core.usuarios import ErrorAuth, a_local
from ..util import abrir_ruta, avisar, celda, confirmar, fila_seleccionada, pintar, seguro, tabla
from .. import apariencia


def _clave(placeholder: str = "") -> QLineEdit:
    e = QLineEdit()
    e.setEchoMode(QLineEdit.Password)
    e.setPlaceholderText(placeholder)
    return e


class _DialogoConError(QDialog):
    """Base: un mensaje de error en línea (no se cierra el diálogo si algo sale mal)."""

    def __init__(self, parent, titulo: str):
        super().__init__(parent)
        self.setWindowTitle(titulo)
        self.v = QVBoxLayout(self)
        self.form = QFormLayout()
        self.v.addLayout(self.form)
        self.error = QLabel()
        self.error.setObjectName("error")
        self.error.setWordWrap(True)
        self.v.addWidget(self.error)
        self.bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        self.bb.accepted.connect(self._ok)
        self.bb.rejected.connect(self.reject)
        self.v.addWidget(self.bb)

    def _ok(self) -> None:
        try:
            self.aceptar()
        except ErrorAuth as e:
            self.error.setText(str(e))
            return
        self.accept()

    def aceptar(self) -> None:
        raise NotImplementedError


class DialogoCambiarClave(_DialogoConError):
    def __init__(self, parent, app, obligatorio: bool = False):
        super().__init__(parent, "Cambiar contraseña")
        self.app = app
        self.resize(380, 240)
        if obligatorio:
            self.v.insertWidget(0, QLabel("<b>Debes elegir una contraseña nueva para continuar.</b>"))
            self.bb.button(QDialogButtonBox.Cancel).setText("Salir")
        self.actual, self.nueva, self.repite = _clave(), _clave("mínimo 8 caracteres"), _clave()
        self.form.addRow("Contraseña actual:", self.actual)
        self.form.addRow("Contraseña nueva:", self.nueva)
        self.form.addRow("Repite la nueva:", self.repite)

    def aceptar(self) -> None:
        if self.nueva.text() != self.repite.text():
            raise ErrorAuth("Las contraseñas nuevas no coinciden")
        self.app.usuarios.cambiar_clave(self.actual.text(), self.nueva.text())


class DialogoLogin(_DialogoConError):
    def __init__(self, parent, app):
        super().__init__(parent, f"Iniciar sesión — {app.nombre_programa}")
        self.app = app
        self.resize(360, 190)
        self.usuario = QLineEdit()
        self.clave = _clave()
        self.form.addRow("Usuario:", self.usuario)
        self.form.addRow("Contraseña:", self.clave)
        self.bb.button(QDialogButtonBox.Ok).setText("Entrar")
        self.bb.button(QDialogButtonBox.Cancel).setText("Salir")
        self.cambiar_conexion = False
        modo = "conectado a " + self.app.conexion.cliente.base if getattr(self.app, "conexion", None) else "con los datos de esta computadora"
        self.v.insertWidget(0, QLabel(f"<i>Trabajando {modo}</i>"))
        b = self.bb.addButton("Cambiar conexión…", QDialogButtonBox.ActionRole)
        b.clicked.connect(self._cambiar)

    def _cambiar(self) -> None:
        self.cambiar_conexion = True
        self.reject()

    def aceptar(self) -> None:
        self.app.usuarios.login(self.usuario.text(), self.clave.text())
        self.clave.clear()
        if self.app.sesion.debe_cambiar_clave:
            avisar(self, "Es tu primer acceso (o te restablecieron la contraseña): elige una nueva.")
            if DialogoCambiarClave(self, self.app, obligatorio=True).exec() != QDialog.Accepted:
                self.app.usuarios.logout()
                raise ErrorAuth("Debes cambiar tu contraseña para entrar")


class DialogoNuevoUsuario(_DialogoConError):
    """Crear al root (primera vez) o a un usuario más."""

    def __init__(self, parent, app, root: bool = False):
        super().__init__(parent, "Activar usuarios: crear el root" if root else "Nuevo usuario")
        self.app, self.root = app, root
        self.resize(420, 260)
        if root:
            self.v.insertWidget(0, QLabel("Al crear el usuario <b>root</b> se activa el modo multiusuario: desde ahora hará falta "
                                          "iniciar sesión y cada cambio quedará registrado con su autor."))
        self.usuario = QLineEdit("root" if root else "")
        self.clave, self.repite = _clave("mínimo 8 caracteres"), _clave()
        self.form.addRow("Usuario:", self.usuario)
        self.form.addRow("Contraseña" + ("" if root else " temporal") + ":", self.clave)
        self.form.addRow("Repite la contraseña:", self.repite)

    def aceptar(self) -> None:
        if self.clave.text() != self.repite.text():
            raise ErrorAuth("Las contraseñas no coinciden")
        if self.root:
            self.app.usuarios.crear_root(self.usuario.text(), self.clave.text())
        else:
            self.app.usuarios.crear(self.usuario.text(), self.clave.text())


class DialogoRestablecer(_DialogoConError):
    def __init__(self, parent, app, id_: int, nombre: str):
        super().__init__(parent, f"Restablecer contraseña de {nombre}")
        self.app, self.id_ = app, id_
        self.resize(400, 200)
        self.clave = _clave("contraseña temporal (mínimo 8)")
        self.form.addRow("Contraseña temporal:", self.clave)
        self.v.insertWidget(0, QLabel("Se le pedirá cambiarla al entrar. También se desbloquea la cuenta."))

    def aceptar(self) -> None:
        self.app.usuarios.restablecer_clave(self.id_, self.clave.text())


class PaginaUsuarios(QWidget):
    titulo = "Usuarios"

    def __init__(self, app):
        super().__init__()
        self.app = app
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<h2>Usuarios y seguridad</h2>"))
        self.lbl = QLabel()
        self.lbl.setWordWrap(True)
        v.addWidget(self.lbl)
        self.t = tabla(["ID", "Usuario", "Rol", "Activo", "Último acceso", "Debe cambiar la clave"])
        h = self.t.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(1, QHeaderView.Stretch)
        for col, ancho in ((0, 50), (2, 90), (3, 70), (4, 150), (5, 150)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            self.t.setColumnWidth(col, ancho)
        v.addWidget(self.t, 1)
        b = QHBoxLayout()
        self.botones: dict[str, QPushButton] = {}
        for clave, texto, fn in (("activar_modo", "Activar usuarios (crear el root)…", self.activar_modo),
                                 ("nuevo", "Nuevo usuario…", self.nuevo), ("restablecer", "Restablecer contraseña…", self.restablecer),
                                 ("alternar", "Activar / desactivar", self.alternar),
                                 ("mi_clave", "Cambiar mi contraseña…", self.mi_clave), ("salir", "Cerrar sesión", self.cerrar_sesion)):
            btn = QPushButton(texto)
            if clave == "activar_modo":
                btn.setObjectName("primario")
            btn.clicked.connect(fn)
            self.botones[clave] = btn
            b.addWidget(btn)
        b.addStretch(1)
        v.addLayout(b)
        v.addWidget(QLabel("<i>Todos los usuarios tienen las funciones de trabajo. Solo el root administra usuarios, ve la auditoría, "
                           "importa paquetes completos y fuerza cancelaciones de ventas ya exportadas. En esta etapa los permisos "
                           "los aplica la aplicación; la protección completa llega con el servidor.</i>"))
        self.refrescar()

    def refrescar(self) -> None:
        u, s = self.app.usuarios, self.app.sesion
        abierto, root = not u.requiere_login, bool(s and s.es_root)
        self.lbl.setText("<b>Modo sin usuarios:</b> cualquiera que abra el programa puede hacer todo y los cambios se registran como "
                         "«(sin sesión)». Crea el usuario root para activar el control de acceso." if abierto else
                         f"Sesión de <b>{s.usuario}</b> ({'root' if root else 'usuario'})."
                         + (f"<br><b style='color:{apariencia.tema_actual().texto_aviso}'>⚠ Tu contraseña es provisional y muy fácil de adivinar: cámbiala con "
                            "«Cambiar mi contraseña…».</b>" if s.clave_provisional else ""))
        for clave in ("nuevo", "restablecer", "alternar"):
            self.botones[clave].setVisible(root)
        self.botones["activar_modo"].setVisible(abierto)
        self.botones["mi_clave"].setVisible(not abierto)
        self.botones["salir"].setVisible(not abierto)
        filas = u.listar() if root else []
        self.t.setVisible(root)
        self.t.setRowCount(len(filas))
        for i, f in enumerate(filas):
            celdas = [celda(f["id"], dato=f["id"]), celda(f["usuario"]), celda(f["rol"]), celda("sí" if f["activo"] else "NO"),
                      celda(a_local(f["ultimo_acceso"] or "")), celda("sí" if f["debe_cambiar_clave"] else "")]
            for j, c in enumerate(celdas):
                if not f["activo"]:
                    pintar(c, "tenue")
                self.t.setItem(i, j, c)

    def _avisar_ventana(self) -> None:
        ventana = self.window()
        if hasattr(ventana, "actualizar_sesion"):
            ventana.actualizar_sesion()
        self.refrescar()

    def _id(self):
        fila = fila_seleccionada(self.t)
        return (self.t.item(fila, 0).data(Qt.UserRole), self.t.item(fila, 1).text()) if fila is not None else (None, "")

    @seguro
    def activar_modo(self) -> None:
        if DialogoNuevoUsuario(self, self.app, root=True).exec() == QDialog.Accepted:
            avisar(self, "Usuarios activados. Guarda bien la contraseña del root.")
            self._avisar_ventana()

    @seguro
    def nuevo(self) -> None:
        if DialogoNuevoUsuario(self, self.app).exec() == QDialog.Accepted:
            self.refrescar()

    @seguro
    def restablecer(self) -> None:
        id_, nombre = self._id()
        if id_ is None:
            return avisar(self, "Selecciona un usuario de la tabla.")
        DialogoRestablecer(self, self.app, id_, nombre).exec()
        self.refrescar()

    @seguro
    def alternar(self) -> None:
        id_, nombre = self._id()
        if id_ is None:
            return avisar(self, "Selecciona un usuario de la tabla.")
        u = next(x for x in self.app.usuarios.listar() if x["id"] == id_)
        if confirmar(self, f"¿{'Desactivar' if u['activo'] else 'Activar'} a {nombre}?"):
            self.app.usuarios.activar(id_, not u["activo"])
            self.refrescar()

    @seguro
    def mi_clave(self) -> None:
        if DialogoCambiarClave(self, self.app).exec() == QDialog.Accepted:
            avisar(self, "Contraseña cambiada.")

    def cerrar_sesion(self) -> None:
        ventana = self.window()
        if hasattr(ventana, "cerrar_sesion"):
            ventana.cerrar_sesion()


class DialogoDetalle(QDialog):
    def __init__(self, parent, fila: dict):
        super().__init__(parent)
        self.setWindowTitle(f"Registro {fila['id']} — {fila['accion']}")
        self.resize(640, 420)
        v = QVBoxLayout(self)

        def bonito(t):
            if not t:
                return "(no aplica)"
            try:
                return json.dumps(json.loads(t), ensure_ascii=False, indent=2)
            except ValueError:
                return t
        texto = (f"Fecha: {a_local(fila['fecha_utc'])}   Usuario: {fila['usuario']}   Instancia: {fila['instancia']}\n"
                 f"Acción: {fila['accion']}   Sobre: {fila['entidad']} {fila['entidad_id']}\nDetalle: {fila['detalle']}\n\n"
                 f"ANTES:\n{bonito(fila['antes'])}\n\nDESPUÉS:\n{bonito(fila['despues'])}")
        e = QPlainTextEdit(texto)
        e.setReadOnly(True)
        v.addWidget(e)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(self.reject)
        bb.button(QDialogButtonBox.Close).clicked.connect(self.accept)
        v.addWidget(bb)


class PaginaAuditoria(QWidget):
    titulo = "Auditoría"

    def __init__(self, app):
        super().__init__()
        self.app = app
        self.filas: list[dict] = []
        v = QVBoxLayout(self)
        v.addWidget(QLabel("<h2>Auditoría — quién hizo qué y cuándo</h2>"))
        f = QHBoxLayout()
        self.c_usuario = QComboBox()
        self.ed_accion = QLineEdit()
        self.ed_accion.setPlaceholderText("Acción (ej. ventas, inventario, clientes…)")
        self.c_periodo = QComboBox()
        for texto, dias in (("Hoy", 0), ("Últimos 7 días", 7), ("Últimos 30 días", 30), ("Todo", None)):
            self.c_periodo.addItem(texto, dias)
        self.c_periodo.setCurrentIndex(1)
        b = QPushButton("Buscar")
        b.setObjectName("primario")
        b.clicked.connect(self.refrescar)
        self.ed_accion.returnPressed.connect(self.refrescar)
        for w in (QLabel("Usuario:"), self.c_usuario, self.ed_accion, QLabel("Periodo:"), self.c_periodo, b):
            f.addWidget(w)
        v.addLayout(f)
        self.t = tabla(["ID", "Fecha", "Usuario", "Acción", "Sobre", "Detalle"])
        h = self.t.horizontalHeader()
        h.setStretchLastSection(False)
        h.setSectionResizeMode(5, QHeaderView.Stretch)
        for col, ancho in ((0, 60), (1, 130), (2, 110), (3, 200), (4, 110)):
            h.setSectionResizeMode(col, QHeaderView.Fixed)
            self.t.setColumnWidth(col, ancho)
        self.t.itemDoubleClicked.connect(lambda _i: self.detalle())
        v.addWidget(self.t, 1)
        self.lbl = QLabel()
        v.addWidget(self.lbl)
        bb = QHBoxLayout()
        for texto, fn in (("Ver antes / después…", self.detalle), ("Verificar integridad", self.verificar), ("Exportar…", self.exportar)):
            btn = QPushButton(texto)
            btn.clicked.connect(fn)
            bb.addWidget(btn)
        bb.addStretch(1)
        v.addLayout(bb)

    def _filtros(self) -> dict:
        dias = self.c_periodo.currentData()
        return dict(usuario=self.c_usuario.currentData() or "", accion=self.ed_accion.text().strip(),
                    desde="" if dias is None else (date.today() - timedelta(days=dias)).isoformat())

    @seguro
    def refrescar(self) -> None:
        if self.app.usuarios.requiere_login and not (self.app.sesion and self.app.sesion.es_root):
            return
        actual = self.c_usuario.currentData()
        self.c_usuario.blockSignals(True)
        self.c_usuario.clear()
        self.c_usuario.addItem("(todos)", "")
        for u in self.app.auditoria.usuarios_registrados():
            self.c_usuario.addItem(u, u)
        self.c_usuario.setCurrentIndex(max(self.c_usuario.findData(actual), 0))
        self.c_usuario.blockSignals(False)
        self.filas = self.app.auditoria.listar(limite=500, **self._filtros())
        self.t.setRowCount(len(self.filas))
        for i, f in enumerate(self.filas):
            alerta = f["accion"].startswith("auth.login_") or f["accion"].endswith(("forzar", "deshacer_corte"))
            celdas = [celda(f["id"], dato=f["id"]), celda(a_local(f["fecha_utc"])), celda(f["usuario"]), celda(f["accion"]),
                      celda(f["entidad_id"]), celda(f["detalle"])]
            for c in celdas:
                if alerta:
                    pintar(c, "aviso")
            for j, c in enumerate(celdas):
                self.t.setItem(i, j, c)
        self.lbl.setText(f"{len(self.filas)} registro(s) (máximo 500; lo más reciente primero). "
                         "Amarillo = intentos de acceso fallidos o acciones delicadas.")

    @seguro
    def detalle(self) -> None:
        fila = fila_seleccionada(self.t)
        if fila is None:
            return avisar(self, "Selecciona un registro.")
        DialogoDetalle(self, self.filas[fila]).exec()

    @seguro
    def verificar(self) -> None:
        ok, mala, n = self.app.auditoria.verificar()
        if ok:
            avisar(self, f"La auditoría está íntegra ({n} registros revisados).", "Verificación")
        else:
            avisar(self, f"¡ATENCIÓN! La auditoría fue alterada. El primer registro que no cuadra es el {mala} (de {n} revisados).",
                   "Verificación", icono=QMessageBox.Warning)

    @seguro
    def exportar(self) -> None:
        ruta, _ = QFileDialog.getSaveFileName(self, "Exportar auditoría", str(self.app.rutas.salidas / f"auditoria_{date.today():%Y%m%d}.xlsx"),
                                              "Excel (*.xlsx);;CSV (*.csv);;JSON (*.json)")
        if ruta:
            n = self.app.auditoria.exportar(ruta, **self._filtros())
            if confirmar(self, f"{n} registros exportados. ¿Abrir el archivo?"):
                abrir_ruta(ruta)
