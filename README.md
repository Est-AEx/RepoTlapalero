# TlapOS · RepoTlapalero

Sistema completo para una **tlapalería**: catálogo con códigos de barras y fotos, cotizaciones, inventario con alertas, pedidos a proveedores, ventas con IVA y descuento (a domicilio, a cuenta o con pago posterior), pagos pendientes de clientes y proveedores, tickets, claves SAT para facturar, usuarios con auditoría, un **servidor** para el negocio, programas de **escritorio** (Windows/Ubuntu), una **app Android** nativa y una **app web** para iPhone y cualquier navegador.

> El programa se llama **TlapOS** por omisión (el nombre se cambia en *Configuración → Apariencia*). El repo y las carpetas conservan el nombre «Tlapalero».

Toda la documentación está en español. Este archivo es el **mapa general**; el detalle de cada parte vive en los documentos que se enlazan abajo.

---

## 1. Qué hay en el repo

```
RepoTlapalero/
├── README.md                  ← este archivo (mapa general)
├── BITACORA.txt               ← historial completo: qué se pidió, hizo, probó y quedó pendiente
├── GUIA_SERVIDOR.md           ← copia de la guía de instalación del servidor (la original está en TlapaleroApp/despliegue/)
├── .gitattributes             ← las imágenes (jpg/jpeg/png) usan Git LFS
│
├── TlapaleroApp/              ← el programa en Python (núcleo + consola + GUI + servidor + app web)
│   ├── README.md              ← documentación detallada del programa
│   ├── BITACORA.txt           ← misma bitácora (se mantiene idéntica a la de la raíz)
│   ├── run_cli.py             ← arranca la consola
│   ├── run_gui.py             ← arranca la interfaz gráfica
│   ├── requirements*.txt      ← dependencias (base, GUI, servidor, desarrollo)
│   ├── tlapalero/             ← el código (ver sección 3)
│   ├── tests/                 ← pruebas automáticas
│   ├── despliegue/            ← kit para instalar el servidor en Ubuntu Server
│   ├── empaquetado/           ← instaladores: servidor (.run), escritorio Ubuntu/Windows y terminal (LEEME.md)
│   └── data/                  ← datos de ejemplo/iniciales: config.json, precios, fotos de productos
│
└── TlapaleroMovil/            ← app nativa Android (Kotlin + Jetpack Compose)
    ├── GUIA_APP_ANDROID.md    ← uso, compilación del APK y pruebas
    ├── app/                   ← código de la app y sus pruebas
    └── tools/                 ← utilidades de desarrollo (contratos, temas, servidor de pruebas)
```

---

## 2. Cómo encajan las piezas

```
                     ┌───────────────────────────────┐
  Computadoras  ───► │  TlapaleroApp  (Python)       │ ◄─── Consola (run_cli.py)
  del local          │  núcleo: catálogo, precios,   │ ◄─── Interfaz gráfica (run_gui.py)
                     │  inventario, ventas, SAT…     │
                     │  datos: SQLite + JSON         │
                     └──────────────┬────────────────┘
                                    │ mismas reglas, permisos y auditoría
                     ┌──────────────▼────────────────┐
  Teléfonos /  ────► │  Servidor (FastAPI)           │
  tabletas           │  python -m tlapalero.servidor │ ◄─── App Android (TlapaleroMovil)
                     │  API + eventos en tiempo real │
                     └───────────────────────────────┘
```

* **Consola y GUI comparten el mismo núcleo** (`core/` y `storage/`), por eso no pueden desincronizarse. Regla de oro: `core/` y `storage/` nunca importan `cli/` ni `gui/`.
* **El servidor** expone ese mismo núcleo por una API HTTP. La app Android no guarda datos del negocio: todo vive en el servidor.
* **Escritorio conectado al servidor:** la GUI de escritorio puede trabajar **contra el servidor** (diálogo «Cambiar conexión…» al iniciar sesión, o `--servidor DIRECCION`). Catálogo, precios, inventario, pedidos, clientes, usuarios, ventas, tickets y notas PDF, importar/exportar y pagos pendientes se leen y escriben en el servidor con los mismos permisos y auditoría; el catálogo y los precios se leen de una copia local que se baja sola cuando algo cambia. Sin conexión elegida, el programa sigue trabajando con sus datos locales como siempre. Detalle: `TlapaleroApp/empaquetado/LEEME.md` y `GUIA_SERVIDOR.md` §6g.
* **App web:** el propio servidor sirve una app web (`http://SERVIDOR:8765/app/`) que usa la misma API; se instala en la pantalla de inicio del iPhone. Ver sección 5b.

