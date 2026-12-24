"""Catálogos y claves del SAT (México) para preparar la facturación CFDI 4.0.

IMPORTANTE: la aplicación NO emite CFDI. Estos datos sirven para que los archivos exportados lleguen casi listos a
la aplicación que sí timbra. Los catálogos los publica el SAT y cambian; esta es una **copia de trabajo, no oficial**.
Antes de timbrar, tu contador o tu aplicación de facturación deben validarlos.

Cómo se obtuvieron (verificación del 2026-12-22, consulta de fuentes públicas):
* ``c_ClaveProdServ``: claves **comprobadas en el catálogo del Anexo 20 v4.0** → 40141700, 40141751, 40141900,
  40141911, 40141912, 40141914, 40141922, 26121600. Las de conduit (39131706, 39131720) las usan distribuidores
  mexicanos en sus fichas, pero NO se comprobaron en el catálogo (confianza «baja»).
* El SAT permite capturar la clave hasta el nivel de *clase* (40141700) cuando no hay una más específica.
* ``c_RegimenFiscal``, ``c_UsoCFDI``, ``c_FormaPago``, ``c_ClaveUnidad``: catálogos públicos; los regímenes más
  recientes (p. ej. 630) y las reglas de compatibilidad régimen/uso pueden cambiar.
"""
from __future__ import annotations

from datetime import date
from typing import Optional

VERIFICADO = "2026-12-22"

# ------------------------------------------------------------------ régimen fiscal (c_RegimenFiscal)
# clave: (descripción, aplica a persona física, aplica a persona moral)
REGIMENES: dict[str, tuple[str, bool, bool]] = {
    "601": ("General de Ley Personas Morales", False, True),
    "603": ("Personas Morales con Fines no Lucrativos", False, True),
    "605": ("Sueldos y Salarios e Ingresos Asimilados a Salarios", True, False),
    "606": ("Arrendamiento", True, False),
    "607": ("Régimen de Enajenación o Adquisición de Bienes", True, False),
    "608": ("Demás ingresos", True, False),
    "610": ("Residentes en el Extranjero sin Establecimiento Permanente en México", True, True),
    "611": ("Ingresos por Dividendos (socios y accionistas)", True, False),
    "612": ("Personas Físicas con Actividades Empresariales y Profesionales", True, False),
    "614": ("Ingresos por intereses", True, False),
    "615": ("Régimen de los ingresos por obtención de premios", True, False),
    "616": ("Sin obligaciones fiscales", True, False),
    "620": ("Sociedades Cooperativas de Producción que optan por diferir sus ingresos", False, True),
    "621": ("Incorporación Fiscal", True, False),
    "622": ("Actividades Agrícolas, Ganaderas, Silvícolas y Pesqueras", True, True),
    "623": ("Opcional para Grupos de Sociedades", False, True),
    "624": ("Coordinados", False, True),
    "625": ("Actividades Empresariales con ingresos a través de Plataformas Tecnológicas", True, False),
    "626": ("Régimen Simplificado de Confianza (RESICO)", True, True),
    "628": ("Hidrocarburos", False, True),
    "629": ("De los Regímenes Fiscales Preferentes y de las Empresas Multinacionales", True, False),
    "630": ("Enajenación de acciones en bolsa de valores", True, False),
}

# ------------------------------------------------------------------ uso del CFDI (c_UsoCFDI, CFDI 4.0)
USOS_CFDI: dict[str, str] = {
    "G01": "Adquisición de mercancías", "G02": "Devoluciones, descuentos o bonificaciones", "G03": "Gastos en general",
    "I01": "Construcciones", "I02": "Mobiliario y equipo de oficina por inversiones",
    "I03": "Equipo de transporte", "I04": "Equipo de cómputo y accesorios", "I05": "Dados, troqueles, moldes, matrices y herramental",
    "I06": "Comunicaciones telefónicas", "I07": "Comunicaciones satelitales", "I08": "Otra maquinaria y equipo",
    "D01": "Honorarios médicos, dentales y gastos hospitalarios", "D02": "Gastos médicos por incapacidad o discapacidad",
    "D03": "Gastos funerales", "D04": "Donativos", "D05": "Intereses reales por créditos hipotecarios (casa habitación)",
    "D06": "Aportaciones voluntarias al SAR", "D07": "Primas por seguros de gastos médicos", "D08": "Gastos de transportación escolar obligatoria",
    "D09": "Depósitos en cuentas para el ahorro, primas de pensiones", "D10": "Pagos por servicios educativos (colegiaturas)",
    "S01": "Sin efectos fiscales", "CP01": "Pagos", "CN01": "Nómina",
}
_REG_G_I = {"601", "603", "606", "612", "620", "621", "622", "623", "624", "625", "626"}
_REG_S01 = {"601", "603", "605", "606", "607", "608", "610", "611", "612", "614", "615", "616", "620", "621", "622",
            "623", "624", "625", "626"}


