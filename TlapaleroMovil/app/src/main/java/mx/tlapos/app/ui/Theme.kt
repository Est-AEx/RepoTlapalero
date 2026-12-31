package mx.tlapos.app.ui

import androidx.compose.foundation.isSystemInDarkTheme
import androidx.compose.material3.ColorScheme
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.darkColorScheme
import androidx.compose.material3.lightColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.CompositionLocalProvider
import androidx.compose.runtime.staticCompositionLocalOf
import androidx.compose.ui.graphics.Color

val LocalTema = staticCompositionLocalOf { Temas.todos.first() }

fun temaPorClave(c: String): TemaTlap = Temas.porClave(c)

fun esquema(t: TemaTlap): ColorScheme {
    val base = if (t.oscuro) darkColorScheme() else lightColorScheme()
    return base.copy(
        primary = t.acento, onPrimary = t.acentoTexto, primaryContainer = t.seleccion, onPrimaryContainer = t.seleccionTexto,
        secondary = t.acento, onSecondary = t.acentoTexto, secondaryContainer = t.seleccion, onSecondaryContainer = t.seleccionTexto,
        background = t.fondo, onBackground = t.texto, surface = t.superficie, onSurface = t.texto,
        surfaceVariant = t.superficieAlt, onSurfaceVariant = t.textoSuave, outline = t.borde, outlineVariant = t.borde,
        error = t.textoError, onError = Color.White, errorContainer = t.superficieAlt, onErrorContainer = t.textoError,
        surfaceContainer = t.superficieAlt, surfaceContainerHigh = t.encabezado, surfaceContainerHighest = t.encabezado,
        surfaceContainerLow = t.superficie, surfaceContainerLowest = t.superficie, inverseSurface = t.texto, inverseOnSurface = t.fondo,
    )
}

@Composable
fun TlapTheme(tema: TemaTlap, contenido: @Composable () -> Unit) {
    CompositionLocalProvider(LocalTema provides tema) {
        MaterialTheme(colorScheme = esquema(tema), content = contenido)
    }
}
