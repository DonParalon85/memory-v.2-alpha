Memory v2.1.0-alpha.2 — установка для Windows
====================================

Что внутри
----------
  install-memory.bat       — запуск установки с окном статуса
  install-memory-gui.ps1   — окно статуса
  install-memory.ps1       — консольный установщик
  install-memory.ps1       — сам установщик
  uninstall-memory.ps1     — удаление
  payload\app\             — файлы приложения (API, MCP, веб-интерфейс)
  payload\wheels\          — все Python-зависимости (офлайн)
  payload\python-3.12.10-amd64.exe — Python, если его нет в системе

Интернет при установке не нужен: Python и все пакеты лежат рядом.

Требования
----------
  Windows 10/11 x64. Права администратора не нужны — установка в профиль
  пользователя: %LOCALAPPDATA%\MemoryV2.

Установка
---------
  1. Двойной клик по install-memory.bat
     Откроется окно статуса: стадия, процент, кнопки «Открыть лог» и
     «Открыть Memory». Обычно установка занимает 2–5 минут.
  2. Дождитесь сообщения "Установка завершена" и откроется браузер
     с адресом http://127.0.0.1:8002/ui/

Параметры (запуск из PowerShell):
  powershell -ExecutionPolicy Bypass -File install-memory.ps1 `
      -InstallDir D:\MemoryV2 -Port 8002

  -InstallDir <путь>   куда ставить (по умолчанию %LOCALAPPDATA%\MemoryV2)
  -Port <номер>        порт API (по умолчанию 8002)
  -ListenHost <адрес>  адрес прослушивания (127.0.0.1 по умолчанию)
  -Language ru|en      язык интерфейса; без флага определяется по системе
                       и запрашивается подтверждение
  -NoAutostart         не создавать задачу автозапуска
  -NoShortcut          не создавать ярлык на рабочем столе
  -NoOpen              не открывать браузер

Что создаётся
-------------
  - виртуальное окружение .venv с Python 3.12;
  - база SQLite data\memory_v2.db;
  - задача Планировщика "MemoryV2 API" — запуск после входа пользователя
    (без PowerShell, без консольного окна);
  - ярлык "Memory v2" на рабочем столе (запускает API при необходимости
    и открывает интерфейс в браузере);
  - папка `extension` с расширением браузера и ярлык "Memory v2 - расширение Chrome"
    (открывает chrome://extensions). Установка расширения также встроена в мастер
    первого запуска: галочка, схемы, скачивание ZIP и подтверждение.

После установки
---------------
  Интерфейс:    http://127.0.0.1:8002/ui/
  Документация: http://127.0.0.1:8002/docs
  Логи:         %LOCALAPPDATA%\MemoryV2\logs\
                install.log, startup.log, api.log, error.log

Обновление
----------
  Запустите новый install-memory.bat поверх. Код обновится, база и .env
  сохранятся.

Удаление
--------
  powershell -ExecutionPolicy Bypass -File uninstall-memory.ps1
  powershell -ExecutionPolicy Bypass -File uninstall-memory.ps1 -RemoveData

  Перед удалением предлагается сохранить проекты в .txt (каждый проект —
  отдельный файл) с выбором проектов:
    -ExportDir <папка>        куда сохранить (по умолчанию Документы\MemoryV2-Export-…)
    -ProjectSelection "1,2"   номера проектов; all / none
    -NoExport                 удалить без сохранения
    -ExportOnly               только экспорт, без удаления

Антивирус
---------
  Автозапуск использует подписанный pythonw.exe, без PowerShell/cmd,
  скрытых окон и ExecutionPolicy Bypass. Если сторонний антивирус всё же
  предупреждает, добавьте папку установки в исключения.
