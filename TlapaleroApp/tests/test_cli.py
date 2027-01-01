from tlapalero.cli.io import Consola
from tlapalero.cli.menus import MenuPrincipal


def sesion(app, respuestas):
    it = iter(respuestas)
    salida = []
    io = Consola(entrada=lambda p: (salida.append(p), next(it))[1], salida=salida.append)
    MenuPrincipal(app, io).ejecutar()
    return "\n".join(map(str, salida))


def test_crear_material_y_editar_precio_desde_consola(app):
    texto = sesion(app, [
        "4", "2", "", "MIPVC", "MI MATERIAL", "", "normal", "", "0",      # crear material en casilla libre
        "8", "2", "0000", "1234.5", "", "0",                               # editar precio
        "0"])
    assert "Material 'G' creado" in texto
    assert app.catalogo.DIC_CATEGORIA_MOSTRAR["G"] == "MI MATERIAL"
    assert app.precios.get("0000") == 1234.5


def test_porcentaje_pide_confirmacion(app):
    antes = app.precios.get("7000")
    sesion(app, ["8", "3", "7", "00", "", "10", "n", "", "0", "0"])        # responde 'n' a aplicar
    assert app.precios.get("7000") == antes
    sesion(app, ["8", "3", "7", "00", "", "10", "s", "", "0", "0"])
    assert app.precios.get("7000") == round(antes * 1.1, 2)


def test_error_de_validacion_no_cierra_la_consola(app):
    texto = sesion(app, ["4", "2", "7", "X", "REPETIDO", "", "normal", "", "0", "0"])   # clave 7 en uso
    assert "ya está en uso" in texto


def test_cotizacion_individual_genera_pdf(app):
    texto = sesion(app, ["2", "1", "0000", "2", "", "", "n", "", "0"])
    assert "PDF:" in texto
    assert (app.rutas.salidas / "cotizacion.pdf").exists()


def test_generar_lista_no_interactivo(app, tmp_path):
    from tlapalero.cli.__main__ import main
    destino = tmp_path / "l.pdf"
    assert main(["--datos", str(app.rutas.datos), "generar", "--formato", "lista", "--materiales", "0",
                 "--salida", str(destino)]) == 0
    assert destino.exists()


# ------------------------------------------------------------ inventario y ventas (menús 17 y 18)
def test_inventario_alta_ajuste_y_pedidos_desde_consola(app):
    texto = sesion(app, [
        "17", "2", "0000", "8", "5", "",                      # alta: existencia 8, mínimo propio 5 (+ pausa)
        "3", "0000", "-4", "merma", "",                       # salida de 4 -> queda 4 (<= 5): alerta
        "6", "",                                              # lista de pedidos
        "0", "0"])
    assert "ALERTA DE INVENTARIO" in texto and "por agotarse" in texto
    assert app.inventario.existencia("0000") == 4
    assert app.inventario.pedidos()[0]["codigo"] == "0000"


def test_venta_desde_consola_descuenta_y_genera_factura(app):
    app.inventario.registrar("0000", 6, minimo=5)
    texto = sesion(app, [
        "18", "1", "0000", "2", "", "s", "n", "Juan", "efectivo", "s", "", "",   # vende 2, sin factura, ticket sí, nota no
        "0", "0"])
    assert "Venta 000001 guardada como PÚBLICO GENERAL" in texto and "ALERTA DE INVENTARIO" in texto
    assert app.inventario.existencia("0000") == 4
    assert (app.rutas.salidas / "ticket_000001_80mm.pdf").exists()


def test_venta_sin_existencia_pregunta_y_respeta_el_no(app):
    app.inventario.registrar("0000", 1)
    sesion(app, ["18", "1", "0000", "3", "", "s", "n", "", "", "n", "", "0", "0"])
    assert app.inventario.existencia("0000") == 1 and app.ventas.listar() == []


def test_cancelar_venta_desde_consola(app):
    app.inventario.registrar("0000", 10)
    c = app.ventas.nueva()
    c.agregar("0000", 3)
    v = app.ventas.confirmar(c)
    sesion(app, ["18", "4", str(v.folio), "s", "error", "", "0", "0"])
    assert app.inventario.existencia("0000") == 10 and not app.ventas.obtener(v.folio).activa


def test_error_en_inventario_no_cierra_la_consola(app):
    texto = sesion(app, ["17", "3", "0000", "", "0", "0"])      # ajustar un producto sin alta
    assert "no está en el inventario" in texto


def test_venta_con_factura_desde_consola(app):
    app.clientes.crear(nombre="Ana López", rfc="LOPA800101AB3", razon_social="ANA LOPEZ", cp_fiscal="06600")
    texto = sesion(app, ["18", "1", "0000", "1", "", "s", "s", "Ana", "1", "", "n", "n", "", "0", "0"])
    v = app.ventas.obtener(1)
    assert v.tipo == "factura" and v.cliente == "Ana López" and "FACTURA" in texto


