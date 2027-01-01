# Empaquetado: instaladores de TlapOS

El icono de la aplicación está en `empaquetado/icono/` (.ico) y se usa en el escritorio, en los instaladores y en el APK.

Aquí se arma **un instalador por cada pieza**. Nada de esto instala algo en la computadora donde lo construyes.

| Pieza | Qué se entrega | Se construye en | Cómo |
|---|---|---|---|
| Programa de escritorio (GUI + consola) | `Instalar-TlapOS-<versión>.exe` | **Windows** | `windows\construir.ps1` |
| Programa de escritorio (GUI + consola) | `tlapos_<versión>_amd64.deb` y `.tar.gz` | **Ubuntu/Debian** | `linux/construir.sh` |
| Servidor | `instalar-tlapos-servidor-<versión>.run` | Linux (cualquiera con `bash` y `tar`) | `servidor/construir_instalador_servidor.sh` |
| App Android | `TlapOS-<versión>.apk` | Linux/Windows/Mac con JDK + Android SDK | `TlapaleroMovil/tools/empaquetar_apk.sh` |

La versión sale de `empaquetado/VERSION` (escritorio y servidor) y de `versionName` en `TlapaleroMovil/app/build.gradle.kts` (Android). Los resultados quedan en las carpetas `dist/` (no se suben a git).

## 1. Escritorio para Windows

PyInstaller **no compila para otro sistema**: el `.exe` hay que construirlo **en Windows**.

