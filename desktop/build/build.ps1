<#
Builds the Windows installer: build\output\Inkling-Setup-<version>.exe

    .\build\build.ps1 -Server https://ai.example.com -Version 1.0.0
    .\build\build.ps1 -Server https://ai.example.com -Version 1.0.0 -CertFile code-signing.pfx   # signed (password in $env:CERT_PASSWORD)
    .\build\build.ps1 -Server https://ai.example.com -Voice      # also bundle voice and the webcam check-in (a much bigger download)

Needs Python 3.12, Rust 1.90 or newer (rustup.rs, for the Harper grammar engine) and Inno Setup 6.3 or newer
(winget install JRSoftware.InnoSetup). Customers need none of them. Runs in Windows PowerShell 5.1 or PowerShell 7.
Every step that can fail stops the build with a message, so a broken installer is never produced.
#>
param(
    [Parameter(Mandatory = $true)][string]$Server,
    [string]$Version = "1.0.0",
    [string]$CertFile = "",
    [switch]$Voice
)
$ErrorActionPreference = "Stop"
$ProgressPreference = "SilentlyContinue"
$env:PYTHONUTF8 = "1"                  # Python reads and writes UTF-8 whatever the console code page is
$env:PIP_DISABLE_PIP_VERSION_CHECK = "1"
$Root = Split-Path -Parent $PSScriptRoot          # desktop\
$Build = $PSScriptRoot
$Utf8 = New-Object System.Text.UTF8Encoding $false # files Python reads: UTF-8 without a byte-order mark
Set-Location $Root

function Invoke-Checked([string]$What, [scriptblock]$Command) {
    # PowerShell doesn't stop when a program (python, pip, cargo, ISCC) fails; this does.
    $global:LASTEXITCODE = 0
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What failed (exit code $LASTEXITCODE)." }
}

function Get-PythonVersion([string]$Exe, [string[]]$PyArgs) {
    # "3.12" or "" (never throws: Windows PowerShell treats a program's error output as an error when redirected)
    $ErrorActionPreference = "Continue"
    if (-not (Get-Command $Exe -ErrorAction SilentlyContinue)) { return "" }
    try { $out = & $Exe @PyArgs -c "import sys; print('%d.%d' % sys.version_info[:2])" 2>$null } catch { return "" }
    if ($LASTEXITCODE -ne 0) { return "" }
    return "$out".Trim()
}

# ---------------------------------------------------------------- checks before spending half an hour
if ($Server -notmatch '^https://[A-Za-z0-9.-]+(:\d+)?(/\S*)?$') {
    throw "-Server must be the address of the Inkling AI service, starting with https:// (got '$Server')."
}
$Server = $Server.TrimEnd("/")
if ($Version -notmatch '^\d+(\.\d+){0,3}$') { throw "-Version must be numbers and dots, like 1.2.0 (got '$Version')." }
if ($CertFile -and -not (Test-Path -LiteralPath $CertFile)) { throw "Certificate file not found: $CertFile" }
if (-not (Get-Command cargo -ErrorAction SilentlyContinue)) {
    throw "Rust isn't installed (https://rustup.rs). It compiles the Harper grammar engine."
}
$iscc = @("${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe", "$env:ProgramFiles\Inno Setup 6\ISCC.exe",
          "$env:LOCALAPPDATA\Programs\Inno Setup 6\ISCC.exe") | Where-Object { Test-Path -LiteralPath $_ } | Select-Object -First 1
if (-not $iscc) { $iscc = (Get-Command ISCC.exe -ErrorAction SilentlyContinue).Source }
if (-not $iscc) { throw "Inno Setup 6 isn't installed (winget install JRSoftware.InnoSetup)." }
$isccVersion = "$((Get-Item -LiteralPath $iscc).VersionInfo.FileVersion)"
if ($isccVersion -match '^(\d+)\.(\d+)' -and ([int]$Matches[1] -lt 6 -or ([int]$Matches[1] -eq 6 -and [int]$Matches[2] -lt 3))) {
    throw "Inno Setup $isccVersion is too old: installer.iss needs 6.3 or newer."
}

# A Python 3.12 to build with: the one GitHub Actions set up, else the py launcher, else python on PATH.
$candidates = @()
if ($env:pythonLocation) { $candidates += , @("$env:pythonLocation\python.exe") }
$candidates += , @("py", "-3.12")
$candidates += , @("python")
$BaseExe = $null
$BaseArgs = @()
foreach ($c in $candidates) {
    $rest = @($c | Select-Object -Skip 1)
    if ((Get-PythonVersion $c[0] $rest) -eq "3.12") { $BaseExe = $c[0]; $BaseArgs = $rest; break }
}
if (-not $BaseExe) { throw "Python 3.12 isn't installed (https://www.python.org/downloads/)." }

