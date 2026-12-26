"""Servidor de la tlapalería (fase 2' del diseño): un solo proceso dueño de TODOS los datos.

Los clientes (caja, consola, GUI) nunca abren los archivos: hablan con este servidor. Así no hay dos programas escribiendo
el mismo archivo, el orden de las operaciones es único y la auditoría no se puede saltar.
Esta primera rebanada incluye: inicio de sesión con token, estado de salud, lista de cambios y canal en tiempo real.
Las llamadas a los servicios (ventas, inventario…) llegan en la siguiente rebanada.
"""
