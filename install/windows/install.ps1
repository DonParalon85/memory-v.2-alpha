$ErrorActionPreference = "Stop"
$Root = Resolve-Path (Join-Path $PSScriptRoot "..\..")
Set-Location $Root

function Test-Docker {
    try {
        docker info 2>$null | Out-Null
        return $true
    } catch {
        return $false
    }
}

if (-not (Get-Command docker -ErrorAction SilentlyContinue)) {
    Write-Host "Docker Desktop is not installed."
    if (Get-Command winget -ErrorAction SilentlyContinue) {
        $answer = Read-Host "Install Docker Desktop with winget now? [y/N]"
        if ($answer -match "^[yY]") {
            winget install -e --id Docker.DockerDesktop --accept-package-agreements --accept-source-agreements
            Write-Host ""
            Write-Host "Docker Desktop installed. Start it, then run this installer again."
            Read-Host "Press Enter to close"
            exit 0
        }
    }
    Start-Process "https://www.docker.com/products/docker-desktop/"
    Write-Host "Install Docker Desktop, start it, then run this installer again."
    Read-Host "Press Enter to close"
    exit 1
}

if (-not (Test-Docker)) {
    $desktop = Join-Path $Env:ProgramFiles "Docker\Docker\Docker Desktop.exe"
    if (Test-Path $desktop) {
        Write-Host "Starting Docker Desktop..."
        Start-Process $desktop
        for ($i = 0; $i -lt 60; $i++) {
            Start-Sleep -Seconds 2
            if (Test-Docker) { break }
        }
    }
}

if (-not (Test-Docker)) {
    Write-Host "Docker Desktop is not running. Start it and run this installer again."
    Read-Host "Press Enter to close"
    exit 1
}

if (-not (Test-Path ".env")) {
    Copy-Item ".env.example" ".env"
    Write-Host "Created .env from .env.example (local-only access)."
}

New-Item -ItemType Directory -Force -Path "data" | Out-Null

Write-Host "Building and starting Memory v2..."
docker compose up -d --build

Write-Host "Waiting for Memory v2..."
$healthy = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        Invoke-WebRequest -UseBasicParsing "http://127.0.0.1:8002/health" -TimeoutSec 3 | Out-Null
        $healthy = $true
        break
    } catch {
        Start-Sleep -Seconds 2
    }
}

if ($healthy) {
    Write-Host ""
    Write-Host "Memory v2 is running: http://127.0.0.1:8002/docs"
    Start-Process "http://127.0.0.1:8002/docs"
} else {
    Write-Host ""
    Write-Host "Memory v2 did not become healthy."
    Write-Host "Check logs with: docker compose logs memory"
}

Read-Host "Press Enter to close"