---

## 3. TlapaleroApp (Python)

### Instalación (Ubuntu / WSL)

```bash
cd TlapaleroApp
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt          # solo consola
pip install -r requirements-gui.txt      # consola + interfaz gráfica
pip install -r requirements-server.txt   # servidor (FastAPI + uvicorn)
pip install -r requirements-dev.txt      # pruebas
```

Python 3.12 o superior. Las imágenes usan **Git LFS**: instala `git lfs` antes de clonar para recibir las fotos de productos.

### Uso

```bash
python run_cli.py                 # consola (menú interactivo)
python run_gui.py                 # interfaz gráfica (PySide6)
python run_cli.py generar --formato lista --materiales 7-C --salida lista.pdf   # sin menú
python run_cli.py sembrar-root-provisional    # crea el usuario root provisional (solo si no hay usuarios)
python run_cli.py restablecer-root            # recupera el acceso del root (solo en la computadora del negocio)
```

Opciones comunes: `--datos RUTA` (otra carpeta de datos) o la variable `TLAPALERO_DATOS`.

### Funciones (menú de consola ↔ página de la GUI)

| # | Consola | GUI |
|---|---|---|
| 1 | Catálogo de códigos de barras (PDF normal/simplificado) | Catálogo |
| 2 | Cotización individual y masiva (PDF + JSON) | Cotizar |
| 3 | Lista de precios | Catálogo |
| 4–7 | Materiales, subtipos, medidas, restricciones | Productos |
| 8 | Precios: ver, editar, por %, precio fijo, sin precio, CSV; vista previa y deshacer | Precios |
| 9–14 | Colores, configuración especial, códigos agregados/evitados, general, resumen | Configuración |
| 15–16 | Deshacer último cambio · Respaldos y exportación | Configuración → Datos |
| 17 | Inventario y pedidos | Inventario (existencias, alertas, pedidos, ingreso de pedidos) |
| 18 | Ventas y facturas | Ventas |
| 19–20 | Clientes · Proveedores | Carteras |
| 21 | Exportar / importar todo (paquete) | Intercambio |
| 22 | Usuarios y seguridad | Usuarios · Auditoría |
| 23 | Claves SAT | Claves SAT |
| 24 | Códigos de barras de fabricantes | Códigos de barras |

Detalle de lo que hace cada bloque:

