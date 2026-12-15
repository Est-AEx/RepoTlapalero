"""Catálogo simplificado: código de barras grande, colores por medida, doble capacidad (6 x 12 por página).

Los métodos de dibujo provienen del prototipo (BarCodeProyect/catfast.py, clase GeneradorCatalogoSimplificado); se
conservan idénticos para que el resultado visual sea el mismo. Lo que cambió: ya no usan
variables globales ni ``print`` (usan ``self.cat``, ``self.bc``, ``self.imgs`` y los ganchos de la clase base).
"""
from __future__ import annotations

import os
from collections import defaultdict
from datetime import datetime

from reportlab.pdfgen import canvas

from .base import GeneradorBase
from .utils import dibujar_texto_con_contorno_negro, obtener_color_por_medida


class GeneradorCatalogoSimplificado(GeneradorBase):
    """Catálogo simplificado: código de barras grande, colores por medida, doble capacidad (6 x 12 por página)."""

    def __init__(self, catalogo, barcodes, imagenes, archivo_salida="catalogo_simplificado.pdf", **kw):
        super().__init__(catalogo, barcodes, imagenes, archivo_salida, columnas=6, filas=12, **kw)

    def dibujar_encabezado_simplificado(self, pdf, pagina_actual, total_paginas, material_codigo):
        titulo_pagina = self.cat.obtener_titulo_pagina(material_codigo)
        
        fondo_encabezado = self.cat.obtener_fondo_material(material_codigo)
        color_texto = self.cat.obtener_texto_material(material_codigo)
        color_linea = self.cat.obtener_barra_material(material_codigo)
        color_titulo = self.cat.obtener_titulo_material(material_codigo)
        color_borde = self.cat.obtener_borde_material(material_codigo)
        
        pdf.setFillColorRGB(*fondo_encabezado)
        pdf.rect(0, self.alto_pagina - 55, self.ancho_pagina, 55, fill=1, stroke=0)
        
        pdf.setFillColorRGB(*color_titulo)
        pdf.setFont('Helvetica-Bold', 16)
        pdf.drawCentredString(self.ancho_pagina/2, self.alto_pagina - 30, f"CATALOGO - {titulo_pagina}")
        
        pdf.setFillColorRGB(*color_texto)
        pdf.setFont('Helvetica', 7)
        pdf.drawString(self.margen_izquierdo, self.alto_pagina - 12, "TLAPALERIA OCAMPO")
        
        fecha_actual = datetime.now().strftime("%d/%m/%Y")
        pdf.drawString(self.margen_izquierdo + 85, self.alto_pagina - 12, fecha_actual)
        
        tamano_cuadrado = 40
        x_cuadrado = self.ancho_pagina - self.margen_derecho - tamano_cuadrado - 5
        y_cuadrado = self.alto_pagina - 55
        
        fondo_cuadrado = (
            max(fondo_encabezado[0] * 0.85, 0.1),
            max(fondo_encabezado[1] * 0.85, 0.1),
            max(fondo_encabezado[2] * 0.85, 0.1)
        )
        pdf.setFillColorRGB(*fondo_cuadrado)
        pdf.rect(x_cuadrado, y_cuadrado, self.ancho_pagina - x_cuadrado, tamano_cuadrado, fill=1, stroke=0)
        
        pdf.setStrokeColorRGB(*color_borde)
        pdf.setLineWidth(2.5)
        pdf.rect(x_cuadrado, y_cuadrado, self.ancho_pagina - x_cuadrado, tamano_cuadrado, fill=0, stroke=1)
        
        pdf.setFillColorRGB(*color_texto)
        pdf.setFont('Helvetica-Bold', 18)
        pdf.drawCentredString(x_cuadrado + tamano_cuadrado/2, y_cuadrado + tamano_cuadrado/2 - 6, material_codigo)
        
        pdf.setStrokeColorRGB(*color_linea)
        pdf.setLineWidth(1)
        pdf.line(self.margen_izquierdo, self.alto_pagina - 50,
                x_cuadrado - 5, self.alto_pagina - 50)

    def dibujar_pie_pagina_simplificado(self, pdf, pagina_actual, procesados, total_codigos, material_codigo):
        fecha = datetime.now().strftime("%d/%m/%Y %H:%M")
        titulo_pagina = self.cat.obtener_titulo_pagina(material_codigo)
        color_pie = self.cat.obtener_pie_material(material_codigo)
        
        pdf.setFont('Helvetica', 8)
        pdf.setFillColorRGB(*color_pie)
        pdf.drawString(self.margen_izquierdo, 20, f"Material: {titulo_pagina}")
        pdf.drawCentredString(self.ancho_pagina/2, 20, f"Generado: {fecha}")
        pdf.drawRightString(self.ancho_pagina - self.margen_derecho, 20,
                          f"Progreso: {procesados}/{total_codigos}")

    def dibujar_cuadricula_slot_vacio(self, pdf, x, y, material_codigo):
        try:
            color_base = self.cat.obtener_borde_material(material_codigo)
            color_saturado = (
                min(color_base[0] * 0.5, 0.4),
                min(color_base[1] * 0.5, 0.4),
                min(color_base[2] * 0.5, 0.4)
            )
            
            pdf.setStrokeColorRGB(*color_saturado)
            pdf.setLineWidth(0.5)
            
            celdas_x = 3
            celdas_y = 3
            margen_interno = 4
            ancho_celda_cuadricula = (self.ancho_celda - 2 * margen_interno) / celdas_x
            alto_celda_cuadricula = (self.alto_celda - 2 * margen_interno) / celdas_y
            
            for i in range(celdas_x + 1):
                x_linea = x + margen_interno + (i * ancho_celda_cuadricula)
                pdf.line(x_linea, y + margen_interno,
                        x_linea, y + self.alto_celda - margen_interno)
            
            for i in range(celdas_y + 1):
                y_linea = y + margen_interno + (i * alto_celda_cuadricula)
                pdf.line(x + margen_interno, y_linea,
                        x + self.ancho_celda - margen_interno, y_linea)
        except Exception as e:
            pass

    def obtener_clave_inventario_y_medida(self, codigo):
        """Obtiene la clave de inventario, la medida legible y el código de medida"""
        if not self.cat.es_codigo_valido(codigo):
            return codigo, "", ""
        
        d1 = codigo[0]
        d23 = codigo[1:3]
        d4 = codigo[3]
        
        clave = self.cat.generar_clave_registro(codigo)
        medida = self.cat.obtener_medida_legible(d1, d4)
        
        return clave, medida, d4

    def dibujar_slot_catalogo_simplificado(self, pdf, x, y, codigo, material_codigo, subtipo_codigo=None, 
                                            imagen_info=None, es_imagen=False, es_agregado_imagen=False, 
                                            es_agregado_codigo=False, item_agregado=None):
        """
        Dibuja un slot SIMPLIFICADO para catálogo:
        - Imagen: solo imagen + nombre del subtipo (en negritas, dentro del slot)
        - Código: TÍTULO = solo clave centrada horizontalmente
                  CÓDIGO DE BARRAS centrado, amplio horizontalmente, extendido hacia abajo
                  MEDIDA debajo del código de barras, centrada, con contorno negro
        - Marco del código de barras: color por medida, ajustado al código
        """
        x_centro = x + self.ancho_celda / 2
        
        color_fondo = self.cat.obtener_fondo_material(material_codigo, subtipo_codigo)
        color_borde = self.cat.obtener_borde_material(material_codigo, subtipo_codigo)
        
        pdf.setFillColorRGB(*color_fondo)
        pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
        
        # ============================================================
        # SLOT CON IMAGEN - solo imagen + nombre del subtipo
        # ============================================================
        if es_imagen and imagen_info:
            pdf.setFillColorRGB(1, 1, 1)
            pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
            
            try:
                if os.path.exists(imagen_info['ruta']):
                    margen_interno = 4
                    ancho_disponible = self.ancho_celda - (2 * margen_interno)
                    alto_disponible = self.alto_celda - (2 * margen_interno)
                    alto_imagen = alto_disponible * 0.82
                    y_imagen = y + margen_interno
                    
                    pdf.drawImage(
                        imagen_info['ruta'],
                        x + margen_interno,
                        y_imagen,
                        width=ancho_disponible,
                        height=alto_imagen,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    
                    if subtipo_codigo:
                        subtipo_nombre = self.cat.DIC_SUBCATEGORIA_MOSTRAR.get(subtipo_codigo, subtipo_codigo)
                        pdf.setFillColorRGB(0, 0, 0)
                        pdf.setFont('Helvetica-Bold', 10)
                        y_texto = y + self.alto_celda - 8
                        pdf.drawCentredString(x_centro, y_texto, subtipo_nombre[:15])
                    
                else:
                    pdf.setFillColorRGB(0.8, 0.1, 0.1)
                    pdf.setFont('Helvetica-Bold', 10)
                    pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "ERROR IMAGEN")
            except Exception as e:
                pdf.setFillColorRGB(0.8, 0.1, 0.1)
                pdf.setFont('Helvetica-Bold', 10)
                pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "ERROR IMAGEN")
        
        # ============================================================
        # SLOT CON IMAGEN AGREGADA - solo imagen + nombre del subtipo
        # ============================================================
        elif es_agregado_imagen and item_agregado:
            material_agregado = item_agregado.get('material', material_codigo)
            nombre_imagen = item_agregado.get('nombre_imagen', '')
            
            ruta_imagen = self.imgs.buscar_agregada(material_agregado, nombre_imagen)
            
            if ruta_imagen and os.path.exists(ruta_imagen):
                try:
                    pdf.setFillColorRGB(1, 1, 1)
                    pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
                    
                    margen_interno = 4
                    ancho_disponible = self.ancho_celda - (2 * margen_interno)
                    alto_disponible = self.alto_celda - (2 * margen_interno)
                    alto_imagen = alto_disponible * 0.82
                    y_imagen = y + margen_interno
                    
                    pdf.drawImage(
                        ruta_imagen,
                        x + margen_interno,
                        y_imagen,
                        width=ancho_disponible,
                        height=alto_imagen,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    
                    clave_mostrar = item_agregado.get('clave_mostrar', '')
                    if clave_mostrar:
                        pdf.setFillColorRGB(0, 0, 0)
                        pdf.setFont('Helvetica-Bold', 6)
                        y_texto = y + self.alto_celda - 8
                        pdf.drawCentredString(x_centro, y_texto, clave_mostrar[:18])
                        
                except Exception as e:
                    pdf.setFillColorRGB(0.8, 0.1, 0.1)
                    pdf.setFont('Helvetica-Bold', 10)
                    pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "ERROR IMAGEN")
            else:
                pdf.setFillColorRGB(0.6, 0.6, 0.6)
                pdf.setFont('Helvetica-Bold', 10)
                pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "SIN IMAGEN")
        
        # ============================================================
        # SLOT CON CÓDIGO AGREGADO (sin imagen)
        # ============================================================
        elif es_agregado_codigo and item_agregado:
            clave_mostrar = item_agregado.get('clave_mostrar', '')
            codigo_venta = item_agregado.get('codigo_barras_venta', '')
            
            color_medida = [0.95, 0.20, 0.20]
            if codigo_venta and len(codigo_venta) > 0:
                ultimo_caracter = codigo_venta[-1].upper()
                if ultimo_caracter in '0123456789ABCDEF':
                    color_medida = obtener_color_por_medida(ultimo_caracter)
            
            if clave_mostrar:
                y_titulo = y + self.alto_celda - 6
                if ' - ' in clave_mostrar:
                    clave = clave_mostrar.split(' - ')[0]
                else:
                    clave = clave_mostrar
                
                pdf.setFont('Helvetica-Bold', 8)
                pdf.setFillColorRGB(0, 0, 0)
                clave_mostrar_final = clave
                while pdf.stringWidth(clave_mostrar_final, 'Helvetica-Bold', 8) > self.ancho_celda - 6 and len(clave_mostrar_final) > 3:
                    clave_mostrar_final = clave_mostrar_final[:-1]
                pdf.drawCentredString(x_centro, y_titulo, clave_mostrar_final)
            
            if codigo_venta:
                ruta_img = self.bc.generar_codigo_barras_personalizado(codigo_venta)
                if ruta_img and os.path.exists(ruta_img):
                    try:
                        from reportlab.lib.utils import ImageReader
                        img = ImageReader(ruta_img)
                        img_width, img_height = img.getSize()
                        
                        margen_horizontal = 4
                        ancho_disponible = self.ancho_celda - (2 * margen_horizontal)
                        
                        margen_vertical_sup = 16
                        margen_vertical_inf = 18
                        alto_disponible = self.alto_celda - margen_vertical_sup - margen_vertical_inf
                        
                        escala_ancho = ancho_disponible / img_width
                        escala_alto = alto_disponible / img_height
                        escala = min(escala_ancho, escala_alto)
                        
                        ancho_barras = img_width * escala
                        alto_barras = img_height * escala
                        
                        x_barras = x + (self.ancho_celda - ancho_barras) / 2
                        y_barras = y + self.alto_celda - margen_vertical_sup - alto_barras
                        
                        pdf.drawImage(
                            ruta_img,
                            x_barras,
                            y_barras,
                            width=ancho_barras,
                            height=alto_barras,
                            preserveAspectRatio=True,
                            mask='auto'
                        )
                        
                        pdf.setStrokeColorRGB(*color_medida)
                        pdf.setLineWidth(2.0)
                        pdf.rect(x_barras - 1, y_barras - 1,
                                ancho_barras + 2, alto_barras + 2)
                        
                        espacio_disponible = (y_barras - 1) - y
                        
                        if espacio_disponible > 6:
                            y_medida = y + (espacio_disponible / 2) - 4
                            
                            if ' - ' in clave_mostrar:
                                medida_texto = ' - '.join(clave_mostrar.split(' - ')[1:])
                            else:
                                medida_texto = ""
                            
                            if medida_texto:
                                font_medida = 9
                                pdf.setFont('Helvetica-Bold', font_medida)
                                texto_mostrar = medida_texto
                                while pdf.stringWidth(texto_mostrar, 'Helvetica-Bold', font_medida) > self.ancho_celda - 6 and len(texto_mostrar) > 2:
                                    texto_mostrar = texto_mostrar[:-1]
                                
                                # Medida con contorno negro
                                dibujar_texto_con_contorno_negro(
                                    pdf,
                                    x_centro,
                                    y_medida,
                                    texto_mostrar,
                                    color_medida,
                                    font_name='Helvetica-Bold',
                                    font_size=font_medida,
                                    usar_centro=True
                                )
                    except:
                        pass
        
        # ============================================================
        # SLOT VACÍO
        # ============================================================
        elif codigo is None:
            pdf.setFillColorRGB(1, 1, 1)
            pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
            self.dibujar_cuadricula_slot_vacio(pdf, x, y, material_codigo)
        
        # ============================================================
        # SLOT CON CÓDIGO NORMAL - VERSIÓN SIMPLIFICADA CORREGIDA
        # ============================================================
        else:
            clave_inventario, medida, medida_codigo = self.obtener_clave_inventario_y_medida(codigo)
            
            color_medida = obtener_color_por_medida(medida_codigo)
            
            # TÍTULO: SOLO LA CLAVE, CENTRADA HORIZONTALMENTE
            y_titulo = y + self.alto_celda - 6
            
            font_clave = 8
            pdf.setFont('Helvetica-Bold', font_clave)
            pdf.setFillColorRGB(0, 0, 0)
            
            clave_mostrar = clave_inventario
            while pdf.stringWidth(clave_mostrar, 'Helvetica-Bold', font_clave) > self.ancho_celda - 6 and len(clave_mostrar) > 3:
                clave_mostrar = clave_mostrar[:-1]
            
            pdf.drawCentredString(x_centro, y_titulo, clave_mostrar)
            
            # CÓDIGO DE BARRAS CON MARCO AJUSTADO
            codigo_con_prefijo = self.cat.obtener_codigo_numerico_con_prefijo(codigo)
            
            ruta_img = self.bc.generar_codigo_barras_con_texto(codigo_con_prefijo)
            if ruta_img and os.path.exists(ruta_img):
                try:
                    from reportlab.lib.utils import ImageReader
                    img = ImageReader(ruta_img)
                    img_width, img_height = img.getSize()
                    
                    margen_horizontal = 4
                    ancho_disponible = self.ancho_celda - (2 * margen_horizontal)
                    
                    margen_vertical_sup = 16
                    margen_vertical_inf = 18
                    alto_disponible = self.alto_celda - margen_vertical_sup - margen_vertical_inf
                    
                    escala_ancho = ancho_disponible / img_width
                    escala_alto = alto_disponible / img_height
                    escala = min(escala_ancho, escala_alto)
                    
                    ancho_barras = img_width * escala
                    alto_barras = img_height * escala
                    
                    x_barras = x + (self.ancho_celda - ancho_barras) / 2
                    y_barras = y + self.alto_celda - margen_vertical_sup - alto_barras
                    
                    pdf.drawImage(
                        ruta_img,
                        x_barras,
                        y_barras,
                        width=ancho_barras,
                        height=alto_barras,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    
                    pdf.setStrokeColorRGB(*color_medida)
                    pdf.setLineWidth(2.0)
                    pdf.rect(x_barras - 1, y_barras - 1,
                            ancho_barras + 2, alto_barras + 2)
                    
                    espacio_disponible = (y_barras - 1) - y
                    
                    if espacio_disponible > 6:
                        y_medida = y + (espacio_disponible / 2) - 4
                        
                        font_medida = 12
                        pdf.setFont('Helvetica-Bold', font_medida)
                        
                        medida_mostrar = medida
                        while pdf.stringWidth(medida_mostrar, 'Helvetica-Bold', font_medida) > self.ancho_celda - 6 and len(medida_mostrar) > 2:
                            medida_mostrar = medida_mostrar[:-1]
                        
                        # Medida con contorno negro
                        dibujar_texto_con_contorno_negro(
                            pdf,
                            x_centro,
                            y_medida,
                            medida_mostrar,
                            color_medida,
                            font_name='Helvetica-Bold',
                            font_size=font_medida,
                            usar_centro=True
                        )
                except Exception as e:
                    pass
        
        pdf.setStrokeColorRGB(*color_borde)
        pdf.setLineWidth(0.4)
        pdf.rect(x, y, self.ancho_celda, self.alto_celda)

    def organizar_lista_con_imagenes(self, lista_codigos, imagenes_info):
        if not lista_codigos:
            return []
        
        lista_organizada = []
        posicion_en_fila = 0
        subtipo_anterior = None
        material_actual = None
        agregados_insertados = {}
        
        for codigo in lista_codigos:
            material_actual = codigo[0]
            subtipo_actual = codigo[1:3]
            
            if subtipo_actual != subtipo_anterior:
                if subtipo_anterior is not None:
                    key = (material_actual, subtipo_anterior)
                    agregados_a_insertar = self.codigos_agregados_por_material_subtipo.get(key, [])
                    for agregado in agregados_a_insertar:
                        if agregado not in agregados_insertados.get(key, []):
                            lista_organizada.append(('AGREGADO_IMAGEN', agregado))
                            posicion_en_fila += 1
                            if posicion_en_fila >= self.codigos_por_fila:
                                posicion_en_fila = 0
                            lista_organizada.append(('AGREGADO_CODIGO', agregado))
                            posicion_en_fila += 1
                            if posicion_en_fila >= self.codigos_por_fila:
                                posicion_en_fila = 0
                            if key not in agregados_insertados:
                                agregados_insertados[key] = []
                            agregados_insertados[key].append(agregado)
                
                if posicion_en_fila != 0:
                    slots_restantes = self.codigos_por_fila - posicion_en_fila
                    for _ in range(slots_restantes):
                        lista_organizada.append(('VACIO', None))
                    posicion_en_fila = 0
                
                imagen_info = imagenes_info.get(subtipo_actual)
                if imagen_info:
                    lista_organizada.append(('IMAGEN', imagen_info, subtipo_actual))
                else:
                    lista_organizada.append(('VACIO', None))
                posicion_en_fila += 1
                
                subtipo_anterior = subtipo_actual
            
            lista_organizada.append(('CODIGO', codigo))
            posicion_en_fila += 1
            
            if posicion_en_fila >= self.codigos_por_fila:
                posicion_en_fila = 0
        
        if subtipo_anterior is not None and material_actual is not None:
            key = (material_actual, subtipo_anterior)
            agregados_a_insertar = self.codigos_agregados_por_material_subtipo.get(key, [])
            for agregado in agregados_a_insertar:
                if agregado not in agregados_insertados.get(key, []):
                    lista_organizada.append(('AGREGADO_IMAGEN', agregado))
                    posicion_en_fila += 1
                    if posicion_en_fila >= self.codigos_por_fila:
                        posicion_en_fila = 0
                    lista_organizada.append(('AGREGADO_CODIGO', agregado))
                    posicion_en_fila += 1
                    if posicion_en_fila >= self.codigos_por_fila:
                        posicion_en_fila = 0
        
        return lista_organizada

    def generar_pdf(self, codigos):
        if not codigos:
            return False

        codigos_por_material = defaultdict(list)
        for codigo in codigos:
            codigos_por_material[codigo[0]].append(codigo)

        paginas_totales = 0
        for material_key, lista in codigos_por_material.items():
            subtipos_unicos = set(c[1:3] for c in lista)
            total_slots = len(lista) + len(subtipos_unicos)
            for subtipo in subtipos_unicos:
                key = (material_key, subtipo)
                agregados = self.codigos_agregados_por_material_subtipo.get(key, [])
                total_slots += len(agregados) * 2
            slots_por_pagina = self.codigos_por_fila * self.codigos_por_columna
            paginas_material = (total_slots + slots_por_pagina - 1) // slots_por_pagina
            paginas_totales += paginas_material

        self._log(f"Páginas estimadas: {paginas_totales}")

        pdf = canvas.Canvas(self.archivo_salida, pagesize=self.tamano_pagina)
        
        pagina_actual = 1
        codigos_procesados = 0
        total_codigos = len(codigos)

        materiales_items = sorted(codigos_por_material.items())
        total_materiales = len(materiales_items)

        for material_idx, (material_key, lista_material) in enumerate(materiales_items):
            titulo_pagina = self.cat.obtener_titulo_pagina(material_key)
            self._log(f"Procesando {titulo_pagina} ({len(lista_material)} códigos)...")

            lista_ordenada = self.cat.ordenar_codigos_por_subtipo_personalizado(lista_material)
            
            imagenes_info = {}
            for subtipo in set(c[1:3] for c in lista_ordenada):
                imagen_info = self.imgs.obtener(material_key, subtipo)
                if imagen_info:
                    imagenes_info[subtipo] = imagen_info
            
            lista_organizada = self.organizar_lista_con_imagenes(lista_ordenada, imagenes_info)

            total_slots = len(lista_organizada)
            slots_por_pagina = self.codigos_por_fila * self.codigos_por_columna
            
            for i in range(0, total_slots, slots_por_pagina):
                self._verificar_cancelado()
                pagina_slots = lista_organizada[i:i+slots_por_pagina]
                while len(pagina_slots) < slots_por_pagina:
                    pagina_slots.append(('VACIO', None))

                self.dibujar_encabezado_simplificado(pdf, pagina_actual, paginas_totales, material_key)

                slot_idx = 0
                for fila in range(self.codigos_por_columna):
                    for col in range(self.codigos_por_fila):
                        x = self.margen_izquierdo + col * self.ancho_celda
                        y = self.alto_pagina - self.margen_superior - (fila + 1) * self.alto_celda

                        if slot_idx >= len(pagina_slots):
                            self.dibujar_slot_catalogo_simplificado(pdf, x, y, None, material_key)
                            slot_idx += 1
                            continue

                        tipo = pagina_slots[slot_idx][0]
                        contenido = pagina_slots[slot_idx][1]
                        subtipo = pagina_slots[slot_idx][2] if len(pagina_slots[slot_idx]) > 2 else None

                        if tipo == 'CODIGO':
                            codigo = contenido
                            self.dibujar_slot_catalogo_simplificado(pdf, x, y, codigo, material_key, codigo[1:3])
                            codigos_procesados += 1
                        
                        elif tipo == 'IMAGEN':
                            imagen_info = contenido
                            self.dibujar_slot_catalogo_simplificado(pdf, x, y, None, material_key, 
                                            subtipo_codigo=subtipo,
                                            imagen_info=imagen_info, 
                                            es_imagen=True)
                        
                        elif tipo == 'AGREGADO_IMAGEN':
                            item_agregado = contenido
                            self.dibujar_slot_catalogo_simplificado(pdf, x, y, None, material_key,
                                            es_agregado_imagen=True,
                                            item_agregado=item_agregado)
                        
                        elif tipo == 'AGREGADO_CODIGO':
                            item_agregado = contenido
                            self.dibujar_slot_catalogo_simplificado(pdf, x, y, None, material_key,
                                            es_agregado_codigo=True,
                                            item_agregado=item_agregado)
                        
                        else:
                            self.dibujar_slot_catalogo_simplificado(pdf, x, y, None, material_key)

                        slot_idx += 1

                self.dibujar_pie_pagina_simplificado(pdf, pagina_actual, codigos_procesados,
                                      total_codigos, material_key)

                porcentaje = (codigos_procesados / total_codigos) * 100 if total_codigos > 0 else 0
                self._progreso(codigos_procesados, total_codigos)

                quedan_slots = (i + slots_por_pagina < total_slots)
                quedan_materiales = (material_idx < total_materiales - 1)

                if quedan_slots or quedan_materiales:
                    pagina_actual += 1
                    pdf.showPage()

        pdf.save()
        self.bc.limpiar_temp_files()

        return True
