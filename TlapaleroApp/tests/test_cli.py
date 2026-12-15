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
