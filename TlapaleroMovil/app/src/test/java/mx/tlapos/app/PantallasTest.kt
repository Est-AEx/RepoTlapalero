package mx.tlapos.app

import androidx.activity.ComponentActivity
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.ui.test.*
import androidx.compose.ui.test.junit4.createAndroidComposeRule
import androidx.test.core.app.ApplicationProvider
import kotlinx.coroutines.runBlocking
import mx.tlapos.app.ui.*
import mx.tlapos.app.ui.pantallas.*
import org.junit.Assume.assumeTrue
import org.junit.Assert.*
import org.junit.Before
import org.junit.Rule
import org.junit.Test
import org.junit.runner.RunWith
import org.robolectric.RobolectricTestRunner
import org.robolectric.annotation.Config

/**
 * Pantallas REALES (Compose) contra un servidor TlapOS REAL: ``python tools/servidor_pruebas.py 8765`` y TLAPOS_URL=http://127.0.0.1:8765.
 * Sin esa variable las pruebas se omiten. Cada prueba arranca con datos de ejemplo; las que escriben (ventas, llegadas) se ejecutan
 * en orden alfabético estable y no se estorban porque usan artículos distintos o verifican por diferencia.
 */
@RunWith(RobolectricTestRunner::class)
@Config(sdk = [34])
class PantallasTest {
    @get:Rule val rule = createAndroidComposeRule<ComponentActivity>()
    private val url: String? = System.getenv("TLAPOS_URL")
    private lateinit var vm: AppVM

    @Before fun antes() {
        assumeTrue("Falta TLAPOS_URL (servidor de pruebas)", url != null)
        vm = AppVM(ApplicationProvider.getApplicationContext())
        rule.waitUntil(10_000) { vm.listo }
        runBlocking { vm.cambiarServidor(url!!); vm.entrar("dueno", "clave-segura-1") }
        assertNotNull(vm.sesion)
    }

    private fun montar(ancho: Boolean = false, contenido: @Composable () -> Unit) = rule.setContent {
        TlapTheme(vm.tema) { CompositionLocalProvider(LocalAncho provides ancho) { contenido() } }
    }
    private fun esperar(texto: String, ms: Long = 20_000) = rule.waitUntil(ms) { rule.onAllNodesWithText(texto, substring = true).fetchSemanticsNodes().isNotEmpty() }
    private fun sinErrores() = assertTrue("Hay un error en pantalla", rule.onAllNodesWithText("Reintentar").fetchSemanticsNodes().isEmpty())

    @Test fun inicioMuestraAlertasYAccesos() {
        montar { PantallaInicio(vm) { } }
        esperar("Ingreso de pedidos"); esperar("Alertas de inventario"); esperar("Hoy"); sinErrores()
    }

    @Test fun catalogoBuscaPorTexto() {
        montar { PantallaCatalogo(vm) }
        rule.onNodeWithText("Nombre, código o código de barras").performTextInput("TRAMO")
        rule.onNodeWithText("Nombre, código o código de barras").performImeAction()
        esperar("COB-L-TRAMO TUBO"); sinErrores()
    }

    @Test fun catalogoEnTabletMuestraDosPaneles() {
        montar(ancho = true) { PantallaCatalogo(vm) }
        esperar("Explorar"); esperar("Elige un producto para ver su ficha"); sinErrores()
    }

    @Test fun ingresoDePedidoCompletoSumaInventarioYCierraElPedido() {
        val antes0 = runBlocking { vm.api.producto("0000").existencia ?: 0 }
        val antes1 = runBlocking { vm.api.producto("0001").existencia ?: 0 }
        vm.inventarioTab = TAB_INGRESO
        montar { PantallaInventario(vm) }
        esperar("Ingreso sin pedido"); esperar("Pedido #1"); sinErrores()
        rule.onNodeWithText("Pedido #1", substring = true).performClick()
        esperar("Cotejo contra el pedido")
        rule.onAllNodesWithText("Llegó todo")[0].performClick()
        rule.waitForIdle()
        rule.onAllNodesWithText("Llegó todo")[0].performClick()
        rule.onNodeWithText("Registrar llegada").performClick()
        esperar("Confirmar llegada"); rule.onNodeWithText("Registrar").performClick()
        esperar("Llegada registrada"); esperar("completo y cerrado")
        assertEquals(antes0 + 5, runBlocking { vm.api.producto("0000").existencia })
        assertEquals(antes1 + 3, runBlocking { vm.api.producto("0001").existencia })
        assertEquals("cerrada", runBlocking { vm.api.pedido(1).estado })
    }

    @Test fun ventaEnEfectivoAplicaDescuentoYDescuentaInventario() {
        val antes = runBlocking { vm.api.producto("0002").existencia }
        runBlocking { vm.api.controlar("0002", 20, null, false) }
        vm.carrito.clear(); vm.agregarAlCarrito("0002", "Artículo 0002", 50.5, 20, 2)
        montar { PantallaCarrito(vm, vender = true) }
        esperar("TOTAL"); esperar("Descuento por pago en efectivo")           // 2 × 50.50 = 101.00 − 8 % = 92.92
        esperar("92.92")
        rule.onAllNodesWithText("Cobrar").onFirst().performClick()
        esperar("Confirmar venta"); rule.onAllNodesWithText("Cobrar").onLast().performClick()
        esperar("Venta registrada")
        assertEquals(18, runBlocking { vm.api.producto("0002").existencia })
        assertTrue(runBlocking { vm.api.ventas().isNotEmpty() })
    }

    @Test fun cotizarMuestraTotalSinVender() {
        vm.carrito.clear(); vm.agregarAlCarrito("0000", "Artículo 0000", 100.0, 3, 1)
        montar { PantallaCarrito(vm, vender = false) }
        esperar("TOTAL"); esperar("Compartir cotización PDF"); sinErrores()
    }

    @Test fun inventarioAbreTodasSusPestanas() {
        val marcas = listOf(TAB_EXISTENCIAS to "Solo con alerta", TAB_ALERTAS to "Mínimo global", TAB_POR_PEDIR to "Crear pedido a proveedor", TAB_PEDIDOS to "Incluir cerrados")
        for ((tab, marca) in marcas) { vm.inventarioTab = tab; montar { PantallaInventario(vm) }; esperar(marca); sinErrores() }
    }

    @Test fun ventasAbre() { montar { PantallaVentas(vm) }; esperar("Hoy"); sinErrores() }
    @Test fun preciosAbre() { montar { PantallaPrecios(vm) }; esperar("Cambio masivo"); sinErrores() }
    @Test fun codigosAbre() { montar { PantallaCodigos(vm) }; esperar("Registrar código"); sinErrores() }
    @Test fun carterasAbre() { montar { PantallaCarteras(vm) }; esperar("Constructora Uno"); sinErrores() }
    @Test fun satAbre() { montar { PantallaSat(vm) }; esperar("Corregir una clave"); sinErrores() }
    @Test fun facturacionAbre() { montar { PantallaFacturacion(vm) }; esperar("Pendiente de factura"); sinErrores() }
    @Test fun usuariosAbre() { montar { PantallaUsuarios(vm) }; esperar("Nuevo usuario"); sinErrores() }
    @Test fun ajustesAbre() { montar { PantallaAjustes(vm) }; esperar("Apariencia"); sinErrores() }
}
