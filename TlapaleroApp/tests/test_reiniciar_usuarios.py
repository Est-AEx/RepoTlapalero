"""Recuperación total: borrar todos los usuarios para volver a crear el root."""
import sqlite3

import pytest

from tlapalero.cli.io import Consola
from tlapalero.cli.usuarios import reiniciar_usuarios_consola
from tlapalero.core.usuarios import ErrorAuth

CLAVE = "clave-segura-1"


def consola(*respuestas):
    it = iter(respuestas)
    salida = []
    return Consola(entrada=lambda p: next(it), salida=salida.append), salida


def test_reinicia_todos_los_usuarios_y_se_puede_crear_el_root_de_nuevo(app):
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.crear("ana", "temporal-123")
    app.inventario.registrar("0000", 5, minimo=2)                     # datos del negocio que deben sobrevivir
    app.usuarios.logout()
    io, salida = consola("BORRAR USUARIOS")
    assert reiniciar_usuarios_consola(app, io) == 0
    assert not app.usuarios.requiere_login                          # sin usuarios: vuelve a funcionar sin login
    assert app.negocio.uno("SELECT COUNT(*) n FROM usuarios")["n"] == 0
    assert app.negocio.uno("SELECT existencia FROM inventario WHERE codigo='0000'")["existencia"] == 5
    s = app.usuarios.crear_root("dueno", "otra-clave-nueva-9")      # se puede crear el root otra vez
    assert s.es_root
    app.usuarios.logout()
    with pytest.raises(ErrorAuth):
        app.usuarios.login("dueno", CLAVE)                          # la contraseña vieja ya no sirve
    assert app.usuarios.login("dueno", "otra-clave-nueva-9")


def test_deja_copia_y_anota_en_la_auditoria_que_sigue_integra(app):
    app.usuarios.crear_root("dueno", CLAVE)
    io, _ = consola("BORRAR USUARIOS")
    assert reiniciar_usuarios_consola(app, io) == 0
    copias = list(app.rutas.respaldos.glob("negocio-antes-de-reiniciar-usuarios-*.db"))
    assert len(copias) == 1
    antes = sqlite3.connect(copias[0])
    try:
        assert antes.execute("SELECT usuario FROM usuarios").fetchall() == [("dueno",)]
    finally:
        antes.close()
    fila = app.negocio.uno("SELECT usuario, detalle FROM auditoria WHERE accion='auth.reiniciar_usuarios'")
    assert fila["usuario"] == "(consola local)" and "dueno" in fila["detalle"]
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.login("dueno", CLAVE)
    assert app.auditoria.verificar()[0]


def test_exige_la_frase_exacta_y_no_hace_nada_si_no(app):
    app.usuarios.crear_root("dueno", CLAVE)
    for texto in ("no", "borrar usuarios", ""):
        io, _ = consola(texto)
        assert reiniciar_usuarios_consola(app, io) == 1
    assert app.negocio.uno("SELECT COUNT(*) n FROM usuarios")["n"] == 1
    assert not list(app.rutas.respaldos.glob("negocio-antes-*"))


def test_sin_usuarios_no_hay_nada_que_reiniciar(app):
    io, _ = consola("BORRAR USUARIOS")
    assert reiniciar_usuarios_consola(app, io) == 1
    with pytest.raises(ErrorAuth):
        app.usuarios.reiniciar_todos_local()
