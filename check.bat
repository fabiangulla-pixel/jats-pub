@echo off
REM Validacion de calidad para jats-pub en Windows.
setlocal
set PY=python

echo === ruff check (lint) ===
%PY% -m ruff check jats_pub tests
if errorlevel 1 goto :fail

echo === ruff format --check (formato) ===
%PY% -m ruff format --check jats_pub tests
if errorlevel 1 goto :fail

echo === pytest ===
%PY% -m pytest -q
if errorlevel 1 goto :fail

echo.
echo OK: lint + formato + tests pasaron.
exit /b 0

:fail
echo.
echo FALLO: corrige lo anterior antes de commitear.
exit /b 1
