package mx.tlapos.app.data

import kotlinx.serialization.SerialName
import kotlinx.serialization.Serializable
import kotlinx.serialization.json.JsonElement
import kotlinx.serialization.json.JsonObject

@Serializable
data class SesionInfo(
    val token: String = "", val usuario: String, val rol: String,
    @SerialName("debe_cambiar_clave") val debeCambiarClave: Boolean = false,
    @SerialName("clave_provisional") val claveProvisional: Boolean = false,
    @SerialName("ultimo_cambio") val ultimoCambio: Long = 0,
    @SerialName("vigencia_s") val vigenciaS: Long = 0,
    /** "local" (red del negocio) o "remoto" (entró por la VPN: solo cotizar e inventario, sin ventas). */
    val origen: String = "local", val modo: String = "local",
    @SerialName("puede_vender") val puedeVender: Boolean = true,
) { val esRoot get() = rol == "root" }

@Serializable data class Ok(val ok: Boolean = true)

// ------------------------------------------------------------------ catálogo
@Serializable
data class Material(
    val clave: String, val abreviatura: String = "", val nombre: String, val titulo: String = "",
    @SerialName("n_medidas") val nMedidas: Int = 0, @SerialName("n_subtipos") val nSubtipos: Int = 0,
    @SerialName("n_codigos") val nCodigos: Int = 0, @SerialName("con_precio") val conPrecio: Int = 0,
    @SerialName("sin_precio") val sinPrecio: Int = 0,
)

@Serializable data class Subtipo(val clave: String, val nombre: String, val abreviatura: String = "")
@Serializable data class Medida(val clave: String, val texto: String)

@Serializable
data class FilaProducto(
    val codigo: String, val nombre: String = "", val material: String = "", val subtipo: String = "", val medida: String = "",
    val precio: Double = 0.0, val existencia: Int? = null,
)

@Serializable data class PaginaProductos(val total: Int = 0, val offset: Int = 0, val filas: List<FilaProducto> = emptyList())

@Serializable
data class ClaveSat(
    @SerialName("clave_prod_serv") val claveProdServ: String = "", val descripcion: String = "", val confianza: String = "",
    val origen: String = "", @SerialName("clave_unidad") val claveUnidad: String = "", val unidad: String = "",
    @SerialName("objeto_imp") val objetoImp: String = "",
)

@Serializable
data class CodigoExterno(
    val gtin: String, val codigo: String = "", val descripcion: String = "", val marca: String = "", val referencia: String = "",
    @SerialName("codigo_interno") val codigoInterno: String = "", val fuente: String = "",
)

@Serializable
data class Producto(
    val codigo: String, val nombre: String = "", val precio: Double = 0.0,
    @SerialName("clave_mostrar") val claveMostrar: String = "", @SerialName("codigo_numerico") val codigoNumerico: String = "",
    val existencia: Int? = null, val minimo: Int? = null, val estado: String? = null, val controlado: Boolean = false,
    val sat: ClaveSat? = null, @SerialName("codigos_externos") val codigosExternos: List<CodigoExterno> = emptyList(),
)

@Serializable
data class Coincidencia(
    val codigo: String, val nombre: String = "", val precio: Double = 0.0, val existencia: Int? = null,
    val material: String = "", val subtipo: String = "", val medida: String = "",
)

@Serializable data class Busqueda(val tipo: String = "texto", val mensaje: String = "", val coincidencias: List<Coincidencia> = emptyList())

@Serializable
data class Resolucion(
    val tipo: String = "", val reconocido: Boolean = false, val codigo: String = "", val descripcion: String = "",
    val marca: String = "", val gtin: String = "", val mensaje: String = "",
)

// ------------------------------------------------------------------ precios
@Serializable
data class PropuestaPrecio(val codigo: String, val nombre: String = "", val actual: Double = 0.0, val nuevo: Double = 0.0, val cambia: Boolean = true)

