package mx.tlapos.app.ui.pantallas

import androidx.compose.foundation.clickable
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
import androidx.compose.ui.graphics.asImageBitmap
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.withContext
import mx.tlapos.app.AppVM
import mx.tlapos.app.data.*
import mx.tlapos.app.ui.*

/** Catálogo: búsqueda por texto/código/código de barras, navegación material → subtipo → medida y ficha del producto. */
@Composable
fun PantallaCatalogo(vm: AppVM) {
    var texto by remember { mutableStateOf("") }
    var consulta by remember { mutableStateOf("") }
    var escaneando by remember { mutableStateOf(false) }
    var material by remember { mutableStateOf<String?>(null) }
    var subtipo by remember { mutableStateOf<String?>(null) }
    var medida by remember { mutableStateOf<String?>(null) }
    var elegido by remember { mutableStateOf<String?>(null) }
    var soloExistencia by remember { mutableStateOf(false) }
    val mats = cargar(vm) { it.materiales() }
    val subs = cargar(vm, material) { api -> material?.let { api.subtipos(it) } ?: emptyList() }
    val meds = cargar(vm, material, subtipo) { api -> if (material != null && subtipo != null) api.medidas(material!!, subtipo!!) else emptyList() }
    val busq = cargar(vm, consulta) { api -> if (consulta.isBlank()) Busqueda() else api.buscar(consulta.trim()) }
    val prods = cargar(vm, material, subtipo, medida, soloExistencia, consulta) { api ->
        if (consulta.isNotBlank() || material == null) PaginaProductos() else api.productos(material, subtipo, medida, soloConExistencia = soloExistencia, limite = 300) }

    var generarCatalogo by remember { mutableStateOf(false) }
    if (generarCatalogo) DialogoCatalogo(vm, mats.valor.orEmpty(), alCerrar = { generarCatalogo = false })
    LaunchedEffect(busq.valor) { busq.valor?.let { b -> if (b.tipo != "texto" && b.coincidencias.size == 1) elegido = b.coincidencias[0].codigo } }

    ListaDetalle(elegido, { elegido = null }, lista = {
        LazyColumn(Modifier.fillMaxSize(), contentPadding = PaddingValues(8.dp), verticalArrangement = Arrangement.spacedBy(4.dp)) {
            item { CampoBuscar(texto, { texto = it }, etiqueta = "Nombre, código o código de barras", alBuscar = { consulta = texto }) }
            item { Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
                Boton("Buscar", Modifier.weight(1f)) { consulta = texto }
                Boton(if (escaneando) "Cerrar cámara" else "Escanear", Modifier.weight(1f), primario = false) { escaneando = !escaneando } } }
            item { Boton("Generar catálogo en PDF", Modifier.fillMaxWidth(), primario = false) { generarCatalogo = true } }
            if (escaneando) item { PanelEscaneo({ t -> texto = t; consulta = t }, alto = 160) }
            if (consulta.isNotBlank()) {
                item { Row(verticalAlignment = Alignment.CenterVertically) { Text("Resultados de «$consulta»", Modifier.weight(1f), fontSize = 13.sp); TextButton({ consulta = ""; texto = "" }) { Text("Limpiar") } } }
                item { busq.mostrar(vm) { b -> if (b.mensaje.isNotEmpty() && b.coincidencias.isEmpty()) Vacio(b.mensaje) } }
                items(busq.valor?.coincidencias.orEmpty(), key = { it.codigo }) { c -> FilaProd(c.nombre, c.codigo, c.precio, c.existencia, elegido == c.codigo) { elegido = c.codigo } }
            } else {
                item { Titulo("Explorar") }
                item { mats.mostrar(vm) { l -> Opciones(listOf<Pair<String?, String>>(null to "Todos") + l.map { it.clave to it.titulo.ifBlank { it.nombre } }, material, { material = it; subtipo = null; medida = null }) } }
                if (material != null) item { subs.mostrar(vm) { l -> Opciones(listOf<Pair<String?, String>>(null to "Todos los tipos") + l.map { it.clave to it.nombre }, subtipo, { subtipo = it; medida = null }) } }
                if (subtipo != null) item { meds.mostrar(vm) { l -> Opciones(listOf<Pair<String?, String>>(null to "Todas las medidas") + l.map { it.clave to it.texto }, medida, { medida = it }) } }
                if (material != null) item { FilterChip(soloExistencia, { soloExistencia = !soloExistencia }, { Text("Solo con existencia") }) }
                if (material == null) item { Vacio("Escribe una búsqueda o elige un material para explorar.") }
                else item { prods.mostrar(vm) { p -> Text("${p.total} artículos" + if (p.total > p.filas.size) " (mostrando ${p.filas.size}: afina con tipo o medida)" else "", fontSize = 12.sp, color = MaterialTheme.colorScheme.onSurfaceVariant) } }
                items(prods.valor?.filas.orEmpty(), key = { it.codigo }) { f -> FilaProd(f.nombre, f.codigo, f.precio, f.existencia, elegido == f.codigo) { elegido = f.codigo } }
            }
        }
    }, detalle = { c -> FichaProducto(vm, c, alVolver = { elegido = null }) }, sinSeleccion = "Elige un producto para ver su ficha")
}

