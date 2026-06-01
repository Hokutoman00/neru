# Neru v0 demo: 90s session with daemon + 4 injected chats.
# ASCII-only comments for cross-encoding safety on JP-Windows PowerShell.
$ErrorActionPreference = "Continue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

$py = Join-Path $here ".venv\Scripts\python.exe"
if (-not (Test-Path $py)) {
    Write-Error "venv not found. Run start.ps1 first."
    exit 1
}

Write-Host "[demo] starting Neru daemon ..."
$daemon = Start-Process -FilePath $py -ArgumentList "neuro_loop.py" -PassThru -NoNewWindow

function Inject($msg) {
    Write-Host "[demo] CHAT >> $msg"
    & $py perception.py chat $msg | Out-Null
}

Start-Sleep -Seconds 8
Inject ([char]0x30CD + [char]0x30EB + [char]0x3063 + [char]0x3066 + [char]0x4ECA + [char]0x4F55 + [char]0x898B + [char]0x3048 + [char]0x3066 + [char]0x308B + "?")  # "Neru, what do you see now?"

Start-Sleep -Seconds 17
Inject ([char]0x30B3 + [char]0x30FC + [char]0x30C9 + [char]0x66F8 + [char]0x3044 + [char]0x3066 + [char]0x308B + [char]0x307F + [char]0x305F + [char]0x3044 + "?")  # "looks like coding?"

Start-Sleep -Seconds 25
Inject ([char]0x611F + [char]0x60F3 + [char]0x306F + "?")  # "thoughts?"

Start-Sleep -Seconds 20
Inject ([char]0x30D0 + [char]0x30A4 + [char]0x30D0 + [char]0x30A4)  # "bye bye"

Start-Sleep -Seconds 12

Write-Host "[demo] stopping daemon ..."
try {
    Stop-Process -Id $daemon.Id -Force -ErrorAction SilentlyContinue
} catch {}
Write-Host "[demo] done"
