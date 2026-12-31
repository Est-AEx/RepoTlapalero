"""Genera ui/Temas.kt desde los temas del programa de escritorio (una sola fuente de colores)."""
import pathlib
import sys

RAIZ = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(RAIZ / "TlapaleroApp"))
from tlapalero.gui.temas import TEMAS  # noqa: E402


def c(h: str) -> str:
    return "0xFF" + h.lstrip("#").upper()


def par(p) -> str:
    return f"Par(Color({c(p[0])}), Color({c(p[1])}))"


lineas = ["// GENERADO por tools/generar_temas.py desde TlapaleroApp/tlapalero/gui/temas.py — no editar a mano.",
          "package mx.tlapos.app.ui", "", "import androidx.compose.ui.graphics.Color", "",
          "/** Fondo y texto de un rol de color: siempre se usan JUNTOS (así nunca se confunden). */",
          "data class Par(val fondo: Color, val texto: Color)", "",
          "data class TemaTlap(", "    val clave: String, val nombre: String, val oscuro: Boolean,",
          "    val fondo: Color, val superficie: Color, val superficieAlt: Color, val encabezado: Color, val texto: Color, val textoSuave: Color,",
          "    val borde: Color, val acento: Color, val acentoTexto: Color, val seleccion: Color, val seleccionTexto: Color,",
          "    val textoError: Color, val textoAviso: Color, val stockSi: Color, val stockNo: Color, val stockNd: Color,",
          "    val roles: Map<String, Par>,", ")", "", "object Temas {", "    val todos: List<TemaTlap> = listOf("]
for t in TEMAS.values():
    roles = ", ".join(f'"{k}" to {par(v)}' for k, v in t.roles.items())
    lineas += [f'        TemaTlap("{t.clave}", "{t.nombre}", {str(t.oscuro).lower()},',
               f"            Color({c(t.fondo)}), Color({c(t.superficie)}), Color({c(t.superficie_alt)}), Color({c(t.encabezado)}), Color({c(t.texto)}), Color({c(t.texto_suave)}),",
               f"            Color({c(t.borde)}), Color({c(t.acento)}), Color({c(t.acento_texto)}), Color({c(t.seleccion)}), Color({c(t.seleccion_texto)}),",
               f"            Color({c(t.texto_error)}), Color({c(t.texto_aviso)}), Color({c(t.stock_si)}), Color({c(t.stock_no)}), Color({c(t.stock_nd)}),",
               f"            mapOf({roles})),"]
lineas += ["    )", "    fun porClave(k: String?): TemaTlap = todos.firstOrNull { it.clave == k } ?: todos[0]", "}", ""]
destino = RAIZ / "TlapaleroMovil/app/src/main/java/mx/tlapos/app/ui/Temas.kt"
destino.write_text("\n".join(lineas), encoding="utf-8")
print("escrito", destino)
