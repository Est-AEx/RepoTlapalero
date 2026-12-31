package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

private val PAGOS = listOf("efectivo" to "Efectivo", "tarjeta" to "Tarjeta", "tarjeta_debito" to "Débito", "transferencia" to "Transferencia", "otro" to "Otro")

/** Carrito para cotizar (PDF para el cliente) o vender (descuenta inventario, genera ticket). Es el mismo carrito: se puede cotizar y luego vender. */
@Composable
fun PantallaCarrito(vm: AppVM, vender: Boolean) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var pago by remember { mutableStateOf("efectivo") }
    var cliente by remember { mutableStateOf("") }
    var clienteId by remember { mutableStateOf<Int?>(null) }
    var factura by remember { mutableStateOf(false) }
    var nota by remember { mutableStateOf("") }
    var escaneando by remember { mutableStateOf(false) }
    var buscando by remember { mutableStateOf(false) }
    var elegirCliente by remember { mutableStateOf(false) }
    var calculo by remember { mutableStateOf<Calculo?>(null) }
    var errorCalculo by remember { mutableStateOf("") }
    var ocupado by remember { mutableStateOf(false) }
    var confirmar by remember { mutableStateOf(false) }
    var hecha by remember { mutableStateOf<ResultadoVenta?>(null) }
    var intento by remember { mutableStateOf<Pair<String, String>?>(null) }      // llave de la venta + huella del carrito
    val lineas = vm.carrito.map { it.codigo to it.cantidad }

    // El total lo calcula SIEMPRE el servidor (IVA, descuento por efectivo, redondeos): la app solo lo muestra.
    LaunchedEffect(lineas, pago, vm.tick) {
        if (lineas.isEmpty()) { calculo = null; errorCalculo = ""; return@LaunchedEffect }
        try { calculo = vm.api.calcular(lineas, pago); errorCalculo = "" } catch (e: kotlinx.coroutines.CancellationException) { throw e } catch (e: Exception) { errorCalculo = vm.textoError(e) }
    }
    fun agregarPorCodigo(texto: String) = vm.accion(scope) {
        val r = vm.api.resolver(texto)
        if (!r.reconocido || r.codigo.isEmpty()) { vm.avisar(r.mensaje.ifBlank { "No se reconoció «$texto»" }); return@accion }
        val p = vm.api.producto(r.codigo)
        if (p.precio <= 0) { vm.avisar("${p.nombre} no tiene precio"); return@accion }
        vm.agregarAlCarrito(p.codigo, p.nombre, p.precio, p.existencia)
    }

    if (hecha != null) { VentaHecha(vm, hecha!!, alNueva = { hecha = null; vm.carrito.clear(); cliente = ""; clienteId = null; factura = false; nota = ""; intento = null }); return }

    Column(Modifier.fillMaxSize()) {
        LazyColumn(Modifier.weight(1f).padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp), contentPadding = PaddingValues(vertical = 8.dp)) {
            item { Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Boton("Buscar producto", Modifier.weight(1f), primario = false) { buscando = true }
                Boton(if (escaneando) "Cerrar cámara" else "Escanear", Modifier.weight(1f), primario = false) { escaneando = !escaneando } } }
            if (escaneando) item { PanelEscaneo(::agregarPorCodigo, alto = 150) }
            if (vm.carrito.isEmpty()) item { Vacio(if (vender) "El carrito está vacío. Escanea o busca para empezar a vender." else "Arma la cotización: escanea o busca productos.") }
            items(vm.carrito.toList(), key = { it.codigo }) { l ->
                val sinExistencia = calculo?.sinExistencia?.contains(l.codigo) == true
                Tarjeta { Row(verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) { Text(l.nombre, maxLines = 2, fontWeight = FontWeight.Medium); Text("${l.codigo} · ${dinero(l.precio)} c/u", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                    Text(dinero(l.precio * l.cantidad), fontWeight = FontWeight.Bold) }
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        Cantidad(l.cantidad, { n -> val i = vm.carrito.indexOfFirst { it.codigo == l.codigo }; if (i >= 0) vm.carrito[i] = vm.carrito[i].copy(cantidad = n.coerceAtLeast(1)) }, minimo = 1)
                        Spacer(Modifier.weight(1f)); if (sinExistencia) Etiqueta("agotado", "Sin existencia suficiente")
                        TextButton({ vm.carrito.removeAll { it.codigo == l.codigo } }) { Text("Quitar") } } } }
            if (vm.carrito.isNotEmpty()) {
                item { Titulo("Forma de pago") }
                item { Opciones(PAGOS, pago, { pago = it }) }
                if (vender) {
                    item { CampoTexto(cliente, { cliente = it; if (clienteId != null) clienteId = null }, "Cliente (opcional)") }
                    item { Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                        OutlinedButton({ elegirCliente = true }) { Text("Elegir de la cartera") }
                        Switch(factura, { factura = it; if (it && clienteId == null) elegirCliente = true }); Text("Pide factura") } }
                    if (factura && clienteId == null) item { Text("Para facturar elige un cliente con datos fiscales de la cartera.", color = MaterialTheme.colorScheme.error, fontSize = 13.sp) }
                    item { CampoTexto(nota, { nota = it }, "Nota (opcional)") }
                }
            }
            if (errorCalculo.isNotEmpty()) item { Text(errorCalculo, color = MaterialTheme.colorScheme.error) }
            calculo?.let { c -> if (c.sinPrecio.isNotEmpty()) item { Text("Sin precio: ${c.sinPrecio.joinToString()}", color = MaterialTheme.colorScheme.error) } }
        }
        calculo?.takeIf { vm.carrito.isNotEmpty() }?.let { c ->
            Surface(tonalElevation = 4.dp) { Column(Modifier.fillMaxWidth().padding(12.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
                if (c.descuento > 0) { Dato("Subtotal", dinero(c.bruto)); Dato("Descuento por pago en efectivo", "− " + dinero(c.descuento)) }
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) { Text("TOTAL (IVA incluido)", fontWeight = FontWeight.Bold); Text(dinero(c.total), fontWeight = FontWeight.Bold, fontSize = 22.sp) }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Boton("Vaciar", Modifier.weight(0.6f), primario = false) { vm.carrito.clear() }
                    if (!vender) Boton("Compartir cotización PDF", Modifier.weight(1.4f), habilitado = !ocupado) { vm.accion(scope, { ocupado = it }) { compartirArchivo(ctx, vm.api.cotizacionPdf(lineas), "cotizacion.pdf", "application/pdf") } }
                    else Boton(if (ocupado) "Cobrando…" else "Cobrar", Modifier.weight(1.4f), habilitado = !ocupado && c.sinPrecio.isEmpty() && (!factura || clienteId != null)) { confirmar = true }
                } } }
        }
    }

    if (buscando) AlertDialog(onDismissRequest = { buscando = false }, title = { Text("Buscar producto") },
        text = { BuscadorProducto(vm, { c -> if (c.precio <= 0) vm.avisar("${c.nombre} no tiene precio") else { vm.agregarAlCarrito(c.codigo, c.nombre, c.precio, c.existencia); buscando = false } }) },
        confirmButton = {}, dismissButton = { TextButton({ buscando = false }) { Text("Cerrar") } })
    if (elegirCliente) ElegirCliente(vm, { elegirCliente = false }) { c -> clienteId = c.id; cliente = c.nombre; elegirCliente = false }
    if (confirmar) {
        val c = calculo!!
        val sinEx = c.sinExistencia.isNotEmpty()
        Confirmar("Confirmar venta", "Total ${dinero(c.total)} en ${PAGOS.first { it.first == pago }.second.lowercase()}." + (if (sinEx) "\n\nOJO: hay artículos sin existencia suficiente (${c.sinExistencia.joinToString()}). Se venderá de todos modos." else "") + (if (factura) "\nSe marcará para facturar." else ""),
            "Cobrar", { confirmar = false
                val huella = "$lineas|$pago|$cliente|$clienteId|$factura|$nota"
                // La llave se reutiliza SOLO si es el mismo carrito (reintento tras un corte de red); si algo cambió, llave nueva.
                val llave = intento?.takeIf { it.second == huella }?.first ?: nuevaSolicitud()
                intento = llave to huella
                vm.accion(scope, { ocupado = it }) { hecha = vm.api.vender(lineas, pago, llave, cliente, clienteId, nota, factura, permitirSinExistencia = sinEx) }
            }, { confirmar = false })
    }
}

