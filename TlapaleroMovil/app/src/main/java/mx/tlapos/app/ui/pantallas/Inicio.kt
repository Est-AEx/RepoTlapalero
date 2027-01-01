package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.Image
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import mx.tlapos.app.AppVM
import mx.tlapos.app.Seccion
import mx.tlapos.app.ui.*

const val TAB_EXISTENCIAS = 0
const val TAB_ALERTAS = 1
const val TAB_POR_PEDIR = 2
const val TAB_PEDIDOS = 3
const val TAB_INGRESO = 4
const val TAB_SUGERENCIAS = 5

@Composable
fun PantallaInicio(vm: AppVM, ir: (Seccion) -> Unit) {
    val ctx = LocalContext.current
    val resumen = cargar(vm, hoy()) { it.resumenVentas(hoy(), hoy()) }
    val alertas = cargar(vm) { it.alertas() }
    val recordatorios = cargar(vm) { it.recordatorios() }
    Column(Modifier.fillMaxSize().verticalScroll(rememberScrollState()).padding(12.dp), verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Row(verticalAlignment = androidx.compose.ui.Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(10.dp)) {
            vm.logo?.let { Image(it, "Logo del negocio", Modifier.height(44.dp).widthIn(max = 120.dp), contentScale = androidx.compose.ui.layout.ContentScale.Fit) }
            Text(vm.negocio.nombre.ifBlank { "Mi negocio" }, style = MaterialTheme.typography.titleLarge)
        }
        Text("Sesión: ${vm.sesion?.usuario} (${vm.sesion?.rol})", color = MaterialTheme.colorScheme.onSurfaceVariant)

        // Lo que más se usa: llegada de mercancía
        Button({ vm.inventarioTab = TAB_INGRESO; ir(Seccion.INVENTARIO) }, Modifier.fillMaxWidth().heightIn(min = 64.dp)) { Text("Ingreso de pedidos (llegada de mercancía)", style = MaterialTheme.typography.titleMedium) }
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            if (vm.sesion?.puedeVender != false) OutlinedButton({ ir(Seccion.VENDER) }, Modifier.weight(1f).heightIn(min = 52.dp)) { Text("Vender") }
            else OutlinedButton({ ir(Seccion.COTIZAR) }, Modifier.weight(1f).heightIn(min = 52.dp)) { Text("Cotizar") }
            OutlinedButton({ vm.inventarioTab = TAB_EXISTENCIAS; ir(Seccion.INVENTARIO) }, Modifier.weight(1f).heightIn(min = 52.dp)) { Text("Escanear +1") }
            OutlinedButton({ ir(Seccion.CATALOGO) }, Modifier.weight(1f).heightIn(min = 52.dp)) { Text("Buscar") }
        }

        Tarjeta { Titulo("Hoy")
            resumen.mostrar(vm) { r ->
                Dato("Ventas", "${r.ventas}"); Dato("Total", dinero(r.total)); Dato("Descuentos por efectivo", dinero(r.descuentos))
                if (r.canceladas > 0) Dato("Canceladas", "${r.canceladas}")
                r.porPago.forEach { (k, v) -> Dato(k.replace('_', ' ').replaceFirstChar { it.uppercase() }, dinero(v)) }
            } }

        Tarjeta { Titulo("Alertas de inventario")
            alertas.mostrar(vm) { l ->
                if (l.isEmpty()) Text("Sin alertas: todo en nivel.") else {
                    l.take(6).forEach { a -> Row(Modifier.padding(vertical = 3.dp), verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                        Etiqueta(rolNivel(a.nivel), if (a.nivel == "agotado") "Agotado" else "Por agotarse"); Text("${a.codigo} · ${a.descripcion}", Modifier.weight(1f), maxLines = 2); Existencia(a.existencia) } }
                    if (l.size > 6) Text("y ${l.size - 6} más…", color = MaterialTheme.colorScheme.onSurfaceVariant)
                    TextButton({ vm.inventarioTab = TAB_ALERTAS; ir(Seccion.INVENTARIO) }) { Text("Ver todas") }
                }
            } }

        recordatorios.valor?.takeIf { it.isNotEmpty() }?.let { l ->
            Tarjeta { Titulo("Recordar a proveedores (faltó material)")
                l.forEach { r ->
                    Text(r.proveedor.ifBlank { "Proveedor sin nombre" } + " · pedido #${r.ordenId}", style = MaterialTheme.typography.titleSmall)
                    r.faltantes.forEach { f -> Text("• ${f.faltan} × ${f.descripcion.ifBlank { f.codigo }}", Modifier.padding(start = 8.dp)) }
                    TextButton({ compartirTexto(ctx, r.texto, "Recordatorio a ${r.proveedor}") }) { Text("Enviar recordatorio") }
                    HorizontalDivider()
                } }
        }
    }
}
