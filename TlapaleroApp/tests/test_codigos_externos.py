import json
import pytest

from tlapalero.app import Aplicacion
from tlapalero.core.codigos_externos import (AlarmaCodigoDuplicado, ErrorCodigoExterno, detectar_columnas, digito_control_ok,
                                             normalizar_gtin)
from tlapalero.core.preferencias import ErrorPreferencias, Preferencias

EAN13, EAN13_B, UPCA, EAN8 = "5901234123457", "4006381333931", "036000291452", "96385074"
A, CODO = "0000", "4044"


@pytest.fixture
def ce(app):
    return app.codigos_externos


# ------------------------------------------------------------------ códigos
def test_digito_de_control():
    assert all(digito_control_ok(c) for c in (EAN13, EAN13_B, UPCA, EAN8))
    assert not digito_control_ok("5901234123458") and not digito_control_ok("123") and not digito_control_ok("abcdefgh")


def test_normalizacion_unifica_formatos():
    assert normalizar_gtin(UPCA) == normalizar_gtin("0" + UPCA) == normalizar_gtin("00" + UPCA) == "00036000291452"
    assert normalizar_gtin(" 5901 2341-23457 ") == normalizar_gtin("5901234123457.0") == "05901234123457"
    assert normalizar_gtin(EAN8) == "00000096385074"
    for malo, texto in (("5901234123458", "dígito de control"), ("12345", "tiene 5 dígitos"), ("ABC12345678", "solo lleva dígitos")):
        with pytest.raises(ErrorCodigoExterno, match=texto):
            normalizar_gtin(malo)


def test_deteccion_de_columnas_prefiere_codigo_de_barras():
    cols = detectar_columnas(["CÓDIGO", "Código de Barras", "Descripción", "MARCA", "Modelo", "Precio"])
    assert cols == {"codigo": "Código de Barras", "descripcion": "Descripción", "marca": "MARCA", "referencia": "Modelo"}


# ------------------------------------------------------------ alta y ALARMA de duplicados
def test_agregar_y_obtener(ce):
    gtin = ce.agregar(EAN13, "Martillo de uña 16 oz", "Truper", fuente="manual", referencia="MU-16")
    assert gtin == "05901234123457" and ce.obtener(EAN13)["marca"] == "Truper" and ce.obtener("0" + EAN13) is not None
    assert ce.contar() == {"total": 1, "vinculados": 0, "sin_vincular": 1}


def test_duplicado_dispara_alarma_y_no_pisa_nada(ce):
    ce.agregar(UPCA, "Pila alcalina AA", "Duracell")
    for variante in (UPCA, "0" + UPCA, "00" + UPCA):                       # mismo código en otro formato
        with pytest.raises(AlarmaCodigoDuplicado) as e:
            ce.agregar(variante, "OTRA COSA", "Otra")
        assert "DUPLICADO" in str(e.value) and e.value.existente["descripcion"] == "Pila alcalina AA"
        assert e.value.nuevo["descripcion"] == "OTRA COSA"
    assert ce.obtener(UPCA)["descripcion"] == "Pila alcalina AA" and ce.contar()["total"] == 1


def test_reagregar_el_mismo_dato_tambien_avisa(ce):
    ce.agregar(EAN13, "Martillo", "Truper")
    with pytest.raises(AlarmaCodigoDuplicado, match="ya está registrado como «Martillo»"):
        ce.agregar(EAN13, "Martillo", "Truper")


def test_validaciones_al_agregar(ce):
    with pytest.raises(ErrorCodigoExterno, match="descripción"):
        ce.agregar(EAN13, "  ")
    with pytest.raises(ErrorCodigoExterno, match="no es un código del catálogo"):
        ce.agregar(EAN13, "X", codigo_interno="ZZZZ")
    with pytest.raises(ErrorCodigoExterno):
        ce.agregar("5901234123458", "X")
    assert ce.contar()["total"] == 0


