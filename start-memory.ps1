#requires -Version 5.1
# Запуск Memory API v2 в нативном режиме Windows (без Docker).
# Читает .env из корня проекта, создаёт БД при первом запуске и стартует uvicorn.
# Все шаги пишутся в logs\startup.log; ошибки API — в logs\error.log.

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8; $OutputEncoding = [Text.Encoding]::UTF8 } catch { }
$env:PYTHONUTF8 = '1'
$env:PYTHONIOENCODING = 'utf-8'
$env:PYTHONDONTWRITEBYTECODE = '1'

$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$LogDir = Join-Path $Root 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir 'startup.log'
$env:MEMORY_LOG_DIR = $LogDir

function Write-Log([string]$Message, [string]$Level = 'INFO') {
    $line = '{0} {1} {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level.PadRight(5), $Message
    try { Add-Content -Path $LogFile -Value $line -Encoding UTF8 -ErrorAction SilentlyContinue } catch { }
    if ($Level -eq 'ERROR') { Write-Host $line -ForegroundColor Red } else { Write-Host $line }
}

function Test-Listening([int]$Port) {
    try {
        return [bool](Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction Stop)
    } catch {
        return $false
    }
}

try {
    $Python = Join-Path $Root '.venv\Scripts\python.exe'
    if (-not (Test-Path $Python)) {
        throw "Не найден venv: $Python. Пересоздайте: py -3.12 -m venv .venv"
    }

    # --- .env -> переменные процесса ---
    $envFile = Join-Path $Root '.env'
    if (Test-Path $envFile) {
        Get-Content $envFile -Encoding UTF8 | ForEach-Object {
            $line = $_.Trim()
            if ($line -and -not $line.StartsWith('#') -and $line -match '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
                $name = $matches[1]
                $value = $matches[2].Trim()
                if ($value -match '^"(.*)"$' -or $value -match "^'(.*)'$") { $value = $matches[1] }
                if ($value -ne '') { Set-Item -Path "Env:$name" -Value $value }
            }
        }
    }

    # --- значения по умолчанию ---
    if (-not $env:MEMORY_DB) { $env:MEMORY_DB = Join-Path $Root 'data\memory_v2.db' }
    if (-not $env:MEMORY_SCHEMA) { $env:MEMORY_SCHEMA = Join-Path $Root 'migrations\schema.sql' }
    if (-not $env:MEMORY_HOST) { $env:MEMORY_HOST = '127.0.0.1' }
    if (-not $env:MEMORY_PORT) { $env:MEMORY_PORT = '8002' }

    # Относительные пути в .env считаем от корня проекта
    if (-not [IO.Path]::IsPathRooted($env:MEMORY_DB)) { $env:MEMORY_DB = Join-Path $Root $env:MEMORY_DB }
    if (-not [IO.Path]::IsPathRooted($env:MEMORY_SCHEMA)) { $env:MEMORY_SCHEMA = Join-Path $Root $env:MEMORY_SCHEMA }

    if (Test-Listening ([int]$env:MEMORY_PORT)) {
        Write-Log "API уже слушает $($env:MEMORY_HOST):$($env:MEMORY_PORT) — второй экземпляр не запускаю"
        exit 0
    }

    Write-Log "Запуск Memory API v2 на $($env:MEMORY_HOST):$($env:MEMORY_PORT), БД: $($env:MEMORY_DB)"

    # --- БД ---
    & $Python (Join-Path $Root 'api\init_db.py') 2>&1 | ForEach-Object { Write-Log "init_db: $_" }
    if ($LASTEXITCODE -ne 0) { throw 'Не удалось инициализировать БД (api\init_db.py)' }

    Write-Log "Документация: http://$($env:MEMORY_HOST):$($env:MEMORY_PORT)/docs, интерфейс: http://$($env:MEMORY_HOST):$($env:MEMORY_PORT)/ui/"

    & $Python (Join-Path $Root 'api\server.py')
    $code = $LASTEXITCODE
    Write-Log "API остановлен, код выхода: $code"
    exit $code
} catch {
    Write-Log ("ОШИБКА: " + $_.Exception.Message + [Environment]::NewLine + $_.ScriptStackTrace) 'ERROR'
    throw
}
