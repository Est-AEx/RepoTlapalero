import json

import pytest


def test_agregar_y_total(app):
    c = app.nueva_cotizacion()
    it = c.agregar("0000", 3)
    assert it["precio_unitario"] == 1080.0 and c.total == 3240.0
    with pytest.raises(ValueError):
        c.agregar("ZZZZ", 1)
    with pytest.raises(ValueError):
        c.agregar("0000", 0)


def test_masiva_omite_sin_precio_y_valida_medidas(app):
    c = app.nueva_cotizacion("3")
    medidas = c.parsear_medidas("3", "4-7")
    n = c.agregar_masivo("3", medidas, 2)
    assert n == len(c.items) and all(i["precio_unitario"] > 0 for i in c.items)
    with pytest.raises(ValueError):
        c.parsear_medidas("3", "Z")


def test_json(app, tmp_path):
    c = app.nueva_cotizacion()
    c.agregar("0000", 2)
    datos = json.loads(open(c.a_json(tmp_path / "c.json"), encoding="utf-8").read())
    assert datos["total"] == 2160.0 and datos["total_items"] == 1


def test_pdf_vacio_falla(app, tmp_path):
    with pytest.raises(ValueError):
        app.nueva_cotizacion().a_pdf(tmp_path / "x.pdf")