@Composable
private fun FilaProd(nombre: String, codigo: String, precio: Double, existencia: Int?, sel: Boolean, alTocar: () -> Unit) {
    Tarjeta(onClick = alTocar, seleccionada = sel) { Row(verticalAlignment = Alignment.CenterVertically, horizontalArrangement = Arrangement.spacedBy(8.dp)) {
        Column(Modifier.weight(1f)) { Text(nombre, maxLines = 2); Text(codigo, fontSize = 12.sp, color = if (sel) MaterialTheme.colorScheme.onPrimaryContainer else MaterialTheme.colorScheme.onSurfaceVariant) }
        Text(if (precio > 0) dinero(precio) else "Sin precio", color = if (precio > 0) LocalContentColorCompat() else MaterialTheme.colorScheme.error)
        Existencia(existencia, Modifier.widthIn(min = 28.dp)) } }
}
@Composable private fun LocalContentColorCompat() = androidx.compose.material3.LocalContentColor.current

@Composable
fun FichaProducto(vm: AppVM, codigo: String, alVolver: () -> Unit) {
    val scope = rememberCoroutineScope()
    val p = cargar(vm, codigo) { it.producto(codigo) }
    var precio by remember(codigo) { mutableStateOf("") }
    var alta by remember(codigo) { mutableStateOf("") }
    var cant by remember(codigo) { mutableIntStateOf(1) }
    LazyColumn(Modifier.fillMaxSize().padding(12.dp), verticalArrangement = Arrangement.spacedBy(8.dp)) {
        item { BotonVolver(alVolver = alVolver) }
        item { p.mostrar(vm) { x -> Column(verticalArrangement = Arrangement.spacedBy(8.dp)) {
            FotoProducto(vm, x.codigo)
            Tarjeta { Text(x.nombre, style = MaterialTheme.typography.titleMedium); Text("Código ${x.codigo}" + if (x.claveMostrar.isNotBlank() && x.claveMostrar != x.codigo) " · ${x.claveMostrar}" else "", color = MaterialTheme.colorScheme.onSurfaceVariant)
                Dato("Precio (IVA incluido)", if (x.precio > 0) dinero(x.precio) else "Sin precio")
                Row(Modifier.fillMaxWidth(), horizontalArrangement = Arrangement.SpaceBetween) { Text("En existencia", color = MaterialTheme.colorScheme.onSurfaceVariant); Existencia(x.existencia) }
                if (x.minimo != null) Dato("Mínimo", "${x.minimo}") }
            Tarjeta { Titulo("Agregar a la venta o cotización"); Cantidad(cant, { cant = it }, minimo = 1)
                Boton("Agregar $cant al carrito", Modifier.fillMaxWidth().padding(top = 6.dp), habilitado = x.precio > 0) { vm.agregarAlCarrito(x.codigo, x.nombre, x.precio, x.existencia, cant); vm.avisar("Agregado al carrito") }
                if (x.precio <= 0) Text("Pon un precio para poder venderlo.", color = MaterialTheme.colorScheme.error, fontSize = 13.sp) }
            Tarjeta { Titulo("Precio"); CampoTexto(precio, { precio = it }, "Nuevo precio con IVA", teclado = KeyboardType.Decimal)
                Boton("Guardar precio", Modifier.padding(top = 6.dp), habilitado = numero(precio) != null) { vm.accion(scope) { vm.api.fijarPrecio(x.codigo, numero(precio)!!); precio = ""; vm.avisar("Precio guardado (se puede deshacer en Precios)") } } }
            if (x.existencia == null) Tarjeta { Titulo("Inventario"); Text("Este artículo aún no se controla.", fontSize = 13.sp)
                CampoTexto(alta, { alta = it }, "Existencia inicial contada", teclado = KeyboardType.Number)
                Boton("Dar de alta en inventario", Modifier.padding(top = 6.dp), habilitado = enteroDe(alta) != null) { vm.accionNota(scope) { n -> vm.api.controlar(x.codigo, enteroDe(alta), null, false, n[x.codigo].orEmpty()); alta = ""; vm.avisar("Dado de alta") } } }
            x.sat?.let { s -> Tarjeta { Titulo("SAT"); Dato("Clave producto/servicio", s.claveProdServ); Text(s.descripcion, fontSize = 13.sp); Dato("Unidad", "${s.claveUnidad} ${s.unidad}"); Dato("Confianza", s.confianza + if (s.origen.isNotBlank()) " (${s.origen})" else "") } }
            if (x.codigosExternos.isNotEmpty()) Tarjeta { Titulo("Códigos de barras de fabricantes"); x.codigosExternos.forEach { Text("${it.gtin}  ${it.marca} ${it.descripcion}".trim(), fontSize = 13.sp) } }
        } } }
    }
}


