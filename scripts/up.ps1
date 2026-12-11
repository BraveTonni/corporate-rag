#requires -Version 5.1
<#
.SYNOPSIS
    One-command start for the corporate RAG stack (Windows / PowerShell).

.DESCRIPTION
    Creates the missing per-module .env files from the committed .env.example
    templates (existing files are never overwritten), then runs
    `docker compose up --build` from the repository root.

.PARAMETER Mineru
    Also start the GPU-backed MinerU service (docker compose --profile mineru).

.PARAMETER NoBuild
    Run `docker compose up` without --build and reuse the existing images.

.EXAMPLE
    .\scripts\up.ps1

.EXAMPLE
    .\scripts\up.ps1 -Mineru
#>
[CmdletBinding()]
param(
    [switch]$Mineru,
    [switch]$NoBuild
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot

function Copy-EnvFileIfMissing {
    param([string]$RelativePath)

    $target = Join-Path $root $RelativePath
    if (Test-Path -LiteralPath $target) {
        Write-Host "[env] $RelativePath already exists (kept as is)"
        return
    }
    Copy-Item -LiteralPath "$target.example" -Destination $target
    Write-Host "[env] created $RelativePath from $RelativePath.example"
}

Write-Host "[1/3] Checking Docker..."
if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "ERROR: docker is not installed or not on PATH." -ForegroundColor Red
    Write-Host "Install Docker Desktop (Windows/macOS) or Docker Engine with Compose v2 (Linux)." -ForegroundColor Red
    exit 1
}
& docker compose version *> $null
if ($LASTEXITCODE -ne 0) {
    Write-Host "ERROR: 'docker compose' is unavailable." -ForegroundColor Red
    Write-Host "Docker Compose v2.20+ is required because the root compose.yaml uses include." -ForegroundColor Red
    exit 1
}

Write-Host "[2/3] Preparing env files..."
Copy-EnvFileIfMissing "infra/.env"
Copy-EnvFileIfMissing "backend/.env"
Copy-EnvFileIfMissing "frontend/.env"

$backendEnv = Join-Path $root "backend/.env"
$llmKey = Get-Content -LiteralPath $backendEnv |
    Where-Object { $_ -match '^\s*LLM_API_KEY\s*=' } |
    Select-Object -First 1
$llmKeyValue = if ($llmKey) { ($llmKey -replace '^\s*LLM_API_KEY\s*=', '').Trim() } else { "" }
if ($llmKeyValue -eq "") {
    Write-Host "[warn] LLM_API_KEY is empty in backend/.env." -ForegroundColor Yellow
    Write-Host "[warn] Upload and search work; POST /ask returns 502 until the key is set." -ForegroundColor Yellow
}

Write-Host "[3/3] Starting the stack..."
$composeArgs = @("compose", "-f", (Join-Path $root "compose.yaml"))
if ($Mineru) {
    $composeArgs += @("--profile", "mineru")
}
$composeArgs += "up"
if (-not $NoBuild) {
    $composeArgs += "--build"
}

Push-Location -LiteralPath $root
try {
    & docker @composeArgs
    $exitCode = $LASTEXITCODE
}
finally {
    Pop-Location
}
exit $exitCode
