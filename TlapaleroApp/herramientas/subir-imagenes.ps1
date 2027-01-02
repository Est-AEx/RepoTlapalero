<#
 Sube las FOTOS de productos desde esta computadora (Windows) al servidor. Las fotos NO están en el repositorio: tu carpeta es la original.

 Qué hace, en orden:
   1. Revisa que la carpeta exista, no esté vacía y que los archivos de OneDrive estén descargados en esta PC.
   2. La empaqueta (tar.exe, viene con Windows 10/11) y la copia a /tmp del servidor con scp.
   3. En el servidor REVISA las fotos con las mismas reglas del servidor (qué reconoce y qué ignoraría). Si usas -SoloRevisar se detiene aquí.
   4. Si no hay problemas graves, las copia a /var/lib/tlapalero/imagenes (NO borra lo que ya estaba), les pone el dueño correcto
      y reinicia el servicio para que las vea (el servidor guarda la lista de fotos en memoria).

 Uso (PowerShell):
   .\subir-imagenes.ps1                                   # carpeta y servidor por omisión (ver abajo)
   .\subir-imagenes.ps1 -SoloRevisar                      # solo revisa, no cambia nada en el servidor
   .\subir-imagenes.ps1 -Carpeta "D:\fotos" -Servidor aex@192.168.1.4
   .\subir-imagenes.ps1 -Forzar                           # sube aunque la revisión encuentre problemas (los archivos malos solo se ignoran)

 Pide la contraseña de SSH y luego la de sudo en el servidor. Requiere el Cliente OpenSSH de Windows (ssh, scp) y tar.exe.
#>
param(
    [string]$Carpeta = "C:\Users\aexca\OneDrive\Desktop\patches_mas\imagenes",
    [string]$Servidor = "aex@192.168.1.4",
    [string]$DatosServidor = "/var/lib/tlapalero",
    [string]$Servicio = "tlapalero-servidor",
    [switch]$SoloRevisar,
    [switch]$Forzar
)
$ErrorActionPreference = "Stop"

foreach ($c in "ssh", "scp", "tar") {
    if (-not (Get-Command $c -ErrorAction SilentlyContinue)) { throw "Falta '$c'. Instala el 'Cliente OpenSSH' (Configuración > Aplicaciones > Características opcionales)." }
}
if (-not (Test-Path -LiteralPath $Carpeta -PathType Container)) { throw "No existe la carpeta: $Carpeta" }

# 1) Revisión local
$archivos = Get-ChildItem -LiteralPath $Carpeta -Recurse -File
if (-not $archivos) { throw "La carpeta está vacía: $Carpeta" }
# OneDrive "solo en la nube": atributo Offline / RecallOnDataAccess (0x400000); no se pueden empaquetar bien
$nube = $archivos | Where-Object { ($_.Attributes -band [IO.FileAttributes]::Offline) -or (([int]$_.Attributes -band 0x400000) -ne 0) -or (([int]$_.Attributes -band 0x40000) -ne 0) }
if ($nube) {
    Write-Warning ("$($nube.Count) archivo(s) están solo en la nube de OneDrive. Clic derecho en la carpeta > 'Mantener siempre en este dispositivo' y vuelve a correr el script.")
    $nube | Select-Object -First 5 | ForEach-Object { Write-Host "   $($_.FullName)" }
    if (-not $Forzar) { throw "Descarga primero los archivos (o usa -Forzar)." }
}
$mb = [math]::Round(($archivos | Measure-Object Length -Sum).Sum / 1MB, 1)
Write-Host "== $($archivos.Count) archivos, $mb MB en $Carpeta"
$gordas = $archivos | Where-Object { $_.Length -gt 10MB }
if ($gordas) { Write-Warning "$($gordas.Count) archivo(s) pesan más de 10 MB; el servidor las rechaza al subirlas por la app, pero aquí se copian tal cual." }

