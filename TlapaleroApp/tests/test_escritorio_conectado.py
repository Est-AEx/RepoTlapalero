"""Escritorio conectado al servidor: el mismo programa, con los datos y las operaciones en el servidor (servidor REAL por red local)."""
import os
import socket
import threading
import time

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("uvicorn")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from tests.test_servidor import CLAVE, CLAVE_ANA                       # noqa: E402
from tlapalero.core.remoto import ErrorServidor, conectar              # noqa: E402
from tlapalero.core.usuarios import ErrorAuth                          # noqa: E402

A = "0000"


@pytest.fixture
def servidor(app):
    """Un servidor de verdad en un puerto libre, con root «dueno» y usuario «ana»."""
    import uvicorn
    from tlapalero.servidor.web import crear_app
    app.usuarios.crear_root("dueno", CLAVE)
    app.usuarios.crear("ana", "temporal-123")
    app.usuarios.logout()
    app.usuarios.login("ana", "temporal-123")
    app.usuarios.cambiar_clave("temporal-123", CLAVE_ANA)
    app.usuarios.logout()
    s = socket.socket(); s.bind(("127.0.0.1", 0)); puerto = s.getsockname()[1]; s.close()
    srv = uvicorn.Server(uvicorn.Config(crear_app(app, intervalo_eventos=0.05), host="127.0.0.1", port=puerto, log_level="error"))
    hilo = threading.Thread(target=srv.run, daemon=True)
    hilo.start()
    for _ in range(200):
        if srv.started:
            break
        time.sleep(0.05)
    assert srv.started
    yield f"http://127.0.0.1:{puerto}", app
    srv.should_exit = True
    hilo.join(5)


@pytest.fixture
def cliente(servidor, tmp_path):
    url, app_srv = servidor
    a = conectar(url, tmp_path / "pc")
    yield a, app_srv
    a.cerrar()


def test_entrar_baja_la_copia_del_catalogo_y_los_precios(cliente):
    a, srv = cliente
    assert a.usuarios.requiere_login and a.sesion is None
    s = a.usuarios.login("dueno", CLAVE)
    assert s.es_root and a.sesion.usuario == "dueno"
    assert a.catalogo.DIC_CATEGORIA == srv.catalogo.DIC_CATEGORIA and a.catalogo.DIC_CATEGORIA
    assert a.precios.contar() == srv.precios.contar()
    assert a.puede_configurar_negocio and a.ventas.datos_negocio()["nombre_programa"] == srv.nombre_programa


def test_clave_mala_y_servidor_apagado_se_explican(servidor, tmp_path):
    url, _ = servidor
    a = conectar(url, tmp_path / "pc")
    with pytest.raises(ErrorAuth):
        a.usuarios.login("dueno", "incorrecta")
    assert a.sesion is None
    b = conectar("http://127.0.0.1:9", tmp_path / "pc2")
    with pytest.raises(ErrorServidor) as e:
        b.usuarios.login("dueno", CLAVE)
    assert "No se pudo conectar" in str(e.value)


def test_las_operaciones_se_ejecutan_en_el_servidor_y_se_leen_como_antes(cliente):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    a.inventario.registrar(A, 7, 2)
    assert srv.inventario.existencia(A) == 7                                   # el cambio ocurrió en el servidor
    filas = a.inventario.listar()
    f = next(x for x in filas if x["codigo"] == A)
    assert f.codigo == A and f["existencia"] == 7                              # se lee como dict y como atributo
    assert a.inventario.minimo_global == srv.inventario.minimo_global          # valor (no función) también
    assert a.inventario.existencia(A) == 7


