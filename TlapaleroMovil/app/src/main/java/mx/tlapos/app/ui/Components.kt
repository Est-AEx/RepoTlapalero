package mx.tlapos.app.ui

import androidx.compose.foundation.BorderStroke
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.clickable
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.layout.*
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.foundation.text.KeyboardOptions
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Add
import androidx.compose.material.icons.filled.Remove
import androidx.compose.material.icons.filled.Search
import androidx.compose.material3.*
import androidx.compose.runtime.*
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.input.KeyboardType
import androidx.compose.ui.text.style.TextAlign
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.launch
import mx.tlapos.app.AppVM
import mx.tlapos.app.PedirNotas
import mx.tlapos.app.data.*

/** true en tablet o teléfono horizontal: las listas muestran lista + detalle lado a lado. */
val LocalAncho = compositionLocalOf { false }

// ---------------------------------------------------------------- carga de datos con recarga automática
sealed interface Carga<out T> {
    data object Cargando : Carga<Nothing>
    data class Ok<T>(val v: T) : Carga<T>
    data class Fallo(val msg: String) : Carga<Nothing>
}

class Cargador<T>(val estado: State<Carga<T>>, val recargar: () -> Unit) {
    val valor: T? get() = (estado.value as? Carga.Ok)?.v
}

/** Pide datos al servidor y los vuelve a pedir cuando cambia una clave, cuando el servidor avisa de cambios o al llamar `recargar()`. */
@Composable
fun <T> cargar(vm: AppVM, vararg claves: Any?, bloque: suspend (Api) -> T): Cargador<T> {
    var manual by remember { mutableIntStateOf(0) }
    val estado = produceState<Carga<T>>(Carga.Cargando, *claves, vm.tick, manual) {
        try { value = Carga.Ok(bloque(vm.api)) } catch (e: kotlinx.coroutines.CancellationException) { throw e }
        catch (e: SesionVencida) { } catch (e: Exception) { if (value !is Carga.Ok) value = Carga.Fallo(vm.textoError(e)) else vm.avisar(vm.textoError(e)) }
    }
    return Cargador(estado) { manual++ }
}

@Composable
fun <T> Cargador<T>.mostrar(vm: AppVM, vacio: String = "", contenido: @Composable (T) -> Unit) {
    when (val e = estado.value) {
        is Carga.Cargando -> Box(Modifier.fillMaxWidth().padding(32.dp), Alignment.Center) { CircularProgressIndicator() }
        is Carga.Fallo -> ErrorBox(e.msg, recargar)
        is Carga.Ok -> {
            val v = e.v
            if (vacio.isNotEmpty() && v is Collection<*> && v.isEmpty()) Vacio(vacio) else contenido(v)
        }
    }
}

@Composable fun ErrorBox(msg: String, reintentar: (() -> Unit)? = null) {
    Column(Modifier.fillMaxWidth().padding(24.dp), horizontalAlignment = Alignment.CenterHorizontally, verticalArrangement = Arrangement.spacedBy(12.dp)) {
        Text(msg, color = MaterialTheme.colorScheme.error, textAlign = TextAlign.Center)
        if (reintentar != null) OutlinedButton(onClick = reintentar) { Text("Reintentar") }
    }
}

@Composable fun Vacio(texto: String) = Box(Modifier.fillMaxWidth().padding(32.dp), Alignment.Center) { Text(texto, color = MaterialTheme.colorScheme.onSurfaceVariant, textAlign = TextAlign.Center) }

// ---------------------------------------------------------------- piezas visuales
/** Etiqueta de color: SIEMPRE fondo y texto del mismo rol del tema, para que se lea en cualquier tema. */
@Composable fun Etiqueta(rol: String, texto: String, modifier: Modifier = Modifier) {
    val par = LocalTema.current.roles[rol] ?: LocalTema.current.roles.values.first()
    Surface(color = par.fondo, contentColor = par.texto, shape = RoundedCornerShape(6.dp), modifier = modifier) {
        Text(texto, Modifier.padding(horizontal = 8.dp, vertical = 3.dp), fontSize = 12.sp, fontWeight = FontWeight.SemiBold, maxLines = 1)
    }
}