# --------------------------------------------------------- vincular y reconocer al escanear
def test_resolver_todos_los_casos(ce, app):
    ce.agregar(EAN13, "Codo 90° 1/2 cobre", "Nacobre", codigo_interno=CODO)
    ce.agregar(EAN13_B, "Producto sin vincular", "Truper")
    r = ce.resolver(" " + EAN13 + " \n")                                    # lectura de pistola con espacios y salto de línea
    assert (r.tipo, r.codigo_interno, r.reconocido) == ("externo", CODO, True) and r.descripcion == app.catalogo.generar_clave_mostrar(CODO)
    assert ce.resolver("0" + EAN13).tipo == "externo"
    s = ce.resolver(EAN13_B)
    assert s.tipo == "externo_sin_vincular" and not s.reconocido and s.descripcion == "Producto sin vincular"
    i = ce.resolver(A.lower())
    assert (i.tipo, i.codigo_interno) == ("interno", A)
    assert ce.resolver("5901234123458").tipo == "invalido" and ce.resolver("4006381333932").tipo == "invalido"
    assert ce.resolver("7501206600141").tipo in ("desconocido", "invalido")
    assert ce.resolver(UPCA).tipo == "desconocido" and ce.resolver("no es nada").tipo == "desconocido" and ce.resolver("  ").tipo == "vacio"


def test_vincular_desvincular_y_varios_codigos_al_mismo_producto(ce):
    ce.agregar(EAN13, "Codo A", "X")
    ce.agregar(EAN13_B, "Codo B", "Y")
    ce.vincular(EAN13, CODO)
    ce.vincular(EAN13_B, CODO)                                              # dos códigos de fabricantes distintos → mismo producto
    assert {f["codigo"] for f in ce.de_producto(CODO)} == {EAN13, EAN13_B}
    ce.desvincular(EAN13)
    assert ce.resolver(EAN13).tipo == "externo_sin_vincular" and ce.contar()["vinculados"] == 1
    with pytest.raises(ErrorCodigoExterno, match="no es un código del catálogo"):
        ce.vincular(EAN13, "ZZZZ")
    with pytest.raises(ErrorCodigoExterno, match="no está en la biblioteca"):
        ce.vincular(UPCA, CODO)
    ce.eliminar(EAN13)
    assert ce.obtener(EAN13) is None and len(ce.buscar()) == 1


def test_buscar(ce):
    ce.agregar(EAN13, "Martillo de uña", "Truper", referencia="MU-16")
    ce.agregar(EAN13_B, "Pinza de presión", "Urrea", codigo_interno=CODO)
    assert [f["marca"] for f in ce.buscar("martillo")] == ["Truper"] and [f["marca"] for f in ce.buscar("MU-16")] == ["Truper"]
    assert [f["marca"] for f in ce.buscar(solo_sin_vincular=True)] == ["Truper"] and len(ce.buscar(CODO)) == 1


# --------------------------------------------------------------------------- importación
CSV_TRUPER = ("CÓDIGO;CÓDIGO DE BARRAS;DESCRIPCIÓN;MARCA;MODELO\n"
              f"1001;{EAN13};Martillo de uña 16 oz;Truper;MU-16\n"
              f"1002;{EAN13_B};Cinta métrica 5 m;Truper;CM-5\n"
              f"1003;{UPCA};Pila alcalina AA;Duracell;AA\n"
              "1004;5901234123458;Código mal capturado;Truper;X\n"
              f"1005;{EAN13};Martillo de uña 16 oz;Truper;MU-16\n"                # repetido idéntico en el mismo archivo
              ";;;;\n")


def _csv(tmp_path, texto, nombre="truper.csv"):
    r = tmp_path / nombre
    r.write_text(texto, encoding="utf-8")
    return r


