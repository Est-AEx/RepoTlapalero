package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

@Composable
fun PantallaCarteras(vm: AppVM) {
    var cual by remember { mutableIntStateOf(0) }
    val nombre = if (cual == 0) "clientes" else "proveedores"
    var q by remember { mutableStateOf("") }
    var inactivos by remember { mutableStateOf(false) }
    var editando by remember { mutableStateOf<Contacto?>(null) }
    var creando by remember { mutableStateOf(false) }
    var elegido by remember { mutableStateOf<Int?>(null) }
    val l = cargar(vm, nombre, q, inactivos) { it.cartera(nombre, q, inactivos) }
    Column(Modifier.fillMaxSize()) {
        TabRow(cual) { listOf("Clientes", "Proveedores").forEachIndexed { i, t -> Tab(cual == i, { cual = i; elegido = null }, text = { Text(t) }) } }
        ListaDetalle(elegido, { elegido = null }, lista = {
            LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
                item { CampoBuscar(q, { q = it }, etiqueta = "Nombre, RFC, teléfono") }
                item { Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { FilterChip(inactivos, { inactivos = !inactivos }, { Text("Ver inactivos") }); Spacer(Modifier.weight(1f)); Button({ creando = true }) { Text("Nuevo") } } }
                item { l.mostrar(vm, vacio = "Aún no hay registros.") { _ -> } }
                items(l.valor.orEmpty(), key = { it.id }) { c -> Tarjeta(onClick = { elegido = c.id }, seleccionada = elegido == c.id) {
                    Text(c.nombre, style = MaterialTheme.typography.titleSmall); Text(listOf(c.rfc, c.telefono).filter { it.isNotBlank() }.joinToString(" · "), fontSize = 12.sp)
                    if (!c.esActivo) Etiqueta("aviso", "Inactivo") } }
            }
        }, detalle = { id -> DetalleContacto(vm, nombre, id, alVolver = { elegido = null }, alEditar = { editando = it }) }, sinSeleccion = "Elige un registro")
    }
    if (creando) FormularioContacto(vm, nombre, null) { creando = false }
    editando?.let { c -> FormularioContacto(vm, nombre, c) { editando = null } }
}

@Composable
private fun DetalleContacto(vm: AppVM, nombre: String, id: Int, alVolver: () -> Unit, alEditar: (Contacto) -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var version by remember { mutableIntStateOf(0) }
    val c = cargar(vm, nombre, id, version) { it.contacto(nombre, id) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { BotonVolver(alVolver = alVolver) }
        item { c.mostrar(vm) { x -> Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Tarjeta { Text(x.nombre, style = MaterialTheme.typography.titleMedium)
                listOf("RFC" to x.rfc, "Razón social" to x.razonSocial, "Régimen fiscal" to x.regimenFiscal, "Uso CFDI" to x.usoCfdi, "C.P. fiscal" to x.cpFiscal, "Correo" to x.email, "Teléfono" to x.telefono, "Dirección" to x.direccion, "Notas" to x.notas)
                    .filter { it.second.isNotBlank() }.forEach { Dato(it.first, it.second) } }
            if (nombre == "clientes") { if (x.faltaParaFactura.isNotEmpty()) Tarjeta { Etiqueta("aviso", "Faltan datos para facturar"); Text(x.faltaParaFactura.joinToString(), Modifier.padding(top = 4.dp)) }
                else Etiqueta("ok", "Datos completos para facturar") }
            if (nombre == "clientes") FichaClienteExtra(vm, x, alCambiar = { version++ })
            Boton("Editar", Modifier.fillMaxWidth()) { alEditar(x) }
            if (x.telefono.isNotBlank()) Boton("Llamar", Modifier.fillMaxWidth(), primario = false) { ctx.startActivity(android.content.Intent(android.content.Intent.ACTION_DIAL, android.net.Uri.parse("tel:${x.telefono}")).addFlags(android.content.Intent.FLAG_ACTIVITY_NEW_TASK)) }
            Boton(if (x.esActivo) "Desactivar" else "Reactivar", Modifier.fillMaxWidth(), primario = false) { vm.accion(scope) { vm.api.activarContacto(nombre, id, !x.esActivo) } }
        } } }
    }
}

