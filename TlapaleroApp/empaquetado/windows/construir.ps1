<#
 Construye el INSTALADOR de TlapOS para Windows (no instala nada en esta computadora).

 Resultado:  TlapaleroApp\dist\Instalar-TlapOS-<version>.exe     (es el archivo que llevas a cada caja)

 Requisitos en la computadora donde lo construyes (solo una vez):
   1. Python 3.12 o más nuevo (python.org; marca "Add python.exe to PATH").
   2. Inno Setup 6 (https://jrsoftware.org/isinfo.php) -> es lo que arma el instalador.
   3. Git LFS ("git lfs pull") si quieres incluir las fotos de productos.

 Uso (PowerShell, dentro de TlapaleroApp\empaquetado\windows):
   .\construir.ps1                 # programa + instalador
   .\construir.ps1 -ConPruebas     # corre primero las pruebas automáticas
   .\construir.ps1 -SinInstalador  # solo la carpeta dist\TlapOS (sin Inno Setup)
   .\construir.ps1 -SinFotos       # instalador sin las fotos de productos (mucho más ligero)
#>
param([switch]$ConPruebas, [switch]$SinInstalador, [switch]$SinFotos)
$ErrorActionPreference = "Stop"

$app = (Resolve-Path (Join-Path $PSScriptRoot "..\..")).Path          # ...\TlapaleroApp
$version = (Get-Content (Join-Path $app "empaquetado\VERSION") -Raw).Trim()
Set-Location $app
Write-Host "== TlapOS ${version}: construyendo desde $app"

# 1) Entorno aislado para construir (no toca tu Python global)
$py = if (Get-Command py -ErrorAction SilentlyContinue) { "py" } else { "python" }
if (-not (Test-Path ".venv-empaquetado")) {
    Write-Host "== Creando entorno .venv-empaquetado"
    & $py -m venv .venv-empaquetado
}
$pip = ".\.venv-empaquetado\Scripts\pip.exe"
$python = ".\.venv-empaquetado\Scripts\python.exe"
& $pip install --quiet --upgrade pip
& $pip install --quiet -r requirements-gui.txt pyinstaller
if ($ConPruebas) {
    & $pip install --quiet -r requirements-dev.txt
    $env:QT_QPA_PLATFORM = "offscreen"
    & $python -m pytest tests -q -p no:cacheprovider
    if ($LASTEXITCODE -ne 0) { throw "Las pruebas fallaron: no se construye el instalador." }
}

# 2) Programa congelado (carpeta dist\TlapOS con TlapOS.exe y TlapOS-Consola.exe)
Write-Host "== PyInstaller"
if (Test-Path "dist\TlapOS") { Remove-Item -Recurse -Force "dist\TlapOS" }
& $python -m PyInstaller --noconfirm --distpath dist --workpath build empaquetado\tlapos.spec
if ($LASTEXITCODE -ne 0) { throw "PyInstaller falló." }
if (-not (Test-Path "dist\TlapOS\TlapOS.exe")) { throw "No se generó dist\TlapOS\TlapOS.exe" }
Write-Host "== Programa listo en dist\TlapOS"
if ($SinInstalador) { exit 0 }

# 3) Instalador con Inno Setup
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "No encuentro Inno Setup 6. Instálalo (https://jrsoftware.org/isinfo.php) o usa -SinInstalador." }

# ¿las fotos son reales? (con Git LFS sin descargar son archivitos de texto de ~130 bytes)
$opciones = @("/DVersion=$version")
$foto = Get-ChildItem "data\imagenes" -Recurse -Include *.jpg, *.jpeg, *.png, *.JPG -ErrorAction SilentlyContinue | Select-Object -First 1
if ($SinFotos) { Write-Host "== Sin fotos (por -SinFotos)" }
elseif ($foto -and $foto.Length -gt 1024) { $opciones += "/DConFotos"; Write-Host "== Se incluirán las fotos de productos" }
else { Write-Host "== Sin fotos: no van en el repositorio ni en el instalador. Viven en el servidor (herramientas\subir-imagenes.ps1)." }

& $iscc @opciones "empaquetado\windows\tlapos.iss"
if ($LASTEXITCODE -ne 0) { throw "Inno Setup falló." }
Write-Host ""
Write-Host "== LISTO: $app\dist\Instalar-TlapOS-$version.exe"
Write-Host "   Llévalo a cada caja y ejecútalo (no pide permisos de administrador)."
