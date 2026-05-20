# Start Ollama with TurboQuant compressed KV cache (faster local inference).
# Requires a recent Ollama build with TurboQuant support (see ollama PR #15505).
#
# IMPORTANT: Quit the Ollama app from the system tray first, or this script will fail
# with "bind: Only one usage of each socket address" — that means Ollama is already running.

$env:OLLAMA_NEW_ENGINE = "1"
$env:OLLAMA_KV_CACHE_TYPE = if ($env:OLLAMA_KV_CACHE_TYPE) { $env:OLLAMA_KV_CACHE_TYPE } else { "tq3" }

# Check if port 11434 is already in use
$inUse = Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction SilentlyContinue
if ($inUse) {
    Write-Host ""
    Write-Host "Ollama is ALREADY running on port 11434." -ForegroundColor Yellow
    Write-Host ""
    Write-Host "To use TurboQuant you must RESTART Ollama with the new settings:" -ForegroundColor Cyan
    Write-Host "  1. Right-click the Ollama icon in the system tray -> Quit Ollama"
    Write-Host "  2. Run this script again: .\scripts\start_ollama_turboquant.ps1"
    Write-Host ""
    Write-Host "Or set TurboQuant for your user and restart Ollama once:" -ForegroundColor Cyan
    Write-Host '  [System.Environment]::SetEnvironmentVariable("OLLAMA_NEW_ENGINE","1","User")'
    Write-Host '  [System.Environment]::SetEnvironmentVariable("OLLAMA_KV_CACHE_TYPE","tq3","User")'
    Write-Host "  Then quit and reopen the Ollama app from the Start menu."
    Write-Host ""
    exit 1
}

Write-Host "OLLAMA_NEW_ENGINE=$env:OLLAMA_NEW_ENGINE"
Write-Host "OLLAMA_KV_CACHE_TYPE=$env:OLLAMA_KV_CACHE_TYPE"
Write-Host "Starting ollama serve..."
ollama serve