@Composable
private fun FormularioContacto(vm: AppVM, nombre: String, c: Contacto?, alCerrar: () -> Unit) {
    val scope = rememberCoroutineScope()
    val cat = cargar(vm) { it.catalogosSat() }
    val campos = remember { mutableStateMapOf(
        "nombre" to (c?.nombre ?: ""), "rfc" to (c?.rfc ?: ""), "razon_social" to (c?.razonSocial ?: ""), "regimen_fiscal" to (c?.regimenFiscal ?: ""), "uso_cfdi" to (c?.usoCfdi ?: ""),
        "cp_fiscal" to (c?.cpFiscal ?: ""), "email" to (c?.email ?: ""), "telefono" to (c?.telefono ?: ""), "direccion" to (c?.direccion ?: ""), "notas" to (c?.notas ?: "")) }
    val etiquetas = listOf("nombre" to "Nombre", "rfc" to "RFC", "razon_social" to "Razón social (como en la constancia)", "cp_fiscal" to "C.P. fiscal", "email" to "Correo", "telefono" to "Teléfono", "direccion" to "Dirección", "notas" to "Notas")
    AlertDialog(onDismissRequest = alCerrar, title = { Text(if (c == null) "Nuevo" else "Editar") },
        text = { LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            items(etiquetas) { (k, t) -> CampoTexto(campos[k] ?: "", { campos[k] = it }, t, teclado = if (k == "telefono") KeyboardType.Phone else if (k == "email") KeyboardType.Email else KeyboardType.Text) }
            if (nombre == "clientes") {
                item { Text("Régimen fiscal: ${campos["regimen_fiscal"].orEmpty().ifBlank { "—" }}", fontSize = 13.sp)
                    cat.valor?.let { k -> Opciones(k.regimenes.map { it.clave to "${it.clave} ${it.nombre.take(24)}" }, campos["regimen_fiscal"] ?: "", { campos["regimen_fiscal"] = it }) } }
                item { Text("Uso de CFDI: ${campos["uso_cfdi"].orEmpty().ifBlank { "—" }}", fontSize = 13.sp)
                    cat.valor?.let { k -> Opciones(k.usosCfdi.map { it.clave to "${it.clave} ${it.nombre.take(24)}" }, campos["uso_cfdi"] ?: "", { campos["uso_cfdi"] = it }) } }
            } } },
        confirmButton = { TextButton({ vm.accion(scope) { val d = campos.toMap(); if (c == null) vm.api.crearContacto(nombre, d) else vm.api.editarContacto(nombre, c.id, d); vm.avisar("Guardado"); alCerrar() } }, enabled = !campos["nombre"].isNullOrBlank()) { Text("Guardar") } },
        dismissButton = { TextButton(alCerrar) { Text("Cancelar") } })
}


private val CREDITOS = listOf("no_habilitado" to "Sin crédito", "habilitado" to "Crédito habilitado", "a_revision" to "A revisión")

