#requires -Version 5.1
# Memory v2 - удаление установки Windows с опциональным экспортом проектов в .txt.

param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'MemoryV2'),
    [switch]$RemoveData,
    [switch]$NoExport,
    [switch]$ExportOnly,
    [string]$ExportDir = '',
    [string]$ProjectSelection = ''
)

$ErrorActionPreference = 'Stop'
try { [Console]::OutputEncoding = [Text.Encoding]::UTF8 } catch { }

$InstallDir = [IO.Path]::GetFullPath($InstallDir)
$EnvFile = Join-Path $InstallDir '.env'
$Port = 8002

if (Test-Path $EnvFile) {
    $line = Get-Content $EnvFile -Encoding UTF8 | Where-Object { $_ -match '^MEMORY_PORT=' } | Select-Object -First 1
    if ($line) { $Port = [int]($line -split '=', 2)[1].Trim() }
}

Write-Host "Memory v2 — удаление из $InstallDir (порт $Port)"

function Test-Api {
    try {
        $r = Invoke-WebRequest "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 2
        return $r.StatusCode -eq 200
    } catch { return $false }
}

function Read-ProjectIds($projectList) {
    if ($ProjectSelection) {
        $raw = $ProjectSelection.Trim().ToLower()
        if ($raw -eq 'none') { return @() }
        if ($raw -eq 'all') { return @($projectList.id) }
        return @($raw -split '[, ]+' | Where-Object { $_ -match '^\d+$' } | ForEach-Object { [int]$_ })
    }
    $raw = Read-Host 'Номера проектов через запятую (all — все, none — пропустить) [all]'
    if (-not $raw) { $raw = 'all' }
    $raw = $raw.Trim().ToLower()
    if ($raw -eq 'none') { return @() }
    if ($raw -eq 'all') { return @($projectList.id) }
    return @($raw -split '[, ]+' | Where-Object { $_ -match '^\d+$' } | ForEach-Object { [int]$_ })
}

function Export-Projects {
    if (-not (Test-Api)) {
        Write-Host 'API не отвечает — пробую запустить задачу MemoryV2 API…'
        $task = Get-ScheduledTask -TaskName 'MemoryV2 API' -ErrorAction SilentlyContinue
        if ($task) { Start-ScheduledTask -TaskName 'MemoryV2 API' }
        for ($i = 0; $i -lt 20; $i++) {
            Start-Sleep -Milliseconds 700
            if (Test-Api) { break }
        }
    }

    if (-not (Test-Api)) {
        Write-Host 'Не удалось подключиться к API — экспорт невозможен.' -ForegroundColor Red
        if (-not $NoExport) {
            throw 'Экспорт не выполнен. Используйте -NoExport, чтобы удалить без сохранения проектов.'
        }
        return
    }

    $projectListData = @((Invoke-RestMethod "http://127.0.0.1:$Port/projects" -TimeoutSec 10).projects)
    if (-not $projectListData.Count) {
        Write-Host 'Проектов нет — экспорт пропущен.'
        return
    }

    Write-Host ''
    Write-Host 'Доступные проекты:'
    foreach ($project in $projectListData) {
        Write-Host ("  [{0}] {1}" -f $project.id, $project.name)
    }

    $ids = @(Read-ProjectIds $projectListData)
    if (-not $ids.Count) {
        Write-Host 'Экспорт пропущен.'
        return
    }

    $target = $ExportDir
    if (-not $target) {
        $target = Join-Path ([Environment]::GetFolderPath('MyDocuments')) ("MemoryV2-Export-" + (Get-Date -Format 'yyyyMMdd-HHmm'))
    }
    New-Item -ItemType Directory -Force -Path $target | Out-Null

    $saved = 0
    foreach ($project in ($projectListData | Where-Object { $ids -contains $_.id })) {
        $safe = ($project.name -replace '[\\/:*?"<>|]+', '_').Trim()
        if (-not $safe) { $safe = "project-$($project.id)" }
        $file = Join-Path $target ($safe + '.txt')
        Invoke-WebRequest "http://127.0.0.1:$Port/projects/$($project.id)/export.txt" -UseBasicParsing -TimeoutSec 60 -OutFile $file
        Write-Host "  сохранён: $file"
        $saved++
    }
    Write-Host ''
    Write-Host "Экспортировано проектов: $saved" -ForegroundColor Green
    Write-Host "Папка: $target" -ForegroundColor Green
}

if (-not $NoExport) {
    Export-Projects
}

if ($ExportOnly) {
    Write-Host 'Режим ExportOnly: удаление не выполняется.'
    exit 0
}

$task = Get-ScheduledTask -TaskName 'MemoryV2 API' -ErrorAction SilentlyContinue
if ($task) {
    Stop-ScheduledTask -TaskName 'MemoryV2 API' -ErrorAction SilentlyContinue
    Unregister-ScheduledTask -TaskName 'MemoryV2 API' -Confirm:$false
    Write-Host 'Задача автозапуска удалена'
}

try {
    Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction Stop |
        ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
} catch { }

$lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Memory v2.lnk'
if (Test-Path $lnk) {
    Remove-Item $lnk -Force
    Write-Host 'Ярлык удалён'
}
$extLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Memory v2 - расширение Chrome.lnk'
if (Test-Path $extLnk) {
    Remove-Item $extLnk -Force
    Write-Host 'Ярлык расширения удалён'
}

if ($RemoveData) {
    if (Test-Path $InstallDir) {
        Remove-Item $InstallDir -Recurse -Force
        Write-Host "Каталог удалён: $InstallDir"
    }
} else {
    Write-Host "Файлы оставлены: $InstallDir"
    Write-Host 'Чтобы удалить и данные: -RemoveData'
}

# Удалить ярлык расширения со старым именем, если остался
$legacyExtLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Memory v2 - расширение.lnk'
if (Test-Path $legacyExtLnk) { Remove-Item $legacyExtLnk -Force }