<#
  LUMEN Edge — One-Click Startup
  ==============================
  Launches the edge stack:
    1. FastAPI backend  (orchestrator + FailoverRouter)            :8000
    2. Vite frontend    (camera / cry / triage UI)                 :3000
    3. (optional) local llama-server: Qwen3-VL-4B + LUMEN-Q LoRA   :8080
    4. (optional) Whisper.cpp STT                                  :8178
    5. (optional) Piper TTS                                        :5000

  By default the backend reasons via Qwen Cloud (DashScope) and falls back to
  the LOCAL model only if it is running. Start the local model too so you can
  demo offline failover.

  Usage:
    .\start_edge.ps1                 # cloud-first; start local fallback if GGUF present
    .\start_edge.ps1 -NoLocal        # cloud only (don't launch llama-server)
    .\start_edge.ps1 -LocalOnly      # force on-device (sets FORCE_LOCAL=1)
    .\start_edge.ps1 -CPU            # local model on CPU (no GPU)

  Requirements:
    - .env at repo root with DASHSCOPE_API_KEY (for the cloud path)
    - Python deps:  pip install -r backend/requirements.txt
    - Node 18+ for the frontend
    - For local fallback: a llama.cpp build with Qwen3-VL support
      (runtime/bin/llama-server.exe) + models/qwen3-vl-4b-lumen-q-Q4_K_M.gguf
      and models/qwen3-vl-4b-mmproj.gguf
  Stop: Ctrl+C
#>

param(
    [switch]$NoLocal,    # do not start the local llama-server
    [switch]$LocalOnly,  # force on-device reasoning (privacy / offline demo)
    [switch]$CPU         # run the local model on CPU
)

$ErrorActionPreference = "Stop"
$RepoRoot   = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $RepoRoot "backend"
$FrontendDir= Join-Path $RepoRoot "frontend"

Write-Host ""
Write-Host "  ====================================================" -ForegroundColor Cyan
Write-Host "    LUMEN Edge - Neonatal AI (Qwen Cloud + Edge)" -ForegroundColor Cyan
Write-Host "  ====================================================" -ForegroundColor Cyan

# ── .env / cloud key check ──
$envFile = Join-Path $RepoRoot ".env"
if (-not (Test-Path $envFile)) {
    Write-Host "  ! No .env found. Copy .env.example to .env and set DASHSCOPE_API_KEY." -ForegroundColor Yellow
} else {
    $hasKey = (Get-Content $envFile | Where-Object { $_ -match "^\s*DASHSCOPE_API_KEY\s*=\s*sk-" })
    if (-not $hasKey) {
        Write-Host "  ! DASHSCOPE_API_KEY not set in .env - cloud path will be unavailable." -ForegroundColor Yellow
    }
}

if ($LocalOnly) { $env:FORCE_LOCAL = "1"; Write-Host "  Mode: FORCE_LOCAL (on-device only)" -ForegroundColor Magenta }

# ── Ensure data dirs ──
foreach ($d in @("data\encounters","data\offline_queue","data\triage_queue","data\training_progress")) {
    $p = Join-Path $RepoRoot $d
    if (-not (Test-Path $p)) { New-Item -ItemType Directory -Path $p -Force | Out-Null }
}

# ── Frontend deps ──
if (-not (Test-Path (Join-Path $FrontendDir "node_modules"))) {
    Write-Host "  Installing frontend dependencies (first run)..." -ForegroundColor Yellow
    Push-Location $FrontendDir; npm install --silent 2>&1 | Out-Null; Pop-Location
}

$procs = @()

