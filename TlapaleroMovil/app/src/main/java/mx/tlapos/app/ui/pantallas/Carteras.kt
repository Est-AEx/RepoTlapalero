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
    val c = cargar(vm, nombre, id) { it.contacto(nombre, id) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { BotonVolver(alVolver = alVolver) }
        item { c.mostrar(vm) { x -> Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Tarjeta { Text(x.nombre, style = MaterialTheme.typography.titleMedium)
                listOf("RFC" to x.rfc, "Razón social" to x.razonSocial, "Régimen fiscal" to x.regimenFiscal, "Uso CFDI" to x.usoCfdi, "C.P. fiscal" to x.cpFiscal, "Correo" to x.email, "Teléfono" to x.telefono, "Dirección" to x.direccion, "Notas" to x.notas)
                    .filter { it.second.isNotBlank() }.forEach { Dato(it.first, it.second) } }
            if (nombre == "clientes") { if (x.faltaParaFactura.isNotEmpty()) Tarjeta { Etiqueta("aviso", "Faltan datos para facturar"); Text(x.faltaParaFactura.joinToString(), Modifier.padding(top = 4.dp)) }
                else Etiqueta("ok", "Datos completos para facturar") }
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
