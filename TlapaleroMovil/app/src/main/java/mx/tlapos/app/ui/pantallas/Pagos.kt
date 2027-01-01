package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

private val METODOS = listOf("efectivo" to "Efectivo", "tarjeta" to "Tarjeta", "transferencia" to "Transferencia", "otro" to "Otro")

/** Lo que los clientes nos deben (ventas a cuenta o con pago posterior) y lo que debemos a proveedores (pedidos recibidos). */
@Composable
fun PantallaPagos(vm: AppVM) {
    val scope = rememberCoroutineScope()
    var version by remember { mutableIntStateOf(0) }
    var pestana by remember { mutableStateOf("clientes") }
    var cobrar by remember { mutableStateOf<DeudaCliente?>(null) }
    var pagarA by remember { mutableStateOf<DeudaProveedor?>(null) }
    var costeando by remember { mutableStateOf<DeudaProveedor?>(null) }
    val d = cargar(vm, version, vm.tick) { it.pagosPendientes() }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Opciones(listOf("clientes" to "Nos deben", "proveedores" to "Debemos"), pestana, { pestana = it }) }
        item { d.mostrar(vm) { x ->
            if (pestana == "clientes") Tarjeta { Dato("Total por cobrar", dinero(x.clientes.total)); Dato("Vencido", dinero(x.clientes.vencido)) }
            else Tarjeta { Dato("Total por pagar", dinero(x.proveedores.total)); if (x.proveedores.sinCosto > 0) Text("${x.proveedores.sinCosto} pedido(s) recibidos sin costo capturado.", fontSize = 12.sp, color = MaterialTheme.colorScheme.error) } } }
        if (pestana == "clientes") {
            items(d.valor?.clientes?.registros.orEmpty(), key = { it.folio }) { r -> Tarjeta(onClick = { cobrar = r }) {
                Text("${r.folioTexto.ifBlank { "Folio ${r.folio}" }} · ${r.cliente.ifBlank { "sin cliente" }}")
                Dato("Saldo", dinero(r.saldo)); Dato("Total / pagado", "${dinero(r.total)} / ${dinero(r.pagado)}")
                r.fechaPromesa?.let { Dato("Promete pagar", it) }
                if (r.vencido) Etiqueta("agotado", "Vencido")
                if (r.entrega == "domicilio") Text("Envío a domicilio", fontSize = 12.sp) } }
            if (d.valor != null && d.valor!!.clientes.registros.isEmpty()) item { Vacio("Nadie te debe nada.") }
        } else {
            items(d.valor?.proveedores?.registros.orEmpty(), key = { it.ordenId }) { r -> Tarjeta(onClick = { if (r.costoTotal == null) costeando = r else pagarA = r }) {
                Text("Pedido ${r.ordenId} · ${r.proveedor.ifBlank { "proveedor" }}")
                Dato("Recibido", "${r.recibido}/${r.pedido}")
                if (r.costoTotal == null) Text("Toca para capturar el costo.", color = MaterialTheme.colorScheme.error, fontSize = 13.sp)
                else { Dato("Costo / pagado", "${dinero(r.costoTotal)} / ${dinero(r.pagado)}"); Dato("Saldo", dinero(r.saldo ?: 0.0)) }
                r.fechaPagoAprox?.let { Dato("Pago aprox.", it) }
                if (r.vencido) Etiqueta("agotado", "Vencido") } }
            if (d.valor != null && d.valor!!.proveedores.registros.isEmpty()) item { Vacio("No hay pedidos pendientes de pago.") }
        }
    }
    cobrar?.let { r -> DialogoMonto("Cobrar ${r.folioTexto}", "Saldo ${dinero(r.saldo)}", r.saldo, { cobrar = null }) { monto, metodo, nota ->
        vm.accion(scope) { vm.api.registrarPago(r.folio, monto, metodo, nota); vm.avisar("Pago registrado"); cobrar = null; version++ } } }
    pagarA?.let { r -> DialogoMonto("Pagar pedido ${r.ordenId}", "Saldo ${dinero(r.saldo ?: 0.0)}", r.saldo ?: 0.0, { pagarA = null }, extra = { TextButton({ costeando = r; pagarA = null }) { Text("Cambiar costo") } }) { monto, metodo, nota ->
        vm.accion(scope) { vm.api.pagarPedido(r.ordenId, monto, metodo, nota); vm.avisar("Pago registrado"); pagarA = null; version++ } } }
    costeando?.let { r -> DialogoCosto(r, { costeando = null }) { costo, fecha ->
        vm.accion(scope) { vm.api.fijarCostoPedido(r.ordenId, costo, fecha); vm.avisar("Costo guardado"); costeando = null; version++ } } }
}

@Composable
private fun DialogoMonto(titulo: String, info: String, sugerido: Double, alCerrar: () -> Unit, extra: @Composable () -> Unit = {}, alGuardar: (Double, String, String) -> Unit) {
    var monto by remember { mutableStateOf(if (sugerido > 0) "%.2f".format(sugerido) else "") }
    var metodo by remember { mutableStateOf("efectivo") }
    var nota by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = alCerrar, title = { Text(titulo) },
        text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { Text(info); CampoTexto(monto, { monto = it }, "Monto", teclado = KeyboardType.Decimal)
            Opciones(METODOS, metodo, { metodo = it }); CampoTexto(nota, { nota = it }, "Nota (opcional)"); extra() } },
        confirmButton = { TextButton({ alGuardar(numero(monto)!!, metodo, nota) }, enabled = (numero(monto) ?: 0.0) > 0) { Text("Registrar pago") } },
        dismissButton = { TextButton(alCerrar) { Text("Cancelar") } })
}

@Composable
private fun DialogoCosto(r: DeudaProveedor, alCerrar: () -> Unit, alGuardar: (Double, String?) -> Unit) {
    var costo by remember { mutableStateOf(r.costoTotal?.let { "%.2f".format(it) } ?: "") }
    var fecha by remember { mutableStateOf(r.fechaPagoAprox ?: "") }
    AlertDialog(onDismissRequest = alCerrar, title = { Text("Costo del pedido ${r.ordenId}") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { CampoTexto(costo, { costo = it }, "Costo total", teclado = KeyboardType.Decimal); CampoTexto(fecha, { fecha = it }, "Fecha aproximada de pago (AAAA-MM-DD)") } },
        confirmButton = { TextButton({ alGuardar(numero(costo)!!, fecha.ifBlank { null }) }, enabled = (numero(costo) ?: -1.0) >= 0) { Text("Guardar") } },
        dismissButton = { TextButton(alCerrar) { Text("Cancelar") } })
}