@Composable
private fun ElegirCliente(vm: AppVM, alCerrar: () -> Unit, alElegir: (Contacto) -> Unit) {
    var q by remember { mutableStateOf("") }
    val l = cargar(vm, q) { it.cartera("clientes", q) }
    AlertDialog(onDismissRequest = alCerrar, title = { Text("Clientes") }, text = { Column { CampoBuscar(q, { q = it }, etiqueta = "Nombre o RFC")
        l.mostrar(vm, vacio = "Sin clientes. Dalos de alta en «Clientes y proveedores».") { lista -> LazyColumn(Modifier.heightIn(max = 320.dp)) { items(lista, key = { it.id }) { c ->
            Column(Modifier.fillMaxWidth().padding(vertical = 8.dp).then(Modifier), verticalArrangement = Arrangement.spacedBy(2.dp)) {
                TextButton({ alElegir(c) }, Modifier.fillMaxWidth()) { Column(Modifier.fillMaxWidth()) { Text(c.nombre, fontWeight = FontWeight.Medium); Text(c.rfc.ifBlank { "sin RFC" } + if (c.faltaParaFactura.isNotEmpty()) " · le falta: ${c.faltaParaFactura.joinToString()}" else "", fontSize = 12.sp) } } } } } } } },
        confirmButton = {}, dismissButton = { TextButton(alCerrar) { Text("Cerrar") } })
}

@Composable
private fun VentaHecha(vm: AppVM, r: ResultadoVenta, alNueva: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val v = r.venta
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Etiqueta("ok", if (r.repetida) "Esta venta ya estaba registrada" else "Venta registrada") }
        item { Text(v.folioTexto.ifBlank { "Folio ${v.folio}" }, style = MaterialTheme.typography.headlineSmall); Text("Total ${dinero(v.total)}", style = MaterialTheme.typography.titleLarge) }
        if (v.descuento > 0) item { Text("Incluye descuento por efectivo de ${dinero(v.descuento)}") }
        items(v.advertencias) { Text("⚠ $it", color = MaterialTheme.colorScheme.error) }
        if (r.alertas.isNotEmpty()) { item { Titulo("Avisos de inventario") }; items(r.alertas) { Text("• ${it.texto}") } }
        item { Boton("Compartir ticket (PDF)", Modifier.fillMaxWidth()) { vm.accion(scope) { compartirArchivo(ctx, vm.api.ticketPdf(v.folio, vm.negocio.ticketAncho), "ticket-${v.folio}.pdf", "application/pdf") } } }
        item { Boton("Compartir ticket como texto", Modifier.fillMaxWidth(), primario = false) { vm.accion(scope) { compartirTexto(ctx, vm.api.ticketTexto(v.folio, vm.negocio.ticketAncho), "Ticket ${v.folio}") } } }
        item { Boton("Nueva venta", Modifier.fillMaxWidth(), primario = false, onClick = alNueva) }
    }
}
