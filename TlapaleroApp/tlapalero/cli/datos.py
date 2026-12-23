"""Consola: carteras (clientes y proveedores), exportar para facturar e intercambio de paquetes."""
from __future__ import annotations

from datetime import date
from pathlib import Path

from ..core.carteras import ETIQUETAS, ErrorCartera
from ..core.intercambio import SECCIONES, ErrorIntercambio
from ..core.ventas import ErrorVenta

class MenuDatos:
    def __init__(self, menu):
        self.m, self.app, self.io = menu, menu.app, menu.io

    def _seguro(self, fn) -> None:
        try:
            fn()
        except (ErrorCartera, ErrorVenta, ErrorIntercambio, ValueError, OSError) as e:
            self.io.decir(f"\n   ✗ {e}")
            self.io.pausa()

    # ================================================================= carteras
    def menu_cartera(self, cartera) -> None:
        self.io.menu(f"CARTERA DE {cartera.etiqueta.upper()}", [
            ("Ver / buscar", lambda: self.ver(cartera)),
            ("Agregar", lambda: self._seguro(lambda: self.agregar(cartera))),
            ("Editar", lambda: self._seguro(lambda: self.editar(cartera))),
            ("Desactivar o reactivar", lambda: self._seguro(lambda: self.activar(cartera))),
            ("Importar desde archivo (.csv, .xlsx, .json)", lambda: self._seguro(lambda: self.importar(cartera))),
            ("Exportar a archivo (.csv, .xlsx, .json)", lambda: self._seguro(lambda: self.exportar(cartera))),
        ])

    def ver(self, cartera, inactivos: bool = False) -> list[dict]:
        buscar = self.io.preguntar("Buscar (nombre, RFC, teléfono o correo; Enter = todos)")
        filas = cartera.listar(buscar, incluir_inactivos=True)
        self.io.titulo(cartera.etiqueta.upper())
        if not filas:
            self.io.decir("  Sin registros.")
            self.io.pausa()
            return []
        self.m._tabla([[f["id"], f["nombre"][:28], f["rfc"], f["telefono"], f["email"][:24],
                        "" if f["activo"] else "INACTIVO"] for f in filas],
                      ["ID", "Nombre", "RFC", "Teléfono", "Correo", ""])
        self.io.pausa()
        return filas

    def _pedir(self, cartera, actual: dict | None = None) -> dict:
        datos = {}
        for campo in cartera.campos:
            valor = (actual or {}).get(campo, "")
            datos[campo] = self.io.preguntar(ETIQUETAS.get(campo, campo), valor, obligatorio=(campo == "nombre" and not valor))
        return datos

    def agregar(self, cartera) -> None:
        self.io.decir("  Enter deja el dato vacío (solo el nombre es obligatorio).")
        id_ = cartera.crear(**self._pedir(cartera))
        self.io.decir(f"  ✓ Guardado (ID {id_}).")
        self.io.pausa()

    def editar(self, cartera) -> None:
        id_ = int(self.io.numero("ID del registro", minimo=1, entero=True))
        actual = cartera.obtener(id_)
        self.io.decir("  Enter conserva el valor actual.")
        cartera.actualizar(id_, **self._pedir(cartera, actual))
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    def activar(self, cartera) -> None:
        id_ = int(self.io.numero("ID del registro", minimo=1, entero=True))
        r = cartera.obtener(id_)
        nuevo = not r["activo"]
        if self.io.confirmar(f"¿{'Reactivar' if nuevo else 'Desactivar'} a {r['nombre']}?", True):
            cartera.activar(id_, nuevo)
            self.io.decir("  ✓ Listo.")
        self.io.pausa()

    def importar(self, cartera) -> None:
        ruta = self.io.preguntar("Ruta del archivo", obligatorio=True)
        r = cartera.importar(ruta, simular=True)
        self.io.decir(f"  {r.texto}")
        for fila, motivo in r.errores[:15]:
            self.io.decir(f"    fila {fila}: {motivo}")
        if (r.creados or r.actualizados) and self.io.confirmar("¿Aplicar la importación?", True):
            self.io.decir(f"  ✓ {cartera.importar(ruta).texto}")
        self.io.pausa()

    def exportar(self, cartera) -> None:
        ruta = self.io.preguntar("Archivo de salida (.csv, .xlsx o .json)",
                                 str(self.app.rutas.salidas / f"{cartera.tabla}.xlsx"))
        incl = self.io.confirmar("¿Incluir los inactivos?", False)
        self.io.decir(f"  ✓ {cartera.exportar(ruta, incl)} registros en {ruta}")
        self.io.pausa()

    # ========================================================== elegir cliente
    def elegir_cliente(self, exigir_fiscales: bool = False):
        """Devuelve el ID del cliente elegido (o ``None``)."""
        cl = self.app.clientes
        while True:
            t = self.io.preguntar("Buscar cliente (nombre o RFC; N = cliente nuevo; Enter = cancelar)")
            if not t:
                return None
            if t.upper() == "N":
                self.io.decir("  Datos del cliente nuevo:")
                datos = self._pedir(cl)
                id_ = cl.crear(**datos)
                return id_
            filas = cl.listar(t)
            if not filas:
                self.io.decir("  Sin coincidencias.")
                continue
            for i, f in enumerate(filas[:9], start=1):
                falta, _ = cl.faltantes_factura(f)
                marca = f"  (faltan: {', '.join(falta)})" if exigir_fiscales and falta else ""
                self.io.decir(f"   {i}. {f['nombre']}  {f['rfc']}{marca}")
            n = self.io.preguntar("Número (Enter = buscar otra vez)")
            if n.isdigit() and 1 <= int(n) <= min(len(filas), 9):
                return filas[int(n) - 1]["id"]

    # ============================================================ para facturar
    def menu_facturar(self) -> None:
        self.io.menu("EXPORTAR PARA FACTURAR", [
            ("Ver lo que está pendiente", lambda: self._seguro(self.pendiente)),
            ("Exportar FACTURAS (ventas con factura)", lambda: self._seguro(self.exp_facturas)),
            ("Exportar corte de PÚBLICO GENERAL", lambda: self._seguro(self.exp_publico)),
            ("Ver cortes hechos / deshacer uno", lambda: self._seguro(self.cortes)),
        ])

    def pendiente(self) -> None:
        r = self.app.facturacion.resumen_pendiente()
        self.io.titulo("PENDIENTE POR FACTURAR")
        for tipo, nombre in (("factura", "Facturas sin exportar"), ("publico", "Público general sin corte")):
            x = r[tipo]
            self.io.decir(f"  {nombre}: {x['ventas']} venta(s), total ${x['total']:,.2f}"
                          + (f"  (del {x['primera'][:10]} al {x['ultima'][:10]})" if x["ventas"] else ""))
        self.io.decir("\n  La app no emite CFDI: exporta estos datos para timbrarlos en tu app de facturación.")
        self.io.pausa()

    def _formato(self) -> str:
        return self.io.preguntar("Formato (xlsx / csv / json)", "xlsx").lower()

    def _mostrar(self, r) -> None:
        if r.vacio:
            self.io.decir("  No hay nada pendiente por exportar.")
            return
        self.io.decir(f"  ✓ {r.ventas} venta(s), total ${r.total:,.2f}")
        for a in r.archivos:
            self.io.decir(f"    → {a}")
        for adv in r.advertencias[:10]:
            self.io.decir(f"    ⚠ {adv}")

    def exp_facturas(self) -> None:
        base = self.io.preguntar("Nombre base del archivo", str(self.app.rutas.salidas / f"facturas_{date.today():%Y%m%d}"))
        marcar = self.io.confirmar("¿Marcarlas como exportadas (ya no saldrán la próxima vez)?", True)
        self._mostrar(self.app.facturacion.exportar_facturas(base, self._formato(), marcar=marcar))
        self.io.pausa()

    def exp_publico(self) -> None:
        base = self.io.preguntar("Nombre base del archivo", str(self.app.rutas.salidas / f"publico_general_{date.today():%Y%m%d}"))
        marcar = self.io.confirmar("¿Registrar el corte (esas ventas ya no saldrán la próxima vez)?", True)
        r = self.app.facturacion.exportar_publico_general(base, self._formato(), marcar_corte=marcar)
        self._mostrar(r)
        if r.corte_id:
            self.io.decir(f"    Corte número {r.corte_id} registrado.")
        self.io.pausa()

    def cortes(self) -> None:
        filas = self.app.facturacion.cortes()
        if not filas:
            self.io.decir("  Aún no hay cortes.")
            return self.io.pausa()
        self.m._tabla([[c["id"], c["fecha"], f"{c['desde']} a {c['hasta']}", c["ventas"], f"${c['total']:,.2f}"] for c in filas],
                      ["Corte", "Hecho el", "Periodo", "Ventas", "Total"])
        n = self.io.preguntar("Número de corte a deshacer (Enter = salir)")
        if n.isdigit() and self.io.confirmar(f"¿Deshacer el corte {n}? Sus ventas volverán a salir como pendientes", False):
            self.io.decir(f"  ✓ {self.app.facturacion.deshacer_corte(int(n))} ventas liberadas.")
        self.io.pausa()

    # ============================================================== intercambio
    def menu_intercambio(self) -> None:
        self.io.menu("EXPORTAR / IMPORTAR TODO (paquete .zip)", [
            ("Exportar un paquete", lambda: self._seguro(self.exp_paquete)),
            ("Importar un paquete", lambda: self._seguro(self.imp_paquete)),
            ("Ver el contenido de un paquete", lambda: self._seguro(self.ver_paquete)),
        ])

    def _pedir_secciones(self):
        self.io.decir(f"  Secciones: {', '.join(SECCIONES)}")
        t = self.io.preguntar("Cuáles (separadas por coma; Enter = todas)")
        return [s.strip() for s in t.split(",") if s.strip()] or None

    def exp_paquete(self) -> None:
        ruta = self.io.preguntar("Archivo de salida", str(self.app.rutas.salidas / f"paquete_{date.today():%Y%m%d}.zip"))
        m = self.app.intercambio.exportar(ruta, self._pedir_secciones())
        self.io.decir(f"  ✓ Paquete creado: {ruta}")
        self.io.decir("    " + ", ".join(f"{k}: {v}" for k, v in m["secciones"].items()))
        self.io.pausa()

    def ver_paquete(self) -> None:
        m = self.app.intercambio.leer_manifiesto(self.io.preguntar("Ruta del paquete", obligatorio=True))
        self.io.decir(f"  Creado: {m['creado']}")
        self.io.decir("  " + ", ".join(f"{k}: {v}" for k, v in m["secciones"].items()))
        self.io.pausa()

    def imp_paquete(self) -> None:
        ruta = self.io.preguntar("Ruta del paquete", obligatorio=True)
        secciones = self._pedir_secciones()
        for k, v in self.app.intercambio.importar(ruta, secciones, simular=True).items():
            self.io.decir(f"    {k}: {v}")
        if self.io.confirmar("¿Aplicar la importación? (antes se guarda un respaldo automático)", False):
            res = self.app.intercambio.importar(ruta, secciones)
            self.io.decir(f"  ✓ Hecho. Respaldo previo: {res.pop('_respaldo')}")
            for k, v in res.items():
                self.io.decir(f"    {k}: {v}")
        self.io.pausa()
