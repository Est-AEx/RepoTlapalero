"""Lista de precios (6 x 12 por página), con precios impresos o solo el símbolo $ para escribirlos a mano.

Los métodos de dibujo provienen del prototipo (BarCodeProyect/catfast.py, clase GeneradorListaPrecios); se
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


class GeneradorListaPrecios(GeneradorBase):
    """Lista de precios (6 x 12 por página), con precios impresos o solo el símbolo $ para escribirlos a mano."""

    def __init__(self, catalogo, barcodes, imagenes, archivo_salida="catalogoPrecios.pdf", **kw):
        super().__init__(catalogo, barcodes, imagenes, archivo_salida, columnas=6, filas=12, **kw)

    def dibujar_encabezado_lista_precios(self, pdf, pagina_actual, total_paginas, material_codigo):
        titulo_pagina = self.cat.obtener_titulo_pagina(material_codigo)
        
        fondo_encabezado = self.cat.obtener_fondo_material(material_codigo)
        color_encabezado = self.cat.obtener_encabezado_material(material_codigo)
        color_texto = self.cat.obtener_texto_material(material_codigo)
        color_linea = self.cat.obtener_barra_material(material_codigo)
        color_titulo = self.cat.obtener_titulo_material(material_codigo)
        color_borde = self.cat.obtener_borde_material(material_codigo)
        
        pdf.setFillColorRGB(*fondo_encabezado)
        pdf.rect(0, self.alto_pagina - 55, self.ancho_pagina, 55, fill=1, stroke=0)
        
        pdf.setFillColorRGB(*color_titulo)
        pdf.setFont('Helvetica-Bold', 16)
        pdf.drawCentredString(self.ancho_pagina/2, self.alto_pagina - 30, titulo_pagina)
        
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

    def dibujar_pie_pagina_lista_precios(self, pdf, pagina_actual, procesados, total_codigos, material_codigo):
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
            color_oscuro = (
                min(color_base[0] * 0.6, 0.4),
                min(color_base[1] * 0.6, 0.4),
                min(color_base[2] * 0.6, 0.4)
            )
            
            pdf.setStrokeColorRGB(*color_oscuro)
            pdf.setLineWidth(0.4)
            
            celdas_x = 3
            celdas_y = 3
            margen_interno = 3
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

    def dibujar_slot_lista_precios(self, pdf, x, y, codigo, material_codigo, subtipo_codigo=None, 
                                   imagen_info=None, es_imagen=False, es_agregado_imagen=False, 
                                   es_agregado_codigo=False, item_agregado=None):
        """
        Dibuja un slot para la lista de precios con colores por medida
        """
        x_centro = x + self.ancho_celda / 2
        color_fondo = self.cat.obtener_fondo_material(material_codigo, subtipo_codigo)
        color_texto = self.cat.obtener_texto_material(material_codigo, subtipo_codigo)
        color_borde = self.cat.obtener_borde_material(material_codigo, subtipo_codigo)
        
        pdf.setFillColorRGB(*color_fondo)
        pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
        
        if es_imagen and imagen_info:
            pdf.setFillColorRGB(1, 1, 1)
            pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
            
            try:
                if os.path.exists(imagen_info['ruta']):
                    margen_interno = 2
                    ancho_disponible = self.ancho_celda - (2 * margen_interno)
                    alto_disponible = self.alto_celda - (2 * margen_interno)
                    alto_imagen = alto_disponible * 0.60
                    y_imagen = y + margen_interno + (alto_disponible * 0.05)
                    
                    pdf.drawImage(
                        imagen_info['ruta'],
                        x + margen_interno,
                        y_imagen,
                        width=ancho_disponible,
                        height=alto_imagen,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    
                    subtipo_nombre = self.cat.obtener_nombre_subcategoria_especial(material_codigo, subtipo_codigo)
                    pdf.setFillColorRGB(0, 0, 0)
                    pdf.setFont('Helvetica-Bold', 8)
                    pdf.drawCentredString(x_centro, y + alto_disponible * 0.88, subtipo_nombre[:15])
                    
                    pdf.setFillColorRGB(0, 0, 0)
                    pdf.setFont('Helvetica', 5)
                    pdf.drawCentredString(x_centro, y + margen_interno + 3, f"SUB: {subtipo_codigo}")
                    
                else:
                    pdf.setFillColorRGB(0.8, 0.1, 0.1)
                    pdf.setFont('Helvetica-Bold', 10)
                    pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "ERROR IMAGEN")
            except Exception as e:
                pdf.setFillColorRGB(0.8, 0.1, 0.1)
                pdf.setFont('Helvetica-Bold', 10)
                pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "ERROR IMAGEN")
        
        elif es_agregado_imagen and item_agregado:
            material_agregado = item_agregado.get('material', material_codigo)
            nombre_imagen = item_agregado.get('nombre_imagen', '')
            
            ruta_imagen = self.imgs.buscar_agregada(material_agregado, nombre_imagen)
            
            if ruta_imagen and os.path.exists(ruta_imagen):
                try:
                    pdf.setFillColorRGB(1, 1, 1)
                    pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
                    
                    margen_interno = 2
                    ancho_disponible = self.ancho_celda - (2 * margen_interno)
                    alto_disponible = self.alto_celda - (2 * margen_interno)
                    alto_imagen = alto_disponible * 0.60
                    y_imagen = y + margen_interno + (alto_disponible * 0.05)
                    
                    pdf.drawImage(
                        ruta_imagen,
                        x + margen_interno,
                        y_imagen,
                        width=ancho_disponible,
                        height=alto_imagen,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    
                    texto_imagen = item_agregado.get('texto_imagen', '')
                    if texto_imagen:
                        pdf.setFillColorRGB(1, 0, 0)
                        pdf.setFont('Helvetica-Bold', 14)
                        x_texto = x + self.ancho_celda * 0.85
                        y_texto = y + self.alto_celda * 0.60
                        pdf.drawRightString(x_texto, y_texto, texto_imagen)
                    
                    clave_mostrar = item_agregado.get('clave_mostrar', '')
                    if clave_mostrar:
                        pdf.setFillColorRGB(0, 0, 0)
                        pdf.setFont('Helvetica-Bold', 8)
                        pdf.drawCentredString(x_centro, y + self.alto_celda * 0.80, clave_mostrar[:20])
                        
                except Exception as e:
                    pdf.setFillColorRGB(0.8, 0.1, 0.1)
                    pdf.setFont('Helvetica-Bold', 10)
                    pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "ERROR IMAGEN")
            else:
                pdf.setFillColorRGB(0.6, 0.6, 0.6)
                pdf.setFont('Helvetica-Bold', 10)
                pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "SIN IMAGEN")
        
        elif es_agregado_codigo and item_agregado:
            clave_mostrar = item_agregado.get('clave_mostrar', '')
            descripcion = item_agregado.get('descripcion', '')
            codigo_venta = item_agregado.get('codigo_barras_venta', '')
            
            pdf.setFillColorRGB(0, 0, 0)
            pdf.setFont('Helvetica-Bold', 7)
            if clave_mostrar:
                pdf.drawCentredString(x_centro, y + self.alto_celda * 0.80, clave_mostrar[:20])
            
            if descripcion:
                pdf.setFillColorRGB(0, 0, 0)
                pdf.setFont('Helvetica', 6)
                pdf.drawCentredString(x_centro, y + self.alto_celda * 0.20, descripcion[:25])
            
            if codigo_venta:
                color_medida = obtener_color_por_medida(codigo_venta[-1].upper() if codigo_venta[-1].upper() in '0123456789ABCDEF' else '0')
                pdf.setFillColorRGB(*color_medida)
                pdf.setFont('Helvetica-Bold', 9)
                pdf.drawCentredString(x_centro, y + self.alto_celda * 0.50, codigo_venta)
        
        elif codigo is None:
            pdf.setFillColorRGB(1, 1, 1)
            pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
            self.dibujar_cuadricula_slot_vacio(pdf, x, y, material_codigo)
        
        else:
            medida_codigo = codigo[3]
            medida_legible = self.cat.obtener_medida_legible(material_codigo, medida_codigo)
            if medida_legible.startswith('M') and len(medida_legible) > 1:
                texto_medida = medida_legible[1:]
            else:
                texto_medida = medida_legible
            if len(texto_medida) > 8:
                texto_medida = texto_medida[:8]
            
            precio = self.cat.obtener_precio(codigo)
            clave_registro = self.cat.generar_clave_registro(codigo)
            color_medida = obtener_color_por_medida(medida_codigo)
            
            # MEDIDA CON CONTORNO NEGRO
            dibujar_texto_con_contorno_negro(
                pdf,
                x_centro,
                y + self.alto_celda * 0.82,
                texto_medida,
                color_medida,
                font_name='Helvetica-Bold',
                font_size=15,
                usar_centro=True
            )
            
            if self.mostrar_precios:
                if precio > 0:
                    texto_precio = f"${precio:.2f}"
                else:
                    texto_precio = "$0.00"
                
                if len(texto_precio) <= 5:
                    font_size = 12
                elif len(texto_precio) <= 7:
                    font_size = 11
                elif len(texto_precio) <= 9:
                    font_size = 10
                else:
                    font_size = 9
                
                pdf.setFont('Helvetica-Bold', font_size)
                ancho_texto = pdf.stringWidth(texto_precio, 'Helvetica-Bold', font_size)
                
                padding_h = 6
                padding_v = 4
                ancho_marco = ancho_texto + padding_h * 2
                alto_marco = font_size + padding_v * 2
                
                x_marco = x_centro - ancho_marco / 2
                y_marco = y + (self.alto_celda / 2) - (alto_marco / 2)
                
                if x_marco < x + 2:
                    x_marco = x + 2
                if x_marco + ancho_marco > x + self.ancho_celda - 2:
                    x_marco = x + self.ancho_celda - ancho_marco - 2
                if y_marco < y + 2:
                    y_marco = y + 2
                if y_marco + alto_marco > y + self.alto_celda - 2:
                    y_marco = y + self.alto_celda - alto_marco - 2
                
                pdf.setStrokeColorRGB(*color_medida)
                pdf.setLineWidth(1.8)
                pdf.rect(x_marco, y_marco, ancho_marco, alto_marco, fill=0, stroke=1)
                
                pdf.setFillColorRGB(*color_medida)
                pdf.setFont('Helvetica-Bold', font_size)
                ancho_dolar = pdf.stringWidth("$", 'Helvetica-Bold', font_size)
                x_dolar = x_marco + padding_h
                y_dolar = y_marco + alto_marco/2 - font_size/3
                pdf.drawString(x_dolar, y_dolar, "$")
                
                pdf.setFillColorRGB(0, 0, 0)
                pdf.setFont('Helvetica-Bold', font_size)
                texto_numeros = texto_precio[1:] if len(texto_precio) > 1 else ""
                if texto_numeros:
                    x_numeros = x_dolar + ancho_dolar + 1
                    pdf.drawString(x_numeros, y_dolar, texto_numeros)
                
            else:
                texto_referencia = "$0000"
                font_size = 12
                
                pdf.setFont('Helvetica-Bold', font_size)
                ancho_referencia = pdf.stringWidth(texto_referencia, 'Helvetica-Bold', font_size)
                
                padding_h = 6
                padding_v = 4
                ancho_marco = ancho_referencia + padding_h * 2
                alto_marco = font_size + padding_v * 2
                
                x_marco = x_centro - ancho_marco / 2
                y_marco = y + (self.alto_celda / 2) - (alto_marco / 2)
                
                if x_marco < x + 2:
                    x_marco = x + 2
                if x_marco + ancho_marco > x + self.ancho_celda - 2:
                    x_marco = x + self.ancho_celda - ancho_marco - 2
                if y_marco < y + 2:
                    y_marco = y + 2
                if y_marco + alto_marco > y + self.alto_celda - 2:
                    y_marco = y + self.alto_celda - alto_marco - 2
                
                pdf.setStrokeColorRGB(*color_medida)
                pdf.setLineWidth(1.8)
                pdf.rect(x_marco, y_marco, ancho_marco, alto_marco, fill=0, stroke=1)
                
                pdf.setFillColorRGB(*color_medida)
                pdf.setFont('Helvetica-Bold', font_size)
                pdf.drawString(x_marco + 3, y_marco + alto_marco/2 - font_size/3, "$")
            
            pdf.setFillColorRGB(0.3, 0.3, 0.3)
            pdf.setFont('Helvetica', 5)
            pdf.drawCentredString(x_centro, y + self.alto_celda * 0.06, clave_registro[:15] if clave_registro else "")
        
        color_borde_oscuro = (
            min(color_borde[0] * 0.5, 0.3),
            min(color_borde[1] * 0.5, 0.3),
            min(color_borde[2] * 0.5, 0.3)
        )
        pdf.setStrokeColorRGB(*color_borde_oscuro)
        pdf.setLineWidth(0.5)
        pdf.rect(x, y, self.ancho_celda, self.alto_celda)

    def organizar_lista_con_imagenes(self, lista_codigos, imagenes_info):
        if not lista_codigos:
            return []
        
        lista_organizada = []
        posicion_en_fila = 0
        subtipo_anterior = None
        material_actual = None
        
        for codigo in lista_codigos:
            material_actual = codigo[0]
            subtipo_actual = codigo[1:3]
            
            if subtipo_actual != subtipo_anterior or posicion_en_fila == 0:
                if posicion_en_fila != 0 and subtipo_actual != subtipo_anterior:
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
        
        if posicion_en_fila != 0:
            slots_restantes = self.codigos_por_fila - posicion_en_fila
            for _ in range(slots_restantes):
                lista_organizada.append(('VACIO', None))
        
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
            slots_por_fila = self.codigos_por_fila
            if total_slots % slots_por_fila != 0:
                total_slots += slots_por_fila - (total_slots % slots_por_fila)
            paginas_material = (total_slots + (slots_por_fila * self.codigos_por_columna) - 1) // (slots_por_fila * self.codigos_por_columna)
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

                self.dibujar_encabezado_lista_precios(pdf, pagina_actual, paginas_totales, material_key)

                slot_idx = 0
                for fila in range(self.codigos_por_columna):
                    for col in range(self.codigos_por_fila):
                        x = self.margen_izquierdo + col * self.ancho_celda
                        y = self.alto_pagina - self.margen_superior - (fila + 1) * self.alto_celda

                        if slot_idx >= len(pagina_slots):
                            self.dibujar_slot_lista_precios(pdf, x, y, None, material_key)
                            slot_idx += 1
                            continue

                        tipo = pagina_slots[slot_idx][0]
                        contenido = pagina_slots[slot_idx][1]
                        subtipo = pagina_slots[slot_idx][2] if len(pagina_slots[slot_idx]) > 2 else None

                        if tipo == 'CODIGO':
                            codigo = contenido
                            self.dibujar_slot_lista_precios(pdf, x, y, codigo, material_key, codigo[1:3])
                            codigos_procesados += 1
                        
                        elif tipo == 'IMAGEN':
                            imagen_info = contenido
                            self.dibujar_slot_lista_precios(pdf, x, y, None, material_key, 
                                                          subtipo_codigo=subtipo,
                                                          imagen_info=imagen_info, 
                                                          es_imagen=True)
                        
                        else:
                            self.dibujar_slot_lista_precios(pdf, x, y, None, material_key)

                        slot_idx += 1

                self.dibujar_pie_pagina_lista_precios(pdf, pagina_actual, codigos_procesados,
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
