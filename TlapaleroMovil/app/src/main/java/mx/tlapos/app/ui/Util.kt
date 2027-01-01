package mx.tlapos.app.ui

import android.content.Context
import android.content.Intent
import androidx.core.content.FileProvider
import mx.tlapos.app.data.Direccion
import java.io.File
import java.text.NumberFormat
import java.util.Locale

private val MX = Locale("es", "MX")
fun dinero(x: Double): String = NumberFormat.getCurrencyInstance(MX).format(x)
fun entero(x: Int): String = NumberFormat.getIntegerInstance(MX).format(x)

/** "2026-12-31 00:12:23" → "31/12/2026 00:12" (el servidor guarda UTC o local según la tabla; aquí solo se acomoda para leer). */
fun fechaCorta(s: String): String {
    if (s.length < 16) return s
    return "${s.substring(8, 10)}/${s.substring(5, 7)}/${s.substring(0, 4)} ${s.substring(11, 16)}"
}

fun hoy(): String = java.time.LocalDate.now().toString()

/** Convierte "12,5" o "12.5" en número; nulo si no es un número. */
fun numero(t: String): Double? = t.trim().replace(",", ".").toDoubleOrNull()
fun enteroDe(t: String): Int? = t.trim().toIntOrNull()

fun compartirArchivo(ctx: Context, bytes: ByteArray, nombre: String, mime: String) {
    val dir = File(ctx.cacheDir, "compartir").apply { mkdirs() }
    val f = File(dir, nombre.replace(Regex("[^A-Za-z0-9._-]"), "_")).apply { writeBytes(bytes) }
    val uri = FileProvider.getUriForFile(ctx, "${ctx.packageName}.archivos", f)
    val i = Intent(Intent.ACTION_SEND).apply { type = mime; putExtra(Intent.EXTRA_STREAM, uri); addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION) }
    ctx.startActivity(Intent.createChooser(i, nombre).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
}

fun compartirTexto(ctx: Context, texto: String, titulo: String = "Compartir") {
    val i = Intent(Intent.ACTION_SEND).apply { type = "text/plain"; putExtra(Intent.EXTRA_TEXT, texto) }
    ctx.startActivity(Intent.createChooser(i, titulo).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
}

/** Lee una imagen del teléfono y la reduce (lado máx. 1600 px) a JPEG para subirla al servidor. */
fun fotoComoJpeg(ctx: Context, uri: android.net.Uri): ByteArray? = try {
    val bmp = ctx.contentResolver.openInputStream(uri)?.use { android.graphics.BitmapFactory.decodeStream(it) }
    bmp?.let {
        val f = minOf(1.0, 1600.0 / maxOf(it.width, it.height))
        val e = if (f < 1.0) android.graphics.Bitmap.createScaledBitmap(it, (it.width * f).toInt().coerceAtLeast(1), (it.height * f).toInt().coerceAtLeast(1), true) else it
        java.io.ByteArrayOutputStream().also { o -> e.compress(android.graphics.Bitmap.CompressFormat.JPEG, 88, o) }.toByteArray()
    }
} catch (_: Exception) { null }

/** Abre el punto en la app de mapas (Google Maps u otra). */
fun abrirMapa(ctx: Context, direccion: Direccion) {
    val uri = if (direccion.lat != null && direccion.lng != null) android.net.Uri.parse("geo:${direccion.lat},${direccion.lng}?q=${direccion.lat},${direccion.lng}(${android.net.Uri.encode(direccion.etiqueta.ifBlank { "Entrega" })})")
        else android.net.Uri.parse("geo:0,0?q=${android.net.Uri.encode(direccion.direccion)}")
    val i = Intent(Intent.ACTION_VIEW, uri).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
    try { ctx.startActivity(i) } catch (_: Exception) {
        if (direccion.mapa.isNotBlank()) ctx.startActivity(Intent(Intent.ACTION_VIEW, android.net.Uri.parse(direccion.mapa)).addFlags(Intent.FLAG_ACTIVITY_NEW_TASK))
    }
}