def test_un_cambio_de_precio_o_catalogo_actualiza_la_copia_y_avisa(cliente):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    avisos = []
    a.suscribir(avisos.append)
    a.servicio_precios.establecer(A, 321.5)
    assert srv.catalogo.obtener_precio(A) == 321.5 and a.catalogo.obtener_precio(A) == 321.5
    assert avisos and "servicio_precios.establecer" in avisos[-1]
    clave = a.gestion.crear_material("ZQ", "Material de prueba")
    assert any(m["clave"] == clave and m["nombre"] == "MATERIAL DE PRUEBA" for m in srv.gestion.listar_materiales())
    assert any(m["clave"] == clave and m["nombre"] == "MATERIAL DE PRUEBA" for m in a.gestion.listar_materiales())
    assert clave in a.catalogo.DIC_CATEGORIA                                    # la copia local ya lo conoce
    a.gestion.eliminar_material(clave)
    assert not any(m["clave"] == clave and m["nombre"] == "MATERIAL DE PRUEBA" for m in srv.gestion.listar_materiales())


def test_los_permisos_son_los_del_servidor(cliente):
    a, srv = cliente
    a.usuarios.login("ana", CLAVE_ANA)
    assert not a.puede_configurar_negocio
    with pytest.raises(ErrorAuth):
        a.usuarios.crear("beto", "clave-larga-123")
    with pytest.raises(ErrorAuth):
        a.ventas.guardar_datos_negocio(nombre="Robado")
    a.usuarios.logout()
    assert a.sesion is None
    with pytest.raises(ErrorAuth):
        a.inventario.listar()


def test_lo_que_aun_no_esta_avisa_en_vez_de_tocar_la_copia(cliente, tmp_path):
    a, _ = cliente
    a.usuarios.login("dueno", CLAVE)
    with pytest.raises(ErrorServidor) as e:
        a.inventario.algo_que_no_existe(1)
    assert "todavía no está disponible" in str(e.value)
    with pytest.raises(ErrorServidor):
        a.clientes.borrar_todo()
    assert not a.puede_deshacer()


def test_logo_del_negocio_sube_y_se_baja_a_la_copia(cliente):
    import io
    from PIL import Image
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    assert a.logo() is None
    b = io.BytesIO(); Image.new("RGBA", (120, 60), (9, 99, 199, 255)).save(b, "PNG")
    a.marca.guardar_logo(b.getvalue())
    assert srv.marca.ruta_logo() and a.logo() and os.path.getsize(a.logo()) > 0
    assert a.marca.version() == srv.marca.version()
    a.marca.quitar_logo()
    assert srv.marca.ruta_logo() is None and a.logo() is None


def test_la_ventana_completa_abre_conectada(cliente, qt_app):
    from tlapalero.gui.main_window import VentanaPrincipal
    a, _ = cliente
    a.usuarios.login("dueno", CLAVE)
    w = VentanaPrincipal(a)
    w.show()
    for _ in range(3):
        qt_app.processEvents()
    for i in range(w.barra.count()):
        w.barra.setCurrentRow(i)                                              # abre cada página
        qt_app.processEvents()
    w.refrescar_todo()
    assert not w.btn_deshacer.isEnabled()
    w.hide()
    w.deleteLater()


@pytest.fixture(scope="module")
def qt_app():
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def test_la_eleccion_de_conexion_se_guarda_y_el_dialogo_la_entiende(qt_app, tmp_path):
    from tlapalero.gui import conexion
    assert conexion.leer(tmp_path) is None
    conexion.guardar(tmp_path, {"modo": "servidor", "servidor": "http://192.168.1.4:8765"})
    assert conexion.leer(tmp_path) == {"modo": "servidor", "servidor": "http://192.168.1.4:8765"}
    conexion.guardar(tmp_path, {"modo": "local"})
    assert conexion.leer(tmp_path) == {"modo": "local"}
    (tmp_path / "conexion.json").write_text("{esto no es json", encoding="utf-8")
    assert conexion.leer(tmp_path) is None
    d = conexion.DialogoConexion(None, {"modo": "servidor", "servidor": "192.168.1.4"})
    assert d.r_srv.isChecked() and d.url.isEnabled()
    assert d.resultado() == {"modo": "servidor", "servidor": "http://192.168.1.4:8765"}
    d.r_local.setChecked(True)
    assert d.resultado() == {"modo": "local"} and not d.url.isEnabled()
    assert conexion.probar("http://127.0.0.1:9").startswith("✗")


