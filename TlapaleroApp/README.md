# TlapaleroApp

Versión reestructurada del catálogo de la tlapalería: **la misma lógica del prototipo** (`../BarCodeProyect/catfast.py`), separada en capas para tener **dos aplicaciones a elegir** —una de **consola** y otra con **interfaz gráfica**— sobre el mismo núcleo y los mismos datos.

El prototipo **no se modifica**: esta carpeta solo lo lee (una vez, para importar su configuración y precios).

## Instalación (Ubuntu / WSL)

```bash
cd RepoTlapalero/TlapaleroApp
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # solo consola
pip install -r requirements-gui.txt      # consola + interfaz gráfica
```

## Uso

```bash
python run_cli.py            # consola (menú interactivo)
python run_gui.py            # interfaz gráfica

# Sin menú, útil para automatizar:
python run_cli.py generar --formato lista --materiales 7-C --salida lista.pdf
python run_cli.py generar --formato normal --sin-precios
```

Opciones comunes: `--datos RUTA` (otra carpeta de datos) o la variable `TLAPALERO_DATOS`.

### Notas para WSL

* **Ventanas:** en Windows 11 (y Windows 10 reciente con WSL actualizado) funcionan directo con WSLg. Revisa con `wsl --version` y `echo $DISPLAY` (debe mostrar `:0`). Si Qt no abre, instala `sudo apt install libxcb-cursor0`.
* **Ubicación:** trabaja dentro del sistema de archivos de Linux (`~/proyectos/...`), **no** en `/mnt/c/...`: con miles de imágenes y una base de datos, es mucho más lento.
* **Abrir PDFs:** el botón «Abrir PDF» usa `explorer.exe` desde WSL para abrirlos con el visor de Windows.
* **Entregar a otra PC con Windows:** empaqueta con PyInstaller **desde Windows** (no desde WSL); el código es el mismo.

## Dónde se guardan tus datos (y por qué no se pierden)

Todo lo que creas o editas vive en la **carpeta de datos** (por defecto `TlapaleroApp/data/`, ignorada por git):

| Archivo | Contenido |
|---|---|
| `config.json` | Materiales, subtipos, medidas, restricciones, colores, márgenes, códigos especiales… (mismo formato que `config_data.json` del prototipo) |
| `tlapalero.db` | Precios (SQLite) e historial de cambios de precio |
| `respaldos/` | Copias automáticas de `config.json` (máx. 30) |
| `imagenes/` | Fotos que agregues desde la app (tienen prioridad sobre las del prototipo) |
| `salidas/` | PDFs generados |

* **Guardado automático:** cada cambio se escribe al instante. No existe «guardar y salir» ni «salir sin guardar»; si se cierra la app o se va la luz, lo hecho sigue ahí.
* **Escritura segura:** `config.json` se escribe a un temporal y se reemplaza atómicamente; si quedara corrupto, se recupera del último respaldo válido.
* **Si algo sale mal a mitad de una operación**, la configuración vuelve exactamente a como estaba.
* **Deshacer:** botón «Deshacer cambio» (catálogo, durante la sesión) y «Deshacer último cambio» en Precios (el historial de precios es permanente).
* **Primera ejecución:** importa `config_data.json` y `precios.json` del prototipo. Las fotos del prototipo se leen donde están (no se copian).
* **Volver al prototipo:** *Configuración → Datos y respaldos → Exportar al formato del prototipo* (o en consola, «Respaldos y exportación») escribe `config_data.json` y `precios.json` con el formato original, con todos tus cambios.

## «Crear» materiales y subtipos: el espacio de códigos ya está reservado

El esquema de códigos (`material` 1 carácter + `subtipo` 2 + `medida` 1) está **pre-asignado** en la configuración del prototipo: los 36 materiales (0-9, A-Z) y los 1,296 subtipos (00-ZZ) ya existen; los libres son casillas en blanco (`-----`) o materiales marcador (`G-MAT` … `Z-MAT`). Por eso **«crear» = tomar una casilla libre**: la app elige la siguiente automáticamente (o puedes indicar una libre) y rechaza las que ya están en uso. Hoy quedan libres los materiales **G–Z** y unas **246** casillas de subtipo en blanco.

