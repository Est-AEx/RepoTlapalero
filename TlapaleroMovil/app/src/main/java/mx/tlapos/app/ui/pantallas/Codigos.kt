package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Modifier
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

/** Biblioteca de códigos de barras de fabricantes: se registran y se vinculan a un artículo propio; si un código ya existe, el sistema avisa. */
@Composable
fun PantallaCodigos(vm: AppVM) {
    val scope = rememberCoroutineScope()
    var q by remember { mutableStateOf("") }
    var soloSin by remember { mutableStateOf(false) }
    var nuevo by remember { mutableStateOf(false) }
    var vincular by remember { mutableStateOf<CodigoExterno?>(null) }
    var borrar by remember { mutableStateOf<CodigoExterno?>(null) }
    val l = cargar(vm, q, soloSin) { it.externos(q, soloSin) }
    LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(8.dp), verticalArrangement = Arrangement.spacedBy(6.dp)) {
        item { CampoBuscar(q, { q = it }, etiqueta = "Código, marca o descripción") }
        item { Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { FilterChip(soloSin, { soloSin = !soloSin }, { Text("Sin vincular") }); Spacer(Modifier.weight(1f)); Button({ nuevo = true }) { Text("Registrar código") } } }
        item { l.mostrar(vm, vacio = "Aún no hay códigos de fabricantes. Se agregan aquí o al escanear algo desconocido en Ingreso de pedidos.") { r -> Text("${r.total} códigos · ${r.vinculados} vinculados · ${r.sinVincular} sin vincular", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) } }
        items(l.valor?.filas.orEmpty(), key = { it.gtin }) { c -> Tarjeta { Text(c.descripcion.ifBlank { "(sin descripción)" }); Text("${c.gtin}  ${c.marca}".trim(), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
            if (c.codigoInterno.isNotBlank()) Etiqueta("ok", "Vinculado a ${c.codigoInterno}") else Etiqueta("aviso", "Sin vincular")
            Row { TextButton({ vincular = c }) { Text(if (c.codigoInterno.isBlank()) "Vincular" else "Cambiar vínculo") }
                if (c.codigoInterno.isNotBlank()) TextButton({ vm.accion(scope) { vm.api.desvincularExterno(c.gtin) } }) { Text("Desvincular") }
                TextButton({ borrar = c }) { Text("Eliminar", color = MaterialTheme.colorScheme.error) } } } }
    }
    if (nuevo) NuevoCodigo(vm, { nuevo = false })
    vincular?.let { c -> AlertDialog(onDismissRequest = { vincular = null }, title = { Text("Vincular ${c.gtin}") },
        text = { BuscadorProducto(vm, { p -> vm.accion(scope) { vm.api.vincularExterno(c.gtin, p.codigo); vincular = null; vm.avisar("Vinculado a ${p.codigo}") } }) }, confirmButton = {}, dismissButton = { TextButton({ vincular = null }) { Text("Cerrar") } }) }
    borrar?.let { c -> Confirmar("Eliminar código", "Se borra ${c.gtin} de la biblioteca.", "Eliminar", { borrar = null; vm.accion(scope) { vm.api.eliminarExterno(c.gtin) } }, { borrar = null }) }
}

@Composable
private fun NuevoCodigo(vm: AppVM, alCerrar: () -> Unit) {
    val scope = rememberCoroutineScope()
    var codigo by remember { mutableStateOf("") }
    var desc by remember { mutableStateOf("") }
    var marca by remember { mutableStateOf("") }
    var interno by remember { mutableStateOf("") }
    AlertDialog(onDismissRequest = alCerrar, title = { Text("Registrar código de fabricante") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            PanelEscaneo({ codigo = it }, alto = 120)
            CampoTexto(codigo, { codigo = it }, "Código de barras (EAN/UPC)"); CampoTexto(desc, { desc = it }, "Descripción"); CampoTexto(marca, { marca = it }, "Marca")
            CampoTexto(interno, { interno = it }, "Código interno (opcional)") } },
        confirmButton = { TextButton({ vm.accion(scope) { vm.api.agregarExterno(codigo.trim(), desc.trim(), marca.trim(), interno.trim()); vm.avisar("Código registrado"); alCerrar() } }, enabled = codigo.isNotBlank() && desc.isNotBlank()) { Text("Guardar") } },
        dismissButton = { TextButton(alCerrar) { Text("Cancelar") } })
}
