; Instalador de TlapOS para Windows (Inno Setup 6). Lo arma  construir.ps1  (no se instala aquí).
; Instala POR USUARIO (sin permisos de administrador):
;   programa  -> %LOCALAPPDATA%\Programs\TlapOS
;   datos     -> %LOCALAPPDATA%\TlapOS\data     (el programa guarda aquí todo; actualizar o desinstalar NO lo borra)
#ifndef Version
  #define Version "1.0.0"
#endif

[Setup]
AppId={{6B0E1C52-7A4D-4F3E-9C1A-2D5E8B7F4A11}
AppName=TlapOS
AppVersion={#Version}
AppPublisher=TlapOS
DefaultDirName={autopf}\TlapOS
DefaultGroupName=TlapOS
PrivilegesRequired=lowest
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=..\..\dist
OutputBaseFilename=Instalar-TlapOS-{#Version}
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
SetupIconFile=..\icono\icono.ico
UninstallDisplayIcon={app}\TlapOS.exe
UninstallDisplayName=TlapOS
DisableProgramGroupPage=yes

[Languages]
Name: "spanish"; MessagesFile: "compiler:Languages\Spanish.isl"

[Tasks]
Name: "escritorio"; Description: "Crear un acceso directo en el Escritorio"; GroupDescription: "Accesos directos:"

[Components]
Name: "programa"; Description: "Programa TlapOS"; Types: full compact custom; Flags: fixed
Name: "semilla"; Description: "Catálogo y precios iniciales (solo si esta computadora aún no tiene datos)"; Types: full compact custom
#ifdef ConFotos
Name: "fotos"; Description: "Fotos de productos (ocupan mucho espacio)"; Types: full
#endif

[Files]
Source: "..\..\dist\TlapOS\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion; Components: programa
; Datos iniciales: NUNCA pisan lo que ya exista y NUNCA se borran al desinstalar.
Source: "..\..\data\config.json"; DestDir: "{localappdata}\TlapOS\data"; Flags: onlyifdoesntexist uninsneveruninstall; Components: semilla
Source: "..\..\data\tlapalero.db"; DestDir: "{localappdata}\TlapOS\data"; Flags: onlyifdoesntexist uninsneveruninstall; Components: semilla
#ifdef ConFotos
Source: "..\..\data\imagenes\*"; DestDir: "{localappdata}\TlapOS\data\imagenes"; Flags: recursesubdirs createallsubdirs onlyifdoesntexist uninsneveruninstall; Components: fotos
#endif

[Icons]
Name: "{autoprograms}\TlapOS"; Filename: "{app}\TlapOS.exe"
Name: "{autoprograms}\TlapOS (consola)"; Filename: "{app}\TlapOS-Consola.exe"
Name: "{autodesktop}\TlapOS"; Filename: "{app}\TlapOS.exe"; Tasks: escritorio

[Run]
Filename: "{app}\TlapOS.exe"; Description: "Abrir TlapOS ahora"; Flags: postinstall nowait skipifsilent

[UninstallDelete]
; Solo se borran los archivos del programa; la carpeta de datos del negocio se conserva a propósito.
Type: filesandordirs; Name: "{app}"