Write-Host "1/8 Build environment ($BaseExe $BaseArgs)"
$Venv = "$Build\venv"
if (-not (Test-Path -LiteralPath "$Venv\Scripts\python.exe")) {
    Invoke-Checked "Creating the build environment" { & $BaseExe @BaseArgs -m venv $Venv }
}
$Py = "$Venv\Scripts\python.exe"
Invoke-Checked "Updating pip" { & $Py -m pip install --upgrade pip==25.3 }
# Everything in requirements.txt except Harper, which is compiled on its own below so a Rust problem shows up as one.
$req = "$Build\requirements-app.txt"
$lines = [string[]](Get-Content -LiteralPath "$Root\requirements.txt" -Encoding UTF8 | Where-Object { $_ -notmatch 'native[\\/]harper_py' })
[IO.File]::WriteAllLines($req, $lines, $Utf8)
# constraints.txt pins every dependency of a dependency too, so a new release elsewhere can't break the build.
Invoke-Checked "Installing Inkling's packages" {
    & $Py -m pip install --prefer-binary -r $req -r "$Build\requirements-build.txt" -c "$Build\constraints.txt"
}
if ($Voice) {
    Invoke-Checked "Installing the voice packages" { & $Py -m pip install --prefer-binary -r "$Root\requirements-voice.txt" -c "$Build\constraints.txt" }
}
Invoke-Checked "Checking the installed packages fit together" { & $Py -m pip check }

Write-Host "2/8 Harper grammar engine (Rust)"
Invoke-Checked "cargo" { cargo --version }
$wheels = "$Build\wheels"
if (Test-Path -LiteralPath $wheels) { Remove-Item -LiteralPath $wheels -Recurse -Force }
Invoke-Checked "Compiling the Harper grammar engine" {
    & "$Venv\Scripts\maturin.exe" build --release --locked --manifest-path "$Root\native\harper_py\Cargo.toml" --out $wheels --interpreter $Py
}
$wheel = Get-ChildItem -Path "$wheels\inkling_harper-*.whl" | Select-Object -First 1
if (-not $wheel) { throw "The Harper wheel wasn't produced in $wheels." }
Invoke-Checked "Installing the Harper grammar engine" { & $Py -m pip install --force-reinstall --no-deps $wheel.FullName }