def test_probar_reconoce_un_servidor_tlapos(servidor, qt_app):
    from tlapalero.gui import conexion
    url, _ = servidor
    assert conexion.probar(url).startswith("✓")


def test_el_inicio_de_sesion_dice_donde_trabaja_y_deja_cambiar_la_conexion(cliente, qt_app):
    from tlapalero.gui.pages.usuarios import DialogoLogin
    a, _ = cliente
    d = DialogoLogin(None, a)
    assert not d.cambiar_conexion
    d.usuario.setText("dueno"); d.clave.setText(CLAVE)
    d._ok()
    assert d.result() == 1 and a.sesion.es_root
    d2 = DialogoLogin(None, a)
    d2._cambiar()
    assert d2.cambiar_conexion and d2.result() == 0



def _con_precio(srv):
    for c in ("0000", "0001", "0002"):
        if srv.precios.get(c) > 0:
            return c
    raise AssertionError("el catálogo de pruebas no trae precios")


def _poner(srv, cod, cant, minimo=0):
    with srv.como(srv.usuarios.login("dueno", CLAVE)):
        srv.inventario.registrar(cod, cant, minimo)


def _vender(a, cod, cant=1, **kw):
    cot = a.ventas.nueva()
    cot.agregar(cod, cant)
    return a.ventas.confirmar(cot, **kw), cot


def test_vender_desde_el_escritorio_baja_el_inventario_del_servidor(cliente):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    cod = _con_precio(srv)
    _poner(srv, cod, 5, 1)
    v, _ = _vender(a, cod, 2, pago="efectivo")
    assert v.folio >= 1 and v.total > 0 and v.estado == "activa"
    assert srv.ventas.obtener(v.folio).total == v.total                      # la venta vive en el servidor
    assert srv.inventario.existencia(cod) == 3
    assert a.ventas.obtener(v.folio).folio == v.folio


def test_sin_existencia_pregunta_y_el_reintento_no_duplica(cliente):
    from tlapalero.core.ventas import ErrorVenta
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    cod = _con_precio(srv)
    _poner(srv, cod, 1, 0)
    cot = a.ventas.nueva()
    cot.agregar(cod, 3)
    with pytest.raises(ErrorVenta) as e:
        a.ventas.confirmar(cot)
    assert "No alcanza la existencia" in str(e.value)
    v = a.ventas.confirmar(cot, permitir_sin_existencia=True)
    assert srv.inventario.existencia(cod) == -2
    assert len(srv.ventas.listar(incluir_canceladas=False)) == 1 and v.folio


def test_ticket_y_nota_se_guardan_en_esta_computadora(cliente, tmp_path):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    cod = _con_precio(srv)
    _poner(srv, cod, 5, 0)
    v, _ = _vender(a, cod)
    pdf = a.ventas.ticket(v.folio, 80, "pdf", tmp_path / "salida" / "t.pdf")
    assert open(pdf, "rb").read(4) == b"%PDF"
    txt = a.ventas.ticket(v.folio, 58, "txt", tmp_path / "t.txt")
    assert f"{v.folio:06d}" in open(txt, encoding="utf-8").read()
    nota = a.ventas.nota_pdf(v.folio, tmp_path / "n.pdf")
    assert open(nota, "rb").read(4) == b"%PDF"


def test_cancelar_venta_regresa_el_inventario(cliente):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    cod = _con_precio(srv)
    _poner(srv, cod, 5, 0)
    v, _ = _vender(a, cod, 2)
    a.ventas.cancelar(v.folio, "prueba")
    assert srv.inventario.existencia(cod) == 5


def test_exportar_e_importar_pasan_por_el_servidor(cliente, tmp_path):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    n = a.servicio_precios.exportar_csv(tmp_path / "bajada" / "precios.csv")
    assert n == srv.precios.contar() and (tmp_path / "bajada" / "precios.csv").exists()
    r = a.intercambio.exportar(tmp_path / "respaldo.zip")
    assert (tmp_path / "respaldo.zip").exists() and r
    assert a.intercambio.leer_manifiesto(tmp_path / "respaldo.zip")
    with srv.como(srv.usuarios.login("dueno", CLAVE)):
        srv.clientes.crear(nombre="Cliente Uno", telefono="555")
    a.clientes.exportar(tmp_path / "clientes.csv")
    assert "Cliente Uno" in (tmp_path / "clientes.csv").read_text(encoding="utf-8")
    res = a.clientes.importar(tmp_path / "clientes.csv", simular=True)
    assert res.simulado