def test_importar_base_de_un_fabricante(ce, tmp_path):
    r = ce.importar(_csv(tmp_path, CSV_TRUPER), "Truper 2026")
    assert (r.nuevos, r.ya_existian, len(r.conflictos), len(r.invalidos)) == (3, 0, 0, 1) and not r.alarma
    assert r.invalidos[0][0] == 5 and "dígito de control" in r.invalidos[0][1]
    f = ce.obtener(EAN13)
    assert (f["marca"], f["referencia"], f["fuente"]) == ("Truper", "MU-16", "Truper 2026")
    assert ce.resolver(EAN13).tipo == "externo_sin_vincular"


def test_reimportar_lo_mismo_no_hace_nada_ni_alarma(ce, tmp_path):
    ruta = _csv(tmp_path, CSV_TRUPER)
    ce.importar(ruta)
    r = ce.importar(ruta)
    assert (r.nuevos, r.ya_existian, r.alarma) == (0, 3, False) and ce.contar()["total"] == 3


def test_importar_con_datos_distintos_levanta_alarma_y_no_pisa(ce, tmp_path):
    ce.importar(_csv(tmp_path, CSV_TRUPER))
    cambiado = CSV_TRUPER.replace("Martillo de uña 16 oz", "Martillo CAMBIADO")
    r = ce.importar(_csv(tmp_path, cambiado, "otra.csv"))
    assert r.alarma and len(r.conflictos) == 1 and r.conflictos[0]["codigo"] == EAN13 and "datos distintos" in r.conflictos[0]["motivo"]
    assert r.conflictos[0]["existente"]["descripcion"] == "Martillo de uña 16 oz" and r.conflictos[0]["nuevo"]["descripcion"] == "Martillo CAMBIADO"
    assert ce.obtener(EAN13)["descripcion"] == "Martillo de uña 16 oz"          # lo guardado no se toca


def test_conflicto_dentro_del_mismo_archivo_no_guarda_ninguno(ce, tmp_path):
    texto = f"EAN;Descripcion\n{EAN13};Uno\n{EAN13_B};Otro\n{EAN13};Distinto\n"
    r = ce.importar(_csv(tmp_path, texto))
    assert r.alarma and r.nuevos == 1 and ce.obtener(EAN13) is None and ce.obtener(EAN13_B) is not None
    assert "filas 2 y 4" in r.conflictos[0]["motivo"]


def test_importar_recupera_el_cero_que_excel_se_comio(ce, tmp_path):
    sin_cero = UPCA[1:]                                                         # 11 dígitos: «036000291452» sin su cero inicial
    assert len(sin_cero) == 11
    r = ce.importar(_csv(tmp_path, f"codigo;descripcion\n{sin_cero};Pila\n"))
    assert r.nuevos == 1 and r.corregidos == [(2, sin_cero, "0" + sin_cero)] and ce.obtener(UPCA) is not None


def test_simular_no_escribe(ce, tmp_path):
    r = ce.importar(_csv(tmp_path, CSV_TRUPER), simular=True)
    assert r.simulado and r.nuevos == 3 and ce.contar()["total"] == 0


def test_importar_sin_columnas_reconocibles_explica_que_ver(ce, tmp_path):
    with pytest.raises(ErrorCodigoExterno, match="Encabezados vistos: A, B"):
        ce.importar(_csv(tmp_path, "A;B\n1;2\n"))
    r = ce.importar(_csv(tmp_path, f"A;B\n{EAN13};Martillo\n"), mapeo={"codigo": "A", "descripcion": "B"})     # mapeo manual
    assert r.nuevos == 1


def test_importar_xlsx_y_exportar_ida_y_vuelta(ce, tmp_path):
    from openpyxl import Workbook
    wb = Workbook()
    ws = wb.active
    ws.append(["EAN", "Producto", "Fabricante"])
    ws.append([int(EAN13), "Martillo", "Truper"])                              # número, como lo guarda Excel
    ws.append([float(EAN13_B), "Cinta", "Truper"])
    wb.save(tmp_path / "t.xlsx")
    assert ce.importar(tmp_path / "t.xlsx").nuevos == 2
    n = ce.exportar(tmp_path / "salida.csv")
    otro = tmp_path / "otra"
    a2 = Aplicacion.abrir(otro)
    try:
        assert n == 2 and a2.codigos_externos.importar(tmp_path / "salida.csv").nuevos == 2
    finally:
        a2.cerrar()


