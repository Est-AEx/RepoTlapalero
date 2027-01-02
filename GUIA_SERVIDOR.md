# Guía del servidor de la tlapalería

> **Estado real hoy (léelo primero):** el servidor ya **inicia sesión, avisa cambios en tiempo real y hace respaldos verificados**.
> Las pantallas de las cajas **todavía no se conectan a él** (es la siguiente fase). Instalar esto ahora deja listos el sistema,
> la red privada y los respaldos; mientras tanto el programa se sigue usando en una sola computadora como hasta ahora.

---------------------------------------------------------------------------------------------------

## 1. Sistema operativo recomendado

**Ubuntu Server 26.04 LTS** (64 bits, *sin escritorio*).

| Opción | Veredicto | Por qué |
|---|---|---|
| **Ubuntu Server 26.04 LTS** | ✅ **Recomendada** | Salió el 23-abr-2026 y recibe actualizaciones de seguridad **hasta 2031**: la instalas hoy y no tienes que reinstalar en 5 años. Trae Python 3.13. **Verificado:** las 209 pruebas del programa pasan con Python 3.13 (y con 3.12). Sin escritorio es liviana (el servidor oficial pide ~1.5 GB de RAM; en uso normal suele quedarse por debajo de 1 GB, valor típico, no medido en tu equipo) y arranca en segundos. Todo el mundo la documenta: Tailscale, WireGuard, respaldos… |
| Ubuntu Server 24.04 LTS | ✅ Alternativa | Misma familia, Python 3.12 (la versión con la que más he probado). Soporte estándar hasta **2029**. Elígela si tu PC es muy vieja o si prefieres una versión con más tiempo en la calle. |
| Debian 13 | ➖ Válida | Igual de estable y muy liviana. Elígela solo si ya la conoces; hay menos guías en español y el script está pensado para Ubuntu. |
| Windows 10/11 | ❌ | Más pesado, reinicios forzados por actualizaciones, licencia, y hay que domar servicios y permisos a mano. |
| WSL2 como servidor | ❌ | Su red está “detrás” de Windows: complica el acceso desde otras PCs y **no arranca solo** al encender la máquina. |
| Proxmox, TrueNAS, Docker, Alpine, NixOS… | ❌ | Complejidad que no necesitas para un solo servicio; si algo falla, casi nadie podrá ayudarte rápido. |

**Hardware mínimo cómodo:** cualquier PC x86-64 de los últimos ~10 años · **4 GB de RAM** (8 GB sobrado) · **SSD** de 120 GB o más
(el disco duro mecánico funciona, pero tarda más en cada venta y falla más) · **cable de red** (no Wi-Fi) · un **no-break (UPS)**.
Una laptop también sirve: su batería hace de mini no-break (en Ubuntu Server, ignora el cierre de tapa con `HandleLidSwitch=ignore` en `/etc/systemd/logind.conf`).

---------------------------------------------------------------------------------------------------

## 2. Antes de instalar: la computadora

**En el BIOS/UEFI** (se entra con F2, F10, F12 o Supr al encender; el nombre cambia según la marca):
1. **Restore on AC Power Loss / After Power Failure = Power On** (o “Last State”). Es lo más importante: si se va la luz y vuelve, la PC debe encender sola.
2. Desactiva el ahorro de energía agresivo de disco/tarjeta de red (“ErP/EuP”, “Deep sleep”) si te da problemas con Wake/Restore.
3. Orden de arranque: primero el disco interno (después de instalar).

**No-break (UPS):** conecta la PC (y el módem/router si puedes). Un modelo de 600–1000 VA da de 10 a 30 minutos a una PC pequeña. Si es USB, luego se puede configurar el apagado ordenado con NUT (`apt install nut`).

---------------------------------------------------------------------------------------------------

## 3. Instalar Ubuntu Server 26.04 LTS paso a paso

(Las pantallas pueden variar un poco entre versiones del instalador.)

