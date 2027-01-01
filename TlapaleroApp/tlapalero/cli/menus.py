"""Versión de consola. Mismas funciones que el prototipo (catfast.py) sobre la capa común.

Todo cambio se guarda al instante (ver ``Aplicacion.modificar``): no hace falta "guardar y salir".
"""
from __future__ import annotations

import functools
import os
from pathlib import Path
from typing import Callable

from ..app import Aplicacion, Cancelado
from ..core.gestion import ErrorGestion
from ..core.precios import ErrorPrecios
from ..storage.migrar import exportar_formato_prototipo
from .io import Consola, Salida, SalirTodo
from .datos import MenuDatos
from .usuarios import MenuUsuarios
from .negocio import MenuNegocio

ERRORES = (ErrorGestion, ErrorPrecios, ValueError)

# Desde una terminal que entra por la VPN (TLAPALERO_ORIGEN=remoto) solo se ofrece esto: consultar, cotizar e inventario.
# Es el mismo límite que el servidor aplica a la app del celular: nada de ventas, precios, facturas, usuarios ni respaldos.
PERMITIDAS_REMOTO = ("Generar catálogo de códigos de barras", "Generar cotización", "Generar lista de precios",
                     "Ver resumen de configuración", "Inventario y pedidos", "Códigos de barras de fabricantes")


def seguro(fn: Callable) -> Callable:
    """Muestra el error al usuario en lugar de cerrar el programa."""
    @functools.wraps(fn)
    def envuelto(self, *a, **k):
        try:
            return fn(self, *a, **k)
        except Salida:
            raise
        except ERRORES as e:
            self.io.decir(f"\n   ✗ {e}")
            self.io.pausa()
    return envuelto


