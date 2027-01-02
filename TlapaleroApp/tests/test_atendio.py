"""«Le atendió <usuario>» en el ticket (texto y PDF) y en la nota de venta."""
import sqlite3

from tlapalero.core.ticket import lineas_extra
from tlapalero.storage.negocio_store import NegocioStore

CLAVE = "clave-segura-1"


def vender(app, pago="tarjeta"):
    c = app.ventas.nueva()
    c.agregar("0000", 1)
    return app.ventas.confirmar(c, pago=pago)


def test_la_venta_guarda_quien_la_atendio_y_sale_en_el_ticket_y_la_nota(app, tmp_path):
    app.usuarios.crear_root("dueno", CLAVE)
    v = vender(app)
    assert v.atendio == "dueno" and app.ventas.obtener(v.folio).atendio == "dueno"
    for ancho in (58, 80):
        txt = open(app.ventas.ticket(v.folio, ancho, "txt", tmp_path / f"t{ancho}.txt"), encoding="utf-8").read()
        assert "Le atendio: dueno" in txt, ancho
    assert lineas_extra(app.ventas.obtener(v.folio), acentos=True)[0][0] == "Le atendió: dueno"
    assert open(app.ventas.ticket(v.folio, 80, "pdf", tmp_path / "t.pdf"), "rb").read(4) == b"%PDF"
    assert open(app.ventas.nota_pdf(v.folio, tmp_path / "n.pdf"), "rb").read(4) == b"%PDF"


def test_otro_usuario_queda_como_quien_atendio(app):
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.crear("ana", "clave-de-ana-1")
    app.usuarios.logout()
    app.usuarios.login("ana", "clave-de-ana-1")
    app.usuarios.cambiar_clave("clave-de-ana-1", "otra-clave-de-ana-2")
    assert vender(app).atendio == "ana"


def test_sin_sesion_o_en_ventas_viejas_no_sale_la_linea(app, tmp_path):
    v = vender(app)                                   # sin usuarios ni sesión: no hay a quién nombrar
    assert v.atendio == ""
    txt = open(app.ventas.ticket(v.folio, 80, "txt", tmp_path / "t.txt"), encoding="utf-8").read()
    assert "atendi" not in txt.lower()
    assert lineas_extra(v)[0] == []


def test_migracion_agrega_la_columna_a_una_base_anterior(tmp_path):
    ruta = tmp_path / "negocio.db"
    s = NegocioStore(ruta)
    s.ejecutar("INSERT INTO ventas(fecha, total) VALUES('2026-12-01 10:00:00', 50)")
    s.ejecutar("ALTER TABLE ventas DROP COLUMN atendio")
    s.set_meta("esquema", "10")
    s.cerrar()
    s2 = NegocioStore(ruta)
    assert s2.get_meta("esquema") == "11"
    fila = s2.uno("SELECT atendio FROM ventas")
    assert fila["atendio"] == ""
    s2.cerrar()
