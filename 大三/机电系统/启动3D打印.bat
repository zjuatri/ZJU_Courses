@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0" || goto :failed

python -m pip install -r ".\3D打印\requirements.txt"
if errorlevel 1 goto :failed

echo 启动后请在浏览器打开 http://127.0.0.1:8765/
python ".\3D打印\run.py"
if errorlevel 1 goto :failed
exit /b 0

:failed
echo 启动失败，请查看上方的错误信息。
pause
exit /b 1
