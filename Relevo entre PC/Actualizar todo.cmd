@echo off
rem El PC de apoyo actualiza todo a mano (actualizar_todo.py). Ver GUIA-PC-APOYO.md.
title Actualizar todo QUEMPIN
cd /d "%~dp0"
py -3.14 actualizar_todo.py %*
echo.
pause
