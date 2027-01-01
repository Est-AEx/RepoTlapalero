package mx.tlapos.app.data

import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import kotlinx.serialization.KSerializer
import kotlinx.serialization.builtins.ListSerializer
import kotlinx.serialization.serializer
import kotlinx.serialization.encodeToString
import kotlinx.serialization.json.Json
import kotlinx.serialization.json.JsonArray
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.JsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.contentOrNull
import kotlinx.serialization.json.jsonObject
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.put
import kotlinx.serialization.json.putJsonArray
import kotlinx.serialization.json.add
import okhttp3.HttpUrl.Companion.toHttpUrl
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import java.io.IOException
import java.util.UUID
import java.util.concurrent.TimeUnit

/** El servidor respondió con un error de negocio (400, 403, 404…). ``detalle`` ya viene en español para mostrarlo tal cual. */
class ApiError(val status: Int, val detalle: String) : Exception(detalle)

/** Falta la nota de producto de uno o más productos que entran al inventario nuevos o agotados (el servidor respondió 409). */
class NotaRequerida(val productos: List<ProductoNota>, detalle: String) : Exception(detalle)

@kotlinx.serialization.Serializable
data class ProductoNota(val codigo: String, val descripcion: String = "")

/** No se pudo hablar con el servidor (red caída, VPN apagada, servidor apagado). */
class SinConexion(causa: Throwable? = null) : Exception("Sin conexión con el servidor", causa)

/** El token ya no vale (el servidor se reinició o pasó la vigencia): hay que iniciar sesión otra vez. */
class SesionVencida : Exception("Tu sesión venció: inicia sesión de nuevo")

val JsonTlap = Json { ignoreUnknownKeys = true; coerceInputValues = true; encodeDefaults = true; explicitNulls = false }

fun nuevaSolicitud(): String = UUID.randomUUID().toString()

