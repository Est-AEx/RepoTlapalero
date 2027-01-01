import pytest

pymupdf = pytest.importorskip("pymupdf")

from tlapalero.core.ticket import COLUMNAS, lineas_ticket

A, B = "0000", "7000"


def _venta(app, **kw):
    app.ventas.guardar_datos_negocio(nombre="TLAPALERIA OCAMPO", direccion="Av. Reforma 123, Col. Centro, CDMX",
                                     telefono="555 123 4567", iva_tasa=0.16)
    c = app.ventas.nueva()
    c.agregar(A, 2)
    c.agregar(B, 1)
    return app.ventas.confirmar(c, cliente="Juan Pérez", **kw)


@pytest.mark.parametrize("ancho", [58, 80])
def test_ninguna_linea_excede_el_ancho(app, ancho):
    v = _venta(app)
    for texto, _ in lineas_ticket(v, app.ventas.datos_negocio(), ancho):
        assert len(texto) <= COLUMNAS[ancho], texto


@pytest.mark.parametrize("ancho", [58, 80])
def test_contenido_y_total(app, ancho):
    v = _venta(app)
    t = "\n".join(x for x, _ in lineas_ticket(v, app.ventas.datos_negocio(), ancho))
    assert "NOTA DE VENTA" in t and v.folio_texto in t and "Juan Pérez" in t
    assert f"${v.total:,.2f}" in t and "IVA 16% (incl.)" in t and "no valido como factura" in t


@pytest.mark.parametrize("ancho", [58, 80])
def test_pdf_tiene_el_ancho_del_rollo(app, tmp_path, ancho):
    v = _venta(app)
    ruta = app.ventas.ticket(v.folio, ancho, "pdf", tmp_path / "t.pdf")
    pagina = pymupdf.open(ruta)[0]
    assert pagina.rect.width == pytest.approx(ancho * 72 / 25.4, abs=0.5)
    assert f"${v.total:,.2f}" in pagina.get_text()


def test_txt_y_descripcion_larga_se_parte(app, tmp_path):
    v = _venta(app)
    v.items[0]["descripcion"] = "UNA DESCRIPCION MUY LARGA " * 4
    ruta = app.ventas.ticket(v.folio, 58, "txt", tmp_path / "t.txt")
    lineas = open(ruta, encoding="utf-8").read().splitlines()
    assert all(len(l) <= 32 for l in lineas)
    assert app.ventas.ticket(v.folio, None, "txt", tmp_path / "u.txt")        # usa el ancho guardado (80)


def test_ticket_de_factura_y_cancelada(app):
    id_ = app.clientes.crear(nombre="Ana", rfc="PEPJ800101AB3", razon_social="ANA SA", cp_fiscal="06600")
    c = app.ventas.nueva()
    c.agregar(A, 1)
    v = app.ventas.confirmar(c, factura=True, cliente_id=id_)
    t = "\n".join(x for x, _ in lineas_ticket(app.ventas.obtener(v.folio), app.ventas.datos_negocio(), 58))
    assert "FACTURA SOLICITADA" in t and "PEPJ800101AB3" in t
    app.ventas.cancelar(v.folio)
    t = "\n".join(x for x, _ in lineas_ticket(app.ventas.obtener(v.folio), app.ventas.datos_negocio(), 58))
    assert "CANCELADA" in t


def test_ancho_invalido(app):
    v = _venta(app)
    with pytest.raises(ValueError):
        app.ventas.ticket(v.folio, 70)
    with pytest.raises(ValueError):
        app.ventas.guardar_datos_negocio(ticket_ancho=70)


@pytest.mark.parametrize("ancho", [58, 80])
def test_el_logo_sale_hasta_arriba_del_ticket_pdf_y_sin_logo_no_cambia(app, tmp_path, ancho):
    import io
    from PIL import Image
    v = _venta(app)
    sin = pymupdf.open(app.ventas.ticket(v.folio, ancho, "pdf", tmp_path / "sin.pdf"))[0]
    assert not sin.get_images()
    b = io.BytesIO()
    Image.new("RGBA", (400, 160), (200, 30, 30, 255)).save(b, "PNG")
    app.marca.guardar_logo(b.getvalue())
    con = pymupdf.open(app.ventas.ticket(v.folio, ancho, "pdf", tmp_path / "con.pdf"))[0]
    imgs = con.get_images()
    assert len(imgs) == 1
    r = con.get_image_rects(imgs[0][0])[0]
    primer_texto = min(bl[1] for bl in con.get_text("blocks"))
    assert r.y1 <= primer_texto + 3 and r.x0 >= 0 and r.x1 <= con.rect.width      # el logo queda arriba del texto, dentro del rollo
    assert con.rect.height > sin.rect.height
    txt = app.ventas.ticket(v.folio, ancho, "txt", tmp_path / "t.txt")             # el .txt es texto puro: no lleva imagen
    assert open(txt, encoding="utf-8").read().startswith(lineas_ticket(v, app.ventas.datos_negocio(), ancho)[0][0][:10])
