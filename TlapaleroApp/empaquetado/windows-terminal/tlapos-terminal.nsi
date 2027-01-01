; Instalador de la TERMINAL de TlapOS para Windows (solo el cliente que abre la consola del servidor por SSH).
; Se compila con NSIS (makensis, también desde Linux):  bash construir-terminal.sh
Unicode true
!define NOMBRE "TlapOS Terminal"
!ifndef VERSION
  !define VERSION "1.0.0"
!endif
!define CLAVE_DESINST "Software\Microsoft\Windows\CurrentVersion\Uninstall\TlapOSTerminal"

!include "MUI2.nsh"
!include "FileFunc.nsh"

Name "${NOMBRE}"
OutFile "${SALIDA}"
InstallDir "$LOCALAPPDATA\TlapOS-Terminal"
RequestExecutionLevel user                     ; sin permisos de administrador
SetCompressor /SOLID lzma

!define MUI_ICON "icono.ico"
!define MUI_UNICON "icono.ico"
!define MUI_ABORTWARNING
!define MUI_FINISHPAGE_RUN
!define MUI_FINISHPAGE_RUN_TEXT "Configurar la conexión con el servidor ahora"
!define MUI_FINISHPAGE_RUN_FUNCTION ConfigurarAhora

!insertmacro MUI_PAGE_WELCOME
!insertmacro MUI_PAGE_DIRECTORY
!insertmacro MUI_PAGE_INSTFILES
!insertmacro MUI_PAGE_FINISH
!insertmacro MUI_UNPAGE_CONFIRM
!insertmacro MUI_UNPAGE_INSTFILES
!insertmacro MUI_LANGUAGE "Spanish"

Section "Terminal"
  SetOutPath "$INSTDIR"
  File "conectar.ps1"
  File "configurar.ps1"
  File "icono.ico"
  WriteUninstaller "$INSTDIR\Desinstalar.exe"

  CreateDirectory "$SMPROGRAMS\TlapOS Terminal"
  CreateShortcut "$SMPROGRAMS\TlapOS Terminal\TlapOS Terminal.lnk" "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" \
    '-NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\conectar.ps1"' "$INSTDIR\icono.ico"
  CreateShortcut "$SMPROGRAMS\TlapOS Terminal\Configurar la terminal.lnk" "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" \
    '-NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\configurar.ps1"' "$INSTDIR\icono.ico"
  CreateShortcut "$DESKTOP\TlapOS Terminal.lnk" "$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" \
    '-NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\conectar.ps1"' "$INSTDIR\icono.ico"

  WriteRegStr HKCU "${CLAVE_DESINST}" "DisplayName" "${NOMBRE}"
  WriteRegStr HKCU "${CLAVE_DESINST}" "DisplayVersion" "${VERSION}"
  WriteRegStr HKCU "${CLAVE_DESINST}" "DisplayIcon" "$INSTDIR\icono.ico"
  WriteRegStr HKCU "${CLAVE_DESINST}" "UninstallString" '"$INSTDIR\Desinstalar.exe"'
  WriteRegDWORD HKCU "${CLAVE_DESINST}" "NoModify" 1

  ; instalación silenciosa con la dirección ya puesta:  Instalar-TlapOS-Terminal.exe /S /SERVIDOR=192.168.1.50
  ${GetParameters} $0
  ${GetOptions} $0 "/SERVIDOR=" $1
  ${If} $1 != ""
    nsExec::Exec '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\configurar.ps1" -Silencioso -Servidor "$1"'
  ${EndIf}
SectionEnd

Function ConfigurarAhora
  Exec '"$SYSDIR\WindowsPowerShell\v1.0\powershell.exe" -NoProfile -ExecutionPolicy Bypass -File "$INSTDIR\configurar.ps1"'
FunctionEnd

Section "Uninstall"
  ; La configuración (%APPDATA%\TlapOS-Terminal) y la llave (~\.ssh\tlapos_terminal) se conservan a propósito.
  Delete "$INSTDIR\conectar.ps1"
  Delete "$INSTDIR\configurar.ps1"
  Delete "$INSTDIR\icono.ico"
  Delete "$INSTDIR\Desinstalar.exe"
  RMDir "$INSTDIR"
  Delete "$SMPROGRAMS\TlapOS Terminal\TlapOS Terminal.lnk"
  Delete "$SMPROGRAMS\TlapOS Terminal\Configurar la terminal.lnk"
  RMDir "$SMPROGRAMS\TlapOS Terminal"
  Delete "$DESKTOP\TlapOS Terminal.lnk"
  DeleteRegKey HKCU "${CLAVE_DESINST}"
SectionEnd