1. En otra computadora descarga **“Ubuntu Server 26.04 LTS”** desde ubuntu.com/download/server. Comprueba la suma SHA-256 que publican.
2. Grábala en una memoria USB de 8 GB o más con **balenaEtcher** o **Rufus**.
3. Conecta la PC por cable, mete la USB y arranca desde ella (F12/F10/Esc, según la marca).
4. En el instalador: idioma **English** (los mensajes de error son más fáciles de buscar) · teclado **Spanish (Latin American)** · tipo de instalación **Ubuntu Server** (no “minimized”).
5. **Red:** déjala en DHCP (después le reservas una IP fija en el router).
6. **Disco:** *Use an entire disk*. **No** actives el cifrado de todo el disco (te pediría una contraseña en cada reinicio y, tras un apagón, el servidor se quedaría esperando en la pantalla negra). La protección ante robo está en los respaldos cifrados y en que el servidor no se abre a internet.
7. **Perfil:** nombre del servidor `tlapalero-srv`, un usuario administrador (por ejemplo `admin`) y una contraseña larga y única. Anótala en un lugar seguro.
8. **Ubuntu Pro:** omitir. **OpenSSH server:** ✅ *Install* (para administrarlo sin teclado). **Featured snaps:** no marcar nada.
9. Termina, quita la USB y reinicia. Entra con tu usuario y corre:
   ```bash
   sudo apt update && sudo apt full-upgrade -y
   sudo timedatectl set-timezone America/Mexico_City      # cambia si estás en otra zona horaria
   sudo reboot
   ```
10. En el router, **reserva una IP fija** para esta PC (así no cambia sola).

---------------------------------------------------------------------------------------------------

## 3b. Dos modos de servidor: «local» y «red privada»

El servidor puede estar **en el local** (recomendado: las ventas no dependen de internet) y trabajar en uno de dos modos
(se elige al instalar con `--modo`, o después en `/etc/tlapalero/servidor.env` → `TLAPALERO_MODO`):

| | `local` (por omisión) | `red-privada` |
|---|---|---|
| Quién entra | Solo equipos de la red del local (Wi-Fi/cable) | La red del local **y** la VPN |
| Desde el local | Todo | Todo (ventas, precios, facturas, usuarios…) |
| Desde la VPN | Rechazado | **Solo consultar, cotizar y mover inventario** (ajustes, conteos, escaneo, ingreso de pedidos). Sin ventas, cancelaciones, precios, facturación, carteras ni usuarios |
| Internet abierto | Rechazado | Rechazado |
| `TLAPALERO_ESCUCHAR` | La IP fija del servidor en el local | `0.0.0.0` (el servidor mismo clasifica cada conexión por su origen; el cortafuegos solo abre lo necesario) |

La clasificación es por dirección de origen: lo que llega desde el rango de la VPN (`TLAPALERO_RED_PRIVADA`, por omisión
`100.64.0.0/10` de Tailscale; con WireGuard pon el tuyo, p. ej. `10.8.0.0/24`) cuenta como «remoto». Las apps ya lo saben:
la app Android oculta «Vender» y muestra un aviso cuando entras por la VPN.

> **Sobre la licencia de Tailscale:** su plan gratuito dice «uso no comercial». Que desde la VPN no se vendan cosas no
> necesariamente lo vuelve no comercial (es el mismo negocio). Confírmalo con Tailscale (tailscale.com/pricing y sus
> términos) antes de contar con que sea gratis; **WireGuard** no tiene ese problema.

Cambiar de modo después: editar `servidor.env` y `sudo systemctl restart tlapalero-servidor`; si pasas a `red-privada`,
además abre el puerto en la VPN: `sudo ufw allow in on tailscale0 to any port 8765 proto tcp`.

---------------------------------------------------------------------------------------------------

## 4. La red privada (solo para el modo `red-privada`: gente fuera del local)

Todas las computadoras —las del local, las 2 remotas y el servidor— entran a una **red privada cifrada**. Así **no abres puertos en el router de tu casa**, no necesitas IP fija y el servidor no es visible desde internet.

```
 [4 cajas en el local] ──┐
 [2 cajas remotas]     ──┼── red privada cifrada (VPN) ──► [servidor en tu casa]
 [tu PC de administración]┘
```

