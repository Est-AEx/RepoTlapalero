package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonPrimitive
import mx.tlapos.app.AppVM
import mx.tlapos.app.ui.*

@Composable
fun PantallaAjustes(vm: AppVM) {
    val scope = rememberCoroutineScope()
    val n = vm.negocio
    var nombre by remember(n) { mutableStateOf(n.nombre) }
    var direccion by remember(n) { mutableStateOf(n.direccion) }
    var telefono by remember(n) { mutableStateOf(n.telefono) }
    var rfc by remember(n) { mutableStateOf(n.rfc) }
    var cp by remember(n) { mutableStateOf(n.cp) }
    var iva by remember(n) { mutableStateOf(trimNum(n.ivaTasa * 100)) }
    var desc by remember(n) { mutableStateOf(trimNum(n.descuentoEfectivo * 100)) }
    var ancho by remember(n) { mutableIntStateOf(n.ticketAncho) }
    var programa by remember(n) { mutableStateOf(n.nombrePrograma) }
    var clave by remember { mutableStateOf(false) }
    var salir by remember { mutableStateOf(false) }
    val s = vm.sesion
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(10.dp)) {
        item { Tarjeta { Titulo("Apariencia"); Text("El tema es solo de este dispositivo.", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Temas.todos.forEach { t -> Row(Modifier.fillMaxWidth().padding(vertical = 4.dp).clickable { scope.launchSeguro(vm) { vm.elegirTema(t.clave) } }.border(if (t.clave == vm.tema.clave) 2.dp else 1.dp, if (t.clave == vm.tema.clave) MaterialTheme.colorScheme.primary else MaterialTheme.colorScheme.outline, RoundedCornerShape(8.dp)).padding(8.dp),
                verticalAlignment = androidx.compose.ui.Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
                Box(Modifier.size(width = 70.dp, height = 28.dp).background(t.fondo, RoundedCornerShape(4.dp)).border(1.dp, t.borde, RoundedCornerShape(4.dp))) { Box(Modifier.padding(4.dp).size(18.dp).background(t.acento, RoundedCornerShape(3.dp))) }
                Text(t.nombre, Modifier.weight(1f)); if (t.clave == vm.tema.clave) Text("✓") } } } }
        item { Tarjeta { Titulo("Negocio (se guarda en el servidor para todos)")
            Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
                CampoTexto(programa, { programa = it }, "Nombre del programa"); CampoTexto(nombre, { nombre = it }, "Nombre del negocio"); CampoTexto(direccion, { direccion = it }, "Dirección")
                CampoTexto(telefono, { telefono = it }, "Teléfono", teclado = KeyboardType.Phone); CampoTexto(rfc, { rfc = it }, "RFC"); CampoTexto(cp, { cp = it }, "C.P.", teclado = KeyboardType.Number)
                Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { CampoTexto(iva, { iva = it }, "IVA %", Modifier.weight(1f), KeyboardType.Decimal); CampoTexto(desc, { desc = it }, "Descuento efectivo %", Modifier.weight(1f), KeyboardType.Decimal) }
                Text("Ancho del ticket", fontSize = 13.sp); Opciones(listOf(58 to "58 mm", 80 to "80 mm"), ancho, { ancho = it })
                Boton("Guardar negocio", Modifier.fillMaxWidth(), habilitado = numero(iva) != null && numero(desc) != null) {
                    vm.accion(scope) {
                        val cambios = mutableMapOf<String, JsonElement>("nombre" to JsonPrimitive(nombre), "direccion" to JsonPrimitive(direccion), "telefono" to JsonPrimitive(telefono), "rfc" to JsonPrimitive(rfc), "cp" to JsonPrimitive(cp),
                            "iva_tasa" to JsonPrimitive(numero(iva)!! / 100.0), "descuento_efectivo" to JsonPrimitive(numero(desc)!! / 100.0), "ticket_ancho" to JsonPrimitive(ancho), "nombre_programa" to JsonPrimitive(programa))
                        vm.negocio = vm.api.guardarNegocio(cambios); vm.avisar("Guardado")
                    } } } } }
        item { Tarjeta { Titulo("Cuenta"); Text("Usuario: ${s?.usuario} (${s?.rol})"); Text("Servidor: ${vm.servidor}", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 8.dp)) { Boton("Cambiar contraseña", Modifier.weight(1f), primario = false) { clave = true }; Boton("Cerrar sesión", Modifier.weight(1f), primario = false) { salir = true } } } }
        item { Text("TlapOS móvil · app Android nativa. Catálogo estructural (materiales, subtipos, medidas, colores) y generación del catálogo en PDF se administran desde el programa de escritorio.", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
    }
    if (clave) DialogoCambiarClave(vm) { clave = false }
    if (salir) Confirmar("Cerrar sesión", "Tendrás que volver a entrar con tu usuario y contraseña.", "Cerrar sesión", { salir = false; scope.launchSeguro(vm) { vm.salir() } }, { salir = false })
}

private fun trimNum(x: Double): String = if (x % 1.0 == 0.0) x.toInt().toString() else "%.2f".format(x).trimEnd('0').trimEnd('.')