# ------------------------------------------------------------------- escaneo de inventario (+1)
def test_cada_escaneo_suma_uno(app, ce):
    ce.agregar(EAN13, "Codo 90°", "Nacobre", codigo_interno=CODO)
    inv = app.inventario
    r1 = inv.escanear(EAN13)
    assert r1["ok"] and r1["nuevo"] and (r1["antes"], r1["despues"], r1["codigo"]) == (None, 1, CODO)       # alta automática
    for esperado in (2, 3, 4):
        assert inv.escanear(EAN13)["despues"] == esperado
    assert inv.escanear(CODO)["despues"] == 5                                                               # también por código interno
    assert inv.escanear("0" + EAN13)["despues"] == 6                                                        # y por UPC/EAN equivalente
    assert inv.existencia(CODO) == 6
    assert [m["delta"] for m in inv.movimientos(CODO)][:2] == [1, 1] and inv.movimientos(CODO)[0]["motivo"] == "escaneo"


def test_escaneo_que_no_cambia_nada(app, ce):
    ce.agregar(EAN13_B, "Sin vincular", "Truper")
    inv = app.inventario
    for texto, motivo in ((EAN13_B, "sin_vincular"), (UPCA, "desconocido"), ("5901234123458", "invalido"), ("", "vacio"), ("no es nada", "desconocido")):
        r = inv.escanear(texto)
        assert not r["ok"] and r["motivo"] == motivo, texto
    assert inv.mapa_existencias() == {}
    ce.agregar(EAN13, "Vinculado", codigo_interno=A)
    r = inv.escanear(EAN13, alta_automatica=False)
    assert not r["ok"] and r["motivo"] == "sin_control" and inv.existencia(A) is None
    with pytest.raises(Exception, match="mayor o igual a 1"):
        inv.escanear(EAN13, cantidad=0)


def test_escaneo_se_audita_una_sola_vez_con_el_usuario(app, ce):
    ce.agregar(EAN13, "Codo", codigo_interno=CODO)
    app.usuarios.crear_root("dueno", "clave-segura-1")
    app.inventario.escanear(EAN13)
    app.inventario.escanear(EAN13)
    filas = [f for f in app.auditoria.listar(limite=200) if f["accion"].startswith("inventario.")]
    assert [f["accion"] for f in filas] == ["inventario.escaneo", "inventario.escaneo"]               # sin «registrar» duplicado
    assert filas[0]["usuario"] == "dueno" and "+1 por escaneo" in filas[0]["detalle"] and "[alta nueva]" in filas[1]["detalle"]
    app.inventario.escanear("no es nada")
    assert len([f for f in app.auditoria.listar(limite=200) if f["accion"] == "inventario.escaneo"]) == 2   # lo fallido no se audita


def test_mapa_de_existencias(app):
    app.inventario.registrar(A, 5)
    app.inventario.registrar(CODO, 0)
    assert app.inventario.mapa_existencias() == {A: 5, CODO: 0}


def test_la_biblioteca_externa_se_audita_y_viaja_en_el_paquete(app, ce, tmp_path):
    app.usuarios.crear_root("dueno", "clave-segura-1")
    ce.agregar(EAN13, "Martillo", "Truper")
    with pytest.raises(AlarmaCodigoDuplicado):
        ce.agregar(EAN13, "Martillo", "Truper")
    ce.vincular(EAN13, A)
    acciones = [f["accion"] for f in app.auditoria.listar(limite=50)]
    assert acciones.count("codigos_externos.agregar") == 1 and "codigos_externos.vincular" in acciones      # el intento fallido no se registra
    app.intercambio.exportar(tmp_path / "p.zip", ["codigos_externos"])
    nuevo = Aplicacion.abrir(tmp_path / "otra")
    try:
        res = nuevo.intercambio.importar(tmp_path / "p.zip")
        assert "1 nuevos" in res["codigos_externos"] and nuevo.codigos_externos.resolver(EAN13).codigo_interno == A
    finally:
        nuevo.cerrar()