@Serializable data class ResultadoPrecios(val lote: Int = 0, val cambiados: Int = 0, val repetida: Boolean = false)
@Serializable data class Revertidos(val revertidos: Int = 0)
@Serializable data class LotePrecio(val lote: Int = 0)

// ------------------------------------------------------------------ ventas
@Serializable
data class Renglon(
    val codigo: String, val descripcion: String = "", val cantidad: Int = 0,
    @SerialName("precio_unitario") val precioUnitario: Double = 0.0, val subtotal: Double = 0.0, val existencia: Int? = null,
    @SerialName("clave_mostrar") val claveMostrar: String = "",
)

@Serializable
data class Calculo(
    val bruto: Double = 0.0, val descuento: Double = 0.0, val total: Double = 0.0, val tasa: Double = 0.0,
    val renglones: List<Renglon> = emptyList(),
    @SerialName("sin_precio") val sinPrecio: List<String> = emptyList(),
    @SerialName("sin_existencia") val sinExistencia: List<String> = emptyList(),
)

@Serializable
data class ItemVenta(
    val codigo: String, val descripcion: String = "", val cantidad: Int = 0, val precio: Double = 0.0,
    val subtotal: Double = 0.0, val descuento: Double = 0.0,
)

@Serializable
data class Alerta(
    val codigo: String, val descripcion: String = "", val existencia: Int = 0, val minimo: Int = 0, val nivel: String = "",
    @SerialName("cantidad_sugerida") val cantidadSugerida: Int = 0, val texto: String = "",
)

@Serializable
data class Venta(
    val folio: Int, val fecha: String = "", val total: Double = 0.0, val cliente: String = "", val pago: String = "",
    val nota: String = "", val estado: String = "", val items: List<ItemVenta> = emptyList(), val descuento: Double = 0.0,
    val tipo: String = "publico", @SerialName("cliente_id") val clienteId: Int? = null,
    @SerialName("folio_texto") val folioTexto: String = "", val advertencias: List<String> = emptyList(),
    val alertas: List<JsonElement> = emptyList(),
    val entrega: String = "mostrador", @SerialName("estado_pago") val estadoPago: String = "pagado",
    @SerialName("fecha_promesa") val fechaPromesa: String? = null, val subrogado: String = "",
    val pagado: Double = 0.0, val saldo: Double = 0.0, val exportaciones: Int = 0,
) { val activa get() = estado == "activa" }

@Serializable
data class ResultadoVenta(val venta: Venta, val alertas: List<Alerta> = emptyList(), val repetida: Boolean = false)

@Serializable
data class ResumenVentas(
    val ventas: Int = 0, val canceladas: Int = 0, val total: Double = 0.0, val descuentos: Double = 0.0,
    @SerialName("ticket_promedio") val ticketPromedio: Double = 0.0, @SerialName("por_pago") val porPago: Map<String, Double> = emptyMap(),
    @SerialName("mas_vendidos") val masVendidos: List<MasVendido> = emptyList(),
)

@Serializable data class MasVendido(val codigo: String, val descripcion: String = "", val piezas: Int = 0, val importe: Double = 0.0)

// ------------------------------------------------------------------ inventario
@Serializable
data class FilaInventario(
    val codigo: String, val descripcion: String = "", val existencia: Int = 0, val minimo: Int? = null,
    @SerialName("minimo_propio") val minimoPropio: Boolean = false, val nivel: String? = null, val nota: String = "",
    @SerialName("gran_venta") val granVenta: Int? = null,
)

