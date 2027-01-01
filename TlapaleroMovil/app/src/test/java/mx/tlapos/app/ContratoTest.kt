package mx.tlapos.app

import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.jsonObject
import mx.tlapos.app.data.*
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertTrue
import org.junit.Test

/** Cada archivo de `contrato/` es una respuesta REAL del servidor (tools/generar_contrato.py): si el servidor cambia, esto se rompe aquí y no en el teléfono. */
class ContratoTest {
    private fun cuerpo(nombre: String): Pair<Int, JsonElement> {
        val txt = javaClass.getResource("/contrato/$nombre.json")!!.readText()
        val o = JsonTlap.parseToJsonElement(txt).jsonObject
        return o["status"].toString().toInt() to o["cuerpo"]!!
    }
    private fun <T> leer(nombre: String, s: KSerializer<T>): T = JsonTlap.decodeFromJsonElement(s, cuerpo(nombre).second)

    @Test fun sesion() {
        val s = leer("login", SesionInfo.serializer())
        assertTrue(s.token.isNotEmpty()); assertTrue(s.esRoot); assertEquals("local", s.origen); assertTrue(s.puedeVender)
        assertEquals("dueno", leer("yo", SesionInfo.serializer()).usuario)
        assertEquals(401, cuerpo("login_mal").first)
    }

    @Test fun catalogo() {
        assertTrue(leer("materiales", ListSerializer(Material.serializer())).isNotEmpty())
        assertTrue(leer("subtipos", ListSerializer(Subtipo.serializer())).isNotEmpty())
        assertTrue(leer("medidas", ListSerializer(Medida.serializer())).isNotEmpty())
        val p = leer("productos", PaginaProductos.serializer())
        assertTrue(p.total > 0 && p.filas.isNotEmpty())
        val prod = leer("producto", Producto.serializer())
        assertNotNull(prod.sat); assertTrue(prod.codigo.isNotEmpty())
        assertTrue(leer("buscar_texto", Busqueda.serializer()).coincidencias.isNotEmpty())
        assertEquals("interno", leer("buscar_interno", Busqueda.serializer()).tipo)
        assertTrue(leer("buscar_invalido", Busqueda.serializer()).mensaje.isNotEmpty())
        assertTrue(leer("resolver", Resolucion.serializer()).reconocido)
    }

    @Test fun precios() {
        assertTrue(leer("precios_propuesta", ListSerializer(PropuestaPrecio.serializer())).isNotEmpty())
        assertTrue(leer("precios_aplicar", ResultadoPrecios.serializer()).cambiados >= 0)
        assertTrue(leer("precio_fijar", LotePrecio.serializer()).lote > 0)
    }

    @Test fun ventas() {
        val c = leer("cotizar", Calculo.serializer())
        assertTrue(c.renglones.isNotEmpty()); assertTrue(c.total > 0)
        val v = leer("venta", ResultadoVenta.serializer())
        assertTrue(v.venta.items.isNotEmpty()); assertTrue(v.venta.activa)
        assertEquals("factura", leer("venta_factura", ResultadoVenta.serializer()).venta.tipo)
        assertTrue(leer("ventas_lista", ListSerializer(Venta.serializer())).isNotEmpty())
        assertTrue(leer("venta_detalle", Venta.serializer()).folio > 0)
        assertTrue(leer("ventas_resumen", ResumenVentas.serializer()).ventas > 0)
        assertEquals(400, cuerpo("venta_error").first)
    }

    @Test fun inventario() {
        assertTrue(leer("inventario_lista", ListSerializer(FilaInventario.serializer())).isNotEmpty())
        assertTrue(leer("inventario_alertas", ListSerializer(Alerta.serializer())).isNotEmpty())
        assertTrue(leer("inventario_pedidos", ListSerializer(FilaPedido.serializer())).isNotEmpty())
        assertTrue(leer("inventario_movimientos", ListSerializer(Movimiento.serializer())).isNotEmpty())
        assertNotNull(leer("inventario_control", ResultadoAjuste.serializer()).alerta)
        assertEquals(7, leer("inventario_ajuste", ResultadoAjuste.serializer()).existencia)
        assertTrue(leer("escaneo", Escaneo.serializer()).ok)
        assertEquals("Estante 3", leer("inventario_lista", ListSerializer(FilaInventario.serializer())).first { it.codigo == "0001" }.nota.substringBefore(","))
    }