Para que un producto nuevo aparezca en los catálogos necesita: un subtipo, las medidas en que existe, y los materiales donde se usa. La GUI lo pide todo en el mismo diálogo.

## Estructura

```
TlapaleroApp/
├── run_cli.py / run_gui.py
├── tlapalero/
│   ├── paths.py                 # rutas y carpeta de datos
│   ├── app.py                   # Aplicacion: guardado automático, deshacer, generar PDFs
│   ├── storage/                 # config_store (JSON atómico + respaldos) · price_store (SQLite) · migrar
│   ├── core/                    # LÓGICA SIN print/input (la comparten consola y GUI)
│   │   ├── catalogo.py          #   códigos, nombres, medidas, colores, validación
│   │   ├── gestion.py           #   materiales, subtipos, medidas, restricciones, colores…
│   │   ├── precios.py           #   propuestas (vista previa) → aplicar → deshacer
│   │   ├── cotizacion.py        #   cotización individual y masiva (PDF/JSON)
│   │   ├── barcodes.py · imagenes.py
│   │   └── pdf/                 #   catálogo · simplificado · lista de precios
│   ├── cli/                     # menús de consola
│   └── gui/                     # PySide6 (Catálogo, Precios, Cotizar, Productos, Configuración)
└── tests/                       # 57 pruebas
```

Regla de oro: `core/` y `storage/` **nunca** importan `cli/` ni `gui/`. Así consola y GUI no pueden desincronizarse.

## Equivalencia con el prototipo

| Función del prototipo | Consola | GUI |
|---|---|---|
| Catálogo normal / simplificado, lista de precios | Menú 1 y 3 | Catálogo |
| Cotización individual y masiva (PDF + JSON) | Menú 2 | Cotizar |
| Materiales, subtipos, medidas, restricciones | Menús 4–7 | Productos |
| Precios: ver, editar, por %, precio fijo, sin precio, CSV | Menú 8 | Precios |
| Colores, config. especial, códigos agregados/evitados, general | Menús 9–13 | Configuración |
| Resumen | Menú 14 | Configuración → Datos |

Cambios deliberados: guardado automático (en vez de «guardar y salir»), `codigos.txt` ya no hace falta (los códigos válidos se calculan de las restricciones, lo que da exactamente los mismos 1,538 códigos), precios en SQLite, y vista previa + deshacer en los cambios masivos de precios.

## Pruebas

```bash
pip install -r requirements-dev.txt
python -m pytest tests -q
```

Incluyen **paridad con el prototipo**: los 5 PDFs (catálogo con/sin precios, simplificado, lista con/sin precios) y las 2 cotizaciones, generados con la misma muestra de códigos, tienen las mismas páginas y el mismo texto que los del prototipo (y en la verificación manual, idénticos píxel por píxel), además de pruebas de persistencia, errores, deshacer, consola y GUI (sin pantalla).

## Limitaciones conocidas

* **Código de barras de subtipo ausente en 34 combinaciones** cuyo texto lleva `¼`, `½` o `¾` (p. ej. «R. BUSH ¾" COBRE M»): Code128 solo admite ASCII. El prototipo tiene el mismo problema; se conservó para no alterar el resultado. Se podría arreglar escribiendo «3/4» en el código de barras.
* Los tres generadores de PDF conservan el código de dibujo del prototipo (migrado automáticamente) y todavía comparten mucho código repetido; consolidarlos en una sola clase base es el siguiente paso de limpieza.
* La paridad de PDFs se verificó con una muestra (materiales 0, 3, 7 y A), no con los 1,538 códigos completos.
* La GUI se probó sin pantalla (capturas y pruebas automáticas); falta probarla a mano en tu WSL.
* El deshacer del catálogo vale solo durante la sesión actual (los respaldos cubren lo demás).