# ═══ 1. Local llama-server (optional fallback) ═══
$llamaProcess = $null
$LlamaServer = Join-Path $RepoRoot "runtime\bin\llama-server.exe"
$LumenQModel = Join-Path $RepoRoot "models\qwen3-vl-4b-lumen-q-IQ4_XS.gguf"
$BaseModel   = Join-Path $RepoRoot "models\qwen3-vl-4b-base-IQ4_XS.gguf"
# Prefer the fine-tuned LUMEN-Q model; fall back to the stock base GGUF.
if (Test-Path $LumenQModel) { $LocalModel = $LumenQModel; $LocalTag = "LUMEN-Q (fine-tuned)" }
else { $LocalModel = $BaseModel; $LocalTag = "stock base (train the LoRA for clinical accuracy)" }
$LocalMMProj = Join-Path $RepoRoot "models\qwen3-vl-4b-mmproj.gguf"
if (-not $NoLocal) {
    if ((Test-Path $LlamaServer) -and (Test-Path $LocalModel) -and (Test-Path $LocalMMProj)) {
        Write-Host "  [local] Starting Qwen3-VL-4B [$LocalTag] on :8080..." -ForegroundColor Yellow
        $gpuLayers = if ($CPU) { "0" } else { "99" }
        $llamaArgs = @(
            "-m", $LocalModel, "--mmproj", $LocalMMProj,
            "--host", "127.0.0.1", "--port", "8080",
            "--n-gpu-layers", $gpuLayers, "--ctx-size", "8192", "--jinja"
        )
        if (-not $CPU) { $llamaArgs += @("--flash-attn", "on") }
        $llamaProcess = Start-Process -FilePath $LlamaServer -ArgumentList $llamaArgs -PassThru -WindowStyle Normal
        $procs += $llamaProcess
    } else {
        Write-Host "  [local] Qwen3-VL-4B GGUF not found - cloud-only until you build it." -ForegroundColor DarkGray
        Write-Host "          (train via training/train_qwen_vl.py, export via training/convert_to_gguf.ps1)" -ForegroundColor DarkGray
    }
}

# ═══ 2. Backend ═══
Write-Host "  [backend] Starting FastAPI orchestrator on :8000..." -ForegroundColor Yellow
$backendProcess = Start-Process -FilePath "python" `
    -ArgumentList "-m", "uvicorn", "main:app", "--host", "127.0.0.1", "--port", "8000" `
    -WorkingDirectory $BackendDir -PassThru -WindowStyle Normal
$procs += $backendProcess

# ═══ 3. Frontend ═══
Write-Host "  [frontend] Starting Vite on :3000..." -ForegroundColor Yellow
$frontendProcess = Start-Process -FilePath "npx" `
    -ArgumentList "vite", "--port", "3000" `
    -WorkingDirectory $FrontendDir -PassThru -WindowStyle Normal
$procs += $frontendProcess

# ═══ 4/5. Offline speech (optional) ═══
$WhisperServer = Join-Path $RepoRoot "runtime\bin\whisper-server.exe"
$WhisperModel  = Join-Path $RepoRoot "runtime\models\ggml-base.bin"
if ((Test-Path $WhisperServer) -and (Test-Path $WhisperModel)) {
    $procs += Start-Process -FilePath $WhisperServer -ArgumentList "-m", $WhisperModel, "--host", "127.0.0.1", "--port", "8178" -PassThru -WindowStyle Normal
    Write-Host "  [stt] Whisper.cpp on :8178" -ForegroundColor DarkGray
}
$PiperExe = Join-Path $RepoRoot "runtime\bin\piper-http-server.exe"
if (Test-Path $PiperExe) {
    $procs += Start-Process -FilePath $PiperExe -ArgumentList "--host", "127.0.0.1", "--port", "5000" -PassThru -WindowStyle Normal
    Write-Host "  [tts] Piper on :5000" -ForegroundColor DarkGray
}

Start-Sleep -Seconds 3
Write-Host ""
Write-Host "  LUMEN Edge running:  http://localhost:3000" -ForegroundColor Green
Write-Host "  Backend / edge status:  http://127.0.0.1:8000/api/edge/status" -ForegroundColor DarkGray
Write-Host "  Press Ctrl+C to stop." -ForegroundColor DarkGray
Start-Process "http://localhost:3000"

try {
    while ($true) { Start-Sleep -Seconds 60 }
} finally {
    Write-Host "`n  Stopping services..." -ForegroundColor Yellow
    foreach ($p in $procs) { if ($p) { Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue } }
    Write-Host "  All servers stopped." -ForegroundColor Green
}
