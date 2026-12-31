"""Motor de apariencia: aplica el tema (paleta + hoja de estilos), tamaño de letra, márgenes y tamaño inicial de ventana."""
from __future__ import annotations

from PySide6.QtCore import QEvent, QObject, QRect
from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import (QApplication, QLabel, QColorDialog, QDialog, QFileDialog, QFontDialog, QInputDialog, QMessageBox, QProxyStyle,
                               QStyle)

from ..core.preferencias import TAM_LETRA
from .temas import TEMAS, Tema

_estado: dict = {"tema": TEMAS["claro"], "sin_control_rojo": False, "margen": 18}
_estilo = None
_filtro = None


def tema_actual() -> Tema:
    return _estado["tema"]


def margen_actual() -> int:
    return _estado["margen"]


def sin_control_rojo() -> bool:
    return _estado["sin_control_rojo"]


class EstiloTlapOS(QProxyStyle):
    """Fusion, pero con selectores «clásicos»: sin el menú desplegable translúcido que en algunos entornos (WSLg) deja
    una imagen fantasma después de elegir una opción."""

    def __init__(self):
        super().__init__("Fusion")

    def styleHint(self, hint, option=None, widget=None, returnData=None):
        if hint == QStyle.StyleHint.SH_ComboBox_Popup:
            return 0
        return super().styleHint(hint, option, widget, returnData)


def paleta(t: Tema) -> QPalette:
    p = QPalette()
    c = QColor
    for rol, color in ((QPalette.Window, t.fondo), (QPalette.WindowText, t.texto), (QPalette.Base, t.superficie),
                       (QPalette.AlternateBase, t.superficie_alt), (QPalette.Text, t.texto), (QPalette.Button, t.superficie_alt),
                       (QPalette.ButtonText, t.texto), (QPalette.ToolTipBase, t.superficie), (QPalette.ToolTipText, t.texto),
                       (QPalette.Highlight, t.seleccion), (QPalette.HighlightedText, t.seleccion_texto),
                       (QPalette.PlaceholderText, t.texto_suave), (QPalette.Link, t.acento if t.oscuro is False else t.barra_resalte),
                       (QPalette.BrightText, "#ffffff"), (QPalette.Mid, t.borde), (QPalette.Dark, t.borde),
                       (QPalette.Light, t.superficie), (QPalette.Midlight, t.superficie_alt)):
        p.setColor(rol, c(color))
    for rol in (QPalette.Text, QPalette.WindowText, QPalette.ButtonText):
        p.setColor(QPalette.Disabled, rol, c(t.texto_suave))
    return p


def hoja_de_estilos(t: Tema, px: int) -> str:
    return f"""
QMainWindow, QWidget {{ font-size: {px}px; }}
QMainWindow, QDialog {{ background: {t.fondo}; }}
QToolTip {{ background: {t.superficie}; color: {t.texto}; border: 1px solid {t.borde}; padding: 4px; }}
QComboBox QAbstractItemView {{ background: {t.superficie}; color: {t.texto}; border: 1px solid {t.borde};
    selection-background-color: {t.seleccion}; selection-color: {t.seleccion_texto}; outline: 0; }}
QTableWidget, QTableView {{ background: {t.superficie}; alternate-background-color: {t.superficie_alt}; color: {t.texto};
    gridline-color: {t.borde}; selection-background-color: {t.seleccion}; selection-color: {t.seleccion_texto}; }}
QHeaderView::section {{ background: {t.encabezado}; color: {t.texto}; padding: 5px; border: none;
    border-right: 1px solid {t.borde}; font-weight: bold; }}
QTabWidget::pane {{ border: 1px solid {t.borde}; top: -1px; }}
QTabBar::tab {{ background: {t.superficie_alt}; color: {t.texto}; padding: 7px 14px; border: 1px solid {t.borde};
    border-bottom: none; margin-right: 2px; }}
QTabBar::tab:selected {{ background: {t.superficie}; font-weight: bold; border-top: 3px solid {t.acento}; }}
QPushButton {{ padding: 6px 14px; background: {t.superficie_alt}; color: {t.texto}; border: 1px solid {t.borde}; border-radius: 4px; }}
QPushButton:hover {{ border-color: {t.acento}; }}
QPushButton:disabled {{ color: {t.texto_suave}; }}
QPushButton#primario {{ background: {t.acento}; color: {t.acento_texto}; font-weight: bold; border: 1px solid {t.acento};
    border-radius: 4px; padding: 7px 18px; }}
QPushButton#primario:disabled {{ background: {t.superficie_alt}; color: {t.texto_suave}; border-color: {t.borde}; }}
QLabel#total {{ font-size: {px + 3}px; font-weight: bold; }}
QLabel#error {{ color: {t.texto_error}; }}
QLabel#aviso {{ color: {t.texto_aviso}; font-weight: bold; }}
QLabel#foto {{ border: 1px solid {t.borde}; background: {t.superficie_alt}; }}
QWidget#panelIzq {{ background: {t.barra}; }}
QLabel#tituloApp {{ color: {t.barra_resalte}; font-size: {px + 3}px; font-weight: bold; padding: 18px 0 10px 8px; }}
QListWidget#barra {{ background: {t.barra}; color: {t.barra_texto}; border: none; font-size: {px + 2}px; outline: 0; }}
QListWidget#barra::item {{ padding: 14px 18px; }}
QListWidget#barra::item:selected {{ background: {t.barra_activo}; color: {t.barra_activo_texto}; border-left: 4px solid {t.barra_resalte}; }}
QListWidget#barra:disabled {{ color: {t.texto_suave}; }}
QPushButton#deshacer {{ margin: 10px; background: {t.barra_boton}; color: {t.barra_texto}; border: none; padding: 9px; }}
QGroupBox {{ border: 1px solid {t.borde}; border-radius: 4px; margin-top: 12px; padding-top: 8px; }}
QGroupBox::title {{ subcontrol-origin: margin; left: 10px; padding: 0 4px; }}
"""


