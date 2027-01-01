# Abre la terminal de TlapOS en el servidor por SSH. Si se corta la conexión (servidor apagado, Wi-Fi) reintenta solo.
$ErrorActionPreference = 'Continue'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8; chcp 65001 | Out-Null } catch {}
$Host.UI.RawUI.WindowTitle = 'TlapOS - Terminal'
$cfgFile = Join-Path (Join-Path $env:APPDATA 'TlapOS-Terminal') 'config.json'
$llave = Join-Path $env:USERPROFILE '.ssh\tlapos_terminal'
$aqui = Split-Path -Parent $MyInvocation.MyCommand.Path

function ConfigMala {
    if (-not (Test-Path $cfgFile) -or -not (Test-Path $llave)) { return $true }
    try { $c = Get-Content $cfgFile -Raw | ConvertFrom-Json } catch { return $true }
    $s = [string]$c.servidor
    if (-not $s -or $s -match '^(127\.|0\.0\.0\.0|localhost$|::1$)') { return $true }       # vacía o apuntando a esta misma computadora
    return -not ([string]$c.puerto -match '^\d{1,5}$')
}
if (ConfigMala) { & (Join-Path $aqui 'configurar.ps1') }
if (ConfigMala) { exit 1 }
if (-not (Get-Command ssh.exe -ErrorAction SilentlyContinue)) {
    Write-Host "No encuentro el 'Cliente OpenSSH' de Windows (Configuración > Sistemas > Características opcionales)." -ForegroundColor Red
    Read-Host 'Presiona Enter para cerrar' | Out-Null; exit 1
}

$espera = 3
while ($true) {
    $cfg = Get-Content $cfgFile -Raw | ConvertFrom-Json
    $inicio = Get-Date
    Write-Host ("Conectando con " + $cfg.servidor + " (puerto " + $cfg.puerto + ") ...") -ForegroundColor DarkGray
    & ssh.exe -t -i $llave -o IdentitiesOnly=yes -o ServerAliveInterval=15 -o ServerAliveCountMax=3 -o ConnectTimeout=8 `
        -o StrictHostKeyChecking=accept-new -p ([string][int]$cfg.puerto) ("terminal@" + [string]$cfg.servidor)
    $codigo = $LASTEXITCODE
    if ($codigo -eq 0) { break }                                   # salió con normalidad desde el menú
    if ($codigo -eq 3) {                                           # el servidor la rechazó por el modo/origen: reintentar no sirve
        Write-Host ''; Read-Host 'Presiona Enter para cerrar' | Out-Null; break
    }
    if (((Get-Date) - $inicio).TotalSeconds -gt 60) { $espera = 3 }  # estuvo conectada un buen rato: el corte es reciente
    Write-Host ''
    Write-Host ("No hay conexión con el servidor (¿está encendido? ¿hay red? ¿ya autorizaron esta computadora?).") -ForegroundColor Yellow
    Write-Host ("Reintentando en $espera s...   [S] salir   [C] configurar de nuevo") -ForegroundColor Yellow
    $salir = $false; $conf = $false
    for ($i = 0; $i -lt $espera * 10; $i++) {
        Start-Sleep -Milliseconds 100
        if ([Console]::KeyAvailable) {
            $k = [Console]::ReadKey($true).Key
            if ($k -eq 'S') { $salir = $true; break }
            if ($k -eq 'C') { $conf = $true; break }
        }
    }
    if ($salir) { break }
    if ($conf) { & (Join-Path $aqui 'configurar.ps1') }
    $espera = [Math]::Min($espera + 3, 15)
}