def uso_compatible(uso: str, regimen: str, rfc: str = "") -> Optional[bool]:
    """¿Es compatible el uso con el régimen? ``None`` si no se puede saber con las reglas que conocemos."""
    if not uso or not regimen:
        return None
    if uso[0] in "GI":
        return regimen in _REG_G_I
    if uso in ("S01", "CP01"):
        return regimen in _REG_S01
    if uso[0] == "D":                      # deducciones personales: solo personas físicas
        return len(rfc) == 13 if rfc else (REGIMENES.get(regimen, ("", False, False))[1] or None)
    if uso == "CN01":
        return regimen == "605"
    return None


# ------------------------------------------------------------------ forma y método de pago
FORMAS_PAGO_SAT: dict[str, str] = {
    "01": "Efectivo", "02": "Cheque nominativo", "03": "Transferencia electrónica de fondos", "04": "Tarjeta de crédito",
    "05": "Monedero electrónico", "06": "Dinero electrónico", "08": "Vales de despensa", "12": "Dación en pago",
    "13": "Pago por subrogación", "14": "Pago por consignación", "15": "Condonación", "17": "Compensación",
    "23": "Novación", "24": "Confusión", "25": "Remisión de deuda", "26": "Prescripción o caducidad",
    "27": "A satisfacción del acreedor", "28": "Tarjeta de débito", "29": "Tarjeta de servicios",
    "30": "Aplicación de anticipos", "31": "Intermediario pagos", "99": "Por definir",
}
# formas de pago de la aplicación -> clave SAT
FORMA_PAGO_APP = {"efectivo": "01", "tarjeta": "04", "tarjeta_debito": "28", "transferencia": "03", "otro": "99"}
METODO_PAGO = "PUE"                       # Pago en una sola exhibición (ventas de mostrador)
OBJETO_IMPUESTO = "02"                    # Sí objeto de impuesto
IMPUESTO_IVA = "002"

# ------------------------------------------------------------------ factura global de público en general
PUBLICO_GENERAL = {"rfc": "XAXX010101000", "nombre": "PUBLICO EN GENERAL", "regimen_fiscal": "616", "uso_cfdi": "S01"}
PERIODICIDAD = {"01": "Diario", "02": "Semanal", "03": "Quincenal", "04": "Mensual", "05": "Bimestral"}


def informacion_global(desde: date, hasta: date) -> dict:
    """Sugiere periodicidad / mes / año del nodo «Información global» del CFDI de público en general.

    Meses: 01-12; con periodicidad bimestral se usan 13-18 (13 = ene-feb … 18 = nov-dic). Es solo una sugerencia:
    el periodo exacto lo decide quien timbra. Según fuentes consultadas, la factura global debe emitirse dentro de las
    24 horas siguientes al cierre del periodo; confírmalo con tu contador."""
    dias = (hasta - desde).days + 1
    if dias == 1:
        per, mes = "01", desde.month
    elif dias <= 7:
        per, mes = "02", hasta.month
    elif dias <= 15:
        per, mes = "03", hasta.month
    elif desde.year == hasta.year and desde.month == hasta.month:
        per, mes = "04", hasta.month
    elif desde.year == hasta.year and desde.month % 2 == 1 and hasta.month == desde.month + 1:
        per, mes = "05", 13 + (desde.month - 1) // 2
    else:
        per, mes = "04", hasta.month
    return {"periodicidad": per, "periodicidad_texto": PERIODICIDAD[per], "meses": f"{mes:02d}", "anio": hasta.year,
            "dias_del_periodo": dias, "advertencia": "" if dias <= 62 else "El periodo es muy largo: lo normal es una factura global por periodo."}


