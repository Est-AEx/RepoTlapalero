# TlapOS · RepoTlapalero

Sistema completo para una **tlapalería**: catálogo con códigos de barras, cotizaciones, inventario con alertas, pedidos a proveedores, ventas con IVA y descuento, tickets, claves SAT para facturar, usuarios con auditoría, un **servidor** para el negocio y una **app Android** nativa.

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
├── TlapaleroApp/              ← el programa en Python (núcleo + consola + GUI + servidor)
│   ├── README.md              ← documentación detallada del programa
│   ├── BITACORA.txt           ← misma bitácora (se mantiene idéntica a la de la raíz)
│   ├── run_cli.py             ← arranca la consola
│   ├── run_gui.py             ← arranca la interfaz gráfica
│   ├── requirements*.txt      ← dependencias (base, GUI, servidor, desarrollo)
│   ├── tlapalero/             ← el código (ver sección 3)
│   ├── tests/                 ← pruebas automáticas
│   ├── despliegue/            ← kit para instalar el servidor en Ubuntu Server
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
* **Estado actual de la conexión:** hoy **solo la app Android y la API** usan el servidor. Los programas de escritorio (GUI y consola) todavía trabajan sobre sus propios datos locales; conectarlos al servidor es la fase pendiente **F3'** (con indicadores «Sincronizando…» / «Sin conexión»).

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
* **Apariencia:** 6 temas (claro, oscuro, medianoche, ferretería, bosque, contraste alto), tamaño de letra, margen y nombre del programa.

### Estructura del código

```
tlapalero/
├── app.py            # Aplicacion: guardado automático, deshacer, generar PDFs
├── paths.py          # rutas y carpeta de datos
├── respaldo.py       # respaldos (python -m tlapalero.respaldo ...)
├── storage/          # config_store (JSON atómico + respaldos) · price_store · negocio_store (SQLite) · migrar
├── core/             # lógica SIN print/input: catalogo, gestion, precios, cotizacion, inventario, ventas,
│                     #   factura, facturacion, ticket, sat, carteras, intercambio, usuarios, auditoria,
│                     #   recepciones, codigos_externos, preferencias, barcodes, imagenes, pdf/
├── cli/              # menús de consola
├── gui/              # PySide6: páginas (pages/), temas, apariencia, escaneo
├── servidor/         # web.py (app FastAPI, modos, control de origen) · rutas_negocio.py (API completa)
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
| `imagenes/` | Fotos de productos (Git LFS) |

Guardado automático (no existe «guardar y salir»), escritura atómica con recuperación desde el último respaldo válido, y deshacer en catálogo y precios.

### Seguridad

* Sin usuarios, el programa funciona sin login. Con el usuario **root** se activa el login.
* Contraseñas con `scrypt`, bloqueo tras 5 intentos fallidos, cambio obligatorio de contraseña temporal.
* Todos los usuarios operan; solo el root administra usuarios, ve la **auditoría** (encadenada con hashes y verificable), importa paquetes completos y fuerza cancelaciones de ventas ya exportadas.
* **Root provisional:** `root` / `12345` es solo para el primer arranque. **Cámbialo de inmediato**; el servidor se niega a abrirse a la red mientras exista una contraseña provisional.
* Límite: los permisos los aplica la aplicación; en modo de escritorio local no protegen contra quien abra directamente los archivos de datos. La protección completa llega con el servidor.

---

## 4. Servidor

Se arranca con `python -m tlapalero.servidor` (en producción lo maneja el servicio `tlapalero-servidor` de systemd). Ofrece inicio de sesión por token, ~75 rutas de API (inventario, ventas, pedidos, recepciones, precios, catálogo, carteras, SAT, facturación, usuarios, auditoría, códigos de fabricantes, cotizaciones…), aviso de cambios en tiempo real (WebSocket `/eventos`) y estado (`/salud`, `/estado`). Con el servidor encendido, la documentación interactiva está en `http://SERVIDOR:8765/docs`. Las operaciones que no deben repetirse llevan `solicitud_id` (reintento seguro).

### Modos del servidor

| | `local` (por omisión) | `red-privada` |
|---|---|---|
| Quién entra | Solo la red del local | La red del local **y** la VPN |
| Desde el local | Todo | Todo |
| Desde la VPN | Rechazado | **Solo consultar, cotizar y mover inventario** (sin ventas, precios, facturación, carteras ni usuarios) |
| Desde internet | Rechazado | Rechazado |

Se elige con `--modo` / `TLAPALERO_MODO`; el rango de la VPN con `--red-privada` / `TLAPALERO_RED_PRIVADA` (por omisión `100.64.0.0/10`, el de Tailscale; con WireGuard usa el tuyo). La clasificación es por **dirección de red**, no por usuario. Lo que llega por la VPN responde 403 con un mensaje claro.

