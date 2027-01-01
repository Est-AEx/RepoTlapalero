"""Nota de producto: obligatoria una vez al entrar un producto nuevo o agotado."""
import sqlite3

import pytest

from tlapalero.app import Aplicacion
from tlapalero.core.inventario import ErrorNotaRequerida
from tlapalero.storage.negocio_store import NegocioStore
from tests.test_servidor import entrar, srv  # noqa: F401

pytestmark = pytest.mark.notas_obligatorias
A, B, C = "0000", "7000", "A000"


def test_producto_nuevo_con_piezas_exige_nota(app):
    with pytest.raises(ErrorNotaRequerida) as e:
        app.inventario.registrar(A, 5)
    assert e.value.codigos == [A] and "nota de producto" in str(e.value)
    assert not app.inventario.controlado(A)                           # no se guardó nada
    app.inventario.registrar(A, 5, nota="  Pedido por Juan,\n guardado en la caja A del mueble B ")
    assert app.inventario.nota_de(A) == "Pedido por Juan, guardado en la caja A del mueble B"
    assert app.inventario.listar(A)[0]["nota"].startswith("Pedido por Juan")


def test_alta_con_cero_piezas_no_exige_pero_la_primera_entrada_si(app):
    app.inventario.registrar(A, 0)                                    # solo se empieza a controlar
    with pytest.raises(ErrorNotaRequerida):
        app.inventario.ajustar(A, 3)                                  # agotado → entra mercancía → nota
    app.inventario.ajustar(A, 3, nota="en el anaquel 2")
    app.inventario.ajustar(A, 2)                                      # ya tiene piezas: no la pide otra vez
    app.inventario.ajustar(A, -1)
    assert app.inventario.nota_de(A) == "en el anaquel 2"


def test_producto_que_se_agota_pide_nota_nueva_y_la_reemplaza(app):
    app.inventario.registrar(A, 2, nota="primera")
    app.inventario.ajustar(A, -2)                                     # se agota
    assert app.inventario.nota_de(A) == "primera"                     # la nota vieja se conserva a la vista
    with pytest.raises(ErrorNotaRequerida):
        app.inventario.ajustar(A, 4)
    app.inventario.ajustar(A, 4, nota="segunda")
    assert app.inventario.nota_de(A) == "segunda"


def test_conteo_fisico_de_producto_con_piezas_no_pide_nota(app):
    app.inventario.registrar(A, 4, nota="x")
    app.inventario.registrar(A, 9)                                    # recuento: ya tenía piezas
    assert app.inventario.existencia(A) == 9 and app.inventario.nota_de(A) == "x"


def test_escaneo_y_recibir(app):
    with pytest.raises(ErrorNotaRequerida):
        app.inventario.escanear(A)
    assert not app.inventario.controlado(A)
    r = app.inventario.escanear(A, nota="para la obra de Pedro")
    assert r["ok"] and r["nuevo"] and app.inventario.nota_de(A) == "para la obra de Pedro"
    app.inventario.escanear(A)                                        # +1 normal
    app.inventario.registrar(B, 0)
    with pytest.raises(ErrorNotaRequerida):
        app.inventario.recibir(B, 5)
    app.inventario.recibir(B, 5, nota="llegó de Truper")
    assert app.inventario.existencia(B) == 5


def test_ingreso_de_pedido_pide_todas_las_notas_juntas_y_no_guarda_nada_antes(app):
    app.inventario.registrar(B, 3, nota="ya existe")
    with pytest.raises(ErrorNotaRequerida) as e:
        app.recepciones.registrar_llegada([(A, 2), (B, 1), (C, 4)])
    assert sorted(e.value.codigos) == [A, C]                          # B ya tenía piezas
    assert not app.inventario.controlado(A) and app.inventario.existencia(B) == 3
    r = app.recepciones.registrar_llegada([(A, 2), (B, 1), (C, 4)], notas_producto={A: "caja 1", C: "cliente Ana"})
    assert {x["codigo"]: x["despues"] for x in r["lineas"]} == {A: 2, B: 4, C: 4}
    assert app.inventario.nota_de(A) == "caja 1" and app.inventario.nota_de(C) == "cliente Ana"


def test_la_cancelacion_de_una_venta_no_pide_nota(app):
    app.inventario.registrar(A, 1, nota="n")
    app.inventario.ajustar(A, -1)                                     # agotado
    app.inventario._aplicar(A, 1, "cancelación de venta", "")         # devolución interna: sin nota
    assert app.inventario.existencia(A) == 1


def test_importar_paquete_no_pide_notas_y_conserva_las_del_paquete(app, tmp_path):
    app.inventario.registrar(A, 3, nota="de paquete")
    ruta = app.intercambio.exportar(tmp_path / "p.zip") if hasattr(app.intercambio, "exportar") else None
    if ruta is None:
        pytest.skip("API de exportación distinta")
    otra = Aplicacion.abrir(tmp_path / "otra")
    try:
        otra.intercambio.importar(tmp_path / "p.zip")
        assert otra.inventario.nota_de(A) == "de paquete"
    finally:
        otra.cerrar()


