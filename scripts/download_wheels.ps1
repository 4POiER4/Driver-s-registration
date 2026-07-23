$ErrorActionPreference = "Stop"

$projectRoot = Split-Path -Parent $PSScriptRoot
$wheelDirectory = Join-Path $projectRoot "vendor\wheels"
$requirements = Join-Path $projectRoot "requirements.txt"

New-Item -ItemType Directory -Force -Path $wheelDirectory | Out-Null
Get-ChildItem -LiteralPath $wheelDirectory -Filter "*.whl" -File | Remove-Item -Force

python -m pip download `
    --dest $wheelDirectory `
    --requirement $requirements `
    --only-binary=:all: `
    --python-version 3.12 `
    --implementation cp `
    --abi cp312 `
    --platform manylinux_2_34_x86_64 `
    --platform manylinux_2_28_x86_64 `
    --platform manylinux2014_x86_64 `
    --platform linux_x86_64 `
    --disable-pip-version-check

if ($LASTEXITCODE -ne 0) {
    throw "Не удалось скачать wheel-пакеты"
}

# При кросс-платформенной загрузке с Windows pip пропускает Linux-only
# зависимость uvicorn по маркеру sys_platform, поэтому загружаем её явно.
python -m pip download `
    --dest $wheelDirectory `
    "uvloop==0.22.1" `
    --only-binary=:all: `
    --python-version 3.12 `
    --implementation cp `
    --abi cp312 `
    --platform manylinux_2_34_x86_64 `
    --platform manylinux_2_28_x86_64 `
    --platform manylinux2014_x86_64 `
    --platform linux_x86_64 `
    --disable-pip-version-check

if ($LASTEXITCODE -ne 0) {
    throw "Не удалось скачать Linux-зависимость uvloop"
}

Write-Host "Офлайн-зависимости сохранены в $wheelDirectory"
