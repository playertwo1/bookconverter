# Builds release_dist\BookConverter-<Version>-Windows-x64.zip in a fresh venv.
param(
    [string]$Version = 'pc-1.2.0',
    [string]$Python = 'python'
)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$root = (Resolve-Path (Join-Path $PSScriptRoot '..\..')).Path
Push-Location $root
try {
    Remove-Item -Recurse -Force -ErrorAction SilentlyContinue .venv-winbuild, build\windows_gui, release_dist
    & $Python -m venv .venv-winbuild
    $py = Join-Path $root '.venv-winbuild\Scripts\python.exe'
    & $py -m pip install --require-hashes -r requirements.txt
    & $py -m pip install -r tools\windows_gui\requirements-build.txt
    & $py -m PyInstaller --noconfirm --clean --distpath release_dist --workpath build\windows_gui tools\windows_gui\bookconverter.spec
    $zip = "release_dist\BookConverter-$Version-Windows-x64.zip"
    Compress-Archive -Path release_dist\BookConverter -DestinationPath $zip
    "$((Get-FileHash $zip -Algorithm SHA256).Hash.ToLower())  $(Split-Path $zip -Leaf)" |
        Out-File release_dist\SHA256SUMS.txt -Encoding ascii
} finally {
    Pop-Location
}
