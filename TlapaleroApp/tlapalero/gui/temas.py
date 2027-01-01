"""Temas de color de la interfaz.

Regla de oro: **un color de fondo nunca viaja sin su color de texto**. Cada rol semántico (agotado, aviso, ok…) define
``(fondo, texto)`` juntos para ese tema, de modo que una celda resaltada se lee igual en claro, oscuro o alto contraste.
Los pares se verifican con pruebas automáticas de contraste (WCAG AA: 4.5:1 como mínimo).
"""
from __future__ import annotations

from dataclasses import dataclass, field

ROLES = ("agotado", "bajo", "aviso", "ok", "info", "error", "sin_precio", "media", "baja")


def _luminancia(hex_: str) -> float:
    h = hex_.lstrip("#")
    canales = [int(h[i:i + 2], 16) / 255 for i in (0, 2, 4)]
    lin = [c / 12.92 if c <= 0.03928 else ((c + 0.055) / 1.055) ** 2.4 for c in canales]
    return 0.2126 * lin[0] + 0.7152 * lin[1] + 0.0722 * lin[2]


def contraste(a: str, b: str) -> float:
    """Relación de contraste WCAG entre dos colores (1 = iguales, 21 = blanco sobre negro)."""
    la, lb = sorted((_luminancia(a), _luminancia(b)), reverse=True)
    return (la + 0.05) / (lb + 0.05)


@dataclass(frozen=True)
class Tema:
    clave: str
    nombre: str
    oscuro: bool
    # superficies y texto
    fondo: str
    superficie: str
    superficie_alt: str
    encabezado: str
    texto: str
    texto_suave: str
    borde: str
    # acento y selección
    acento: str
    acento_texto: str
    seleccion: str
    seleccion_texto: str
    # barra lateral
    barra: str
    barra_texto: str
    barra_activo: str
    barra_activo_texto: str
    barra_resalte: str
    barra_boton: str
    # textos de estado sueltos (mensajes, avisos)
    texto_error: str
    texto_aviso: str
    # «En existencia»: número, ∅ y sin dato
    stock_si: str
    stock_no: str
    stock_nd: str
    # rol -> (fondo, texto)
    roles: dict = field(default_factory=dict)

    def rol(self, nombre: str) -> tuple[str, str]:
        return self.roles[nombre]


_ROLES_CLARO = {
    "agotado": ("#fbd3d6", "#650d17"), "bajo": ("#ffeeb0", "#4f3b00"), "aviso": ("#ffe8a8", "#4f3b00"),
    "ok": ("#cfeed8", "#0d4220"), "info": ("#d3e6fb", "#0b2a52"), "error": ("#f7c6c6", "#600b0b"),
    "sin_precio": ("#ffe2dc", "#6a1b0c"), "media": ("#fff3c4", "#4f3b00"), "baja": ("#fcd5cd", "#651c10"),
}
_ROLES_OSCURO = {
    "agotado": ("#5b1b21", "#ffd4d8"), "bajo": ("#574410", "#ffeaae"), "aviso": ("#574410", "#ffeaae"),
    "ok": ("#1b4a2a", "#d2f4dc"), "info": ("#1c3b5e", "#d4e6ff"), "error": ("#661a1a", "#ffdede"),
    "sin_precio": ("#5b1f1a", "#ffd9d2"), "media": ("#4c4113", "#fff0b5"), "baja": ("#5a271f", "#ffd8cf"),
}
_ROLES_CONTRASTE = {
    "agotado": ("#8a0000", "#ffffff"), "bajo": ("#ffd400", "#000000"), "aviso": ("#ffd400", "#000000"),
    "ok": ("#006b2b", "#ffffff"), "info": ("#0050c8", "#ffffff"), "error": ("#b00000", "#ffffff"),
    "sin_precio": ("#b00000", "#ffffff"), "media": ("#ffd400", "#000000"), "baja": ("#ff8a00", "#000000"),
}

