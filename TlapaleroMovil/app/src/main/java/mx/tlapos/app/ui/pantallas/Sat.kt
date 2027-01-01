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

// ------------------------------------------------------------------------------------------ Claves SAT
@Composable
fun PantallaSat(vm: AppVM) {
    val scope = rememberCoroutineScope()
    val r = cargar(vm) { it.resumenSat() }
    var alcance by remember { mutableStateOf("material") }
    var ref by remember { mutableStateOf("") }
    var clave by remember { mutableStateOf("") }
    var unidad by remember { mutableStateOf("") }
    var consulta by remember { mutableStateOf("") }
    val consultado = cargar(vm, consulta) { api -> if (consulta.length == 4) api.claveSat(consulta) else null }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Text("Claves del SAT que van en cada factura. El sistema sugiere una por material; aquí puedes corregirla por material o por artículo. Verifica siempre con tu contador.", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        item { r.mostrar(vm) { x -> Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            if (x.cobertura.isNotEmpty()) Tarjeta { Titulo("Cobertura"); x.cobertura.forEach { (k, v) -> Dato(k.replace('_', ' '), "$v") } }
            x.materiales.forEach { m -> Tarjeta { Text("${m.material} · ${m.nombre}", style = MaterialTheme.typography.titleSmall)
                Dato("Tubo", m.claveTubo); Dato("Codo", m.claveCodo); Dato("Accesorio", m.claveAccesorio)
                if (m.ajusteUsuario.isNotBlank()) Etiqueta("info", "Ajustado: ${m.ajusteUsuario}") else Text("Confianza ${m.confianza}", fontSize = 12.sp) } }
        } } }
        item { Tarjeta { Titulo("Corregir una clave")
            Opciones(listOf("material" to "Por material", "producto" to "Por artículo"), alcance, { alcance = it })
            CampoTexto(ref, { ref = it }, if (alcance == "material") "Número de material (1 dígito)" else "Código del artículo (4 caracteres)", Modifier.padding(top = 6.dp))
            CampoTexto(clave, { clave = it }, "Clave producto/servicio (8 dígitos)", Modifier.padding(top = 6.dp), teclado = KeyboardType.Number)
            CampoTexto(unidad, { unidad = it }, "Clave de unidad (ej. H87 pieza, MTR metro) — opcional", Modifier.padding(top = 6.dp))
            Row(horizontalArrangement = Arrangement.spacedBy(8.dp), modifier = Modifier.padding(top = 6.dp)) {
                Boton("Guardar", habilitado = ref.isNotBlank() && clave.length == 8) { vm.accion(scope) { vm.api.fijarClaveSat(alcance, ref.trim().uppercase(), clave.trim(), unidad.trim().uppercase()); vm.avisar("Clave guardada") } }
                Boton("Quitar ajuste", primario = false, habilitado = ref.isNotBlank()) { vm.accion(scope) { vm.api.quitarClaveSat(alcance, ref.trim().uppercase()); vm.avisar("Ajuste quitado") } } } } }
        item { Tarjeta { Titulo("¿Qué clave lleva un artículo?"); CampoTexto(consulta, { consulta = it.uppercase() }, "Código del artículo (4 caracteres)")
            consultado.valor?.let { s -> Dato("Clave", s.claveProdServ); Text(s.descripcion, fontSize = 13.sp); Dato("Unidad", "${s.claveUnidad} ${s.unidad}"); Dato("Origen", s.origen) } } }
    }
}

// ------------------------------------------------------------------------------------------ Facturación
@Composable
fun PantallaFacturacion(vm: AppVM) {
    val ctx = LocalContext.current
    val scope = rememberCoroutineScope()
    var desde by remember { mutableStateOf("") }
    var hasta by remember { mutableStateOf("") }
    var tipo by remember { mutableStateOf("facturas") }
    var formato by remember { mutableStateOf("xlsx") }
    var marcar by remember { mutableStateOf(false) }
    var todas by remember { mutableStateOf(false) }
    var ocupado by remember { mutableStateOf(false) }
    var confirmar by remember { mutableStateOf(false) }
    val p = cargar(vm, desde, hasta) { it.pendienteFactura(desde.ifBlank { null }, hasta.ifBlank { null }) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { Text("Prepara los archivos para timbrar en tu herramienta de facturación. Esta app NO timbra: genera los datos y los comparte.", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
        item { Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) { CampoTexto(desde, { desde = it }, "Desde (AAAA-MM-DD)", Modifier.weight(1f)); CampoTexto(hasta, { hasta = it }, "Hasta", Modifier.weight(1f)) } }
        item { p.mostrar(vm) { x -> Column(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            Tarjeta { Titulo("Pendiente de factura (clientes que la pidieron)"); Dato("Ventas", "${x.factura.ventas}"); Dato("Subtotal", dinero(x.factura.subtotal)); Dato("IVA", dinero(x.factura.iva)); Dato("Total", dinero(x.factura.total)) }
            Tarjeta { Titulo("Público en general"); Dato("Ventas", "${x.publico.ventas}"); Dato("Subtotal", dinero(x.publico.subtotal)); Dato("IVA", dinero(x.publico.iva)); Dato("Total", dinero(x.publico.total)) }
        } } }
        item { Tarjeta { Titulo("Exportar")
            Opciones(listOf("facturas" to "Facturas de clientes", "publico" to "Público en general"), tipo, { tipo = it })
            Opciones(listOf("xlsx" to "Excel", "csv" to "CSV"), formato, { formato = it }, Modifier.padding(top = 6.dp))
            Row(Modifier.padding(top = 6.dp), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) { Switch(marcar, { marcar = it }); Text("  Marcar como exportadas (para no repetirlas)") }
            Row(Modifier.padding(top = 6.dp), verticalAlignment = androidx.compose.ui.Alignment.CenterVertically) { Switch(todas, { todas = it }); Text("  Incluir también las ya exportadas (reexportar)") }
            Boton(if (ocupado) "Generando…" else "Generar y compartir (.zip)", Modifier.fillMaxWidth().padding(top = 6.dp), habilitado = !ocupado) { if (marcar) confirmar = true else vm.accion(scope, { ocupado = it }) {
                compartirArchivo(ctx, vm.api.exportarFacturacion(tipo, formato, desde.ifBlank { null }, hasta.ifBlank { null }, false, todas), "facturacion.zip", "application/zip") } } } }
    }
    if (confirmar) Confirmar("Marcar como exportadas", "Las ventas incluidas ya no volverán a salir en próximas exportaciones. ¿Continuar?", "Exportar y marcar", { confirmar = false
        vm.accion(scope, { ocupado = it }) { compartirArchivo(ctx, vm.api.exportarFacturacion(tipo, formato, desde.ifBlank { null }, hasta.ifBlank { null }, true, todas), "facturacion.zip", "application/zip") } }, { confirmar = false })
}
