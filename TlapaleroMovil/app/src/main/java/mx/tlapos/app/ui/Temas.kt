// GENERADO por tools/generar_temas.py desde TlapaleroApp/tlapalero/gui/temas.py — no editar a mano.
package mx.tlapos.app.ui

import androidx.compose.ui.graphics.Color

/** Fondo y texto de un rol de color: siempre se usan JUNTOS (así nunca se confunden). */
data class Par(val fondo: Color, val texto: Color)

data class TemaTlap(
    val clave: String, val nombre: String, val oscuro: Boolean,
    val fondo: Color, val superficie: Color, val superficieAlt: Color, val encabezado: Color, val texto: Color, val textoSuave: Color,
    val borde: Color, val acento: Color, val acentoTexto: Color, val seleccion: Color, val seleccionTexto: Color,
    val textoError: Color, val textoAviso: Color, val stockSi: Color, val stockNo: Color, val stockNd: Color,
    val roles: Map<String, Par>,
)

object Temas {
    val todos: List<TemaTlap> = listOf(
        TemaTlap("claro", "Claro", false,
            Color(0xFFF2F4F7), Color(0xFFFFFFFF), Color(0xFFEEF2F7), Color(0xFFE3E9F1), Color(0xFF1C2733), Color(0xFF4A5866),
            Color(0xFFC8D0DA), Color(0xFF2563B0), Color(0xFFFFFFFF), Color(0xFF2F6FBA), Color(0xFFFFFFFF),
            Color(0xFFB00020), Color(0xFF8A5300), Color(0xFF0F6B2F), Color(0xFFB3001B), Color(0xFF5B6670),
            mapOf("agotado" to Par(Color(0xFFFBD3D6), Color(0xFF650D17)), "bajo" to Par(Color(0xFFFFEEB0), Color(0xFF4F3B00)), "aviso" to Par(Color(0xFFFFE8A8), Color(0xFF4F3B00)), "ok" to Par(Color(0xFFCFEED8), Color(0xFF0D4220)), "info" to Par(Color(0xFFD3E6FB), Color(0xFF0B2A52)), "error" to Par(Color(0xFFF7C6C6), Color(0xFF600B0B)), "sin_precio" to Par(Color(0xFFFFE2DC), Color(0xFF6A1B0C)), "media" to Par(Color(0xFFFFF3C4), Color(0xFF4F3B00)), "baja" to Par(Color(0xFFFCD5CD), Color(0xFF651C10)))),
        TemaTlap("oscuro", "Oscuro", true,
            Color(0xFF1A1D21), Color(0xFF22272D), Color(0xFF292F36), Color(0xFF2E353D), Color(0xFFE8EBEF), Color(0xFFAAB4C0),
            Color(0xFF3A424B), Color(0xFF2B6CD6), Color(0xFFFFFFFF), Color(0xFF2F6FBA), Color(0xFFFFFFFF),
            Color(0xFFFF8A95), Color(0xFFFFC65A), Color(0xFF5EE08A), Color(0xFFFF7B8A), Color(0xFF9AA7B4),
            mapOf("agotado" to Par(Color(0xFF5B1B21), Color(0xFFFFD4D8)), "bajo" to Par(Color(0xFF574410), Color(0xFFFFEAAE)), "aviso" to Par(Color(0xFF574410), Color(0xFFFFEAAE)), "ok" to Par(Color(0xFF1B4A2A), Color(0xFFD2F4DC)), "info" to Par(Color(0xFF1C3B5E), Color(0xFFD4E6FF)), "error" to Par(Color(0xFF661A1A), Color(0xFFFFDEDE)), "sin_precio" to Par(Color(0xFF5B1F1A), Color(0xFFFFD9D2)), "media" to Par(Color(0xFF4C4113), Color(0xFFFFF0B5)), "baja" to Par(Color(0xFF5A271F), Color(0xFFFFD8CF)))),
        TemaTlap("medianoche", "Medianoche (azul profundo)", true,
            Color(0xFF0A0F1E), Color(0xFF10172B), Color(0xFF162038), Color(0xFF1A2542), Color(0xFFE6ECFA), Color(0xFF9FB0D0),
            Color(0xFF26335A), Color(0xFF0E7490), Color(0xFFFFFFFF), Color(0xFF0E7490), Color(0xFFFFFFFF),
            Color(0xFFFF8A95), Color(0xFFFFC65A), Color(0xFF5EE08A), Color(0xFFFF7B8A), Color(0xFF93A3C2),
            mapOf("agotado" to Par(Color(0xFF5B1B21), Color(0xFFFFD4D8)), "bajo" to Par(Color(0xFF574410), Color(0xFFFFEAAE)), "aviso" to Par(Color(0xFF574410), Color(0xFFFFEAAE)), "ok" to Par(Color(0xFF1B4A2A), Color(0xFFD2F4DC)), "info" to Par(Color(0xFF1C3B5E), Color(0xFFD4E6FF)), "error" to Par(Color(0xFF661A1A), Color(0xFFFFDEDE)), "sin_precio" to Par(Color(0xFF5B1F1A), Color(0xFFFFD9D2)), "media" to Par(Color(0xFF4C4113), Color(0xFFFFF0B5)), "baja" to Par(Color(0xFF5A271F), Color(0xFFFFD8CF)))),
        TemaTlap("ferreteria", "Ferretería (cálido)", false,
            Color(0xFFF1ECE2), Color(0xFFFFFDF8), Color(0xFFF6F0E4), Color(0xFFE7DFCE), Color(0xFF2B2118), Color(0xFF5D5043),
            Color(0xFFD3C8B5), Color(0xFFB9420A), Color(0xFFFFFFFF), Color(0xFFB9420A), Color(0xFFFFFFFF),
            Color(0xFFA3001A), Color(0xFF7A4A00), Color(0xFF0F6B2F), Color(0xFFA3001A), Color(0xFF625547),
            mapOf("agotado" to Par(Color(0xFFFBD3D6), Color(0xFF650D17)), "bajo" to Par(Color(0xFFFFEEB0), Color(0xFF4F3B00)), "aviso" to Par(Color(0xFFFFE8A8), Color(0xFF4F3B00)), "ok" to Par(Color(0xFFCFEED8), Color(0xFF0D4220)), "info" to Par(Color(0xFFD3E6FB), Color(0xFF0B2A52)), "error" to Par(Color(0xFFF7C6C6), Color(0xFF600B0B)), "sin_precio" to Par(Color(0xFFFFE2DC), Color(0xFF6A1B0C)), "media" to Par(Color(0xFFFFF3C4), Color(0xFF4F3B00)), "baja" to Par(Color(0xFFFCD5CD), Color(0xFF651C10)))),
        TemaTlap("bosque", "Bosque (verde oscuro)", true,
            Color(0xFF101A14), Color(0xFF16241B), Color(0xFF1C2D22), Color(0xFF22362A), Color(0xFFE3EFE6), Color(0xFF9FB8A8),
            Color(0xFF2F4A38), Color(0xFF2A7A50), Color(0xFFFFFFFF), Color(0xFF2A7A50), Color(0xFFFFFFFF),
            Color(0xFFFF8A95), Color(0xFFFFC65A), Color(0xFF6EE7A0), Color(0xFFFF7B8A), Color(0xFF8FA89A),
            mapOf("agotado" to Par(Color(0xFF5B1B21), Color(0xFFFFD4D8)), "bajo" to Par(Color(0xFF574410), Color(0xFFFFEAAE)), "aviso" to Par(Color(0xFF574410), Color(0xFFFFEAAE)), "ok" to Par(Color(0xFF1B4A2A), Color(0xFFD2F4DC)), "info" to Par(Color(0xFF1C3B5E), Color(0xFFD4E6FF)), "error" to Par(Color(0xFF661A1A), Color(0xFFFFDEDE)), "sin_precio" to Par(Color(0xFF5B1F1A), Color(0xFFFFD9D2)), "media" to Par(Color(0xFF4C4113), Color(0xFFFFF0B5)), "baja" to Par(Color(0xFF5A271F), Color(0xFFFFD8CF)))),
        TemaTlap("contraste", "Alto contraste", true,
            Color(0xFF000000), Color(0xFF000000), Color(0xFF141414), Color(0xFF202020), Color(0xFFFFFFFF), Color(0xFFE0E0E0),
            Color(0xFFFFFFFF), Color(0xFFFFD400), Color(0xFF000000), Color(0xFFFFD400), Color(0xFF000000),
            Color(0xFFFF6B6B), Color(0xFFFFD400), Color(0xFF4DFF88), Color(0xFFFF6B6B), Color(0xFFD0D0D0),
            mapOf("agotado" to Par(Color(0xFF8A0000), Color(0xFFFFFFFF)), "bajo" to Par(Color(0xFFFFD400), Color(0xFF000000)), "aviso" to Par(Color(0xFFFFD400), Color(0xFF000000)), "ok" to Par(Color(0xFF006B2B), Color(0xFFFFFFFF)), "info" to Par(Color(0xFF0050C8), Color(0xFFFFFFFF)), "error" to Par(Color(0xFFB00000), Color(0xFFFFFFFF)), "sin_precio" to Par(Color(0xFFB00000), Color(0xFFFFFFFF)), "media" to Par(Color(0xFFFFD400), Color(0xFF000000)), "baja" to Par(Color(0xFFFF8A00), Color(0xFF000000)))),
    )
    fun porClave(k: String?): TemaTlap = todos.firstOrNull { it.clave == k } ?: todos[0]
}