fun rolNivel(n: String?): String = when (n) { "agotado" -> "agotado"; "bajo", "por_agotarse" -> "bajo"; else -> "ok" }

/** Columna "En existencia": número verde si hay, ∅ rojo si no hay, — si no se controla. */
@Composable fun Existencia(n: Int?, modifier: Modifier = Modifier) {
    val t = LocalTema.current
    when {
        n == null -> Text("—", color = t.stockNd, modifier = modifier)
        n > 0 -> Text(entero(n), color = t.stockSi, fontWeight = FontWeight.Bold, modifier = modifier)
        else -> Text("∅", color = t.stockNo, fontWeight = FontWeight.Bold, modifier = modifier)
    }
}

@Composable fun Titulo(texto: String, modifier: Modifier = Modifier) = Text(texto, style = MaterialTheme.typography.titleMedium, fontWeight = FontWeight.SemiBold, modifier = modifier.padding(vertical = 6.dp))

@Composable fun Dato(etiqueta: String, valor: String, modifier: Modifier = Modifier) =
    Row(modifier.fillMaxWidth().padding(vertical = 2.dp), horizontalArrangement = Arrangement.SpaceBetween) {
        Text(etiqueta, color = MaterialTheme.colorScheme.onSurfaceVariant); Text(valor, fontWeight = FontWeight.Medium, textAlign = TextAlign.End, modifier = Modifier.weight(1f).padding(start = 12.dp))
    }

@Composable fun Tarjeta(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, seleccionada: Boolean = false, contenido: @Composable ColumnScope.() -> Unit) {
    val colores = CardDefaults.cardColors(containerColor = if (seleccionada) MaterialTheme.colorScheme.primaryContainer else MaterialTheme.colorScheme.surface,
        contentColor = if (seleccionada) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurface)
    val borde = BorderStroke(1.dp, MaterialTheme.colorScheme.outline)
    if (onClick != null) Card(onClick = onClick, modifier = modifier.fillMaxWidth(), colors = colores, border = borde) { Column(Modifier.padding(12.dp), content = contenido) }
    else Card(modifier = modifier.fillMaxWidth(), colors = colores, border = borde) { Column(Modifier.padding(12.dp), content = contenido) }
}

@Composable fun Boton(texto: String, modifier: Modifier = Modifier, habilitado: Boolean = true, primario: Boolean = true, onClick: () -> Unit) {
    val m = modifier.heightIn(min = 48.dp)
    if (primario) Button(onClick, m, enabled = habilitado) { Text(texto) } else OutlinedButton(onClick, m, enabled = habilitado) { Text(texto) }
}

@Composable fun CampoTexto(valor: String, alCambiar: (String) -> Unit, etiqueta: String, modifier: Modifier = Modifier, teclado: KeyboardType = KeyboardType.Text,
                           soloLectura: Boolean = false, unaLinea: Boolean = true, error: Boolean = false) =
    OutlinedTextField(valor, alCambiar, modifier.fillMaxWidth(), label = { Text(etiqueta) }, singleLine = unaLinea, readOnly = soloLectura, isError = error,
        keyboardOptions = KeyboardOptions(keyboardType = teclado))

@Composable fun CampoBuscar(valor: String, alCambiar: (String) -> Unit, modifier: Modifier = Modifier, etiqueta: String = "Buscar…", alBuscar: (() -> Unit)? = null) =
    OutlinedTextField(valor, alCambiar, modifier.fillMaxWidth(), label = { Text(etiqueta) }, singleLine = true, leadingIcon = { Icon(Icons.Default.Search, null) },
        keyboardOptions = KeyboardOptions(imeAction = androidx.compose.ui.text.input.ImeAction.Search),
        keyboardActions = androidx.compose.foundation.text.KeyboardActions(onSearch = { alBuscar?.invoke() }))

