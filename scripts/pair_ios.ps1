# iPhone USB pairing helper
# Usage: powershell -ExecutionPolicy Bypass -File scripts\pair_ios.ps1

$ErrorActionPreference = "Continue"
$root = Split-Path -Parent (Split-Path -Parent $MyInvocation.MyCommand.Path)
Set-Location $root

Write-Host "========================================"
Write-Host "  iPhone USB pairing helper"
Write-Host "========================================"
Write-Host ""

$svc = Get-Service "Apple Mobile Device Service" -ErrorAction SilentlyContinue
if (-not $svc -or $svc.Status -ne "Running") {
    Write-Host "[FAIL] Apple Mobile Device Service not running."
    Write-Host "Run as admin:"
    Write-Host "  winget install Apple.AppleApplicationSupport.x64 Apple.AppleMobileDeviceSupport"
    exit 1
}
Write-Host "[OK] Apple Mobile Device Service is Running"

$pnp = Get-PnpDevice -PresentOnly -ErrorAction SilentlyContinue |
    Where-Object { $_.FriendlyName -match "Apple iPhone|Apple Mobile Device USB" }
if (-not $pnp) {
    Write-Host "[FAIL] No iPhone in Device Manager. Check USB cable and port."
    exit 1
}
Write-Host "[OK] iPhone hardware visible in Device Manager"

Write-Host ""
Write-Host "On your iPhone, do ALL of the following:"
Write-Host "  1. Unlock and keep screen on"
Write-Host "  2. Unplug and replug USB cable"
Write-Host "  3. Tap Trust This Computer, enter passcode"
Write-Host "  4. Settings -> Privacy and Security -> Developer Mode -> ON, then reboot"
Write-Host ""

$python = $null
if (Get-Command pyenv -ErrorAction SilentlyContinue) {
    $python = (pyenv which python 2>&1 | Out-String).Trim()
}
if (-not $python -or -not (Test-Path $python)) {
    Write-Host "[WARN] pyenv python not found, skip usbmux poll"
} else {
    Write-Host "Polling usbmux every 3s (Ctrl+C to stop)..."
    Write-Host ""
    for ($i = 1; $i -le 40; $i++) {
        $out = & $python (Join-Path $root "scripts\check_ios_usbmux.py") 2>&1 | Select-Object -First 1
        if ($out -match "^\d+$" -and [int]$out -gt 0) {
            Write-Host "[OK] Detected $out iOS device(s). Open run.bat and click Refresh."
            exit 0
        }
        Write-Host "  try $i/40: usbmux devices = $out"
        Start-Sleep -Seconds 3
    }
    Write-Host ""
    Write-Host "[FAIL] Still 0 devices after polling."
}

Write-Host "Try opening Apple Devices app to finish pairing..."
$started = $false
foreach ($name in @("AppleDevices", "Apple Devices", "iTunes")) {
    try {
        Start-Process $name -ErrorAction Stop
        $started = $true
        Write-Host "[INFO] Launched: $name"
        break
    } catch {
        continue
    }
}
if (-not $started) {
    Write-Host "[INFO] Open Apple Devices from Microsoft Store manually."
}

Write-Host ""
Write-Host "After trusting on iPhone, run:"
Write-Host "  powershell -ExecutionPolicy Bypass -File scripts\verify_setup.ps1"
Write-Host "========================================"