class Api(
    var base: String,
    var token: String? = null,
    private val http: OkHttpClient = OkHttpClient.Builder().connectTimeout(8, TimeUnit.SECONDS).readTimeout(40, TimeUnit.SECONDS)
        .writeTimeout(20, TimeUnit.SECONDS).build(),
) {
    var alVencer: () -> Unit = {}
    private val JSON = "application/json; charset=utf-8".toMediaType()

    fun url(ruta: String, params: Map<String, Any?> = emptyMap()) = (base.trimEnd('/') + ruta).toHttpUrl().newBuilder().apply {
        params.forEach { (k, v) -> if (v != null && v.toString().isNotEmpty()) addQueryParameter(k, v.toString()) }
    }.build()

    private fun notaRequeridaDe(cuerpo: String): NotaRequerida? = try {
        val d = JsonTlap.parseToJsonElement(cuerpo).jsonObject["detail"] as? JsonObject
        if (d?.get("codigo")?.jsonPrimitive?.contentOrNull == "nota_requerida")
            NotaRequerida(JsonTlap.decodeFromJsonElement(kotlinx.serialization.builtins.ListSerializer(ProductoNota.serializer()), d["productos"]!!),
                d["detalle"]?.jsonPrimitive?.contentOrNull ?: "Falta la nota de producto")
        else null
    } catch (e: Exception) { null }

    private fun mensajeDe(cuerpo: String, status: Int): String = try {
        val d = JsonTlap.parseToJsonElement(cuerpo).jsonObject["detail"]
        when (d) {
            is JsonObject -> d["detalle"]?.jsonPrimitive?.contentOrNull ?: "Error $status"
            is JsonPrimitive -> d.contentOrNull ?: "Error $status"
            is JsonArray -> d.joinToString("; ") { (it as? JsonObject)?.get("msg")?.let { m -> (m as? JsonPrimitive)?.contentOrNull } ?: it.toString() }
            else -> "Error $status"
        }
    } catch (e: Exception) { if (cuerpo.isNotBlank()) cuerpo.take(200) else "Error $status" }

    /** Para trabajos largos (generar un catálogo en PDF puede tardar minutos). */
    private val httpLargo: OkHttpClient by lazy { http.newBuilder().readTimeout(10, TimeUnit.MINUTES).build() }

    private suspend fun ejecutar(metodo: String, ruta: String, params: Map<String, Any?> = emptyMap(), cuerpo: String? = null, largo: Boolean = false): okhttp3.Response =
        withContext(Dispatchers.IO) {
            val rb = Request.Builder().url(url(ruta, params))
            token?.let { rb.header("Authorization", "Bearer $it") }
            when (metodo) {
                "GET" -> rb.get()
                "DELETE" -> if (cuerpo == null) rb.delete() else rb.delete(cuerpo.toRequestBody(JSON))
                else -> rb.method(metodo, (cuerpo ?: "{}").toRequestBody(JSON))
            }
            val r = try { (if (largo) httpLargo else http).newCall(rb.build()).execute() } catch (e: IOException) { throw SinConexion(e) }
            if (r.isSuccessful) return@withContext r
            val texto = r.use { it.body?.string().orEmpty() }
            if (r.code == 401 && token != null && !ruta.startsWith("/sesion")) { alVencer(); throw SesionVencida() }
            if (r.code == 409) notaRequeridaDe(texto)?.let { throw it }
            throw ApiError(r.code, mensajeDe(texto, r.code))
        }

    suspend fun <T> pedir(metodo: String, ruta: String, ser: KSerializer<T>, params: Map<String, Any?> = emptyMap(), cuerpo: JsonElement? = null): T {
        val r = ejecutar(metodo, ruta, params, cuerpo?.let { JsonTlap.encodeToString(JsonElement.serializer(), it) })
        val texto = withContext(Dispatchers.IO) { r.use { it.body?.string().orEmpty() } }
        return try { JsonTlap.decodeFromString(ser, texto) } catch (e: Exception) { throw ApiError(500, "Respuesta no entendida: ${e.message?.take(120)}") }
    }

    suspend fun bytes(metodo: String, ruta: String, params: Map<String, Any?> = emptyMap(), cuerpo: JsonElement? = null, largo: Boolean = false): ByteArray {
        val r = ejecutar(metodo, ruta, params, cuerpo?.let { JsonTlap.encodeToString(JsonElement.serializer(), it) }, largo)
        return withContext(Dispatchers.IO) { r.use { it.body?.bytes() ?: ByteArray(0) } }
    }

    suspend fun texto(ruta: String, params: Map<String, Any?> = emptyMap()): String = String(bytes("GET", ruta, params), Charsets.UTF_8)

    suspend inline fun <reified T> get(ruta: String, params: Map<String, Any?> = emptyMap()): T =
        pedir("GET", ruta, JsonTlap.serializersModule.serializer<T>(), params)

    suspend inline fun <reified T> send(metodo: String, ruta: String, cuerpo: JsonElement = JsonObject(emptyMap())): T =
        pedir(metodo, ruta, JsonTlap.serializersModule.serializer<T>(), emptyMap(), cuerpo)

    // =============================================================== sesión
    suspend fun salud(): Boolean = try { get<JsonObject>("/salud")["estado"]?.let { (it as? JsonPrimitive)?.contentOrNull } == "ok" } catch (e: ApiError) { false }

    suspend fun entrar(usuario: String, clave: String): SesionInfo {
        val s = send<SesionInfo>("POST", "/sesion", obj("usuario" to usuario, "clave" to clave))
        token = s.token
        return s
    }

    suspend fun salir() { try { send<Ok>("DELETE", "/sesion") } catch (_: Exception) {} ; token = null }
    suspend fun yo(): SesionInfo = get("/yo")
    suspend fun cambiarMiClave(actual: String, nueva: String): SesionInfo = send("POST", "/sesion/clave", obj("actual" to actual, "nueva" to nueva))

    // =============================================================== catálogo y precios
    suspend fun materiales(): List<Material> = get("/catalogo/materiales")
    suspend fun subtipos(material: String): List<Subtipo> = get("/catalogo/subtipos", mapOf("material" to material))
    suspend fun medidas(material: String, subtipo: String): List<Medida> = get("/catalogo/medidas", mapOf("material" to material, "subtipo" to subtipo))
    suspend fun productos(material: String? = null, subtipo: String? = null, medida: String? = null, texto: String = "", sinPrecio: Boolean = false,
                          soloConExistencia: Boolean = false, offset: Int = 0, limite: Int = 200): PaginaProductos =
        get("/productos", mapOf("material" to material, "subtipo" to subtipo, "medida" to medida, "texto" to texto,
            "solo_sin_precio" to sinPrecio.takeIf { it }, "solo_con_existencia" to soloConExistencia.takeIf { it }, "offset" to offset, "limite" to limite))
    suspend fun producto(codigo: String): Producto = get("/productos/$codigo")
    suspend fun buscar(texto: String, limite: Int = 60): Busqueda = get("/buscar", mapOf("texto" to texto, "limite" to limite))
    suspend fun resolver(texto: String): Resolucion = get("/codigos/resolver", mapOf("texto" to texto))
    suspend fun fijarPrecio(codigo: String, precio: Double): LotePrecio = send("PUT", "/precios/$codigo", obj("precio" to precio, "solicitud_id" to nuevaSolicitud()))
    suspend fun propuestaPrecios(modo: String, valor: Double, codigos: List<String>? = null, material: String? = null, subtipo: String? = null, medida: String? = null): List<PropuestaPrecio> =
        send("POST", "/precios/propuesta", buildJsonObject {
            put("modo", modo); put("valor", valor)
            codigos?.let { c -> putJsonArray("codigos") { c.forEach { add(it) } } }
            material?.let { put("material", it) }; subtipo?.let { put("subtipo", it) }; medida?.let { put("medida", it) }
        })
    suspend fun aplicarPrecios(cambios: List<PropuestaPrecio>, solicitud: String = nuevaSolicitud()): ResultadoPrecios =
        send("POST", "/precios/aplicar", buildJsonObject {
            put("solicitud_id", solicitud)
            putJsonArray("cambios") { cambios.forEach { add(obj("codigo" to it.codigo, "nuevo" to it.nuevo)) } }
        })
    suspend fun deshacerPrecios(): Revertidos = send("POST", "/precios/deshacer")

    // =============================================================== cotizar / vender
    private fun items(l: List<Pair<String, Int>>) = JsonArray(l.map { obj("codigo" to it.first, "cantidad" to it.second) })
    suspend fun calcular(l: List<Pair<String, Int>>, pago: String): Calculo =
        send("POST", "/cotizaciones/calcular", buildJsonObject { put("items", items(l)); put("pago", pago) })
    suspend fun cotizacionPdf(l: List<Pair<String, Int>>): ByteArray =
        bytes("POST", "/cotizaciones/pdf", cuerpo = buildJsonObject { put("items", items(l)); put("pago", "efectivo") })
    suspend fun vender(l: List<Pair<String, Int>>, pago: String, solicitud: String, cliente: String = "", clienteId: Int? = null, nota: String = "",
                       factura: Boolean = false, permitirSinExistencia: Boolean = false,
                       entrega: String = "mostrador", direccionId: Int? = null, estadoPago: String = "pagado", anticipo: Double = 0.0,
                       metodoAnticipo: String = "", fechaPromesa: String? = null, subrogadoId: Int? = null, confirmarCredito: Boolean = false): ResultadoVenta =
        send("POST", "/ventas", buildJsonObject {
            put("items", items(l)); put("pago", pago); put("cliente", cliente); put("nota", nota); put("factura", factura)
            put("permitir_sin_existencia", permitirSinExistencia); put("solicitud_id", solicitud)
            clienteId?.let { put("cliente_id", it) }
            put("entrega", entrega); put("estado_pago", estadoPago); put("anticipo", anticipo); put("metodo_anticipo", metodoAnticipo)
            put("confirmar_credito", confirmarCredito)
            direccionId?.let { put("direccion_id", it) }; fechaPromesa?.let { put("fecha_promesa", it) }; subrogadoId?.let { put("subrogado_id", it) }
        })
    suspend fun ventas(desde: String? = null, hasta: String? = null, tipo: String? = null, canceladas: Boolean = true, limite: Int = 200): List<Venta> =
        get("/ventas", mapOf("desde" to desde, "hasta" to hasta, "tipo" to tipo, "canceladas" to canceladas, "limite" to limite))
    suspend fun resumenVentas(desde: String? = null, hasta: String? = null, tipo: String? = null): ResumenVentas =
        get("/ventas/resumen", mapOf("desde" to desde, "hasta" to hasta, "tipo" to tipo))
    suspend fun venta(folio: Int): Venta = get("/ventas/$folio")
    suspend fun cancelarVenta(folio: Int, motivo: String, forzar: Boolean = false): Venta =
        send("POST", "/ventas/$folio/cancelar", obj("motivo" to motivo, "forzar" to forzar))
    suspend fun ticketTexto(folio: Int, ancho: Int? = null): String = texto("/ventas/$folio/ticket", mapOf("ancho" to ancho, "formato" to "txt"))
    suspend fun ticketPdf(folio: Int, ancho: Int? = null): ByteArray = bytes("GET", "/ventas/$folio/ticket", mapOf("ancho" to ancho, "formato" to "pdf"))
    suspend fun notaPdf(folio: Int): ByteArray = bytes("GET", "/ventas/$folio/nota.pdf")

    // =============================================================== inventario
    suspend fun inventario(prefijo: String = "", soloAlertas: Boolean = false): List<FilaInventario> =
        get("/inventario", mapOf("prefijo" to prefijo, "solo_alertas" to soloAlertas.takeIf { it }))
    suspend fun alertas(): List<Alerta> = get("/inventario/alertas")
    suspend fun sugerenciasStock(soloCambios: Boolean = true): RespuestaSugerencias = get("/inventario/sugerencias", mapOf("solo_cambios" to soloCambios.takeIf { it }))
    /** ``codigos`` nulo = todas las que cambian; ``soloConfianza`` = "media" o "alta" para ignorar las de poca confianza. */
    suspend fun aceptarSugerencias(codigos: List<String>?, soloConfianza: String? = null): SugerenciasAceptadas =
        send("POST", "/inventario/sugerencias/aceptar", buildJsonObject {
            codigos?.let { c -> putJsonArray("codigos") { c.forEach { add(JsonPrimitive(it)) } } }
            soloConfianza?.let { put("solo_confianza", it) }
        })
    suspend fun listaPedidos(estado: String? = null): List<FilaPedido> = get("/inventario/pedidos", mapOf("estado" to estado))
    suspend fun movimientos(codigo: String): List<Movimiento> = get("/inventario/$codigo/movimientos")
    suspend fun controlar(codigo: String, existencia: Int?, minimo: Int?, fijarMinimo: Boolean, nota: String = ""): ResultadoAjuste =
        send("PUT", "/inventario/$codigo", buildJsonObject {
            existencia?.let { put("existencia", it) }; minimo?.let { put("minimo", it) }; put("fijar_minimo", fijarMinimo); put("nota", nota)
        })
    suspend fun ajustar(codigo: String, delta: Int, motivo: String, solicitud: String = nuevaSolicitud(), permitirNegativo: Boolean = false, nota: String = ""): ResultadoAjuste =
        send("POST", "/inventario/$codigo/ajuste", obj("delta" to delta, "motivo" to motivo, "solicitud_id" to solicitud, "permitir_negativo" to permitirNegativo, "nota" to nota))
    suspend fun fijarNota(codigo: String, nota: String): JsonObject = send("PUT", "/inventario/$codigo/nota", obj("nota" to nota))
    suspend fun dejarDeControlar(codigo: String): Ok = send("DELETE", "/inventario/$codigo")
    suspend fun minimoGlobal(valor: Int): JsonObject = send("PUT", "/inventario/minimo-global", obj("valor" to valor))
    suspend fun recibirPedido(codigo: String, cantidad: Int?): ResultadoAjuste = send("POST", "/inventario/$codigo/recibir", buildJsonObject { cantidad?.let { put("cantidad", it) } })
    suspend fun marcarPedido(codigo: String, hecho: Boolean): Ok = send("POST", "/inventario/pedidos/$codigo/marcar", obj("hecho" to hecho))
    suspend fun cantidadPedido(codigo: String, cantidad: Int): Ok = send("PUT", "/inventario/pedidos/$codigo/cantidad", obj("cantidad" to cantidad))
    suspend fun quitarPedido(codigo: String): Ok = send("DELETE", "/inventario/pedidos/$codigo")
    /** +1 por lectura. ``solicitud`` debe ser NUEVA por cada lectura y la MISMA solo al reintentar la misma lectura. */
    suspend fun escanear(codigo: String, solicitud: String = nuevaSolicitud(), cantidad: Int = 1, nota: String = ""): Escaneo =
        send("POST", "/inventario/escanear", obj("codigo" to codigo, "solicitud_id" to solicitud, "cantidad" to cantidad, "nota" to nota))

    // =============================================================== pedidos a proveedores
    suspend fun proveedores(): List<ProveedorBreve> = get("/proveedores")
    suspend fun pedidos(pendientes: Boolean = false, estado: String? = null): List<Orden> = get("/pedidos", mapOf("pendientes" to pendientes.takeIf { it }, "estado" to estado))
    suspend fun pedido(id: Int): Orden = get("/pedidos/$id")
    suspend fun recordatorios(): List<Recordatorio> = get("/pedidos/recordatorios")
    suspend fun crearPedido(lineas: List<Pair<String, Int>>?, proveedorId: Int?, nota: String = ""): Orden =
        send("POST", "/pedidos", buildJsonObject {
            lineas?.let { put("lineas", JsonArray(it.map { l -> obj("codigo" to l.first, "cantidad" to l.second) })) }
            proveedorId?.let { put("proveedor_id", it) }; put("nota", nota)
        })
    suspend fun cerrarPedido(id: Int, motivo: String = ""): Orden = send("POST", "/pedidos/$id/cerrar", obj("motivo" to motivo))
    suspend fun cancelarPedido(id: Int, motivo: String = ""): Orden = send("POST", "/pedidos/$id/cancelar", obj("motivo" to motivo))
    suspend fun registrarLlegada(lineas: List<Pair<String, Int>>, ordenId: Int?, solicitud: String, nota: String = "", notas: Map<String, String> = emptyMap()): ResultadoRecepcion =
        send("POST", "/recepciones", buildJsonObject {
            put("solicitud_id", solicitud); put("nota", nota); ordenId?.let { put("orden_id", it) }
            put("notas", JsonObject(notas.mapValues { kotlinx.serialization.json.JsonPrimitive(it.value) }))
            put("lineas", JsonArray(lineas.map { obj("codigo" to it.first, "cantidad" to it.second) }))
        })

    // =============================================================== códigos de fabricantes
    suspend fun externos(texto: String = "", sinVincular: Boolean = false): ListaExternos =
        get("/codigos-externos", mapOf("texto" to texto, "solo_sin_vincular" to sinVincular.takeIf { it }))
    suspend fun agregarExterno(codigo: String, descripcion: String, marca: String = "", codigoInterno: String = ""): GtinCreado =
        send("POST", "/codigos-externos", obj("codigo" to codigo, "descripcion" to descripcion, "marca" to marca, "codigo_interno" to codigoInterno))
    suspend fun vincularExterno(gtin: String, interno: String): Ok = send("PUT", "/codigos-externos/$gtin/vinculo", obj("codigo_interno" to interno))
    suspend fun desvincularExterno(gtin: String): Ok = send("DELETE", "/codigos-externos/$gtin/vinculo")
    suspend fun eliminarExterno(gtin: String): Ok = send("DELETE", "/codigos-externos/$gtin")
    suspend fun importarExternos(filas: List<Map<String, String>>, simular: Boolean, fuente: String = "app móvil"): JsonObject =
        send("POST", "/codigos-externos/importar", buildJsonObject {
            put("simular", simular); put("fuente", fuente)
            put("filas", JsonArray(filas.map { f -> JsonObject(f.mapValues { JsonPrimitive(it.value) }) }))
        })

    // =============================================================== carteras
    suspend fun cartera(nombre: String, buscar: String = "", inactivos: Boolean = false): List<Contacto> =
        get("/carteras/$nombre", mapOf("buscar" to buscar, "inactivos" to inactivos.takeIf { it }))
    suspend fun contacto(nombre: String, id: Int): Contacto = get("/carteras/$nombre/$id")
    suspend fun crearContacto(nombre: String, datos: Map<String, String>): IdCreado = send("POST", "/carteras/$nombre", JsonObject(datos.mapValues { JsonPrimitive(it.value) }))
    suspend fun editarContacto(nombre: String, id: Int, datos: Map<String, String>): Contacto = send("PUT", "/carteras/$nombre/$id", JsonObject(datos.mapValues { JsonPrimitive(it.value) }))
    suspend fun activarContacto(nombre: String, id: Int, activo: Boolean): Ok = send("PUT", "/carteras/$nombre/$id/activo", obj("activo" to activo))

    // ---- crédito, direcciones (mapa) y subrogados de los clientes
    suspend fun cambiarCredito(id: Int, estado: String, nota: String = ""): Contacto = send("PUT", "/clientes/$id/credito", obj("estado" to estado, "nota" to nota))
    suspend fun agregarDireccion(clienteId: Int, direccion: String, etiqueta: String = "", referencia: String = "", lat: Double? = null, lng: Double? = null): Direccion =
        send("POST", "/clientes/$clienteId/direcciones", obj("direccion" to direccion, "etiqueta" to etiqueta, "referencia" to referencia, "lat" to lat, "lng" to lng))
    suspend fun quitarDireccion(id: Int): Ok = send("DELETE", "/direcciones/$id")
    suspend fun agregarSubrogado(clienteId: Int, nombre: String, telefono: String = "", notas: String = ""): Subrogado =
        send("POST", "/clientes/$clienteId/subrogados", obj("nombre" to nombre, "telefono" to telefono, "notas" to notas))
    suspend fun quitarSubrogado(id: Int): Ok = send("DELETE", "/subrogados/$id")

    // ---- pagos pendientes (clientes y proveedores)
    suspend fun pagosPendientes(): PagosPendientes = get("/pagos/pendientes")
    suspend fun registrarPago(folio: Int, monto: Double, metodo: String, nota: String = ""): Venta =
        send("POST", "/ventas/$folio/pagos", obj("monto" to monto, "metodo" to metodo, "nota" to nota, "solicitud_id" to nuevaSolicitud()))
    suspend fun corregirPendiente(folio: Int, fechaPromesa: String?, estadoPago: String?): Venta =
        send("PUT", "/ventas/$folio/pendiente", obj("fecha_promesa" to fechaPromesa, "estado_pago" to estadoPago))
    suspend fun fijarCostoPedido(id: Int, costo: Double, fechaAprox: String?): DeudaProveedor = send("PUT", "/pedidos/$id/costo", obj("costo_total" to costo, "fecha_pago_aprox" to fechaAprox))
    suspend fun pagarPedido(id: Int, monto: Double, metodo: String, nota: String = ""): DeudaProveedor =
        send("POST", "/pedidos/$id/pagos", obj("monto" to monto, "metodo" to metodo, "nota" to nota, "solicitud_id" to nuevaSolicitud()))

    // ---- fotos de productos (viven en el servidor) y catálogo en PDF
    suspend fun imagenProducto(codigo: String): ByteArray = bytes("GET", "/imagenes/producto/$codigo")
    /** Solo el root. ``material`` = 1.er carácter del código; ``subtipo`` = caracteres 2 y 3. */
    suspend fun subirImagenProducto(material: String, subtipo: String, imagen: ByteArray): JsonObject =
        send("PUT", "/imagenes/subtipo/$material/$subtipo", obj("imagen_base64" to java.util.Base64.getEncoder().encodeToString(imagen)))
    suspend fun catalogoPdf(formato: String, materiales: List<String>?, mostrarPrecios: Boolean): ByteArray =
        bytes("POST", "/catalogo/pdf", cuerpo = buildJsonObject {
            put("formato", formato); put("mostrar_precios", mostrarPrecios)
            materiales?.let { m -> putJsonArray("materiales") { m.forEach { add(JsonPrimitive(it)) } } }
        }, largo = true)

    // =============================================================== SAT y facturación
    suspend fun catalogosSat(): CatalogosSat = get("/sat/catalogos")
    suspend fun resumenSat(): ResumenSat = get("/sat/resumen")
    suspend fun claveSat(codigo: String): ClaveSat = get("/sat/clave/$codigo")
    suspend fun fijarClaveSat(alcance: String, ref: String, clave: String, unidad: String = ""): Ok = send("PUT", "/sat/ajustes", obj("alcance" to alcance, "ref" to ref, "clave" to clave, "unidad" to unidad))
    suspend fun quitarClaveSat(alcance: String, ref: String): Ok = send("DELETE", "/sat/ajustes/$alcance/$ref")
    suspend fun pendienteFactura(desde: String? = null, hasta: String? = null): PendienteFactura = get("/facturacion/pendiente", mapOf("desde" to desde, "hasta" to hasta))
    suspend fun exportarFacturacion(tipo: String, formato: String, desde: String?, hasta: String?, marcar: Boolean, todas: Boolean = false): ByteArray =
        bytes("POST", "/facturacion/exportar", cuerpo = buildJsonObject {
            put("tipo", tipo); put("formato", formato); put("marcar", marcar); put("todas", todas)
            desde?.let { put("desde", it) }; hasta?.let { put("hasta", it) }
            if (marcar) put("solicitud_id", nuevaSolicitud())
        })

    // =============================================================== negocio, usuarios, auditoría
    suspend fun negocio(): Negocio = get("/negocio")
    /** Logo del negocio en PNG (404 = no hay). */
    suspend fun logoNegocio(): ByteArray = bytes("GET", "/negocio/logo")
    /** Solo el root: sube la imagen (se normaliza a PNG en el servidor) y devuelve los datos del negocio con la nueva huella. */
    suspend fun subirLogo(imagen: ByteArray): Negocio =
        send("PUT", "/negocio/logo", obj("imagen_base64" to java.util.Base64.getEncoder().encodeToString(imagen)))
    suspend fun quitarLogo(): Negocio = send("DELETE", "/negocio/logo")
    suspend fun guardarNegocio(cambios: Map<String, JsonElement>): Negocio = send("PUT", "/negocio", JsonObject(cambios))
    suspend fun usuarios(): List<Usuario> = get("/usuarios")
    suspend fun crearUsuario(usuario: String, clave: String): IdCreado = send("POST", "/usuarios", obj("usuario" to usuario, "clave" to clave))
    suspend fun clave(id: Int, nueva: String): Ok = send("PUT", "/usuarios/$id/clave", obj("nueva" to nueva))
    suspend fun activarUsuario(id: Int, activo: Boolean): Ok = send("PUT", "/usuarios/$id/activo", obj("activo" to activo))
    suspend fun auditoria(usuario: String = "", accion: String = "", texto: String = "", desde: String = "", limite: Int = 300): Auditoria =
        get("/auditoria", mapOf("usuario" to usuario, "accion" to accion, "texto" to texto, "desde" to desde, "limite" to limite))
    suspend fun verificarAuditoria(): Integridad = get("/auditoria/verificar")
}

/** Arma un objeto JSON con valores simples: obj("a" to 1, "b" to "x", "c" to true). */
fun obj(vararg pares: Pair<String, Any?>): JsonObject = buildJsonObject {
    pares.forEach { (k, v) ->
        when (v) {
            null -> {}
            is String -> put(k, v)
            is Boolean -> put(k, v)
            is Int -> put(k, v)
            is Long -> put(k, v)
            is Double -> put(k, v)
            is JsonElement -> put(k, v)
            else -> put(k, v.toString())
        }
    }
}