* **Catálogo y códigos:** esquema de código `material (1) + subtipo (2) + medida (1)`; 36 materiales, 1,296 subtipos y 1,538 códigos válidos calculados de las restricciones. «Crear» un material o subtipo es tomar una casilla libre del espacio ya reservado. PDFs con paridad verificada contra el prototipo original.
* **Precios:** SQLite con historial permanente; cambios masivos con vista previa y «deshacer último lote».
* **Inventario:** solo lo que das de alta se controla (existencia + mínimo propio o global). Alertas de *por agotarse* / *agotado* con cantidad sugerida de pedido. Escaneo: cada lectura suma +1.
* **Pedidos e ingreso de mercancía:** pedidos a proveedor; al recibir se coteja lo escaneado contra lo pedido: de más → se suma y se anota; faltante → el pedido sigue abierto con la etiqueta **FALTÓ MATERIAL** y texto para recordar al proveedor; fuera de pedido → se agrega y se anota.
* **Ventas:** misma búsqueda y precios que Cotizar; confirmar es atómico (folio + renglones + existencias); precios congelados; cancelación que regresa las piezas. Cada venta es *Público general* o *Factura* (exige cliente con RFC, razón social y CP fiscal).
* **IVA y descuento:** los precios **incluyen IVA** (16 % por defecto) y las ventas **en efectivo llevan 8 % de descuento**, calculado por renglón (ambos configurables).
* **Tickets y facturas:** nota de venta en PDF de rollo o texto para impresora térmica de **58 mm o 80 mm**; factura en PDF que es un **comprobante interno, no un CFDI**. La app **no timbra**: exporta los archivos y el corte de público general para timbrarlos en otra herramienta.
* **Claves SAT:** clave de producto por material y tipo de pieza con nivel de confianza, ajustable. **Son sugerencias: valídalas con tu contador.**
* **Carteras:** clientes y proveedores, importar/exportar `.csv`, `.xlsx`, `.json`.
* **Intercambio:** paquete `.zip` con configuración, precios, inventario, pedidos, carteras, datos del negocio y ventas; se puede simular antes de importar y siempre respalda el estado previo.
* **Códigos de fabricantes:** biblioteca independiente (Truper, etc.) cargable por CSV/Excel; un código nunca se repite (un choque lanza alarma y no pisa lo existente).
* **Apariencia y negocio:** 9 temas (claro, oscuro, medianoche, ferretería, bosque, contraste alto, océano, atardecer, arena), tamaño de letra y margen por computadora. El **nombre del programa, los datos del negocio, el descuento por efectivo y el logo** los define **solo el root** en el servidor y se ven igual en todos los dispositivos.

### Novedades (Fases 2 a 6)

* **Fotos de productos en el servidor (Fase 2).** Viven en `<datos>/imagenes/<ABREV>/<ABREV><subtipo>.jpg|png` y en `imagenes/AGREGADOS/<material>/<nombre>.*` (el servidor crea las carpetas al arrancar). Una foto sirve para todos los productos del mismo material y subtipo. **Solo el root** sube o cambia fotos (escritorio conectado, Android y app web); se validan (máx. 10 MB) y se reducen a 1600 px. Los demás dispositivos las bajan bajo demanda.
* **Catálogo en PDF desde el servidor (Fase 3).** `POST /catalogo/pdf`: lista de precios, catálogo con fotos o simplificado, de todos los materiales o de los que elijas, con o sin precios. Se genera uno a la vez (si hay otro en curso avisa). Botón en Android, app web y escritorio.
* **Clientes con crédito, direcciones y subrogados (Fase 4).**
  * *Crédito:* `sin crédito` (por omisión), `habilitado` o `a revisión`. Solo se cambia con su propia acción (no por importación) y queda en la auditoría.
  * *Direcciones:* hasta **3 por cliente**, con etiqueta, referencia y coordenadas opcionales; un botón abre el punto en el mapa (Google Maps o la app de mapas del teléfono).
  * *Subrogados:* personas autorizadas a recoger o pagar por el cliente.
* **Ventas a domicilio y pagos diferidos (Fase 5).** Al vender se elige *mostrador* o **domicilio** (requiere cliente con dirección), y el pago puede ser *pagado ahora*, **contra entrega** (solo domicilio), **a cuenta** (anticipo + fecha en que pagará) o **pago posterior** (fecha promesa). Las dos últimas exigen un cliente con crédito. Un cliente *a revisión* con pendientes pide **confirmación explícita** antes de venderle a crédito. El ticket y la nota PDF imprimen el envío, quién recoge, lo pagado, el saldo y la fecha promesa. Ambos también dicen **«Le atendió <usuario>»** (el usuario que hizo la venta; en las ventas anteriores a esta función no sale).
* **Pagos pendientes (Fase 6).**
  * *Clientes que nos deben:* saldo por venta, lo vencido, cobros parciales (cada uno con fecha, forma de pago y nota).
  * *Lo que debemos a proveedores:* se captura el **costo del pedido** y la fecha aproximada de pago, y se registran pagos parciales; avisa de pedidos recibidos sin costo.
  * Anular un pago es solo del **root**. Los cobros y pagos son idempotentes (un reintento por mala señal no duplica).
  * *Facturación:* ahora se pueden **reexportar** facturas ya exportadas («todas»), y la exportación avisa de las ventas que aún no están pagadas.
