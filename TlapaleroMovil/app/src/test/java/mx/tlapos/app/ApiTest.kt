package mx.tlapos.app

import kotlinx.coroutines.runBlocking
import kotlinx.serialization.json.jsonArray
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import mx.tlapos.app.data.*
import okhttp3.mockwebserver.MockResponse
import okhttp3.mockwebserver.MockWebServer
import org.junit.After
import org.junit.Assert.*
import org.junit.Before
import org.junit.Test

class ApiTest {
    private lateinit var srv: MockWebServer
    private lateinit var api: Api

    @Before fun antes() { srv = MockWebServer().also { it.start() }; api = Api(srv.url("/").toString().trimEnd('/')) }
    @After fun despues() { try { srv.shutdown() } catch (_: Exception) {} }

    private fun ok(json: String) = srv.enqueue(MockResponse().setResponseCode(200).setHeader("Content-Type", "application/json").setBody(json))
    private fun cuerpo(): kotlinx.serialization.json.JsonObject = JsonTlap.parseToJsonElement(srv.takeRequest().body.readUtf8()).jsonObject

    @Test fun entrarGuardaTokenYLoMandaDespues() = runBlocking {
        ok("""{"token":"abc123","usuario":"ana","rol":"usuario","debe_cambiar_clave":false,"clave_provisional":false,"ultimo_cambio":0,"vigencia_s":3600}""")
        val s = api.entrar("ana", "secreta")
        assertEquals("abc123", api.token); assertEquals("ana", s.usuario)
        assertEquals("secreta", cuerpo()["clave"]!!.jsonPrimitive.content)
        ok("""[]"""); api.alertas()
        assertEquals("Bearer abc123", srv.takeRequest().getHeader("Authorization"))
    }

    @Test fun aceptarSugerenciasManda_codigos_y_confianza() = runBlocking {
        ok("""{"aceptadas":["0001"]}""")
        assertEquals(listOf("0001"), api.aceptarSugerencias(listOf("0001"), "media").aceptadas)
        val r = srv.takeRequest()
        assertEquals("/inventario/sugerencias/aceptar", r.path)
        val j = JsonTlap.parseToJsonElement(r.body.readUtf8()).jsonObject
        assertEquals("0001", j["codigos"]!!.jsonArray[0].jsonPrimitive.content); assertEquals("media", j["solo_confianza"]!!.jsonPrimitive.content)
        ok("""{"aceptadas":[]}"""); api.aceptarSugerencias(null)
        assertFalse(JsonTlap.parseToJsonElement(srv.takeRequest().body.readUtf8()).jsonObject.containsKey("codigos"))
    }

    @Test fun logoDelNegocioSeSubeBajaYQuita() = runBlocking {
        ok("""{"nombre":"Lupita","logo_version":"abc123def456"}""")
        assertEquals("abc123def456", api.subirLogo(byteArrayOf(1, 2, 3)).logoVersion)
        val r = srv.takeRequest()
        assertEquals("PUT", r.method); assertEquals("/negocio/logo", r.path)
        assertTrue(JsonTlap.parseToJsonElement(r.body.readUtf8()).jsonObject["imagen_base64"]!!.jsonPrimitive.content.isNotEmpty())
        srv.enqueue(MockResponse().setResponseCode(200).setHeader("Content-Type", "image/png").setBody(okio.Buffer().write(byteArrayOf(9, 8, 7))))
        assertArrayEquals(byteArrayOf(9, 8, 7), api.logoNegocio())
        assertEquals("GET", srv.takeRequest().method)
        ok("""{"nombre":"Lupita","logo_version":""}""")
        assertEquals("", api.quitarLogo().logoVersion); assertEquals("DELETE", srv.takeRequest().method)
        srv.enqueue(MockResponse().setResponseCode(403).setBody("""{"detail":"Solo el root puede hacerlo"}"""))
        assertEquals(403, (runCatching { api.subirLogo(byteArrayOf(1)) }.exceptionOrNull() as ApiError).status)
    }

    @Test fun errorDeNegocioTraeElMensajeEnEspanol() = runBlocking {
        srv.enqueue(MockResponse().setResponseCode(400).setBody("""{"detail":"Sin existencia suficiente de 0000"}"""))
        val e = runCatching { api.alertas() }.exceptionOrNull() as ApiError
        assertEquals(400, e.status); assertEquals("Sin existencia suficiente de 0000", e.detalle)
    }

    @Test fun errorDeValidacionConListaSeUne() = runBlocking {
        srv.enqueue(MockResponse().setResponseCode(422).setBody("""{"detail":[{"msg":"Field required"},{"msg":"otro"}]}"""))
        val e = runCatching { api.alertas() }.exceptionOrNull() as ApiError
        assertEquals("Field required; otro", e.detalle)
    }