**Opciones**

| Opción | Costo/mantenimiento | Notas |
|---|---|---|
| **A. Tailscale** | Lo más fácil. Su plan gratuito *Personal* es **solo para uso no comercial**; una tlapalería es un negocio, así que necesitas un plan de pago. Revisa el precio vigente en tailscale.com/pricing. | Instalas, inicias sesión y funciona, incluso detrás de routers difíciles. Recomendada si no quieres administrar nada. |
| **B. WireGuard propio + VPS pequeña** | Una VPS barata (unos pocos dólares al mes) como “punto de encuentro” + algo de configuración. | Sin cuota por usuario. Más trabajo inicial. |
| **C. Mover el servidor a una VPS** | Igual costo que B, pero sin depender de la luz ni del internet de tu casa. | Es lo mismo que el plan de “pasar a la nube”. El mismo script sirve. |

**Si eliges Tailscale (A):**
1. En el servidor: `curl -fsSL https://tailscale.com/install.sh | sh` y luego `sudo tailscale up`. Abre el enlace que muestra e inicia sesión.
2. En el panel de administración (login.tailscale.com) → *Machines* → el servidor → **Disable key expiry** (si no, un día dejaría de conectarse solo).
3. Instala Tailscale en cada caja (Windows) y en tu PC. Las cajas **no deben usar tu cuenta de administrador**: usa claves de registro con etiquetas.
4. Limita quién puede hablar con quién (política de acceso; ejemplo orientativo, revisa la sintaxis vigente en la documentación):
   ```json
   {
     "tagOwners": { "tag:servidor": ["autogroup:admin"], "tag:caja": ["autogroup:admin"] },
     "acls": [
       { "action": "accept", "src": ["tag:caja"],        "dst": ["tag:servidor:8765"] },
       { "action": "accept", "src": ["autogroup:admin"], "dst": ["tag:servidor:*"]    }
     ]
   }
   ```
   Así las cajas solo llegan al puerto del programa (8765), no a SSH ni a nada más.
5. Anota la dirección del servidor: `tailscale ip -4` (empieza con `100.`).

El tráfico dentro de la red privada ya va cifrado, por eso el programa usa `http://` interno sin problema.

**Importante sobre disponibilidad:** con el servidor en tu casa, **las 4 cajas del local dependen de tu internet y tu luz**, no solo del internet del local. Si se cae alguno de los dos, no se puede vender (así lo decidiste: sin modo sin conexión). Mitigaciones: no-break también para el módem, un respaldo diario fuera de casa y este procedimiento escrito para restaurar en otra PC o en una VPS en menos de 30 minutos (sección 8).

---------------------------------------------------------------------------------------------------

## 5. Instalar el programa en el servidor

En el servidor, con el código del proyecto copiado (por ejemplo en `~/TlapaleroApp`):

```bash
cd ~/TlapaleroApp
bash despliegue/instalar_servidor.sh --simular      # ver qué hará, sin cambiar nada
sudo bash despliegue/instalar_servidor.sh           # instalar
```

Qué hace (es repetible: sirve también para actualizar el código sin perder datos ni configuración):
- Instala Python, SQLite, el cortafuegos (ufw), actualizaciones automáticas de seguridad y herramientas de disco.
- Crea un usuario `tlapalero` **sin acceso para iniciar sesión** que ejecuta el servicio, y las carpetas `/var/lib/tlapalero` (datos) y `/var/backups/tlapalero` (respaldos).
- Crea el servicio `tlapalero-servidor` (se reinicia si falla; por omisión **no** arranca solo al encender: lo inicias con `sudo tlapos-iniciar`, ver sección 6b) y el temporizador `tlapalero-respaldo` (respaldo diario a las 2:30).
- Con `--arranque automatico`: reinicio a las 3:30 solo cuando una actualización de seguridad lo necesita (con `preguntar` no se reinicia sola). Impide que la PC se suspenda.
- Crea el usuario `terminal` y la configuración de SSH para las terminales de Windows (sección 6c) y los comandos `tlapos-iniciar`, `tlapos-agregar-terminal`, `tlapos-terminales`.
- Cortafuegos: todo cerrado, SSH solo desde redes privadas y el programa **solo por la red privada**. Si estás conectado por SSH desde fuera de una red privada, **no** lo activa para no dejarte fuera.

