import json
import sqlite3

import pytest

from tlapalero.core.usuarios import ErrorAuth, hashear_clave, verificar_clave

A, B = "0000", "7000"
CLAVE = "clave-segura-1"


def con_root(app):
    app.usuarios.crear_root("dueno", CLAVE)
    return app


def con_usuarios(app):
    con_root(app)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    app.usuarios.login("ana", "temporal-123")
    app.usuarios.cambiar_clave("temporal-123", "ana-clave-nueva")
    return app


def entrar(app, usuario, clave):
    app.usuarios.logout()
    return app.usuarios.login(usuario, clave)


# ------------------------------------------------------------------ contraseñas
def test_hash_de_clave():
    h = hashear_clave("hola-mundo-1")
    assert h.startswith("scrypt$") and "hola-mundo-1" not in h
    assert verificar_clave("hola-mundo-1", h) and not verificar_clave("otra", h)
    assert hashear_clave("hola-mundo-1") != h                       # sal distinta cada vez
    assert not verificar_clave("x", "basura") and not verificar_clave("x", "")


def test_validaciones(app):
    with pytest.raises(ErrorAuth, match="3 a 32"):
        app.usuarios.crear_root("a", CLAVE)
    with pytest.raises(ErrorAuth, match="3 a 32"):
        app.usuarios.crear_root("con espacio", CLAVE)
    with pytest.raises(ErrorAuth, match="al menos 8"):
        app.usuarios.crear_root("dueno", "corta")
    with pytest.raises(ErrorAuth, match="igual al usuario"):
        app.usuarios.crear_root("dueno-dueno", "DUENO-DUENO")
    assert not app.usuarios.requiere_login


# ----------------------------------------------------------------- modo sin usuarios
def test_sin_usuarios_todo_funciona_y_se_audita_sin_sesion(app):
    assert not app.usuarios.requiere_login
    app.inventario.registrar(A, 5)
    fila = app.auditoria.listar()[0]
    assert fila["accion"] == "inventario.registrar" and fila["usuario"] == "(sin sesión)"


# -------------------------------------------------------------------------- root
def test_crear_root_activa_el_modo_multiusuario(app):
    s = app.usuarios.crear_root("Dueno", CLAVE)
    assert s.es_root and app.usuarios.requiere_login and app.usuarios.hay_root()
    with pytest.raises(ErrorAuth, match="Ya hay usuarios"):
        app.usuarios.crear_root("otro", CLAVE)


def test_solo_puede_haber_un_root_incluso_por_sql(app):
    con_root(app)
    with pytest.raises(sqlite3.IntegrityError):
        app.negocio.ejecutar("INSERT INTO usuarios(usuario, clave_hash, rol, creado) VALUES('x','h','root','2026-01-01')")


# -------------------------------------------------------------------------- login
def test_login_correcto_e_incorrecto(app):
    con_root(app)
    app.usuarios.logout()
    assert app.sesion is None
    with pytest.raises(ErrorAuth, match="Usuario o contraseña incorrectos"):
        app.usuarios.login("dueno", "mala-clave")
    with pytest.raises(ErrorAuth, match="Usuario o contraseña incorrectos"):      # mismo mensaje si el usuario no existe
        app.usuarios.login("fantasma", "mala-clave")
    s = app.usuarios.login("DUENO", CLAVE)                                        # no distingue mayúsculas en el usuario
    assert s.usuario == "dueno" and app.sesion is s


def test_bloqueo_tras_cinco_intentos_y_se_libera_con_restablecer(app):
    con_root(app)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    for _ in range(5):
        with pytest.raises(ErrorAuth, match="incorrectos"):
            app.usuarios.login("ana", "mal-mal-mal")
    with pytest.raises(ErrorAuth, match="bloqueada"):
        app.usuarios.login("ana", "temporal-123")                                 # ni con la clave buena
    app.usuarios.login("dueno", CLAVE)
    ana = next(u for u in app.usuarios.listar() if u["usuario"] == "ana")
    app.usuarios.restablecer_clave(ana["id"], "otra-clave-123")
    app.usuarios.logout()
    assert app.usuarios.login("ana", "otra-clave-123").debe_cambiar_clave


