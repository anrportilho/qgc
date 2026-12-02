@echo off
REM Gera dist\PJeAutomacao.exe (executado apenas na maquina do desenvolvedor)
cd /d "%~dp0"
py -m pip install -r requirements.txt || exit /b 1
py -m PyInstaller --noconfirm --clean --onefile --windowed ^
  --name PJeAutomacao ^
  --collect-all playwright ^
  app.py || exit /b 1
echo.
echo Executavel gerado em: %~dp0dist\PJeAutomacao.exe
