package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.runtime.snapshots.SnapshotStateMap
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

/** Una fila del cotejo: lo pedido (si hay pedido), lo que ya había llegado antes y lo que llega ahora. */
private data class FilaCotejo(val codigo: String, val descripcion: String, val pedida: Int, val yaRecibida: Int, val noPedido: Boolean)

/**
 * INGRESO DE PEDIDOS — registrar la llegada de mercancía.
 * 1) Elegir a qué pedido corresponde (o "sin pedido"). 2) Escanear/teclear lo que llega y ajustar cantidades: la pantalla va cotejando.
 * 3) Confirmar: el servidor suma al inventario, deja en el registro lo que llegó de más o fuera de pedido y, si faltó algo,
 * el pedido queda abierto con la etiqueta FALTÓ MATERIAL para recordar al proveedor.
 */
@Composable
fun PantallaIngreso(vm: AppVM) {
    val pedidos = cargar(vm) { it.pedidos(pendientes = true) }
    var orden by remember { mutableStateOf<Orden?>(null) }
    var elegido by remember { mutableStateOf(false) }          // ya se decidió pedido o "sin pedido"
    var resultado by remember { mutableStateOf<ResultadoRecepcion?>(null) }

    when {
        resultado != null -> ResultadoIngreso(resultado!!, alNuevo = { resultado = null; orden = null; elegido = false })
        !elegido -> ElegirPedido(vm, pedidos, alElegir = { o -> orden = o; elegido = true })
        else -> Cotejo(vm, orden, alVolver = { elegido = false; orden = null }, alTerminar = { resultado = it })
    }
}

@Composable
private fun ElegirPedido(vm: AppVM, pedidos: Cargador<List<Orden>>, alElegir: (Orden?) -> Unit) {
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Text("¿Esta mercancía corresponde a un pedido que ya hiciste?", style = MaterialTheme.typography.titleMedium) }
        item { Tarjeta(onClick = { alElegir(null) }) { Text("Ingreso sin pedido", fontWeight = FontWeight.SemiBold); Text("Material que llegó sin un pedido específico. Se agrega al inventario y queda en el registro.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp) } }
        item { Titulo("Pedidos realizados pendientes") }
        item { pedidos.mostrar(vm, vacio = "No hay pedidos pendientes. Puedes registrar un ingreso sin pedido.") { _ -> } }
        items(pedidos.valor.orEmpty()) { o ->
            Tarjeta(onClick = { alElegir(o) }) {
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Text("Pedido #${o.id} · ${o.proveedor.ifBlank { "sin proveedor" }}", fontWeight = FontWeight.SemiBold, modifier = Modifier.weight(1f))
                    if (o.faltoMaterial) Etiqueta("aviso", "FALTÓ MATERIAL")
                }
                Text("${fechaCorta(o.fecha)} · faltan ${o.faltanTotal} pzas en ${o.renglones.count { it.faltan > 0 }} artículos", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp)
            }
        }
    }
}