# ------------------------------------------------------------------ unidades (c_ClaveUnidad)
UNIDADES = {"H87": "Pieza", "MTR": "Metro", "KGM": "Kilogramo", "LTR": "Litro", "XBX": "Caja", "XPK": "Paquete", "XRO": "Rollo"}

# ------------------------------------------------------------------ claves de producto por material y tipo de pieza
# (clave, descripción SAT, confianza)  confianza: alta = comprobada en el catálogo y exacta; media = comprobada pero es la clase
# más cercana; baja = no comprobada en el catálogo (la usan distribuidores).
_FERRETERIA = ("40141700", "Material de ferretería y accesorios", "alta")
_CODO = ("40141751", "Codos (de tubería)", "alta")
_TUBO_COBRE = ("40141922", "Conductos o red de conductos de cobre", "media")
_TUBO_PLASTICO = ("40141914", "Conductos o red de conductos de plástico", "media")
_TUBO_ACERO = ("40141911", "Conductos o red de conductos de acero", "media")
_CABLE = ("26121600", "Cables eléctricos y accesorios", "alta")
_CONDUIT_ACERO = ("39131720", "Tubo conduit de acero (clave usada por distribuidores; verificar en el buscador del SAT)", "baja")
_CONDUIT_PVC = ("39131706", "Tubo conduit de PVC (clave usada por distribuidores; verificar en el buscador del SAT)", "baja")

# nombre de subtipo -> tipo de pieza (los nombres salen del catálogo; lo que no esté aquí es «accesorio»)
SUBTIPOS_TUBO = {"TT", "MT", "TUBFLX"}
SUBTIPOS_CODO = {"C90", "C45", "COST", "COSL", "CODSLT"}

# material (1.er carácter del código) -> {tipo de pieza: clave}
POR_MATERIAL: dict[str, dict[str, tuple]] = {
    **{m: {"tubo": _TUBO_COBRE, "codo": _CODO, "accesorio": _FERRETERIA} for m in "012"},          # cobre L / M / N
    **{m: {"tubo": _TUBO_PLASTICO, "codo": _CODO, "accesorio": _FERRETERIA} for m in "34567"},     # PVC, CPVC, PPR
    "8": {"tubo": _TUBO_ACERO, "codo": _CODO, "accesorio": _FERRETERIA},                           # galvanizado
    "9": {t: _CABLE for t in ("tubo", "codo", "accesorio")},                                       # cable eléctrico
    **{m: {t: _CONDUIT_ACERO for t in ("tubo", "codo", "accesorio")} for m in "AB"},               # conduit metálico
    **{m: {t: _CONDUIT_PVC for t in ("tubo", "codo", "accesorio")} for m in "CD"},                 # conduit PVC
    "E": {t: _CONDUIT_ACERO for t in ("tubo", "codo", "accesorio")},                               # registros / conduletas
}


def tipo_de_pieza(nombre_subtipo: str) -> str:
    n = (nombre_subtipo or "").upper().strip()
    if n in SUBTIPOS_TUBO:
        return "tubo"
    if n in SUBTIPOS_CODO:
        return "codo"
    return "accesorio"


def unidad_sugerida(material: str, nombre_subtipo: str) -> str:
    n = (nombre_subtipo or "").upper()
    if material == "9" and n.startswith("RO"):
        return "XRO"                                      # rollo de cable
    if n.startswith("MT") or n == "TUBFLX":
        return "MTR"                                      # por metro
    return "H87"                                          # pieza / tramo