* **Base de datos:** el esquema pasa a la **versión 10** y migra solo al abrir (se respalda antes).

### Estructura del código

```
tlapalero/
├── app.py            # Aplicacion: guardado automático, deshacer, generar PDFs
├── paths.py          # rutas y carpeta de datos
├── respaldo.py       # respaldos (python -m tlapalero.respaldo ...)
├── storage/          # config_store (JSON atómico + respaldos) · price_store · negocio_store (SQLite) · migrar
├── core/             # lógica SIN print/input: catalogo, gestion, precios, cotizacion, inventario, ventas,
│                     #   factura, facturacion, ticket, sat, carteras, intercambio, usuarios, auditoria,
│                     #   recepciones, codigos_externos, preferencias, barcodes, imagenes, pagos, remoto, rpc_permitido, pdf/
├── cli/              # menús de consola
├── gui/              # PySide6: páginas (pages/), temas, apariencia, escaneo
├── servidor/         # web.py (app FastAPI, modos, control de origen) · rutas_negocio.py (API completa) · rutas_imagenes.py · rutas_rpc.py (escritorio conectado) · web_app/ (app web)
└── recursos/         # configuración inicial
```

### Dónde se guardan los datos

Carpeta de datos (por omisión `TlapaleroApp/data/`, o `TLAPALERO_DATOS`):

| Archivo | Contenido |
|---|---|
| `config.json` | Materiales, subtipos, medidas, restricciones, colores, márgenes, códigos especiales |
| `tlapalero.db` | Precios (SQLite) e historial de cambios |
| `negocio.db` | Inventario, pedidos, ventas, carteras, usuarios, auditoría (**no se sube a git**) |
| `preferencias.json` | Apariencia, por computadora |
| `respaldos/`, `salidas/` | Copias automáticas y PDFs generados (no se suben a git) |
| `imagenes/` | Fotos de productos. En el servidor: `<ABREV>/<ABREV><subtipo>.ext` y `AGREGADOS/` (Git LFS en el repo; en el escritorio conectado se guardan copias en `imagenes_servidor/`) |

Guardado automático (no existe «guardar y salir»), escritura atómica con recuperación desde el último respaldo válido, y deshacer en catálogo y precios.

### Seguridad

* Sin usuarios, el programa funciona sin login. Con el usuario **root** se activa el login.
* Contraseñas con `scrypt` y cambio obligatorio de contraseña temporal. **No hay límite de intentos de ingreso**: se puede intentar entrar las veces que sea (en la consola, el escritorio, el servidor, la app web y el teléfono) y ninguna cuenta ni dirección se bloquea. **Cada intento fallido sigue quedando en la auditoría** (`auth.login_fallido`), que el root puede revisar; ten en cuenta que sin límite una contraseña débil es adivinable, así que usa contraseñas largas.
* Todos los usuarios operan; solo el root administra usuarios, ve la **auditoría** (encadenada con hashes y verificable), importa paquetes completos y fuerza cancelaciones de ventas ya exportadas.
* **Root provisional:** `root` / `12345` es solo para el primer arranque. **Cámbialo de inmediato**; el servidor se niega a abrirse a la red mientras exista una contraseña provisional.
* Límite: los permisos los aplica la aplicación; en modo de escritorio local no protegen contra quien abra directamente los archivos de datos. La protección completa llega con el servidor.

---

## 4. Servidor

Se arranca con `python -m tlapalero.servidor` (en producción lo maneja el servicio `tlapalero-servidor` de systemd). Ofrece inicio de sesión por token, más de 100 rutas de API (inventario, ventas, pedidos, recepciones, precios, catálogo y su PDF, fotos, carteras con crédito/direcciones/subrogados, pagos pendientes, SAT, facturación, usuarios, auditoría, códigos de fabricantes, cotizaciones…), aviso de cambios en tiempo real (WebSocket `/eventos`) y estado (`/salud`, `/estado`). Con el servidor encendido, la documentación interactiva está en `http://SERVIDOR:8765/docs`. Las operaciones que no deben repetirse (ventas, cobros, pagos) llevan `solicitud_id` (reintento seguro). El escritorio conectado usa además `POST /rpc` y `POST /rpc/archivo` (lista cerrada de operaciones; el servidor nunca acepta rutas de archivos del cliente y `/rpc` no se permite desde la VPN).