@Composable
private fun Cotejo(vm: AppVM, ordenResumen: Orden?, alVolver: () -> Unit, alTerminar: (ResultadoRecepcion) -> Unit) {
    val scope = rememberCoroutineScope()
    val detalle = cargar(vm, ordenResumen?.id) { api -> ordenResumen?.let { api.pedido(it.id) } }
    val llegan = remember { mutableStateMapOf<String, Int>() }
    val extra = remember { mutableStateMapOf<String, String>() }        // código → descripción de lo que no estaba en el pedido
    var camara by remember { mutableStateOf(true) }
    var buscar by remember { mutableStateOf(false) }
    var ocupado by remember { mutableStateOf(false) }
    var confirmando by remember { mutableStateOf(false) }
    var noReconocido by remember { mutableStateOf<String?>(null) }
    var intento by remember { mutableStateOf<Pair<String, List<Pair<String, Int>>>?>(null) }
    var ultimo by remember { mutableStateOf("") }

    val orden = detalle.valor
    val filas: List<FilaCotejo> = (orden?.renglones.orEmpty().map { FilaCotejo(it.codigo, it.descripcion, it.pedida, it.recibida, false) } +
        extra.map { (c, d) -> FilaCotejo(c, d, 0, 0, true) }.filter { e -> orden?.renglones.orEmpty().none { it.codigo == e.codigo } })

    fun sumar(codigo: String, descripcion: String?, n: Int = 1) {
        if (filas.none { it.codigo == codigo } && descripcion != null) extra[codigo] = descripcion
        llegan[codigo] = ((llegan[codigo] ?: 0) + n).coerceAtLeast(0)
    }

    fun leer(texto: String) {
        scope.launchSeguro(vm) {
            val r = vm.api.resolver(texto)
            if (!r.reconocido || r.codigo.isEmpty()) { noReconocido = texto; ultimo = ""; return@launchSeguro }
            sumar(r.codigo, r.descripcion.ifBlank { r.codigo })
            ultimo = "+1 ${r.descripcion.ifBlank { r.codigo }}"
        }
    }

    Column(Modifier.fillMaxSize()) {
        Row(Modifier.fillMaxWidth().padding(horizontal = 8.dp), verticalAlignment = Alignment.CenterVertically) {
            TextButton(alVolver) { Text("← Cambiar pedido") }
            Spacer(Modifier.weight(1f))
            Text(if (ordenResumen == null) "Sin pedido" else "Pedido #${ordenResumen.id} · ${ordenResumen.proveedor}", fontWeight = FontWeight.SemiBold, modifier = Modifier.padding(end = 8.dp))
        }
        LazyColumn(Modifier.weight(1f).padding(horizontal = 12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
            item { PanelEscaneo(::leer, camaraInicial = camara, alto = 170) }
            if (ultimo.isNotEmpty()) item { Etiqueta("ok", ultimo) }
            item { OutlinedButton({ buscar = true }, Modifier.fillMaxWidth()) { Text("Agregar artículo buscándolo por nombre") } }
            item { Titulo(if (ordenResumen == null) "Lo que está llegando" else "Cotejo contra el pedido") }
            if (filas.isEmpty()) item { Vacio("Escanea o busca lo que llegó.") }
            items(filas, key = { it.codigo }) { f ->
                val n = llegan[f.codigo] ?: 0
                val faltan = (f.pedida - f.yaRecibida).coerceAtLeast(0)
                val estado = when { f.noPedido -> "no_pedido"; n == 0 -> "falta"; n < faltan -> "parcial"; n == faltan -> "completo"; else -> "de_mas" }
                Tarjeta(seleccionada = false) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Column(Modifier.weight(1f)) {
                            Text(f.descripcion.ifBlank { f.codigo }, maxLines = 2, fontWeight = FontWeight.Medium)
                            Text(f.codigo + if (!f.noPedido) "  ·  pedidas ${f.pedida}, ya recibidas ${f.yaRecibida}, faltan $faltan" else "", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                        }
                        when (estado) {
                            "completo" -> Etiqueta("ok", "Completo"); "parcial" -> Etiqueta("aviso", "Falta ${faltan - n}")
                            "de_mas" -> Etiqueta("info", "+${n - faltan} de más"); "no_pedido" -> Etiqueta("info", "Fuera de pedido")
                            else -> if (ordenResumen != null) Etiqueta("agotado", "Falta") else {}
                        }
                    }
                    Row(Modifier.padding(top = 6.dp), verticalAlignment = Alignment.CenterVertically) {
                        Text("Llegaron:", Modifier.padding(end = 8.dp)); Cantidad(n, { llegan[f.codigo] = it })
                        Spacer(Modifier.weight(1f))
                        if (f.noPedido) TextButton({ extra.remove(f.codigo); llegan.remove(f.codigo) }) { Text("Quitar") }
                        else if (faltan > 0 && n != faltan) TextButton({ llegan[f.codigo] = faltan }) { Text("Llegó todo") }
                    }
                }
            }
        }
        val total = llegan.values.sum()
        Surface(tonalElevation = 3.dp) {
            Row(Modifier.fillMaxWidth().padding(12.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(12.dp)) {
                Text("$total pzas", fontWeight = FontWeight.Bold)
                Boton(if (ocupado) "Registrando…" else "Registrar llegada", Modifier.weight(1f), habilitado = total > 0 && !ocupado) { confirmando = true }
            }
        }
    }

    if (buscar) AlertDialog(onDismissRequest = { buscar = false }, title = { Text("Agregar artículo") },
        text = { BuscadorProducto(vm, { c -> sumar(c.codigo, c.nombre); buscar = false }) }, confirmButton = {}, dismissButton = { TextButton({ buscar = false }) { Text("Cerrar") } })

    noReconocido?.let { cod -> VincularCodigo(vm, cod, alCerrar = { noReconocido = null }, alVincular = { c, d -> sumar(c, d); noReconocido = null }) }

    if (confirmando) {
        val lineas = llegan.filterValues { it > 0 }.map { it.key to it.value }
        val deMas = filas.filter { !it.noPedido && (llegan[it.codigo] ?: 0) > (it.pedida - it.yaRecibida).coerceAtLeast(0) }
        val faltan = if (orden == null) emptyList() else filas.filter { !it.noPedido && (llegan[it.codigo] ?: 0) < (it.pedida - it.yaRecibida).coerceAtLeast(0) }
        val fuera = filas.filter { it.noPedido && (llegan[it.codigo] ?: 0) > 0 }
        AlertDialog(onDismissRequest = { confirmando = false }, title = { Text("Confirmar llegada") },
            text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                Text("Se sumarán ${lineas.sumOf { it.second }} piezas al inventario.")
                if (deMas.isNotEmpty()) Text("Llegaron de más: " + deMas.joinToString { "${it.descripcion.ifBlank { it.codigo }} (+${(llegan[it.codigo] ?: 0) - (it.pedida - it.yaRecibida).coerceAtLeast(0)})" })
                if (fuera.isNotEmpty()) Text("Fuera del pedido: " + fuera.joinToString { it.descripcion.ifBlank { it.codigo } })
                if (faltan.isNotEmpty()) Text("Faltan por llegar: " + faltan.joinToString { "${it.descripcion.ifBlank { it.codigo }} (${(it.pedida - it.yaRecibida) - (llegan[it.codigo] ?: 0)})" } + ". El pedido quedará abierto con la etiqueta FALTÓ MATERIAL.", color = MaterialTheme.colorScheme.error)
            } },
            confirmButton = { TextButton({
                confirmando = false
                // La misma llave solo se reutiliza si es EXACTAMENTE la misma llegada (reintento tras un corte); si cambió algo, llave nueva.
                val id = intento?.takeIf { it.second == lineas }?.first ?: nuevaSolicitud()
                intento = id to lineas
                vm.accionNota(scope, { ocupado = it }) { n -> val r = vm.api.registrarLlegada(lineas, ordenResumen?.id, id, notas = n); intento = null; alTerminar(r) }
            }) { Text("Registrar") } },
            dismissButton = { TextButton({ confirmando = false }) { Text("Revisar") } })
    }
}