/** Cantidad con − y + para el mostrador: botones grandes, se puede teclear directamente. */
@Composable fun Cantidad(valor: Int, alCambiar: (Int) -> Unit, modifier: Modifier = Modifier, minimo: Int = 0) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically) {
        FilledTonalIconButton({ if (valor > minimo) alCambiar(valor - 1) }, Modifier.size(44.dp)) { Icon(Icons.Default.Remove, "Menos") }
        var txt by remember(valor) { mutableStateOf(valor.toString()) }
        OutlinedTextField(txt, { txt = it.filter { c -> c.isDigit() }.take(6); txt.toIntOrNull()?.let(alCambiar) }, Modifier.width(76.dp).padding(horizontal = 4.dp), singleLine = true,
            keyboardOptions = KeyboardOptions(keyboardType = KeyboardType.Number), textStyle = androidx.compose.ui.text.TextStyle(textAlign = TextAlign.Center, fontSize = 16.sp))
        FilledTonalIconButton({ alCambiar(valor + 1) }, Modifier.size(44.dp)) { Icon(Icons.Default.Add, "Más") }
    }
}

@Composable fun Confirmar(titulo: String, texto: String, textoOk: String = "Aceptar", alOk: () -> Unit, alCancelar: () -> Unit) =
    AlertDialog(onDismissRequest = alCancelar, title = { Text(titulo) }, text = { Text(texto) },
        confirmButton = { TextButton(alOk) { Text(textoOk) } }, dismissButton = { TextButton(alCancelar) { Text("Cancelar") } })

/** Opciones en fila desplazable (formas de pago, filtros…). */
@Composable fun <T> Opciones(opciones: List<Pair<T, String>>, elegido: T, alElegir: (T) -> Unit, modifier: Modifier = Modifier) {
    Row(modifier.horizontalScroll(rememberScrollState()), horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        opciones.forEach { (v, t) -> FilterChip(selected = v == elegido, onClick = { alElegir(v) }, label = { Text(t) }) }
    }
}

/** Lista y detalle lado a lado en pantallas anchas; en teléfono muestra una sola cosa a la vez. */
@Composable
fun <T> ListaDetalle(seleccion: T?, alVolver: () -> Unit, lista: @Composable () -> Unit, detalle: @Composable (T) -> Unit, sinSeleccion: String = "Elige un elemento de la lista") {
    if (LocalAncho.current) {
        Row(Modifier.fillMaxSize()) {
            Box(Modifier.weight(0.42f).fillMaxHeight()) { lista() }
            VerticalDivider()
            Box(Modifier.weight(0.58f).fillMaxHeight()) { if (seleccion != null) detalle(seleccion) else Vacio(sinSeleccion) }
        }
    } else {
        if (seleccion != null) { androidx.activity.compose.BackHandler(onBack = alVolver); detalle(seleccion) } else lista()
    }
}

@Composable fun BotonVolver(texto: String = "← Volver", alVolver: () -> Unit) { if (!LocalAncho.current) TextButton(alVolver) { Text(texto) } }

/** Lanza una acción de red desde un botón, atrapando errores en la barra inferior. */
fun AppVM.accion(scope: CoroutineScope, ocupado: ((Boolean) -> Unit)? = null, bloque: suspend () -> Unit) {
    scope.launch { ocupado?.invoke(true); try { seguro(bloque) } finally { ocupado?.invoke(false) } }
}

/**
 * Como ``accion`` pero para operaciones que meten piezas al inventario: si el servidor dice que falta la NOTA DE PRODUCTO
 * (producto nuevo o agotado) se abre el diálogo para escribirla y la operación se repite con ``notas`` = {código: nota}.
 */
