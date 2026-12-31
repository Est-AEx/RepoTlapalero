package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

/** Solo el usuario root: altas, bajas y cambios de contraseña, y la bitácora de auditoría con verificación de integridad. */
@Composable
fun PantallaUsuarios(vm: AppVM) {
    var pestana by remember { mutableIntStateOf(0) }
    Column(Modifier.fillMaxSize()) {
        TabRow(pestana) { listOf("Usuarios", "Auditoría").forEachIndexed { i, t -> Tab(pestana == i, { pestana = i }, text = { Text(t) }) } }
        if (pestana == 0) ListaUsuarios(vm) else VistaAuditoria(vm)
    }
}

@Composable
private fun ListaUsuarios(vm: AppVM) {
    val scope = rememberCoroutineScope()
    val l = cargar(vm) { it.usuarios() }
    var nuevo by remember { mutableStateOf(false) }
    var clave by remember { mutableStateOf<Usuario?>(null) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item { Boton("Nuevo usuario", Modifier.fillMaxWidth()) { nuevo = true } }
        item { l.mostrar(vm) { _ -> } }
        items(l.valor.orEmpty(), key = { it.id }) { u -> Tarjeta { Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Text(u.usuario, Modifier.weight(1f), style = MaterialTheme.typography.titleSmall); Etiqueta("info", u.rol); if (u.activo == 0) Etiqueta("aviso", "Inactivo"); if (u.claveProvisional == 1) Etiqueta("error", "Clave provisional") }
            Text("Último acceso: ${u.ultimoAcceso?.let { fechaCorta(it) } ?: "nunca"}", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row { TextButton({ clave = u }) { Text("Cambiar contraseña") }
                if (u.rol != "root") TextButton({ vm.accion(scope) { vm.api.activarUsuario(u.id, u.activo == 0) } }) { Text(if (u.activo == 1) "Desactivar" else "Reactivar") } } } }
    }
    if (nuevo) {
        var us by remember { mutableStateOf("") }; var cl by remember { mutableStateOf("") }
        AlertDialog(onDismissRequest = { nuevo = false }, title = { Text("Nuevo usuario") }, text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) { CampoTexto(us, { us = it }, "Usuario")
            OutlinedTextField(cl, { cl = it }, Modifier.fillMaxWidth(), label = { Text("Contraseña inicial (deberá cambiarla)") }, singleLine = true, visualTransformation = PasswordVisualTransformation()) } },
            confirmButton = { TextButton({ vm.accion(scope) { vm.api.crearUsuario(us.trim(), cl); vm.avisar("Usuario creado"); nuevo = false } }, enabled = us.isNotBlank() && cl.length >= 6) { Text("Crear") } }, dismissButton = { TextButton({ nuevo = false }) { Text("Cancelar") } })
    }
    clave?.let { u -> var cl by remember(u.id) { mutableStateOf("") }
        AlertDialog(onDismissRequest = { clave = null }, title = { Text("Contraseña de ${u.usuario}") }, text = { OutlinedTextField(cl, { cl = it }, Modifier.fillMaxWidth(), label = { Text("Nueva contraseña (la deberá cambiar al entrar)") }, singleLine = true, visualTransformation = PasswordVisualTransformation()) },
            confirmButton = { TextButton({ vm.accion(scope) { vm.api.clave(u.id, cl); vm.avisar("Contraseña cambiada"); clave = null } }, enabled = cl.length >= 6) { Text("Guardar") } }, dismissButton = { TextButton({ clave = null }) { Text("Cancelar") } }) }
}

@Composable
private fun VistaAuditoria(vm: AppVM) {
    val scope = rememberCoroutineScope()
    var usuario by remember { mutableStateOf("") }
    var texto by remember { mutableStateOf("") }
    var integridad by remember { mutableStateOf<Integridad?>(null) }
    val a = cargar(vm, usuario, texto) { it.auditoria(usuario = usuario, texto = texto) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item { Boton("Verificar que nadie alteró la bitácora", Modifier.fillMaxWidth(), primario = false) { vm.accion(scope) { integridad = vm.api.verificarAuditoria() } } }
        integridad?.let { i -> item { if (i.integra) Etiqueta("ok", "Íntegra: ${i.registros} registros sin alteraciones") else Etiqueta("error", "ALTERADA desde el registro ${i.primerRegistroAlterado}") } }
        item { Opciones(listOf("" to "Todos") + a.valor?.usuarios.orEmpty().map { it to it }, usuario, { usuario = it }) }
        item { CampoBuscar(texto, { texto = it }, etiqueta = "Buscar en acción o detalle") }
        item { a.mostrar(vm) { _ -> } }
        items(a.valor?.registros.orEmpty(), key = { it.id }) { r -> Tarjeta { Text("${r.accion}  ·  ${r.usuario}", style = MaterialTheme.typography.titleSmall)
            Text(fechaCorta(r.fechaUtc) + " UTC" + if (r.entidad.isNotBlank()) " · ${r.entidad} ${r.entidadId}" else "", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant); if (r.detalle.isNotBlank()) Text(r.detalle, fontSize = 13.sp) } }
    }
}
