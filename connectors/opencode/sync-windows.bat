@echo off
rem Append active OpenCode sessions to Memory v2 every 15 minutes.
rem Paths are derived from this file, so the folder can be moved freely.
setlocal
set "ROOT=%~dp0..\.."
set "WORKSPACE=%ROOT%\..\.."
set "MEMORY_API=http://127.0.0.1:8002"
set "MEMORY_PROJECT_ID=2"
set "OPENCODE_SYNC_DIRS=%WORKSPACE%"
set "PYTHONUTF8=1"
if not exist "%ROOT%\logs" mkdir "%ROOT%\logs"
"%ROOT%\.venv\Scripts\python.exe" "%ROOT%\connectors\opencode\windows-sync.py" >> "%ROOT%\logs\opencode-sync.out.log" 2>&1
exit /b %ERRORLEVEL%