---------------------------------------------------------------------------------------------------

## 6. Primer arranque (en este orden)

1. **Crear el root** y **cambiar su contraseña** (el servidor se niega a abrirse a la red con la contraseña provisional):
   ```bash
   cd /opt/tlapalero/app
   sudo -u tlapalero env TLAPALERO_DATOS=/var/lib/tlapalero /opt/tlapalero/venv/bin/python run_cli.py sembrar-root-provisional
   sudo -u tlapalero env TLAPALERO_DATOS=/var/lib/tlapalero /opt/tlapalero/venv/bin/python run_cli.py        # entra como root/12345 → menú 22 → Cambiar mi contraseña
   ```
2. Edita `/etc/tlapalero/servidor.env` y pon en `TLAPALERO_ESCUCHAR=` la dirección de la red privada (`tailscale ip -4`).
3. `sudo systemctl restart tlapalero-servidor`
4. Comprueba: `curl http://127.0.0.1:8765/salud` → `{"estado":"ok",...}` y `sudo journalctl -u tlapalero-servidor -n 30`.
5. Desde **otra computadora de la red privada**: abre en el navegador `http://<dirección-100.x.x.x>:8765/salud`. Si responde, la red privada funciona.
6. **Respaldo de prueba ya:** `sudo systemctl start tlapalero-respaldo && ls -l /var/backups/tlapalero`

## 6b. Encender el servidor cada día: `tlapos-iniciar`

El servidor está pensado para apagarse y encenderse a diario. Recuerda cómo corrió la última vez (`/var/lib/tlapalero/estado-servidor.json`).

```bash
sudo tlapos-iniciar
```
Muestra algo como «Última vez: modo LOCAL, escuchando en 192.168.1.50:8765, se cerró bien» y pregunta:
1. **Arrancar IGUAL que la última vez** (Enter),
2. **Elegir el modo de nuevo** (local o red privada; en red privada te pide el rango de la VPN),
3. Cancelar.

- `sudo tlapos-iniciar --igual` lo hace sin preguntar. `sudo tlapos-iniciar --arranque automatico` hace que al encender la PC arranque solo, igual que la última vez; `--arranque preguntar` (por omisión) lo deja esperando a que tú lo inicies.
- Al entrar como administrador (teclado o SSH) con el servidor apagado, te lo avisa y te ofrece iniciarlo.
- **Al encender se revisa todo antes de abrir**: si hubo apagón/apagado forzado, la integridad de la base y de la bitácora, el espacio en disco y la hora del reloj; y se hace un respaldo de seguridad si hubo apagón o el último es de hace más de 20 h. Si la base está dañada o el disco está lleno **no abre** (te dice por qué; restaura el último respaldo).
- Las sesiones **sobreviven** a un apagado: los celulares y terminales no tienen que volver a iniciar sesión, y se reconectan solos en cuanto el servidor vuelve.
- Apagar la PC: `sudo shutdown now` (cierra el servicio ordenadamente y lo anota como cierre limpio). Un corte de luz también es seguro (la base usa WAL con sincronización completa), pero la próxima vez verás el aviso de apagón.

## 6c. Terminales de Windows por SSH

Cada computadora de caja abre la **consola de TlapOS en el servidor** por SSH (solo la consola, nada más).

1. Instala `Instalar-TlapOS-Terminal-1.1.0.exe` en la computadora de Windows (no pide administrador). Al terminar, pregunta la dirección del servidor y **muestra una llave**.
2. En el servidor: `sudo tlapos-agregar-terminal 'ssh-ed25519 AAAA… ' CAJA1` (una sola vez por computadora). `sudo tlapos-terminales` lista; `sudo tlapos-terminales quitar CAJA1` revoca.
3. En Windows abre **TlapOS Terminal** (menú Inicio o Escritorio). Si el servidor está apagado o se corta la red, reintenta solo.

