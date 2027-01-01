"""Lista cerrada de operaciones que el servidor ejecuta para el escritorio conectado (``POST /rpc``).

Vive en ``core`` (sin FastAPI) porque la leen los DOS lados: el servidor para decidir qué ejecuta y el escritorio para saber
qué operaciones puede pedir. Nada fuera de esta lista se ejecuta jamás por esa puerta.
"""
from __future__ import annotations

# servicio -> operaciones que el escritorio puede pedir (los nombres son los del núcleo)
PERMITIDO: dict[str, frozenset[str]] = {
    "gestion": frozenset("""agregar_codigo_agregado asignar_sistema_a_material asignar_subtipo_a_material copiar_colores crear_material
        crear_sistema_medidas crear_subtipo editar_codigo_agregado editar_material editar_subtipo eliminar_codigo_agregado
        eliminar_config_especial eliminar_material eliminar_medida eliminar_sistema_medidas eliminar_subtipo es_material_libre
        evitar_codigo get_colores listar_materiales listar_sistemas_medidas listar_subtipos materiales_libres permitir_codigo
        restablecer_colores resumen set_color set_config_especial set_dimensiones set_margenes set_medida set_medidas_material
        set_medidas_subtipo set_orden_subtipos set_prefijo set_subtipos_con_numero set_subtipos_material siguiente_material_libre
        siguiente_subtipo_libre subtipos_libres""".split()),
    "servicio_precios": frozenset("""aplicar codigos_alcance deshacer establecer filas proponer_porcentaje proponer_precio_fijo
        resumen_por_material sin_precio""".split()),
    "inventario": frozenset("""ajustar cambiar_cantidad_pedido descripcion escanear existencia fijar_minimo fijar_minimo_global
        fijar_nota fijar_plan listar mapa_existencias marcar_pedido minimo_de nota_de pedidos quitar quitar_pedido recibir
        registrar""".split()),
    "recepciones": frozenset("""cancelar_orden cerrar_orden crear_orden log orden orden_desde_lista ordenes recordatorios
        registrar_llegada texto_recordatorio""".split()),
    "codigos_externos": frozenset("agregar actualizar buscar contar desvincular eliminar resolver vincular".split()),
    "sat": frozenset("ajustes clave_para cobertura fijar quitar resumen_por_material".split()),
    "facturacion": frozenset("cortes deshacer_corte desmarcar_factura resumen_pendiente".split()),
    "reposicion": frozenset("aceptar ajustes fijar_ajustes sugerencias".split()),
    "clientes": frozenset("""actualizar activar contar crear faltantes_factura listar obtener cambiar_credito ficha direcciones direccion
        agregar_direccion actualizar_direccion quitar_direccion subrogados subrogado agregar_subrogado actualizar_subrogado
        quitar_subrogado""".split()),
    "proveedores": frozenset("actualizar activar contar crear listar obtener".split()),
    "usuarios": frozenset("activar cambiar_clave crear listar restablecer_clave".split()),
    "auditoria": frozenset("listar usuarios_registrados verificar".split()),
    # ventas: solo historial y datos del negocio; vender (cotización + confirmar) y los PDF van por sus propias rutas
    "ventas": frozenset("""cancelar datos_negocio guardar_datos_negocio listar obtener resumen registrar_pago anular_pago actualizar_pendiente
        pendientes_de_cobro pagos_de""".split()),
    "pagos": frozenset("""deudas_clientes deudas_proveedores ficha_orden fijar_costo pagar_orden anular_pago_orden resumen""".split()),
}

# valores (no funciones) que el escritorio también necesita leer
ATRIBUTOS: dict[str, frozenset[str]] = {"inventario": frozenset({"minimo_global"})}


# Operaciones que leen o escriben UN archivo (o varios, las de facturación). El archivo viaja por ``POST /rpc/archivo``: el servidor usa
# una carpeta temporal propia y NUNCA una ruta que mande el cliente. El archivo es siempre el primer argumento de la operación.
#   "salida":  el servidor genera el/los archivos y el cliente los guarda donde el usuario eligió
#   "entrada": el cliente sube el archivo y el servidor lo procesa
ARCHIVOS: dict[tuple[str, str], str] = {
    ("servicio_precios", "exportar_csv"): "salida", ("clientes", "exportar"): "salida", ("proveedores", "exportar"): "salida",
    ("codigos_externos", "exportar"): "salida", ("inventario", "exportar_pedidos_csv"): "salida",
    ("intercambio", "exportar"): "salida", ("auditoria", "exportar"): "salida",
    ("facturacion", "exportar_facturas"): "salida", ("facturacion", "exportar_publico_general"): "salida",
    ("servicio_precios", "importar_csv"): "entrada", ("clientes", "importar"): "entrada", ("proveedores", "importar"): "entrada",
    ("codigos_externos", "importar"): "entrada", ("intercambio", "importar"): "entrada", ("intercambio", "leer_manifiesto"): "entrada",
}
EXTENSIONES_ARCHIVO = frozenset({".csv", ".xlsx", ".json", ".zip", ".txt"})
MAX_ARCHIVO = 120 * 1024 * 1024        # bytes
