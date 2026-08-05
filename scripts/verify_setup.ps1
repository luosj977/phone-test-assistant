# phone-test-assistant environment verification
# Usage: powershell -ExecutionPolicy Bypass -File scripts\verify_setup.ps1

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

function Write-Check($name, $ok, $detail) {
    $mark = if ($ok) { "[OK]" } else { "[FAIL]" }
    Write-Host "$mark $name" -ForegroundColor $(if ($ok) { "Green" } else { "Red" })
    if ($detail) { Write-Host "     $detail" }
}

Write-Host "========================================"
Write-Host "  phone-test-assistant - verify setup"
Write-Host "  dir: $root"
Write-Host "========================================"
Write-Host ""

# 1. .python-version
$expectedPy = $null
if (Test-Path ".python-version") {
    $expectedPy = (Get-Content ".python-version" -Raw).Trim()
    Write-Check ".python-version" $true "required Python $expectedPy"
} else {
    Write-Check ".python-version" $false "missing; run: pyenv local 3.12.10"
}

# 2. pyenv
$pyenvOk = [bool](Get-Command pyenv -ErrorAction SilentlyContinue)
if ($pyenvOk) {
    $pyenvDetail = (pyenv version 2>&1 | Out-String).Trim()
} else {
    $pyenvDetail = "install pyenv-win and add to PATH"
}
Write-Check "pyenv-win" $pyenvOk $pyenvDetail

# 3. Python interpreter
$python = $null
if ($pyenvOk) {
    $python = (pyenv which python 2>&1 | Out-String).Trim()
}
$pyOk = $python -and (Test-Path $python)
if ($pyOk) {
    $pyDetail = $python
} else {
    $pyDetail = "pyenv cannot resolve python"
}
Write-Check "Python interpreter" $pyOk $pyDetail

# 4. Python version
if ($pyOk) {
    $actualPy = (& $python --version 2>&1 | Out-String).Trim() -replace "^Python ", ""
    $verMatch = (-not $expectedPy) -or ($actualPy -eq $expectedPy)
    $verDetail = "actual $actualPy"
    if ($expectedPy -and -not $verMatch) {
        $verDetail = "$verDetail, need $expectedPy"
    }
    Write-Check "Python version" $verMatch $verDetail
}

# 5. PySide6
$pysideOk = $false
if ($pyOk) {
    & $python -c "import PySide6" 2>$null
    $pysideOk = ($LASTEXITCODE -eq 0)
}
if ($pysideOk) {
    $pysideDetail = "installed"
} else {
    $pysideDetail = "run: pyenv exec python -m pip install -r requirements.txt"
}
Write-Check "PySide6" $pysideOk $pysideDetail

# 6. pymobiledevice3
$pmdOk = $false
if ($pyOk) {
    & $python -c "import pymobiledevice3" 2>$null
    $pmdOk = ($LASTEXITCODE -eq 0)
}
if ($pmdOk) {
    $pmdDetail = "installed"
} else {
    $pmdDetail = "run: pyenv exec python -m pip install -r requirements.txt"
}
Write-Check "pymobiledevice3" $pmdOk $pmdDetail

# 7. adb
$adb = Get-Command adb -ErrorAction SilentlyContinue
if ($adb) {
    $adbDetail = $adb.Source
} else {
    $adbDetail = "optional: install Platform-Tools or set path in app settings"
}
Write-Check "adb (Android)" ([bool]$adb) $adbDetail

# 8. Apple Mobile Device Service
$appleSvc = Get-Service "Apple Mobile Device Service" -ErrorAction SilentlyContinue
$svcOk = $appleSvc -and ($appleSvc.Status -eq "Running")
if ($svcOk) {
    $svcDetail = "Running"
} else {
    $svcDetail = "install: winget install Apple.AppleApplicationSupport.x64 Apple.AppleMobileDeviceSupport"
}
Write-Check "Apple Mobile Device Service" $svcOk $svcDetail

# 9. USB PnP
$pnp = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
    Where-Object { $_.FriendlyName -match "Apple iPhone|Apple Mobile Device USB" }
$pnpOk = [bool]$pnp
if ($pnpOk) {
    $pnpDetail = ($pnp | Select-Object -First 2 FriendlyName | ForEach-Object { $_.FriendlyName }) -join ", "
} else {
    $pnpDetail = "no iPhone in Device Manager; check cable and USB port"
}
Write-Check "USB physical (PnP)" $pnpOk $pnpDetail

# 10. iOS usbmux
$usbmuxOk = $false
$iosCount = -1
$iosDetail = "skipped (Python deps missing)"
if ($pyOk -and $pmdOk) {
    $checkScript = Join-Path $root "scripts\check_ios_usbmux.py"
    $lines = & $python $checkScript 2>&1 | ForEach-Object { "$_" }
    $first = ($lines | Select-Object -First 1)
    if ($first -match "^ERR:") {
        $usbmuxOk = $false
        $iosDetail = "usbmux failed ($first); install Apple Mobile Device Support"
    } elseif ($first -match "^\d+$") {
        $usbmuxOk = $true
        $iosCount = [int]$first
        if ($iosCount -eq 0) {
            $iosDetail = "usbmux OK but 0 devices: unlock iPhone, trust PC, enable Developer Mode, replug USB"
        } else {
            $serials = ($lines | Where-Object { $_ -match "^SERIAL:" }) -replace "^SERIAL:", ""
            $iosDetail = "found ${iosCount} device(s): $($serials -join ', ')"
        }
    } else {
        $iosDetail = "unexpected output: $first"
    }
}
Write-Check "iOS usbmux enum" ($usbmuxOk -and ($iosCount -gt 0)) $iosDetail

Write-Host ""
Write-Host "========================================"
if ($pyOk -and $pysideOk -and $pmdOk -and $svcOk) {
    Write-Host "  Dev env ready. If iOS count is 0, fix phone trust/Developer Mode." -ForegroundColor Cyan
} else {
    Write-Host "  Some checks failed. See [FAIL] items above." -ForegroundColor Yellow
}
Write-Host "  Full guide: docs/setup.md"
Write-Host "========================================"
