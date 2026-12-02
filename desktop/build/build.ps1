<#
Builds the Windows installer: build\output\Inkling-Setup-<version>.exe

    .\build\build.ps1 -Server https://ai.example.com -Version 1.0.0
    .\build\build.ps1 -Server https://ai.example.com -Version 1.0.0 -CertFile code-signing.pfx   # signed (password in $env:CERT_PASSWORD)

Needs Python 3.12, Rust (rustup.rs, for the Harper grammar engine) and Inno Setup 6 (winget install JRSoftware.InnoSetup).
Customers need none of them.
#>
param(
    [Parameter(Mandatory = $true)][string]$Server,
    [string]$Version = "1.0.0",
    [string]$CertFile = ""
)
$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot          # desktop\
$Build = $PSScriptRoot
Set-Location $Root

Write-Host "1/7 Build environment"
if (-not (Test-Path "$Build\venv")) { py -3.12 -m venv "$Build\venv" }
$Py = "$Build\venv\Scripts\python.exe"
& $Py -m pip install --upgrade pip | Out-Null
& $Py -m pip install -r requirements.txt pyinstaller==6.11.1 pip-licenses==5.0.0 pillow==11.0.0 pytest==8.3.4
if ($LASTEXITCODE) { throw "pip install failed" }

Write-Host "   Neural grammar model (download and convert once; needs torch only here, not in the app)"
if (-not (Test-Path "inkling\models\gec-t5-small\model.bin")) {
    & $Py -m pip install torch==2.5.1 --index-url https://download.pytorch.org/whl/cpu
    & $Py -m pip install transformers==4.57.1 huggingface_hub
    & $Py tools\fetch_gec_model.py
    if ($LASTEXITCODE) { throw "fetching the grammar model failed" }
}

Write-Host "2/7 Tests"
& $Py -m pytest -q tests
if ($LASTEXITCODE) { throw "tests failed: not building" }

Write-Host "3/7 AI service address: $Server"
@{ server = $Server } | ConvertTo-Json | Set-Content -Encoding utf8 "inkling\service.json"

Write-Host "4/7 Licence notices for everything bundled"
$notices = "$Build\THIRD_PARTY_NOTICES.txt"
@"
Inkling includes the open-source components listed below, each under its own licence.
PySide6 / Qt are used under the GNU LGPL v3: they are shipped as separate, replaceable files in the
installation folder, and their source is available from https://download.qt.io/official_releases/QtForPython/.
pdfium (inside pypdfium2) is under the BSD-3-Clause and Apache-2.0 licences.

"@ | Set-Content -Encoding utf8 $notices
& $Py -m pip_licenses --from=mixed --with-license-file --no-license-path --format=plain-vertical `
    --ignore-packages torch transformers huggingface-hub safetensors tokenizers pyinstaller pyinstaller-hooks-contrib pip-licenses pytest pluggy iniconfig altgraph pefile pywin32-ctypes prettytable wcwidth packaging setuptools pip `
    | Add-Content -Encoding utf8 $notices
& $Py -m pip_licenses --from=mixed --partial-match --fail-on="Affero;GNU General Public License v2;GNU General Public License v3;GPL-2.0;GPL-3.0;GPLv2;GPLv3" | Out-Null
if ($LASTEXITCODE) { throw "A GPL/AGPL package is installed; it can't be bundled into a closed-source product." }

Write-Host "5/7 Icon and version"
& $Py "$Build\make_icon.py"
$v = ($Version.Split(".") + @("0", "0", "0"))[0..3] -join ", "
@"
VSVersionInfo(ffi=FixedFileInfo(filevers=($v), prodvers=($v)), kids=[StringFileInfo([StringTable('040904B0', [
  StringStruct('ProductName', 'Inkling'), StringStruct('FileDescription', 'Inkling contract companion'),
  StringStruct('FileVersion', '$Version'), StringStruct('ProductVersion', '$Version'),
  StringStruct('OriginalFilename', 'Inkling.exe'), StringStruct('CompanyName', 'Inkling')])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"@ | Set-Content -Encoding utf8 "$Build\version.txt"

Write-Host "6/7 Inkling.exe"
& $Py -m PyInstaller "$Build\inkling.spec" --distpath "$Build\dist" --workpath "$Build\work" --noconfirm --clean
if ($LASTEXITCODE) { throw "PyInstaller failed" }
$t = Start-Process "$Build\dist\Inkling\Inkling.exe" -ArgumentList "--self-test" -Wait -PassThru
if ($t.ExitCode) { throw "the built app failed its self-test (see %APPDATA%\Inkling\self-test.log)" }

function Sign($file) {
    if ($CertFile) {
        $signtool = Get-ChildItem "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" | Sort-Object FullName -Descending | Select-Object -First 1
        & $signtool.FullName sign /f $CertFile /p $env:CERT_PASSWORD /fd SHA256 /tr http://timestamp.digicert.com /td SHA256 $file
        if ($LASTEXITCODE) { throw "signing $file failed" }
    }
}
Sign "$Build\dist\Inkling\Inkling.exe"

Write-Host "7/7 Installer"
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $iscc) { throw "Inno Setup 6 isn't installed (winget install JRSoftware.InnoSetup)" }
Push-Location $Build
& $iscc "/DAppVersion=$Version" installer.iss
Pop-Location
if ($LASTEXITCODE) { throw "Inno Setup failed" }
Sign "$Build\output\Inkling-Setup-$Version.exe"
Write-Host "Done: $Build\output\Inkling-Setup-$Version.exe"