Write-Host "3/8 Neural grammar model"
if (-not (Test-Path -LiteralPath "$Root\inkling\models\gec-t5-small\model.bin")) {
    # Converting the model needs torch and transformers. They go in an environment of their own so they can't end
    # up inside the app or in its licence notices.
    $ModelVenv = "$Build\venv-model"
    if (-not (Test-Path -LiteralPath "$ModelVenv\Scripts\python.exe")) {
        Invoke-Checked "Creating the model environment" { & $BaseExe @BaseArgs -m venv $ModelVenv }
    }
    $MPy = "$ModelVenv\Scripts\python.exe"
    Invoke-Checked "Installing torch (CPU)" { & $MPy -m pip install torch==2.9.1 --index-url https://download.pytorch.org/whl/cpu }
    Invoke-Checked "Installing the model converter" {
        & $MPy -m pip install --prefer-binary transformers==4.57.1 huggingface_hub==0.36.0 ctranslate2==4.6.0 sentencepiece==0.2.0 numpy==2.5.0
    }
    Invoke-Checked "Fetching the grammar model" { & $MPy "$Root\tools\fetch_gec_model.py" }
}

Write-Host "4/8 Tests"
Invoke-Checked "The tests" { & $Py -m pytest -q tests }

Write-Host "5/8 AI service address: $Server"
[IO.File]::WriteAllText("$Root\inkling\service.json", (@{ server = $Server } | ConvertTo-Json), $Utf8)

Write-Host "6/8 Licence notices for everything bundled"
# Build tools that are installed in the build environment but not shipped inside Inkling.
$buildOnly = @("pip", "setuptools", "wheel", "pyinstaller", "pyinstaller-hooks-contrib", "altgraph", "pefile", "pywin32-ctypes",
               "pip-licenses", "prettytable", "wcwidth", "pytest", "pluggy", "iniconfig", "pillow", "maturin")
$listing = "$Build\licences-listing.txt"
Invoke-Checked "Listing licences" {
    & $Py -m piplicenses --from=mixed --with-license-file --no-license-path --format=plain-vertical --output-file $listing --ignore-packages @buildOnly
}
$header = @"
Inkling includes the open-source components listed below, each under its own licence.
PySide6 / Qt are used under the GNU LGPL v3: they are shipped as separate, replaceable files in the
installation folder, and their source is available from https://download.qt.io/official_releases/QtForPython/.
pdfium (inside pypdfium2) is under the BSD-3-Clause and Apache-2.0 licences.
The Harper grammar engine (inkling-harper) is built from Automattic's harper-core, under the Apache License 2.0.
The neural grammar model is Unbabel/gec-t5_small, under the Apache License 2.0.


"@
[IO.File]::WriteAllText("$Build\THIRD_PARTY_NOTICES.txt", $header + [IO.File]::ReadAllText($listing, $Utf8), $Utf8)
# Nothing GPL- or AGPL-only may be bundled into a closed-source product. (PySide6 is LGPL; PyInstaller is GPL but a
# build tool whose licence allows building closed-source apps, so it is in $buildOnly.)
Invoke-Checked "The GPL/AGPL licence check" { & $Py "$Build\licence_check.py" @buildOnly }

Write-Host "7/8 Inkling.exe"
$env:QT_QPA_PLATFORM = "offscreen"
Invoke-Checked "Drawing the icon" { & $Py "$Build\make_icon.py" }
Remove-Item Env:\QT_QPA_PLATFORM
$v = (($Version.Split(".") + @("0", "0", "0"))[0..3]) -join ", "
$versionInfo = @"
VSVersionInfo(ffi=FixedFileInfo(filevers=($v), prodvers=($v)), kids=[StringFileInfo([StringTable('040904B0', [
  StringStruct('ProductName', 'Inkling'), StringStruct('FileDescription', 'Inkling contract companion'),
  StringStruct('FileVersion', '$Version'), StringStruct('ProductVersion', '$Version'),
  StringStruct('OriginalFilename', 'Inkling.exe'), StringStruct('CompanyName', 'Inkling')])]), VarFileInfo([VarStruct('Translation', [1033, 1200])])])
"@
[IO.File]::WriteAllText("$Build\version.txt", $versionInfo, $Utf8)
$env:INKLING_VOICE = if ($Voice) { "1" } else { "0" }
Invoke-Checked "PyInstaller" { & $Py -m PyInstaller "$Build\inkling.spec" --distpath "$Build\dist" --workpath "$Build\work" --noconfirm --clean }
$App = "$Build\dist\Inkling"
if (-not (Test-Path -LiteralPath "$App\Inkling.exe")) { throw "PyInstaller didn't produce $App\Inkling.exe." }
$size = (Get-ChildItem -LiteralPath $App -Recurse -File | Measure-Object -Property Length -Sum).Sum / 1MB
Write-Host ("   Inkling folder: {0:N0} MB" -f $size)

# The built app checks itself (dictionary, parser, Harper, grammar model, PDFs, Qt and its Windows plugin, every
# module, the AI service address) and must pass before anything is packaged.
$selfTestLog = "$env:APPDATA\Inkling\self-test.log"
if (Test-Path -LiteralPath $selfTestLog) { Remove-Item -LiteralPath $selfTestLog -Force }
$proc = Start-Process -FilePath "$App\Inkling.exe" -ArgumentList "--self-test" -PassThru
$null = $proc.Handle  # keeps the exit code readable after the process ends
if (-not $proc.WaitForExit(600000)) { $proc.Kill(); throw "The built app's self-test didn't finish within 10 minutes." }
if (Test-Path -LiteralPath $selfTestLog) {
    Copy-Item -LiteralPath $selfTestLog "$Build\self-test.log" -Force
    Get-Content -LiteralPath $selfTestLog -Encoding UTF8 | ForEach-Object { Write-Host "   $_" }
} else {
    Write-Host "   (no self-test.log was written)"
}
if ($proc.ExitCode -ne 0) {
    $errors = "$env:APPDATA\Inkling\errors.log"
    if (Test-Path -LiteralPath $errors) {
        Copy-Item -LiteralPath $errors "$Build\errors.log" -Force
        Get-Content -LiteralPath $errors -Encoding UTF8 -Tail 40 | ForEach-Object { Write-Host "   $_" }
    }
    throw "The built app failed its self-test (exit code $($proc.ExitCode)); see above."
}

function Invoke-Sign([string]$File) {
    if (-not $CertFile) { return }
    $signtool = Get-ChildItem -Path "${env:ProgramFiles(x86)}\Windows Kits\10\bin\*\x64\signtool.exe" -ErrorAction SilentlyContinue |
        Sort-Object FullName -Descending | Select-Object -First 1
    if (-not $signtool) { throw "signtool.exe wasn't found (install the Windows 10/11 SDK)." }
    $signArgs = @("sign", "/f", $CertFile, "/fd", "SHA256", "/tr", "http://timestamp.digicert.com", "/td", "SHA256")
    if ($env:CERT_PASSWORD) { $signArgs += @("/p", $env:CERT_PASSWORD) }
    Invoke-Checked "Signing $File" { & $signtool.FullName @signArgs $File }
}
Invoke-Sign "$App\Inkling.exe"

Write-Host "8/8 Installer (Inno Setup $isccVersion)"
$setup = "$Build\output\Inkling-Setup-$Version.exe"
if (Test-Path -LiteralPath $setup) { Remove-Item -LiteralPath $setup -Force }
Push-Location $Build
try { Invoke-Checked "Inno Setup" { & $iscc "/DAppVersion=$Version" "installer.iss" } }
finally { Pop-Location }
if (-not (Test-Path -LiteralPath $setup)) { throw "Inno Setup didn't produce $setup." }
Invoke-Sign $setup
# The exact package versions inside this build, to pin or audit later.
& $Py -m pip freeze --exclude-editable | Out-File -FilePath "$Build\output\build-packages.txt" -Encoding utf8
Write-Host ("Done: {0} ({1:N0} MB)" -f $setup, ((Get-Item -LiteralPath $setup).Length / 1MB))
