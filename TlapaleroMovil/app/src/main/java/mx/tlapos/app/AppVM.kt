package mx.tlapos.app

import android.app.Application
import androidx.compose.runtime.getValue
import androidx.compose.ui.graphics.ImageBitmap
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.setValue
import androidx.lifecycle.AndroidViewModel
import androidx.lifecycle.viewModelScope
import kotlinx.coroutines.Job
import kotlinx.coroutines.delay
import kotlinx.coroutines.flow.MutableSharedFlow
import kotlinx.coroutines.flow.first
import kotlinx.coroutines.launch
import kotlinx.serialization.json.JsonObject
import kotlinx.serialization.json.int
import kotlinx.serialization.json.jsonPrimitive
import kotlinx.serialization.json.buildJsonObject
import kotlinx.serialization.json.put
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.TemaTlap
import mx.tlapos.app.ui.Temas
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.Response
import okhttp3.WebSocket
import okhttp3.WebSocketListener
import java.util.concurrent.TimeUnit

data class LineaCarrito(val codigo: String, val nombre: String, val precio: Double, val cantidad: Int, val existencia: Int?)

enum class Conexion { SIN, SINCRONIZANDO, EN_LINEA }

/** Hay que pedir la nota de producto de estos artículos y luego repetir la operación con ``reintentar(notas)``. */
class PedirNotas(val productos: List<ProductoNota>, val reintentar: suspend (Map<String, String>) -> Unit)

/** Estado global: servidor, sesión, tema y el canal de eventos en tiempo real. No guarda datos del negocio (eso vive en el servidor). */
class AppVM(app: Application) : AndroidViewModel(app) {
    val store = Store(app)
    val api = Api("")
    var listo by mutableStateOf(false); private set
    var sesion by mutableStateOf<SesionInfo?>(null); private set
    var negocio by mutableStateOf(Negocio())
    var tema by mutableStateOf<TemaTlap>(Temas.todos.first()); private set
    var servidor by mutableStateOf("")
    var conexion by mutableStateOf(Conexion.SIN); private set
    /** Sube cada vez que el servidor avisa de un cambio (ventas, inventario, precios…): las pantallas se recargan solas. */
    var tick by mutableIntStateOf(0); private set
    var inventarioTab by mutableIntStateOf(0)
    /** Diálogo de «nota de producto» pendiente (producto nuevo o agotado que entra al inventario). */
    var notasPendientes by mutableStateOf<PedirNotas?>(null)
    /** Carrito compartido por Catálogo, Cotizar y Vender: se puede armar en un lado y terminar en otro. */
    val carrito = androidx.compose.runtime.mutableStateListOf<LineaCarrito>()
    fun agregarAlCarrito(codigo: String, nombre: String, precio: Double, existencia: Int?, n: Int = 1) {
        val i = carrito.indexOfFirst { it.codigo == codigo }
        if (i >= 0) carrito[i] = carrito[i].copy(cantidad = carrito[i].cantidad + n) else carrito.add(LineaCarrito(codigo, nombre, precio, n, existencia))
    }
    val mensajes = MutableSharedFlow<String>(extraBufferCapacity = 16)

    private var ws: WebSocket? = null
    private var enlace: Job? = null
    private var ultimoId = 0
    private val httpWs = OkHttpClient.Builder().pingInterval(20, TimeUnit.SECONDS).readTimeout(0, TimeUnit.MILLISECONDS).build()

    init {
        api.alVencer = { viewModelScope.launch { cerrarLocal("Tu sesión venció: inicia sesión de nuevo") } }
        viewModelScope.launch {
            tema = Temas.porClave(store.tema.first())
            servidor = store.leerServidor(); api.base = servidor
            val t = store.leerToken()
            if (t != null && servidor.isNotEmpty()) {
                api.token = t
                try { entrarConSesion(api.yo().copy(token = t)) } catch (e: SinConexion) { /* se queda en la pantalla de acceso con el servidor ya escrito */ api.token = null } catch (e: Exception) { api.token = null; store.guardarSesion(null, "") }
            }
            listo = true
        }
    }

    fun avisar(m: String) { mensajes.tryEmit(m) }

    /** Ejecuta una acción de red mostrando el error en la barra inferior; devuelve null si falló. */
    suspend fun <T> seguro(bloque: suspend () -> T): T? = try { bloque() } catch (e: SesionVencida) { null } catch (e: Exception) { avisar(textoError(e)); null }

    fun textoError(e: Throwable): String = when (e) {
        is ApiError -> e.detalle
        is SinConexion -> "Sin conexión con el servidor: revisa la VPN/Wi-Fi y que el servidor esté encendido"
        is SesionVencida -> e.message ?: "Sesión vencida"
        else -> e.message ?: e.toString()
    }

