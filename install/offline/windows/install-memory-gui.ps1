#requires -Version 5.1
# Memory v2.1 - Windows installer with a visible status window.
# The actual work is done by install-memory.ps1; this wrapper reads
# logs\install-status.json and shows the current stage and percentage.

param(
    [string]$InstallDir = (Join-Path $env:LOCALAPPDATA 'MemoryV2'),
    [int]$Port = 8002,
    [string]$Language = "",
    [switch]$NoOpen
)

$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$Installer = Join-Path $ScriptDir 'install-memory.ps1'
$LogDir = Join-Path $InstallDir 'logs'
$StatusFile = Join-Path $LogDir 'install-status.json'
$LogFile = Join-Path $LogDir 'install.log'

if (-not $Language) {
    $Language = if ((Get-Culture).TwoLetterISOLanguageName -eq "ru") { "ru" } else { "en" }
}

if (-not (Test-Path $Installer)) {
    [System.Windows.Forms.MessageBox]::Show("Не найден install-memory.ps1 рядом с этим файлом.", "Memory v2.1") | Out-Null
    exit 1
}

$form = New-Object System.Windows.Forms.Form
$form.Text = 'Memory v2.1 — установка'
$form.Size = New-Object System.Drawing.Size(580, 270)
$form.StartPosition = 'CenterScreen'
$form.FormBorderStyle = 'FixedDialog'
$form.MaximizeBox = $false
$form.MinimizeBox = $false

$title = New-Object System.Windows.Forms.Label
$title.Text = 'Установка Memory v2.1'
$title.Font = New-Object System.Drawing.Font('Segoe UI', 15, [System.Drawing.FontStyle]::Bold)
$title.AutoSize = $true
$title.Location = New-Object System.Drawing.Point(20, 16)
$form.Controls.Add($title)

$stage = New-Object System.Windows.Forms.Label
$stage.Text = 'Подготовка...'
$stage.AutoSize = $false
$stage.Size = New-Object System.Drawing.Size(520, 46)
$stage.Location = New-Object System.Drawing.Point(20, 54)
$form.Controls.Add($stage)

$bar = New-Object System.Windows.Forms.ProgressBar
$bar.Minimum = 0
$bar.Maximum = 100
$bar.Value = 0
$bar.Size = New-Object System.Drawing.Size(520, 22)
$bar.Location = New-Object System.Drawing.Point(20, 106)
$form.Controls.Add($bar)

$hint = New-Object System.Windows.Forms.Label
$hint.Text = 'Обычно установка занимает 2–5 минут. Не закрывайте окно.'
$hint.AutoSize = $true
$hint.Location = New-Object System.Drawing.Point(20, 136)
$form.Controls.Add($hint)

$logButton = New-Object System.Windows.Forms.Button
$logButton.Text = 'Открыть лог'
$logButton.Size = New-Object System.Drawing.Size(120, 30)
$logButton.Location = New-Object System.Drawing.Point(20, 180)
$logButton.Enabled = $false
$logButton.Add_Click({
    if (Test-Path $LogFile) { Start-Process notepad.exe $LogFile }
})
$form.Controls.Add($logButton)

$openButton = New-Object System.Windows.Forms.Button
$openButton.Text = 'Открыть Memory'
$openButton.Size = New-Object System.Drawing.Size(150, 30)
$openButton.Location = New-Object System.Drawing.Point(245, 180)
$openButton.Enabled = $false
$openButton.Add_Click({
    Start-Process "http://127.0.0.1:$Port/ui/"
})
$form.Controls.Add($openButton)

$closeButton = New-Object System.Windows.Forms.Button
$closeButton.Text = 'Закрыть'
$closeButton.Size = New-Object System.Drawing.Size(120, 30)
$closeButton.Location = New-Object System.Drawing.Point(420, 180)
$closeButton.Enabled = $false
$closeButton.Add_Click({ $form.Close() })
$form.Controls.Add($closeButton)

$script:finished = $false
$script:failed = $false

$arguments = @(
    '-NoProfile',
    '-ExecutionPolicy', 'Bypass',
    '-File', ('"' + $Installer + '"'),
    '-InstallDir', ('"' + $InstallDir + '"'),
    '-Port', "$Port",
    '-Language', $Language,
    '-NoOpen'
)
try {
    $process = Start-Process -FilePath 'powershell.exe' -ArgumentList $arguments -PassThru -WindowStyle Hidden
} catch {
    [System.Windows.Forms.MessageBox]::Show("Не удалось запустить установщик: $($_.Exception.Message)", "Memory v2.1") | Out-Null
    exit 1
}

$timer = New-Object System.Windows.Forms.Timer
$timer.Interval = 300
$timer.Add_Tick({
    if (Test-Path $StatusFile) {
        try {
            $status = Get-Content $StatusFile -Raw -Encoding UTF8 | ConvertFrom-Json
        } catch {
            $status = $null
        }
        if ($status) {
            $bar.Value = [Math]::Max(0, [Math]::Min(100, [int]$status.percent))
            $stage.Text = [string]$status.message
            if ($status.stage -eq 'done') {
                $script:finished = $true
                $bar.Value = 100
                $stage.Text = 'Готово. Memory v2.1 установлена.'
                $openButton.Enabled = $true
                $closeButton.Enabled = $true
                $logButton.Enabled = $true
                $timer.Stop()
                if (-not $NoOpen) { Start-Process "http://127.0.0.1:$Port/ui/" }
            } elseif ($status.stage -eq 'error') {
                $script:failed = $true
                $stage.Text = 'Ошибка: ' + [string]$status.message
                $logButton.Enabled = $true
                $closeButton.Enabled = $true
                $timer.Stop()
            }
        }
    }

    if ($process.HasExited -and -not $script:finished -and -not $script:failed) {
        if (Test-Path $StatusFile) {
            try {
                $status = Get-Content $StatusFile -Raw -Encoding UTF8 | ConvertFrom-Json
            } catch {
                $status = $null
            }
            if ($status -and $status.stage -eq 'done') { return }
        }
        $script:failed = $true
        $stage.Text = 'Установка завершилась с ошибкой. Откройте лог.'
        $logButton.Enabled = $true
        $closeButton.Enabled = $true
        $timer.Stop()
    }
})
$timer.Start()

[void]$form.ShowDialog()
$timer.Stop()