def test_agregar_cliente_desde_consola(app):
    sesion(app, ["19", "2", "Ana López", "LOPA800101AB3", "ANA LOPEZ", "612", "G03", "06600", "", "", "", "", "", "0", "0"])
    c = app.clientes.listar()[0]
    assert c["rfc"] == "LOPA800101AB3" and c["cp_fiscal"] == "06600"


def test_cliente_con_rfc_malo_no_cierra_la_consola(app):
    texto = sesion(app, ["19", "2", "X", "MAL", "", "", "", "", "", "", "", "", "", "0", "0"])
    assert "RFC con formato inválido" in texto and app.clientes.listar() == []


def test_exportar_corte_de_publico_general_desde_consola(app):
    c = app.ventas.nueva()
    c.agregar("0000", 1)
    app.ventas.confirmar(c)
    texto = sesion(app, ["18", "8", "3", "", "", "json", "", "0", "0", "0"])
    assert "Corte número 1 registrado" in texto and len(app.facturacion.cortes()) == 1


def test_exportar_e_importar_paquete_desde_consola(app, tmp_path):
    app.clientes.crear(nombre="Ana")
    ruta = tmp_path / "p.zip"
    sesion(app, ["21", "1", str(ruta), "", "", "0", "0"])
    assert ruta.exists()
    app.clientes.db.ejecutar("DELETE FROM clientes")
    sesion(app, ["21", "2", str(ruta), "clientes", "s", "", "0", "0"])
    assert [c["nombre"] for c in app.clientes.listar()] == ["Ana"]


# ------------------------------------------------------------------ usuarios y seguridad
CLAVE = "clave-segura-1"


def _con_root(app):
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.logout()


def test_activar_usuarios_desde_la_consola(app):
    texto = sesion(app, ["22", "1", "s", "root", CLAVE, CLAVE, "", "0", "0"])
    assert app.usuarios.requiere_login and app.usuarios.hay_root() and "Usuario root «root» creado" in texto


def test_activar_usuarios_con_claves_distintas_no_crea_nada(app):
    texto = sesion(app, ["22", "1", "s", "root", CLAVE, "otra-clave-99", "", "0", "0"])
    assert not app.usuarios.requiere_login and "no coinciden" in texto


def test_con_usuarios_la_consola_pide_login(app):
    _con_root(app)
    texto = sesion(app, ["dueno", CLAVE, "0"])
    assert "INICIAR SESIÓN" in texto and "Sesión iniciada: dueno (root)" in texto and app.sesion.es_root


def test_login_fallido_muchas_veces_no_abre_el_menu_ni_bloquea(app):
    _con_root(app)
    texto = sesion(app, ["dueno", "mal-1-mal", "dueno", "mal-2-mal", "dueno", "mal-3-mal", "dueno", "mal-4-mal", "dueno", CLAVE, "0"])
    assert "Sesión iniciada: dueno" in texto and "Demasiados intentos" not in texto


def test_enter_vacio_en_el_login_sale(app):
    _con_root(app)
    assert "SISTEMA DE CATÁLOGO" not in sesion(app, [""])


def test_primer_acceso_obliga_a_cambiar_la_clave(app):
    _con_root(app)
    app.usuarios.login("dueno", CLAVE)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    texto = sesion(app, ["ana", "temporal-123", "temporal-123", "ana-clave-nueva", "ana-clave-nueva", "0"])
    assert "elige una nueva" in texto and "Contraseña cambiada" in texto and not app.sesion.debe_cambiar_clave
    app.usuarios.logout()
    assert app.usuarios.login("ana", "ana-clave-nueva")


def test_usuario_normal_no_ve_las_opciones_de_root(app):
    _con_root(app)
    app.usuarios.login("dueno", CLAVE)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    app.usuarios.login("ana", "temporal-123")
    app.usuarios.cambiar_clave("temporal-123", "ana-clave-nueva")
    app.usuarios.logout()
    texto = sesion(app, ["ana", "ana-clave-nueva", "22", "0", "0"])
    assert "Cambiar mi contraseña" in texto and "Ver la auditoría" not in texto and "Usuarios (ver, crear" not in texto


def test_acciones_quedan_a_nombre_de_quien_las_hizo_y_root_las_ve(app):
    _con_root(app)
    app.usuarios.login("dueno", CLAVE)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    app.usuarios.login("ana", "temporal-123")
    app.usuarios.cambiar_clave("temporal-123", "ana-clave-nueva")
    app.usuarios.logout()
    sesion(app, ["ana", "ana-clave-nueva", "17", "2", "0000", "8", "5", "", "0", "0"])        # ana da de alta un producto
    texto = sesion(app, ["dueno", CLAVE, "22", "5", "ana", "inventario", "", "", "", "", "0", "0"])
    assert "inventario.registrar" in texto and "ana" in texto
    assert "íntegra" in sesion(app, ["dueno", CLAVE, "22", "6", "", "0", "0"])