/** Foto del producto, servida por el servidor. El root puede subir o cambiar la foto desde aquí (se guarda con el nombre correcto en el servidor). */
@Composable
fun FotoProducto(vm: AppVM, codigo: String) {
    val scope = rememberCoroutineScope()
    val ctx = androidx.compose.ui.platform.LocalContext.current
    var version by remember(codigo) { mutableIntStateOf(0) }
    val foto = cargar(vm, codigo, version) { api -> try { api.imagenProducto(codigo) } catch (e: ApiError) { if (e.status == 404) null else throw e } }
    val bmp = remember(foto.valor) { foto.valor?.let { b -> android.graphics.BitmapFactory.decodeByteArray(b, 0, b.size)?.asImageBitmap() } }
    val elegir = androidx.activity.compose.rememberLauncherForActivityResult(androidx.activity.result.contract.ActivityResultContracts.GetContent()) { uri ->
        if (uri != null) vm.accion(scope) {
            val jpg = withContext(Dispatchers.IO) { fotoComoJpeg(ctx, uri) } ?: throw ApiError(400, "No se pudo leer esa imagen")
            vm.api.subirImagenProducto(codigo.substring(0, 1), codigo.substring(1, 3), jpg)
            version++; vm.avisar("Foto guardada en el servidor")
        }
    }
    val esRoot = vm.sesion?.esRoot == true
    if (bmp == null && !esRoot) return
    Tarjeta {
        if (bmp != null) androidx.compose.foundation.Image(bmp, "Foto del producto", Modifier.fillMaxWidth().heightIn(max = 240.dp), contentScale = androidx.compose.ui.layout.ContentScale.Fit)
        else Text("Este producto aún no tiene foto.", fontSize = 13.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
        if (esRoot) Boton(if (bmp == null) "Subir foto" else "Cambiar foto", Modifier.fillMaxWidth().padding(top = 6.dp), primario = false) { elegir.launch("image/*") }
        if (esRoot) Text("La foto sirve para todos los productos de ese tipo (mismo material y subtipo).", fontSize = 11.sp, color = MaterialTheme.colorScheme.onSurfaceVariant)
    }
}

@Composable
private fun DialogoCatalogo(vm: AppVM, materiales: List<Material>, alCerrar: () -> Unit) {
    val ctx = androidx.compose.ui.platform.LocalContext.current
    val scope = rememberCoroutineScope()
    var formato by remember { mutableStateOf("lista") }
    var precios by remember { mutableStateOf(true) }
    var elegidos by remember { mutableStateOf(setOf<String>()) }
    var ocupado by remember { mutableStateOf(false) }
    AlertDialog(onDismissRequest = { if (!ocupado) alCerrar() }, title = { Text("Catálogo en PDF") },
        text = { LazyColumn(verticalArrangement = Arrangement.spacedBy(6.dp)) {
            item { Text("El PDF se genera en el servidor con las fotos y los precios de hoy; puede tardar unos minutos si son muchos materiales.", fontSize = 12.sp) }
            item { Opciones(listOf("lista" to "Lista de precios", "normal" to "Catálogo con fotos", "simplificado" to "Simplificado"), formato, { formato = it }) }
            item { Row(verticalAlignment = Alignment.CenterVertically) { Switch(precios, { precios = it }, enabled = formato != "simplificado"); Text("  Mostrar precios") } }
            item { Titulo("Materiales (ninguno = todos)") }
            items(materiales, key = { it.clave }) { m -> Row(verticalAlignment = Alignment.CenterVertically) {
                Checkbox(m.clave in elegidos, { c -> elegidos = if (c) elegidos + m.clave else elegidos - m.clave }); Text(m.titulo.ifBlank { m.nombre }) } }
        } },
        confirmButton = { TextButton({ vm.accion(scope, { ocupado = it }) {
            val pdf = vm.api.catalogoPdf(formato, elegidos.toList().ifEmpty { null }, precios)
            compartirArchivo(ctx, pdf, "catalogo_$formato.pdf", "application/pdf"); alCerrar() } }, enabled = !ocupado) { Text(if (ocupado) "Generando…" else "Generar y compartir") } },
        dismissButton = { TextButton(alCerrar, enabled = !ocupado) { Text("Cancelar") } })
}
