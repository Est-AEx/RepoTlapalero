package mx.tlapos.app

import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.BackHandler
import androidx.activity.compose.setContent
import androidx.activity.viewModels
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.*
import androidx.compose.material3.*
import androidx.compose.material3.windowsizeclass.WindowWidthSizeClass
import androidx.compose.material3.windowsizeclass.calculateWindowSizeClass
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.vector.ImageVector
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.ui.*
import mx.tlapos.app.ui.pantallas.*

enum class Seccion(val titulo: String, val icono: ImageVector, val soloRoot: Boolean = false) {
    INICIO("Inicio", Icons.Default.Home),
    VENDER("Vender", Icons.Default.PointOfSale),
    INVENTARIO("Inventario", Icons.Default.Inventory2),
    CATALOGO("Catálogo", Icons.Default.Search),
    COTIZAR("Cotizar", Icons.Default.RequestQuote),
    VENTAS("Ventas", Icons.Default.Receipt),
    PAGOS("Pagos pendientes", Icons.Default.Payments),
    PRECIOS("Precios", Icons.Default.LocalOffer),
    CODIGOS("Códigos de fabricantes", Icons.Default.QrCode),
    CARTERAS("Clientes y proveedores", Icons.Default.People),
    SAT("Claves SAT", Icons.Default.Description),
    FACTURACION("Facturación", Icons.Default.AccountBalance),
    USUARIOS("Usuarios y auditoría", Icons.Default.Security, soloRoot = true),
    AJUSTES("Ajustes", Icons.Default.Settings),
}

private val PRINCIPALES = listOf(Seccion.INICIO, Seccion.VENDER, Seccion.INVENTARIO, Seccion.CATALOGO)

@OptIn(androidx.compose.material3.windowsizeclass.ExperimentalMaterial3WindowSizeClassApi::class)
class MainActivity : ComponentActivity() {
    private val vm: AppVM by viewModels()

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        setContent {
            val ancho = calculateWindowSizeClass(this).widthSizeClass
            TlapTheme(vm.tema) {
                CompositionLocalProvider(LocalAncho provides (ancho != WindowWidthSizeClass.Compact)) {
                    Surface(Modifier.fillMaxSize(), color = MaterialTheme.colorScheme.background) {
                        if (!vm.listo) Box(Modifier.fillMaxSize(), Alignment.Center) { CircularProgressIndicator() }
                        else if (vm.sesion == null) PantallaAcceso(vm)
                        else Raiz(vm, expandido = ancho == WindowWidthSizeClass.Expanded)
                    }
                }
            }
        }
    }
}

