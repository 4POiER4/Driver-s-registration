# Офлайн-зависимости

Каталог `wheels` содержит готовые Python-пакеты для сборки Docker-образа без подключения к PyPI.

Совместимость:

- Python 3.12;
- Linux x86_64 (amd64);
- образ `python:3.12-slim`.

Не удаляйте wheel-файлы из Git. После изменения `requirements.txt` пересоздайте набор командой:

```powershell
.\scripts\download_wheels.ps1
```

Полнота набора проверяется офлайн-сборкой:

```powershell
docker build --network=none --pull=false -t drivers-app .
```
