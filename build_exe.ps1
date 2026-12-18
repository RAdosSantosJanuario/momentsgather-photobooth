# Build "MomentsGather Fotobox.exe": one file, no console, nothing to install.
#
#   powershell -File tools\photobooth\build_exe.ps1 [-Python <python.exe>]
#
# The Python given needs PyInstaller (pip install pyinstaller); Tk ships with
# Python on Windows. The result lands in tools\photobooth\dist (git-ignored),
# or in -DistPath: a running Fotobox locks its own .exe, so a build next to
# one that is open has to go elsewhere.
# The .exe is not code-signed, so Windows SmartScreen asks once on a new
# computer ("Weitere Informationen" -> "Trotzdem ausfuehren").
param([string]$Python = "python", [string]$DistPath = "")

$ErrorActionPreference = "Stop"
$here = $PSScriptRoot
if (-not $DistPath) { $DistPath = "$here\dist" }
& $Python -m PyInstaller --noconfirm --clean --onefile --windowed `
    --name "MomentsGather Fotobox" `
    --icon "$here\assets\app.ico" `
    --version-file "$here\version_info.txt" `
    --add-data "$here\assets;assets" `
    --distpath "$DistPath" --workpath "$here\build" --specpath "$here\build" `
    "$here\photobooth_app.py"
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Get-Item "$DistPath\MomentsGather Fotobox.exe" | Select-Object Name, Length, LastWriteTime
