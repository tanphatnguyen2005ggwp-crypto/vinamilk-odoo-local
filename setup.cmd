@echo off
setlocal
pushd "%~dp0" || exit /b 1

if not exist .env (
  echo Copy .env.example to .env and fill it in before running setup.cmd.
  popd
  exit /b 1
)

call deps.cmd && call bootstrap.cmd image && docker compose up -d --wait
set "SETUP_EXIT=%ERRORLEVEL%"
popd
exit /b %SETUP_EXIT%