    @Test fun sesionVencidaAvisaYSeSaleDeLaSesion() = runBlocking {
        api.token = "viejo"; var avisado = false; api.alVencer = { avisado = true }
        srv.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"sesión no válida"}"""))
        assertTrue(runCatching { api.alertas() }.exceptionOrNull() is SesionVencida); assertTrue(avisado)
    }

    @Test fun claveIncorrectaNoEsSesionVencida() = runBlocking {
        srv.enqueue(MockResponse().setResponseCode(401).setBody("""{"detail":"Usuario o contraseña incorrectos"}"""))
        val e = runCatching { api.entrar("x", "y") }.exceptionOrNull() as ApiError
        assertEquals(401, e.status)
    }

    @Test fun servidorApagadoEsSinConexion() = runBlocking {
        srv.shutdown()
        assertTrue(runCatching { api.alertas() }.exceptionOrNull() is SinConexion)
    }

    @Test fun ventaMandaLlaveItemsYBanderas() = runBlocking {
        ok("""{"venta":{"folio":1,"total":92.0},"alertas":[],"repetida":false}""")
        api.vender(listOf("0000" to 2, "0001" to 1), "efectivo", "llave-venta-0001", cliente = "Juan", clienteId = 7, factura = true, permitirSinExistencia = true)
        val r = srv.takeRequest(); assertEquals("/ventas", r.path); assertEquals("POST", r.method)
        val b = JsonTlap.parseToJsonElement(r.body.readUtf8()).jsonObject
        assertEquals("llave-venta-0001", b["solicitud_id"]!!.jsonPrimitive.content)
        assertEquals(2, b["items"]!!.jsonArray.size); assertEquals("0000", b["items"]!!.jsonArray[0].jsonObject["codigo"]!!.jsonPrimitive.content)
        assertEquals("true", b["factura"]!!.jsonPrimitive.content); assertEquals("7", b["cliente_id"]!!.jsonPrimitive.content)
        assertEquals("true", b["permitir_sin_existencia"]!!.jsonPrimitive.content)
    }

    @Test fun escaneoYRecepcionLlevanSolicitud() = runBlocking {
        ok("""{"ok":true,"cantidad":1}"""); api.escanear("7501206600016", "lectura-0001")
        assertEquals("lectura-0001", cuerpo()["solicitud_id"]!!.jsonPrimitive.content)
        ok("""{"recepcion_id":1,"orden_id":3,"lineas":[],"alertas":[]}"""); api.registrarLlegada(listOf("0000" to 5), 3, "llegada-0001")
        val b = cuerpo(); assertEquals("3", b["orden_id"]!!.jsonPrimitive.content); assertEquals("llegada-0001", b["solicitud_id"]!!.jsonPrimitive.content)
    }

    @Test fun llavesNuevasSonDistintasYValidas() {
        val a = nuevaSolicitud(); val b = nuevaSolicitud()
        assertNotEquals(a, b); assertTrue(a.length in 8..64 && a.all { it.isLetterOrDigit() || it == '-' })
    }

    @Test fun urlConParametrosOmiteVacios() {
        val u = api.url("/productos", mapOf("texto" to "tubo", "material" to null, "subtipo" to "")).toString()
        assertTrue(u.contains("texto=tubo")); assertFalse(u.contains("material")); assertFalse(u.contains("subtipo"))
    }

    @Test fun direccionDelServidorSeNormaliza() {
        assertEquals("http://192.168.1.5:8000", Store.normalizar(" 192.168.1.5:8000/ "))
        assertEquals("https://x.mx", Store.normalizar("https://x.mx/")); assertEquals("", Store.normalizar("  "))
    }

    @Test fun notaRequeridaSeConvierteEnExcepcionConLosProductos() = runBlocking {
        srv.enqueue(MockResponse().setResponseCode(409).setBody("""{"detail":{"detalle":"Falta la nota","codigo":"nota_requerida","productos":[{"codigo":"A1","descripcion":"Martillo"}]}}"""))
        val e = runCatching { api.ajustar("A1", 3, "alta") }.exceptionOrNull() as NotaRequerida
        assertEquals(listOf("A1"), e.productos.map { it.codigo }); assertEquals("Martillo", e.productos[0].descripcion)
        ok("""{"codigo":"A1","existencia":3}""")
        api.ajustar("A1", 3, "alta", nota = "caja A mueble B")
        srv.takeRequest(); assertEquals("caja A mueble B", cuerpo()["nota"]!!.jsonPrimitive.content)
    }
}
