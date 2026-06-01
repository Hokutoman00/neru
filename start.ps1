# ネル daemon 起動 (v0)
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $here

# venv (voice loop と共有しても良いが独立させる)
$venv = Join-Path $here ".venv"
if (-not (Test-Path $venv)) {
    Write-Host "[neuro] creating venv ..."
    python -m venv $venv
}
$py = Join-Path $venv "Scripts\python.exe"

# deps
& $py -m pip install --quiet --upgrade pip
& $py -m pip install --quiet mss pillow requests

# ollama 確認
$ollama = (Invoke-WebRequest -Uri "http://localhost:11434/api/tags" -UseBasicParsing -ErrorAction SilentlyContinue)
if (-not $ollama) {
    Write-Warning "[neuro] ollama (port 11434) が見つからない。Ollama Desktop を起動してから再実行"
    exit 1
}

Write-Host "[neuro] starting loop. Ctrl+C で停止"
& $py neuro_loop.py