/** Crédito, direcciones de entrega (hasta 3, con mapa) y personas autorizadas (subrogados) de un cliente. */
@Composable
private fun FichaClienteExtra(vm: AppVM, x: Contacto, alCambiar: () -> Unit) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    val esRoot = vm.sesion?.esRoot == true
    var nota by remember(x.id, x.creditoNota) { mutableStateOf(x.creditoNota) }
    var nuevaDir by remember { mutableStateOf(false) }
    var nuevoSub by remember { mutableStateOf(false) }
    Tarjeta { Titulo("Crédito")
        Opciones(CREDITOS, x.credito, { e -> vm.accion(scope) { vm.api.cambiarCredito(x.id, e, nota); alCambiar() } })
        CampoTexto(nota, { nota = it }, "Nota del crédito (opcional)", Modifier.padding(top = 6.dp))
        if (nota != x.creditoNota) Boton("Guardar nota", Modifier.padding(top = 4.dp), primario = false) { vm.accion(scope) { vm.api.cambiarCredito(x.id, x.credito, nota); alCambiar() } }
        Text("Un cliente «a revisión» con pagos pendientes pide confirmación antes de venderle a crédito; «sin crédito» no permite ventas a cuenta ni con pago posterior.", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
    Tarjeta { Titulo("Direcciones de entrega (${x.direcciones.size}/3)")
        if (x.direcciones.isEmpty()) Text("Sin direcciones.", fontSize = 13.sp)
        x.direcciones.forEach { d -> Column(Modifier.padding(vertical = 4.dp)) {
            Text(d.titulo); if (d.referencia.isNotBlank()) Text("Ref.: ${d.referencia}", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                TextButton({ abrirMapa(ctx, d) }) { Text("Ver en el mapa") }
                TextButton({ vm.accion(scope) { vm.api.quitarDireccion(d.id); alCambiar() } }) { Text("Quitar") } } } }
        if (x.direcciones.size < 3) Boton("Agregar dirección", Modifier.padding(top = 4.dp), primario = false) { nuevaDir = true } }
    Tarjeta { Titulo("Personas autorizadas (subrogados)")
        if (x.subrogados.isEmpty()) Text("Sin personas autorizadas.", fontSize = 13.sp)
        x.subrogados.forEach { sb -> Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) {
            Column(Modifier.weight(1f)) { Text(sb.nombre); Text(listOf(sb.telefono, sb.notas).filter { it.isNotBlank() }.joinToString(" · "), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
            TextButton({ vm.accion(scope) { vm.api.quitarSubrogado(sb.id); alCambiar() } }) { Text("Quitar") } } }
        Boton("Agregar persona", Modifier.padding(top = 4.dp), primario = false) { nuevoSub = true } }
    if (nuevaDir) DialogoDireccion(vm, x.id, { nuevaDir = false }, alCambiar)
    if (nuevoSub) DialogoSubrogado(vm, x.id, { nuevoSub = false }, alCambiar)
}

@Composable
fun DialogoDireccion(vm: AppVM, clienteId: Int, alCerrar: () -> Unit, alGuardar: () -> Unit) {
    val scope = rememberCoroutineScope()
    var etiqueta by remember { mutableStateOf("") }; var dir by remember { mutableStateOf("") }; var ref by remember { mutableStateOf("") }
    var lat by remember { mutableStateOf("") }; var lng by remember { mutableStateOf("") }
    val coordOk = (lat.isBlank() && lng.isBlank()) || (numero(lat) != null && numero(lng) != null)
    AlertDialog(onDismissRequest = alCerrar, title = { Text("Nueva dirección") },
        text = { LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            item { CampoTexto(etiqueta, { etiqueta = it }, "Etiqueta (Casa, Obra…)") }
            item { CampoTexto(dir, { dir = it }, "Dirección") }
            item { CampoTexto(ref, { ref = it }, "Referencia (opcional)") }
            item { Text("Coordenadas opcionales (en Google Maps: mantén presionado el punto y copia los números).", fontSize = 12.sp) }
            item { Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) { CampoTexto(lat, { lat = it }, "Latitud", Modifier.weight(1f), teclado = KeyboardType.Decimal); CampoTexto(lng, { lng = it }, "Longitud", Modifier.weight(1f), teclado = KeyboardType.Decimal) } }
        } },
        confirmButton = { TextButton({ vm.accion(scope) { vm.api.agregarDireccion(clienteId, dir.trim(), etiqueta.trim(), ref.trim(), numero(lat), numero(lng)); vm.avisar("Dirección guardada"); alGuardar(); alCerrar() } }, enabled = dir.isNotBlank() && coordOk) { Text("Guardar") } },
        dismissButton = { TextButton(alCerrar) { Text("Cancelar") } })
}

@Composable
private fun DialogoSubrogado(vm: AppVM, clienteId: Int, alCerrar: () -> Unit, alGuardar: () -> Unit) {
    val scope = rememberCoroutineScope()
    var nombre by remember { mutableStateOf("") }; var tel by remember { mutableStateOf("") }; var notas by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = alCerrar, title = { Text("Nueva persona autorizada") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            CampoTexto(nombre, { nombre = it }, "Nombre"); CampoTexto(tel, { tel = it }, "Teléfono", teclado = KeyboardType.Phone); CampoTexto(notas, { notas = it }, "Notas (opcional)") } },
        confirmButton = { TextButton({ vm.accion(scope) { vm.api.agregarSubrogado(clienteId, nombre.trim(), tel.trim(), notas.trim()); vm.avisar("Guardado"); alGuardar(); alCerrar() } }, enabled = nombre.isNotBlank()) { Text("Guardar") } },
        dismissButton = { TextButton(alCerrar) { Text("Cancelar") } })
}
