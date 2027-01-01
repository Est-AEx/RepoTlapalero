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
| `negocio.db` | Inventario, lista de pedidos, ventas y datos de la factura (SQLite) |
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

## Inventario, pedidos, ventas y facturas

Se agregaron sobre el mismo núcleo (`core/inventario.py`, `core/ventas.py`, `core/factura.py`), con consola (menús **17** y **18**) y GUI (pestañas **Ventas** e **Inventario**). Sus datos viven en `data/negocio.db` (aparte de los precios).

- **Inventario con umbral mínimo:** das de alta los productos que quieres controlar (existencia + mínimo propio, o el **mínimo global** que defines). Los demás se venden sin control de existencias.
- **Alertas:** cuando un producto queda *por agotarse* (existencia ≤ mínimo) o *agotado* (≤ 0) sale una ventanita (en consola, un recuadro de alerta) y el producto entra solo a la **lista de pedidos**, con una cantidad sugerida (llegar al doble del mínimo; editable). Sale solo de la lista si vuelve a superar el mínimo; si ya lo marcaste como «pedido», se queda hasta que lo recibes.
- **Ventas:** usan la misma búsqueda de códigos y precios que Cotizar. Confirmar una venta es atómico: folio, renglones y descuento de existencias se guardan juntos o no se guarda nada. No se vende un código sin precio; si no alcanza la existencia se pregunta si vender de todos modos (queda en negativo y alerta). Los precios se congelan en la venta. Se puede **cancelar** (regresa las piezas).
- **Factura:** PDF por folio con tus datos de negocio. Es un **comprobante interno, no un CFDI**. Si fijas una tasa de IVA, se desglosa suponiendo que los precios ya lo incluyen (el total no cambia).
- **Resumen:** ventas, total, ticket promedio, por forma de pago y más vendidos.

## Pedidos a proveedores e ingreso de mercancía

En **Inventario**: *Pedidos realizados* (qué se pidió, a quién, qué falta y la etiqueta **FALTÓ MATERIAL**, con texto listo para recordar al proveedor) e *Ingreso de pedidos*: eliges el pedido (o «sin pedido»), escaneas lo que llega y el programa coteja: de más → se suma y se anota en el log; faltante → el pedido sigue abierto hasta que llegue; algo no pedido → se agrega y se anota. Servidor: `/pedidos`, `/pedidos/recordatorios`, `/recepciones` (con `solicitud_id`).

## Carteras, tickets, Público general / Facturas e intercambio

- **Carteras** (`core/carteras.py`): clientes (con datos fiscales) y proveedores; importar y exportar en `.csv`, `.xlsx` y `.json`. Consola: menús 19 y 20; GUI: página *Carteras*.
- **Ventas**: cada venta es de *Público general* (sin factura) o *Factura* (exige cliente con RFC, razón social y CP fiscal, que se guardan congelados). La app **no emite CFDI**: exporta las facturas y el corte de público general (`core/facturacion.py`) para timbrarlas en otra aplicación. Las ventas ya exportadas no se cancelan sin forzarlo.
- **Ticket** (`core/ticket.py`): nota de venta para impresora térmica de **58 mm** o **80 mm**, en PDF de rollo o texto plano.
- **Paquete de intercambio** (`core/intercambio.py`): un `.zip` con configuración, precios, inventario, pedidos, carteras, datos del negocio y ventas; se puede simular antes de importar y siempre se respalda el estado previo. Consola: menú 21; GUI: página *Intercambio*.
- **BITACORA.txt**: historial de cada actualización (qué se pidió, hizo, probó y descubrió) y el diseño pensado para multiusuario / nube.

## Usuarios, login y auditoría

- Sin usuarios el programa funciona como siempre. **Usuarios y seguridad** (consola: menú 22; GUI: página *Usuarios*) permite crear el usuario **root**, lo que activa el login.
- Todos los usuarios tienen las funciones de trabajo; solo el root administra usuarios, ve la **auditoría** (quién hizo qué, cuándo, con antes/después), importa paquetes completos y fuerza cancelaciones de ventas ya exportadas. La auditoría está encadenada con hashes y se puede verificar.
- Contraseñas con `scrypt` y cambio obligatorio de la contraseña temporal. Sin límite de intentos de ingreso; cada fallo queda en la auditoría.
- Si se olvida la contraseña del root: `python run_cli.py restablecer-root` (solo desde la computadora del negocio; queda en la auditoría).
- **Emergencia total** (se perdieron la contraseña del root *y* las de los demás, o quieres empezar de cero con los usuarios): `python run_cli.py reiniciar-usuarios`. Pide escribir `BORRAR USUARIOS`, **guarda antes una copia de la base** en `respaldos/`, borra todos los usuarios y deja el programa sin login; después se vuelve a crear el root (menú 22 o `sembrar-root-provisional`). No toca inventario, ventas ni precios, y el reinicio queda anotado en la auditoría. Si usas el servidor, reinícialo después.
- **Límite actual:** los permisos los aplica la aplicación; no protegen contra quien abra directamente los archivos de datos. La protección completa llega con el servidor (ver `BITACORA.txt`).

## IVA, descuento en efectivo y claves SAT

