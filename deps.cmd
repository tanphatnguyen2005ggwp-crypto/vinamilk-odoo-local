@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "OCA_REV=9fbf485f7ab7961fd06250965990523e05e00ecd"
set "OCA_DIR=vendor\oca-helpdesk"
if not exist "%OCA_DIR%\.git\." (
  git init "%OCA_DIR%" || goto failed
)
git -C "%OCA_DIR%" rev-parse --show-prefix >nul 2>&1 || goto failed
for /f "delims=" %%L in ('git -C "%OCA_DIR%" status --porcelain') do goto dirty
git -C "%OCA_DIR%" cat-file -e %OCA_REV% 2>nul
if errorlevel 1 (
  git -C "%OCA_DIR%" fetch --depth 1 https://github.com/OCA/helpdesk.git %OCA_REV% || goto failed
)
git -C "%OCA_DIR%" checkout --detach %OCA_REV% || goto failed
git -C "%OCA_DIR%" rev-parse HEAD
popd
exit /b 0

:dirty
echo OCA checkout has local edits. Preserve them before changing revision.
:failed
popd
exit /b 1