class ServicioSAT:
    """Resuelve la clave SAT de cada código: ajuste del usuario (producto > material) o la sugerida."""

    def __init__(self, app):
        self.app = app
        self.db = app.negocio

    def _nombre_subtipo(self, codigo: str) -> str:
        return self.app.config.get("dic_subcategoria", {}).get(codigo[1:3], "")

    def _ajuste(self, alcance: str, ref: str):
        return self.db.uno("SELECT clave, unidad FROM sat_claves WHERE alcance=? AND ref=?", (alcance, ref))

    def clave_para(self, codigo: str) -> dict:
        """{clave_prod_serv, descripcion, confianza, origen, clave_unidad, unidad, objeto_imp}"""
        codigo = (codigo or "").upper()
        mat, nombre = codigo[:1], self._nombre_subtipo(codigo)
        unidad = unidad_sugerida(mat, nombre)
        for alcance, ref in (("producto", codigo), ("material", mat)):
            f = self._ajuste(alcance, ref)
            if f:
                u = f["unidad"] or unidad
                return {"clave_prod_serv": f["clave"], "descripcion": "ajustada por el usuario", "confianza": "usuario",
                        "origen": alcance, "clave_unidad": u, "unidad": UNIDADES.get(u, u), "objeto_imp": OBJETO_IMPUESTO}
        tabla = POR_MATERIAL.get(mat)
        if not tabla:
            return {"clave_prod_serv": "", "descripcion": "sin clave", "confianza": "falta", "origen": "ninguno",
                    "clave_unidad": unidad, "unidad": UNIDADES.get(unidad, unidad), "objeto_imp": OBJETO_IMPUESTO}
        clave, desc, conf = tabla[tipo_de_pieza(nombre)]
        return {"clave_prod_serv": clave, "descripcion": desc, "confianza": conf, "origen": "sugerida",
                "clave_unidad": unidad, "unidad": UNIDADES.get(unidad, unidad), "objeto_imp": OBJETO_IMPUESTO}

    # ------------------------------------------------------------------ ajustes del usuario
    def fijar(self, alcance: str, ref: str, clave: str, unidad: str = "") -> None:
        """Ajusta la clave de un ``material`` (1 carácter) o de un ``producto`` (código de 4 caracteres)."""
        from .carteras import ErrorCartera
        ref, clave, unidad = ref.strip().upper(), clave.strip(), unidad.strip().upper()
        if alcance not in ("material", "producto") or len(ref) != (1 if alcance == "material" else 4):
            raise ErrorCartera("El ajuste es de un material (1 carácter) o de un producto (código de 4 caracteres)")
        if not (clave.isdigit() and len(clave) == 8):
            raise ErrorCartera("La clave de producto o servicio del SAT tiene 8 dígitos")
        self.db.ejecutar("INSERT INTO sat_claves(alcance, ref, clave, unidad) VALUES(?,?,?,?) "
                         "ON CONFLICT(alcance, ref) DO UPDATE SET clave=excluded.clave, unidad=excluded.unidad",
                         (alcance, ref, clave, unidad))

    def quitar(self, alcance: str, ref: str) -> None:
        self.db.ejecutar("DELETE FROM sat_claves WHERE alcance=? AND ref=?", (alcance, ref.strip().upper()))

    def ajustes(self) -> list[dict]:
        return [dict(f) for f in self.db.consultar("SELECT alcance, ref, clave, unidad FROM sat_claves ORDER BY alcance, ref")]

    def resumen_por_material(self) -> list[dict]:
        """Una fila por material con la clave de su pieza «accesorio» y la de su «tubo», para revisarlas."""
        out = []
        for m, nombre in self.app.config.get("dic_categoria_mostrar", {}).items():
            if m not in POR_MATERIAL and not self._ajuste("material", m):
                continue
            aj = self._ajuste("material", m)
            base = POR_MATERIAL.get(m, {})
            conf = {t: base.get(t, ("", "", "falta"))[2] for t in ("tubo", "codo", "accesorio")}
            peor = max(conf.values(), key=lambda c: ("alta", "media", "baja", "falta").index(c))
            out.append({"material": m, "nombre": nombre,
                        "clave_tubo": base.get("tubo", ("",))[0], "clave_codo": base.get("codo", ("",))[0],
                        "clave_accesorio": base.get("accesorio", ("",))[0],
                        "confianza_tubo": conf["tubo"], "confianza_codo": conf["codo"], "confianza_accesorio": conf["accesorio"],
                        "confianza": peor,                         # la peor de las tres: es la que hay que revisar
                        "ajuste_usuario": aj["clave"] if aj else ""})
        return out

    def cobertura(self) -> dict:
        """Cuántos productos del catálogo tienen clave y con qué confianza (para saber qué revisar)."""
        cuenta: dict[str, int] = {}
        marcadores = {m for m, n in self.app.config.get("dic_categoria_mostrar", {}).items() if n == f"{m}-MAT"}   # casillas libres
        for c in self.app.catalogo.todos_los_codigos():
            if c[0] in marcadores:
                continue
            k = self.clave_para(c)["confianza"]
            cuenta[k] = cuenta.get(k, 0) + 1
        return cuenta