Requisitos (una sola vez): Python 3.12+, [Inno Setup 6](https://jrsoftware.org/isinfo.php) y, si quieres las fotos de productos, `git lfs pull`.

```powershell
cd TlapaleroApp\empaquetado\windows
.\construir.ps1                 # programa + instalador  ->  TlapaleroApp\dist\Instalar-TlapOS-1.1.0.exe
.\construir.ps1 -ConPruebas     # corre las pruebas antes
.\construir.ps1 -SinFotos       # instalador ligero (las fotos pesan ~250 MB)
.\construir.ps1 -SinInstalador  # solo la carpeta dist\TlapOS
```

Lo que hace el instalador cuando lo ejecutes en una caja:
* Se instala **por usuario**, sin permisos de administrador: programa en `%LOCALAPPDATA%\Programs\TlapOS`.
* Crea `TlapOS` (gráfico) y `TlapOS (consola)` en el menú Inicio, y opcionalmente en el Escritorio.
* Los **datos** viven en `%LOCALAPPDATA%\TlapOS\data`. El instalador deja ahí el catálogo y los precios iniciales **solo si no existen**, y **actualizar o desinstalar nunca los borra**. Para actualizar, ejecuta el instalador de la versión nueva encima.
* Windows puede mostrar «SmartScreen / editor desconocido» porque el instalador no está firmado con un certificado de pago. Es normal: «Más información → Ejecutar de todos modos».

Al abrirlo por primera vez pregunta si trabajas **conectado al servidor** (recomendado) o solo con los datos de esa computadora. Conectado puede vender, guardar tickets y notas en PDF e importar/exportar archivos; los respaldos y el deshacer del catálogo se hacen en el servidor (se avisa en pantalla).

## 1b. Escritorio para Ubuntu

```bash
sudo apt install python3 python3-venv python3-pip dpkg-dev      # una sola vez
bash TlapaleroApp/empaquetado/linux/construir.sh                # -> TlapaleroApp/dist/tlapos_1.1.0_amd64.deb  y  TlapOS-1.1.0-linux-x86_64.tar.gz
bash TlapaleroApp/empaquetado/linux/construir.sh --con-pruebas  # corre primero las pruebas
```
Instalar en la computadora de destino: `sudo apt install ./tlapos_1.1.0_amd64.deb` (deja `tlapos`, `tlapos-consola`, el acceso directo y el icono). Los datos viven en `~/.local/share/TlapOS/data` y desinstalar no los borra. El `.tar.gz` es la versión portátil: descomprímelo y ejecuta `./TlapOS/TlapOS`.

## 1c. Compilar TODO en la nube (sin Windows ni instalar nada)

El archivo `.github/workflows/compilar.yml` arma en GitHub, de una vez: el `.exe` de Windows, el `.deb` de Ubuntu, el `.run` del servidor y el APK. En GitHub: pestaña **Actions → Compilar instaladores → Run workflow**; al terminar, los archivos aparecen en **Artifacts** al final de esa ejecución. Corre primero las pruebas y, si fallan, no construye nada. También corre solo al subir una etiqueta (`git tag v1.1.0 && git push --tags`).

## 2. Servidor (Ubuntu Server)

```bash
bash TlapaleroApp/empaquetado/servidor/construir_instalador_servidor.sh
# -> TlapaleroApp/dist/instalar-tlapos-servidor-1.1.0.run  (+ .sha256)
```

Cópialo al servidor (USB o `scp`) y, allá:

```bash
sha256sum -c instalar-tlapos-servidor-1.1.0.run.sha256        # comprueba que no se dañó
sudo bash instalar-tlapos-servidor-1.1.0.run --simular --modo local   # ensayo: muestra qué haría
sudo bash instalar-tlapos-servidor-1.1.0.run --modo local             # instalación real (o --modo red-privada)
```

Acepta las mismas opciones que `despliegue/instalar_servidor.sh` (`--modo`, `--red-privada`, `--lan`, `--puerto`…). Con `--extraer CARPETA` solo lo desempaqueta para que lo revises. Los pasos posteriores (root, contraseña, `servidor.env`) están en `despliegue/GUIA_SERVIDOR.md`. El servidor instalado **no** lleva `data/`: arranca con datos vacíos, y el catálogo se carga con un paquete de Intercambio.

## 2b. Terminal de Windows (solo la terminal por SSH)

```bash
bash TlapaleroApp/empaquetado/windows-terminal/construir-terminal.sh     # necesita NSIS (sudo apt install nsis); compila desde Linux
# -> TlapaleroApp/dist/Instalar-TlapOS-Terminal-1.1.0.exe
```
Instala sin administrador: scripts de PowerShell, accesos directos con el icono, y crea la llave SSH de la computadora. Instalación silenciosa: `Instalar-TlapOS-Terminal-1.1.0.exe /S /SERVIDOR=192.168.1.50`. Requiere el *Cliente OpenSSH* de Windows (viene con Windows 10/11). No está firmado (SmartScreen avisará).

## 3. App Android

```bash
cd TlapaleroMovil
bash tools/empaquetar_apk.sh                 # APK de prueba (firma de depuración) -> dist/TlapOS-<versión>-prueba.apk
bash tools/empaquetar_apk.sh crear-llave     # UNA vez: crea tu llave de firma (~/.tlapos/tlapos-firma.jks)
bash tools/empaquetar_apk.sh release         # APK firmado con tu llave -> dist/TlapOS-<versión>.apk
```

* El **APK de prueba** se instala igual en tus teléfonos (activando «instalar apps de origen desconocido»); es lo más sencillo para empezar.
* El **APK firmado** conviene para uso estable: los teléfonos solo aceptan actualizaciones firmadas con la **misma llave**. **Respalda el archivo `.jks` y su contraseña** (USB); si los pierdes, habrá que desinstalar la app para instalar una versión nueva. No lo subas al repo.
* Cada vez que cambie la app, sube `versionCode` y `versionName` en `app/build.gradle.kts` antes de empaquetar.

## Lo que se probó y lo que no

Probado en Linux: la receta de PyInstaller (se construyó y se ejecutó la versión Linux de `TlapOS-Consola` y `TlapOS`, que usan la carpeta de datos del usuario), el instalador del servidor (se desempaquetó y se ensayó con `--simular`), y el APK de prueba y el firmado (con una llave desechable; firma verificada).

**No probado:** el `.exe` y el instalador de Windows (`tlapos.iss`, `construir.ps1`), porque requieren Windows e Inno Setup; es la parte más probable de necesitar un ajuste. Tampoco se instaló ningún paquete en un equipo real.