def test_el_servidor_no_acepta_rutas_ni_operaciones_fuera_de_la_lista(cliente):
    a, _ = cliente
    a.usuarios.login("dueno", CLAVE)
    pedir = a.conexion.cliente.pedir
    with pytest.raises(KeyError):
        pedir("POST", "/rpc/archivo", {"servicio": "gestion", "metodo": "eliminar_material", "nombre": "x.csv"})
    with pytest.raises(ValueError):
        pedir("POST", "/rpc/archivo", {"servicio": "clientes", "metodo": "exportar", "nombre": "x.exe"})
    r = pedir("POST", "/rpc/archivo", {"servicio": "clientes", "metodo": "exportar", "nombre": "../../etc/passwd.csv"})
    assert [f["nombre"] for f in r["archivos"]] == ["passwd.csv"]           # solo el nombre; nunca una carpeta del cliente


def test_sin_sesion_el_archivo_se_rechaza(cliente, tmp_path):
    a, _ = cliente
    with pytest.raises(ErrorAuth):
        a.clientes.exportar(tmp_path / "c.csv")


def _png(color=(200, 30, 30), lado=64):
    import io
    from PIL import Image
    b = io.BytesIO()
    Image.new("RGB", (lado, lado), color).save(b, "PNG")
    return b.getvalue()


def test_fotos_del_servidor_las_sube_el_root_y_las_ven_todos(cliente, tmp_path):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    (tmp_path / "foto.png").write_bytes(_png())
    mat = next(iter(a.catalogo.DIC_CATEGORIA))
    assert a.imagenes.obtener(mat, "ZZ") is None
    ruta = a.imagenes.guardar_imagen(mat, "ZZ", tmp_path / "foto.png")
    carpeta = a.catalogo.DIC_CATEGORIA[mat]
    en_servidor = list((srv.rutas.imagenes / carpeta).glob("*ZZ.*"))
    assert len(en_servidor) == 1 and ruta.exists()                     # quedó en el servidor con el nombre esperado
    assert a.imagenes.obtener(mat, "ZZ")["ruta"]
    a.usuarios.logout()
    a.usuarios.login("ana", CLAVE_ANA)                                  # otro usuario la ve, pero no puede subir
    assert a.imagenes.obtener(mat, "ZZ")["ruta"]
    with pytest.raises(ErrorAuth):
        a.imagenes.guardar_imagen(mat, "ZZ", tmp_path / "foto.png")


def test_foto_agregada_crea_su_carpeta_y_rechaza_basura(cliente, tmp_path):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    (tmp_path / "f.png").write_bytes(_png((10, 10, 200)))
    (tmp_path / "malo.png").write_bytes(b"esto no es una imagen")
    nombre = a.imagenes.guardar_agregada("MATERIAL NUEVO", "tornillo_x", tmp_path / "f.png")
    assert (srv.rutas.imagenes / "AGREGADOS" / "MATERIAL_NUEVO" / nombre).is_file()
    with pytest.raises(ValueError):
        a.imagenes.guardar_agregada("MATERIAL NUEVO", "malo", tmp_path / "malo.png")
    pedir = a.conexion.cliente.pedir
    with pytest.raises((ValueError, KeyError)):
        pedir("GET", "/imagenes/agregada/..%2F..%2Fetc/passwd")
    assert pedir("GET", "/imagenes/indice")["fotos"]


def test_el_servidor_crea_la_estructura_de_carpetas(servidor):
    _, srv = servidor
    base = srv.rutas.imagenes
    for c, carpeta in srv.catalogo.DIC_CATEGORIA.items():
        assert (base / carpeta).is_dir() and (base / "AGREGADOS" / carpeta).is_dir()