// ------------------------------------------------------------------ sugerencias de stock
@Serializable
data class SugerenciaStock(
    val codigo: String, val descripcion: String = "", val existencia: Int = 0,
    @SerialName("minimo_actual") val minimoActual: Int = 0, @SerialName("minimo_propio") val minimoPropio: Boolean = false,
    @SerialName("minimo_sugerido") val minimoSugerido: Int? = null, @SerialName("gran_venta") val granVenta: Int? = null,
    @SerialName("demanda_semanal") val demandaSemanal: Double = 0.0, @SerialName("entrega_dias") val entregaDias: Int? = null,
    val ventas: Int = 0, val confianza: String = "ninguna", val estado: String = "sin_datos", val topado: Boolean = false, val razon: String = "",
) { val cambia: Boolean get() = estado == "subir" || estado == "bajar" }

@Serializable
data class AjustesReposicion(val servicio: Double = 0.9, @SerialName("tope_dinero") val topeDinero: Double = 0.0, @SerialName("entrega_dias") val entregaDias: Int = 7)

@Serializable
data class RespuestaSugerencias(val ajustes: AjustesReposicion = AjustesReposicion(), val sugerencias: List<SugerenciaStock> = emptyList())

@Serializable
data class SugerenciasAceptadas(val aceptadas: List<String> = emptyList())

@Serializable
data class FilaPedido(
    val codigo: String, val motivo: String = "", val existencia: Int = 0, val minimo: Int = 0, val cantidad: Int = 0,
    val estado: String = "", val fecha: String = "", val descripcion: String = "",
)

@Serializable
data class Movimiento(val fecha: String = "", val delta: Int = 0, val resultante: Int = 0, val motivo: String = "", val referencia: String = "")

@Serializable
data class ResultadoAjuste(val existencia: Int? = null, val minimo: Int? = null, val alerta: Alerta? = null, val repetida: Boolean = false)

@Serializable
data class Escaneo(
    val ok: Boolean = false, val tipo: String = "", val texto: String = "", val gtin: String = "", val descripcion: String = "",
    val mensaje: String = "", val codigo: String = "", val marca: String = "", val motivo: String = "", val antes: Int? = null,
    val despues: Int? = null, val nuevo: Boolean = false, val cantidad: Int = 0, val alerta: String? = null, val repetida: Boolean = false,
)

// ------------------------------------------------------------------ pedidos a proveedores
@Serializable
data class RenglonOrden(
    val codigo: String, val pedida: Int = 0, val recibida: Int = 0, val faltan: Int = 0,
    @SerialName("de_mas") val deMas: Int = 0, @SerialName("no_pedido") val noPedido: Boolean = false, val descripcion: String = "",
)

@Serializable
data class EntradaLog(
    val id: Int = 0, val fecha: String = "", @SerialName("orden_id") val ordenId: Int? = null, val codigo: String = "",
    val tipo: String = "", val cantidad: Int = 0, val detalle: String = "",
)

@Serializable
data class Orden(
    val id: Int, val fecha: String = "", @SerialName("proveedor_id") val proveedorId: Int? = null, val proveedor: String = "",
    val nota: String = "", val estado: String = "", @SerialName("con_faltante") val conFaltante: Int = 0,
    val renglones: List<RenglonOrden> = emptyList(), @SerialName("faltan_total") val faltanTotal: Int = 0,
    @SerialName("de_mas_total") val deMasTotal: Int = 0, val etiqueta: String = "", val lineas: Int = 0, val log: List<EntradaLog> = emptyList(),
) { val faltoMaterial get() = etiqueta == "FALTÓ MATERIAL" }

@Serializable data class ProveedorBreve(val id: Int, val nombre: String)

@Serializable
data class LineaResultado(
    val codigo: String, val descripcion: String = "", val cantidad: Int = 0, val antes: Int? = null, val despues: Int? = null,
    val pedida: Int? = null, val recibida: Int? = null, val faltan: Int? = null, @SerialName("de_mas") val deMas: Int = 0,
    @SerialName("no_pedido") val noPedido: Boolean = false,
)

@Serializable data class Faltante(val codigo: String, val descripcion: String = "", val faltan: Int = 0)

