# RepoTlapalero

Proyecto enfocado en la modernización de la Tlapæx.

Este repositorio contiene **BarCodeProyect**, una herramienta de consola en Python para una tlapalería (ferretería). Permite generar **catálogos con códigos de barras**, **listas de precios** y **cotizaciones** en PDF, y administrar todo el sistema de códigos, medidas y precios desde archivos JSON.

---

## Contenido

- [Qué hace](#qué-hace)
- [Requisitos](#requisitos)
- [Instalación y uso](#instalación-y-uso)
- [Cómo funciona el sistema de códigos](#cómo-funciona-el-sistema-de-códigos)
- [Menú principal](#menú-principal)
- [Estructura del proyecto](#estructura-del-proyecto)
- [Archivos de configuración](#archivos-de-configuración)
- [Imágenes de productos](#imágenes-de-productos)
- [Archivos que genera](#archivos-que-genera)
- [Limitaciones conocidas](#limitaciones-conocidas)

---

## Qué hace

- Asigna a cada producto un **código de 4 caracteres** (material + subtipo + medida) y construye a partir de él un código de barras **Code128**.
- Genera **catálogos en PDF** (tamaño carta, cuadrícula de 3 × 6 por página) con encabezado y colores por material, foto del producto, código de barras y precio.
- Ofrece una versión **simplificada** del catálogo, con código de barras grande y colores por medida.
- Genera **listas de precios** en PDF, con precios impresos o con solo el símbolo `$` para escribirlos a mano.
- Genera **cotizaciones** individuales o masivas (por material y rango), en PDF y JSON.
- Permite **modificar precios** por porcentaje, por material, por subtipo o por códigos específicos.
- Permite **gestionar materiales, subtipos, medidas, restricciones, colores y códigos especiales** sin tocar el código fuente.

## Requisitos

- Python 3.8 o superior
- Las librerías de `BarCodeProyect/requisitos.txt`:

```
reportlab>=4.0.0
python-barcode>=0.13.0
Pillow>=9.0.0
pandas>=1.5.0
openpyxl>=3.0.0
```

Opcional: `tqdm`, para mostrar barras de progreso. No está en `requisitos.txt`, pero el programa funciona sin ella.

## Instalación y uso

```bash
git clone https://github.com/Est-AEx/RepoTlapalero.git
cd RepoTlapalero/BarCodeProyect

pip install -r requisitos.txt
pip install tqdm   # opcional

python catfast.py
```

> **Importante:** ejecuta el programa desde dentro de la carpeta `BarCodeProyect/`. Las rutas a `config_data.json`, `precios.json`, `codigos.txt` e `imagenes/` son relativas a la carpeta actual.

Al iniciar se abre un menú interactivo. Para generar un catálogo:

1. Elige **1. Generar Catalogo de Codigos de Barras**.
2. Selecciona catálogo normal o simplificado.
3. Indica el archivo de códigos (por defecto `codigos.txt`) y el nombre del PDF de salida.
4. Elige catálogo completo o un **rango de materiales** (por ejemplo `7-C` o `A-F`).
5. Elige si quieres **mostrar los precios** o dejar solo el símbolo `$`.

## Cómo funciona el sistema de códigos

Cada producto se identifica con un código de 4 caracteres:

```
  A  BB  C
  │  │   └── Medida   (1 carácter)
  │  └────── Subtipo   (2 caracteres, 00–ZZ)
  └───────── Material  (1 carácter, 0–Z)
```

| Parte | Ejemplo | Significado |
|-------|---------|-------------|
| Material | `0` | Cobre L |
| Subtipo | `00` | Tramo de tubo |
| Medida | `0` | ½" |

Así, `0000` es **Cobre L, tramo de tubo, ½"**.

A partir del código se derivan:

- **Clave de registro**, por ejemplo `COBLTT13`.
- **Clave legible**, por ejemplo `COB-L-TRAMO TUBO-½"`.
- **Código numérico del código de barras**: el prefijo configurado (`2026` por defecto) más el código, por ejemplo `20260000`.

Los materiales incluyen cobre (L, M, N), PVC sanitario e hidráulico, CPVC, PPR, galvanizado, cable, conduit (metálico de pared delgada y gruesa, PVC ligero), manguera, entre otros. La lista completa está en `config_data.json`, en `dic_categoria`.

No todas las combinaciones existen. Las **restricciones** de `config_data.json` definen qué medidas y subtipos son válidos para cada material, y los **códigos a evitar** permiten excluir códigos puntuales.

## Menú principal

| Opción | Función |
|--------|---------|
| 1 | Generar catálogo de códigos de barras |
| 2 | Generar cotización |
| 3 | Generar lista de precios |
| 4 | Gestionar materiales |
| 5 | Gestionar subtipos |
| 6 | Gestionar medidas |
| 7 | Gestionar restricciones |
| 8 | Gestionar precios |
| 9 | Gestionar colores |
| 10 | Gestionar configuración especial |
| 11 | Gestionar códigos agregados |
| 12 | Gestionar códigos a evitar |
| 13 | Configuración general |
| 14 | Ver resumen de configuración |
| 15 | Ver precios cargados |
| 16 | Guardar y salir |
| 17 | Salir sin guardar |

Los cambios a la configuración y a los precios solo se escriben en disco con la opción **16**.

## Estructura del proyecto

```
RepoTlapalero/
├── README.md
└── BarCodeProyect/
    ├── catfast.py                 # Programa principal
    ├── config_data.json           # Configuración: materiales, subtipos, medidas, colores, layout
    ├── precios.json               # Precios por código
    ├── codigos.txt                # Todas las combinaciones de códigos posibles
    ├── codigos_inventario.json    # Detalle de los códigos de inventario
    ├── codigos_rechazados.txt     # Códigos descartados por las restricciones
    ├── paleta_colores.json        # Paleta de colores personalizada
    ├── requisitos.txt             # Dependencias de Python
    ├── icono.ico
    └── imagenes/                  # Fotos de productos, por material
```

### Clases principales de `catfast.py`

| Clase | Propósito |
|-------|-----------|
| `GeneradorCatalogo` | Catálogo completo con imágenes y cuadrículas |
| `GeneradorCatalogoSimplificado` | Catálogo con código de barras grande y colores por medida |
| `GeneradorListaPrecios` | Lista de precios, con o sin precios impresos |
| `GeneradorCotizacion` | Cotizaciones en PDF |
| `GestorConfiguracion` | Menú principal y administración de la configuración |

## Archivos de configuración

### `config_data.json`

Contiene casi toda la lógica configurable:

- `dic_categoria`, `dic_categoria_mostrar` y `titulos_pagina_personalizados`: nombres de los materiales.
- `dic_subcategoria` y `dic_subcategoria_mostrar`: subtipos (tee, codo 90°, cople, etc.).
- `medidas` y `asignacion_medidas`: sistemas de medidas (pulgadas, PPR, galvanizado, cable, manguera) y qué material usa cuál.
- `restricciones_material`, `restricciones_subtipo` y `restricciones_material_subtipo`: combinaciones válidas.
- `codigos_a_evitar`: códigos que se excluyen.
- `codigos_agregados` y `config_especial_por_subtipo`: productos especiales fuera del esquema normal.
- `colores`: colores de fondo, texto, encabezado y bordes por material.
- `fuentes`, `espacios`, `config_barcode` y `config_barcode_subtipo`: tipografía, espaciados y apariencia del código de barras.
- `tamano_pagina`, `codigos_por_fila`, `codigos_por_columna` y márgenes: diseño de la página.
- `prefijo_codigo_numerico`: prefijo del código numérico (por defecto `2026`).

### `precios.json`

Un diccionario `código → precio`:

```json
{
  "_metadata": { "version": "1.0", "total_codigos": 746496 },
  "precios": {
    "0000": 1080.0,
    "0001": 1700.0,
    "0003": 0.0
  }
}
```

Un precio de `0.0` significa que el código todavía no tiene precio asignado.

## Imágenes de productos

La carpeta `imagenes/` contiene fotos de los productos organizadas en subcarpetas por material (`COBL`, `COBM`, `COBN`, `PVCS`, `PVCH`, `CPVCA`, `CPVCB`, `PPR`, `GALV`, `CMDEL`, `CMGRS`, `CPLIG`, `CPPES`, `C-REG`, `EXTR`).

Formatos aceptados: `.png`, `.jpg`, `.jpeg`, `.gif`, `.bmp`, `.tiff`. Si una carpeta o imagen no existe, el catálogo se genera igual, solo que sin foto en ese espacio.

## Archivos que genera

Por defecto, en la carpeta desde la que ejecutas el programa:

| Archivo | Descripción |
|---------|-------------|
| `catalogo.pdf` / `catalogo_<rango>.pdf` | Catálogo completo o de un rango de materiales |
| `catalogo_simplificado.pdf` | Catálogo simplificado |
| `catalogoPrecios.pdf` / `catalogoSinPrecios.pdf` | Lista de precios con o sin precios impresos |
| `cotizacion.pdf` | Cotización individual |
| `cotizacion_masiva.pdf` / `.json` | Cotización masiva por material y rango |

Los nombres exactos pueden cambiar según las opciones que elijas, y el programa te pregunta el nombre de salida antes de generar.

## Limitaciones conocidas

- No hay pruebas automatizadas.
- Todo el código vive en un solo archivo (`catfast.py`, unas 6,600 líneas) y las tres clases generadoras de PDF comparten mucho código repetido.
- `requisitos.txt` incluye `pandas` y `openpyxl`, pero `catfast.py` no parece importarlos; `tqdm` se usa de forma opcional y no aparece en la lista.
- El repositorio incluye muchas imágenes y un `precios.json` grande, lo que lo hace pesado.
- Es una herramienta de consola: no tiene interfaz gráfica.