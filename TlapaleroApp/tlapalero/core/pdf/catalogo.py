"""Catálogo con código de barras de inventario y de venta, fotos y precio (3 x 6 por página).

Los métodos de dibujo provienen del prototipo (BarCodeProyect/catfast.py, clase GeneradorCatalogo); se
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


class GeneradorCatalogo(GeneradorBase):
    """Catálogo con código de barras de inventario y de venta, fotos y precio (3 x 6 por página)."""

    def __init__(self, catalogo, barcodes, imagenes, archivo_salida="catalogo.pdf", **kw):
        super().__init__(catalogo, barcodes, imagenes, archivo_salida,
                         columnas=catalogo.CODIGOS_POR_FILA, filas=catalogo.CODIGOS_POR_COLUMNA, **kw)

    def dibujar_rectangulo_precio(self, pdf, x, y, precio, codigo, mostrar_precio=True):
        try:
            if mostrar_precio:
                texto_precio = f"${precio:.2f}" if precio > 0 else "$0.00"
                if len(texto_precio) <= 5:
                    font_size = 11
                elif len(texto_precio) <= 7:
                    font_size = 10
                elif len(texto_precio) <= 9:
                    font_size = 9
                else:
                    font_size = 8
                
                pdf.setFont('Helvetica-Bold', font_size)
                ancho_texto = pdf.stringWidth(texto_precio, 'Helvetica-Bold', font_size)
                
                padding_horizontal = 6
                padding_vertical = 4
                ancho_precio = int(ancho_texto + padding_horizontal * 2 + 2)
                alto_precio = int(font_size + padding_vertical * 2 + 2)
                
                y_codigo2 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo2', 0.25)
                y_precio = y_codigo2 - (alto_precio / 2)
                
                if y_precio < y + 2:
                    y_precio = y + 2
                if y_precio + alto_precio > y + self.alto_celda - 2:
                    y_precio = y + self.alto_celda - alto_precio - 2
                
                x_precio = x + self.ancho_celda - ancho_precio - 4
                
                pdf.setFillColorRGB(0.96, 0.94, 0.82)
                medida_codigo = codigo[3] if len(codigo) >= 4 else '0'
                color_medida = obtener_color_por_medida(medida_codigo)
                pdf.setStrokeColorRGB(*color_medida)
                pdf.setLineWidth(1.0)
                pdf.rect(x_precio, y_precio, ancho_precio, alto_precio, fill=1, stroke=1)
                
                # Precio con contorno negro
                dibujar_texto_con_contorno_negro(
                    pdf,
                    x_precio + ancho_precio/2,
                    y_precio + alto_precio/2 - 3,
                    texto_precio,
                    color_medida,
                    font_name='Helvetica-Bold',
                    font_size=font_size,
                    usar_centro=True
                )
                
            else:
                texto_referencia = "$0000"
                font_size = 11
                
                pdf.setFont('Helvetica-Bold', font_size)
                ancho_referencia = pdf.stringWidth(texto_referencia, 'Helvetica-Bold', font_size)
                
                padding_horizontal = 6
                padding_vertical = 4
                ancho_precio = int(ancho_referencia + padding_horizontal * 2 + 2)
                alto_precio = int(font_size + padding_vertical * 2 + 2)
                
                y_codigo2 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo2', 0.25)
                y_precio = y_codigo2 - (alto_precio / 2)
                
                if y_precio < y + 2:
                    y_precio = y + 2
                if y_precio + alto_precio > y + self.alto_celda - 2:
                    y_precio = y + self.alto_celda - alto_precio - 2
                
                x_precio = x + self.ancho_celda - ancho_precio - 4
                
                medida_codigo = codigo[3] if len(codigo) >= 4 else '0'
                color_medida = obtener_color_por_medida(medida_codigo)
                
                pdf.setFillColorRGB(0.96, 0.94, 0.82)
                pdf.setStrokeColorRGB(*color_medida)
                pdf.setLineWidth(1.0)
                pdf.rect(x_precio, y_precio, ancho_precio, alto_precio, fill=1, stroke=1)
                
                pdf.setFillColorRGB(*color_medida)
                pdf.setFont('Helvetica-Bold', font_size)
                pdf.drawString(x_precio + 3, y_precio + alto_precio/2 - font_size/3, "$")
            
        except Exception as e:
            try:
                if mostrar_precio:
                    texto = f"${precio:.2f}" if precio > 0 else "$0.00"
                    font_size = 10
                    ancho_precio = 40
                    alto_precio = 20
                    y_codigo2 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo2', 0.25)
                    y_precio = y_codigo2 - (alto_precio / 2)
                    x_precio = x + self.ancho_celda - ancho_precio - 4
                    
                    medida_codigo = codigo[3] if len(codigo) >= 4 else '0'
                    color_medida = obtener_color_por_medida(medida_codigo)
                    
                    pdf.setFillColorRGB(0.96, 0.94, 0.82)
                    pdf.setStrokeColorRGB(*color_medida)
                    pdf.setLineWidth(1.0)
                    pdf.rect(x_precio, y_precio, ancho_precio, alto_precio, fill=1, stroke=1)
                    
                    dibujar_texto_con_contorno_negro(
                        pdf,
                        x_precio + ancho_precio/2,
                        y_precio + alto_precio/2 - 3,
                        texto,
                        color_medida,
                        font_name='Helvetica-Bold',
                        font_size=font_size,
                        usar_centro=True
                    )
                else:
                    texto = "$"
                    font_size = 11
                    ancho_precio = 40
                    alto_precio = 20
                    y_codigo2 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo2', 0.25)
                    y_precio = y_codigo2 - (alto_precio / 2)
                    x_precio = x + self.ancho_celda - ancho_precio - 4
                    
                    medida_codigo = codigo[3] if len(codigo) >= 4 else '0'
                    color_medida = obtener_color_por_medida(medida_codigo)
                    
                    pdf.setFillColorRGB(0.96, 0.94, 0.82)
                    pdf.setStrokeColorRGB(*color_medida)
                    pdf.setLineWidth(1.0)
                    pdf.rect(x_precio, y_precio, ancho_precio, alto_precio, fill=1, stroke=1)
                    
                    pdf.setFillColorRGB(*color_medida)
                    pdf.setFont('Helvetica-Bold', font_size)
                    pdf.drawString(x_precio + 3, y_precio + alto_precio/2 - font_size/3, "$")
            except:
                pass

    def dibujar_rectangulo_codigo(self, pdf, x, y, codigo, material_codigo, color_texto, color_borde):
        try:
            pdf.setFont('Helvetica-Bold', 9)
            ancho_texto = pdf.stringWidth(codigo, 'Helvetica-Bold', 9)
            
            padding_horizontal = 4
            padding_vertical = 2
            ancho_codigo_rect = int(ancho_texto + padding_horizontal * 2 + 2)
            alto_codigo_rect = int(9 + padding_vertical * 2 + 2)
            
            y_codigo2 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo2', 0.25)
            y_codigo = y_codigo2 - (alto_codigo_rect / 2)
            
            if y_codigo < y + 2:
                y_codigo = y + 2
            if y_codigo + alto_codigo_rect > y + self.alto_celda - 2:
                y_codigo = y + self.alto_celda - alto_codigo_rect - 2
            
            x_codigo = x + 4
            
            medida_codigo = codigo[3] if len(codigo) >= 4 else '0'
            color_medida = obtener_color_por_medida(medida_codigo)
            
            pdf.setFillColorRGB(1, 1, 1)
            pdf.setStrokeColorRGB(*color_medida)
            pdf.setLineWidth(1.0)
            pdf.rect(x_codigo, y_codigo, ancho_codigo_rect, alto_codigo_rect, fill=1, stroke=1)
            
            pdf.setFillColorRGB(*color_texto)
            pdf.setFont('Helvetica-Bold', 9)
            pdf.drawCentredString(x_codigo + ancho_codigo_rect/2, 
                                 y_codigo + alto_codigo_rect/2 - 3, codigo)
            
        except Exception as e:
            try:
                ancho_codigo_rect = 35
                alto_codigo_rect = 16
                y_codigo2 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo2', 0.25)
                y_codigo = y_codigo2 - (alto_codigo_rect / 2)
                x_codigo = x + 4
                
                medida_codigo = codigo[3] if len(codigo) >= 4 else '0'
                color_medida = obtener_color_por_medida(medida_codigo)
                
                pdf.setFillColorRGB(1, 1, 1)
                pdf.setStrokeColorRGB(*color_medida)
                pdf.setLineWidth(1.0)
                pdf.rect(x_codigo, y_codigo, ancho_codigo_rect, alto_codigo_rect, fill=1, stroke=1)
                
                pdf.setFillColorRGB(*color_texto)
                pdf.setFont('Helvetica-Bold', 9)
                pdf.drawCentredString(x_codigo + ancho_codigo_rect/2, 
                                     y_codigo + alto_codigo_rect/2 - 3, codigo)
            except:
                pass

    def dibujar_encabezado(self, pdf, pagina_actual, total_paginas, material_codigo):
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

    def dibujar_pie_pagina(self, pdf, pagina_actual, procesados, total_codigos, material_codigo):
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
                min(color_base[0] * 0.7, 0.5),
                min(color_base[1] * 0.7, 0.5),
                min(color_base[2] * 0.7, 0.5)
            )
            
            pdf.setStrokeColorRGB(*color_saturado)
            pdf.setLineWidth(0.9)
            
            celdas_x = 3
            celdas_y = 3
            margen_interno = 5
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

    def dibujar_slot(self, pdf, x, y, codigo, material_codigo, subtipo_codigo=None, 
                     imagen_info=None, es_imagen=False, es_agregado_imagen=False, 
                     es_agregado_codigo=False, item_agregado=None, mostrar_precio=True):
        x_centro = x + self.ancho_celda / 2
        
        color_fondo = self.cat.obtener_fondo_material(material_codigo, subtipo_codigo)
        color_texto = self.cat.obtener_texto_material(material_codigo, subtipo_codigo)
        color_texto_claro = self.cat.obtener_texto_claro_material(material_codigo, subtipo_codigo)
        color_barra = self.cat.obtener_barra_material(material_codigo, subtipo_codigo)
        color_borde = self.cat.obtener_borde_material(material_codigo, subtipo_codigo)
        color_pie = self.cat.obtener_pie_material(material_codigo, subtipo_codigo)
        color_titulo = self.cat.obtener_titulo_material(material_codigo, subtipo_codigo)
        color_encabezado = self.cat.obtener_encabezado_material(material_codigo, subtipo_codigo)
        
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
                    alto_para_barras = self.alto_celda * self.cat.ESPACIOS.get('alto_codigo_subtipo', 0.15)
                    alto_imagen_real = alto_disponible - alto_para_barras - 8
                    
                    pdf.drawImage(
                        imagen_info['ruta'],
                        x + margen_interno,
                        y + margen_interno + alto_para_barras + 5,
                        width=ancho_disponible,
                        height=alto_imagen_real,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    
                    self.dibujar_codigo_barras_subtipo_en_imagen(pdf, x, y, material_codigo, subtipo_codigo)
                    self.dibujar_numero_en_imagen(pdf, x, y, subtipo_codigo)
                    
                    pdf.setFillColorRGB(0, 0, 0)
                    pdf.setFont('Helvetica', 6)
                    nombre_base = os.path.splitext(imagen_info['nombre'])[0]
                    nombre_display = nombre_base[:12] + "..." if len(nombre_base) > 12 else nombre_base
                    pdf.drawString(x + 3, y + self.alto_celda - 10, nombre_display)
                else:
                    pdf.setFillColorRGB(0.8, 0.1, 0.1)
                    pdf.setFont('Helvetica-Bold', 12)
                    pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "ERROR IMAGEN")
            except Exception as e:
                pdf.setFillColorRGB(0.8, 0.1, 0.1)
                pdf.setFont('Helvetica-Bold', 12)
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
                    alto_para_barras = self.alto_celda * 0.15
                    alto_imagen_real = alto_disponible - alto_para_barras - 8
                    
                    pdf.drawImage(
                        ruta_imagen,
                        x + margen_interno,
                        y + margen_interno + alto_para_barras + 5,
                        width=ancho_disponible,
                        height=alto_imagen_real,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    
                    texto_imagen = item_agregado.get('texto_imagen', '')
                    if texto_imagen:
                        pdf.setFillColorRGB(1, 0, 0)
                        pdf.setFont('Helvetica-Bold', 21)
                        x_texto = x + self.ancho_celda * 0.85
                        y_texto = y + self.alto_celda * 0.70
                        pdf.drawRightString(x_texto, y_texto, texto_imagen)
                    
                    clave_mostrar = item_agregado.get('clave_mostrar', '')
                    if clave_mostrar:
                        pdf.setFillColorRGB(0, 0, 0)
                        pdf.setFont('Helvetica-Bold', 8)
                        titulo_texto = clave_mostrar[:22] + "..." if len(clave_mostrar) > 22 else clave_mostrar
                        pdf.drawCentredString(x_centro, y + self.alto_celda * 0.90, titulo_texto)
                except Exception as e:
                    pdf.setFillColorRGB(0.8, 0.1, 0.1)
                    pdf.setFont('Helvetica-Bold', 12)
                    pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "ERROR IMAGEN")
            else:
                pdf.setFillColorRGB(0.6, 0.6, 0.6)
                pdf.setFont('Helvetica-Bold', 12)
                pdf.drawCentredString(x_centro, y + self.alto_celda / 2, "SIN IMAGEN")
                
                clave_mostrar = item_agregado.get('clave_mostrar', '')
                if clave_mostrar:
                    pdf.setFont('Helvetica', 6)
                    pdf.drawCentredString(x_centro, y + self.alto_celda / 2 - 15, clave_mostrar[:20])
        
        elif es_agregado_codigo and item_agregado:
            codigo_venta = item_agregado.get('codigo_barras_venta', '')
            clave_mostrar = item_agregado.get('clave_mostrar', '')
            descripcion = item_agregado.get('descripcion', '')
            
            if clave_mostrar:
                pdf.setFillColorRGB(0, 0, 0)
                pdf.setFont('Helvetica-Bold', 8)
                titulo_texto = clave_mostrar[:22] + "..." if len(clave_mostrar) > 22 else clave_mostrar
                pdf.drawCentredString(x_centro, y + self.alto_celda * 0.90 - 3, titulo_texto)
            
            color_barra_oscuro = (
                min(color_barra[0] * 0.6, 0.4),
                min(color_barra[1] * 0.6, 0.4),
                min(color_barra[2] * 0.6, 0.4)
            )
            pdf.setStrokeColorRGB(*color_barra_oscuro)
            pdf.setLineWidth(self.cat.ESPACIOS.get('grosor_barra', 3))
            pdf.line(x + self.cat.ESPACIOS.get('margen_barra', 10), y + self.alto_celda * 0.85,
                    x + self.ancho_celda - self.cat.ESPACIOS.get('margen_barra', 10), y + self.alto_celda * 0.85)
            
            codigo_inv = item_agregado.get('codigo_barras_inventario', '')
            if codigo_inv:
                ruta_img1 = self.bc.generar_codigo_barras_personalizado(codigo_inv)
                if ruta_img1 and os.path.exists(ruta_img1):
                    try:
                        y_codigo1 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo1', 0.65)
                        pdf.drawImage(
                            ruta_img1,
                            x + (self.ancho_celda - self.ancho_codigo) / 2,
                            y_codigo1 - self.alto_codigo/2,
                            width=self.ancho_codigo,
                            height=self.alto_codigo,
                            preserveAspectRatio=True,
                            mask='auto'
                        )
                    except:
                        pass
            
            if codigo_venta:
                factor_reduccion_ancho = 0.47
                ancho_reducido = self.ancho_codigo * factor_reduccion_ancho
                alto_reducido = self.alto_codigo
                x_actual = x + (self.ancho_celda - self.ancho_codigo) / 2
                x_centrado = x_actual + (self.ancho_codigo - ancho_reducido) / 2
                y_codigo2 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo2', 0.25)
                y_posicion = y_codigo2 - alto_reducido / 2
                
                ruta_img2 = self.bc.generar_codigo_barras_personalizado(codigo_venta)
                if ruta_img2 and os.path.exists(ruta_img2):
                    try:
                        pdf.drawImage(
                            ruta_img2,
                            x_centrado,
                            y_posicion,
                            width=ancho_reducido,
                            height=alto_reducido,
                            preserveAspectRatio=True,
                            mask='auto'
                        )
                        if len(codigo_venta) >= 1:
                            ultimo_char = codigo_venta[-1].upper()
                            if ultimo_char in '0123456789ABCDEF':
                                color_medida = obtener_color_por_medida(ultimo_char)
                                pdf.setStrokeColorRGB(*color_medida)
                                pdf.setLineWidth(1.75)
                                pdf.rect(x_centrado - 1, y_posicion - 1,
                                        ancho_reducido + 2, alto_reducido + 2)
                    except:
                        pass
            
            if codigo_venta:
                pdf.setFillColorRGB(*color_pie)
                pdf.setFont('Helvetica-Bold', 13)
                pdf.drawCentredString(x_centro, y + self.alto_celda * 0.07, codigo_venta)
            
            if descripcion:
                pdf.setFillColorRGB(0, 0, 0)
                pdf.setFont('Helvetica', 6)
                pdf.drawCentredString(x_centro, y + 1, descripcion[:20])
        
        elif codigo is None:
            pdf.setFillColorRGB(1, 1, 1)
            pdf.rect(x, y, self.ancho_celda, self.alto_celda, fill=1, stroke=0)
            self.dibujar_cuadricula_slot_vacio(pdf, x, y, material_codigo)
        
        else:
            # ============================================================
            # SLOT CON CODIGO NORMAL
            # ============================================================
            
            # 1. TITULO DEL SLOT (DESCRIPCION DEL PRODUCTO)
            pdf.setFillColorRGB(0, 0, 0)
            pdf.setFont('Helvetica-Bold', 8)
            clave_mostrar = self.cat.generar_clave_mostrar(codigo)
            titulo_texto = clave_mostrar[:22] + "..." if len(clave_mostrar) > 22 else clave_mostrar
            pdf.drawCentredString(x_centro, y + self.alto_celda * 0.87, titulo_texto)
            
            # 2. BARRA SEPARADORA - ahora un poco más ancha que el código de barras 1
            #    Se dibuja más abajo después de calcular el ancho real del código de barras 1
            color_barra_oscuro = (
                min(color_barra[0] * 0.6, 0.4),
                min(color_barra[1] * 0.6, 0.4),
                min(color_barra[2] * 0.6, 0.4)
            )
            
            # 3. CODIGO DE BARRAS 1 - CLAVE REGISTRO (con marco ajustado perfectamente)
            clave_registro = self.cat.generar_clave_registro(codigo)
            ruta_img1 = self.bc.generar_codigo_barras_con_texto(clave_registro)
            if ruta_img1 and os.path.exists(ruta_img1):
                try:
                    from reportlab.lib.utils import ImageReader
                    img1 = ImageReader(ruta_img1)
                    img1_width, img1_height = img1.getSize()
                    
                    margen_horizontal_cb1 = 6
                    ancho_disponible_cb1 = self.ancho_celda - (2 * margen_horizontal_cb1)
                    
                    escala_ancho_cb1 = ancho_disponible_cb1 / img1_width
                    escala_alto_cb1 = self.alto_codigo / img1_height
                    escala_cb1 = min(escala_ancho_cb1, escala_alto_cb1)
                    
                    ancho_barras1 = img1_width * escala_cb1
                    alto_barras1 = img1_height * escala_cb1
                    
                    x_barras1 = x + (self.ancho_celda - ancho_barras1) / 2
                    y_codigo1 = y + self.alto_celda * 0.62
                    y_barras1 = y_codigo1 - (alto_barras1 / 2)
                    
                    medida_codigo = codigo[3] if len(codigo) >= 4 else '0'
                    color_medida = obtener_color_por_medida(medida_codigo)
                    
                    pdf.drawImage(
                        ruta_img1,
                        x_barras1,
                        y_barras1,
                        width=ancho_barras1,
                        height=alto_barras1,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    
                    # Marco ajustado PERFECTAMENTE al código de barras 1
                    pdf.setStrokeColorRGB(*color_medida)
                    pdf.setLineWidth(1.5)
                    pdf.rect(x_barras1 - 1, y_barras1 - 1,
                            ancho_barras1 + 2, alto_barras1 + 2)
                    
                    # 2.b BARRA SEPARADORA - ajustada al ancho real del código de barras 1 + margen extra
                    pdf.setStrokeColorRGB(*color_barra_oscuro)
                    pdf.setLineWidth(self.cat.ESPACIOS.get('grosor_barra', 3))
                    margen_extra_barra = 8
                    ancho_barra = min(ancho_barras1 + margen_extra_barra, self.ancho_celda - 6)
                    x_barra_ini = x + (self.ancho_celda - ancho_barra) / 2
                    pdf.line(x_barra_ini, y + self.alto_celda * 0.82,
                            x_barra_ini + ancho_barra, y + self.alto_celda * 0.82)
                except:
                    pass
            
            # 4. CODIGO DE BARRAS 2 - CODIGO NUMERICO (con marco de color por medida)
            codigo_con_prefijo = self.cat.obtener_codigo_numerico_con_prefijo(codigo)
            factor_reduccion_ancho = 0.42
            ancho_reducido = self.ancho_codigo * factor_reduccion_ancho
            factor_reduccion_alto = 0.85
            alto_reducido = self.alto_codigo * factor_reduccion_alto
            
            x_actual = x + (self.ancho_celda - self.ancho_codigo) / 2
            x_centrado = x_actual + (self.ancho_codigo - ancho_reducido) / 2
            y_codigo2 = y + self.alto_celda * self.cat.ESPACIOS.get('pos_codigo2', 0.25)
            y_posicion = y_codigo2 - (alto_reducido / 2)
            
            ruta_img2 = self.bc.generar_codigo_barras_con_texto(codigo_con_prefijo)
            if ruta_img2 and os.path.exists(ruta_img2):
                try:
                    pdf.drawImage(
                        ruta_img2,
                        x_centrado,
                        y_posicion,
                        width=ancho_reducido,
                        height=alto_reducido,
                        preserveAspectRatio=True,
                        mask='auto'
                    )
                    medida_codigo = codigo[3] if len(codigo) >= 4 else '0'
                    color_medida = obtener_color_por_medida(medida_codigo)
                    pdf.setStrokeColorRGB(*color_medida)
                    pdf.setLineWidth(2.5)
                    pdf.rect(x_centrado - 1, y_posicion - 1,
                            ancho_reducido + 2, alto_reducido + 2)
                except:
                    pass
            
            # 5. RECTANGULO DE PRECIO (lado derecho) - con color por medida
            precio = self.cat.obtener_precio(codigo)
            self.dibujar_rectangulo_precio(pdf, x, y, precio, codigo, mostrar_precio)
            
            # 6. RECTANGULO DE CODIGO (lado izquierdo) - con color por medida
            self.dibujar_rectangulo_codigo(pdf, x, y, codigo, material_codigo, color_texto, color_borde)
            
            # 7. MEDIDA (esquina superior derecha) - CON CONTORNO NEGRO
            try:
                medida_codigo = codigo[3]
                medida_legible = self.cat.obtener_medida_legible(material_codigo, medida_codigo)
                color_medida = obtener_color_por_medida(medida_codigo)
                
                if medida_legible.startswith('M') and len(medida_legible) > 1:
                    texto_medida = medida_legible[1:]
                else:
                    texto_medida = medida_legible
                if len(texto_medida) > 8:
                    texto_medida = texto_medida[:8]
                
                x_medida = x + self.ancho_celda - 5
                y_medida = y + self.alto_celda - 12
                
                # Medida con contorno negro
                dibujar_texto_con_contorno_negro(
                    pdf,
                    x_medida,
                    y_medida,
                    texto_medida,
                    color_medida,
                    font_name='Helvetica-Bold',
                    font_size=16,
                    usar_derecha=True
                )
            except:
                pass
        
        pdf.setStrokeColorRGB(*color_borde)
        pdf.setLineWidth(0.8)
        pdf.rect(x, y, self.ancho_celda, self.alto_celda)

    def dibujar_codigo_barras_subtipo_en_imagen(self, pdf, x, y, material_codigo, subtipo_codigo):
        try:
            ruta_img = self.bc.generar_codigo_barras_subtipo(material_codigo, subtipo_codigo)
            if not ruta_img or not os.path.exists(ruta_img):
                return
            
            margen_horizontal = 2
            margen_vertical = 2
            ancho_disponible = self.ancho_celda - (2 * margen_horizontal)
            alto_disponible = self.alto_celda * self.cat.ESPACIOS.get('alto_codigo_subtipo', 0.15) - (2 * margen_vertical)
            y_pos = y + margen_vertical + (self.alto_celda * self.cat.ESPACIOS.get('pos_codigo_subtipo', 0.05))
            
            if ancho_disponible < 10:
                ancho_disponible = self.ancho_celda * 0.95
            
            pdf.drawImage(
                ruta_img,
                x + margen_horizontal,
                y_pos,
                width=ancho_disponible,
                height=alto_disponible,
                preserveAspectRatio=True,
                mask='auto'
            )
            
            texto = self.cat.generar_texto_subtipo_legible(material_codigo, subtipo_codigo)
            pdf.setFont('Helvetica', 6)
            pdf.setFillColorRGB(0, 0, 0)
            y_texto = y_pos - 2
            texto_truncado = texto[:20] if len(texto) > 20 else texto
            pdf.drawCentredString(x + self.ancho_celda / 2, y_texto, texto_truncado)
        except Exception as e:
            pass

    def dibujar_numero_en_imagen(self, pdf, x, y, subtipo_codigo):
        try:
            if subtipo_codigo not in self.cat.SUBTIPOS_CON_NUMERO:
                return
            
            texto = self.cat.TEXTO_EN_IMAGEN.get(subtipo_codigo, "")
            if not texto:
                return
            
            x_pos = x + (self.ancho_celda * self.cat.ESPACIOS.get('pos_numero_imagen_x', 0.85))
            y_pos = y + (self.alto_celda * self.cat.ESPACIOS.get('pos_numero_imagen_y', 0.7))
            
            pdf.setFillColorRGB(1, 0, 0)
            pdf.setFont('Helvetica-Bold', 21)
            pdf.drawRightString(x_pos, y_pos, texto)
        except Exception as e:
            pass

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
            paginas_material = (total_slots + 17) // 18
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
            for i in range(0, total_slots, 18):
                self._verificar_cancelado()
                pagina_slots = lista_organizada[i:i+18]
                while len(pagina_slots) < 18:
                    pagina_slots.append(('VACIO', None))

                self.dibujar_encabezado(pdf, pagina_actual, paginas_totales, material_key)

                slot_idx = 0
                for fila in range(self.codigos_por_columna):
                    for col in range(self.codigos_por_fila):
                        x = self.margen_izquierdo + col * self.ancho_celda
                        y = self.alto_pagina - self.margen_superior - (fila + 1) * self.alto_celda

                        if slot_idx >= len(pagina_slots):
                            self.dibujar_slot(pdf, x, y, None, material_key, mostrar_precio=self.mostrar_precios)
                            slot_idx += 1
                            continue

                        tipo = pagina_slots[slot_idx][0]
                        contenido = pagina_slots[slot_idx][1]
                        subtipo = pagina_slots[slot_idx][2] if len(pagina_slots[slot_idx]) > 2 else None

                        if tipo == 'CODIGO':
                            codigo = contenido
                            self.dibujar_slot(pdf, x, y, codigo, material_key, codigo[1:3], mostrar_precio=self.mostrar_precios)
                            codigos_procesados += 1
                        
                        elif tipo == 'IMAGEN':
                            imagen_info = contenido
                            self.dibujar_slot(pdf, x, y, None, material_key, 
                                            subtipo_codigo=subtipo,
                                            imagen_info=imagen_info, 
                                            es_imagen=True,
                                            mostrar_precio=self.mostrar_precios)
                        
                        elif tipo == 'AGREGADO_IMAGEN':
                            item_agregado = contenido
                            self.dibujar_slot(pdf, x, y, None, material_key,
                                            es_agregado_imagen=True,
                                            item_agregado=item_agregado,
                                            mostrar_precio=self.mostrar_precios)
                        
                        elif tipo == 'AGREGADO_CODIGO':
                            item_agregado = contenido
                            self.dibujar_slot(pdf, x, y, None, material_key,
                                            es_agregado_codigo=True,
                                            item_agregado=item_agregado,
                                            mostrar_precio=self.mostrar_precios)
                        
                        else:
                            self.dibujar_slot(pdf, x, y, None, material_key, mostrar_precio=self.mostrar_precios)

                        slot_idx += 1

                self.dibujar_pie_pagina(pdf, pagina_actual, codigos_procesados,
                                      total_codigos, material_key)

                porcentaje = (codigos_procesados / total_codigos) * 100 if total_codigos > 0 else 0
                self._progreso(codigos_procesados, total_codigos)

                quedan_slots = (i + 18 < total_slots)
                quedan_materiales = (material_idx < total_materiales - 1)

                if quedan_slots or quedan_materiales:
                    pagina_actual += 1
                    pdf.showPage()

        pdf.save()
        self.bc.limpiar_temp_files()

        return True