### Modos del servidor

| | `local` (por omisión) | `red-privada` |
|---|---|---|
| Quién entra | Solo la red del local | La red del local **y** la VPN |
| Desde el local | Todo | Todo |
| Desde la VPN | Rechazado | **Solo consultar, cotizar, mover inventario y ver fotos** (sin ventas, cobros, precios, facturación, carteras, catálogo PDF ni usuarios) |
| Desde internet | Rechazado | Rechazado |

Se elige con `--modo` / `TLAPALERO_MODO`; el rango de la VPN con `--red-privada` / `TLAPALERO_RED_PRIVADA` (por omisión `100.64.0.0/10`, el de Tailscale; con WireGuard usa el tuyo). La clasificación es por **dirección de red**, no por usuario. Lo que llega por la VPN responde 403 con un mensaje claro.

### Instalación y respaldos

* Guía paso a paso: `TlapaleroApp/despliegue/GUIA_SERVIDOR.md` (sistema operativo recomendado, instalar Ubuntu Server LTS, modos, red privada, primer arranque, respaldos, pruebas de aceptación, mantenimiento, qué hacer si algo falla).
* Instalador de un solo archivo: `instalar-tlapos-servidor-<versión>.run` (se construye con `bash empaquetado/servidor/construir_instalador_servidor.sh` desde `TlapaleroApp`; ver `empaquetado/LEEME.md`).
* Script: `sudo bash despliegue/instalar_servidor.sh [--modo local|red-privada] [--red-privada CIDR] [--simular]`; instala dependencias, servicio systemd, respaldo diario con temporizador, actualizaciones automáticas y cortafuegos (`ufw`).
* Configuración: `/etc/tlapalero/servidor.env` (plantilla en `despliegue/servidor.env.ejemplo`).
* Respaldos: `python -m tlapalero.respaldo crear | verificar | restaurar | limpiar` (copias consistentes con sumas de control, retención diaria/semanal/mensual, copias extra a USB/nube).
* El servidor se niega a abrirse a la red sin usuarios creados o con contraseña provisional. El tráfico va por HTTP **sin TLS**: solo es aceptable dentro de la red del local o de una VPN que ya cifra. No lo expongas a internet.
* **Licencia de la VPN:** el plan gratuito de Tailscale es de «uso no comercial»; confirma sus términos antes de contar con él para un negocio. WireGuard propio (con una VPS) no tiene esa limitación.

---

## 5. TlapaleroMovil (app Android)

App **nativa** (Kotlin 2.0, Jetpack Compose, OkHttp, CameraX + ML Kit para escanear). Vende, cotiza, maneja inventario, pedidos e **Ingreso de pedidos con cámara**, catálogo (con **foto** del producto y botón de **catálogo en PDF**), precios, códigos de fabricantes, carteras (con **crédito, direcciones con mapa y subrogados**), SAT, facturación (con reexportar), usuarios y auditoría. En Vender elige **envío a domicilio** y el **estado de pago** (contra entrega, anticipo, pago posterior), y la sección **Pagos pendientes** lleva cobros y pagos a proveedores. El root puede subir la foto de un producto desde el teléfono. APK actual: **0.5.0** (`versionCode` 5). No guarda datos del negocio en el teléfono: si no hay conexión, avisa y no deja vender. Cuando entra por la VPN (modo `red-privada`) oculta «Vender» y avisa que solo puede cotizar e inventariar.

Se queda en la computadora: editar la *estructura* del catálogo (materiales, tipos, medidas, colores).

Uso, compilación del APK y pruebas: `TlapaleroMovil/GUIA_APP_ANDROID.md`. Herramientas de desarrollo en `TlapaleroMovil/tools/`: `generar_contrato.py` (captura respuestas reales del servidor como contratos de prueba), `generar_temas.py`, `servidor_pruebas.py`.

### 5b. App web (iPhone y cualquier navegador)