    @Test fun sugerenciasDeStock() {
        val r = leer("sugerencias", RespuestaSugerencias.serializer())
        assertEquals(0.9, r.ajustes.servicio, 0.0001)
        val s = r.sugerencias.single()
        assertEquals("0001", s.codigo)
        assertTrue(s.cambia && s.minimoSugerido != null && s.granVenta!! > s.minimoSugerido!!)
        assertTrue(s.razon.contains("por semana"))
        assertEquals(listOf("0001"), leer("sugerencias_aceptar", SugerenciasAceptadas.serializer()).aceptadas)
    }

    @Test fun notaRequeridaDelServidorSeEntiendeEnLaApp() {
        val (status, texto) = cuerpo("nota_requerida")
        assertEquals(409, status)
        val srv = okhttp3.mockwebserver.MockWebServer().also { it.start() }
        try {
            srv.enqueue(okhttp3.mockwebserver.MockResponse().setResponseCode(409).setBody(texto.toString()))
            val e = runCatching { kotlinx.coroutines.runBlocking { mx.tlapos.app.data.Api(srv.url("/").toString().trimEnd('/')).controlar("0000", 4, 5, true) } }
                .exceptionOrNull() as mx.tlapos.app.data.NotaRequerida
            assertEquals("0000", e.productos.single().codigo)
        } finally { srv.shutdown() }
    }

    @Test fun pedidosYRecepciones() {
        assertTrue(leer("proveedores_simple", ListSerializer(ProveedorBreve.serializer())).isNotEmpty())
        val l = leer("pedidos_lista", ListSerializer(Orden.serializer()))
        assertTrue(l.isNotEmpty()); assertTrue(l[0].renglones.isNotEmpty())
        assertTrue(leer("pedido_crear", Orden.serializer()).id > 0)
        assertTrue(leer("pedido_detalle", Orden.serializer()).renglones.isNotEmpty())
        val r = leer("recepcion", ResultadoRecepcion.serializer())
        assertTrue(r.recepcionId > 0)
        assertTrue(leer("recordatorios", ListSerializer(Recordatorio.serializer())).all { it.texto.isNotEmpty() })
    }

    @Test fun codigosYCarteras() {
        assertTrue(leer("externos_lista", ListaExternos.serializer()).filas.isNotEmpty())
        assertTrue(leer("externo_nuevo", GtinCreado.serializer()).gtin.isNotEmpty())
        assertTrue(leer("cartera_lista", ListSerializer(Contacto.serializer())).isNotEmpty())
        assertTrue(leer("cartera_uno", Contacto.serializer()).id > 0)
        assertTrue(leer("cartera_crear", IdCreado.serializer()).id > 0)
    }

    @Test fun satFacturacionYAdministracion() {
        assertTrue(leer("sat_catalogos", CatalogosSat.serializer()).regimenes.isNotEmpty())
        assertTrue(leer("sat_resumen", ResumenSat.serializer()).materiales.isNotEmpty())
        assertTrue(leer("sat_clave", ClaveSat.serializer()).claveProdServ.isNotEmpty())
        leer("facturacion_pendiente", PendienteFactura.serializer())
        assertEquals(0.16, leer("negocio", Negocio.serializer()).ivaTasa, 1e-9)
        assertTrue(leer("usuarios", ListSerializer(Usuario.serializer())).isNotEmpty())
        assertTrue(leer("auditoria", Auditoria.serializer()).registros.isNotEmpty())
        assertTrue(leer("auditoria_verificar", Integridad.serializer()).integra)
    }
}
