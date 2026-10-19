$ErrorActionPreference = "Stop"

$ProjectRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$Prefix = Join-Path $ProjectRoot ".toolcache\NeMoSpeech"
$Installer = Join-Path $env:TEMP "babel-nemo-install-v0.2.0.ps1"
$InstallerUrl = "https://raw.githubusercontent.com/NVIDIA/NeMo-Speech.cpp/v0.2.0/scripts/install.ps1"

Write-Host "Descargando instalador oficial de NeMo-Speech.cpp v0.2.0..."
Invoke-WebRequest -Uri $InstallerUrl -OutFile $Installer

try {
    & $Installer `
        -Version "0.2.0" `
        -Backend cpu `
        -Profile server `
        -BinaryOnly `
        -NoModifyPath `
        -Prefix $Prefix
    if ($LASTEXITCODE -ne 0) {
        throw "La instalación de NeMo-Speech.cpp terminó con código $LASTEXITCODE."
    }
}
finally {
    Remove-Item -LiteralPath $Installer -Force -ErrorAction SilentlyContinue
}

Write-Host "Runtime NeMo-Speech.cpp CPU instalado en $Prefix. No se añadió a PATH y no se inició ningún servidor."
