"""Entrada/salida de la consola. Se separa para poder probar los menús simulando el teclado."""
from __future__ import annotations

from typing import Callable, Optional, Sequence


class Salida(Exception):
    """El usuario pidió volver/salir del menú actual."""


class SalirTodo(Exception):
    """Cierra toda la aplicación de consola (por ejemplo, al cerrar sesión)."""


class Consola:
    def __init__(self, entrada: Callable[[str], str] = input, salida: Callable[[str], None] = print):
        self._in = entrada
        self.decir = salida

    def titulo(self, texto: str) -> None:
        self.decir("\n" + "=" * 60)
        self.decir(f"  {texto}")
        self.decir("=" * 60)

    def preguntar(self, texto: str, defecto: Optional[str] = None, obligatorio: bool = False) -> str:
        sufijo = f" [{defecto}]" if defecto not in (None, "") else ""
        while True:
            try:
                resp = self._in(f"{texto}{sufijo}: ").strip()
            except EOFError:
                raise Salida()
            if not resp and defecto is not None:
                return defecto
            if resp or not obligatorio:
                return resp
            self.decir("   Este dato es obligatorio.")

    def clave(self, texto: str) -> str:
        """Pide una contraseña sin mostrarla (en pruebas, con teclado simulado, se lee como texto normal)."""
        if self._in is input:
            import getpass
            try:
                return getpass.getpass(f"{texto}: ")
            except EOFError:
                raise Salida()
        return self.preguntar(texto)

    def numero(self, texto: str, defecto: Optional[float] = None, minimo: Optional[float] = None,
               entero: bool = False) -> float:
        while True:
            resp = self.preguntar(texto, None if defecto is None else str(defecto), obligatorio=True)
            try:
                v = int(resp) if entero else float(resp.replace("$", "").replace(",", ""))
            except ValueError:
                self.decir("   Escribe un número válido.")
                continue
            if minimo is not None and v < minimo:
                self.decir(f"   Debe ser mayor o igual a {minimo}.")
                continue
            return v

    def confirmar(self, texto: str, defecto: bool = False) -> bool:
        d = "s" if defecto else "n"
        resp = self.preguntar(f"{texto} (s/n)", d).lower()
        return resp in ("s", "si", "sí", "y", "yes")

    def pausa(self) -> None:
        try:
            self._in("\nPresiona Enter para continuar...")
        except EOFError:
            pass

    def menu(self, titulo: str, opciones: Sequence[tuple[str, Optional[Callable[[], None]]]],
             texto_salir: str = "Volver") -> None:
        """Muestra un menú numerado; la opción 0 sale. Ejecuta la función elegida y repite."""
        while True:
            self.titulo(titulo)
            for i, (nombre, _) in enumerate(opciones, start=1):
                self.decir(f"  {i:>2}. {nombre}")
            self.decir(f"   0. {texto_salir}")
            try:
                resp = self.preguntar("\nOpción", obligatorio=True)
            except Salida:
                return
            if resp == "0":
                return
            if resp.isdigit() and 1 <= int(resp) <= len(opciones):
                fn = opciones[int(resp) - 1][1]
                if fn is None:
                    return
                try:
                    fn()
                except Salida:
                    return
                except KeyboardInterrupt:
                    self.decir("\n   (cancelado)")
            else:
                self.decir("   Opción no válida.")