def test_un_acierto_reinicia_los_intentos(app):
    con_root(app)
    app.usuarios.logout()
    for _ in range(4):
        with pytest.raises(ErrorAuth):
            app.usuarios.login("dueno", "x" * 9)
    app.usuarios.login("dueno", CLAVE)
    app.usuarios.logout()
    for _ in range(4):
        with pytest.raises(ErrorAuth, match="incorrectos"):
            app.usuarios.login("dueno", "x" * 9)
    app.usuarios.login("dueno", CLAVE)                                            # aún no bloqueado


def test_usuario_desactivado_no_entra(app):
    con_usuarios(app)
    entrar(app, "dueno", CLAVE)
    ana = next(u for u in app.usuarios.listar() if u["usuario"] == "ana")
    app.usuarios.activar(ana["id"], False)
    app.usuarios.logout()
    with pytest.raises(ErrorAuth, match="incorrectos"):
        app.usuarios.login("ana", "ana-clave-nueva")
    with pytest.raises(ErrorAuth):
        app.usuarios.activar(1, False)                                            # (sin sesión) no puede
    app.usuarios.login("dueno", CLAVE)
    with pytest.raises(ErrorAuth, match="root no se puede desactivar"):
        app.usuarios.activar(next(u for u in app.usuarios.listar() if u["rol"] == "root")["id"], False)


# ------------------------------------------------------------ contraseña temporal
def test_usuario_nuevo_debe_cambiar_la_clave_antes_de_trabajar(app):
    con_root(app)
    app.usuarios.crear("ana", "temporal-123")
    s = entrar(app, "ana", "temporal-123")
    assert s.debe_cambiar_clave
    with pytest.raises(ErrorAuth, match="cambiar tu contraseña"):
        app.inventario.registrar(A, 1)
    with pytest.raises(ErrorAuth, match="actual no es correcta"):
        app.usuarios.cambiar_clave("equivocada", "ana-clave-nueva")
    with pytest.raises(ErrorAuth, match="distinta"):
        app.usuarios.cambiar_clave("temporal-123", "temporal-123")
    app.usuarios.cambiar_clave("temporal-123", "ana-clave-nueva")
    app.inventario.registrar(A, 1)                                                # ya puede trabajar


# ----------------------------------------------------------------- permisos
def test_sin_sesion_no_se_puede_modificar_nada(app):
    con_root(app)
    app.usuarios.logout()
    for fn in (lambda: app.inventario.registrar(A, 1), lambda: app.clientes.crear(nombre="X"),
               lambda: app.servicio_precios.establecer(A, 5), lambda: app.gestion.crear_material("TST", "X")):
        with pytest.raises(ErrorAuth, match="Inicia sesión"):
            fn()


def test_usuario_normal_tiene_las_funciones_de_trabajo(app):
    con_usuarios(app)
    app.inventario.registrar(A, 10, minimo=2)
    app.clientes.crear(nombre="Cliente")
    app.proveedores.crear(nombre="Proveedor")
    app.servicio_precios.establecer(B, 99)
    c = app.ventas.nueva()
    c.agregar(A, 1)
    v = app.ventas.confirmar(c)
    app.ventas.cancelar(v.folio)
    app.gestion.crear_material("TST", "PRUEBA")


def test_funciones_solo_root(app, tmp_path):
    con_usuarios(app)
    c = app.ventas.nueva()
    c.agregar(A, 1)
    v = app.ventas.confirmar(c)
    app.facturacion.exportar_publico_general(tmp_path / "pg", "csv", marcar_corte=True)
    app.intercambio.exportar(tmp_path / "p.zip", ["clientes"])
    for fn, texto in ((lambda: app.facturacion.deshacer_corte(1), "root"),
                      (lambda: app.ventas.cancelar(v.folio, "x", forzar=True), "root"),
                      (lambda: app.intercambio.importar(tmp_path / "p.zip", ["clientes"]), "root"),
                      (lambda: app.usuarios.crear("beto", "temporal-123"), "root"),
                      (lambda: app.usuarios.listar(), "root"),
                      (lambda: app.auditoria.listar(), "root"),
                      (lambda: app.auditoria.verificar(), "root")):
        with pytest.raises(ErrorAuth, match=texto):
            fn()
    assert app.intercambio.importar(tmp_path / "p.zip", simular=True)                # simular sí
    entrar(app, "dueno", CLAVE)
    assert app.ventas.cancelar(v.folio, "autorizado", forzar=True).estado == "cancelada"
    assert app.facturacion.deshacer_corte(1) == 1
    assert app.intercambio.importar(tmp_path / "p.zip", ["clientes"])
    assert app.auditoria.listar()


