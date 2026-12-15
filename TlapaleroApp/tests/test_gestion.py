import json

import pytest

from tlapalero.app import Aplicacion
from tlapalero.core.gestion import ErrorGestion


def test_primer_arranque_importa_del_prototipo(app):
    assert app.catalogo.DIC_CATEGORIA["3"] == "PVCS"
    assert app.precios.get("0000") == 1080.0


def test_lo_creado_sigue_existiendo_al_reabrir(datos):
    a = Aplicacion.abrir(datos)
    g = a.gestion
    mat = g.crear_material("TST", "MATERIAL DE PRUEBA", medidas=["0", "1"], subtipos=["00"])
    sub = g.crear_subtipo("NUEVO", "PRODUCTO NUEVO", medidas=["0"], materiales=[mat])
    codigo_ok = f"{mat}{sub}0"
    g.evitar_codigo(f"{mat}000")
    a.servicio_precios.establecer(codigo_ok, 77.5)
    a.cerrar()

    b = Aplicacion.abrir(datos)
    assert b.catalogo.DIC_CATEGORIA_MOSTRAR[mat] == "MATERIAL DE PRUEBA"
    assert b.catalogo.DIC_SUBCATEGORIA_MOSTRAR[sub] == "PRODUCTO NUEVO"
    assert f"{mat}000" in b.catalogo.CODIGOS_A_EVITAR
    assert codigo_ok in list(b.catalogo.todos_los_codigos([mat]))
    assert f"{mat}000" not in list(b.catalogo.todos_los_codigos([mat]))
    assert b.precios.get(codigo_ok) == 77.5
    assert b.resumen_inicio == {}                      # no se vuelve a importar el prototipo
    b.cerrar()


def test_crear_usa_casillas_libres(app):
    g = app.gestion
    assert g.siguiente_material_libre() == "G"        # G-Z son casillas marcador en el prototipo
    assert g.siguiente_subtipo_libre() is not None
    with pytest.raises(ErrorGestion, match="ya está en uso"):
        g.crear_material("X", "NO", clave="7")        # 7 = PPR, en uso
    with pytest.raises(ErrorGestion, match="ya está en uso"):
        g.crear_subtipo("X", "NO", clave="00")        # 00 = TRAMO TUBO


def test_error_a_mitad_revierte_todo(app):
    antes = json.dumps(app.config, sort_keys=True)
    with pytest.raises(RuntimeError):
        with app.modificar("prueba"):
            app.config["dic_categoria"]["QQ"] = "basura"
            raise RuntimeError("falla")
    assert json.dumps(app.config, sort_keys=True) == antes


def test_validacion_no_deja_cambios_a_medias(app):
    antes = json.dumps(app.config, sort_keys=True)
    with pytest.raises(ErrorGestion):
        app.gestion.crear_material("TST", "X", sistema_medidas="no_existe")
    assert json.dumps(app.config, sort_keys=True) == antes


def test_deshacer_cambio_de_catalogo(app):
    antes = json.dumps(app.config, sort_keys=True)
    app.gestion.crear_material("TST", "TEMPORAL")
    assert json.dumps(app.config, sort_keys=True) != antes
    assert app.deshacer() == "crear material G"
    assert json.dumps(app.config, sort_keys=True) == antes


def test_eliminar_material_limpia_referencias(app):
    g = app.gestion
    g.evitar_codigo("7000")
    resultado = g.eliminar_material("7")
    assert resultado["codigos_a_evitar"] == 1
    for clave in ("dic_categoria", "dic_categoria_mostrar", "restricciones_material",
                  "restricciones_material_subtipo", "titulos_pagina_personalizados"):
        assert "7" not in app.config[clave]
    assert "7" not in app.config["colores"]["materiales"]
    assert not any(c.startswith("7") for c in app.catalogo.todos_los_codigos())


def test_eliminar_subtipo_limpia_referencias(app):
    g = app.gestion
    sub = g.crear_subtipo("TMP", "TEMPORAL", medidas=["0"], materiales=["3"])
    g.set_orden_subtipos([sub, "00"])
    g.eliminar_subtipo(sub)
    assert sub not in app.config["dic_subcategoria"]
    assert sub not in app.config["restricciones_material_subtipo"]["3"]
    assert sub not in app.config["orden_subtipos_personalizado"]
    assert sub not in app.config["restricciones_subtipo"]


def test_eliminar_medida_la_quita_de_los_materiales(app):
    g = app.gestion
    assert "5" in app.config["restricciones_material"]["3"]
    g.eliminar_medida("normal", "5")
    assert "5" not in app.config["restricciones_material"]["3"]
    assert "5" not in app.config["medidas"]["normal"]["numerico"]


def test_no_se_puede_eliminar_el_sistema_normal(app):
    with pytest.raises(ErrorGestion):
        app.gestion.eliminar_sistema_medidas("normal")


def test_colores_validan_rango(app):
    with pytest.raises(ErrorGestion):
        app.gestion.set_color("3", "fondo", [2, 0, 0])
    app.gestion.set_color("3", "fondo", [0.1, 0.2, 0.3])
    assert app.gestion.get_colores("3")["fondo"] == [0.1, 0.2, 0.3]


def test_restricciones_de_medidas_validan_el_sistema(app):
    with pytest.raises(ErrorGestion, match="inexistentes"):
        app.gestion.set_medidas_material("3", ["Z"])


def test_cambio_de_prefijo_se_refleja_en_codigo_numerico(app):
    app.gestion.set_prefijo("9999")
    assert app.catalogo.obtener_codigo_numerico_con_prefijo("0000") == "99990000"
    with pytest.raises(ErrorGestion):
        app.gestion.set_prefijo("abc")


def test_codigos_agregados_crud(app):
    g = app.gestion
    n = len(app.config["codigos_agregados"])
    i = g.agregar_codigo_agregado(material="3", subtipo_despues="00", codigo_barras_venta="123456", descripcion="X")
    assert len(app.config["codigos_agregados"]) == n + 1
    g.editar_codigo_agregado(i, descripcion="Y")
    assert app.config["codigos_agregados"][i]["descripcion"] == "Y"
    g.eliminar_codigo_agregado(i)
    assert len(app.config["codigos_agregados"]) == n


def test_precios_propuesta_y_deshacer(app):
    s = app.servicio_precios
    codigos = s.codigos_alcance("3", "00")
    antes = app.precios.get_muchos(codigos)
    propuesta = s.proponer_porcentaje(codigos, 10)
    assert all(abs(f["nuevo"] - round(f["actual"] * 1.1, 2)) < 0.011 for f in propuesta)
    assert s.aplicar(propuesta, "test") > 0
    assert s.deshacer() == len([f for f in propuesta if f["cambia"]])
    assert app.precios.get_muchos(codigos) == antes


def test_exportar_formato_prototipo_es_cargable(app, tmp_path):
    from tlapalero.storage.migrar import exportar_formato_prototipo
    app.gestion.crear_material("TST", "EXPORT")
    exportar_formato_prototipo(app.config, app.precios, tmp_path / "exp")
    cfg = json.loads((tmp_path / "exp" / "config_data.json").read_text(encoding="utf-8"))
    assert cfg["dic_categoria_mostrar"]["G"] == "EXPORT"
