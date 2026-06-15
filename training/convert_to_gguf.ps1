<#
  LUMEN-Q — Merge -> GGUF export for the llama.cpp edge runtime
  ============================================================
  Turns the merged 16-bit Qwen3-VL-4B + LUMEN-Q model (produced by
  train_qwen_vl.py) into the quantized GGUF + mmproj the local provider loads.

  We export from the MERGED model (not a vision LoRA) on purpose: llama.cpp's
  GGUF LoRA path does not cover vision-tower adapters, so merging first is the
  reliable way to ship the fine-tuned vision weights on-device.

  Prereqs:
    - A llama.cpp checkout with Qwen3-VL support (Oct 2025+). Point LLAMACPP_DIR
      at it (must contain convert_hf_to_gguf.py and a built llama-quantize).
    - The merged model dir from training (default: qwen-vl-4b-lumen-q-merged).

  Usage:
    $env:LLAMACPP_DIR="D:\tools\llama.cpp"; .\convert_to_gguf.ps1
    .\convert_to_gguf.ps1 -Quant Q4_K_M
#>

param(
    [string]$MergedDir = "qwen-vl-4b-lumen-q-merged",
    [string]$Quant = "IQ4_XS",          # deployed edge quant (matches the Unsloth base)
    [string]$Imatrix = ""               # optional importance matrix for best IQ4_XS quality
)

$ErrorActionPreference = "Stop"
$Here = Split-Path -Parent $MyInvocation.MyCommand.Path
$RepoRoot = Split-Path -Parent $Here
$OutDir = Join-Path $RepoRoot "models"
New-Item -ItemType Directory -Force -Path $OutDir | Out-Null

$LlamaDir = $env:LLAMACPP_DIR
if (-not $LlamaDir -or -not (Test-Path $LlamaDir)) {
    Write-Host "Set LLAMACPP_DIR to your llama.cpp checkout (Qwen3-VL capable)." -ForegroundColor Red
    exit 1
}

$MergedPath = Join-Path $Here $MergedDir
if (-not (Test-Path $MergedPath)) {
    Write-Host "Merged model not found: $MergedPath  (run train_qwen_vl.py --stage all first)" -ForegroundColor Red
    exit 1
}

$Convert = Join-Path $LlamaDir "convert_hf_to_gguf.py"
$F16 = Join-Path $OutDir "qwen3-vl-4b-lumen-q-f16.gguf"
$MMProj = Join-Path $OutDir "qwen3-vl-4b-mmproj.gguf"
$QuantOut = Join-Path $OutDir ("qwen3-vl-4b-lumen-q-" + $Quant + ".gguf")

# 1) Language model -> F16 GGUF
Write-Host "[1/3] Converting language model to F16 GGUF..." -ForegroundColor Yellow
python $Convert $MergedPath --outfile $F16 --outtype f16

# 2) Vision projector (mmproj). Recent llama.cpp emits it via --mmproj.
Write-Host "[2/3] Exporting vision projector (mmproj)..." -ForegroundColor Yellow
python $Convert $MergedPath --mmproj --outfile $MMProj
if (-not (Test-Path $MMProj)) {
    Write-Host "  NOTE: if --mmproj is unsupported in your build, use llama.cpp's" -ForegroundColor DarkYellow
    Write-Host "        tools/mtmd conversion for Qwen3-VL to produce the mmproj." -ForegroundColor DarkYellow
}

# 3) Quantize the language model (IQ4_XS quality improves with an imatrix)
Write-Host "[3/3] Quantizing to $Quant..." -ForegroundColor Yellow
$Quantize = Join-Path $LlamaDir "build\bin\llama-quantize.exe"
if (-not (Test-Path $Quantize)) { $Quantize = Join-Path $LlamaDir "llama-quantize.exe" }
if ($Imatrix -and (Test-Path $Imatrix)) {
    Write-Host "      using imatrix: $Imatrix" -ForegroundColor DarkGray
    & $Quantize --imatrix $Imatrix $F16 $QuantOut $Quant
} else {
    & $Quantize $F16 $QuantOut $Quant
}

Write-Host ""
Write-Host "Done:" -ForegroundColor Green
Write-Host "  model : $QuantOut" -ForegroundColor Green
Write-Host "  mmproj: $MMProj" -ForegroundColor Green
Write-Host "Copy/rename to match config.LOCAL_MODEL_PATH if needed, then start_edge.ps1 will pick it up." -ForegroundColor DarkGray
