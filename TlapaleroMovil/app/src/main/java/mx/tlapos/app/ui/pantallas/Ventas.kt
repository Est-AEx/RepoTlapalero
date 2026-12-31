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

@Composable
fun PantallaVentas(vm: AppVM) {
    var rango by remember { mutableStateOf("hoy") }
    var tipo by remember { mutableStateOf<String?>(null) }
    var elegido by remember { mutableStateOf<Int?>(null) }
    val hoy = hoy()
    val desde = when (rango) { "hoy" -> hoy; "semana" -> java.time.LocalDate.now().minusDays(6).toString(); "mes" -> java.time.LocalDate.now().withDayOfMonth(1).toString(); else -> null }
    val lista = cargar(vm, rango, tipo) { it.ventas(desde, if (desde != null) hoy else null, tipo) }
    val resumen = cargar(vm, rango, tipo) { it.resumenVentas(desde, if (desde != null) hoy else null, tipo) }
    ListaDetalle(elegido, { elegido = null }, lista = {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            item { Opciones(listOf("hoy" to "Hoy", "semana" to "7 días", "mes" to "Este mes", "todo" to "Todo"), rango, { rango = it }) }
            item { Opciones(listOf<Pair<String?, String>>(null to "Todas", "publico" to "Público general", "factura" to "Con factura"), tipo, { tipo = it }) }
            item { resumen.mostrar(vm) { r -> Tarjeta { Dato("Ventas", "${r.ventas}" + if (r.canceladas > 0) " (+${r.canceladas} canceladas)" else ""); Dato("Total", dinero(r.total)); Dato("Ticket promedio", dinero(r.ticketPromedio))
                if (r.masVendidos.isNotEmpty()) { Text("Más vendidos", fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(top = 6.dp)); r.masVendidos.forEach { Text("${it.piezas} × ${it.descripcion}", fontSize = 13.sp) } } } } }
            item { lista.mostrar(vm, vacio = "No hay ventas en este periodo.") { _ -> } }
            items(lista.valor.orEmpty(), key = { it.folio }) { v -> Tarjeta(onClick = { elegido = v.folio }, seleccionada = elegido == v.folio) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Column(Modifier.weight(1f)) { Text(v.folioTexto.ifBlank { "Folio ${v.folio}" }, fontWeight = FontWeight.SemiBold); Text(fechaCorta(v.fecha) + " · " + v.pago.replace('_', ' ') + if (v.cliente.isNotBlank()) " · ${v.cliente}" else "", fontSize = 12.sp) }
                    if (!v.activa) Etiqueta("error", "Cancelada") else if (v.tipo == "factura") Etiqueta("info", "Factura")
                    Text(dinero(v.total), fontWeight = FontWeight.Bold) } } }
        }
    }, detalle = { f -> DetalleVenta(vm, f, alVolver = { elegido = null }) }, sinSeleccion = "Elige una venta")
}

@Composable
private fun DetalleVenta(vm: AppVM, folio: Int, alVolver: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val v = cargar(vm, folio) { it.venta(folio) }
    var cancelar by remember { mutableStateOf(false) }
    var motivo by remember { mutableStateOf("") }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { BotonVolver(alVolver = alVolver) }
        item { v.mostrar(vm) { x -> Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Tarjeta { Row { Text(x.folioTexto.ifBlank { "Folio ${x.folio}" }, Modifier.weight(1f), style = MaterialTheme.typography.titleMedium); if (!x.activa) Etiqueta("error", "Cancelada") }
                Dato("Fecha", fechaCorta(x.fecha)); Dato("Pago", x.pago.replace('_', ' ')); if (x.cliente.isNotBlank()) Dato("Cliente", x.cliente); if (x.nota.isNotBlank()) Dato("Nota", x.nota)
                if (x.descuento > 0) Dato("Descuento efectivo", dinero(x.descuento)); Dato("Total", dinero(x.total)) }
            Titulo("Artículos"); x.items.forEach { i -> Row(Modifier.fillMaxWidth(), verticalAlignment = Alignment.CenterVertically) { Text("${i.cantidad} × ${i.descripcion}", Modifier.weight(1f), fontSize = 14.sp); Text(dinero(i.subtotal)) }; HorizontalDivider() }
            Boton("Compartir ticket (PDF)", Modifier.fillMaxWidth()) { vm.accion(scope) { compartirArchivo(ctx, vm.api.ticketPdf(folio, vm.negocio.ticketAncho), "ticket-$folio.pdf", "application/pdf") } }
            Boton("Compartir nota de venta (PDF)", Modifier.fillMaxWidth(), primario = false) { vm.accion(scope) { compartirArchivo(ctx, vm.api.notaPdf(folio), "nota-$folio.pdf", "application/pdf") } }
            Boton("Ticket como texto", Modifier.fillMaxWidth(), primario = false) { vm.accion(scope) { compartirTexto(ctx, vm.api.ticketTexto(folio, vm.negocio.ticketAncho), "Ticket $folio") } }
            if (x.activa) TextButton({ cancelar = true }) { Text("Cancelar esta venta", color = MaterialTheme.colorScheme.error) }
        } } }
    }
    if (cancelar) AlertDialog(onDismissRequest = { cancelar = false }, title = { Text("Cancelar venta $folio") },
        text = { Column { Text("Se regresan las piezas al inventario y queda anotado quién canceló y por qué."); CampoTexto(motivo, { motivo = it }, "Motivo") } },
        confirmButton = { TextButton({ cancelar = false; vm.accion(scope) { vm.api.cancelarVenta(folio, motivo.ifBlank { "cancelada desde la app" }); vm.avisar("Venta cancelada"); motivo = "" } }, enabled = motivo.isNotBlank()) { Text("Cancelar venta") } },
        dismissButton = { TextButton({ cancelar = false }) { Text("Volver") } })
}