Reglas por origen (se deciden con la IP de quien llega y el modo elegido en `tlapos-iniciar`):
- Desde la **red del local**: consola completa (cada persona entra con su usuario de TlapOS).
- Desde la **VPN**, solo si el servidor está en modo `red-privada`: únicamente consultar, cotizar e inventario (igual que el celular).
- Desde la VPN con el servidor en modo `local`, o desde cualquier otra red: se rechaza.

## 6d. Web app para iPhone (y cualquier navegador)

El mismo servidor ya trae una aplicación web: no hay que instalar nada en el iPhone ni tener cuenta de Apple.

1. El iPhone debe estar en el **WiFi del local** (o en la VPN si el servidor está en modo `red-privada`).
2. En **Safari** abre `http://192.168.1.4:8765/app` (cambia la IP por la del servidor).
3. Botón compartir → **Agregar a pantalla de inicio**. Queda un icono «TlapOS» que abre a pantalla completa.
4. Entra con tu usuario de TlapOS. La sesión se conserva aunque cierres la app (venció o se apagó el servidor: te pide entrar de nuevo).

Qué hace: buscar productos por código, código de barras o nombre; armar la cotización y calcularla con la forma de pago; **registrar ventas** (solo desde el local); ver el inventario, dar entradas/salidas, contar y editar la nota del producto (pide la nota obligatoria cuando el producto es nuevo o estaba agotado); cambiar tu contraseña.

Límites (por ser una página web servida sin HTTPS):
- **No lee códigos de barras con la cámara**: Safari solo da acceso a la cámara en páginas HTTPS. Sirve un lector de código de barras Bluetooth, o escribir el código. La app Android sí usa la cámara.
- No funciona sin conexión (no guarda datos en el teléfono).
- No hay avisos en vivo ni pedidos/recepciones; para eso usa la app Android o la terminal.

## 6e. Sugerencias de stock (mínimo y «gran venta» según tus ventas)

El sistema calcula, con tus ventas reales, cuánto conviene tener de cada producto:
- **Mínimo sugerido**: cuándo pedir (lo que se vende mientras tu proveedor entrega + un margen de seguridad).
- **Gran venta**: cuánto tener por si cae un pedido grande (el mínimo + una venta grande típica, sin pasar de lo que decidas gastar en mercancía).

Dónde verlo: escritorio → **Inventario → Sugerencias de stock**; consola → Inventario y pedidos → Sugerencias de stock; celular (Android) → Inventario → Sugerencias de stock; web app del iPhone → Inventario → Sugerencias.

Cómo funciona (no es una red neuronal: con las pocas ventas de cada producto una red aprendería ruido; esto se explica con una frase):
- Cuenta cuánto se vende por semana, dando más peso a lo reciente. **Las semanas en que el producto estuvo agotado no cuentan** (ahí no se vendió porque no había).
- El tiempo de entrega sale de tus pedidos a proveedores ya recibidos (hacen falta al menos 2 del producto, o 3 en general); si no hay, usa 7 días (se cambia en Ajustes).
- Nivel de servicio 90 % por omisión (0.80, 0.90, 0.95 o 0.98): a más servicio, más margen de seguridad.
- **Con menos de 4 ventas o 4 semanas de historia no sugiere nada** y deja tu mínimo manual. La *confianza* (baja/media/alta) sube con más semanas y ventas.
- **No hay nada que «reentrenar»**: se recalcula en el momento con todo el historial cada vez que abres la pantalla.
- **Nunca cambia nada solo**: tú aceptas una por una, o «las de confianza media o alta».

Al aceptar, el producto queda con ese mínimo propio y esa gran venta; desde entonces **la lista de pedidos sugiere pedir hasta la gran venta** (sin ella, hasta el doble del mínimo). Cada cambio queda en la auditoría («inventario.plan»). Un pedido pendiente que tú ya habías editado a mano no se toca.

