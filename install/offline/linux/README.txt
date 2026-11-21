Memory v2.1.0-alpha.2 — установка для Linux
==================================

Что внутри
----------
  install.sh           — установщик
  uninstall.sh         — удаление
  payload\app\         — файлы приложения (API, MCP, веб-интерфейс)
  payload\wheels\      — все Python-зависимости (офлайн, manylinux x86_64, cp312)

Требования
----------
  Linux x86_64, glibc 2.17+, Python 3.12 (python3.12 + venv).
  Если Python 3.12 нет, установщик попробует поставить его через apt/dnf/yum/
  pacman/zypper (может потребоваться sudo и интернет для пакетов ОС).

Установка
---------
  Установщик показывает [стадия/9] и процент, а также пишет
  logs/install-status.json. Для машины без сети:

      MEMORY_OFFLINE=1 bash install.sh

  Если Python 3.12 уже есть, установка полностью офлайн. Если его нет,
  офлайн-режим остановится с понятной ошибкой (без попытки apt).

  На флешке (FAT32) права на выполнение не сохраняются, поэтому запускайте
  через bash:

      bash install.sh

  По умолчанию ставится в ~/.local/share/memoryv2 (без root).
  Другой каталог/порт:

      MEMORY_INSTALL_DIR=/opt/memoryv2 MEMORY_PORT=8002 bash install.sh

  Язык интерфейса определяется по системному LANG (ru/en) и запрашивается
  подтверждение. Без вопроса:

      MEMORY_LANGUAGE=en bash install.sh

  Скрипт: копирует файлы, создаёт venv, ставит зависимости из payload/wheels
  (без интернета), инициализирует БД, поднимает systemd-службу memory-v2.

Headless-сервер (без монитора):
  MEMORY_HOST=0.0.0.0 MEMORY_API_TOKEN='секрет' bash install.sh
  Интерфейс открывается с другого устройства: http://<ip>:8002/ui/
  Без токена при 0.0.0.0 удалённые клиенты получат 401; для внешней сети
  используйте reverse proxy с HTTPS.

Служба
------
  systemctl --user status memory-v2
  systemctl --user restart memory-v2
  systemctl --user disable --now memory-v2

  Если systemd user-сессия недоступна, запуск идёт через nohup,
  PID в <каталог>/memory-v2.pid.

После установки
---------------
  Интерфейс:    http://127.0.0.1:8002/ui/
  Документация: http://127.0.0.1:8002/docs
  Логи:         <каталог>/logs/ (startup.log, api.log, error.log)

Расширение браузера
-------------------
  Лежит в <каталог>/extension. Установка: chrome://extensions → «Режим
  разработчика» → «Загрузить распакованное» → выбрать эту папку. При первом
  запуске Memory показывает шаги, схемы и кнопку скачивания ZIP.

Удаление
--------
  bash uninstall.sh

  Перед удалением предлагается сохранить проекты в .txt (каждый проект —
  отдельный файл) с выбором проектов. Без вопросов:

      MEMORY_EXPORT_PROJECTS=all bash uninstall.sh
      MEMORY_EXPORT_PROJECTS=1,3 MEMORY_EXPORT_DIR=~/backup bash uninstall.sh
      MEMORY_EXPORT=skip bash uninstall.sh      # удалить без экспорта

  bash uninstall.sh --remove-data

Примечания
----------
  - Python 3.13+ не подойдёт: колёса собраны под cp312. Установите 3.12.
  - База — один файл SQLite; бэкап: остановить службу и скопировать
    <каталог>/data/memory_v2.db.
  - FTS5 должен быть включён в сборку Python (в дистрибутивных пакетах обычно да).
