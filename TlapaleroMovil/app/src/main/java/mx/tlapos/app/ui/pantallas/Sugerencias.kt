package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.clickable
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

/** Mínimo y «gran venta» calculados por el servidor con las ventas reales. Nada cambia hasta que se acepta. */
@Composable
fun TabSugerencias(vm: AppVM) {
    val scope = rememberCoroutineScope()
    var soloCambios by remember { mutableStateOf(true) }
    var elegida by remember { mutableStateOf<SugerenciaStock?>(null) }
    var confirmarTodas by remember { mutableStateOf(false) }
    val datos = cargar(vm, soloCambios) { it.sugerenciasStock(soloCambios) }
    val cambian = datos.valor?.sugerencias?.count { it.cambia && it.confianza != "baja" } ?: 0
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item {
            Text("Calculado con tus ventas reales (más peso a lo reciente, sin contar los días que estuvo agotado). No cambia nada hasta que aceptes." +
                (datos.valor?.let { " Nivel de servicio ${(it.ajustes.servicio * 100).toInt()} %." } ?: ""),
                fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        }
        item { FilterChip(soloCambios, { soloCambios = !soloCambios }, { Text("Solo los que cambian") }) }
        item { Boton("Aceptar las de confianza media o alta ($cambian)", Modifier.fillMaxWidth(), habilitado = cambian > 0) { confirmarTodas = true } }
        item { datos.mostrar(vm, vacio = "") { d -> if (d.sugerencias.isEmpty()) Vacio("Nada que cambiar por ahora (o todavía no hay ventas suficientes).") } }
        items(datos.valor?.sugerencias.orEmpty(), key = { it.codigo }) { s ->
            Tarjeta {
                Row(Modifier.fillMaxWidth().clickable { elegida = s }, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                    Column(Modifier.weight(1f)) {
                        Text(s.descripcion, maxLines = 2)
                        Text(
                            "${s.codigo} · mín ${s.minimoActual}" + (s.minimoSugerido?.let { " → $it · gran venta ${s.granVenta}" } ?: "") + " · ${s.confianza}",
                            fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
                    }
                    when (s.estado) {
                        "subir" -> Etiqueta("bajo", "Subir mínimo")
                        "bajar" -> Etiqueta("info", "Bajar mínimo")
                        "igual" -> Etiqueta("ok", "Ya está así")
                        else -> Etiqueta("info", "Sin datos")
                    }
                }
            }
        }
    }
    elegida?.let { s ->
        AlertDialog(
            onDismissRequest = { elegida = null },
            title = { Text(s.descripcion, fontSize = 16.sp) },
            text = { Text("${s.codigo} · existencia ${s.existencia}\n\n${s.razon}") },
            confirmButton = {
                if (s.cambia) TextButton({
                    elegida = null
                    vm.accion(scope) { val r = vm.api.aceptarSugerencias(listOf(s.codigo)); vm.avisar("${r.aceptadas.size} producto(s) actualizados"); datos.recargar() }
                }) { Text("Aceptar ${s.minimoSugerido} / ${s.granVenta}") }
            },
            dismissButton = { TextButton({ elegida = null }) { Text("Cerrar") } },
        )
    }
    if (confirmarTodas) Confirmar("Aceptar sugerencias", "Se cambiará el mínimo y la gran venta de $cambian producto(s) con confianza media o alta.", "Aceptar",
        { confirmarTodas = false; vm.accion(scope) { val r = vm.api.aceptarSugerencias(null, "media"); vm.avisar("${r.aceptadas.size} producto(s) actualizados"); datos.recargar() } },
        { confirmarTodas = false })
}
