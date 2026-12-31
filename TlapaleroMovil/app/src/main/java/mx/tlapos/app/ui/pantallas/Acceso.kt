package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.input.PasswordVisualTransformation
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.launch
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.ApiError
import mx.tlapos.app.ui.*

@Composable
fun PantallaAcceso(vm: AppVM) {
    var servidor by remember { mutableStateOf(vm.servidor) }
    var usuario by remember { mutableStateOf("") }
    var clave by remember { mutableStateOf("") }
    var ocupado by remember { mutableStateOf(false) }
    var error by remember { mutableStateOf("") }
    var probado by remember { mutableStateOf<Boolean?>(null) }
    val scope = rememberCoroutineScope()
    Box(Modifier.fillMaxSize().safeDrawingPadding().padding(16.dp), Alignment.Center) {
        Column(Modifier.widthIn(max = 460.dp).verticalScroll(rememberScrollState()), verticalArrangement = Arrangement.spacedBy(12.dp)) {
            Text(vm.negocio.nombrePrograma.ifBlank { "TlapOS" }, style = MaterialTheme.typography.headlineLarge)
            Text("Entra con tu usuario del sistema. Tu teléfono o tableta debe estar en la red privada (VPN) del negocio.", color = MaterialTheme.colorScheme.onSurfaceVariant)
            CampoTexto(servidor, { servidor = it; probado = null }, "Dirección del servidor (ej. 100.64.0.5:8000)", teclado = KeyboardType.Uri)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), verticalAlignment = Alignment.CenterVertically) {
                OutlinedButton({ vm.accion(scope, { ocupado = it }) { vm.cambiarServidor(servidor); probado = vm.api.salud() } }, enabled = !ocupado && servidor.isNotBlank()) { Text("Probar conexión") }
                when (probado) { true -> Etiqueta("ok", "Servidor responde"); false -> Etiqueta("error", "No responde"); null -> {} }
            }
            CampoTexto(usuario, { usuario = it }, "Usuario")
            OutlinedTextField(clave, { clave = it }, Modifier.fillMaxWidth(), label = { Text("Contraseña") }, singleLine = true, visualTransformation = PasswordVisualTransformation())
            if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
            Boton(if (ocupado) "Entrando…" else "Entrar", Modifier.fillMaxWidth(), habilitado = !ocupado && servidor.isNotBlank() && usuario.isNotBlank() && clave.isNotEmpty()) {
                error = ""
                scope.launch {
                    ocupado = true
                    try { vm.cambiarServidor(servidor); vm.entrar(usuario, clave) } catch (e: Exception) { error = vm.textoError(e) } finally { ocupado = false }
                }
            }
        }
    }
}

/** Cambio de contraseña propio. Si es obligatorio (clave provisional o vencida) no se puede cerrar hasta cambiarla. */
@Composable
fun DialogoCambiarClave(vm: AppVM, obligatorio: Boolean = false, alCerrar: () -> Unit = {}) {
    var actual by remember { mutableStateOf("") }
    var nueva by remember { mutableStateOf("") }
    var repetir by remember { mutableStateOf("") }
    var error by remember { mutableStateOf("") }
    var ocupado by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    AlertDialog(onDismissRequest = { if (!obligatorio) alCerrar() },
        title = { Text(if (obligatorio) "Debes cambiar tu contraseña" else "Cambiar contraseña") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            if (obligatorio) Text("La contraseña actual es provisional o venció. Elige una nueva (mínimo 6 caracteres).")
            for ((v, set, et) in listOf(Triple(actual, { t: String -> actual = t }, "Contraseña actual"), Triple(nueva, { t: String -> nueva = t }, "Contraseña nueva"), Triple(repetir, { t: String -> repetir = t }, "Repite la nueva")))
                OutlinedTextField(v, set, Modifier.fillMaxWidth(), label = { Text(et) }, singleLine = true, visualTransformation = PasswordVisualTransformation())
            if (error.isNotEmpty()) Text(error, color = MaterialTheme.colorScheme.error)
        } },
        confirmButton = { TextButton(enabled = !ocupado && actual.isNotEmpty() && nueva.isNotEmpty(), onClick = {
            if (nueva != repetir) { error = "La nueva contraseña y su repetición no coinciden"; return@TextButton }
            scope.launch { ocupado = true; try { vm.refrescarSesion(vm.api.cambiarMiClave(actual, nueva)); vm.avisar("Contraseña cambiada"); alCerrar() } catch (e: Exception) { error = vm.textoError(e) } finally { ocupado = false } }
        }) { Text("Guardar") } },
        dismissButton = { if (!obligatorio) TextButton(alCerrar) { Text("Cancelar") } else TextButton({ scope.launch { vm.salir() } }) { Text("Salir") } })
}
