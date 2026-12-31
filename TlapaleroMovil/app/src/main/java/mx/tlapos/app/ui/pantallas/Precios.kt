package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

@Composable
fun PantallaPrecios(vm: AppVM) {
    var pestana by remember { mutableIntStateOf(0) }
    Column(Modifier.fillMaxSize()) {
        TabRow(pestana) { listOf("Cambio masivo", "Sin precio").forEachIndexed { i, t -> Tab(pestana == i, { pestana = i }, text = { Text(t) }) } }
        if (pestana == 0) Masivo(vm) else SinPrecio(vm)
    }
}

@Composable
private fun Masivo(vm: AppVM) {
    val scope = rememberCoroutineScope()
    var material by remember { mutableStateOf<String?>(null) }
    var subtipo by remember { mutableStateOf<String?>(null) }
    var medida by remember { mutableStateOf<String?>(null) }
    var modo by remember { mutableStateOf("pct") }
    var valor by remember { mutableStateOf("") }
    var propuesta by remember { mutableStateOf<List<PropuestaPrecio>?>(null) }
    var solicitud by remember { mutableStateOf(nuevaSolicitud()) }
    var deshacer by remember { mutableStateOf(false) }
    val mats = cargar(vm) { it.materiales() }
    val subs = cargar(vm, material) { api -> material?.let { api.subtipos(it) } ?: emptyList() }
    val meds = cargar(vm, material, subtipo) { api -> if (material != null && subtipo != null) api.medidas(material!!, subtipo!!) else emptyList() }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Text("Cambia precios de muchos artículos a la vez. Primero ves cómo quedarían; nada se guarda hasta que apliques, y el último lote se puede deshacer.", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        item { Titulo("¿Qué artículos?") }
        item { mats.mostrar(vm) { l -> Opciones(l.map<Material, Pair<String?, String>> { it.clave to it.titulo.ifBlank { it.nombre } }, material, { material = it; subtipo = null; medida = null; propuesta = null }) } }
        if (material != null) item { subs.mostrar(vm) { l -> Opciones(listOf<Pair<String?, String>>(null to "Todos los tipos") + l.map { it.clave to it.nombre }, subtipo, { subtipo = it; medida = null; propuesta = null }) } }
        if (subtipo != null) item { meds.mostrar(vm) { l -> Opciones(listOf<Pair<String?, String>>(null to "Todas las medidas") + l.map { it.clave to it.texto }, medida, { medida = it; propuesta = null }) } }
        item { Titulo("¿Cómo cambia?") }
        item { Opciones(listOf("pct" to "Subir/bajar %", "fijo" to "Sumar/restar $"), modo, { modo = it; propuesta = null }) }
        item { CampoTexto(valor, { valor = it; propuesta = null }, if (modo == "pct") "Porcentaje (ej. 10 sube 10 %, -5 baja 5 %)" else "Pesos (ej. 5 o -5)", teclado = KeyboardType.Decimal) }
        item { Boton("Ver cómo quedarían", Modifier.fillMaxWidth(), habilitado = material != null && numero(valor) != null) {
            vm.accion(scope) { propuesta = vm.api.propuestaPrecios(modo, numero(valor)!!, material = material, subtipo = subtipo, medida = medida); solicitud = nuevaSolicitud() } } }
        propuesta?.let { p ->
            val cambian = p.filter { it.cambia }
            item { Titulo("${cambian.size} de ${p.size} cambiarían") }
            items(p.take(200), key = { it.codigo }) { x -> Row(verticalAlignment = Alignment.CenterVertically) {
                Column(Modifier.weight(1f)) { Text(x.nombre, maxLines = 1, fontSize = 14.sp); Text(x.codigo, fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                Text(dinero(x.actual), fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant); Text("  →  "); Text(dinero(x.nuevo), fontWeight = androidx.compose.ui.text.font.FontWeight.Bold) } }
            item { Boton("Aplicar a ${cambian.size} artículos", Modifier.fillMaxWidth(), habilitado = cambian.isNotEmpty()) {
                vm.accion(scope) { val r = vm.api.aplicarPrecios(cambian, solicitud); vm.avisar(if (r.repetida) "Ese cambio ya estaba aplicado" else "${r.cambiados} precios actualizados"); propuesta = null; valor = "" } } }
        }
        item { HorizontalDivider(Modifier.padding(vertical = 8.dp)); OutlinedButton({ deshacer = true }, Modifier.fillMaxWidth()) { Text("Deshacer el último cambio de precios") } }
    }
    if (deshacer) Confirmar("Deshacer", "Se regresan los precios del último lote aplicado.", "Deshacer", { deshacer = false; vm.accion(scope) { val r = vm.api.deshacerPrecios(); vm.avisar("${r.revertidos} precios regresados") } }, { deshacer = false })
}

@Composable
private fun SinPrecio(vm: AppVM) {
    val scope = rememberCoroutineScope()
    val l = cargar(vm) { it.productos(sinPrecio = true, limite = 100) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item { l.mostrar(vm, vacio = "Todos los artículos tienen precio.") { p -> Text("${p.total} artículos sin precio (no se pueden vender)", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) } }
        items(l.valor?.filas.orEmpty(), key = { it.codigo }) { f ->
            var t by remember(f.codigo) { mutableStateOf("") }
            Tarjeta { Text(f.nombre, maxLines = 2); Text(f.codigo, fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    OutlinedTextField(t, { t = it }, Modifier.weight(1f), label = { Text("Precio con IVA") }, singleLine = true, keyboardOptions = androidx.compose.foundation.text.KeyboardOptions(keyboardType = KeyboardType.Decimal))
                    Button({ vm.accion(scope) { vm.api.fijarPrecio(f.codigo, numero(t)!!); t = "" } }, enabled = numero(t) != null) { Text("Guardar") } } }
        }
    }
}