def test_restaurar_respaldo_de_config_es_solo_root(app, tmp_path):
    con_usuarios(app)
    with pytest.raises(ErrorAuth, match="root"):
        app.restaurar_respaldo(tmp_path / "x.json")


# --------------------------------------------------------------- auditoría
def test_la_auditoria_registra_quien_y_que(app):
    con_usuarios(app)
    app.inventario.registrar(A, 10, minimo=3)
    app.inventario.ajustar(A, -4, "merma")
    id_ = app.clientes.crear(nombre="Ana", telefono="1")
    app.clientes.actualizar(id_, telefono="2")
    entrar(app, "dueno", CLAVE)
    filas = {f["accion"]: f for f in app.auditoria.listar(usuario="ana", limite=200)}
    assert {"inventario.registrar", "inventario.ajustar", "clientes.crear", "clientes.actualizar", "auth.login"} <= set(filas)
    aj = filas["inventario.ajustar"]
    assert json.loads(aj["antes"])["existencia"] == 10 and json.loads(aj["despues"])["existencia"] == 6
    up = filas["clientes.actualizar"]
    assert json.loads(up["antes"])["telefono"] == "1" and json.loads(up["despues"])["telefono"] == "2"
    assert all(f["instancia"] for f in filas.values())


def test_venta_y_catalogo_quedan_en_la_auditoria(app):
    con_usuarios(app)
    c = app.ventas.nueva()
    c.agregar(A, 2)
    v = app.ventas.confirmar(c, cliente="Juan")
    app.gestion.crear_material("TST", "PRUEBA")
    entrar(app, "dueno", CLAVE)
    acciones = {f["accion"]: f for f in app.auditoria.listar(usuario="ana")}
    assert acciones["ventas.confirmar"]["entidad_id"] == v.folio_texto
    assert json.loads(acciones["ventas.confirmar"]["despues"])["renglones"] == [[A, 2]]
    assert "config.modificar" in acciones


def test_si_la_operacion_falla_no_se_audita(app):
    con_root(app)
    antes = len(app.auditoria.listar(limite=999))
    with pytest.raises(ValueError):
        app.inventario.registrar("ZZZZ", 1)
    assert len(app.auditoria.listar(limite=999)) == antes


def test_importacion_masiva_deja_un_solo_registro(app, tmp_path):
    con_root(app)
    ruta = tmp_path / "c.csv"
    ruta.write_text("nombre\n" + "\n".join(f"Cliente {i}" for i in range(30)), encoding="utf-8")
    antes = len(app.auditoria.listar(limite=999))
    app.clientes.importar(ruta)
    nuevas = app.auditoria.listar(limite=999)[: len(app.auditoria.listar(limite=999)) - antes]
    assert [f["accion"] for f in nuevas] == ["clientes.importar"] and "30 nuevos" in nuevas[0]["detalle"]
    n = len(app.auditoria.listar(limite=999))
    app.clientes.importar(ruta, simular=True)                                     # simular no registra
    assert len(app.auditoria.listar(limite=999)) == n


def test_si_falla_la_auditoria_se_revierte_el_cambio(app, monkeypatch):
    con_root(app)
    app.inventario.registrar(A, 5)

    def falla(*a, **k):
        raise RuntimeError("disco lleno")
    monkeypatch.setattr(app.auditoria, "registrar", falla)
    with pytest.raises(RuntimeError):
        app.inventario.ajustar(A, 3)
    monkeypatch.undo()
    assert app.inventario.existencia(A) == 5                                       # cambio y auditoría: los dos o ninguno


def test_la_contrasena_nunca_aparece_en_la_auditoria(app):
    con_usuarios(app)
    with pytest.raises(ErrorAuth):
        app.usuarios.login("ana", "intento-con-clave-X")
    entrar(app, "dueno", CLAVE)
    volcado = json.dumps(app.auditoria.listar(limite=999), ensure_ascii=False)
    for secreto in (CLAVE, "temporal-123", "ana-clave-nueva", "intento-con-clave-X", "scrypt$"):
        assert secreto not in volcado