- Los precios **incluyen IVA** (16 % por defecto) y las ventas **en efectivo llevan 8 % de descuento** (ambos se cambian en *Datos del negocio*). El descuento se calcula por renglón y el ticket muestra Importe, Descuento, Subtotal, IVA y Total.
- **Claves SAT** (`core/sat.py`, página *Claves SAT*, menú 23): clave de producto por material y tipo de pieza con su nivel de confianza, ajustables por material o producto. Los archivos para facturar incluyen clave, unidad, objeto de impuesto, IVA, forma y método de pago, y para la factura global: receptor genérico, información global sugerida y conceptos agrupados. **Son sugerencias: valídalas con tu contador.**
- Primer arranque con usuarios: `python run_cli.py sembrar-root-provisional` crea `root` con una contraseña provisional que debes cambiar de inmediato.

## Apariencia, TlapOS y códigos de barras de fabricantes

- **Configuración → Apariencia**: 6 temas de color (claro, oscuro, medianoche, ferretería, bosque, contraste alto; todos con contraste ≥ 4.5), tamaño de letra, margen de las ventanas y **nombre del programa** (por defecto «TlapOS»). Se guarda por computadora en `preferencias.json`; el nombre se guarda con los datos del negocio.
- La ventana siempre abre **cuadrada** y centrada. En las tablas se puede **deseleccionar** con clic en vacío, clic en la fila elegida o Esc.
- Columna **«En existencia»** donde se muestra un producto: número en verde, **∅** en rojo si no hay, «—» si no se controla.
- **Códigos de barras de fabricantes** (página y menú 24): biblioteca independiente del catálogo para cargar bases (Truper, etc.) por CSV/Excel y reconocer lo que se escanee. Un código nunca se repite: un choque lanza una **alarma** y no pisa lo existente.
- **Escaneo en Inventario**: cada lectura suma +1 (da de alta el producto si hace falta). El servidor ofrece `GET /codigos/resolver` y `POST /inventario/escanear` (con llave de idempotencia) como base para la app móvil.

## App Android y API del servidor

`../TlapaleroMovil/` es la app **nativa Android** (Kotlin + Jetpack Compose) para teléfono y tableta: vende, cotiza,
maneja inventario, pedidos e **Ingreso de pedidos con cámara**, catálogo, precios, códigos de fabricantes, carteras, SAT,
facturación, usuarios y auditoría. Guía de instalación y compilación: `../TlapaleroMovil/GUIA_APP_ANDROID.md`.

La app usa la API completa del servidor (`tlapalero/servidor/rutas_negocio.py`, registrada desde `web.py`): mismas
reglas, permisos y auditoría que el escritorio; las operaciones que no deben repetirse llevan `solicitud_id`
(reintento seguro). Documentación interactiva con el servidor encendido en `http://SERVIDOR:PUERTO/docs`.

## Servidor, respaldos y despliegue

- **Servidor** (`python -m tlapalero.servidor`): inicio de sesión por token, aviso de cambios en tiempo real (WebSocket) y estado. Se niega a abrirse a la red sin usuarios o con contraseña provisional. *Las pantallas aún no se conectan a él.*
- **Respaldos** (`python -m tlapalero.respaldo crear | verificar | restaurar | limpiar`): copias consistentes y verificadas (sumas de control + auditoría íntegra), con copias extra (USB/nube) y retención diaria/semanal/mensual.
- **Instalación en el servidor**: `despliegue/GUIA_SERVIDOR.md` (Ubuntu Server LTS recomendado, red privada, pruebas de aceptación) y `despliegue/instalar_servidor.sh` (`--simular` para ver qué hace).
- Dependencias del servidor: `pip install -r requirements-server.txt`.

## Estructura

```
TlapaleroApp/
├── run_cli.py / run_gui.py
├── tlapalero/
│   ├── paths.py                 # rutas y carpeta de datos
│   ├── app.py                   # Aplicacion: guardado automático, deshacer, generar PDFs
│   ├── storage/                 # config_store (JSON atómico + respaldos) · price_store · negocio_store (SQLite) · migrar
│   ├── core/                    # LÓGICA SIN print/input (la comparten consola y GUI)
│   │   ├── catalogo.py          #   códigos, nombres, medidas, colores, validación
│   │   ├── gestion.py           #   materiales, subtipos, medidas, restricciones, colores…
│   │   ├── precios.py           #   propuestas (vista previa) → aplicar → deshacer
│   │   ├── cotizacion.py        #   cotización individual y masiva (PDF/JSON)
│   │   ├── inventario.py · ventas.py · factura.py   # existencias, alertas, pedidos, ventas, facturas
│   │   ├── barcodes.py · imagenes.py
│   │   └── pdf/                 #   catálogo · simplificado · lista de precios
│   ├── cli/                     # menús de consola
│   └── gui/                     # PySide6 (Catálogo, Precios, Cotizar, Productos, Configuración)
└── tests/                       # pruebas (ventas/inventario en test_negocio.py)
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
- Las pruebas de paridad con los PDFs del prototipo se saltan solas si no existe `BarCodeProyect/` (ya no está en el repo); las demás usan los precios guardados en `data/`.
- Inventario y ventas: un solo usuario a la vez (SQLite local); no hay devoluciones parciales (se cancela la venta completa) ni compras a proveedor más allá de «recibir pedido».
* La paridad de PDFs se verificó con una muestra (materiales 0, 3, 7 y A), no con los 1,538 códigos completos.
* La GUI se probó sin pantalla (capturas y pruebas automáticas); falta probarla a mano en tu WSL.
* El deshacer del catálogo vale solo durante la sesión actual (los respaldos cubren lo demás).