class FiltroMargenes(QObject):
    """Da margen a las ventanas de diálogo propias cuando se abren (las páginas lo reciben aparte)."""
    AJENOS = (QMessageBox, QFileDialog, QInputDialog, QColorDialog, QFontDialog)

    def eventFilter(self, obj, ev):
        if ev.type() == QEvent.Show and isinstance(obj, QDialog) and not isinstance(obj, self.AJENOS):
            aplicar_margen(obj)
            ajustar_etiquetas(obj)
        return False


def ajustar_etiquetas(widget, largo: int = 50) -> None:
    """Los textos largos pasan a varias líneas: un QLabel sin salto de línea exige el ancho de TODO su texto y obliga a la ventana a
    ser más ancha que la pantalla."""
    for lbl in widget.findChildren(QLabel):
        if lbl.wordWrap() or len(lbl.text()) <= largo:
            continue
        pm = lbl.pixmap()
        if pm is not None and not pm.isNull():            # una imagen no se parte
            continue
        lbl.setWordWrap(True)


def aplicar_margen(widget, px: int | None = None) -> None:
    px = margen_actual() if px is None else px
    lay = widget.layout()
    if lay is not None:
        lay.setContentsMargins(px, px, px, px)
        widget.setProperty("_margen", px)


def lado_inicial(disponible: QRect) -> int:
    """Lado de la ventana cuadrada con la que abre el programa: ~90 % del lado menor de la pantalla, entre 640 y 1100 px."""
    lado_menor = min(disponible.width(), disponible.height())
    return max(min(int(lado_menor * 0.9), 1100), min(640, lado_menor))


def aplicar(qapp: QApplication, prefs) -> Tema:
    """Aplica tema, tamaño de letra y márgenes a TODA la aplicación (también a los diálogos)."""
    global _estilo, _filtro
    t = TEMAS[prefs.get("tema")]
    _estado.update(tema=t, sin_control_rojo=bool(prefs.get("sin_control_como_agotado")), margen=int(prefs.get("margen")))
    if _estado.get("estilo_de") != id(qapp):       # se instala una sola vez por aplicación (setStyle repinta todo y es lento)
        _estilo = EstiloTlapOS()                   # se guarda la referencia: Qt no es dueño del estilo
        qapp.setStyle(_estilo)
        _estado["estilo_de"] = id(qapp)
    px = TAM_LETRA[prefs.get("tam_letra")]
    clave = (id(qapp), t.clave, px)
    if _estado.get("aplicado") != clave:           # reaplicar la hoja de estilos a todas las ventanas vivas es caro: solo si cambió algo
        qapp.setPalette(paleta(t))
        qapp.setStyleSheet(hoja_de_estilos(t, px))
        _estado["aplicado"] = clave
    if _filtro is None:
        _filtro = FiltroMargenes(qapp)
        qapp.installEventFilter(_filtro)
    return t