# 2) Empaquetar y copiar
$tar = Join-Path $env:TEMP "tlapos-imagenes.tar"
if (Test-Path $tar) { Remove-Item $tar -Force }
Write-Host "== Empaquetando..."
& tar.exe -cf $tar -C $Carpeta .
if ($LASTEXITCODE -ne 0) { throw "tar.exe falló." }

# Script que se ejecuta en el servidor (LF, no CRLF)
$modo = if ($SoloRevisar) { "revisar" } else { "instalar" }
$forzar = if ($Forzar) { "1" } else { "0" }
$sh = @"
#!/bin/bash
set -u
MODO='$modo'; FORZAR='$forzar'; DATOS='$DatosServidor'; SERVICIO='$Servicio'
PREP=/tmp/tlapos-imagenes-prep
rm -rf "`$PREP"; mkdir -p "`$PREP"
tar -xf /tmp/tlapos-imagenes.tar -C "`$PREP" || { echo "No se pudo desempaquetar"; exit 2; }
chmod -R a+rX "`$PREP"
echo "== Revisando como lo hace el servidor..."
sudo -u tlapalero env TLAPALERO_DATOS="`$DATOS" PYTHONPATH=/opt/tlapalero/app /opt/tlapalero/venv/bin/python -m tlapalero.imagenes_cli revisar "`$PREP"
RC=`$?
if [ "`$RC" = "2" ] || ! sudo -u tlapalero env PYTHONPATH=/opt/tlapalero/app /opt/tlapalero/venv/bin/python -c "import tlapalero.imagenes_cli" 2>/dev/null; then
  echo "(!) Este servidor no tiene la herramienta de revisión (instala el .run nuevo). Se continúa SIN revisar."
  RC=0
fi
if [ "`$MODO" = "revisar" ]; then rm -rf "`$PREP" /tmp/tlapos-imagenes.tar; echo "Solo revisión: no se cambió nada."; exit `$RC; fi
if [ "`$RC" != "0" ] && [ "`$FORZAR" != "1" ]; then
  echo "Hay problemas. Corrígelos o vuelve a correr con -Forzar (los archivos malos se ignoran)."; rm -rf "`$PREP" /tmp/tlapos-imagenes.tar; exit 1
fi
echo "== Copiando a `$DATOS/imagenes ..."
sudo mkdir -p "`$DATOS/imagenes" && sudo cp -r "`$PREP"/. "`$DATOS/imagenes"/ || exit 3
sudo chown -R tlapalero: "`$DATOS/imagenes"
sudo chmod -R u+rwX,go+rX "`$DATOS/imagenes"
rm -rf "`$PREP" /tmp/tlapos-imagenes.tar
echo "== Reiniciando `$SERVICIO para que vea las fotos..."
sudo systemctl restart "`$SERVICIO" && sleep 2 && sudo systemctl is-active "`$SERVICIO"
echo "Listo."
"@
$shLocal = Join-Path $env:TEMP "tlapos-imagenes.sh"
[IO.File]::WriteAllText($shLocal, ($sh -replace "`r`n", "`n"), (New-Object Text.UTF8Encoding($false)))

Write-Host "== Copiando al servidor ($Servidor)..."
& scp.exe $tar $shLocal "${Servidor}:/tmp/"
if ($LASTEXITCODE -ne 0) { throw "scp falló (¿servidor encendido y contraseña correcta?)." }
Remove-Item $tar, $shLocal -Force

Write-Host "== Ejecutando en el servidor (pedirá la contraseña de sudo)..."
& ssh.exe -t $Servidor "bash /tmp/tlapos-imagenes.sh; RC=`$?; rm -f /tmp/tlapos-imagenes.sh; exit `$RC"
if ($LASTEXITCODE -ne 0) { throw "El servidor reportó un problema (código $LASTEXITCODE); revisa lo que se mostró arriba." }
if ($SoloRevisar) { Write-Host "== Revisión terminada (no se cambió nada)." } else { Write-Host "== Fotos instaladas. Abre un producto en la app para comprobar." }
