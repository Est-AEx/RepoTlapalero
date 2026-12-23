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
        "18", "1", "0000", "2", "", "s", "Juan", "efectivo", "s", "", "0",   # vende 2, confirma, factura
        "0"])
    assert "Venta 000001 guardada" in texto and "ALERTA DE INVENTARIO" in texto
    assert app.inventario.existencia("0000") == 4
    assert (app.rutas.salidas / "factura_000001.pdf").exists()


def test_venta_sin_existencia_pregunta_y_respeta_el_no(app):
    app.inventario.registrar("0000", 1)
    sesion(app, ["18", "1", "0000", "3", "", "s", "", "", "n", "", "0", "0"])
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