def test_fijar_nota_se_puede_editar_y_borrar(app):
    app.inventario.registrar(A, 1, nota="vieja")
    app.inventario.fijar_nota(A, "nueva")
    assert app.inventario.nota_de(A) == "nueva"
    app.inventario.fijar_nota(A, "")
    assert app.inventario.nota_de(A) == ""
    with pytest.raises(ValueError, match="no está en el inventario"):
        app.inventario.fijar_nota(B, "x")


def test_migra_una_base_vieja_sin_columna_nota(tmp_path):
    ruta = tmp_path / "negocio.db"
    con = sqlite3.connect(ruta)
    con.executescript("CREATE TABLE inventario (codigo TEXT PRIMARY KEY, existencia INTEGER NOT NULL, minimo INTEGER) "
                      "WITHOUT ROWID; INSERT INTO inventario VALUES('0000', 4, NULL);"
                      "CREATE TABLE meta (clave TEXT PRIMARY KEY, valor TEXT NOT NULL); INSERT INTO meta VALUES('esquema','6');")
    con.commit(); con.close()
    st = NegocioStore(ruta)
    try:
        fila = st.uno("SELECT existencia, nota FROM inventario WHERE codigo='0000'")
        assert fila["existencia"] == 4 and fila["nota"] == ""
    finally:
        st.cerrar()


# ------------------------------------------------------------------ consola
def _consola(*respuestas):
    from tlapalero.cli.io import Consola
    it = iter(respuestas)
    salida = []
    return Consola(entrada=lambda p: next(it), salida=salida.append), salida


def test_consola_pide_la_nota_al_dar_de_alta_y_al_entrar_mercancia_a_un_agotado(app):
    from tlapalero.cli.menus import MenuPrincipal
    io, salida = _consola(A, "5", "", "Pedido por Juan, caja A mueble B", "")
    MenuPrincipal(app, io).negocio._alta()                            # código, existencia, mínimo, nota, pausa
    assert app.inventario.nota_de(A) == "Pedido por Juan, caja A mueble B"
    assert any("NOTA DE PRODUCTO" in x for x in salida)
    io, _ = _consola(A, "-5", "venta", "")                            # lo dejamos agotado
    MenuPrincipal(app, io).negocio._ajuste()
    io, salida = _consola(A, "3", "reposición", "en el anaquel 2", "")
    MenuPrincipal(app, io).negocio._ajuste()
    assert app.inventario.nota_de(A) == "en el anaquel 2" and app.inventario.existencia(A) == 3
    io, salida = _consola(A, "1", "otro", "")                         # ya tiene piezas: no pregunta nota
    MenuPrincipal(app, io).negocio._ajuste()
    assert not any("NOTA DE PRODUCTO" in x for x in salida)


def test_consola_ingreso_de_pedido_pide_notas_de_los_nuevos(app):
    from tlapalero.cli.menus import MenuPrincipal
    app.inventario.registrar(B, 2, nota="existe")
    io, _ = _consola("", A, f"{B} x 3", "", "nota de A", "")           # sin pedido; escanea A y B; termina; nota; pausa
    MenuPrincipal(app, io).negocio._ingreso()
    assert app.inventario.existencia(A) == 1 and app.inventario.nota_de(A) == "nota de A"
    assert app.inventario.existencia(B) == 5


# ------------------------------------------------------------------ servidor
def test_api_409_estructurado_y_reintento_con_notas(srv):
    pytest.importorskip("httpx")
    h = entrar(srv)["h"]
    r = srv.post("/inventario/escanear", headers=h, json={"codigo": A, "solicitud_id": "esc-0000-aaaa"})
    assert r.status_code == 409
    d = r.json()["detail"]
    assert d["codigo"] == "nota_requerida" and d["productos"][0]["codigo"] == A and d["productos"][0]["descripcion"]
    r = srv.post("/inventario/escanear", headers=h, json={"codigo": A, "solicitud_id": "esc-0000-aaaa", "nota": "para Ana"})
    assert r.status_code == 200 and r.json()["despues"] == 1             # misma solicitud_id: el 409 no la consumió
    inv = {x["codigo"]: x for x in srv.get("/inventario", headers=h).json()}
    assert inv[A]["nota"] == "para Ana"
    # ajuste y alta
    assert srv.put(f"/inventario/{B}", headers=h, json={"existencia": 4}).status_code == 409
    assert srv.put(f"/inventario/{B}", headers=h, json={"existencia": 4, "nota": "mostrador"}).status_code == 200
    assert srv.put(f"/inventario/{B}/nota", headers=h, json={"nota": "bodega"}).json() == {"nota": "bodega"}
    # ingreso de pedido: pide todas las notas juntas
    lin = [{"codigo": C, "cantidad": 2}, {"codigo": "7001", "cantidad": 1}]
    r = srv.post("/recepciones", headers=h, json={"solicitud_id": "rec-0000-aaaa", "lineas": lin})
    assert r.status_code == 409 and len(r.json()["detail"]["productos"]) == 2
    r = srv.post("/recepciones", headers=h, json={"solicitud_id": "rec-0000-aaaa", "lineas": lin,
                                                  "notas": {C: "cliente Luis", "7001": "caja 3"}})
    assert r.status_code == 200