fun AppVM.accionNota(scope: CoroutineScope, ocupado: ((Boolean) -> Unit)? = null, bloque: suspend (Map<String, String>) -> Unit) {
    scope.launch {
        ocupado?.invoke(true)
        try { seguro { try { bloque(emptyMap()) } catch (e: NotaRequerida) { notasPendientes = PedirNotas(e.productos, bloque) } } } finally { ocupado?.invoke(false) }
    }
}

/** Ventana que pide la nota de producto de cada artículo que entra nuevo o agotado (obligatoria, una sola vez). */
@Composable
fun DialogoNotas(vm: AppVM) {
    val p = vm.notasPendientes ?: return
    val scope = rememberCoroutineScope()
    val notas = remember(p) { mutableStateMapOf<String, String>() }
    AlertDialog(onDismissRequest = { vm.notasPendientes = null }, title = { Text("Nota de producto") },
        text = { Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            Text("Entran al inventario productos nuevos o agotados. Anota algo importante de cada uno (p. ej. «pedido por Juan, guardado en la caja A del mueble B»).", fontSize = 13.sp)
            p.productos.forEach { x -> OutlinedTextField(notas[x.codigo].orEmpty(), { notas[x.codigo] = it.take(300) }, label = { Text(x.descripcion.ifBlank { x.codigo }) },
                supportingText = { Text(x.codigo) }, modifier = Modifier.fillMaxWidth()) }
        } },
        confirmButton = { TextButton({ vm.notasPendientes = null; vm.accionNota(scope) { _ -> p.reintentar(notas.toMap()) } },
            enabled = p.productos.all { notas[it.codigo].orEmpty().isNotBlank() }) { Text("Guardar y continuar") } },
        dismissButton = { TextButton({ vm.notasPendientes = null }) { Text("Cancelar") } })
}

/** Selector de producto: busca por código, código de barras o texto. Lo usan cotizar, vender, ingreso, pedidos y ajustes. */
@Composable
fun BuscadorProducto(vm: AppVM, alElegir: (Coincidencia) -> Unit, modifier: Modifier = Modifier, etiqueta: String = "Código, código de barras o nombre") {
    var texto by remember { mutableStateOf("") }
    var res by remember { mutableStateOf<Busqueda?>(null) }
    var buscando by remember { mutableStateOf(false) }
    val scope = rememberCoroutineScope()
    fun buscar() { if (texto.isBlank()) { res = null; return }; vm.accion(scope, { buscando = it }) { res = vm.api.buscar(texto.trim()) } }
    Column(modifier) {
        CampoBuscar(texto, { texto = it }, etiqueta = etiqueta, alBuscar = ::buscar)
        if (buscando) LinearProgressIndicator(Modifier.fillMaxWidth())
        res?.let { r ->
            if (r.mensaje.isNotEmpty() && r.coincidencias.isEmpty()) Text(r.mensaje, Modifier.padding(8.dp), color = MaterialTheme.colorScheme.onSurfaceVariant)
            r.coincidencias.take(40).forEach { c ->
                Row(Modifier.fillMaxWidth().clickable { alElegir(c); texto = ""; res = null }.padding(vertical = 8.dp, horizontal = 4.dp), verticalAlignment = Alignment.CenterVertically) {
                    Column(Modifier.weight(1f)) { Text(c.nombre, maxLines = 2, overflow = TextOverflow.Ellipsis); Text(c.codigo + "  ·  " + dinero(c.precio), fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) }
                    Existencia(c.existencia, Modifier.padding(start = 8.dp))
                }
                HorizontalDivider()
            }
        }
    }
}

/** Logo del negocio (si el root subió uno) junto al nombre del programa: va en la barra superior. */
@Composable fun MarcaNegocio(vm: AppVM, modifier: Modifier = Modifier) {
    Row(modifier, verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        vm.logo?.let { Image(it, "Logo del negocio", Modifier.height(30.dp).widthIn(max = 72.dp), contentScale = androidx.compose.ui.layout.ContentScale.Fit) }
        Text(vm.negocio.nombrePrograma.ifBlank { "TlapOS" }, fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}
