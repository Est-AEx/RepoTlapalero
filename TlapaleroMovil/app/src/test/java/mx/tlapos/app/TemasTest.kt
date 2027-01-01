package mx.tlapos.app

import androidx.compose.ui.graphics.Color
import mx.tlapos.app.ui.Temas
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.pow

class TemasTest {
    private fun lum(c: Color): Double { fun f(x: Float): Double { val v = x.toDouble(); return if (v <= 0.03928) v / 12.92 else ((v + 0.055) / 1.055).pow(2.4) }; return 0.2126 * f(c.red) + 0.7152 * f(c.green) + 0.0722 * f(c.blue) }
    private fun contraste(a: Color, b: Color): Double { val x = lum(a); val y = lum(b); return (maxOf(x, y) + 0.05) / (minOf(x, y) + 0.05) }

    @Test fun hayLosNueveTemas() { assertEquals(9, Temas.todos.size); assertTrue(Temas.todos.any { it.oscuro }); assertEquals(Temas.todos[0], Temas.porClave("no-existe")) }

    @Test fun todoTextoSeLeeEnCualquierTema() {
        for (t in Temas.todos) {
            val pares = mutableListOf("texto/fondo" to (t.texto to t.fondo), "texto/superficie" to (t.texto to t.superficie), "texto/encabezado" to (t.texto to t.encabezado),
                "acentoTexto/acento" to (t.acentoTexto to t.acento), "seleccionTexto/seleccion" to (t.seleccionTexto to t.seleccion),
                "suave/fondo" to (t.textoSuave to t.fondo), "suave/superficie" to (t.textoSuave to t.superficie), "error/fondo" to (t.textoError to t.fondo), "error/superficie" to (t.textoError to t.superficie),
                "stockSi/superficie" to (t.stockSi to t.superficie), "stockNo/superficie" to (t.stockNo to t.superficie))
            t.roles.forEach { (k, p) -> pares += "rol $k" to (p.texto to p.fondo) }
            for ((nombre, par) in pares) assertTrue("${t.clave} $nombre contraste ${"%.2f".format(contraste(par.first, par.second))} < 4.5", contraste(par.first, par.second) >= 4.5)
        }
    }
}