Ajustes: nivel de servicio, tope de dinero por producto (en mercancía; 0 = sin tope) y días de entrega por omisión.
Aún no incluye estacionalidad (lluvias, diciembre…): necesita al menos un año de ventas.

---------------------------------------------------------------------------------------------------

## 6f. Datos del negocio y logo (solo el root)

- **Solo el root** cambia el nombre del programa, los datos del negocio, el IVA, el descuento en efectivo, el ancho del ticket y el **logo**. Los demás usuarios los ven, pero no los pueden editar (ni en la app, ni por la API).
- El logo se sube desde Ajustes (Android, entrando como root) o desde Configuración en el escritorio. Se guarda en el servidor (`<datos>/negocio/logo.png`) y todos lo ven junto al nombre.
- Sale **hasta arriba** del ticket en PDF (58 y 80 mm) y de la nota carta. El ticket de texto (`.txt`) no puede llevar imagen.
- Los **temas** siguen siendo de cada quien (por dispositivo). Hay 9.

## 6g. Programa de escritorio conectado al servidor

Al abrir el programa de escritorio elige **«Conectarme al servidor del negocio»** y escribe la dirección (por ejemplo `192.168.1.4`); «Probar conexión» confirma que lo encuentra. Después inicias sesión con tu usuario. Lo que cambies (precios, inventario, pedidos, clientes, SAT, catálogo…) se guarda **en el servidor** y lo ven todos. Puedes cambiar de modo desde el inicio de sesión con «Cambiar conexión…».

Conectado **sí** puedes vender/cobrar (baja el inventario del servidor), guardar tickets y notas en PDF en tu computadora, y importar/exportar archivos (precios, clientes, proveedores, facturas, Intercambio): el archivo se sube o se baja por la red y nunca se usan carpetas del servidor. Todavía **no**: respaldos/restauración (se hacen en el servidor), deshacer del catálogo y el catálogo en PDF (saldrá un aviso).

## 6h. Fotos, catálogo PDF, crédito, domicilio y pagos pendientes

- **Fotos**: el servidor guarda `imagenes/<ABREV>/<ABREV><subtipo>.jpg|png` y `imagenes/AGREGADOS/<material>/<nombre>.*`. Solo el root las sube (Android: ficha del producto → «Subir foto»; escritorio conectado igual). Las fotos se reducen a 1600 px.
- **Catálogo en PDF**: se genera en el servidor (`POST /catalogo/pdf`), uno a la vez. Formatos: lista de precios, catálogo con fotos, simplificado.
- **Clientes**: crédito (sin crédito / habilitado / a revisión), hasta 3 direcciones con mapa y personas autorizadas (subrogados).
- **Ventas**: envío a domicilio, contra entrega, anticipo y pago posterior; las dos últimas requieren cliente con crédito. Un cliente «a revisión» con pendientes pide confirmación.
- **Pagos pendientes**: lo que nos deben los clientes y lo que debemos a proveedores (costo del pedido y pagos parciales). Anular un pago es solo del root.
- La app web (`/app/`) ya tiene TODAS las funciones de la app Android: inicio, vender/cotizar, inventario completo (con ingreso de mercancía), ventas y cobros, pagos pendientes, clientes y proveedores, catálogo, precios (masivo con deshacer), códigos de fabricantes, claves SAT, facturación, usuarios y auditoría, negocio y logo, y temas. Desde el local se ve todo; por la VPN solo cotizar, inventario, catálogo (lectura), códigos de fabricantes y cuenta.
- **Sin límite de intentos de ingreso**: nadie se bloquea por equivocarse de contraseña; los intentos fallidos quedan en la auditoría (`auth.login_fallido`). Usa contraseñas largas.

## 6i. Fotos de productos: flujo de trabajo (las fotos NO están en el repositorio)

Las fotos se administran aparte del código. **Tu carpeta en la PC es la original**; el servidor guarda la copia que usan la web, Android y el escritorio conectado. Nunca se suben con `git`, por eso `TlapaleroApp/data/imagenes/` está en `.gitignore`.

