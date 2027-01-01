# Configura esta computadora como TERMINAL de TlapOS: dirección del servidor + llave de acceso (sin contraseñas).
param([string]$Servidor = '', [int]$Puerto = 22, [switch]$Silencioso)
$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8; chcp 65001 | Out-Null } catch {}
$Host.UI.RawUI.WindowTitle = 'TlapOS - Configurar terminal'
$cfgDir = Join-Path $env:APPDATA 'TlapOS-Terminal'
$cfgFile = Join-Path $cfgDir 'config.json'
$sshDir = Join-Path $env:USERPROFILE '.ssh'
$llave = Join-Path $sshDir 'tlapos_terminal'

function Salir($m) { Write-Host $m -ForegroundColor Red; if (-not $Silencioso) { Read-Host 'Presiona Enter para cerrar' | Out-Null }; exit 1 }

# Una dirección sirve si es una IP o un nombre, y NO es la de «esta misma computadora» (127.x / localhost).
function DireccionValida([string]$d) {
    $d = $d.Trim()
    if (-not $d) { return $false }
    if ($d -match '^(127\.|0\.0\.0\.0|localhost$|::1$)') { return $false }
    if ($d -match '^\d{1,3}(\.\d{1,3}){3}$') { return (($d.Split('.') | Where-Object { [int]$_ -gt 255 }).Count -eq 0) }
    return ($d -match '^[A-Za-z0-9]([A-Za-z0-9\.\-]*[A-Za-z0-9])?$')
}

# Pregunta de verdad: antes de preguntar se vacía lo que se haya tecleado (por ejemplo la letra C que abrió este programa).
function Pedir([string]$texto, [string]$defecto = '') {
    try { $Host.UI.RawUI.FlushInputBuffer() } catch {}
    $r = [Console]::In.ReadLine()
    return $r
}

Write-Host ''
Write-Host '  TlapOS - Configurar terminal' -ForegroundColor Cyan
Write-Host '  ----------------------------'

if (-not (Get-Command ssh.exe -ErrorAction SilentlyContinue)) {
    Salir ("  No encuentro el 'Cliente OpenSSH' de Windows.`n  Instálalo en:  Configuración > Sistemas > Características opcionales > Agregar > 'Cliente OpenSSH'`n  (viene incluido en Windows 10 y 11) y vuelve a abrir este programa.")
}

New-Item -ItemType Directory -Force -Path $cfgDir, $sshDir | Out-Null
$actual = $null
if (Test-Path $cfgFile) { try { $actual = Get-Content $cfgFile -Raw | ConvertFrom-Json } catch {} }

if (-not $Servidor) {
    $def = ''
    if ($actual -and (DireccionValida ([string]$actual.servidor))) { $def = [string]$actual.servidor }
    Write-Host ''
    Write-Host '  Escribe la dirección del SERVIDOR (la computadora Ubuntu), por ejemplo 192.168.1.4' -ForegroundColor Yellow
    Write-Host '  (no uses 127.0.0.1: esa es esta misma computadora).'
    while ($true) {
        $sufijo = ''; if ($def) { $sufijo = " [$def]" }
        Write-Host ("  Dirección del servidor$sufijo : ") -NoNewline
        $Servidor = (Pedir 'Dirección').Trim()
        if (-not $Servidor) { $Servidor = $def }
        if (DireccionValida $Servidor) { break }
        Write-Host '  Esa dirección no sirve. Escribe la IP del servidor, p. ej. 192.168.1.4' -ForegroundColor Red
        $Servidor = ''
    }
    Write-Host '  Puerto SSH [22] : ' -NoNewline
    $p = (Pedir 'Puerto').Trim()
    if ($p -match '^\d{1,5}$' -and [int]$p -ge 1 -and [int]$p -le 65535) { $Puerto = [int]$p }
}
if (-not (DireccionValida $Servidor)) { Salir '  Falta una dirección de servidor válida (no puede ser 127.0.0.1).' }
if ($Puerto -lt 1 -or $Puerto -gt 65535) { $Puerto = 22 }
@{ servidor = $Servidor.Trim(); puerto = [int]$Puerto; usuario = 'terminal' } | ConvertTo-Json | Set-Content -Path $cfgFile -Encoding UTF8
Write-Host ("  Guardado: servidor " + $Servidor.Trim() + ", puerto " + $Puerto) -ForegroundColor Green

if (-not (Test-Path $llave)) {
    Write-Host '  Creando la llave de acceso de esta computadora...'
    & ssh-keygen.exe -t ed25519 -N '""' -C ("terminal-" + $env:COMPUTERNAME) -f $llave -q
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $llave)) { Salir '  No se pudo crear la llave.' }
}
$publica = (Get-Content "$llave.pub" -Raw).Trim()
try { Set-Clipboard -Value $publica } catch {}

Write-Host ''
Write-Host '  Listo. Para que el servidor deje entrar a esta computadora, el ADMINISTRADOR debe correr en el servidor:' -ForegroundColor Yellow
Write-Host ''
Write-Host ("    sudo tlapos-agregar-terminal '" + $publica + "' " + $env:COMPUTERNAME) -ForegroundColor White
Write-Host ''
Write-Host '  Esto se hace UNA sola vez por computadora. Después abre «TlapOS Terminal» en el menú Inicio.'
if (-not $Silencioso) { Write-Host ''; Write-Host '  Presiona Enter para cerrar' ; [void][Console]::In.ReadLine() }