@Serializable
data class ResultadoRecepcion(
    @SerialName("recepcion_id") val recepcionId: Int = 0, @SerialName("orden_id") val ordenId: Int? = null,
    val lineas: List<LineaResultado> = emptyList(), val completa: Boolean? = null, val faltantes: List<Faltante> = emptyList(),
    @SerialName("de_mas") val deMas: List<LineaResultado> = emptyList(), val alertas: List<Alerta> = emptyList(), val repetida: Boolean = false,
)

@Serializable
data class Recordatorio(
    @SerialName("orden_id") val ordenId: Int, val proveedor: String = "", val telefono: String = "", val email: String = "",
    val desde: String = "", val faltantes: List<Faltante> = emptyList(), val texto: String = "",
)

// ------------------------------------------------------------------ códigos de fabricantes
@Serializable
data class ListaExternos(val total: Int = 0, val vinculados: Int = 0, @SerialName("sin_vincular") val sinVincular: Int = 0, val filas: List<CodigoExterno> = emptyList())

@Serializable data class GtinCreado(val gtin: String)

// ------------------------------------------------------------------ carteras
@Serializable
data class Contacto(
    val id: Int = 0, val nombre: String = "", val rfc: String = "", @SerialName("razon_social") val razonSocial: String = "",
    @SerialName("regimen_fiscal") val regimenFiscal: String = "", @SerialName("uso_cfdi") val usoCfdi: String = "",
    @SerialName("cp_fiscal") val cpFiscal: String = "", val email: String = "", val telefono: String = "", val direccion: String = "",
    val notas: String = "", val activo: Int = 1,
    @SerialName("falta_para_factura") val faltaParaFactura: List<String> = emptyList(),
    @SerialName("recomendado_para_factura") val recomendadoParaFactura: List<String> = emptyList(),
    val credito: String = "no_habilitado", @SerialName("credito_nota") val creditoNota: String = "",
    val direcciones: List<Direccion> = emptyList(), val subrogados: List<Subrogado> = emptyList(),
) { val esActivo get() = activo != 0 }

@Serializable
data class Direccion(
    val id: Int = 0, @SerialName("cliente_id") val clienteId: Int = 0, val etiqueta: String = "", val direccion: String = "",
    val referencia: String = "", val lat: Double? = null, val lng: Double? = null, val mapa: String = "",
) { val titulo get() = (if (etiqueta.isNotBlank()) "$etiqueta: " else "") + direccion }

@Serializable
data class Subrogado(val id: Int = 0, @SerialName("cliente_id") val clienteId: Int = 0, val nombre: String = "", val telefono: String = "", val notas: String = "")

// ------------------------------------------------------------------ pagos pendientes
@Serializable data class PagoReg(val id: Int = 0, val fecha: String = "", val monto: Double = 0.0, val metodo: String = "", val nota: String = "")

@Serializable
data class DeudaCliente(
    val folio: Int, @SerialName("folio_texto") val folioTexto: String = "", val fecha: String = "", val cliente: String = "",
    @SerialName("cliente_id") val clienteId: Int? = null, val total: Double = 0.0, val pagado: Double = 0.0, val saldo: Double = 0.0,
    @SerialName("estado_pago") val estadoPago: String = "", val entrega: String = "mostrador",
    @SerialName("fecha_promesa") val fechaPromesa: String? = null, val vencido: Boolean = false, val subrogado: String = "",
    val pagos: List<PagoReg> = emptyList(), val exportada: Boolean = false,
)

@Serializable data class DeudasClientes(val total: Double = 0.0, val vencido: Double = 0.0, val registros: List<DeudaCliente> = emptyList())