TEMAS: dict[str, Tema] = {t.clave: t for t in (
    Tema("claro", "Claro", False, fondo="#f2f4f7", superficie="#ffffff", superficie_alt="#eef2f7", encabezado="#e3e9f1",
         texto="#1c2733", texto_suave="#4a5866", borde="#c8d0da", acento="#2563b0", acento_texto="#ffffff",
         seleccion="#2f6fba", seleccion_texto="#ffffff", barra="#20324a", barra_texto="#dfe8f3", barra_activo="#2f4d73",
         barra_activo_texto="#ffffff", barra_resalte="#f2b134", barra_boton="#3a5578", texto_error="#b00020", texto_aviso="#8a5300",
         stock_si="#0f6b2f", stock_no="#b3001b", stock_nd="#5b6670", roles=_ROLES_CLARO),
    Tema("oscuro", "Oscuro", True, fondo="#1a1d21", superficie="#22272d", superficie_alt="#292f36", encabezado="#2e353d",
         texto="#e8ebef", texto_suave="#aab4c0", borde="#3a424b", acento="#2b6cd6", acento_texto="#ffffff",
         seleccion="#2f6fba", seleccion_texto="#ffffff", barra="#14171a", barra_texto="#d5dbe3", barra_activo="#2a313a",
         barra_activo_texto="#ffffff", barra_resalte="#f2b134", barra_boton="#2f3640", texto_error="#ff8a95", texto_aviso="#ffc65a",
         stock_si="#5ee08a", stock_no="#ff7b8a", stock_nd="#9aa7b4", roles=_ROLES_OSCURO),
    Tema("medianoche", "Medianoche (azul profundo)", True, fondo="#0a0f1e", superficie="#10172b", superficie_alt="#162038",
         encabezado="#1a2542", texto="#e6ecfa", texto_suave="#9fb0d0", borde="#26335a", acento="#0e7490", acento_texto="#ffffff",
         seleccion="#0e7490", seleccion_texto="#ffffff", barra="#060a14", barra_texto="#cfd9ee", barra_activo="#16223f",
         barra_activo_texto="#ffffff", barra_resalte="#22d3ee", barra_boton="#1b2a4d", texto_error="#ff8a95", texto_aviso="#ffc65a",
         stock_si="#5ee08a", stock_no="#ff7b8a", stock_nd="#93a3c2", roles=_ROLES_OSCURO),
    Tema("ferreteria", "Ferretería (cálido)", False, fondo="#f1ece2", superficie="#fffdf8", superficie_alt="#f6f0e4",
         encabezado="#e7dfce", texto="#2b2118", texto_suave="#5d5043", borde="#d3c8b5", acento="#b9420a", acento_texto="#ffffff",
         seleccion="#b9420a", seleccion_texto="#ffffff", barra="#2f2a25", barra_texto="#eee6da", barra_activo="#4a4037",
         barra_activo_texto="#ffffff", barra_resalte="#f59e0b", barra_boton="#5a4d40", texto_error="#a3001a", texto_aviso="#7a4a00",
         stock_si="#0f6b2f", stock_no="#a3001a", stock_nd="#625547", roles=_ROLES_CLARO),
    Tema("bosque", "Bosque (verde oscuro)", True, fondo="#101a14", superficie="#16241b", superficie_alt="#1c2d22",
         encabezado="#22362a", texto="#e3efe6", texto_suave="#9fb8a8", borde="#2f4a38", acento="#2a7a50", acento_texto="#ffffff",
         seleccion="#2a7a50", seleccion_texto="#ffffff", barra="#0b120e", barra_texto="#cfe3d5", barra_activo="#1d3326",
         barra_activo_texto="#ffffff", barra_resalte="#a3e635", barra_boton="#24402f", texto_error="#ff8a95", texto_aviso="#ffc65a",
         stock_si="#6ee7a0", stock_no="#ff7b8a", stock_nd="#8fa89a", roles=_ROLES_OSCURO),
    Tema("contraste", "Alto contraste", True, fondo="#000000", superficie="#000000", superficie_alt="#141414", encabezado="#202020",
         texto="#ffffff", texto_suave="#e0e0e0", borde="#ffffff", acento="#ffd400", acento_texto="#000000",
         seleccion="#ffd400", seleccion_texto="#000000", barra="#000000", barra_texto="#ffffff", barra_activo="#ffd400",
         barra_activo_texto="#000000", barra_resalte="#ffd400", barra_boton="#303030", texto_error="#ff6b6b", texto_aviso="#ffd400",
         stock_si="#4dff88", stock_no="#ff6b6b", stock_nd="#d0d0d0", roles=_ROLES_CONTRASTE),
    Tema("oceano", "Océano (azul-verde claro)", False, fondo="#e9f3f6", superficie="#fbfeff", superficie_alt="#ddedf2",
         encabezado="#cfe4eb", texto="#10262e", texto_suave="#42606b", borde="#b7d0d9", acento="#0b6b86", acento_texto="#ffffff",
         seleccion="#0b6b86", seleccion_texto="#ffffff", barra="#0d3442", barra_texto="#dcedf2", barra_activo="#17566b",
         barra_activo_texto="#ffffff", barra_resalte="#5eead4", barra_boton="#245e72", texto_error="#a3001a", texto_aviso="#7a4a00",
         stock_si="#0f6b2f", stock_no="#a3001a", stock_nd="#4f6670", roles=_ROLES_CLARO),
    Tema("atardecer", "Atardecer (morado oscuro)", True, fondo="#17121f", superficie="#1f1829", superficie_alt="#281f35",
         encabezado="#30253f", texto="#eee8f7", texto_suave="#b8aacb", borde="#45385b", acento="#7c3aed", acento_texto="#ffffff",
         seleccion="#7c3aed", seleccion_texto="#ffffff", barra="#0f0b15", barra_texto="#dcd2eb", barra_activo="#2b2040",
         barra_activo_texto="#ffffff", barra_resalte="#fb923c", barra_boton="#382b50", texto_error="#ff8a95", texto_aviso="#ffc65a",
         stock_si="#5ee08a", stock_no="#ff7b8a", stock_nd="#a99bbd", roles=_ROLES_OSCURO),
    Tema("arena", "Arena (beige suave)", False, fondo="#f4efe3", superficie="#fffdf6", superficie_alt="#ece5d2",
         encabezado="#e0d7bf", texto="#2a2618", texto_suave="#5c563f", borde="#cfc5a8", acento="#5b6b1f", acento_texto="#ffffff",
         seleccion="#5b6b1f", seleccion_texto="#ffffff", barra="#33301f", barra_texto="#efe9d4", barra_activo="#4c4930",
         barra_activo_texto="#ffffff", barra_resalte="#facc15", barra_boton="#5a5638", texto_error="#a3001a", texto_aviso="#7a4a00",
         stock_si="#0f6b2f", stock_no="#a3001a", stock_nd="#5e5a44", roles=_ROLES_CLARO),
)}


