#requires -Version 5.1
# Memory v2 - Windows installer (offline: bundled Python 3.12 + wheels).
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File install-memory.ps1
#   ... -InstallDir D:\MemoryV2 -Port 8002 -NoAutostart -NoShortcut -NoOpen

param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'MemoryV2'),
    [int]$Port = 8002,
    [string]$ListenHost = '127.0.0.1',
    [string]$Language = '',
    [switch]$NoAutostart,
    [switch]$NoShortcut,
    [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
try {
    [Console]::OutputEncoding = [Text.Encoding]::UTF8
    $OutputEncoding = [Text.Encoding]::UTF8
} catch { }

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Payload = Join-Path $ScriptDir 'payload'
$AppSrc = Join-Path $Payload 'app'
$Wheels = Join-Path $Payload 'wheels'
$PyInstaller = Join-Path $Payload 'python-3.12.10-amd64.exe'

$InstallDir = [IO.Path]::GetFullPath($InstallDir)
$LogDir = Join-Path $InstallDir 'logs'
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null
$LogFile = Join-Path $LogDir 'install.log'
$StatusFile = Join-Path $LogDir 'install-status.json'

function Write-Status([string]$Stage, [int]$Percent, [string]$Message) {
    $payload = [ordered]@{
        stage = $Stage
        percent = $Percent
        message = $Message
        updated = (Get-Date).ToString('o')
    }
    try {
        $payload | ConvertTo-Json -Compress | Set-Content -Path $StatusFile -Encoding UTF8
    } catch { }
}

function Write-Log([string]$Message, [string]$Level = 'INFO') {
    $line = '{0} {1} {2}' -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $Level.PadRight(5), $Message
    try { Add-Content -Path $LogFile -Value $line -Encoding UTF8 } catch { }
    Write-Host $line
}

function Step([string]$Message, [int]$Percent = -1) {
    Write-Log "=== $Message ==="
    if ($Percent -ge 0) { Write-Status 'step' $Percent $Message }
}

function Find-Python312 {
    $local = Join-Path $env:LOCALAPPDATA 'Python\Python312\python.exe'
    $candidates = @()
    if (Test-Path $local) { $candidates += $local }
    foreach ($name in 'python3.12', 'python3', 'python') {
        $command = Get-Command $name -ErrorAction SilentlyContinue
        if ($command) { $candidates += $command.Source }
    }
    foreach ($candidate in $candidates) {
        try {
            $version = & $candidate -c "import sys;print('%d.%d' % sys.version_info[:2])" 2>$null
            if ($LASTEXITCODE -eq 0 -and $version.Trim() -eq '3.12') { return $candidate }
        } catch { }
    }
    $py = Get-Command py -ErrorAction SilentlyContinue
    if ($py) {
        try {
            $path = & $py.Source -3.12 -c "import sys;print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $path) { return $path.Trim() }
        } catch { }
    }
    return $null
}

function Install-BundledPython {
    if (-not (Test-Path $PyInstaller)) {
        throw "Не найден установщик Python: $PyInstaller"
    }
    $target = Join-Path $env:LOCALAPPDATA 'Python\Python312'
    Write-Log "Устанавливаю Python 3.12 в $target"
    $arguments = "/quiet InstallAllUsers=0 TargetDir=`"$target`" Include_launcher=0 PrependPath=0 Include_test=0 Include_doc=0 Include_tcltk=1 Include_pip=1 Shortcuts=0 AssociateFiles=0"
    Start-Process -FilePath $PyInstaller -ArgumentList $arguments -Wait
    $python = Join-Path $target 'python.exe'
    if (-not (Test-Path $python)) { throw 'Установка Python не удалась' }
    return $python
}

try {
    Step 'Подготовка каталога' 5
    Write-Log "Каталог установки: $InstallDir"
    Write-Log "Порт: $Port"

    $detected = [System.Globalization.CultureInfo]::CurrentUICulture.TwoLetterISOLanguageName
    $detectedLanguage = if ($detected -eq 'ru') { 'ru' } else { 'en' }
    if (-not $Language) {
        if ([Environment]::UserInteractive) {
            $answer = Read-Host "Язык интерфейса / Interface language [ru/en] (по умолчанию $detectedLanguage)"
            $Language = if ($answer) { $answer.Trim().ToLower() } else { $detectedLanguage }
        } else {
            $Language = $detectedLanguage
        }
    }
    if ($Language -notin @('ru', 'en')) { $Language = $detectedLanguage }
    Write-Log "Язык интерфейса: $Language (система: $detected)"

    Step 'Поиск Python 3.12' 15
    $Python = Find-Python312
    if (-not $Python) {
        Write-Log 'Python 3.12 не найден - использую встроенный установщик'
        $Python = Install-BundledPython
    }
    Write-Log "Python: $Python"
    $pythonVersion = & $Python -c "import sys;print(sys.version.split()[0])"
    Write-Log "Версия: $pythonVersion"

    Step 'Копирование файлов приложения' 30
    & robocopy $AppSrc $InstallDir /E /XD data logs .venv /XF .env *.db *.db-wal *.db-shm *.pyc /NFL /NDL /NJH /NJS /NP | Out-Null
    if ($LASTEXITCODE -ge 8) { throw "robocopy завершился с кодом $LASTEXITCODE" }

    $ExtensionDir = Join-Path $InstallDir 'extension'
    if (Test-Path (Join-Path $ExtensionDir 'manifest.json')) {
        Write-Log "Расширение браузера: $ExtensionDir"
    } else {
        Write-Log 'Расширение браузера не найдено в payload' 'WARN'
    }

    Step 'Создание виртуального окружения' 45
    $VenvDir = Join-Path $InstallDir '.venv'
    $VenvPython = Join-Path $VenvDir 'Scripts\python.exe'
    if (-not (Test-Path $VenvPython)) {
        & $Python -m venv $VenvDir 2>&1 | Tee-Object -FilePath $LogFile -Append
        if ($LASTEXITCODE -ne 0) { throw 'Не удалось создать venv' }
    } else {
        Write-Log 'venv уже существует - использую его'
    }

    Step 'Установка зависимостей (офлайн)' 60
    $requirements = @(
        (Join-Path $InstallDir 'api\requirements.txt'),
        (Join-Path $InstallDir 'mcp\requirements.txt')
    )
    $pipArgs = @('-m', 'pip', 'install', '--no-index', '--find-links', $Wheels, '--disable-pip-version-check')
    foreach ($req in $requirements) { $pipArgs += @('-r', $req) }
    $pipOutput = & $VenvPython @pipArgs 2>&1
    $pipCode = $LASTEXITCODE
    $pipOutput | Tee-Object -FilePath $LogFile -Append
    if ($pipCode -ne 0) { throw 'pip install завершился с ошибкой (см. install.log)' }

    Step 'Конфигурация' 72
    $EnvFile = Join-Path $InstallDir '.env'
    if (-not (Test-Path $EnvFile)) {
        @(
            '# Memory v2 - local install',
            'MEMORY_HOST=' + $ListenHost,
            "MEMORY_PORT=$Port",
            'MEMORY_DB=data/memory_v2.db',
            'MEMORY_SCHEMA=migrations/schema.sql',
            'MEMORY_API_TOKEN=',
            'MEMORY_BACKUP_KEEP=14',
            "MEMORY_LANGUAGE=$Language"
        ) | Set-Content -Path $EnvFile -Encoding UTF8
        Write-Log "Создан .env (порт $Port)"
    } else {
        Write-Log '.env уже существует - оставляю без изменений'
    }

    if ($ListenHost -ne '127.0.0.1' -and $ListenHost -ne 'localhost' -and $ListenHost -ne '::1') {
        Write-Log 'ВНИМАНИЕ: API будет доступен по сети. Задайте MEMORY_API_TOKEN в .env и откройте порт в файрволе.' 'WARN'
    }

    $env:MEMORY_HOST = $ListenHost
    $env:MEMORY_PORT = "$Port"
    $env:MEMORY_DB = Join-Path $InstallDir 'data\memory_v2.db'
    $env:MEMORY_SCHEMA = Join-Path $InstallDir 'migrations\schema.sql'
    $env:MEMORY_LOG_DIR = $LogDir

    Step 'Инициализация базы данных' 80
    $initOutput = & $VenvPython (Join-Path $InstallDir 'api\init_db.py') 2>&1
    $initCode = $LASTEXITCODE
    $initOutput | Tee-Object -FilePath $LogFile -Append
    if ($initCode -ne 0) { throw 'init_db завершился с ошибкой' }

    if (-not $NoAutostart) {
        Step 'Автозапуск после входа в систему' 86
        $pythonw = Join-Path $VenvDir 'Scripts\pythonw.exe'
        $action = New-ScheduledTaskAction -Execute $pythonw -Argument "`"$(Join-Path $InstallDir 'start_memory.py')`"" -WorkingDirectory $InstallDir
        $settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -AllowStartIfOnBatteries `
            -DontStopIfGoingOnBatteries -MultipleInstances IgnoreNew -RestartCount 3 `
            -RestartInterval (New-TimeSpan -Minutes 1) -ExecutionTimeLimit ([TimeSpan]::Zero)
        $trigger = New-ScheduledTaskTrigger -AtLogOn -User "$env:USERNAME"
        Register-ScheduledTask -TaskName 'MemoryV2 API' -Action $action -Trigger $trigger `
            -Settings $settings -Description 'Memory v2 API after user logon' -Force | Out-Null
        Write-Log 'Задача "MemoryV2 API" создана (вход пользователя)'
    }

    if (-not $NoShortcut) {
        Step 'Ярлык на рабочем столе' 90
        $lnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Memory v2.lnk'
        $shell = New-Object -ComObject WScript.Shell
        $shortcut = $shell.CreateShortcut($lnk)
        $shortcut.TargetPath = Join-Path $VenvDir 'Scripts\pythonw.exe'
        $shortcut.Arguments = '"' + (Join-Path $InstallDir 'open_memory.py') + '"'
        $shortcut.WorkingDirectory = $InstallDir
        $shortcut.IconLocation = (Join-Path $InstallDir 'web\icon.ico') + ',0'
        $shortcut.Description = 'Memory v2'
        $shortcut.Save()
        Write-Log "Ярлык: $lnk"

        $browser = @(
            (Join-Path $env:ProgramFiles 'Google\Chrome\Application\chrome.exe'),
            (Join-Path ${env:ProgramFiles(x86)} 'Google\Chrome\Application\chrome.exe'),
            (Join-Path $env:LOCALAPPDATA 'Google\Chrome\Application\chrome.exe'),
            (Join-Path $env:ProgramFiles 'Microsoft\Edge\Application\msedge.exe'),
            (Join-Path ${env:ProgramFiles(x86)} 'Microsoft\Edge\Application\msedge.exe')
        ) | Where-Object { Test-Path $_ } | Select-Object -First 1

        if ($browser) {
            $extLnk = Join-Path ([Environment]::GetFolderPath('Desktop')) 'Memory v2 - расширение Chrome.lnk'
            $extShortcut = $shell.CreateShortcut($extLnk)
            $extShortcut.TargetPath = $browser
            $extShortcut.Arguments = 'chrome://extensions'
            $extShortcut.IconLocation = (Join-Path $InstallDir 'web\icon.ico') + ',0'
            $extShortcut.Description = 'Загрузить расширение Memory v2.0 в браузер'
            $extShortcut.Save()
            Write-Log "Ярлык расширения: $extLnk"
        } else {
            Write-Log 'Chrome/Edge не найден — ярлык расширения не создан' 'WARN'
        }
    }

    Step 'Запуск' 95
    if (-not $NoAutostart) {
        Start-ScheduledTask -TaskName 'MemoryV2 API'
    } else {
        Start-Process -FilePath (Join-Path $VenvDir 'Scripts\pythonw.exe') `
            -ArgumentList "`"$(Join-Path $InstallDir 'start_memory.py')`"" `
            -WorkingDirectory $InstallDir -WindowStyle Hidden
    }

    $healthy = $false
    for ($attempt = 0; $attempt -lt 30; $attempt++) {
        Start-Sleep -Milliseconds 700
        try {
            $response = Invoke-WebRequest "http://127.0.0.1:$Port/health" -UseBasicParsing -TimeoutSec 2
            if ($response.StatusCode -eq 200) { $healthy = $true; break }
        } catch { }
    }

    if ($healthy) {
        Write-Log "API отвечает: http://127.0.0.1:$Port/health"
        try {
            $languagePayload = @{ language = $Language } | ConvertTo-Json -Compress
            Invoke-RestMethod "http://127.0.0.1:$Port/settings" -Method Put `
                -Body $languagePayload -ContentType 'application/json; charset=utf-8' | Out-Null
            Write-Log "Язык интерфейса сохранён: $Language"
        } catch {
            Write-Log "Не удалось сохранить язык: $($_.Exception.Message)" 'WARN'
        }
    } else {
        Write-Log 'API не ответил за 20 секунд - смотрите logs\startup.log и logs\error.log' 'ERROR'
    }

    if (-not $NoOpen -and $healthy) {
        Start-Process "http://127.0.0.1:$Port/ui/"
    }

    Write-Host ''
    Write-Host 'Установка завершена.' -ForegroundColor Green
    Write-Host "  Интерфейс:      http://127.0.0.1:$Port/ui/"
    Write-Host "  Документация:   http://127.0.0.1:$Port/docs"
    Write-Host "  Каталог:        $InstallDir"
    Write-Host "  Логи:           $LogDir"
    Write-Host "  Расширение:     $ExtensionDir"
    Write-Host "  Установка:      chrome://extensions -> Режим разработчика -> Загрузить распакованное"
    Write-Host ''
    Write-Status 'done' 100 'Установка завершена'
} catch {
    Write-Log ("ОШИБКА: " + $_.Exception.Message + [Environment]::NewLine + $_.ScriptStackTrace) 'ERROR'
    Write-Status 'error' 100 ("Ошибка: " + $_.Exception.Message)
    Write-Host ''
    Write-Host "Ошибка установки: $($_.Exception.Message)" -ForegroundColor Red
    Write-Host "Подробности: $LogFile" -ForegroundColor DarkGray
    exit 1
}
