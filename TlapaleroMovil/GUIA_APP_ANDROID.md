# TlapOS móvil — app Android (teléfono y tableta)

App **nativa** (Kotlin + Jetpack Compose) con interfaz propia para móvil. Habla con el **servidor TlapOS** del negocio
(el mismo que usan las computadoras): no guarda datos del negocio en el teléfono. Si no hay conexión, avisa y no deja
vender ni registrar (así nunca hay datos divididos entre dos lugares).

## Qué hace

| Sección | Qué puedes hacer desde el teléfono/tableta |
|---|---|
| **Inicio** | Resumen de hoy, alertas de inventario, recordatorios a proveedores (faltó material), acceso directo a **Ingreso de pedidos**. |
| **Inventario › Ingreso de pedidos** | Elegir a qué pedido corresponde la llegada (o «sin pedido»), **escanear con la cámara** o teclear, cotejar contra lo pedido (llegó todo / falta / de más / fuera de pedido), confirmar. Lo que llega de más o fuera de pedido queda en el registro; lo que falta deja el pedido abierto con **FALTÓ MATERIAL** y recordatorio. Código de barras desconocido → se vincula ahí mismo a un artículo. |
| **Inventario › Existencias** | Lista, ajustes (+/−), conteo físico, mínimo propio, movimientos, **Escanear +1** (cada lectura suma una pieza). |
| **Inventario › Alertas / Por pedir / Pedidos realizados** | Alertas, lista de lo que hay que pedir, crear pedido a proveedor, ver detalle y registro, recordar al proveedor (comparte el texto), dar por cerrado, cancelar. |
| **Vender / Cotizar** | Carrito con escaneo o búsqueda; el servidor calcula IVA incluido y descuento por efectivo; formas de pago; cliente de la cartera y factura; ticket 58/80 mm en PDF o texto, nota de venta, cotización en PDF. |
| **Ventas** | Historial por periodo, resumen, detalle, tickets, cancelar (con motivo). |
| **Catálogo** | Búsqueda por nombre/código/código de barras, explorar material → tipo → medida, ficha con precio, existencia, SAT, códigos de fabricantes; alta en inventario. |
| **Precios** | Cambio individual y masivo (con vista previa), deshacer el último lote, artículos sin precio. |
| **Códigos de fabricantes** | Registrar, vincular/desvincular, eliminar (el servidor avisa si el código ya existe). |
| **Clientes y proveedores** | Altas, edición, datos fiscales, activar/desactivar, llamar. |
| **Claves SAT / Facturación** | Ver y corregir claves, pendiente de facturar, exportar archivos (.zip) para timbrar en otra herramienta. |
| **Usuarios y auditoría** (solo root) | Altas, contraseñas, bitácora y verificación de integridad. |
| **Ajustes** | Tema (6), datos del negocio, IVA/descuento, ancho de ticket, cambiar contraseña, cerrar sesión. |

**Se queda en la computadora** (el servidor no lo expone todavía): editar la *estructura* del catálogo (materiales, tipos,
medidas, colores) y generar el catálogo en PDF.

## Usarla

1. El teléfono/tableta debe estar en la **red privada (VPN)** del negocio — igual que las computadoras.
2. Instala el APK (ver abajo), ábrela, escribe la **dirección del servidor** (ej. `100.64.0.5:8000`), pulsa «Probar conexión».
3. Entra con tu usuario. Si la contraseña es provisional te pedirá cambiarla.
4. La app se actualiza sola cuando alguien más cambia algo (indicador «Sincronizando…» / «Sin conexión»).

> La conexión va por HTTP **dentro de la VPN** (que ya la cifra). No expongas el servidor a internet sin TLS.

## Compilar el APK

Requisitos: JDK 17 o 21 y Android SDK (plataforma 35, build-tools 35). Lo más fácil: abrir la carpeta `TlapaleroMovil`
con **Android Studio** y pulsar *Build › Build APK(s)*. Por línea de comandos:

```bash
cd TlapaleroMovil
echo "sdk.dir=/ruta/al/Android/Sdk" > local.properties      # solo la primera vez
gradle :app:assembleDebug                                     # (o ./gradlew si generas el wrapper: gradle wrapper)
# APK: app/build/outputs/apk/debug/app-debug.apk
```

Instalar: copia el `.apk` al teléfono y ábrelo (permite «instalar apps desconocidas»), o con cable `adb install -r app-debug.apk`.
Para una versión firmada de producción: *Build › Generate Signed App Bundle / APK* en Android Studio.

## Pruebas

```bash
cd TlapaleroMovil
python tools/generar_contrato.py            # regraba las respuestas REALES del servidor en app/src/test/resources/contrato
gradle :app:testDebugUnitTest               # contrato, cliente HTTP, contraste de temas

# Pantallas reales contra un servidor real (sin emulador). OJO: estas pruebas están escritas pero NUNCA se han ejecutado
# (aquí se bloqueó la descarga del runtime de Robolectric); la primera vez pueden necesitar ajustes. Sin TLAPOS_URL se omiten.
python tools/servidor_pruebas.py 8765 &     # servidor con datos de ejemplo
TLAPOS_URL=http://127.0.0.1:8765 gradle :app:testDebugUnitTest --tests '*PantallasTest*'
```

Si cambias el servidor (nuevo campo, otro nombre), `generar_contrato.py` + las pruebas de contrato te avisan antes de
que se rompa en el teléfono. `tools/generar_temas.py` regenera `Temas.kt` desde el escritorio (mismos 6 temas).

## Lo que NO se ha probado (decirlo claro)

- En un teléfono o tableta **reales** ni en emulador (aquí no hay). Las pruebas de pantallas con Robolectric están escritas pero no se han podido ejecutar.
- La instalación del APK: solo se verificó que compila y se empaqueta.
- La **cámara** leyendo etiquetas (ML Kit está integrado y la lógica de lectura repetida está pensada, pero no hay cámara aquí).
- Lectores Bluetooth/pistola: funcionan como teclado (escriben el código y dan Enter) en el campo «Código de barras o interno».
- Impresión directa: la app comparte el ticket como PDF/texto; para impresora térmica usa la app de tu impresora o el escritorio.