class MenuPrincipal:
    def __init__(self, app: Aplicacion, io: Consola | None = None):
        self.app = app
        self.io = io or Consola()
        self.g = app.gestion
        self.p = app.servicio_precios
        self.cat = app.catalogo
        self.negocio = MenuNegocio(self)
        self.datos = MenuDatos(self)
        self.seguridad = MenuUsuarios(self)
        self.remoto = os.environ.get("TLAPALERO_ORIGEN", "local") == "remoto"

    # ------------------------------------------------------------------ raíz
    def ejecutar(self) -> None:
        try:
            if self.seguridad.autenticar():
                self._menu_principal()
        except SalirTodo:
            pass

    def _menu_principal(self) -> None:
        r = self.app.resumen_inicio
        if r:
            self.io.decir(f"\nPrimer arranque: datos importados del prototipo {r}")
        self.negocio.aviso_inicio()
        opciones = [
            ("Generar catálogo de códigos de barras", self.generar_catalogo),
            ("Generar cotización", self.cotizacion),
            ("Generar lista de precios", self.generar_lista),
            ("Gestionar materiales", self.menu_materiales),
            ("Gestionar subtipos", self.menu_subtipos),
            ("Gestionar medidas", self.menu_medidas),
            ("Gestionar restricciones", self.menu_restricciones),
            ("Gestionar precios", self.menu_precios),
            ("Gestionar colores", self.menu_colores),
            ("Gestionar configuración especial", self.menu_config_especial),
            ("Gestionar códigos agregados", self.menu_agregados),
            ("Gestionar códigos a evitar", self.menu_evitar),
            ("Configuración general", self.menu_general),
            ("Ver resumen de configuración", self.resumen),
            ("Deshacer último cambio al catálogo", self.deshacer),
            ("Respaldos y exportación", self.menu_respaldos),
            ("Inventario y pedidos", self.negocio.menu_inventario),
            ("Ventas y facturas", self.negocio.menu_ventas),
            ("Clientes", lambda: self.datos.menu_cartera(self.app.clientes)),
            ("Proveedores", lambda: self.datos.menu_cartera(self.app.proveedores)),
            ("Exportar / importar todo (paquete)", self.datos.menu_intercambio),
            ("Usuarios y seguridad", self.seguridad.menu),
            ("Claves SAT (para facturar)", self.datos.menu_sat),
            ("Códigos de barras de fabricantes", self.datos.menu_codigos),
        ]
        titulo = f"{self.app.nombre_programa} - SISTEMA DE CATÁLOGO (consola)"
        if self.remoto:
            opciones = [o for o in opciones if o[0] in PERMITIDAS_REMOTO]
            titulo += " · TERMINAL POR VPN (solo consultar, cotizar e inventario)"
        self.io.menu(titulo, opciones, texto_salir="Salir (todo ya está guardado)")

    # ------------------------------------------------------------- utilidades
    def _tabla(self, filas: list[list], encabezados: list[str]) -> None:
        anchos = [max(len(str(x)) for x in [h] + [f[i] for f in filas]) for i, h in enumerate(encabezados)]
        linea = "  ".join(h.ljust(a) for h, a in zip(encabezados, anchos))
        self.io.decir("  " + linea)
        self.io.decir("  " + "-" * len(linea))
        for f in filas:
            self.io.decir("  " + "  ".join(str(x).ljust(a) for x, a in zip(f, anchos)))

    def _lista(self, texto: str) -> list[str]:
        return [x.strip().upper() for x in texto.replace(";", ",").split(",") if x.strip()]

    def _pedir_materiales(self) -> tuple[list[str] | None, str]:
        self.io.decir("\n  Materiales: Enter = todos | rango '7-C' | lista '0,7,A'")
        for fila in self.g.listar_materiales():
            self.io.decir(f"    {fila['clave']} = {fila['nombre']}")
        texto = self.io.preguntar("Selección")
        lista, etiqueta = self.cat.parsear_materiales(texto)
        return (lista or None), etiqueta

    def _pedir_material(self, texto="Material (clave)") -> str:
        return self.io.preguntar(texto, obligatorio=True).upper()

    # ------------------------------------------------------------------- PDFs
    @seguro
    def _generar(self, formato: str, titulo: str, pregunta_precios: bool) -> None:
        self.io.titulo(titulo)
        materiales, etiqueta = self._pedir_materiales()
        mostrar = True
        if pregunta_precios:
            mostrar = self.io.confirmar("¿Mostrar precios? (no = solo el símbolo $)", True)
        salida = self.app.nombre_salida(formato, etiqueta, mostrar)
        salida = Path(self.io.preguntar("Archivo de salida", str(salida)))
        n = len(self.app.codigos_para(materiales))
        self.io.decir(f"\n  Generando {n} códigos...")
        ultimo = [-1]

        def progreso(h, t):
            pct = int(h * 100 / max(t, 1))
            if pct // 10 != ultimo[0] // 10:
                ultimo[0] = pct
                self.io.decir(f"    {pct}%")
        try:
            ruta = self.app.generar_pdf(formato, materiales=materiales, etiqueta=etiqueta, mostrar_precios=mostrar,
                                        salida=salida, al_progreso=progreso)
            self.io.decir(f"\n  ✓ PDF generado: {Path(ruta).resolve()}")
        except Cancelado:
            self.io.decir("\n  Generación cancelada.")
        self.io.pausa()

    def generar_catalogo(self) -> None:
        self.io.titulo("GENERAR CATÁLOGO")
        self.io.decir("  1. Normal (3 x 6 por página, con fotos)\n  2. Simplificado (6 x 12, código grande)")
        op = self.io.preguntar("Selecciona (1 o 2)", "1")
        if op == "2":
            self._generar("simplificado", "CATÁLOGO SIMPLIFICADO", False)
        else:
            self._generar("normal", "CATÁLOGO NORMAL", True)

    def generar_lista(self) -> None:
        self._generar("lista", "LISTA DE PRECIOS", True)

    # ------------------------------------------------------------ cotización
    @seguro
    def cotizacion(self) -> None:
        self.io.titulo("COTIZACIÓN")
        self.io.decir("  1. Individual (código por código)\n  2. Masiva (por material y medidas)")
        op = self.io.preguntar("Selecciona", "1")
        if op == "2":
            return self._cotizacion_masiva()
        cot = self.app.nueva_cotizacion()
        self.io.decir("\n  Escribe códigos de 4 caracteres. Enter vacío para terminar.")
        while True:
            codigo = self.io.preguntar("Código").upper()
            if not codigo:
                break
            try:
                cant = int(self.io.numero("Cantidad", 1, 1, entero=True))
                it = cot.agregar(codigo, cant)
                self.io.decir(f"   + {it['clave_mostrar']}  x{it['cantidad']}  ${it['precio_unitario']:.2f}  = ${it['subtotal']:.2f}")
            except ValueError as e:
                self.io.decir(f"   ✗ {e}")
        self._cerrar_cotizacion(cot, "cotizacion")

    def _cotizacion_masiva(self) -> None:
        material = self._pedir_material()
        sistema = self.cat.obtener_sistema_medidas(material)
        cot = self.app.nueva_cotizacion(material)
        disp = sorted(self.cat.RESTRICCIONES_MATERIAL.get(material, []))
        self.io.decir(f"\n  Medidas disponibles ({sistema}):")
        for m in disp:
            self.io.decir(f"    {m} = {self.cat.obtener_medida_legible(material, m)}")
        medidas = cot.parsear_medidas(material, self.io.preguntar("Medidas ('0', '0-5' o '0,2,5')", obligatorio=True))
        cant = int(self.io.numero("Cantidad para cada código", 1, 1, entero=True))
        n = cot.agregar_masivo(material, medidas, cant)
        self.io.decir(f"\n  {n} códigos agregados (se omiten los que no tienen precio).")
        self._cerrar_cotizacion(cot, f"cotizacion_masiva_{material}")

    def _cerrar_cotizacion(self, cot, base: str) -> None:
        if not cot.items:
            self.io.decir("  No hay ítems.")
            return self.io.pausa()
        self.io.decir(f"\n  Ítems: {len(cot.items)}   TOTAL: ${cot.total:,.2f}")
        carpeta = self.app.rutas.salidas
        pdf = cot.a_pdf(carpeta / f"{base}.pdf", logo=self.app.logo())
        self.io.decir(f"  ✓ PDF: {pdf}")
        if self.io.confirmar("¿Guardar también JSON?", False):
            self.io.decir(f"  ✓ JSON: {cot.a_json(carpeta / (base + '.json'))}")
        self.io.pausa()

    # ------------------------------------------------------------- materiales
    def menu_materiales(self) -> None:
        self.io.menu("MATERIALES", [
            ("Ver materiales", self.ver_materiales),
            ("Crear material (usa una casilla libre)", self.crear_material),
            ("Editar material", self.editar_material),
            ("Eliminar material", self.eliminar_material),
        ])

    @seguro
    def ver_materiales(self) -> None:
        filas = [[m["clave"], m["abreviatura"], m["nombre"], m["sistema_medidas"], m["n_subtipos"], m["n_medidas"],
                  m["n_codigos"], "libre" if self.g.es_material_libre(m["clave"]) else ""]
                 for m in self.g.listar_materiales()]
        self._tabla(filas, ["Clave", "Abrev.", "Nombre", "Medidas", "Subtipos", "N.med", "Códigos", "Estado"])
        self.io.pausa()

    @seguro
    def crear_material(self) -> None:
        libre = self.g.siguiente_material_libre()
        self.io.decir(f"\n  Casillas libres: {', '.join(self.g.materiales_libres()) or 'ninguna'}")
        clave = self.io.preguntar("Clave (1 carácter)", libre or "") or None
        abrev = self.io.preguntar("Abreviatura (para carpetas de imágenes)", obligatorio=True)
        nombre = self.io.preguntar("Nombre a mostrar", obligatorio=True)
        titulo = self.io.preguntar("Título de página", nombre)
        sistemas = list(self.c_medidas())
        sistema = self.io.preguntar(f"Sistema de medidas {sistemas}", "normal")
        k = self.g.crear_material(abrev, nombre, titulo, clave=clave, sistema_medidas=sistema)
        self.io.decir(f"\n  ✓ Material '{k}' creado con todas las medidas del sistema '{sistema}'.")
        self.io.decir("    Ahora asígnale subtipos en: Gestionar restricciones.")
        self.io.pausa()

    def c_medidas(self) -> dict:
        return self.app.config.get("medidas", {})

    @seguro
    def editar_material(self) -> None:
        k = self._pedir_material()
        a = self.io.preguntar("Nueva abreviatura (Enter = igual)")
        n = self.io.preguntar("Nuevo nombre (Enter = igual)")
        t = self.io.preguntar("Nuevo título (Enter = igual)")
        self.g.editar_material(k, a or None, n or None, t or None)
        self.io.decir("  ✓ Material actualizado.")
        self.io.pausa()

    @seguro
    def eliminar_material(self) -> None:
        k = self._pedir_material()
        if self.io.confirmar(f"¿Eliminar el material {k} y todas sus configuraciones?", False):
            self.io.decir(f"  ✓ Eliminado. Se quitaron además: {self.g.eliminar_material(k)}")
            self.io.pausa()

    # --------------------------------------------------------------- subtipos
    def menu_subtipos(self) -> None:
        self.io.menu("SUBTIPOS", [
            ("Ver subtipos en uso", self.ver_subtipos),
            ("Crear subtipo (usa una casilla en blanco)", self.crear_subtipo),
            ("Editar subtipo", self.editar_subtipo),
            ("Eliminar subtipo", self.eliminar_subtipo),
            ("Orden personalizado de subtipos", self.orden_subtipos),
            ("Subtipos que muestran número", self.subtipos_numero),
        ])

    @seguro
    def ver_subtipos(self) -> None:
        filas = [[s["clave"], s["abreviatura"], s["nombre"], ",".join(s["materiales"]) or "-", len(s["medidas"])]
                 for s in self.g.listar_subtipos() if s["materiales"] or s["medidas"]]
        self._tabla(filas, ["Clave", "Abrev.", "Nombre", "Materiales", "N.med"])
        self.io.decir(f"\n  Casillas en blanco disponibles: {len(self.g.subtipos_libres())}")
        self.io.pausa()

    @seguro
    def crear_subtipo(self) -> None:
        libre = self.g.siguiente_subtipo_libre()
        clave = self.io.preguntar("Clave (2 caracteres)", libre or "") or None
        abrev = self.io.preguntar("Abreviatura", obligatorio=True)
        nombre = self.io.preguntar("Nombre a mostrar", obligatorio=True)
        medidas = self._lista(self.io.preguntar("Medidas permitidas (ej. 0,1,2)"))
        mats = self._lista(self.io.preguntar("Materiales donde se usa (ej. 3,4)"))
        sobre = False
        try:
            k = self.g.crear_subtipo(abrev, nombre, clave, medidas, mats)
        except ErrorGestion as e:
            if "Confirma" in str(e) and self.io.confirmar(f"{e}  ¿Reemplazar?", False):
                k = self.g.crear_subtipo(abrev, nombre, clave, medidas, mats, sobrescribir=True)
                sobre = True
            else:
                raise
        self.io.decir(f"\n  ✓ Subtipo '{k}' creado." + (" (reemplazó la casilla)" if sobre else ""))
        self.io.pausa()

    @seguro
    def editar_subtipo(self) -> None:
        k = self.io.preguntar("Subtipo (2 caracteres)", obligatorio=True).upper()
        a = self.io.preguntar("Nueva abreviatura (Enter = igual)")
        n = self.io.preguntar("Nuevo nombre (Enter = igual)")
        self.g.editar_subtipo(k, a or None, n or None)
        self.io.decir("  ✓ Subtipo actualizado.")
        self.io.pausa()

    @seguro
    def eliminar_subtipo(self) -> None:
        k = self.io.preguntar("Subtipo (2 caracteres)", obligatorio=True).upper()
        if self.io.confirmar(f"¿Eliminar el subtipo {k}?", False):
            self.io.decir(f"  ✓ Eliminado: {self.g.eliminar_subtipo(k)}")
            self.io.pausa()

    @seguro
    def orden_subtipos(self) -> None:
        self.io.decir(f"  Orden actual: {self.app.config.get('orden_subtipos_personalizado', [])}")
        self.g.set_orden_subtipos(self._lista(self.io.preguntar("Nuevo orden (ej. 00,02,03)", obligatorio=True)))
        self.io.decir("  ✓ Orden guardado.")
        self.io.pausa()

    @seguro
    def subtipos_numero(self) -> None:
        self.io.decir(f"  Actual: {self.app.config.get('subtipos_con_numero', [])}")
        self.g.set_subtipos_con_numero(self._lista(self.io.preguntar("Nueva lista (ej. 02,03)")))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    # --------------------------------------------------------------- medidas
    def menu_medidas(self) -> None:
        self.io.menu("MEDIDAS", [
            ("Ver sistemas de medidas", self.ver_medidas),
            ("Crear sistema de medidas", self.crear_sistema),
            ("Agregar o editar una medida", self.set_medida),
            ("Eliminar una medida", self.eliminar_medida),
            ("Eliminar un sistema", self.eliminar_sistema),
            ("Asignar sistema a un material", self.asignar_sistema),
        ])

    @seguro
    def ver_medidas(self) -> None:
        for nombre, info in self.g.listar_sistemas_medidas().items():
            self.io.decir(f"\n  Sistema '{nombre}'  (materiales: {', '.join(info['materiales']) or 'predeterminado'})")
            for k, (num, mostrar) in info["medidas"].items():
                self.io.decir(f"     {k}  {num:<10} {mostrar}")
        self.io.pausa()

    @seguro
    def crear_sistema(self) -> None:
        self.g.crear_sistema_medidas(self.io.preguntar("Nombre del sistema", obligatorio=True))
        self.io.decir("  ✓ Sistema creado. Agrega medidas con 'Agregar o editar una medida'.")
        self.io.pausa()

    @seguro
    def set_medida(self) -> None:
        s = self.io.preguntar("Sistema", "normal")
        k = self.io.preguntar("Clave de medida (1 carácter)", obligatorio=True)
        n = self.io.preguntar("Valor numérico (para ordenar/códigos)", obligatorio=True)
        m = self.io.preguntar("Texto a mostrar", n)
        self.g.set_medida(s, k, n, m)
        self.io.decir("  ✓ Medida guardada.")
        self.io.pausa()

    @seguro
    def eliminar_medida(self) -> None:
        s = self.io.preguntar("Sistema", "normal")
        k = self.io.preguntar("Clave de medida", obligatorio=True)
        if self.io.confirmar("¿Eliminar la medida?", False):
            self.g.eliminar_medida(s, k)
            self.io.decir("  ✓ Eliminada.")
            self.io.pausa()

    @seguro
    def eliminar_sistema(self) -> None:
        n = self.io.preguntar("Sistema a eliminar", obligatorio=True)
        if self.io.confirmar(f"¿Eliminar el sistema '{n}'?", False):
            self.g.eliminar_sistema_medidas(n)
            self.io.decir("  ✓ Eliminado.")
            self.io.pausa()

    @seguro
    def asignar_sistema(self) -> None:
        m = self._pedir_material()
        s = self.io.preguntar("Sistema (Enter = predeterminado)")
        self.g.asignar_sistema_a_material(m, s or None)
        self.io.decir("  ✓ Asignado.")
        self.io.pausa()

    # ----------------------------------------------------------- restricciones
    def menu_restricciones(self) -> None:
        self.io.menu("RESTRICCIONES", [
            ("Ver restricciones de un material", self.ver_restricciones),
            ("Medidas permitidas de un material", self.res_medidas_material),
            ("Subtipos de un material", self.res_subtipos_material),
            ("Medidas permitidas de un subtipo", self.res_medidas_subtipo),
        ])

    @seguro
    def ver_restricciones(self) -> None:
        m = self._pedir_material()
        c = self.app.config
        self.io.decir(f"\n  Medidas permitidas: {c.get('restricciones_material', {}).get(m, [])}")
        for s in self.cat.subtipos_de_material(m):
            self.io.decir(f"   {s} {c['dic_subcategoria_mostrar'].get(s, ''):<22} medidas: {c.get('restricciones_subtipo', {}).get(s, [])}")
        self.io.pausa()

    @seguro
    def res_medidas_material(self) -> None:
        m = self._pedir_material()
        self.g.set_medidas_material(m, self._lista(self.io.preguntar("Medidas permitidas (ej. 0,1,2)")))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    @seguro
    def res_subtipos_material(self) -> None:
        m = self._pedir_material()
        self.g.set_subtipos_material(m, self._lista(self.io.preguntar("Subtipos del material (ej. 00,02,03)")))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    @seguro
    def res_medidas_subtipo(self) -> None:
        s = self.io.preguntar("Subtipo", obligatorio=True).upper()
        self.g.set_medidas_subtipo(s, self._lista(self.io.preguntar("Medidas permitidas (ej. 0,1,2)")))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    # ----------------------------------------------------------------- precios
    def menu_precios(self) -> None:
        self.io.menu("PRECIOS", [
            ("Ver precios de un material", self.ver_precios),
            ("Editar el precio de un código", self.editar_precio),
            ("Subir/bajar por porcentaje", self.precio_porcentaje),
            ("Poner un mismo precio a un grupo", self.precio_fijo),
            ("Ver códigos sin precio", self.sin_precio),
            ("Resumen por material", self.resumen_precios),
            ("Importar precios desde CSV", self.importar_csv),
            ("Exportar precios a CSV", self.exportar_csv),
            ("Deshacer último cambio de precios", self.deshacer_precios),
        ])

    @seguro
    def ver_precios(self) -> None:
        m = self._pedir_material()
        filas = self.p.filas(material=m)
        self._tabla([[f["codigo"], f["nombre"], f["medida"], f"${f['precio']:,.2f}" if f["precio"] else "—"]
                     for f in filas], ["Código", "Producto", "Medida", "Precio"])
        self.io.pausa()

    @seguro
    def editar_precio(self) -> None:
        c = self.io.preguntar("Código (4 caracteres)", obligatorio=True).upper()
        self.io.decir(f"  {self.cat.generar_clave_mostrar(c)}  precio actual: ${self.app.precios.get(c):,.2f}")
        self.p.establecer(c, self.io.numero("Nuevo precio", minimo=0))
        self.io.decir("  ✓ Precio guardado.")
        self.io.pausa()

    def _alcance(self) -> list[str]:
        m = self._pedir_material()
        sub = self.io.preguntar("Subtipo (Enter = todos)").upper() or None
        med = self.io.preguntar("Medida (Enter = todas)").upper() or None
        return self.p.codigos_alcance(m, sub, med)

    def _confirmar_propuesta(self, propuesta: list[dict], origen: str) -> None:
        cambios = [f for f in propuesta if f["cambia"]]
        if not cambios:
            return self.io.decir("  No hay cambios que aplicar.")
        self.io.decir(f"\n  {len(cambios)} cambios. Vista previa (hasta 15):")
        self._tabla([[f["codigo"], f["nombre"][:28], f"${f['actual']:,.2f}", f"${f['nuevo']:,.2f}"] for f in cambios[:15]],
                    ["Código", "Producto", "Actual", "Nuevo"])
        if self.io.confirmar("¿Aplicar estos cambios?", False):
            self.p.aplicar(cambios, origen)
            self.io.decir("  ✓ Aplicado (se puede deshacer).")

    @seguro
    def precio_porcentaje(self) -> None:
        codigos = self._alcance()
        pct = self.io.numero("Porcentaje (ej. 10 sube 10%, -5 baja 5%)")
        self._confirmar_propuesta(self.p.proponer_porcentaje(codigos, pct), f"porcentaje {pct}%")
        self.io.pausa()

    @seguro
    def precio_fijo(self) -> None:
        codigos = self._alcance()
        precio = self.io.numero("Precio para todos", minimo=0)
        self._confirmar_propuesta(self.p.proponer_precio_fijo(codigos, precio), "precio fijo")
        self.io.pausa()

    @seguro
    def sin_precio(self) -> None:
        mats, _ = self._pedir_materiales()
        codigos = self.p.sin_precio(mats)
        self.io.decir(f"\n  {len(codigos)} códigos sin precio")
        for c in codigos[:60]:
            self.io.decir(f"    {c}  {self.cat.generar_clave_mostrar(c)}")
        if len(codigos) > 60:
            self.io.decir(f"    ... y {len(codigos) - 60} más")
        self.io.pausa()

    @seguro
    def resumen_precios(self) -> None:
        self._tabla([[r["material"], r["nombre"], r["codigos"], r["con_precio"], r["sin_precio"]]
                     for r in self.p.resumen_por_material()], ["Mat.", "Nombre", "Códigos", "Con precio", "Sin precio"])
        self.io.pausa()

    @seguro
    def importar_csv(self) -> None:
        ruta = self.io.preguntar("Archivo CSV (codigo,precio)", obligatorio=True)
        n, errores = self.p.importar_csv(ruta)
        self.io.decir(f"  ✓ {n} precios importados. Errores: {len(errores)}")
        for e in errores[:10]:
            self.io.decir(f"    {e}")
        self.io.pausa()

    @seguro
    def exportar_csv(self) -> None:
        ruta = self.io.preguntar("Archivo de salida", str(self.app.rutas.salidas / "precios.csv"))
        self.io.decir(f"  ✓ {self.p.exportar_csv(ruta)} precios exportados a {ruta}")
        self.io.pausa()

    @seguro
    def deshacer_precios(self) -> None:
        n = self.p.deshacer()
        self.io.decir(f"  ✓ Se revirtieron {n} precios." if n else "  No hay cambios de precios por deshacer.")
        self.io.pausa()

    # ------------------------------------------------------------------ colores
    def menu_colores(self) -> None:
        self.io.menu("COLORES", [
            ("Ver colores de un material", self.ver_colores),
            ("Cambiar un color", self.cambiar_color),
            ("Copiar colores de otro material", self.copiar_colores),
            ("Restablecer colores de un material", self.restablecer_colores),
        ])

    @seguro
    def ver_colores(self) -> None:
        for k, v in self.g.get_colores(self._pedir_material()).items():
            self.io.decir(f"   {k:<18} {v}")
        self.io.pausa()

    @seguro
    def cambiar_color(self) -> None:
        m = self._pedir_material()
        self.io.decir("  Elementos: fondo, texto, texto_claro, encabezado, barra, borde, pie, titulo, subtitulo, "
                      "linea_separadora, numero_pagina, pie_pagina, fondo_pagina")
        elem = self.io.preguntar("Elemento", obligatorio=True)
        rgb = [float(x) for x in self.io.preguntar("Color R,G,B (cada uno entre 0 y 1)", obligatorio=True).split(",")]
        self.g.set_color(m, elem, rgb)
        self.io.decir("  ✓ Color guardado.")
        self.io.pausa()

    @seguro
    def copiar_colores(self) -> None:
        self.g.copiar_colores(self._pedir_material("Material origen"), self._pedir_material("Material destino"))
        self.io.decir("  ✓ Copiado.")
        self.io.pausa()

    @seguro
    def restablecer_colores(self) -> None:
        self.g.restablecer_colores(self._pedir_material())
        self.io.decir("  ✓ Restablecido.")
        self.io.pausa()

    # ------------------------------------------------------- config especial
    def menu_config_especial(self) -> None:
        self.io.menu("CONFIGURACIÓN ESPECIAL POR SUBTIPO", [
            ("Ver configuraciones", self.ver_especial),
            ("Agregar o editar", self.set_especial),
            ("Eliminar", self.del_especial),
        ])

    @seguro
    def ver_especial(self) -> None:
        for k, v in self.app.config.get("config_especial_por_subtipo", {}).items():
            self.io.decir(f"   {k}: {v}")
        self.io.pausa()

    @seguro
    def set_especial(self) -> None:
        s = self.io.preguntar("Subtipo", obligatorio=True)
        mn = self.io.preguntar("Nombre de material", obligatorio=True)
        pk = self.io.preguntar("Prefijo de clave", obligatorio=True)
        ns = self.io.preguntar("Nombre de subcategoría", "")
        self.g.set_config_especial(s, mn, pk, ns)
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    @seguro
    def del_especial(self) -> None:
        self.g.eliminar_config_especial(self.io.preguntar("Subtipo", obligatorio=True))
        self.io.decir("  ✓ Eliminado.")
        self.io.pausa()

    # --------------------------------------------------------------- agregados
    def menu_agregados(self) -> None:
        self.io.menu("CÓDIGOS AGREGADOS (especiales)", [
            ("Ver", self.ver_agregados), ("Agregar", self.add_agregado),
            ("Editar", self.edit_agregado), ("Eliminar", self.del_agregado),
        ])

    @seguro
    def ver_agregados(self) -> None:
        for i, a in enumerate(self.app.config.get("codigos_agregados", [])):
            self.io.decir(f"  [{i}] {a}")
        self.io.pausa()

    def _datos_agregado(self, base: dict | None = None) -> dict:
        b = base or {}
        return dict(
            material=self.io.preguntar("Material", b.get("material", ""), obligatorio=True),
            subtipo_despues=self.io.preguntar("Aparece después del subtipo", b.get("subtipo_despues", "")),
            codigo_barras_venta=self.io.preguntar("Código de barras de venta", b.get("codigo_barras_venta", ""), obligatorio=True),
            descripcion=self.io.preguntar("Descripción", b.get("descripcion", "")),
            nombre_imagen=self.io.preguntar("Nombre de imagen (sin extensión)", b.get("nombre_imagen", "")))

    @seguro
    def add_agregado(self) -> None:
        self.io.decir(f"  ✓ Agregado en la posición {self.g.agregar_codigo_agregado(**self._datos_agregado())}")
        self.io.pausa()

    @seguro
    def edit_agregado(self) -> None:
        i = int(self.io.numero("Posición", minimo=0, entero=True))
        lista = self.app.config.get("codigos_agregados", [])
        if i >= len(lista):
            raise ErrorGestion("Posición fuera de rango")
        self.g.editar_codigo_agregado(i, **self._datos_agregado(lista[i]))
        self.io.decir("  ✓ Actualizado.")
        self.io.pausa()

    @seguro
    def del_agregado(self) -> None:
        self.g.eliminar_codigo_agregado(int(self.io.numero("Posición", minimo=0, entero=True)))
        self.io.decir("  ✓ Eliminado.")
        self.io.pausa()

    # ------------------------------------------------------------------ evitar
    def menu_evitar(self) -> None:
        self.io.menu("CÓDIGOS A EVITAR", [("Ver", self.ver_evitar), ("Agregar", self.add_evitar), ("Quitar", self.del_evitar)])

    @seguro
    def ver_evitar(self) -> None:
        self.io.decir(f"  {self.app.config.get('codigos_a_evitar', [])}")
        self.io.pausa()

    @seguro
    def add_evitar(self) -> None:
        for c in self._lista(self.io.preguntar("Códigos a evitar (separados por coma)", obligatorio=True)):
            self.g.evitar_codigo(c)
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    @seguro
    def del_evitar(self) -> None:
        for c in self._lista(self.io.preguntar("Códigos a quitar de la lista", obligatorio=True)):
            self.g.permitir_codigo(c)
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    # ------------------------------------------------------------------ general
    def menu_general(self) -> None:
        self.io.menu("CONFIGURACIÓN GENERAL", [
            ("Prefijo del código numérico", self.set_prefijo),
            ("Códigos por página (columnas x filas)", self.set_dim),
            ("Márgenes", self.set_margenes),
        ])

    @seguro
    def set_prefijo(self) -> None:
        self.g.set_prefijo(self.io.preguntar("Prefijo", self.cat.PREFIJO_CODIGO_NUMERICO))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    @seguro
    def set_dim(self) -> None:
        self.g.set_dimensiones(int(self.io.numero("Columnas", self.cat.CODIGOS_POR_FILA, 1, True)),
                               int(self.io.numero("Filas", self.cat.CODIGOS_POR_COLUMNA, 1, True)))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    @seguro
    def set_margenes(self) -> None:
        c = self.cat
        self.g.set_margenes(self.io.numero("Izquierdo", c.MARGEN_IZQUIERDO), self.io.numero("Superior", c.MARGEN_SUPERIOR),
                            self.io.numero("Derecho", c.MARGEN_DERECHO), self.io.numero("Inferior", c.MARGEN_INFERIOR))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    @seguro
    def resumen(self) -> None:
        self.io.titulo("RESUMEN")
        for k, v in self.g.resumen().items():
            self.io.decir(f"   {k:<22} {v}")
        self.io.decir(f"\n   Carpeta de datos: {self.app.rutas.datos}")
        self.io.pausa()

    @seguro
    def deshacer(self) -> None:
        d = self.app.deshacer()
        self.io.decir(f"  ✓ Revertido: {d}" if d else "  No hay cambios por deshacer en esta sesión.")
        self.io.pausa()

    # ---------------------------------------------------------------- respaldos
    def menu_respaldos(self) -> None:
        self.io.menu("RESPALDOS Y EXPORTACIÓN", [
            ("Ver respaldos de la configuración", self.ver_respaldos),
            ("Restaurar un respaldo", self.restaurar_respaldo),
            ("Exportar al formato del prototipo (config_data.json + precios.json)", self.exportar_proto),
        ])

    @seguro
    def ver_respaldos(self) -> None:
        for i, r in enumerate(self.app.config_store.listar_respaldos()[:20], start=1):
            self.io.decir(f"  {i:>2}. {r.name}")
        self.io.pausa()

    @seguro
    def restaurar_respaldo(self) -> None:
        lista = self.app.config_store.listar_respaldos()
        n = int(self.io.numero("Número de respaldo (ver lista)", minimo=1, entero=True))
        if n > len(lista):
            raise ErrorGestion("Número fuera de rango")
        if self.io.confirmar(f"¿Restaurar {lista[n-1].name}? (el estado actual también se respalda)", False):
            self.app.restaurar_respaldo(lista[n - 1])
            self.io.decir("  ✓ Restaurado.")
            self.io.pausa()

    @seguro
    def exportar_proto(self) -> None:
        destino = Path(self.io.preguntar("Carpeta de destino", str(self.app.rutas.salidas / "formato_prototipo")))
        r = exportar_formato_prototipo(self.app.config, self.app.precios, destino)
        self.io.decir(f"  ✓ Exportado a {r['carpeta']} ({r['codigos']} códigos)")
        self.io.pausa()