**Estructura de la carpeta** (la misma en tu PC y en el servidor, `/var/lib/tlapalero/imagenes/`):
- Una subcarpeta por material, con el nombre que crea el servidor (`C-REG`, `CABLE`, `CMDEL`…; míralas con `sudo ls /var/lib/tlapalero/imagenes`).
- Dentro, una foto por **subtipo**: el subtipo son los **dos últimos caracteres del nombre** (`C-REG60.jpg` → subtipo `60`). Sirve para todos los productos de ese material y subtipo.
- `AGREGADOS/<material>/<nombre>.jpg` para las fotos de códigos agregados.
- Extensiones: `.jpg .jpeg .png .gif .bmp .tiff`. Conviene ≤ 10 MB; desde la app el servidor las reduce a 1600 px.

**Flujo normal (fotos nuevas o corregidas)**
1. Acomoda o cambia las fotos en tu carpeta de la PC (`...\patches_mas\imagenes`).
2. En PowerShell, dentro de `TlapaleroApp\herramientas`:
   ```powershell
   .\subir-imagenes.ps1 -SoloRevisar     # primero revisa: dice qué fotos reconoce el servidor y cuáles ignoraría
   .\subir-imagenes.ps1                  # si todo está bien: copia, pone el dueño correcto y reinicia el servicio
   ```
   Pide la contraseña de SSH y la de `sudo`. **No borra** fotos que ya estén en el servidor (solo agrega o reemplaza las del mismo nombre). El reinicio dura unos segundos y cierra las sesiones abiertas.
3. Abre un producto en la app y comprueba que salga su foto.

**Fotos sueltas**: el root también puede subir una foto desde la app (ficha del producto → «Subir o cambiar foto»); esas quedan solo en el servidor, así que **vuelve a copiarlas a tu carpeta** si quieres conservarlas en la PC (o baja la carpeta con `scp -r aex@192.168.1.4:/var/lib/tlapalero/imagenes .`).

**Respaldos**: el respaldo automático incluye las fotos solo si lo activas (`con_imagenes`); como tu carpeta de la PC es la original, basta con cuidarla (OneDrive la respalda).

**Instalador de Windows**: se construye **sin fotos** (`construir.ps1` ya no las espera). El escritorio conectado las baja del servidor bajo demanda.

**Revisión a mano** (en el servidor, sobre cualquier carpeta):
`sudo -u tlapalero env TLAPALERO_DATOS=/var/lib/tlapalero PYTHONPATH=/opt/tlapalero/app /opt/tlapalero/venv/bin/python -m tlapalero.imagenes_cli revisar /ruta/a/la/carpeta`

## 7. Respaldos (lo que te salva)

- **Diario, automático, verificado**: copia consistente de las bases (aunque se esté vendiendo), `config.json` y, si quieres, imágenes; con suma de control por archivo y revisión de la cadena de auditoría. Se conservan el último de cada día (14), semana (8) y mes (12).
- **Una copia fuera del servidor es obligatoria.** Opciones:
  - *Disco USB*: móntalo (por ejemplo en `/mnt/respaldo-usb`, con `nofail` en `/etc/fstab`) y pon `TLAPALERO_RESPALDO_EXTRA=/mnt/respaldo-usb` en `servidor.env`. Cada respaldo se copia ahí y se comprueba que quedó idéntico. Cambia de lugar el disco cada semana (que no viva siempre junto al servidor).
  - *Nube cifrada*: sincroniza `/var/backups/tlapalero` con `rclone` (con cifrado `crypt`) hacia el servicio que prefieras.
- Comandos útiles (como `sudo -u tlapalero` con `TLAPALERO_DATOS` y `PYTHONPATH=/opt/tlapalero/app`):
  `python -m tlapalero.respaldo verificar ARCHIVO.zip` · `restaurar ARCHIVO.zip --datos CARPETA [--forzar]` · `limpiar --simular`
- **Prueba de restauración cada mes** en otra carpeta o en otra PC: un respaldo que nunca se restauró no se sabe si sirve.

---------------------------------------------------------------------------------------------------

## 8. Pruebas de aceptación (hazlas antes de usarlo “en serio”)

