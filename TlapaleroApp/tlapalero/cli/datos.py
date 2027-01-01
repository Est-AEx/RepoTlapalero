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

    # ================================================================= claves SAT
    def menu_sat(self) -> None:
        self.io.menu("CLAVES SAT (para facturar)", [
            ("Ver las claves sugeridas por material", lambda: self._seguro(self.sat_resumen)),
            ("Ver la clave de un producto", lambda: self._seguro(self.sat_producto)),
            ("Ajustar la clave de un material", lambda: self._seguro(lambda: self._sat_fijar("material"))),
            ("Ajustar la clave de un producto", lambda: self._seguro(lambda: self._sat_fijar("producto"))),
            ("Quitar un ajuste", lambda: self._seguro(self.sat_quitar)),
            ("Cobertura y catálogos de consulta", lambda: self._seguro(self.sat_cobertura)),
        ])

    def sat_resumen(self) -> None:
        filas = self.app.sat.resumen_por_material()
        self.m._tabla([[f["material"], f["nombre"][:14], f"{f['clave_tubo']} ({f['confianza_tubo']})",
                        f"{f['clave_codo']} ({f['confianza_codo']})", f"{f['clave_accesorio']} ({f['confianza_accesorio']})",
                        f["ajuste_usuario"]] for f in filas],
                      ["Mat.", "Nombre", "Tubo", "Codo", "Accesorio", "Tu ajuste"])
        self.io.decir("\n  Confianza: alta = clave comprobada y exacta · media = comprobada pero es la clase más cercana ·\n"
                      "  baja = no comprobada en el catálogo (la usan distribuidores). Verifica con tu contador antes de timbrar.")
        self.io.pausa()

    def sat_producto(self) -> None:
        codigo = self.io.preguntar("Código del producto", obligatorio=True).upper()
        k = self.app.sat.clave_para(codigo)
        self.io.decir(f"  {self.app.catalogo.generar_clave_mostrar(codigo)}")
        self.io.decir(f"  Clave: {k['clave_prod_serv'] or '(sin clave)'}  — {k['descripcion']}\n"
                      f"  Confianza: {k['confianza']} ({k['origen']})   Unidad: {k['clave_unidad']} {k['unidad']}   Objeto de impuesto: {k['objeto_imp']}")
        self.io.pausa()

    def _sat_fijar(self, alcance: str) -> None:
        ref = self.io.preguntar("Material (1 carácter)" if alcance == "material" else "Código del producto", obligatorio=True)
        clave = self.io.preguntar("Clave de producto o servicio del SAT (8 dígitos)", obligatorio=True)
        unidad = self.io.preguntar("Clave de unidad (H87 pieza, MTR metro, XRO rollo… Enter = automática)")
        self.app.sat.fijar(alcance, ref, clave, unidad)
        self.io.decir("  ✓ Guardado.")
        self.io.pausa()

    def sat_quitar(self) -> None:
        aj = self.app.sat.ajustes()
        if not aj:
            self.io.decir("  No hay ajustes.")
            return self.io.pausa()
        self.m._tabla([[a["alcance"], a["ref"], a["clave"], a["unidad"]] for a in aj], ["Alcance", "Ref.", "Clave", "Unidad"])
        alcance = self.io.preguntar("Alcance a quitar (material / producto)", obligatorio=True)
        self.app.sat.quitar(alcance, self.io.preguntar("Referencia", obligatorio=True))
        self.io.decir("  ✓ Listo.")
        self.io.pausa()

    def sat_cobertura(self) -> None:
        from ..core import sat
        c = self.app.sat.cobertura()
        self.io.decir("  Productos por confianza de su clave: " + ", ".join(f"{k}: {v}" for k, v in sorted(c.items())))
        self.io.decir(f"\n  Catálogos de consulta (copia de trabajo verificada el {sat.VERIFICADO}; confirma con el SAT):")
        self.io.decir("  Regímenes: " + "; ".join(f"{k} {v[0][:26]}" for k, v in list(sat.REGIMENES.items())[:6]) + " …")
        self.io.decir("  Usos CFDI: " + ", ".join(sat.USOS_CFDI))
        self.io.decir("  Formas de pago: " + ", ".join(f"{k} {v}" for k, v in sat.FORMAS_PAGO_SAT.items() if k in ("01", "03", "04", "28", "99")))
        self.io.pausa()

    # ============================================================== códigos de barras de fabricantes
    def _alarma(self, texto: str) -> None:
        self.io.decir("\a\n  " + "!" * 62)
        self.io.decir(f"  ¡ALARMA!  {texto}")
        self.io.decir("  " + "!" * 62)

    def menu_codigos(self) -> None:
        self.io.menu("CÓDIGOS DE BARRAS DE FABRICANTES", [
            ("Escanear para el inventario (cada lectura suma +1)", lambda: self._seguro(self.cod_escanear_inventario)),
            ("Probar un código (¿se reconoce?)", lambda: self._seguro(self.cod_probar)),
            ("Agregar un código", lambda: self._seguro(self.cod_agregar)),
            ("Importar una base de datos (CSV / Excel)", lambda: self._seguro(self.cod_importar)),
            ("Vincular un código a un producto del catálogo", lambda: self._seguro(self.cod_vincular)),
            ("Ver / buscar", lambda: self._seguro(self.cod_ver)),
            ("Eliminar un código", lambda: self._seguro(self.cod_eliminar)),
            ("Exportar la biblioteca", lambda: self._seguro(self.cod_exportar)),
        ])

    def cod_escanear_inventario(self) -> None:
        self.io.decir("  Escanea los productos (Enter vacío para terminar). Cada lectura suma +1.")
        while True:
            t = self.io.preguntar("Código")
            if not t:
                return
            r = self.m.negocio.con_nota(lambda n: self.app.inventario.escanear(t, nota=next(iter(n.values()), "")))
            if r["ok"]:
                self.io.decir(f"   ✓ +{r['cantidad']}  {r['descripcion']} ({r['codigo']}): {r['antes'] or 0} → {r['despues']}"
                              + ("  [alta nueva]" if r["nuevo"] else ""))
            else:
                self.io.decir("\a   ✗ " + (r["mensaje"] or r["motivo"]) + ("  (vincúlalo con la opción 5)" if r["motivo"] == "sin_vincular" else ""))

    def cod_probar(self) -> None:
        r = self.app.codigos_externos.resolver(self.io.preguntar("Código", obligatorio=True))
        if r.reconocido:
            self.io.decir(f"  ✓ {r.tipo}: {r.descripcion}  →  {r.codigo_interno}")
        else:
            self.io.decir(f"  ✗ {r.tipo}: {r.mensaje}" + (f"  («{r.descripcion}»)" if r.descripcion else ""))
        self.io.pausa()

    def cod_agregar(self) -> None:
        from ..core.codigos_externos import AlarmaCodigoDuplicado
        codigo = self.io.preguntar("Código de barras", obligatorio=True)
        datos = dict(descripcion=self.io.preguntar("Descripción", obligatorio=True), marca=self.io.preguntar("Marca"),
                     referencia=self.io.preguntar("Modelo / clave del fabricante"),
                     codigo_interno=self.io.preguntar("Equivale al producto del catálogo (Enter = sin vincular)"))
        try:
            gtin = self.app.codigos_externos.agregar(codigo, fuente="consola", **datos)
        except AlarmaCodigoDuplicado as e:
            self._alarma(str(e))
            return self.io.pausa()
        self.io.decir(f"  ✓ Guardado ({gtin}).")
        self.io.pausa()

    def cod_importar(self) -> None:
        from ..core.codigos_externos import ErrorCodigoExterno
        ruta = self.io.preguntar("Ruta del archivo (.csv, .xlsx o .json)", obligatorio=True)
        fuente = self.io.preguntar("¿De dónde es esta base? (ej. Truper 2026)", Path(ruta).stem)
        ce, mapeo = self.app.codigos_externos, None
        try:
            r = ce.importar(ruta, fuente, simular=True)
        except ErrorCodigoExterno as e:
            self.io.decir(f"  {e}")
            mapeo = {"codigo": self.io.preguntar("Nombre de la columna del código de barras", obligatorio=True),
                     "descripcion": self.io.preguntar("Nombre de la columna de la descripción", obligatorio=True)}
            r = ce.importar(ruta, fuente, mapeo=mapeo, simular=True)
        self.io.decir(f"  {r.texto}")
        for n, m in r.invalidos[:8]:
            self.io.decir(f"    fila {n}: {m}")
        if r.alarma:
            self._alarma(f"{len(r.conflictos)} código(s) en conflicto: NO se guardarán")
            for c in r.conflictos[:10]:
                self.io.decir(f"    {c['codigo']}: {c['motivo']}")
        if r.nuevos and self.io.confirmar("¿Guardar los códigos nuevos?", True):
            self.io.decir(f"  ✓ {ce.importar(ruta, fuente, mapeo=mapeo).texto}")
        self.io.pausa()

    def cod_vincular(self) -> None:
        self.app.codigos_externos.vincular(self.io.preguntar("Código de barras", obligatorio=True),
                                           self.io.preguntar("Código del catálogo (4 caracteres)", obligatorio=True))
        self.io.decir("  ✓ Vinculado.")
        self.io.pausa()

    def cod_ver(self) -> None:
        filas = self.app.codigos_externos.buscar(self.io.preguntar("Buscar (Enter = todos)"), limite=60)
        self.m._tabla([[f["codigo"], f["marca"][:12], f["descripcion"][:34], f["codigo_interno"] or "(sin vincular)"] for f in filas],
                      ["Código", "Marca", "Descripción", "Equivale a"])
        c = self.app.codigos_externos.contar()
        self.io.decir(f"\n  {c['total']} códigos: {c['vinculados']} vinculados, {c['sin_vincular']} sin vincular")
        self.io.pausa()

    def cod_eliminar(self) -> None:
        codigo = self.io.preguntar("Código de barras a eliminar", obligatorio=True)
        if self.io.confirmar(f"¿Eliminar {codigo}?", False):
            self.app.codigos_externos.eliminar(codigo)
            self.io.decir("  ✓ Eliminado.")
        self.io.pausa()

    def cod_exportar(self) -> None:
        ruta = self.io.preguntar("Archivo de salida (.csv, .xlsx, .json)", str(self.app.rutas.salidas / "codigos_externos.xlsx"))
        self.io.decir(f"  ✓ {self.app.codigos_externos.exportar(ruta)} códigos en {ruta}")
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