@Serializable
data class DeudaProveedor(
    @SerialName("orden_id") val ordenId: Int, @SerialName("fecha_pedido") val fechaPedido: String = "", val proveedor: String = "",
    val recibido: Int = 0, val pedido: Int = 0, val faltan: Int = 0, @SerialName("costo_total") val costoTotal: Double? = null,
    val pagado: Double = 0.0, val saldo: Double? = null, @SerialName("estado_pago") val estadoPago: String = "",
    @SerialName("fecha_pago_aprox") val fechaPagoAprox: String? = null, val vencido: Boolean = false,
    @SerialName("fechas_recepcion") val fechasRecepcion: List<String> = emptyList(), val pagos: List<PagoReg> = emptyList(),
)

@Serializable data class DeudasProveedores(val total: Double = 0.0, @SerialName("sin_costo") val sinCosto: Int = 0, val registros: List<DeudaProveedor> = emptyList())

@Serializable data class PagosPendientes(val clientes: DeudasClientes = DeudasClientes(), val proveedores: DeudasProveedores = DeudasProveedores())

@Serializable data class IdCreado(val id: Int)

// ------------------------------------------------------------------ SAT y facturación
@Serializable data class Regimen(val clave: String, val nombre: String, val fisica: Boolean = false, val moral: Boolean = false)
@Serializable data class UsoCfdi(val clave: String, val nombre: String)
@Serializable data class CatalogosSat(val regimenes: List<Regimen> = emptyList(), @SerialName("usos_cfdi") val usosCfdi: List<UsoCfdi> = emptyList(), val verificado: String = "")

@Serializable
data class ResumenSatMaterial(
    val material: String, val nombre: String = "", @SerialName("clave_tubo") val claveTubo: String = "",
    @SerialName("clave_codo") val claveCodo: String = "", @SerialName("clave_accesorio") val claveAccesorio: String = "",
    val confianza: String = "", @SerialName("ajuste_usuario") val ajusteUsuario: String = "",
)

@Serializable
data class ResumenSat(val materiales: List<ResumenSatMaterial> = emptyList(), val cobertura: Map<String, Int> = emptyMap(), val ajustes: List<JsonObject> = emptyList())

@Serializable data class Periodo(val ventas: Int = 0, val total: Double = 0.0, val subtotal: Double = 0.0, val iva: Double = 0.0, val primera: String? = null, val ultima: String? = null)
@Serializable data class PendienteFactura(val publico: Periodo = Periodo(), val factura: Periodo = Periodo(), val cortes: List<JsonObject> = emptyList())

// ------------------------------------------------------------------ negocio, usuarios, auditoría
@Serializable
data class Negocio(
    val nombre: String = "", val direccion: String = "", val telefono: String = "", val rfc: String = "", val cp: String = "",
    @SerialName("iva_tasa") val ivaTasa: Double = 0.16, @SerialName("descuento_efectivo") val descuentoEfectivo: Double = 0.08,
    @SerialName("ticket_ancho") val ticketAncho: Int = 80, @SerialName("nombre_programa") val nombrePrograma: String = "TlapOS",
    /** Huella del logo que subió el root ("" = sin logo). Cambia cuando suben otro: la app vuelve a bajarlo. */
    @SerialName("logo_version") val logoVersion: String = "",
)

@Serializable
data class Usuario(
    val id: Int, val usuario: String, val rol: String = "", val activo: Int = 1, val creado: String = "",
    @SerialName("ultimo_acceso") val ultimoAcceso: String? = null, @SerialName("clave_provisional") val claveProvisional: Int = 0,
)

@Serializable
data class RegistroAuditoria(
    val id: Int, @SerialName("fecha_utc") val fechaUtc: String = "", val usuario: String = "", val accion: String = "",
    val entidad: String = "", @SerialName("entidad_id") val entidadId: String = "", val detalle: String = "",
)

@Serializable data class Auditoria(val registros: List<RegistroAuditoria> = emptyList(), val usuarios: List<String> = emptyList())
@Serializable
data class Integridad(val integra: Boolean = true, @SerialName("primer_registro_alterado") val primerRegistroAlterado: Int? = null, val registros: Int = 0)

@Serializable data class ErrorServidor(val detail: JsonElement? = null)