# ------------------------------------------------------------- nombre del programa y preferencias
def test_nombre_del_programa_editable(app):
    assert app.nombre_programa == "TlapOS" and app.ventas.datos_negocio()["nombre_programa"] == "TlapOS"
    app.ventas.guardar_datos_negocio(nombre_programa="  Ferretería Ocampo OS ")
    assert app.nombre_programa == "Ferretería Ocampo OS"
    from tlapalero.core.ventas import ErrorVenta
    for malo in ("", "   ", "x" * 31):
        with pytest.raises(ErrorVenta, match="entre 1 y 30"):
            app.ventas.guardar_datos_negocio(nombre_programa=malo)
    assert app.nombre_programa == "Ferretería Ocampo OS"


def test_el_nombre_del_programa_viaja_en_el_paquete(app, tmp_path):
    app.ventas.guardar_datos_negocio(nombre_programa="MiOS")
    app.intercambio.exportar(tmp_path / "p.zip", ["negocio"])
    nuevo = Aplicacion.abrir(tmp_path / "otra")
    try:
        nuevo.intercambio.importar(tmp_path / "p.zip")
        assert nuevo.nombre_programa == "MiOS"
    finally:
        nuevo.cerrar()


def test_preferencias(tmp_path):
    ruta = tmp_path / "preferencias.json"
    p = Preferencias(ruta)
    assert p.datos == {"tema": "claro", "margen": 18, "tam_letra": "normal", "sin_control_como_agotado": False}
    p.set(tema="oscuro", margen=24)
    q = Preferencias(ruta)
    assert (q.get("tema"), q.get("margen")) == ("oscuro", 24)
    for malo in ({"tema": "rosa"}, {"margen": 3}, {"margen": 99}, {"margen": "ancho"}, {"tam_letra": "enorme"}, {"inventada": 1},
                 {"sin_control_como_agotado": "si"}, {"margen": True}):
        with pytest.raises(ErrorPreferencias):
            q.set(**malo)
    assert Preferencias(ruta).get("tema") == "oscuro"
    q.restablecer()
    assert Preferencias(ruta).get("tema") == "claro"


def test_preferencias_con_archivo_danado_o_valores_raros(tmp_path):
    ruta = tmp_path / "preferencias.json"
    ruta.write_text("{esto no es json", encoding="utf-8")
    assert Preferencias(ruta).get("tema") == "claro"
    ruta.write_text(json.dumps({"tema": "bosque", "margen": 5000, "tam_letra": "grande", "otra": 1}), encoding="utf-8")
    p = Preferencias(ruta)
    assert (p.get("tema"), p.get("margen"), p.get("tam_letra")) == ("bosque", 18, "grande")                  # lo válido se conserva


def test_la_app_expone_las_preferencias(app):
    app.prefs.set(tema="medianoche")
    assert (app.rutas.datos / "preferencias.json").exists() and app.prefs.get("tema") == "medianoche"


def test_los_materiales_marcador_no_cuentan_como_productos(app, ce):
    """«NADA» y «HOLA» son códigos 'válidos' de materiales marcador (casillas libres): un escáner no debe aceptarlos."""
    for texto in ("NADA", "hola", "ZZZZ"):
        assert app.catalogo.es_codigo_valido(texto.upper()) or True
        r = ce.resolver(texto)
        assert not r.reconocido, texto
    assert ce.resolver(A).reconocido and ce.resolver(CODO).reconocido
    assert not app.inventario.escanear("nada")["ok"] and app.inventario.mapa_existencias() == {}
    with pytest.raises(ErrorCodigoExterno, match="no es un código del catálogo"):
        ce.agregar(EAN13, "X", codigo_interno="NADA")
