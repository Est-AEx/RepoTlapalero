package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.clickable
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
fun PantallaInventario(vm: AppVM) {
    val titulos = listOf("Existencias", "Alertas", "Por pedir", "Pedidos realizados", "Ingreso de pedidos", "Sugerencias de stock")
    Column(Modifier.fillMaxSize()) {
        ScrollableTabRow(selectedTabIndex = vm.inventarioTab, edgePadding = 8.dp, containerColor = MaterialTheme.colorScheme.surface) {
            titulos.forEachIndexed { i, t -> Tab(selected = vm.inventarioTab == i, onClick = { vm.inventarioTab = i }, text = { Text(t, maxLines = 1) }) }
        }
        Box(Modifier.weight(1f)) {
            when (vm.inventarioTab) {
                TAB_EXISTENCIAS -> TabExistencias(vm)
                TAB_ALERTAS -> TabAlertas(vm)
                TAB_POR_PEDIR -> TabPorPedir(vm)
                TAB_PEDIDOS -> TabPedidos(vm)
                TAB_SUGERENCIAS -> TabSugerencias(vm)
                else -> PantallaIngreso(vm)
            }
        }
    }
}

// ------------------------------------------------------------------------------------------ Existencias
@Composable
private fun TabExistencias(vm: AppVM) {
    var filtro by remember { mutableStateOf("") }
    var soloAlertas by remember { mutableStateOf(false) }
    var elegido by remember { mutableStateOf<String?>(null) }
    var escaneando by remember { mutableStateOf(false) }
    val lista = cargar(vm, filtro, soloAlertas) { it.inventario(filtro.trim(), soloAlertas) }
    ListaDetalle(elegido, { elegido = null }, lista = {
        Column(Modifier.fillMaxSize()) {
            Column(Modifier.padding(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                CampoBuscar(filtro, { filtro = it }, etiqueta = "Filtrar por código (ej. 00)")
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                    FilterChip(soloAlertas, { soloAlertas = !soloAlertas }, { Text("Solo con alerta") })
                    FilterChip(escaneando, { escaneando = !escaneando }, { Text("Escanear +1") })
                }
                if (escaneando) EscanearMas(vm)
            }
            lista.mostrar(vm, vacio = "No hay artículos controlados todavía. Da de alta existencias desde el detalle de un producto.") { l ->
                LazyColumn { items(l, key = { it.codigo }) { f ->
                    Row(Modifier.fillMaxWidth().clickable { elegido = f.codigo }.padding(horizontal = 12.dp, vertical = 10.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Column(Modifier.weight(1f)) { Text(f.descripcion, maxLines = 2); Text("${f.codigo} · mínimo ${f.minimo ?: "—"}${if (f.minimoPropio) "" else " (global)"}", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                            if (f.nota.isNotBlank()) Text("📝 ${f.nota}", fontSize = 12.sp, maxLines = 2, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                        if (f.nivel == "agotado" || f.nivel == "bajo") Etiqueta(rolNivel(f.nivel), if (f.nivel == "agotado") "Agotado" else "Bajo")
                        Existencia(f.existencia)
                    }
                    HorizontalDivider()
                } }
            }
        }
    }, detalle = { c -> DetalleInventario(vm, c, alVolver = { elegido = null }) }, sinSeleccion = "Elige un artículo para ajustar su existencia")
}

/** Escaneo +1: cada lectura suma una pieza. La llave de la solicitud es nueva por lectura (dos lecturas del mismo código = dos piezas). */
@Composable
private fun EscanearMas(vm: AppVM) {
    val scope = rememberCoroutineScope()
    var ultimo by remember { mutableStateOf<Escaneo?>(null) }
    var pendiente by remember { mutableStateOf<Pair<String, String>?>(null) }     // código leído + su llave, por si hubo que reintentar
    PanelEscaneo({ texto ->
        val llave = pendiente?.takeIf { it.first == texto }?.second ?: nuevaSolicitud()
        pendiente = texto to llave
        vm.accionNota(scope) { n -> ultimo = vm.api.escanear(texto, llave, nota = n.values.firstOrNull().orEmpty()); pendiente = null }
    }, alto = 150)
    ultimo?.let { e ->
        if (e.ok) Etiqueta(if (e.alerta != null) "bajo" else "ok", "+${e.cantidad} ${e.descripcion.ifBlank { e.codigo }}: ${e.antes ?: 0} → ${e.despues}${e.alerta?.let { " · $it" } ?: ""}")
        else Etiqueta("error", e.mensaje.ifBlank { "No se reconoció ${e.texto}" })
    }
}

@Composable
private fun DetalleInventario(vm: AppVM, codigo: String, alVolver: () -> Unit) {
    val scope = rememberCoroutineScope()
    val prod = cargar(vm, codigo) { it.producto(codigo) }
    val movs = cargar(vm, codigo) { it.movimientos(codigo) }
    var delta by remember(codigo) { mutableIntStateOf(0) }
    var motivo by remember(codigo) { mutableStateOf("") }
    var minimo by remember(codigo) { mutableStateOf("") }
    var conteo by remember(codigo) { mutableStateOf("") }
    var quitar by remember { mutableStateOf(false) }
    val fila = cargar(vm, codigo) { it.inventario(codigo) }
    var nota by remember(codigo) { mutableStateOf<String?>(null) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { BotonVolver(alVolver = alVolver) }
        item { Tarjeta { Titulo("Nota de producto")
            val actual = fila.valor?.firstOrNull { it.codigo == codigo }?.nota.orEmpty()
            CampoTexto(nota ?: actual, { nota = it.take(300) }, "Dónde está guardado, para quién es…")
            Boton("Guardar nota", Modifier.padding(top = 6.dp), primario = false, habilitado = nota != null && nota != actual) { vm.accion(scope) { vm.api.fijarNota(codigo, nota.orEmpty()); nota = null; vm.avisar("Nota guardada") } } } }
        item { prod.mostrar(vm) { p -> Tarjeta { Text(p.nombre, style = MaterialTheme.typography.titleMedium); Text(p.codigo, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(verticalAlignment = Alignment.CenterVertically) { Text("En existencia: "); Existencia(p.existencia) }
            Dato("Mínimo", p.minimo?.toString() ?: "—") } } }
        item { Tarjeta { Titulo("Sumar o restar piezas")
            Cantidad(kotlin.math.abs(delta), { delta = if (delta < 0) -it else it }, minimo = 0)
            Opciones(listOf(1 to "Sumar", -1 to "Restar"), if (delta < 0) -1 else 1, { s -> delta = kotlin.math.abs(delta) * s })
            CampoTexto(motivo, { motivo = it }, "Motivo (merma, devolución…)", Modifier.padding(top = 6.dp))
            Boton("Aplicar ${if (delta >= 0) "+" else ""}$delta", Modifier.fillMaxWidth().padding(top = 6.dp), habilitado = delta != 0) {
                vm.accionNota(scope) { n -> val r = vm.api.ajustar(codigo, delta, motivo.ifBlank { "ajuste" }, nota = n[codigo].orEmpty()); delta = 0; motivo = ""; vm.avisar("Existencia: ${r.existencia}") } } } }
        item { Tarjeta { Titulo("Conteo físico")
            CampoTexto(conteo, { conteo = it }, "Existencia real contada", teclado = androidx.compose.ui.text.input.KeyboardType.Number)
            Boton("Fijar existencia", Modifier.padding(top = 6.dp), habilitado = enteroDe(conteo) != null) { vm.accionNota(scope) { n -> vm.api.controlar(codigo, enteroDe(conteo), null, false, n[codigo].orEmpty()); conteo = ""; vm.avisar("Existencia fijada") } }
            HorizontalDivider(Modifier.padding(vertical = 8.dp))
            CampoTexto(minimo, { minimo = it }, "Mínimo propio (vacío = usar el global)", teclado = androidx.compose.ui.text.input.KeyboardType.Number)
            Boton("Guardar mínimo", Modifier.padding(top = 6.dp), primario = false) { vm.accion(scope) { vm.api.controlar(codigo, null, enteroDe(minimo), true); minimo = ""; vm.avisar("Mínimo guardado") } } } }
        item { Titulo("Movimientos") }
        item { movs.mostrar(vm, vacio = "Sin movimientos") { l -> Column { l.forEach { m ->
            Row(Modifier.padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Text(m.motivo.ifBlank { "movimiento" }); Text(fechaCorta(m.fecha) + if (m.referencia.isNotBlank()) " · ${m.referencia}" else "", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                Text((if (m.delta > 0) "+" else "") + m.delta, fontWeight = FontWeight.Bold, color = if (m.delta >= 0) LocalTema.current.stockSi else LocalTema.current.stockNo); Text("  → ${m.resultante}", Modifier.width(60.dp)) }
            HorizontalDivider() } } } }
        item { TextButton({ quitar = true }) { Text("Dejar de controlar este artículo", color = MaterialTheme.colorScheme.error) } }
    }
    if (quitar) Confirmar("Dejar de controlar", "Se quitará $codigo del inventario controlado (el historial se conserva).", "Quitar", { quitar = false; vm.accion(scope) { vm.api.dejarDeControlar(codigo); alVolver() } }, { quitar = false })
}

// ------------------------------------------------------------------------------------------ Alertas
@Composable
private fun TabAlertas(vm: AppVM) {
    val a = cargar(vm) { it.alertas() }
    var minimoGlobal by remember { mutableStateOf("") }
    val scope = rememberCoroutineScope()
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item { a.mostrar(vm, vacio = "Sin alertas: todo en nivel.") { _ -> } }
        items(a.valor.orEmpty()) { x -> Tarjeta { Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Etiqueta(rolNivel(x.nivel), if (x.nivel == "agotado") "Agotado" else "Por agotarse"); Text(x.descripcion, Modifier.weight(1f), maxLines = 2); Existencia(x.existencia) }
            Text("${x.codigo} · mínimo ${x.minimo} · sugerido pedir ${x.cantidadSugerida}", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) } }
        item { Tarjeta { Titulo("Mínimo global"); Text("Se usa en los artículos que no tienen mínimo propio.", fontSize = 13.sp)
            CampoTexto(minimoGlobal, { minimoGlobal = it }, "Piezas", teclado = androidx.compose.ui.text.input.KeyboardType.Number)
            Boton("Guardar", Modifier.padding(top = 6.dp), habilitado = enteroDe(minimoGlobal) != null) { vm.accion(scope) { vm.api.minimoGlobal(enteroDe(minimoGlobal)!!); minimoGlobal = ""; vm.avisar("Mínimo global guardado") } } } }
    }
}

// ------------------------------------------------------------------------------------------ Lista de "por pedir"
@Composable
private fun TabPorPedir(vm: AppVM) {
    val scope = rememberCoroutineScope()
    val l = cargar(vm) { it.listaPedidos() }
    val prov = cargar(vm) { it.proveedores() }
    var crear by remember { mutableStateOf(false) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item { Text("Lo que el sistema sugiere pedir porque se agotó o va a agotarse. Convierte la lista en un pedido a tu proveedor y, cuando llegue, regístralo en «Ingreso de pedidos».", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        item { Boton("Crear pedido a proveedor con esta lista", Modifier.fillMaxWidth(), habilitado = l.valor?.any { it.estado == "pendiente" } == true) { crear = true } }
        item { l.mostrar(vm, vacio = "No hay nada por pedir.") { _ -> } }
        items(l.valor.orEmpty(), key = { it.codigo }) { p ->
            var cant by remember(p.codigo, p.cantidad) { mutableIntStateOf(p.cantidad) }
            Tarjeta { Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Column(Modifier.weight(1f)) { Text(p.descripcion, maxLines = 2); Text("${p.codigo} · existencia ${p.existencia} / mínimo ${p.minimo}", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                Etiqueta(if (p.estado == "pendiente") "aviso" else "info", if (p.estado == "pendiente") "Por pedir" else "Pedido") }
                Row(verticalAlignment = Alignment.CenterVertically) { Text("Pedir:", Modifier.padding(end = 8.dp)); Cantidad(cant, { cant = it }, minimo = 1)
                    TextButton({ vm.accion(scope) { vm.api.cantidadPedido(p.codigo, cant) } }, enabled = cant != p.cantidad) { Text("Guardar") } }
                Row { TextButton({ vm.accion(scope) { vm.api.marcarPedido(p.codigo, p.estado == "pendiente") } }) { Text(if (p.estado == "pendiente") "Marcar como pedido" else "Desmarcar") }
                    TextButton({ vm.accion(scope) { vm.api.quitarPedido(p.codigo) } }) { Text("Quitar") } } } }
    }
    if (crear) {
        var provId by remember { mutableStateOf<Int?>(null) }
        AlertDialog(onDismissRequest = { crear = false }, title = { Text("Crear pedido") },
            text = { Column(verticalArrangement = Arrangement.spacedBy(8.dp)) { Text("¿A qué proveedor?")
                prov.valor.orEmpty().forEach { p -> Row(Modifier.fillMaxWidth().clickable { provId = p.id }, verticalAlignment = Alignment.CenterVertically) { RadioButton(provId == p.id, { provId = p.id }); Text(p.nombre) } }
                Row(Modifier.fillMaxWidth().clickable { provId = null }, verticalAlignment = Alignment.CenterVertically) { RadioButton(provId == null, { provId = null }); Text("Sin proveedor") } } },
            confirmButton = { TextButton({ crear = false; vm.accion(scope) { val o = vm.api.crearPedido(null, provId); vm.avisar("Pedido #${o.id} creado"); vm.inventarioTab = TAB_PEDIDOS } }) { Text("Crear") } },
            dismissButton = { TextButton({ crear = false }) { Text("Cancelar") } })
    }
}

// ------------------------------------------------------------------------------------------ Pedidos realizados
@Composable
private fun TabPedidos(vm: AppVM) {
    var verCerrados by remember { mutableStateOf(false) }
    var elegido by remember { mutableStateOf<Int?>(null) }
    val l = cargar(vm, verCerrados) { it.pedidos(pendientes = !verCerrados) }
    ListaDetalle(elegido, { elegido = null }, lista = {
        Column(Modifier.fillMaxSize()) {
            Row(Modifier.padding(8.dp)) { FilterChip(verCerrados, { verCerrados = !verCerrados }, { Text("Incluir cerrados y cancelados") }) }
            l.mostrar(vm, vacio = "No hay pedidos pendientes.") { lista -> LazyColumn(Modifier.padding(horizontal = 8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) { items(lista, key = { it.id }) { o ->
                Tarjeta(onClick = { elegido = o.id }, seleccionada = elegido == o.id) {
                    Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Text("#${o.id} · ${o.proveedor.ifBlank { "sin proveedor" }}", Modifier.weight(1f), fontWeight = FontWeight.SemiBold)
                        if (o.faltoMaterial) Etiqueta("aviso", "FALTÓ MATERIAL") else Etiqueta(if (o.estado == "abierta") "info" else "ok", o.etiqueta.ifBlank { o.estado }) }
                    Text("${fechaCorta(o.fecha)} · faltan ${o.faltanTotal} pzas", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) } } } }
        }
    }, detalle = { id -> DetallePedido(vm, id, alVolver = { elegido = null }) }, sinSeleccion = "Elige un pedido")
}

@Composable
private fun DetallePedido(vm: AppVM, id: Int, alVolver: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val o = cargar(vm, id) { it.pedido(id) }
    val rec = cargar(vm) { it.recordatorios() }
    var cerrar by remember { mutableStateOf(false) }
    var cancelar by remember { mutableStateOf(false) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { BotonVolver(alVolver = alVolver) }
        item { o.mostrar(vm) { p -> Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Tarjeta { Row(verticalAlignment = Alignment.CenterVertically) { Text("Pedido #${p.id}", Modifier.weight(1f), style = MaterialTheme.typography.titleMedium)
                if (p.faltoMaterial) Etiqueta("aviso", "FALTÓ MATERIAL") else Etiqueta("info", p.etiqueta.ifBlank { p.estado }) }
                Dato("Proveedor", p.proveedor.ifBlank { "—" }); Dato("Fecha", fechaCorta(p.fecha)); if (p.nota.isNotBlank()) Dato("Nota", p.nota) }
            Titulo("Material")
            p.renglones.forEach { r -> Tarjeta { Text(r.descripcion.ifBlank { r.codigo }, fontWeight = FontWeight.Medium)
                Text("${r.codigo} · pedidas ${r.pedida} · recibidas ${r.recibida}" + (if (r.faltan > 0) " · FALTAN ${r.faltan}" else "") + (if (r.deMas > 0) " · ${r.deMas} de más" else ""), fontSize = 13.sp,
                    color = if (r.faltan > 0) MaterialTheme.colorScheme.error else MaterialTheme.colorScheme.onSurfaceVariant) } }
            if (p.estado == "abierta") {
                rec.valor?.firstOrNull { it.ordenId == p.id }?.let { r -> Boton("Recordar al proveedor", Modifier.fillMaxWidth(), primario = false) { compartirTexto(ctx, r.texto, "Recordatorio a ${r.proveedor}") } }
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Boton("Dar por cerrado", Modifier.weight(1f), primario = false) { cerrar = true }
                    if (p.renglones.none { it.recibida > 0 }) Boton("Cancelar pedido", Modifier.weight(1f), primario = false) { cancelar = true } }
                Text("Para registrar lo que llegó, usa la pestaña «Ingreso de pedidos».", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Boton("Registrar llegada de este pedido", Modifier.fillMaxWidth()) { vm.inventarioTab = TAB_INGRESO }
            }
            Titulo("Registro"); if (p.log.isEmpty()) Text("Sin movimientos todavía.", color = MaterialTheme.colorScheme.onSurfaceVariant)
            p.log.forEach { e -> Column { Text(e.detalle.ifBlank { e.tipo }, fontSize = 14.sp); Text(fechaCorta(e.fecha), fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant); HorizontalDivider(Modifier.padding(top = 4.dp)) } }
        } } }
    }
    if (cerrar) Confirmar("Dar por cerrado", "El pedido se cierra aunque falte material (el proveedor ya no lo surtirá). Queda anotado en el registro.", "Cerrar", { cerrar = false; vm.accion(scope) { vm.api.cerrarPedido(id, "cerrado desde la app"); vm.avisar("Pedido cerrado") } }, { cerrar = false })
    if (cancelar) Confirmar("Cancelar pedido", "Aún no llegó nada de este pedido. ¿Cancelarlo?", "Cancelar pedido", { cancelar = false; vm.accion(scope) { vm.api.cancelarPedido(id, "cancelado desde la app"); vm.avisar("Pedido cancelado") } }, { cancelar = false })
}