def test_login_fallido_y_bloqueo_quedan_registrados(app):
    con_root(app)
    app.usuarios.logout()
    for _ in range(5):
        with pytest.raises(ErrorAuth):
            app.usuarios.login("dueno", "mal-mal-mal")
    with pytest.raises(ErrorAuth):
        app.usuarios.login("dueno", CLAVE)
    app.negocio.ejecutar("UPDATE usuarios SET bloqueado_hasta=NULL")
    app.usuarios.login("dueno", CLAVE)
    acciones = [f["accion"] for f in app.auditoria.listar(limite=999)]
    assert acciones.count("auth.login_fallido") == 5 and "auth.login_bloqueado" in acciones


# ---------------------------------------------------------- integridad de la cadena
def test_cadena_integra_y_detecta_manipulacion(app):
    con_root(app)
    for i in range(5):
        app.inventario.registrar(A, i + 1)
    ok, mala, n = app.auditoria.verificar()
    assert ok and mala is None and n >= 6

    app.negocio.ejecutar("UPDATE auditoria SET detalle='nada que ver' WHERE id=3")          # alterar una fila
    ok, mala, _ = app.auditoria.verificar()
    assert not ok and mala == 3


def test_detecta_fila_borrada(app):
    con_root(app)
    for i in range(5):
        app.inventario.registrar(A, i + 1)
    app.negocio.ejecutar("DELETE FROM auditoria WHERE id=3")
    ok, mala, _ = app.auditoria.verificar()
    assert not ok and mala == 4


def test_exportar_auditoria(app, tmp_path):
    con_root(app)
    app.inventario.registrar(A, 5)
    n = app.auditoria.exportar(tmp_path / "aud.csv")
    texto = (tmp_path / "aud.csv").read_text(encoding="utf-8-sig")
    assert n >= 2 and "inventario.registrar" in texto and texto.index("usuarios.activar") < texto.index("inventario.registrar")


def test_filtros_de_auditoria(app):
    con_usuarios(app)
    app.inventario.registrar(A, 5)
    entrar(app, "dueno", CLAVE)
    assert {f["usuario"] for f in app.auditoria.listar(accion="inventario")} == {"ana"}
    assert app.auditoria.listar(usuario="nadie") == []
    assert app.auditoria.listar(entidad="usuario")
    assert app.auditoria.listar(desde="2999-01-01") == []
    assert "ana" in app.auditoria.usuarios_registrados()


def test_migracion_marca_el_esquema(app):
    assert app.negocio.get_meta("esquema") == "3"


# ------------------------------------------------------------ recuperación de emergencia
def test_restablecer_root_desde_la_consola_local(app):
    from tlapalero.cli.io import Consola
    from tlapalero.cli.usuarios import restablecer_root_consola
    con_root(app)
    app.usuarios.logout()
    for _ in range(5):
        with pytest.raises(ErrorAuth):
            app.usuarios.login("dueno", "olvidada-123")                       # queda bloqueado
    respuestas = iter(["RESTABLECER", "temporal-nueva-1", "temporal-nueva-1"])
    salida = []
    assert restablecer_root_consola(app, Consola(entrada=lambda p: next(respuestas), salida=salida.append)) == 0
    s = app.usuarios.login("dueno", "temporal-nueva-1")                       # el bloqueo también se quitó
    assert s.es_root and s.debe_cambiar_clave
    with pytest.raises(ErrorAuth, match="cambiar tu contraseña"):
        app.inventario.registrar(A, 1)
    app.usuarios.cambiar_clave("temporal-nueva-1", "definitiva-clave-1")
    fila = next(f for f in app.auditoria.listar() if f["accion"] == "auth.restablecer_root_local")
    assert fila["usuario"] == "(consola local)"


def test_restablecer_root_requiere_la_palabra_y_claves_iguales(app):
    from tlapalero.cli.io import Consola
    from tlapalero.cli.usuarios import restablecer_root_consola
    con_root(app)
    for respuestas in (["no"], ["RESTABLECER", "temporal-nueva-1", "distinta-clave-9"]):
        it = iter(respuestas)
        assert restablecer_root_consola(app, Consola(entrada=lambda p: next(it), salida=lambda t: None)) == 1
    assert app.usuarios.login("dueno", CLAVE)                                  # la contraseña original sigue valiendo


def test_restablecer_root_sin_usuarios(app):
    from tlapalero.cli.io import Consola
    from tlapalero.cli.usuarios import restablecer_root_consola
    assert restablecer_root_consola(app, Consola(entrada=lambda p: "", salida=lambda t: None)) == 1