/** Código de barras desconocido: se puede vincular a un artículo interno ahí mismo. */
@Composable
private fun VincularCodigo(vm: AppVM, codigo: String, alCerrar: () -> Unit, alVincular: (String, String) -> Unit) {
    val scope = rememberCoroutineScope()
    AlertDialog(onDismissRequest = alCerrar, title = { Text("Código no reconocido") },
        text = { Column { Text("El código $codigo no está en el sistema. Elige a qué artículo corresponde y se guardará para la próxima vez.")
            BuscadorProducto(vm, { c -> vm.accion(scope) {
                vm.api.agregarExterno(codigo, c.nombre, codigoInterno = c.codigo); alVincular(c.codigo, c.nombre) } }) } },
        confirmButton = {}, dismissButton = { TextButton(alCerrar) { Text("Omitir") } })
}

@Composable
private fun ResultadoIngreso(r: ResultadoRecepcion, alNuevo: () -> Unit) {
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Etiqueta("ok", if (r.repetida) "Esta llegada ya estaba registrada" else "Llegada registrada") }
        if (r.ordenId != null) item {
            if (r.completa == true) Text("Pedido #${r.ordenId} completo y cerrado.", fontWeight = FontWeight.SemiBold)
            else Tarjeta { Etiqueta("aviso", "FALTÓ MATERIAL"); Text("El pedido #${r.ordenId} sigue abierto. Faltan:", Modifier.padding(top = 6.dp))
                r.faltantes.forEach { Text("• ${it.faltan} × ${it.descripcion.ifBlank { it.codigo }}") }
                Text("Quedará en Pedidos realizados para recordarle al proveedor.", color = MaterialTheme.colorScheme.onSurfaceVariant, fontSize = 13.sp) }
        }
        item { Titulo("Se agregó al inventario") }
        items(r.lineas) { l -> Tarjeta { Row { Text(l.descripcion.ifBlank { l.codigo }, Modifier.weight(1f)); Text("+${l.cantidad}", fontWeight = FontWeight.Bold) }
            if (l.antes != null && l.despues != null) Text("Existencia ${l.antes} → ${l.despues}", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (l.deMas > 0) Etiqueta("info", "${l.deMas} de más, anotado en el registro"); if (l.noPedido) Etiqueta("info", "Fuera de pedido, anotado en el registro") } }
        if (r.alertas.isNotEmpty()) item { Titulo("Alertas de inventario") }
        items(r.alertas) { Text("• ${it.texto}") }
        item { Boton("Registrar otra llegada", Modifier.fillMaxWidth(), onClick = alNuevo) }
    }
}

/** Atajo: lanza una corrutina que muestra los errores en la barra inferior. */
fun kotlinx.coroutines.CoroutineScope.launchSeguro(vm: AppVM, bloque: suspend () -> Unit) { vm.accion(this) { bloque() } }