def pares_de_contraste(t: Tema) -> list[tuple[str, str, str, float]]:
    """Todas las combinaciones (texto, fondo) que la interfaz usa, con el mínimo exigido (4.5 = WCAG AA)."""
    p = [("texto/fondo", t.texto, t.fondo, 4.5), ("texto/superficie", t.texto, t.superficie, 4.5),
         ("texto/superficie_alt", t.texto, t.superficie_alt, 4.5), ("texto/encabezado", t.texto, t.encabezado, 4.5),
         ("texto_suave/fondo", t.texto_suave, t.fondo, 4.5), ("texto_suave/superficie", t.texto_suave, t.superficie, 4.5),
         ("texto_suave/superficie_alt", t.texto_suave, t.superficie_alt, 4.5),
         ("seleccion", t.seleccion_texto, t.seleccion, 4.5), ("acento", t.acento_texto, t.acento, 4.5),
         ("barra", t.barra_texto, t.barra, 4.5), ("barra_activo", t.barra_activo_texto, t.barra_activo, 4.5),
         ("barra_resalte/barra", t.barra_resalte, t.barra, 4.5), ("barra_boton", t.barra_texto, t.barra_boton, 4.5),
         ("texto_error/fondo", t.texto_error, t.fondo, 4.5), ("texto_error/superficie", t.texto_error, t.superficie, 4.5),
         ("texto_aviso/fondo", t.texto_aviso, t.fondo, 4.5), ("texto_aviso/superficie", t.texto_aviso, t.superficie, 4.5)]
    for nombre in ("stock_si", "stock_no", "stock_nd"):
        for sup in ("superficie", "superficie_alt"):
            p.append((f"{nombre}/{sup}", getattr(t, nombre), getattr(t, sup), 4.5))
    for rol, (fondo, texto) in t.roles.items():
        p.append((f"rol {rol}", texto, fondo, 4.5))
    return p