@OptIn(ExperimentalMaterial3Api::class)
@Composable
private fun Raiz(vm: AppVM, expandido: Boolean) {
    var seccion by remember { mutableStateOf(Seccion.INICIO) }
    var masAbierto by remember { mutableStateOf(false) }
    val snack = remember { SnackbarHostState() }
    val esRoot = vm.sesion?.esRoot == true
    val puedeVender = vm.sesion?.puedeVender != false          // por la VPN el servidor no deja vender: ni se muestra
    val visibles = Seccion.entries.filter { (!it.soloRoot || esRoot) && (puedeVender || it != Seccion.VENDER) }
    val principales = if (puedeVender) PRINCIPALES else PRINCIPALES.map { if (it == Seccion.VENDER) Seccion.COTIZAR else it }
    LaunchedEffect(puedeVender) { if (!puedeVender && seccion == Seccion.VENDER) seccion = Seccion.COTIZAR }
    fun ir(s: Seccion) { seccion = s; masAbierto = false }
    LaunchedEffect(Unit) { vm.mensajes.collect { snack.showSnackbar(it, withDismissAction = true) } }
    vm.sesion?.let { if (it.debeCambiarClave || it.claveProvisional) DialogoCambiarClave(vm, obligatorio = true) }
    DialogoNotas(vm)
    BackHandler(enabled = seccion != Seccion.INICIO || masAbierto) { if (masAbierto) masAbierto = false else seccion = Seccion.INICIO }

    val contenido: @Composable (Modifier) -> Unit = { m ->
        Column(m) {
            BannerConexion(vm)
            if (!puedeVender) Surface(color = LocalTema.current.roles["info"]!!.fondo, contentColor = LocalTema.current.roles["info"]!!.texto, modifier = Modifier.fillMaxWidth()) {
                Text("Conectado por la red privada: aquí solo puedes consultar, cotizar y mover el inventario. Las ventas se hacen en el local.", Modifier.padding(6.dp), fontSize = 13.sp) }
            Box(Modifier.weight(1f)) {
                if (masAbierto) MenuMas(visibles.filter { it !in principales }, ::ir)
                else when (seccion) {
                    Seccion.INICIO -> PantallaInicio(vm, ::ir)
                    Seccion.VENDER -> PantallaCarrito(vm, vender = puedeVender)
                    Seccion.COTIZAR -> PantallaCarrito(vm, vender = false)
                    Seccion.VENTAS -> PantallaVentas(vm)
                    Seccion.PAGOS -> PantallaPagos(vm)
                    Seccion.INVENTARIO -> PantallaInventario(vm)
                    Seccion.CATALOGO -> PantallaCatalogo(vm)
                    Seccion.PRECIOS -> PantallaPrecios(vm)
                    Seccion.CODIGOS -> PantallaCodigos(vm)
                    Seccion.CARTERAS -> PantallaCarteras(vm)
                    Seccion.SAT -> PantallaSat(vm)
                    Seccion.FACTURACION -> PantallaFacturacion(vm)
                    Seccion.USUARIOS -> PantallaUsuarios(vm)
                    Seccion.AJUSTES -> PantallaAjustes(vm)
                }
            }
        }
    }

    Scaffold(
        snackbarHost = { SnackbarHost(snack) },
        topBar = {
            TopAppBar(title = { Text(if (masAbierto) "Más" else seccion.titulo, fontWeight = FontWeight.SemiBold) },
                actions = { MarcaNegocio(vm, Modifier.padding(end = 12.dp)) },
                colors = TopAppBarDefaults.topAppBarColors(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh))
        },
        bottomBar = {
            if (!LocalAncho.current) NavigationBar(containerColor = MaterialTheme.colorScheme.surfaceContainerHigh) {
                principales.forEach { s -> NavigationBarItem(selected = !masAbierto && seccion == s, onClick = { ir(s) }, icon = { Icon(s.icono, null) }, label = { Text(s.titulo, maxLines = 1, fontSize = 11.sp) }) }
                NavigationBarItem(selected = masAbierto || seccion !in principales, onClick = { masAbierto = true }, icon = { Icon(Icons.Default.MoreHoriz, null) }, label = { Text("Más", fontSize = 11.sp) })
            }
        },
    ) { pad ->
        val m = Modifier.padding(pad).fillMaxSize()
        if (LocalAncho.current) {
            Row(m) {
                if (expandido) PermanentDrawerSheet(Modifier.width(260.dp), drawerContainerColor = MaterialTheme.colorScheme.surfaceContainer) {
                    LazyColumn(Modifier.padding(8.dp)) { items(visibles) { s ->
                        NavigationDrawerItem(label = { Text(s.titulo) }, icon = { Icon(s.icono, null) }, selected = seccion == s, onClick = { ir(s) }, modifier = Modifier.padding(vertical = 2.dp))
                    } }
                } else NavigationRail(containerColor = MaterialTheme.colorScheme.surfaceContainer) {
                    Spacer(Modifier.weight(1f))
                    visibles.forEach { s -> NavigationRailItem(selected = seccion == s, onClick = { ir(s) }, icon = { Icon(s.icono, s.titulo) }, label = { Text(s.titulo.substringBefore(" "), fontSize = 10.sp, maxLines = 1) }) }
                    Spacer(Modifier.weight(1f))
                }
                contenido(Modifier.weight(1f).fillMaxHeight())
            }
        } else contenido(m)
    }
}

@Composable private fun MenuMas(secciones: List<Seccion>, ir: (Seccion) -> Unit) {
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        items(secciones) { s ->
            Tarjeta(onClick = { ir(s) }) { Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(16.dp)) { Icon(s.icono, null); Text(s.titulo, fontSize = 17.sp) } }
        }
    }
}

@Composable private fun BannerConexion(vm: AppVM) {
    when (vm.conexion) {
        Conexion.EN_LINEA -> {}
        Conexion.SINCRONIZANDO -> Surface(color = LocalTema.current.roles["info"]!!.fondo, contentColor = LocalTema.current.roles["info"]!!.texto, modifier = Modifier.fillMaxWidth()) { Text("Sincronizando…", Modifier.padding(6.dp), fontSize = 13.sp) }
        Conexion.SIN -> Surface(color = LocalTema.current.roles["aviso"]!!.fondo, contentColor = LocalTema.current.roles["aviso"]!!.texto, modifier = Modifier.fillMaxWidth()) {
            Text("Sin conexión con el servidor: no se puede vender ni registrar hasta que vuelva. Reintentando…", Modifier.padding(6.dp), fontSize = 13.sp)
        }
    }
}