def test_catalogo_pdf_se_genera_en_el_servidor_y_baja_al_cliente(cliente, tmp_path):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    mat = next(iter(a.catalogo.DIC_CATEGORIA))
    r = a.conexion.cliente.pedir("POST", "/catalogo/pdf", {"formato": "lista", "materiales": [mat], "mostrar_precios": True}, binario=True)
    assert r[:4] == b"%PDF" and len(r) > 1000
    with pytest.raises(ValueError):
        a.conexion.cliente.pedir("POST", "/catalogo/pdf", {"formato": "inventado"})
    # el escritorio conectado también lo genera con la copia local y las fotos del servidor
    ruta = a.generar_pdf("lista", materiales=[mat], salida=str(tmp_path / "c.pdf"))
    assert ruta.read_bytes()[:4] == b"%PDF"


def test_domicilio_credito_y_pagos_pendientes_desde_el_escritorio(cliente, tmp_path):
    from tlapalero.core.ventas import ErrorCreditoRevision, ErrorVenta
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    cod = _con_precio(srv)
    _poner(srv, cod, 20, 0)
    cid = a.clientes.crear(nombre="Don Luis", telefono="555")
    did = a.clientes.agregar_direccion(cid, "Av. Reforma 100", etiqueta="Obra", lat=19.43, lng=-99.13)
    sid = a.clientes.agregar_subrogado(cid, "Pedro")
    assert a.clientes.ficha(cid)["direcciones"][0]["mapa"].startswith("https://www.google.com/maps")
    cot = a.ventas.nueva()
    cot.agregar(cod, 2)
    with pytest.raises(ErrorVenta, match="no tiene el crédito habilitado"):
        a.ventas.confirmar(cot, cliente_id=cid, estado_pago="pago_posterior", fecha_promesa="2099-01-01")
    a.clientes.cambiar_credito(cid, "a_revision", "por revisar")
    with pytest.raises(ErrorCreditoRevision):
        a.ventas.confirmar(cot, cliente_id=cid, estado_pago="a_cuenta", anticipo=5, fecha_promesa="2099-01-01")
    v = a.ventas.confirmar(cot, cliente_id=cid, entrega="domicilio", direccion_id=did, subrogado_id=sid, estado_pago="a_cuenta",
                           anticipo=5, fecha_promesa="2099-01-01", confirmar_credito=True)
    assert v.subrogado == "Pedro" and v.saldo == round(v.total - 5, 2) and v.entrega == "domicilio"
    txt = open(a.ventas.ticket(v.folio, 80, "txt", tmp_path / "t.txt"), encoding="utf-8").read()
    assert "Subrogado: Pedro" in txt and "SALDO PENDIENTE" in txt
    pend = a.pagos.deudas_clientes()
    assert pend["registros"][0]["folio"] == v.folio and pend["registros"][0]["pagos"][0]["monto"] == 5
    a.ventas.registrar_pago(v.folio, pend["registros"][0]["saldo"])
    assert a.pagos.deudas_clientes()["registros"] == [] and srv.ventas.obtener(v.folio).estado_pago == "pagado"


def test_pedido_a_proveedor_con_pagos_desde_el_escritorio(cliente):
    a, srv = cliente
    a.usuarios.login("dueno", CLAVE)
    cod = _con_precio(srv)
    pid = a.proveedores.crear(nombre="Truper")
    oid = a.recepciones.crear_orden([(cod, 10)], pid)
    a.pagos.fijar_costo(oid, 500, "2099-03-01")
    f = a.pagos.pagar_orden(oid, 200, "transferencia", "anticipo")
    assert f.saldo == 300 and f.estado_pago == "parcial"
    assert a.pagos.resumen()["proveedores_total"] == 300
    # por la API REST (app móvil / web) ven lo mismo
    r = a.conexion.cliente.pedir("GET", "/pagos/pendientes")
    assert r["proveedores"]["total"] == 300 and r["resumen"]["proveedores_total"] == 300