    suspend fun cambiarServidor(url: String) { servidor = Store.normalizar(url); api.base = servidor; store.guardarServidor(servidor) }

    suspend fun entrar(usuario: String, clave: String) {
        val s = api.entrar(usuario.trim(), clave)
        store.guardarSesion(s.token, s.usuario)
        entrarConSesion(s)
    }

    private suspend fun entrarConSesion(s: SesionInfo) {
        sesion = s
        try { aplicarNegocio(api.negocio()) } catch (_: Exception) {}
        iniciarEventos()
    }

    fun refrescarSesion(s: SesionInfo) { sesion = s.copy(token = api.token ?: s.token) }

    suspend fun salir() { api.salir(); cerrarLocal(null) }

    private suspend fun cerrarLocal(aviso: String?) {
        detenerEventos(); api.token = null; sesion = null; logo = null; logoVersionCargada = "?"; store.guardarSesion(null, "")
        aviso?.let { avisar(it) }
    }

    suspend fun elegirTema(clave: String) { tema = Temas.porClave(clave); store.guardarTema(clave) }

    fun recargarNegocio() { viewModelScope.launch { try { aplicarNegocio(api.negocio()) } catch (_: Exception) {} } }

    /** Logo del negocio (lo sube el root, vive en el servidor). ``null`` = no hay o no se pudo bajar. */
    var logo by mutableStateOf<ImageBitmap?>(null)
    private var logoVersionCargada = "?"

    /** Guarda los datos del negocio y, si el logo cambió en el servidor, lo vuelve a bajar. */
    suspend fun aplicarNegocio(n: Negocio) {
        negocio = n
        if (n.logoVersion == logoVersionCargada) return
        logo = if (n.logoVersion.isEmpty()) null else try {
            val b = api.logoNegocio()
            android.graphics.BitmapFactory.decodeByteArray(b, 0, b.size)?.asImageBitmap()
        } catch (_: Exception) { null }
        logoVersionCargada = if (n.logoVersion.isEmpty() || logo != null) n.logoVersion else "?"
    }

    // ------------------------------------------------------------------ eventos en tiempo real
    private fun iniciarEventos() {
        detenerEventos()
        enlace = viewModelScope.launch {
            try { ultimoId = api.yo().ultimoCambio.toInt() } catch (_: Exception) {}
            var espera = 3000L
            while (true) {
                conexion = Conexion.SINCRONIZANDO
                val enLinea = conectarWs()
                // El servidor puede estar apagado (se enciende a diario): se reintenta con pausas cada vez más largas, sin gastar batería,
                // y en cuanto se conecta de nuevo vuelve a reintentar rápido. Las sesiones sobreviven al reinicio del servidor.
                espera = if (enLinea) 3000L else (espera + 3000L).coerceAtMost(20000L)
                delay(espera)
            }
        }
    }

    /** Devuelve true si llegó a estar en línea antes de cerrarse. */
    private suspend fun conectarWs(): Boolean {
        var estuvoEnLinea = false
        val cerrado = kotlinx.coroutines.CompletableDeferred<Unit>()
        val url = api.base.replaceFirst("http", "ws") + "/eventos"
        val socket = httpWs.newWebSocket(Request.Builder().url(url).build(), object : WebSocketListener() {
            override fun onOpen(webSocket: WebSocket, response: Response) {
                webSocket.send(buildJsonObject { put("token", api.token ?: ""); put("desde", ultimoId) }.toString())
            }
            override fun onMessage(webSocket: WebSocket, text: String) {
                val o = try { JsonTlap.parseToJsonElement(text) as JsonObject } catch (_: Exception) { return }
                when (o["tipo"]?.jsonPrimitive?.content) {
                    "cambios" -> { estuvoEnLinea = true; o["hasta"]?.let { ultimoId = it.jsonPrimitive.int }; viewModelScope.launch { conexion = Conexion.EN_LINEA; tick++ } }
                    "latido" -> { estuvoEnLinea = true; viewModelScope.launch { conexion = Conexion.EN_LINEA } }
                    "sesion_vencida", "error" -> viewModelScope.launch { cerrarLocal("Tu sesión venció: inicia sesión de nuevo") }
                }
            }
            override fun onClosed(webSocket: WebSocket, code: Int, reason: String) { cerrado.complete(Unit) }
            override fun onFailure(webSocket: WebSocket, t: Throwable, response: Response?) { cerrado.complete(Unit) }
        })
        ws = socket
        try { cerrado.await() } finally { socket.cancel() }
        conexion = Conexion.SIN
        return estuvoEnLinea
    }

    private fun detenerEventos() { enlace?.cancel(); enlace = null; ws?.cancel(); ws = null; conexion = Conexion.SIN }
    override fun onCleared() { detenerEventos() }
}