def test_root_crea_usuario_y_restablece_desde_la_consola(app):
    _con_root(app)
    sesion(app, ["dueno", CLAVE, "22", "4", "2", "beto", "temporal-123", "", "0", "0", "0"])
    assert [u["usuario"] for u in _listar_como_root(app)] == ["dueno", "beto"]


def _listar_como_root(app):
    app.usuarios.logout()
    app.usuarios.login("dueno", CLAVE)
    return app.usuarios.listar()


def test_cerrar_sesion_desde_la_consola_termina_el_programa(app):
    _con_root(app)
    texto = sesion(app, ["dueno", CLAVE, "22", "3"])
    assert "Sesión cerrada" in texto and app.sesion is None


def test_venta_en_efectivo_muestra_el_descuento_en_la_consola(app):
    app.ventas.guardar_datos_negocio(iva_tasa=0.16, descuento_efectivo=0.08)
    texto = sesion(app, ["18", "1", "0000", "2", "", "s", "n", "", "efectivo", "n", "n", "", "0", "0"])
    assert "descuento 8%" in texto and "TOTAL A COBRAR $1,987.20" in texto
    assert app.ventas.obtener(1).total == 1987.2
    texto = sesion(app, ["18", "1", "0000", "2", "", "s", "n", "", "tarjeta", "n", "n", "", "0", "0"])
    assert "TOTAL A COBRAR" not in texto and "descuento 8%" not in texto            # con tarjeta no hay descuento
    assert app.ventas.obtener(2).total == 2160.0 and app.ventas.obtener(2).descuento == 0


def test_menu_de_claves_sat_en_la_consola(app):
    texto = sesion(app, ["23", "2", "0000", "", "3", "0", "40141901", "", "", "1", "", "0", "0"])
    assert "40141922" in texto and "Confianza: media (sugerida)" in texto                 # clave sugerida antes del ajuste
    assert app.sat.clave_para("0000")["clave_prod_serv"] == "40141901" and app.sat.clave_para("0000")["origen"] == "material"
    assert "Tu ajuste" in texto and "40141901" in texto.split("Tu ajuste", 1)[1]            # y aparece en el resumen por material
    texto = sesion(app, ["23", "3", "0", "123", "", "", "0", "0"])
    assert "8 dígitos" in texto                                                             # clave inválida: avisa y no cierra


def test_menu_de_codigos_de_fabricantes_con_alarma(app):
    ean = "5901234123457"
    texto = sesion(app, ["24", "3", ean, "Martillo", "Truper", "MU-16", "", "",              # agregar
                         "3", ean, "Otro nombre", "", "", "", "",                              # el MISMO código: alarma
                         "0", "0"])
    assert "Guardado" in texto and "¡ALARMA!" in texto and "DUPLICADO" in texto and "\a" in texto
    assert app.codigos_externos.obtener(ean)["descripcion"] == "Martillo"


def test_escanear_para_el_inventario_desde_la_consola(app):
    ean = "5901234123457"
    app.codigos_externos.agregar(ean, "Codo", "X", codigo_interno="4044")
    texto = sesion(app, ["24", "1", ean, ean, ean, "no es nada", "", "0", "0"])
    assert app.inventario.existencia("4044") == 3 and "[alta nueva]" in texto and "0 → 1" not in texto.split("[alta nueva]")[0][-5:]
    assert "no es un código del catálogo ni un código de barras" in texto


def test_importar_base_de_fabricante_desde_la_consola(app, tmp_path):
    csv = tmp_path / "t.csv"
    csv.write_text("CÓDIGO DE BARRAS;DESCRIPCIÓN;MARCA\n5901234123457;Martillo;Truper\n4006381333931;Cinta;Truper\n", encoding="utf-8")
    texto = sesion(app, ["24", "4", str(csv), "Truper 2026", "s", "", "0", "0"])
    assert "2 nuevos" in texto and app.codigos_externos.contar()["total"] == 2


def test_ingreso_de_pedidos_desde_consola_con_faltante(app):
    app.inventario.registrar("0000", 0, 2)
    app.inventario.registrar("0001", 0, 2)
    oid = app.recepciones.crear_orden([("0000", 4), ("0001", 2)])
    texto = sesion(app, ["17", "10",             # menú inventario → «Ingreso de pedidos»
                         str(oid), "0000", "0000 x 3", "", "",          # llegan 4 de 0000; no llega 0001
                         "0", "0"])
    assert app.inventario.existencia("0000") == 4
    assert "FALTÓ" in texto and "0001" in texto
    assert app.recepciones.orden(oid)["etiqueta"] == "FALTÓ MATERIAL"
