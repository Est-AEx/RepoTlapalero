"""Utilidades de dibujo sin estado (copiadas tal cual del prototipo)."""
from __future__ import annotations


def obtener_color_por_medida(medida_codigo):
    """Devuelve el color RGB para una medida específica - Colores completamente diferentes"""
    colores_medidas = {
        '0': [0.95, 0.20, 0.20],    # ROJO VIVO
        '1': [0.00, 0.40, 0.80],    # AZUL MEDIO
        '2': [0.00, 0.75, 0.00],    # VERDE VIVO
        '3': [1.00, 0.55, 0.00],    # NARANJA
        '4': [0.75, 0.00, 0.75],    # MORADO
        '5': [0.00, 0.80, 0.80],    # CIAN
        '6': [0.90, 0.90, 0.00],    # AMARILLO
        '7': [0.80, 0.00, 0.40],    # ROSA FUERTE
        '8': [0.00, 0.50, 0.30],    # VERDE OSCURO (teal)
        '9': [0.60, 0.30, 0.10],    # MARRÓN
        'A': [1.00, 0.20, 0.60],    # ROSA
        'B': [0.20, 0.60, 1.00],    # CELESTE
        'C': [0.60, 1.00, 0.20],    # VERDE LIMÓN
        'D': [1.00, 0.80, 0.00],    # AMARILLO DORADO
        'E': [0.80, 0.40, 0.80],    # LILA
        'F': [0.20, 0.80, 0.60],    # VERDE AGUA
    }
    return colores_medidas.get(medida_codigo, [0.95, 0.20, 0.20])  # Rojo por defecto

def dibujar_texto_con_contorno_negro(pdf, x, y, texto, color_texto, font_name='Helvetica-Bold', 
                                       font_size=12, usar_centro=False, usar_derecha=False):
    """
    Dibuja un texto con contorno negro y relleno del color especificado.
    El contorno se crea dibujando el texto varias veces desplazado en negro
    y luego dibujando encima el texto con el color deseado.
    """
    pdf.setFont(font_name, font_size)
    
    # Offsets para el contorno (8 direcciones + 4 diagonales suaves)
    offsets = [(-0.5, -0.5), (0.5, -0.5), (-0.5, 0.5), (0.5, 0.5),
               (-0.3, 0), (0.3, 0), (0, -0.3), (0, 0.3)]
    
    # Dibujar contorno negro
    pdf.setFillColorRGB(0, 0, 0)
    for dx, dy in offsets:
        if usar_centro:
            pdf.drawCentredString(x + dx, y + dy, texto)
        elif usar_derecha:
            pdf.drawRightString(x + dx, y + dy, texto)
        else:
            pdf.drawString(x + dx, y + dy, texto)
    
    # Dibujar texto encima en su color
    pdf.setFillColorRGB(*color_texto)
    if usar_centro:
        pdf.drawCentredString(x, y, texto)
    elif usar_derecha:
        pdf.drawRightString(x, y, texto)
    else:
        pdf.drawString(x, y, texto)