Se abre en `http://SERVIDOR:8765/app/` (en iPhone: Compartir → *Agregar a pantalla de inicio*). No guarda datos del negocio. Tiene las mismas funciones que la app Android. Abajo: **Inicio · Vender/Cotizar · Inventario · ☰ Más**.

* **🏠 Inicio:** resumen del día, alertas de stock, recordatorios de pedidos a proveedores y accesos rápidos.
* **🛒 Vender / 🔎 Cotizar:** busca por nombre, código o código de barras (📷 con la cámara si el navegador la permite), arma la cotización, ve la **foto** del producto (el root puede subirla), genera el **catálogo en PDF** y, en el local, registra la venta con **cliente, domicilio y estado de pago** (contra entrega, anticipo, pago posterior).
* **📦 Inventario:** existencias (escanear, alta, entrada, salida, conteo, mínimos), alertas, por pedir, pedidos a proveedores, **ingreso de mercancía** (con nota obligatoria si hay diferencias) y sugerencias de stock.
* **☰ Más → Ventas y clientes:** *Ventas* (filtros, detalle, ticket PDF o texto, nota, cobros, cancelar), *Pagos* (nos deben / debemos), *Clientes* (datos fiscales, crédito, direcciones con mapa, subrogados) y *Proveedores*.
* **☰ Más → Productos:** *Catálogo* (explorar por material, tipo y medida, ficha con foto), *Precios* (uno por uno o cambio masivo con vista previa y deshacer) y *Códigos de fabricantes* (alta, vincular, importar CSV con simulación).
* **☰ Más → Administración:** *Claves SAT*, *Facturación* (exportar para timbrar), *Usuarios y auditoría* (solo root) y *Negocio y logo* (solo root edita).
* **👤 Cuenta:** cambiar contraseña, tema de pantalla (6 temas, por dispositivo) y salir.

Por la VPN solo se ven Inicio, Cotizar, Inventario, Catálogo (solo lectura), Códigos de fabricantes y Cuenta; ventas, precios, facturas y usuarios requieren estar en el local. La cámara del navegador exige HTTPS o `localhost`; sin ella se escribe el código.

### 5c. Fotos de productos

No están en el repositorio. Tu carpeta en la PC es la original y `TlapaleroApp\herramientas\subir-imagenes.ps1` la revisa, la copia al servidor (`/var/lib/tlapalero/imagenes`) y reinicia el servicio. Detalle y estructura de carpetas: `GUIA_SERVIDOR.md` §6i.

---

## 6. Pruebas

```bash
cd TlapaleroApp
QT_QPA_PLATFORM=offscreen python -m pytest tests -q
```

* **Python:** 503 pruebas pasan, 7 se omiten (las de paridad con el prototipo original se saltan solas si no existe `BarCodeProyect/`).
* **Android:** pruebas unitarias de API, contratos contra JSON reales del servidor y temas (`ApiTest`, `ContratoTest`, `TemasTest`).
* **App web:** pruebas de que la sintaxis JavaScript es válida y de que cada ruta que usa existe en el servidor; además se recorrió a mano en un navegador real (iniciar sesión con muchos intentos fallidos, cliente con dirección, venta a domicilio con pago posterior, cobro parcial, foto y subida de foto).
* Cubren persistencia, errores, deshacer, consola, GUI sin pantalla, ventas/inventario, API completa, modos del servidor, respaldos, usuarios/auditoría, escritorio conectado (con un servidor real por red local), fotos, crédito/direcciones/subrogados y pagos pendientes.

---

## 7. Estado honesto: qué está probado y qué no

**Probado automáticamente:** núcleo, consola, GUI (sin pantalla), API, modos del servidor, escritorio conectado a un servidor real por red local, fotos, crédito/direcciones/subrogados, ventas a domicilio y pagos, contratos de la app Android y compilación del APK de depuración. La app web se probó además en un navegador real.