### Instalación y respaldos

* Guía paso a paso: `TlapaleroApp/despliegue/GUIA_SERVIDOR.md` (sistema operativo recomendado, instalar Ubuntu Server LTS, modos, red privada, primer arranque, respaldos, pruebas de aceptación, mantenimiento, qué hacer si algo falla).
* Script: `sudo bash despliegue/instalar_servidor.sh [--modo local|red-privada] [--red-privada CIDR] [--simular]`; instala dependencias, servicio systemd, respaldo diario con temporizador, actualizaciones automáticas y cortafuegos (`ufw`).
* Configuración: `/etc/tlapalero/servidor.env` (plantilla en `despliegue/servidor.env.ejemplo`).
* Respaldos: `python -m tlapalero.respaldo crear | verificar | restaurar | limpiar` (copias consistentes con sumas de control, retención diaria/semanal/mensual, copias extra a USB/nube).
* El servidor se niega a abrirse a la red sin usuarios creados o con contraseña provisional. El tráfico va por HTTP **sin TLS**: solo es aceptable dentro de la red del local o de una VPN que ya cifra. No lo expongas a internet.
* **Licencia de la VPN:** el plan gratuito de Tailscale es de «uso no comercial»; confirma sus términos antes de contar con él para un negocio. WireGuard propio (con una VPS) no tiene esa limitación.

---

## 5. TlapaleroMovil (app Android)

App **nativa** (Kotlin 2.0, Jetpack Compose, OkHttp, CameraX + ML Kit para escanear). Vende, cotiza, maneja inventario, pedidos e **Ingreso de pedidos con cámara**, catálogo, precios, códigos de fabricantes, carteras, SAT, facturación, usuarios y auditoría. No guarda datos del negocio en el teléfono: si no hay conexión, avisa y no deja vender. Cuando entra por la VPN (modo `red-privada`) oculta «Vender» y avisa que solo puede cotizar e inventariar.

Se queda en la computadora: editar la *estructura* del catálogo (materiales, tipos, medidas, colores) y generar el catálogo en PDF.

Uso, compilación del APK y pruebas: `TlapaleroMovil/GUIA_APP_ANDROID.md`. Herramientas de desarrollo en `TlapaleroMovil/tools/`: `generar_contrato.py` (captura respuestas reales del servidor como contratos de prueba), `generar_temas.py`, `servidor_pruebas.py`.

---

## 6. Pruebas

```bash
cd TlapaleroApp
QT_QPA_PLATFORM=offscreen python -m pytest tests -q
```

* **Python:** 354 pruebas pasan, 7 se omiten (las de paridad con el prototipo original se saltan solas si no existe `BarCodeProyect/`).
* **Android:** 21 pruebas unitarias (API, contratos contra JSON reales del servidor, temas).
* Cubren persistencia, errores, deshacer, consola, GUI sin pantalla, ventas/inventario, API completa, modos del servidor, respaldos y usuarios/auditoría.

---

## 7. Estado honesto: qué está probado y qué no

**Probado automáticamente:** núcleo, consola, GUI (sin pantalla), API, modos del servidor, contratos de la app Android, compilación del APK de depuración.

**No probado todavía:**
* Instalación real en Ubuntu Server y funcionamiento con la red del local.
* Tailscale / WireGuard reales (la dirección que ve el servidor debe ser la de la VPN; sin NAT de subredes ni nodos de salida).
* El APK en un teléfono físico, incluida la cámara.
* `PantallasTest` de Android (escrita pero nunca ejecutada: faltó descargar una dependencia de Robolectric).
* La GUI de escritorio a mano en WSL/Windows.

**Pendiente:**
* **F3':** conectar la GUI y la consola de escritorio al servidor.
* Elegir y configurar la VPN definitiva.
* Confirmar los supuestos del descuento de 8 % en efectivo con el contador.
* Pedidos fuera del paquete de intercambio.
* Consolidar los tres generadores de PDF (código repetido) en una clase base.

---

## 8. Limitaciones conocidas

* 34 combinaciones de subtipo con `¼ ½ ¾` no llevan código de barras de subtipo (Code128 solo admite ASCII; el prototipo tiene el mismo problema).
* Sin devoluciones parciales: se cancela la venta completa.
* Con escritorio local, SQLite admite un solo usuario a la vez; la multiusuario real llega con la fase F3'.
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

---

## 10. Por dónde empezar

1. **Probar el programa en una PC:** sección 3 (instalar y correr `run_gui.py`).
2. **Montar el servidor del local:** `TlapaleroApp/despliegue/GUIA_SERVIDOR.md`.
3. **Usar el teléfono:** `TlapaleroMovil/GUIA_APP_ANDROID.md`.
4. **Entender qué se decidió y por qué:** `BITACORA.txt`.