| Prueba | Cómo | Debe pasar |
|---|---|---|
| Apagón | Desconecta el cable de corriente 10 s y vuelve a conectarlo | La PC enciende sola y en ≤ 2 min `curl .../salud` responde |
| Reinicio | `sudo reboot` | El servicio vuelve solo |
| Caída de internet de tu casa | Desconecta el módem 2 min | Al volver, todo reconecta sin intervención |
| Red privada | `curl` a `/salud` desde una caja del local y desde una remota | Responde en menos de ~0.3 s |
| Restaurar | Restaura el último respaldo en otra carpeta y ábrelo | Mismas ventas, misma auditoría íntegra |
| Sin contraseña provisional | Con root/12345 activo, intenta abrir el servidor a la red | Se **niega** a arrancar |
| Cortafuegos | Desde una PC que **no** está en la red privada intenta `http://IP-de-tu-casa:8765` | No conecta |

**Plan B documentado (para tenerlo listo):** si la PC se daña, en una VPS o en otra PC con Ubuntu: instala con el script, restaura el último respaldo (`restaurar ... --forzar`), actualiza la dirección en `servidor.env` y listo.

---------------------------------------------------------------------------------------------------

## 9. Mantenimiento

| Cuándo | Qué | Comando |
|---|---|---|
| Cada día (30 s) | ¿Está vivo y hubo respaldo reciente? | `curl http://127.0.0.1:8765/salud` y `ls -lt /var/backups/tlapalero \| head -3`. (Con sesión de root, `/estado` informa la antigüedad del último respaldo y el espacio libre; la pantalla de estado llegará con el cliente.) |
| Cada semana | Servicio, errores y espacio | `systemctl status tlapalero-servidor` · `journalctl -u tlapalero-servidor --since "7 days ago" -p warning` · `df -h` |
| Cada mes | Salud del disco y prueba de restauración | `sudo smartctl -H /dev/sda` (o `nvme0`) · restaurar el último respaldo en otra carpeta |
| Cuando avise | Actualizar el programa | Copia el código nuevo y vuelve a correr `sudo bash despliegue/instalar_servidor.sh` |

---------------------------------------------------------------------------------------------------

## 10. Si algo falla

| Síntoma | Qué hacer |
|---|---|
| El servidor no arranca y el registro dice “NO arranca así” | Es la protección: falta crear usuarios o cambiar la contraseña provisional (sección 6, paso 1). |
| Nadie puede conectarse | `systemctl status tlapalero-servidor`; ¿está activa la red privada? (`tailscale status`); ¿`TLAPALERO_ESCUCHAR` tiene la dirección correcta? |
| Se olvidó la contraseña del root | En el servidor: `sudo -u tlapalero env TLAPALERO_DATOS=/var/lib/tlapalero /opt/tlapalero/venv/bin/python /opt/tlapalero/app/run_cli.py restablecer-root` |
| El disco se llena | `df -h`; borra respaldos viejos con `limpiar`; revisa `journalctl --disk-usage` |
| La PC no enciende | Plan B (sección 8): otra PC o una VPS + último respaldo |
| Sospecha de manipulación | Como root: `Auditoría → Verificar integridad`; y `python -m tlapalero.respaldo verificar` sobre los respaldos |

---------------------------------------------------------------------------------------------------

## 11. ¿Cuándo conviene pasar a la nube?

Si en el primer mes tienes **más de 2 caídas** (luz o internet de tu casa), si los cambios tardan de forma notoria en llegar a las cajas del local, o si necesitas vender fuera de horarios en que tu casa pueda estar sin energía. El paso es sencillo: VPS con Ubuntu → mismo script → restaurar el último respaldo → apuntar las cajas a la nueva dirección.

---------------------------------------------------------------------------------------------------

## 12. Lo que necesito de ti para afinar esto

Marca y modelo de la PC servidor, RAM y tipo de disco (SSD/HDD), si tiene no-break, qué compañía de internet tienes en casa y en el local (y su velocidad de subida), y si las 2 personas remotas usan Windows.
