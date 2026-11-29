@echo off
setlocal DisableDelayedExpansion
pushd "%~dp0" || exit /b 1

if /i "%~1"=="image" goto image

rem Check host paths before Docker Desktop attempts a bind mount.
powershell.exe -NoLogo -NoProfile -Command ^
  "$ErrorActionPreference = 'Stop';" ^
  "[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false);" ^
  "$config = docker compose --profile setup config --format json | ConvertFrom-Json;" ^
  "if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE };" ^
  "$binds = $config.services.bootstrap.volumes;" ^
  "$excel = ($binds | Where-Object { $_.target -eq '/input/source.xlsx' }).source;" ^
  "$images = ($binds | Where-Object { $_.target -eq '/input/images' }).source;" ^
  "if (!$excel -or !(Test-Path -LiteralPath $excel -PathType Leaf)) { [Console]::Error.WriteLine('EXCEL_PATH must point to an existing file: ' + $excel); exit 2 };" ^
  "if (!$images -or !(Test-Path -LiteralPath $images -PathType Container)) { [Console]::Error.WriteLine('IMAGES_PATH must point to an existing folder: ' + $images); exit 2 }"
if errorlevel 1 (
  popd
  exit /b 2
)

if "%~1"=="" (
  docker compose --profile setup run --rm bootstrap
) else if /i "%~1"=="source" (
  docker compose --profile setup run --rm --no-deps bootstrap source
) else if /i "%~1"=="check-login" (
  docker compose --profile setup run --rm bootstrap check-login
) else (
  goto usage
)
goto done

:image
if not "%~2"=="" if /i not "%~2"=="source" if /i not "%~2"=="check-login" goto usage
set "DATA_IMAGE=vinamilk-odoo-data:ec213-v1"
set "DATA_ARCHIVE=docker\seed\vinamilk-odoo-data-ec213-v1.tar"
docker image inspect "%DATA_IMAGE%" >nul 2>&1
if errorlevel 1 (
  if not exist "%DATA_ARCHIVE%" (
    >&2 echo Missing %DATA_ARCHIVE%. Pull the full repository and try again.
    popd
    exit /b 2
  )
  docker image load -i "%DATA_ARCHIVE%" || goto done
)
if /i "%~2"=="source" (
  docker compose -f compose.yaml -f compose.data.yaml --profile setup run --rm --no-deps bootstrap source
) else (
  docker compose -f compose.yaml -f compose.data.yaml --profile setup run --rm bootstrap %~2
)
goto done

:usage
echo Usage: bootstrap.cmd [source ^| check-login ^| image [source ^| check-login]]
popd
exit /b 2

:done
set "BOOTSTRAP_EXIT=%ERRORLEVEL%"
popd
exit /b %BOOTSTRAP_EXIT%
