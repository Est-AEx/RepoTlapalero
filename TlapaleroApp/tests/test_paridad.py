"""El núcleo nuevo debe comportarse igual que el prototipo (datos 'dorados' generados con catfast.py)."""


def test_codigos_validos_iguales_al_prototipo(app, golden):
    nuevos = sorted(app.catalogo.todos_los_codigos())
    assert nuevos == sorted(golden["codigos_validos_con_evitar_aplicado"])


def test_codigos_evitados(app, golden):
    assert sorted(set(app.catalogo.CODIGOS_A_EVITAR) & set(golden["evitados"])) == golden["evitados"]


def test_nombres_claves_y_medidas(app, golden):
    cat = app.catalogo
    for codigo, esperado in golden["nombres"].items():
        assert cat.generar_clave_mostrar(codigo) == esperado["mostrar"], codigo
        assert cat.generar_clave_registro(codigo) == esperado["registro"], codigo
        assert cat.obtener_codigo_numerico_con_prefijo(codigo) == esperado["numerico"], codigo
        assert cat.obtener_medida_legible(codigo[0], codigo[3]) == esperado["medida"], codigo
        assert cat.obtener_sistema_medidas(codigo[0]) == esperado["sistema"], codigo


def test_colores_y_titulos(app, golden):
    for m, esperado in golden["colores_encabezado"].items():
        assert list(app.catalogo.obtener_encabezado_material(m)) == list(esperado)
    for m, esperado in golden["titulos"].items():
        assert app.catalogo.obtener_titulo_pagina(m) == esperado


def test_orden_de_subtipos(app, golden):
    codigos = [c for c in golden["codigos_validos_con_evitar_aplicado"] if c[0] == "3"]
    assert app.catalogo.ordenar_codigos_por_subtipo_personalizado(codigos) == [
        c for c in golden["orden_ejemplo"] if c in codigos]