**No probado todavía:**
* Instalación real en Ubuntu Server (ni el instalador `.run`) y funcionamiento con la red del local.
* Tailscale / WireGuard reales (la dirección que ve el servidor debe ser la de la VPN; sin NAT de subredes ni nodos de salida).
* El APK en un teléfono físico (cámara, foto, mapa, carrito con domicilio, pagos pendientes). Las pantallas nuevas de Android no tienen pruebas de interfaz.
* `PantallasTest` de Android (escrita pero nunca ejecutada: faltó descargar una dependencia de Robolectric).
* La GUI de escritorio usada por una persona, en Windows y conectada por Wi-Fi; los compilados de Windows; la impresora térmica.
* El catálogo en PDF con miles de productos; la app web en un iPhone real (cámara por HTTPS).

**Pendiente:**
* Elegir y configurar la VPN definitiva.
* Cambiar la contraseña del root provisional.
* Confirmar los supuestos del descuento de 8 % en efectivo con el contador.
* Respaldos y restauración, y deshacer del catálogo, desde el escritorio conectado (hoy se hacen en el servidor).
* Pantallas de facturación, precios y usuarios en la app web.
* Consolidar los tres generadores de PDF (código repetido) en una clase base.

---

## 8. Limitaciones conocidas

* 34 combinaciones de subtipo con `¼ ½ ¾` no llevan código de barras de subtipo (Code128 solo admite ASCII; el prototipo tiene el mismo problema).
* Sin devoluciones parciales: se cancela la venta completa.
* Con escritorio **local** (sin conectarse al servidor), SQLite admite un solo usuario a la vez; para trabajar varias personas a la vez se usa el escritorio conectado al servidor.
* Sin límite de intentos de ingreso (decisión del dueño): la protección contra adivinar contraseñas es la auditoría y elegir contraseñas largas.
* Las facturas son comprobantes internos, no CFDI.
* El deshacer del catálogo vale solo durante la sesión (los respaldos cubren lo demás).

---

## 9. Bitácora

`BITACORA.txt` registra cada entrega con: qué se pidió, qué se hizo, qué se probó, qué se descubrió y qué queda pendiente, más el diseño multiusuario/nube y el análisis de lenguajes para sincronización.

| Entrada | Tema |
|---|---|
| 001 | Revisión del repo y base de pruebas |
| 002 | Inventario, alertas, pedidos, ventas, nota de venta |
| 003 | Carteras, intercambio, tickets, facturación, diseño multiusuario/nube |
| 004 | Usuarios, login, root y auditoría; rendimiento |
| 005 | Root provisional, IVA/descuento, claves SAT, análisis de sincronización |
| 006 | Sistema operativo del servidor, servidor (1.ª rebanada), respaldos |
| 007 | Pulido del programa base: TlapOS, temas, margen, existencia, códigos de fabricantes |
| 008 | Pedidos realizados e «Ingreso de pedidos» |
| 009 | API completa del servidor y app Android nativa |
| 010 | Modos del servidor: local y red privada |
| 011 | Empaquetado: instaladores de escritorio, servidor y APK |
| 012 | Recuperación total de usuarios («reiniciar-usuarios») |
| 013 | Notas de producto, icono, terminales SSH y servidor robusto |
| 014 | App web para iPhone y navegadores |
| 015 | Sugerencias de stock |
| 016 | Fase 1: datos del negocio y logo solo del root, temas nuevos |
| 017–019 | Escritorio conectado al servidor (pasos 1 a 3) |
| 020 | Fases 2 a 6: fotos, catálogo PDF, crédito/direcciones/subrogados, domicilio y pagos diferidos, pagos pendientes |
| 021 | Sin límite de intentos de ingreso y app web con las Fases 2 a 6 |
| 022 | App web completa (paridad con Android) |
| 023 | Flujo de trabajo de las fotos (fuera del repositorio) |
| 024 | «Le atendió <usuario>» en el ticket y en la nota de venta |

---

## 10. Por dónde empezar

1. **Probar el programa en una PC:** sección 3 (instalar y correr `run_gui.py`).
2. **Montar el servidor del local:** `TlapaleroApp/despliegue/GUIA_SERVIDOR.md` (o el instalador `.run`).
3. **Usar el teléfono:** `TlapaleroMovil/GUIA_APP_ANDROID.md`.
4. **Entender qué se decidió y por qué:** `BITACORA.txt`.
